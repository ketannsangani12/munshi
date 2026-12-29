from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timedelta
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch

from django.db import IntegrityError, connection, connections, transaction
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.test import APIClient, APITestCase, APITransactionTestCase

from apps.banking.models import BankAccount
from apps.banking.services import get_account_balance
from apps.expenses.models import Expense
from apps.inventory.models import StockAdjustment, StockMovement
from apps.items.models import Item
from apps.job_work.assignment_services import create_assignment, start_production
from apps.job_work.models import JobWorkAssignment, JobWorkEntry, JobWorkHistory, Machine
from apps.parties.services import get_party_ledger_summary
from apps.payments.models import PaymentIn, PaymentOut
from apps.purchases.models import PurchaseBill
from apps.sales.models import SalesInvoice
from apps.users.models import User

from .test_assignment_api import endpoint, make_fixture


def allocate(user, entry, machine, karigar, quantity):
    return create_assignment(
        entry.pk,
        user,
        {
            "machine": machine.pk,
            "karigar": karigar.pk,
            "assigned_quantity": Decimal(quantity),
            "assignment_date": timezone.localdate(),
        },
        start_immediately=False,
    )


class ProductionApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user, cls.entry, cls.machine, cls.karigar = make_fixture("Production")
        cls.machine_two = Machine.objects.create(company=cls.entry.company, machine_number="M-02")
        cls.machine_three = Machine.objects.create(company=cls.entry.company, machine_number="M-03")

    def setUp(self):
        self.client.force_authenticate(self.user)

    def assign(self, quantity, machine=None):
        return allocate(self.user, self.entry, machine or self.machine, self.karigar, quantity)

    def transition(self, assignment, action, expected=200):
        data = {"completion_date": timezone.localdate().isoformat()} if action == "complete" else {}
        response = self.client.post(
            endpoint(f"assignment-{action}-production", assignment.pk), data, format="json"
        )
        self.assertEqual(response.status_code, expected, response.data)
        return response.data

    def cancel(self, assignment, expected=200):
        response = self.client.post(endpoint("assignment-cancel", assignment.pk), {}, format="json")
        self.assertEqual(response.status_code, expected, response.data)

    def summary(self, status, *, pending, running, completed, unassigned, percentage):
        data = self.client.get(endpoint("entry-detail", self.entry.pk)).data
        self.assertEqual(data["status"], status)
        self.assertEqual(data["received_quantity"], "200.000")
        for field, value in {
            "pending_production_quantity": pending,
            "in_production_quantity": running,
            "completed_quantity": completed,
            "unassigned_quantity": unassigned,
            "assigned_quantity": pending + running + completed,
            "remaining_production_quantity": 200 - completed,
            "production_completion_percentage": percentage,
        }.items():
            self.assertEqual(Decimal(data[field]), Decimal(value), field)
        self.assertEqual(pending + running + completed + unassigned, 200)

    def machine_entry_payload(self, **overrides):
        return {
            "party": self.entry.party_id,
            "unit": self.entry.unit_id,
            "challan_number": "MACHINE-CHALLAN",
            "design_number": "MACHINE-DESIGN",
            "received_date": self.entry.received_date.isoformat(),
            "quantity": "75.125",
            "karigar": self.karigar.pk,
            **overrides,
        }

    def test_create_entry_from_machine_assigns_all_quantity_and_starts(self):
        payload = self.machine_entry_payload(machine=self.machine_two.pk)
        url = endpoint("machine-entry-create", self.machine.pk)
        response = self.client.post(url, payload, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["status"], "IN_PROGRESS")
        self.assertEqual(response.data["in_production_quantity"], "75.125")
        self.assertEqual(response.data["unassigned_quantity"], "0.000")
        self.assertEqual(response.data["created_by"], self.user.pk)
        entry = JobWorkEntry.objects.get(pk=response.data["id"])
        assignment = entry.assignments.get()
        self.assertEqual(assignment.machine_id, self.machine.pk)
        self.assertEqual(assignment.karigar_id, self.karigar.pk)
        self.assertEqual(assignment.started_by_id, self.user.pk)
        self.assertEqual(assignment.assignment_date, timezone.localdate())
        self.assertEqual(assignment.assigned_quantity, entry.quantity)
        self.assertTrue(entry.history.filter(action_type="PRODUCTION_STARTED").exists())

        rejected = self.client.post(url, payload, format="json")
        self.assertEqual(rejected.status_code, 400, rejected.data)
        self.assertIn("machine", rejected.data["error"]["details"])
        self.assertEqual(
            JobWorkEntry.objects.filter(challan_number=entry.challan_number).count(), 1
        )

    def test_machine_entry_rejects_foreign_and_invalid_masters_without_leaving_an_entry(self):
        _, _, foreign_machine, foreign_karigar = make_fixture("MachineEntryForeign")
        url = endpoint("machine-entry-create", self.machine.pk)
        for path, payload, status in (
            (
                endpoint("machine-entry-create", foreign_machine.pk),
                self.machine_entry_payload(),
                404,
            ),
            (url, self.machine_entry_payload(karigar=foreign_karigar.pk), 400),
            (url, self.machine_entry_payload(karigar=None), 400),
        ):
            with self.subTest(path=path, payload=payload):
                response = self.client.post(path, payload, format="json")
                self.assertEqual(response.status_code, status, response.data)
        self.machine.is_active = False
        self.machine.save(update_fields=["is_active"])
        inactive = self.client.post(url, self.machine_entry_payload(), format="json")
        self.assertEqual(inactive.status_code, 400, inactive.data)
        self.assertIn("machine", inactive.data["error"]["details"])
        accountant = User.objects.create_user(
            email="machine-entries-accountant@example.com",
            name="Accountant",
            role=User.Role.ACCOUNTANT,
            company=self.entry.company,
        )
        self.client.force_authenticate(accountant)
        self.assertEqual(
            self.client.post(url, self.machine_entry_payload(), format="json").status_code, 403
        )
        self.assertFalse(JobWorkEntry.objects.filter(challan_number="MACHINE-CHALLAN").exists())
        self.assertFalse(JobWorkAssignment.objects.exists())
        self.assertFalse(JobWorkHistory.objects.exists())

    def test_new_assignment_starts_atomically_and_busy_machine_keeps_allocation_available(self):
        url = endpoint("assignment-list", self.entry.pk)
        data = {
            "machine": self.machine.pk,
            "karigar": self.karigar.pk,
            "assigned_quantity": "75.000",
            "assignment_date": timezone.localdate().isoformat(),
        }
        response = self.client.post(url, data, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        assignment = JobWorkAssignment.objects.get(pk=response.data["id"])
        self.assertEqual(assignment.status, "IN_PROGRESS")
        self.assertEqual(assignment.started_by, self.user)
        self.assertIsNotNone(assignment.started_at)
        events = list(self.entry.history.values_list("action_type", flat=True))
        self.assertEqual(events, ["ASSIGNMENT_CREATED", "PRODUCTION_STARTED", "STATUS_CHANGED"])
        self.summary(
            "IN_PROGRESS", pending=0, running=75, completed=0, unassigned=125, percentage=0
        )
        self.assertEqual(
            self.client.get(endpoint("machine-detail", self.machine.pk)).data["production_status"],
            "RUNNING",
        )

        rejected = self.client.post(url, data, format="json")
        self.assertEqual(rejected.status_code, 400, rejected.data)
        self.assertIn(
            "currently running another job", rejected.data["error"]["details"]["machine"][0]
        )
        self.assertEqual(self.entry.assignments.count(), 1)
        self.assertEqual(self.entry.history.count(), 3)

        self.transition(assignment, "complete")
        retry = self.client.post(url, data, format="json")
        self.assertEqual(retry.status_code, 201, retry.data)
        self.assertEqual(retry.data["status"], "IN_PROGRESS")
        self.summary(
            "IN_PROGRESS", pending=0, running=75, completed=75, unassigned=50, percentage=37.5
        )

    def test_completion_requires_a_valid_manually_selected_date(self):
        assignment = self.assign("200")
        today = timezone.localdate()
        yesterday = today - timedelta(days=1)
        start = datetime.combine(yesterday, time(9), tzinfo=timezone.get_current_timezone())
        with patch("apps.job_work.assignment_services.timezone.now", return_value=start):
            self.transition(assignment, "start")

        url = endpoint("assignment-complete-production", assignment.pk)
        for data in (
            {},
            {"completion_date": (yesterday - timedelta(days=1)).isoformat()},
            {"completion_date": (today + timedelta(days=1)).isoformat()},
            {"completion_date": "invalid"},
        ):
            rejected = self.client.post(url, data, format="json")
            self.assertEqual(rejected.status_code, 400, rejected.data)
            self.assertIn("completion_date", rejected.data["error"]["details"])
        assignment.refresh_from_db()
        self.assertEqual(assignment.status, "IN_PROGRESS")
        self.assertIsNone(assignment.completed_at)

        saved = self.client.post(url, {"completion_date": yesterday.isoformat()}, format="json")
        self.assertEqual(saved.status_code, 200, saved.data)
        self.assertEqual(saved.data["status"], "COMPLETED")
        self.assertEqual(
            parse_datetime(saved.data["completed_at"]),
            datetime.combine(yesterday, time.max, tzinfo=timezone.get_current_timezone()),
        )
        self.assertEqual(saved.data["production_duration_seconds"], 15 * 3600 - 1)
        event = self.entry.history.get(action_type="PRODUCTION_COMPLETED")
        self.assertIn(yesterday.strftime("%d/%m/%Y"), event.description)
        self.assertEqual(timezone.localdate(event.created_at), today)
        self.assertEqual(parse_datetime(event.new_values["completed_at"]).date(), yesterday)

    def test_pending_work_reserves_machine_for_creation_and_reassignment(self):
        pending = self.assign("40")
        editable = self.assign("30", self.machine_two)
        edit_url = endpoint("assignment-detail", editable.pk)
        assignment_url = endpoint("assignment-list", self.entry.pk)
        options_url = reverse("job_work:machine-options")
        data = {
            "machine": self.machine.pk,
            "karigar": self.karigar.pk,
            "assigned_quantity": "50",
            "assignment_date": timezone.localdate().isoformat(),
        }

        def available_ids():
            response = self.client.get(options_url, {"available_for_assignment": "true"})
            self.assertEqual(response.status_code, 200, response.data)
            return {machine["id"] for machine in response.data}

        self.assertEqual(available_ids(), {self.machine_three.pk})
        for response in (
            self.client.post(assignment_url, data, format="json"),
            self.client.patch(edit_url, {"machine": self.machine.pk}, format="json"),
        ):
            self.assertEqual(response.status_code, 400, response.data)
            self.assertIn(
                "already has an assigned job", response.data["error"]["details"]["machine"][0]
            )
        self.assertEqual(self.entry.assignments.count(), 2)
        editable.refresh_from_db()
        self.assertEqual(editable.machine_id, self.machine_two.pk)

        self.cancel(pending)
        self.assertIn(self.machine.pk, available_ids())
        response = self.client.post(assignment_url, data, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertNotIn(self.machine.pk, available_ids())
        running = JobWorkAssignment.objects.get(pk=response.data["id"])
        rejected = self.client.patch(edit_url, {"machine": self.machine.pk}, format="json")
        self.assertEqual(rejected.status_code, 400, rejected.data)
        self.assertIn("currently running", rejected.data["error"]["details"]["machine"][0])
        self.transition(running, "complete")
        self.assertIn(self.machine.pk, available_ids())
        moved = self.client.patch(edit_url, {"machine": self.machine.pk}, format="json")
        self.assertEqual(moved.status_code, 200, moved.data)
        self.assertEqual(available_ids(), {self.machine_two.pk, self.machine_three.pk})

    def test_creation_cannot_bypass_production_permission(self):
        accountant = User.objects.create_user(
            email="assignment-accounts@example.com",
            name="Accountant",
            role=User.Role.ACCOUNTANT,
            company=self.entry.company,
        )
        self.client.force_authenticate(accountant)
        url = endpoint("assignment-list", self.entry.pk)
        response = self.client.post(
            url,
            {
                "machine": self.machine.pk,
                "karigar": self.karigar.pk,
                "assigned_quantity": "100",
                "assignment_date": timezone.localdate().isoformat(),
            },
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertFalse(self.entry.assignments.exists())

    def test_timestamps_actors_duration_history_and_no_financial_or_inventory_effect(self):
        assignment = self.assign("200")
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
        account = BankAccount.objects.create(
            company=self.entry.company,
            account_name="Cash",
            account_type="CASH",
            opening_balance=50,
        )
        balance = get_account_balance(account)
        stock = Item.objects.create(
            company=self.entry.company,
            name="Owned Fabric",
            item_type="PRODUCT",
            category=self.entry.company.item_categories.first(),
            unit=self.entry.unit,
            track_inventory=True,
            current_stock=Decimal("5.000"),
        )
        start_time = timezone.now()
        end_time = start_time + timedelta(hours=2, minutes=30)
        self.transition(assignment, "complete", 400)
        with patch("apps.job_work.assignment_services.timezone.now", return_value=start_time):
            started = self.transition(assignment, "start")
        self.assertEqual(started["status"], "IN_PROGRESS")
        self.assertEqual(parse_datetime(started["started_at"]), start_time)
        self.assertEqual(started["started_by"], self.user.pk)
        self.assertIsNone(started["completed_at"])
        self.assertIsNone(started["completed_by"])
        with patch("apps.job_work.assignment_serializers.timezone.now", return_value=end_time):
            running = self.client.get(endpoint("assignment-detail", assignment.pk)).data
        self.assertEqual(running["production_duration_seconds"], 9000)
        self.transition(assignment, "start", 400)

        admin = User.objects.create_user(
            email="production-admin@example.com",
            name="Production Admin",
            role=User.Role.ADMIN,
            company=self.entry.company,
        )
        self.client.force_authenticate(admin)
        with patch("apps.job_work.assignment_services.timezone.now", return_value=end_time):
            completed = self.transition(assignment, "complete")
        self.assertEqual(completed["status"], "COMPLETED")
        self.assertEqual(parse_datetime(completed["completed_at"]), end_time)
        self.assertEqual(completed["completed_by"], admin.pk)
        self.assertEqual(completed["production_duration_seconds"], 9000)
        self.transition(assignment, "complete", 400)
        self.transition(assignment, "start", 400)
        self.assertEqual(
            self.client.patch(
                endpoint("assignment-detail", assignment.pk), {"notes": "Edit"}
            ).status_code,
            400,
        )
        persisted = self.client.get(endpoint("assignment-detail", assignment.pk)).data
        self.assertEqual(parse_datetime(persisted["started_at"]), start_time)
        self.assertEqual(parse_datetime(persisted["completed_at"]), end_time)
        self.assertEqual(persisted["assigned_quantity"], "200.000")
        self.summary("COMPLETED", pending=0, running=0, completed=200, unassigned=0, percentage=100)

        self.machine.machine_number = "Renamed Machine"
        self.machine.save()
        self.karigar.name = "Renamed Karigar"
        self.karigar.save()
        url = endpoint("entry-history", self.entry.pk)
        events = self.client.get(url).data["results"]
        self.assertEqual(
            [event["action_type"] for event in events],
            [
                "ASSIGNMENT_CREATED",
                "STATUS_CHANGED",
                "PRODUCTION_STARTED",
                "STATUS_CHANGED",
                "PRODUCTION_COMPLETED",
                "STATUS_CHANGED",
            ],
        )
        _, _, started_event, _, completed_event, final_status = events
        self.assertIn("Machine M-01 by Karigar Ramesh", started_event["description"])
        self.assertIn("Machine M-01", completed_event["description"])
        self.assertEqual(completed_event["old_values"]["status"], "IN_PROGRESS")
        snapshot = completed_event["new_values"]
        self.assertEqual(snapshot["status"], "COMPLETED")
        self.assertEqual(snapshot["machine"], self.machine.pk)
        self.assertEqual(snapshot["karigar"], self.karigar.pk)
        self.assertEqual(snapshot["assigned_quantity"], "200.000")
        self.assertEqual(parse_datetime(snapshot["started_at"]), start_time)
        self.assertEqual(parse_datetime(snapshot["completed_at"]), end_time)
        self.assertEqual(completed_event["performed_by"], admin.pk)
        self.assertEqual(final_status["assignment"], assignment.pk)
        self.assertEqual(final_status["new_values"]["status"], "COMPLETED")
        for method in (self.client.post, self.client.patch, self.client.delete):
            self.assertEqual(method(url).status_code, 405)

        self.assertEqual([model.objects.count() for model in models], counts)
        self.assertEqual(get_party_ledger_summary(self.entry.party, "CUSTOMER"), ledger)
        self.assertEqual(get_account_balance(account), balance)
        stock.refresh_from_db()
        self.assertEqual(stock.current_stock, Decimal("5.000"))

    def test_machine_capacity_and_inactive_masters(self):
        first = self.assign("75")
        second = self.assign("75")
        cancelled = self.assign("50")
        self.cancel(cancelled)
        self.transition(cancelled, "start", 400)
        detail = endpoint("machine-detail", self.machine.pk)
        self.assertEqual(self.client.get(detail).data["pending_assignment_count"], 2)

        for master in (self.machine, self.karigar):
            master.is_active = False
            master.save(update_fields=["is_active"])
            self.transition(first, "start", 400)
            master.is_active = True
            master.save(update_fields=["is_active"])

        self.transition(first, "start")
        response = self.transition(second, "start", 400)["error"]["details"]
        self.assertEqual(response["current_assignment"], [str(first.pk)])
        self.assertEqual(response["current_job_work_entry"], [str(self.entry.pk)])
        self.assertEqual(
            response["machine"],
            [
                "Machine M-01 is currently running another job. Complete the current production before starting a new job."
            ],
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            JobWorkAssignment.objects.filter(pk=second.pk).update(
                status="IN_PROGRESS",
                started_at=timezone.now(),
            )

        for master in (self.machine, self.karigar):
            master.is_active = False
            master.save(update_fields=["is_active"])
        machine = self.client.get(detail).data
        self.assertEqual(machine["production_status"], "RUNNING")
        self.assertFalse(machine["is_active"])
        self.assertEqual(machine["pending_assignment_count"], 1)
        self.assertEqual(machine["current_assignment"]["id"], first.pk)
        self.assertEqual(machine["current_assignment"]["party_name"], self.entry.party.name)
        self.assertEqual(machine["current_assignment"]["challan_number"], "00125")
        self.assertEqual(machine["current_assignment"]["design_number"], "0016")
        self.assertEqual(machine["current_assignment"]["assigned_quantity"], "75.000")
        self.assertEqual(machine["current_assignment"]["karigar_name"], self.karigar.name)
        self.assertIsNotNone(machine["current_assignment"]["started_at"])

        self.transition(first, "complete")
        machine = self.client.get(detail).data
        self.assertEqual(machine["production_status"], "IDLE")
        self.assertIsNone(machine["current_assignment"])
        for master in (self.machine, self.karigar):
            master.is_active = True
            master.save(update_fields=["is_active"])
        self.transition(second, "start")

    def test_quantity_transitions_pending_edits_and_combined_entry_filters(self):
        first = self.assign("100")
        second = self.assign("60", self.machine_two)
        third = self.assign("40", self.machine_three)
        url = reverse("job_work:entry-list")
        self.assertEqual(
            self.client.get(url, {"production_progress": "NOT_STARTED"}).data["count"], 1
        )

        self.transition(first, "start")
        self.summary(
            "IN_PROGRESS", pending=100, running=100, completed=0, unassigned=0, percentage=0
        )
        self.assertEqual(
            self.client.get(url, {"production_progress": "NOT_STARTED"}).data["count"], 0
        )
        self.assertEqual(self.client.get(url, {"status": "IN_PROGRESS"}).data["count"], 1)
        running_url = endpoint("assignment-detail", first.pk)
        self.assertEqual(
            self.client.patch(running_url, {"assigned_quantity": "90"}).status_code, 400
        )
        self.cancel(first, 400)
        self.assertEqual(
            self.client.patch(
                endpoint("assignment-detail", second.pk), {"notes": "Pending edit"}
            ).status_code,
            200,
        )
        self.cancel(third)
        self.summary(
            "IN_PROGRESS", pending=60, running=100, completed=0, unassigned=40, percentage=0
        )
        self.transition(first, "complete")
        self.summary(
            "IN_PROGRESS", pending=60, running=0, completed=100, unassigned=40, percentage=50
        )
        third = self.assign("40", self.machine_three)

        self.transition(second, "start")
        self.summary(
            "IN_PROGRESS", pending=40, running=60, completed=100, unassigned=0, percentage=50
        )
        filters = {
            "production_progress": "PARTIALLY_COMPLETED",
            "status": "IN_PROGRESS",
            "machine": self.machine_two.pk,
            "karigar": self.karigar.pk,
            "party": self.entry.party_id,
            "unit": self.entry.unit_id,
            "challan_number": self.entry.challan_number,
            "design_number": self.entry.design_number,
            "assignment_progress": "FULLY_ASSIGNED",
            "search": "Production Textiles",
            "received_date_from": self.entry.received_date.isoformat(),
            "page_size": 1,
        }
        filtered = self.client.get(url, filters).data
        self.assertEqual(filtered["count"], 1)
        self.assertEqual(filtered["results"][0]["completed_quantity"], "100.000")
        self.transition(second, "complete")
        self.summary(
            "IN_PROGRESS", pending=40, running=0, completed=160, unassigned=0, percentage=80
        )
        self.transition(third, "start")
        self.transition(third, "complete")
        self.summary("COMPLETED", pending=0, running=0, completed=200, unassigned=0, percentage=100)
        self.assertEqual(self.client.get(url, filters).data["count"], 0)
        self.assertEqual(
            self.client.get(url, {"production_progress": "FULLY_COMPLETED"}).data["count"], 1
        )

        entry_url = endpoint("entry-detail", self.entry.pk)
        self.assertEqual(self.client.patch(entry_url, {"quantity": "201"}).status_code, 400)
        self.assertEqual(
            self.client.patch(entry_url, {"notes": "Operational note"}).status_code, 200
        )

    def test_master_list_filters_and_multiple_machines_for_one_karigar(self):
        first = self.assign("100")
        second = self.assign("100", self.machine_two)
        for assignment in (first, second):
            self.transition(assignment, "start")
        machines_url = reverse("job_work:machine-list")
        karigars_url = reverse("job_work:karigar-list")
        with CaptureQueriesContext(connection) as few:
            self.client.get(machines_url)
        Machine.objects.create(company=self.entry.company, machine_number="M-04")
        with CaptureQueriesContext(connection) as more:
            self.client.get(machines_url)
        self.assertEqual(len(few), len(more))
        running = self.client.get(
            machines_url, {"production_status": "RUNNING", "is_active": "true"}
        )
        self.assertEqual(running.data["count"], 2)
        idle = self.client.get(machines_url, {"production_status": "IDLE", "search": "M-03"})
        self.assertEqual(idle.data["count"], 1)
        self.assertEqual(idle.data["results"][0]["id"], self.machine_three.pk)
        self.assertEqual(
            self.client.get(machines_url, {"production_status": "BAD"}).status_code, 400
        )
        karigar = self.client.get(karigars_url, {"search": "Ramesh"}).data["results"][0]
        self.assertEqual(karigar["running_assignment_count"], 2)
        self.assertEqual(karigar["current_machine_numbers"], ["M-01", "M-02"])
        self.assertEqual(karigar["current_challan_numbers"], ["00125"])
        self.assertEqual(
            {item["id"] for item in karigar["current_assignments"]}, {first.pk, second.pk}
        )

    def test_permissions_company_isolation_and_read_only_fields(self):
        assignment = self.assign("100")
        for field in ("status", "started_at", "started_by", "completed_at", "completed_by"):
            self.assertEqual(
                self.client.patch(
                    endpoint("assignment-detail", assignment.pk), {field: None}, format="json"
                ).status_code,
                400,
            )
        foreign, foreign_entry, foreign_machine, _ = make_fixture("ProductionForeign")
        accountant = User.objects.create_user(
            email="production-accounts@example.com",
            name="Accountant",
            role=User.Role.ACCOUNTANT,
            company=self.entry.company,
        )
        unassigned = User.objects.create_user(email="production-orphan@example.com", name="Orphan")
        self.transition(assignment, "start")
        for user, error in ((None, 401), (unassigned, 403), (foreign, 404), (accountant, 403)):
            self.client.force_authenticate(user)
            self.transition(assignment, "start", error)
            self.transition(assignment, "complete", error)
        self.assertEqual(self.client.get(endpoint("entry-history", self.entry.pk)).status_code, 200)
        self.assertEqual(
            self.client.get(endpoint("machine-detail", self.machine.pk)).data["production_status"],
            "RUNNING",
        )
        self.client.force_authenticate(foreign)
        self.assertEqual(self.client.get(endpoint("entry-history", self.entry.pk)).status_code, 404)
        foreign_machines = self.client.get(reverse("job_work:machine-list")).data["results"]
        self.assertEqual([machine["id"] for machine in foreign_machines], [foreign_machine.pk])
        self.assertIsNone(foreign_machines[0]["current_assignment"])
        self.assertEqual(
            self.client.get(reverse("job_work:karigar-list")).data["results"][0][
                "current_assignments"
            ],
            [],
        )
        self.assertEqual(
            self.client.get(
                reverse("job_work:entry-list"), {"production_progress": "NOT_STARTED"}
            ).data["results"][0]["id"],
            foreign_entry.pk,
        )
        self.assertEqual(
            self.client.get(
                reverse("job_work:entry-list"),
                {"machine": self.machine.pk, "status": "IN_PROGRESS"},
            ).data["count"],
            0,
        )

    def test_history_failure_rolls_back_transition(self):
        job = self.assign("200")
        with (
            patch(
                "apps.job_work.assignment_services._event",
                side_effect=RuntimeError("History failure"),
            ),
            self.assertRaisesMessage(RuntimeError, "History failure"),
        ):
            start_production(self.entry.pk, job.pk, self.user)
        job.refresh_from_db()
        self.entry.refresh_from_db()
        self.assertEqual(job.status, "ASSIGNED")
        self.assertIsNone(job.started_at)
        self.assertEqual(self.entry.status, "ASSIGNED")
        self.assertEqual(JobWorkHistory.objects.count(), 2)


class ProductionConcurrencyTests(APITransactionTestCase):
    def setUp(self):
        self.assertEqual(connection.vendor, "postgresql")
        self.user, self.entry, self.machine, self.karigar = make_fixture("ProductionConcurrent")
        self.client.force_authenticate(self.user)

    def race(self, *requests):
        barrier = Barrier(len(requests))

        def send(request):
            method, url, data = request
            client = APIClient()
            try:
                client.force_authenticate(User.objects.get(pk=self.user.pk))
                barrier.wait(timeout=10)
                response = getattr(client, method)(url, data, format="json")
                return response.status_code, response.data
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(requests)) as pool:
            results = [pool.submit(send, request) for request in requests]
            return [result.result(timeout=20) for result in results]

    def start(self, assignment):
        response = self.client.post(endpoint("assignment-start-production", assignment.pk))
        self.assertEqual(response.status_code, 200, response.data)

    def test_concurrent_starts_on_same_machine_across_parents(self):
        sibling = JobWorkEntry.objects.get(pk=self.entry.pk)
        sibling.pk = None
        sibling.challan_number = "CONCURRENT"
        sibling.save()
        jobs = [
            allocate(self.user, entry, self.machine, self.karigar, "100")
            for entry in (self.entry, sibling)
        ]
        results = self.race(
            *[("post", endpoint("assignment-start-production", job.pk), {}) for job in jobs]
        )
        self.assertEqual(sorted(code for code, _ in results), [200, 400], results)
        self.assertEqual(JobWorkAssignment.objects.filter(status="IN_PROGRESS").count(), 1)
        self.assertEqual(JobWorkHistory.objects.filter(action_type="PRODUCTION_STARTED").count(), 1)

    def test_simultaneous_completion_updates_parent_once(self):
        other = Machine.objects.create(company=self.entry.company, machine_number="M-02")
        jobs = [
            allocate(self.user, self.entry, machine, self.karigar, "100")
            for machine in (self.machine, other)
        ]
        for job in jobs:
            self.start(job)
        results = self.race(
            *[
                (
                    "post",
                    endpoint("assignment-complete-production", job.pk),
                    {"completion_date": timezone.localdate().isoformat()},
                )
                for job in jobs
            ]
        )
        self.assertEqual([code for code, _ in results], [200, 200], results)
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.status, "COMPLETED")
        self.assertEqual(
            JobWorkHistory.objects.filter(action_type="PRODUCTION_COMPLETED").count(), 2
        )
        self.assertEqual(
            JobWorkHistory.objects.filter(
                action_type="STATUS_CHANGED", new_values__status="COMPLETED"
            ).count(),
            1,
        )

    def test_duplicate_completion_commits_one_event(self):
        job = allocate(self.user, self.entry, self.machine, self.karigar, "200")
        self.start(job)
        request = (
            "post",
            endpoint("assignment-complete-production", job.pk),
            {"completion_date": timezone.localdate().isoformat()},
        )
        results = self.race(request, request)
        self.assertEqual(sorted(code for code, _ in results), [200, 400], results)
        self.assertEqual(
            JobWorkHistory.objects.filter(action_type="PRODUCTION_COMPLETED").count(), 1
        )

    def test_edit_racing_with_start_cannot_change_started_work(self):
        job = allocate(self.user, self.entry, self.machine, self.karigar, "100")
        started, edited = self.race(
            ("post", endpoint("assignment-start-production", job.pk), {}),
            ("patch", endpoint("assignment-detail", job.pk), {"assigned_quantity": "80.000"}),
        )
        self.assertEqual(started[0], 200, started)
        self.assertIn(edited[0], (200, 400), edited)
        job.refresh_from_db()
        self.assertEqual(job.status, "IN_PROGRESS")
        self.assertEqual(job.assigned_quantity, Decimal("80" if edited[0] == 200 else "100"))
        event = JobWorkHistory.objects.get(action_type="PRODUCTION_STARTED")
        self.assertEqual(Decimal(event.new_values["assigned_quantity"]), job.assigned_quantity)

    def test_cancellation_racing_with_start_commits_only_one_transition(self):
        job = allocate(self.user, self.entry, self.machine, self.karigar, "100")
        results = self.race(
            ("post", endpoint("assignment-start-production", job.pk), {}),
            ("post", endpoint("assignment-cancel", job.pk), {}),
        )
        self.assertEqual(sorted(code for code, _ in results), [200, 400], results)
        job.refresh_from_db()
        self.entry.refresh_from_db()
        self.assertIn(job.status, ("IN_PROGRESS", "CANCELLED"))
        self.assertEqual(
            self.entry.status, "IN_PROGRESS" if job.status == "IN_PROGRESS" else "RECEIVED"
        )
        self.assertEqual(
            JobWorkHistory.objects.filter(
                action_type__in=["PRODUCTION_STARTED", "ASSIGNMENT_CANCELLED"]
            ).count(),
            1,
        )

    def test_simultaneous_assignment_requests_share_machine_lock_across_entries(self):
        sibling = JobWorkEntry.objects.get(pk=self.entry.pk)
        sibling.pk = None
        sibling.challan_number = "AUTO-START"
        sibling.save()
        data = {
            "machine": self.machine.pk,
            "karigar": self.karigar.pk,
            "assigned_quantity": "100",
            "assignment_date": timezone.localdate().isoformat(),
        }
        results = self.race(
            *[
                ("post", endpoint("assignment-list", entry.pk), data)
                for entry in (self.entry, sibling)
            ]
        )
        self.assertEqual(sorted(code for code, _ in results), [201, 400], results)
        self.assertEqual(JobWorkAssignment.objects.count(), 1)
        self.assertEqual(JobWorkAssignment.objects.get().status, "IN_PROGRESS")
        self.assertEqual(JobWorkHistory.objects.filter(action_type="PRODUCTION_STARTED").count(), 1)
