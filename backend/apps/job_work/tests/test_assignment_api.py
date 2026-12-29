from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch

from django.db import close_old_connections, connection, connections
from django.test import TransactionTestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.banking.models import BankAccount
from apps.banking.services import get_account_balance
from apps.companies.models import Company
from apps.expenses.models import Expense
from apps.inventory.models import StockAdjustment, StockMovement
from apps.items.models import Item, ItemCategory, Unit
from apps.job_work.assignment_services import create_assignment
from apps.job_work.models import JobWorkAssignment, JobWorkEntry, JobWorkHistory, Karigar, Machine
from apps.parties.models import Party
from apps.parties.services import get_party_ledger_summary
from apps.payments.models import PaymentIn, PaymentOut
from apps.purchases.models import PurchaseBill
from apps.sales.models import SalesInvoice
from apps.users.models import User


def make_fixture(name):
    company = Company.objects.create(name=name)
    user = User.objects.create_user(email=f"{name.lower()}@example.com", name=name, company=company)
    party = Party.objects.create(
        company=company,
        name=f"{name} Textiles",
        party_type=Party.PartyType.CUSTOMER,
        opening_balance=Decimal("27.00"),
        opening_balance_type=Party.OpeningBalanceType.RECEIVABLE,
    )
    unit = Unit.objects.get(company=company, name="Meter")
    entry = JobWorkEntry.objects.create(
        company=company,
        party=party,
        unit=unit,
        challan_number="00125",
        design_number="0016",
        quantity=Decimal("200.000"),
        received_date=timezone.localdate() - timedelta(days=3),
    )
    machine = Machine.objects.create(company=company, machine_number="M-01")
    karigar = Karigar.objects.create(company=company, name="Ramesh")
    return user, entry, machine, karigar


def endpoint(name, pk):
    return reverse(f"job_work:{name}", args=[pk])


class JobWorkAssignmentApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user, cls.entry, cls.machine, cls.karigar = make_fixture("Embroidery")
        cls.foreign_user, cls.foreign_entry, cls.foreign_machine, cls.foreign_karigar = (
            make_fixture("Foreign")
        )
        cls.machine_two = Machine.objects.create(company=cls.entry.company, machine_number="M-02")
        cls.karigar_two = Karigar.objects.create(company=cls.entry.company, name="Mahesh")
        cls.unassigned = User.objects.create_user(email="unassigned@example.com", name="Unassigned")

    def setUp(self):
        self.client.force_authenticate(self.user)
        self.url = endpoint("assignment-list", self.entry.pk)
        self.entry_url = endpoint("entry-detail", self.entry.pk)
        self.history_url = endpoint("entry-history", self.entry.pk)
        self.today = timezone.localdate()

    def payload(self, **changes):
        return {
            "machine": self.machine.pk,
            "karigar": self.karigar.pk,
            "assigned_quantity": "100.000",
            "assignment_date": self.today.isoformat(),
            **changes,
        }

    def create(self, **changes):
        return self.client.post(self.url, self.payload(**changes), format="json")

    def legacy_assignment_id(self, **changes):
        data = self.payload(**changes)
        data["assigned_quantity"] = Decimal(data["assigned_quantity"])
        data["assignment_date"] = date.fromisoformat(data["assignment_date"])
        return create_assignment(self.entry.pk, self.user, data, start_immediately=False).pk

    def assert_validation(self, response, field):
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn(field, response.data["error"]["details"])

    def assert_summary(self, assigned, remaining, percent, progress, count, status):
        data = self.client.get(self.entry_url).data
        self.assertEqual(data["quantity"], "200.000")
        self.assertEqual(data["received_quantity"], "200.000")
        self.assertEqual(data["assigned_quantity"], assigned)
        self.assertEqual(data["unassigned_quantity"], remaining)
        self.assertEqual(data["assignment_percentage"], percent)
        self.assertEqual(data["assignment_progress"], progress)
        self.assertEqual(data["active_assignment_count"], count)
        self.assertEqual(data["status"], status)
        return data

    def test_full_allocation_and_parent_status(self):
        self.assert_summary("0.000", "200.000", "0.00", "UNASSIGNED", 0, "RECEIVED")
        result = self.create(assigned_quantity="200", company_id=self.foreign_entry.company_id)
        self.assertEqual(result.status_code, 201, result.data)
        self.assertEqual(result.data["unit"], self.entry.unit_id)
        self.assertEqual(result.data["status"], "IN_PROGRESS")
        self.assertEqual(result.data["started_by"], self.user.pk)
        self.assertIsNotNone(result.data["started_at"])
        self.assertEqual(result.data["assigned_by"], self.user.pk)
        self.assertTrue(result.data["assigned_at"])
        self.assertEqual(result.data["unit_name"], "Meter")
        row = JobWorkAssignment.objects.get(pk=result.data["id"])
        self.assertEqual(row.company_id, self.user.company_id)
        self.assert_summary("200.000", "0.000", "100.00", "FULLY_ASSIGNED", 1, "IN_PROGRESS")
        self.assert_validation(self.create(assigned_quantity="0.001"), "assigned_quantity")

    def test_split_allocation_with_multiple_machines_and_karigars(self):
        self.legacy_assignment_id()
        self.legacy_assignment_id(
            machine=self.machine_two.pk, karigar=self.karigar_two.pk, assigned_quantity="60"
        )
        data = self.assert_summary(
            "160.000", "40.000", "80.00", "PARTIALLY_ASSIGNED", 2, "ASSIGNED"
        )
        self.assertEqual(
            [row["machine_number"] for row in data["assigned_machines"]], ["M-01", "M-02"]
        )
        self.assertEqual([row["name"] for row in data["assigned_karigars"]], ["Ramesh", "Mahesh"])
        self.legacy_assignment_id(assigned_quantity="40")
        data = self.assert_summary("200.000", "0.000", "100.00", "FULLY_ASSIGNED", 3, "ASSIGNED")
        self.assertEqual(len(data["assigned_machines"]), 2)
        self.assertEqual(self.client.get(self.url).data["count"], 3)

    def test_required_fields_quantity_precision_and_assignment_dates(self):
        for field in ("machine", "karigar", "assigned_quantity", "assignment_date"):
            payload = self.payload()
            payload.pop(field)
            self.assert_validation(self.client.post(self.url, payload, format="json"), field)
        for quantity in ("0", "-1", "200.001", "1.0001", "ABC"):
            with self.subTest(quantity=quantity):
                self.assert_validation(self.create(assigned_quantity=quantity), "assigned_quantity")
        for invalid_date in (
            (self.entry.received_date - timedelta(days=1)).isoformat(),
            (self.today + timedelta(days=1)).isoformat(),
            "2026-02-31",
        ):
            self.assert_validation(self.create(assignment_date=invalid_date), "assignment_date")
        self.assertEqual(self.create(assigned_quantity="0.001").status_code, 201)

    def test_inactive_or_cross_company_master_rows_are_rejected(self):
        self.assert_validation(self.create(machine=self.foreign_machine.pk), "machine")
        self.assert_validation(self.create(karigar=self.foreign_karigar.pk), "karigar")
        Machine.objects.filter(pk=self.machine_two.pk).update(is_active=False)
        Karigar.objects.filter(pk=self.karigar_two.pk).update(is_active=False)
        self.assert_validation(self.create(machine=self.machine_two.pk), "machine")
        self.assert_validation(self.create(karigar=self.karigar_two.pk), "karigar")

    def test_update_excludes_current_allocation_and_audits_actual_changes(self):
        pk = self.legacy_assignment_id()
        self.legacy_assignment_id(assigned_quantity="60")
        url = endpoint("assignment-detail", pk)
        self.assert_validation(
            self.client.patch(url, {"assigned_quantity": "140.001"}, format="json"),
            "assigned_quantity",
        )
        result = self.client.patch(
            url,
            {
                "machine": self.machine_two.pk,
                "karigar": self.karigar_two.pk,
                "assigned_quantity": "140",
                "assignment_date": self.entry.received_date.isoformat(),
            },
            format="json",
        )
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(result.data["machine_number"], "M-02")
        self.assertEqual(result.data["karigar_name"], "Mahesh")
        self.assert_summary("200.000", "0.000", "100.00", "FULLY_ASSIGNED", 2, "ASSIGNED")
        update = JobWorkHistory.objects.get(action_type="ASSIGNMENT_UPDATED")
        self.assertEqual(update.old_values["machine"], self.machine.pk)
        self.assertEqual(update.new_values["karigar"], self.karigar_two.pk)
        self.assertEqual(update.new_values["assigned_quantity"], "140.000")
        self.assertEqual(update.new_values["assignment_date"], self.entry.received_date.isoformat())
        self.assertIn("Machine changed", update.description)
        self.assertIn("Karigar changed", update.description)
        num = JobWorkHistory.objects.count()
        self.assertEqual(
            self.client.patch(url, {"assigned_quantity": "140"}, format="json").status_code, 200
        )
        self.assertEqual(JobWorkHistory.objects.count(), num)

    def test_historical_inactive_references_are_retained(self):
        url = endpoint("assignment-detail", self.legacy_assignment_id())
        Machine.objects.filter(pk=self.machine.pk).update(is_active=False)
        Karigar.objects.filter(pk=self.karigar.pk).update(is_active=False)
        response = self.client.patch(url, self.payload(notes="Changed note"), format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["machine"], self.machine.pk)
        self.assertEqual(response.data["karigar"], self.karigar.pk)
        Machine.objects.filter(pk=self.machine_two.pk).update(is_active=False)
        Karigar.objects.filter(pk=self.karigar_two.pk).update(is_active=False)
        self.assert_validation(
            self.client.patch(url, {"machine": self.machine_two.pk}, format="json"), "machine"
        )
        self.assert_validation(
            self.client.patch(url, {"karigar": self.karigar_two.pk}, format="json"), "karigar"
        )

    def test_cancel_releases_quantity_once_and_last_cancel_restores_received(self):
        first = self.legacy_assignment_id()
        second = self.legacy_assignment_id(assigned_quantity="50")
        cancellation = endpoint("assignment-cancel", first)
        response = self.client.post(
            cancellation, {"cancellation_reason": "Moved to next week"}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "CANCELLED")
        self.assertEqual(response.data["cancelled_by"], self.user.pk)
        self.assertEqual(response.data["cancellation_reason"], "Moved to next week")
        self.assertTrue(response.data["cancelled_at"])
        self.assert_summary("50.000", "150.000", "25.00", "PARTIALLY_ASSIGNED", 1, "ASSIGNED")
        history_count = JobWorkHistory.objects.count()
        self.assert_validation(
            self.client.post(cancellation, {}, format="json"), "non_field_errors"
        )
        self.assertEqual(JobWorkHistory.objects.count(), history_count)
        self.assertEqual(
            self.client.post(endpoint("assignment-cancel", second), {}, format="json").status_code,
            200,
        )
        summary = self.assert_summary("0.000", "200.000", "0.00", "UNASSIGNED", 0, "RECEIVED")
        self.assertTrue(summary["has_assignments"])
        self.assertEqual(self.client.get(self.url, {"status": "CANCELLED"}).data["count"], 2)
        self.assert_validation(
            self.client.patch(
                endpoint("assignment-detail", first), {"notes": "Too late"}, format="json"
            ),
            "non_field_errors",
        )

    def test_history_is_chronological_read_only_and_keeps_status_and_cancellation_reason(self):
        pk = self.legacy_assignment_id()
        self.assertEqual(
            self.client.post(
                endpoint("assignment-cancel", pk), {"cancellation_reason": "Test"}, format="json"
            ).status_code,
            200,
        )
        history = self.client.get(self.history_url).data["results"]
        self.assertEqual(
            [event["action_type"] for event in history],
            [
                "ASSIGNMENT_CREATED",
                "STATUS_CHANGED",
                "ASSIGNMENT_CANCELLED",
                "STATUS_CHANGED",
            ],
        )
        self.assertEqual(history[0]["performed_by_name"], self.user.name)
        self.assertEqual(history[0]["assignment"], pk)
        self.assertEqual(history[2]["new_values"]["cancellation_reason"], "Test")
        self.assertEqual(history[3]["old_values"]["status"], "ASSIGNED")
        self.assertEqual(history[3]["new_values"]["status"], "RECEIVED")
        for method in ("post", "patch", "delete"):
            self.assertEqual(
                getattr(self.client, method)(self.history_url, {}, format="json").status_code, 405
            )
        self.assertEqual(self.client.delete(endpoint("assignment-detail", pk)).status_code, 405)

    def test_entry_allocation_protection_and_historical_corrections(self):
        first = self.legacy_assignment_id(assignment_date=self.entry.received_date.isoformat())
        self.client.patch(
            endpoint("assignment-detail", first),
            {"assignment_date": self.today.isoformat()},
            format="json",
        )
        second = self.legacy_assignment_id(assigned_quantity="60")
        for field, value in (
            (
                "party",
                Party.objects.create(
                    company=self.entry.company, name="Second party", party_type="SUPPLIER"
                ).pk,
            ),
            ("challan_number", "OTHER"),
            ("design_number", "NEW"),
            ("received_date", self.today.isoformat()),
            ("quantity", "250"),
            ("unit", Unit.objects.get(company_id=self.entry.company_id, name="Piece").pk),
        ):
            with self.subTest(field=field):
                self.assert_validation(
                    self.client.patch(self.entry_url, {field: value}, format="json"), field
                )
        self.assertEqual(
            self.client.patch(
                self.entry_url, {"notes": "Operational note"}, format="json"
            ).status_code,
            200,
        )
        for pk in (first, second):
            self.assertEqual(
                self.client.post(endpoint("assignment-cancel", pk), {}, format="json").status_code,
                200,
            )
        self.assert_validation(
            self.client.patch(self.entry_url, {"quantity": "150"}, format="json"), "quantity"
        )
        self.assert_validation(
            self.client.patch(
                self.entry_url, {"received_date": self.today.isoformat()}, format="json"
            ),
            "received_date",
        )
        unit = Unit.objects.get(company_id=self.entry.company_id, name="Piece")
        self.assert_validation(
            self.client.patch(self.entry_url, {"unit": unit.pk}, format="json"), "unit"
        )
        corrected = self.client.patch(
            self.entry_url, {"quantity": "180", "design_number": "00099"}, format="json"
        )
        self.assertEqual(corrected.status_code, 200, corrected.data)
        self.assertEqual(corrected.data["quantity"], "180.000")
        self.assertEqual(
            JobWorkHistory.objects.filter(action_type="ASSIGNMENT_CREATED")
            .first()
            .new_values["design_number"],
            "0016",
        )

    def test_immutable_fields_and_closed_entry_gate(self):
        pk = self.legacy_assignment_id()
        edit = endpoint("assignment-detail", pk)
        for field, value in (
            ("status", "CANCELLED"),
            ("unit", self.entry.unit_id),
            ("job_work_entry", self.foreign_entry.pk),
        ):
            self.assert_validation(self.client.patch(edit, {field: value}, format="json"), field)
        for status in ("COMPLETED", "READY_TO_DELIVER", "DELIVERED"):
            JobWorkEntry.objects.filter(pk=self.entry.pk).update(status=status)
            self.assert_validation(self.create(), "non_field_errors")
            self.assert_validation(
                self.client.patch(edit, {"notes": "Cannot change"}, format="json"),
                "non_field_errors",
            )
            self.assert_validation(
                self.client.post(endpoint("assignment-cancel", pk), {}, format="json"),
                "non_field_errors",
            )

    def test_list_filters_match_same_effective_assignment_and_progress_without_duplicate_rows(self):
        first = self.legacy_assignment_id()
        other_first_machine = self.legacy_assignment_id()
        url = reverse("job_work:entry-list")
        self.assertEqual(
            self.client.get(
                url,
                {
                    "assignment_progress": "FULLY_ASSIGNED",
                    "machine": self.machine.pk,
                    "karigar": self.karigar.pk,
                },
            ).data["count"],
            1,
        )
        self.assertEqual(
            self.client.get(url, {"machine": self.foreign_machine.pk}).data["count"], 0
        )
        self.assertEqual(
            self.client.get(url, {"karigar": self.foreign_karigar.pk}).data["count"], 0
        )
        self.client.post(endpoint("assignment-cancel", first), {}, format="json")
        second = self.legacy_assignment_id(
            machine=self.machine_two.pk, karigar=self.karigar_two.pk, assigned_quantity="50"
        )
        self.assertEqual(
            self.client.get(
                url,
                {
                    "machine": self.machine_two.pk,
                    "assignment_progress": "PARTIALLY_ASSIGNED",
                    "search": "00125",
                },
            ).data["count"],
            1,
        )
        self.assertEqual(
            self.client.get(url, {"machine": self.machine.pk, "karigar": self.karigar_two.pk}).data[
                "count"
            ],
            0,
        )
        self.client.post(endpoint("assignment-cancel", second), {}, format="json")
        self.assertEqual(self.client.get(url, {"machine": self.machine_two.pk}).data["count"], 0)
        self.assertEqual(self.client.get(url, {"karigar": self.karigar_two.pk}).data["count"], 0)
        self.assertEqual(
            self.client.get(url, {"assignment_progress": "UNASSIGNED"}).data["count"], 0
        )
        self.client.post(endpoint("assignment-cancel", other_first_machine), {}, format="json")
        self.assertEqual(
            self.client.get(url, {"assignment_progress": "UNASSIGNED"}).data["count"], 1
        )

    def test_list_summary_query_count_is_flat_as_entries_are_added(self):
        self.legacy_assignment_id()
        url = reverse("job_work:entry-list")
        with CaptureQueriesContext(connection) as one:
            self.assertEqual(self.client.get(url).data["count"], 1)
        entry = JobWorkEntry.objects.create(
            company_id=self.entry.company_id,
            party_id=self.entry.party_id,
            unit_id=self.entry.unit_id,
            challan_number="Another",
            design_number="Another",
            quantity=10,
        )
        self.assertEqual(
            self.client.post(
                endpoint("assignment-list", entry.pk),
                self.payload(machine=self.machine_two.pk, assigned_quantity="10"),
                format="json",
            ).status_code,
            201,
        )
        with CaptureQueriesContext(connection) as two:
            self.assertEqual(self.client.get(url).data["count"], 2)
        self.assertEqual(len(one), len(two))

    def test_permissions_and_cross_company_endpoints(self):
        pk = self.legacy_assignment_id()
        self.client.force_authenticate(self.foreign_user)
        for method, url, payload in (
            ("get", self.url, {}),
            ("post", self.url, self.payload()),
            ("get", self.history_url, {}),
            ("get", endpoint("assignment-detail", pk), {}),
            ("patch", endpoint("assignment-detail", pk), {"notes": "foreign"}),
            ("post", endpoint("assignment-cancel", pk), {}),
        ):
            self.assertEqual(
                getattr(self.client, method)(url, payload, format="json").status_code, 404
            )
        for user, expected in ((None, 401), (self.unassigned, 403)):
            self.client.force_authenticate(user)
            self.assertEqual(self.client.get(self.url).status_code, expected)
            self.assertEqual(self.create().status_code, expected)
            self.assertEqual(self.client.get(self.history_url).status_code, expected)
            self.assertEqual(
                self.client.post(endpoint("assignment-cancel", pk), {}).status_code, expected
            )

    def test_assignment_and_history_are_rolled_back_together(self):
        data = self.payload(assigned_quantity=Decimal("20"), assignment_date=self.today)
        with (
            patch(
                "apps.job_work.assignment_services._event",
                side_effect=RuntimeError("History failed"),
            ),
            self.assertRaises(RuntimeError),
        ):
            create_assignment(self.entry.pk, self.user, data)
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.status, "RECEIVED")
        self.assertFalse(JobWorkAssignment.objects.exists())
        self.assertFalse(JobWorkHistory.objects.exists())

    def test_assignment_lifecycle_is_isolated_from_accounting_and_inventory(self):
        models = (
            SalesInvoice,
            PurchaseBill,
            PaymentIn,
            PaymentOut,
            Expense,
            StockMovement,
            StockAdjustment,
        )
        counts = [model.objects.count() for model in models]
        ledger = get_party_ledger_summary(self.entry.party, "CUSTOMER")
        cash = BankAccount.objects.create(
            company_id=self.entry.company_id,
            account_name="Cash",
            account_type="CASH",
            opening_balance=50,
        )
        balance = get_account_balance(cash)
        stock = Item.objects.create(
            company_id=self.entry.company_id,
            name="Owned Fabric",
            item_type="PRODUCT",
            category=ItemCategory.objects.filter(company_id=self.entry.company_id).first(),
            unit_id=self.entry.unit_id,
            track_inventory=True,
            current_stock=Decimal("5.000"),
        )
        pk = self.legacy_assignment_id()
        self.assertEqual(
            self.client.patch(
                endpoint("assignment-detail", pk), {"assigned_quantity": "99"}, format="json"
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(endpoint("assignment-cancel", pk), {}, format="json").status_code, 200
        )
        stock.refresh_from_db()
        self.assertEqual(stock.current_stock, Decimal("5.000"))
        self.assertEqual(counts, [model.objects.count() for model in models])
        self.assertEqual(get_party_ledger_summary(self.entry.party, "CUSTOMER"), ledger)
        self.assertEqual(get_account_balance(cash), balance)


class JobWorkAllocationConcurrencyTests(TransactionTestCase):
    def test_concurrent_post_requests_cannot_overallocate_a_postgresql_row(self):
        self.assertEqual(connection.vendor, "postgresql")
        user, entry, machine, karigar = make_fixture("Concurrent")
        url = endpoint("assignment-list", entry.pk)
        payload = {
            "machine": machine.pk,
            "karigar": karigar.pk,
            "assigned_quantity": "150.000",
            "assignment_date": timezone.localdate().isoformat(),
        }
        barrier = Barrier(2)

        def allocate():
            close_old_connections()
            try:
                client = APIClient()
                client.force_authenticate(User.objects.get(pk=user.pk))
                barrier.wait(timeout=10)
                response = client.post(url, payload, format="json")
                return response.status_code, response.data
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(allocate) for _ in range(2)]
            results = [future.result(timeout=20) for future in futures]
        self.assertEqual(sorted(status for status, _ in results), [201, 400], results)
        error = next(data for status, data in results if status == 400)
        self.assertIn("assigned_quantity", error["error"]["details"])
        self.assertEqual(
            JobWorkAssignment.objects.get(job_work_entry=entry).assigned_quantity,
            Decimal("150.000"),
        )
        self.assertEqual(JobWorkHistory.objects.filter(job_work_entry=entry).count(), 3)
