from datetime import timedelta
from decimal import Decimal

from django.db.models.deletion import ProtectedError
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.banking.models import BankAccount
from apps.banking.services import get_account_balance
from apps.companies.models import Company
from apps.expenses.models import Expense
from apps.inventory.models import StockAdjustment, StockMovement
from apps.items.models import Item, ItemCategory, Unit
from apps.job_work.models import JobWorkEntry
from apps.parties.models import Party
from apps.parties.services import get_party_ledger_summary
from apps.payments.models import PaymentIn, PaymentOut
from apps.purchases.models import PurchaseBill
from apps.sales.models import SalesInvoice
from apps.users.models import User


class JobWorkEntryApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.company = Company.objects.create(name="Embroidery Unit")
        cls.other_company = Company.objects.create(name="Other Unit")
        cls.user = User.objects.create_user(
            email="operator@example.com", name="Operator", company=cls.company
        )
        cls.unassigned = User.objects.create_user(email="unassigned@example.com", name="Unassigned")
        cls.party = Party.objects.create(
            company=cls.company,
            name="ABC Textiles",
            party_type=Party.PartyType.CUSTOMER,
            opening_balance=Decimal("210.00"),
            opening_balance_type=Party.OpeningBalanceType.RECEIVABLE,
        )
        cls.second_party = Party.objects.create(
            company=cls.company, name="A Supplier", party_type=Party.PartyType.SUPPLIER
        )
        cls.foreign_party = Party.objects.create(
            company=cls.other_company, name="Private Textiles", party_type=Party.PartyType.CUSTOMER
        )
        cls.piece = Unit.objects.get(company=cls.company, name="Piece")
        cls.meter = Unit.objects.get(company=cls.company, name="Meter")
        cls.bundle = Unit.objects.create(company=cls.company, name="Bundle", short_name="bdl")
        cls.foreign_unit = Unit.objects.get(company=cls.other_company, name="Piece")
        cls.today = timezone.localdate()
        cls.entry = JobWorkEntry.objects.create(
            company=cls.company,
            party=cls.party,
            unit=cls.piece,
            challan_number="CH-00125",
            design_number="DES-001",
            quantity=100,
            received_date=cls.today - timedelta(days=5),
        )
        cls.foreign_entry = JobWorkEntry.objects.create(
            company=cls.other_company,
            party=cls.foreign_party,
            unit=cls.foreign_unit,
            challan_number=cls.entry.challan_number,
            design_number=cls.entry.design_number,
            quantity=20,
            received_date=cls.today,
        )

    def setUp(self):
        self.client.force_authenticate(self.user)
        self.url = reverse("job_work:entry-list")

    def detail(self, entry=None):
        return reverse("job_work:entry-detail", args=[(entry or self.entry).pk])

    def payload(self, **overrides):
        return {
            "party": self.party.pk,
            "challan_number": "00125",
            "design_number": "00031",
            "quantity": "12.000",
            "unit": self.piece.pk,
            "received_date": self.today.isoformat(),
            **overrides,
        }

    def create_entry(self, **overrides):
        return self.client.post(self.url, self.payload(**overrides), format="json")

    def assert_field_error(self, response, field):
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn(field, response.data["error"]["details"])

    def test_create_sets_received_and_audit_and_preserves_text_identifiers(self):
        result = self.create_entry(
            challan_number=" 00125 ",
            design_number=" 00031 ",
            company=self.other_company.pk,
            company_id=self.other_company.pk,
            created_by=self.unassigned.pk,
        )
        self.assertEqual(result.status_code, 201, result.data)
        self.assertEqual(result.data["status"], "RECEIVED")
        self.assertEqual(result.data["challan_number"], "00125")
        self.assertEqual(result.data["design_number"], "00031")
        self.assertEqual(result.data["party_name"], self.party.name)
        self.assertEqual(result.data["unit_name"], self.piece.name)
        self.assertEqual(result.data["quantity"], "12.000")
        self.assertEqual(result.data["notes"], "")
        self.assertEqual(result.data["created_by"], self.user.pk)
        self.assertEqual(result.data["created_by_name"], self.user.name)
        self.assertTrue(result.data["created_at"])
        self.assertTrue(result.data["updated_at"])
        self.assertEqual(JobWorkEntry.objects.get(pk=result.data["id"]).company_id, self.company.pk)

    def test_required_fields(self):
        for field in (
            "party",
            "challan_number",
            "design_number",
            "received_date",
            "quantity",
            "unit",
        ):
            with self.subTest(field=field):
                payload = self.payload()
                payload.pop(field)
                self.assert_field_error(self.client.post(self.url, payload, format="json"), field)

    def test_number_validation_and_alphanumeric_challan_and_design(self):
        for field in ("challan_number", "design_number"):
            for value in ("", "  \n\t ", "A" * 101):
                with self.subTest(field=field, value=value):
                    self.assert_field_error(self.create_entry(**{field: value}), field)
        result = self.create_entry(challan_number=" 2026/1052-A ", design_number=" DES-001 ")
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.data["challan_number"], "2026/1052-A")
        self.assertEqual(result.data["design_number"], "DES-001")

    def test_quantity_is_positive_and_limited_to_existing_three_decimal_precision(self):
        for unit in (self.piece, self.bundle, self.meter):
            for value in ("0", "-1", "1.2345", "ABC", "NaN", "100000000000.000"):
                with self.subTest(unit=unit.name, value=value):
                    self.assert_field_error(
                        self.create_entry(unit=unit.pk, quantity=value), "quantity"
                    )
            response = self.create_entry(unit=unit.pk, quantity="0.123")
            self.assertEqual(response.status_code, 201, response.data)
            self.assertEqual(response.data["quantity"], "0.123")

    def test_received_date_allows_backdating_and_rejects_future_and_invalid_dates(self):
        historic = (self.today - timedelta(days=365)).isoformat()
        result = self.create_entry(received_date=historic)
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.data["received_date"], historic)
        for date in ("2026-02-31", (self.today + timedelta(days=1)).isoformat()):
            self.assert_field_error(self.create_entry(received_date=date), "received_date")

    def test_status_is_read_only_and_later_statuses_lock_edits(self):
        self.assert_field_error(self.create_entry(status="ASSIGNED"), "status")
        self.assert_field_error(
            self.client.patch(self.detail(), {"status": "COMPLETED"}, format="json"), "status"
        )
        for status in JobWorkEntry.Status.values:
            if status == JobWorkEntry.Status.RECEIVED:
                continue
            with self.subTest(status=status):
                JobWorkEntry.objects.filter(pk=self.entry.pk).update(status=status)
                self.assert_field_error(
                    self.client.patch(self.detail(), {"notes": "Cannot edit"}, format="json"),
                    "non_field_errors",
                )
                self.assertEqual(self.client.get(self.detail()).data["status"], status)

    def test_repeat_challans_and_identical_batches_keep_separate_ids(self):
        results = [
            self.create_entry(),
            self.create_entry(),
            self.create_entry(design_number="1257"),
            self.create_entry(party=self.second_party.pk),
        ]
        for result in results:
            self.assertEqual(result.status_code, 201, result.data)
        ids = [result.data["id"] for result in results]
        self.assertEqual(len(set(ids)), 4)
        all_matches = self.client.get(self.url, {"search": "00125", "challan_number": "00125"})
        self.assertCountEqual([row["id"] for row in all_matches.data["results"]], ids)
        same_party = self.client.get(self.url, {"party": self.party.pk, "challan_number": "00125"})
        self.assertCountEqual([row["id"] for row in same_party.data["results"]], ids[:3])

    def test_received_entry_can_be_retrieved_and_updated(self):
        self.assertEqual(self.client.get(self.detail()).data["design_number"], "DES-001")
        result = self.client.patch(
            self.detail(),
            {
                "party": self.second_party.pk,
                "unit": self.meter.pk,
                "quantity": "12.500",
                "challan_number": "CH-99",
                "design_number": " 0099 ",
                "notes": "Backdated",
                "received_date": self.today.isoformat(),
                "company_id": self.other_company.pk,
            },
            format="json",
        )
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(result.data["party"], self.second_party.pk)
        self.assertEqual(result.data["quantity"], "12.500")
        self.assertEqual(result.data["design_number"], "0099")
        self.assertEqual(result.data["status"], "RECEIVED")
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.company_id, self.company.pk)
        self.assertEqual(self.entry.challan_number, "CH-99")
        self.assertEqual(
            self.client.put(self.detail(), self.payload(), format="json").status_code, 200
        )

    def test_search_combines_with_exact_case_insensitive_filters(self):
        self.create_entry(challan_number="CH-00125-A", design_number="DES-001X")
        for term in ("abc textiles", "ch-00125", "des-001"):
            with self.subTest(term=term):
                response = self.client.get(
                    self.url,
                    {
                        "search": term,
                        "challan_number": " ch-00125 ",
                        "design_number": "des-001",
                        "party": self.party.pk,
                        "unit": self.piece.pk,
                        "status": "RECEIVED",
                    },
                )
                self.assertEqual(response.status_code, 200, response.data)
                self.assertEqual([row["id"] for row in response.data["results"]], [self.entry.pk])
        for filters in (
            {"party": self.second_party.pk},
            {"unit": self.meter.pk},
            {"status": "ASSIGNED"},
        ):
            self.assertEqual(self.client.get(self.url, filters).data["count"], 0)

    def test_date_range_is_inclusive_and_invalid_dates_or_ranges_are_rejected(self):
        bounds = (self.entry.received_date.isoformat(), self.today.isoformat())
        current = self.create_entry().data["id"]
        self.create_entry(received_date=(self.entry.received_date - timedelta(days=1)).isoformat())
        response = self.client.get(
            self.url, {"received_date_from": bounds[0], "received_date_to": bounds[1]}
        )
        self.assertCountEqual(
            [row["id"] for row in response.data["results"]], [self.entry.pk, current]
        )
        self.assert_field_error(
            self.client.get(
                self.url, {"received_date_from": bounds[1], "received_date_to": bounds[0]}
            ),
            "received_date_to",
        )
        self.assert_field_error(
            self.client.get(self.url, {"received_date_from": "2026-02-31"}), "received_date_from"
        )

    def test_pagination_and_deterministic_ordering(self):
        first = self.create_entry().data["id"]
        second = self.create_entry().data["id"]
        third = self.create_entry().data["id"]
        JobWorkEntry.objects.filter(pk__in=[first, second]).update(created_at=self.entry.created_at)
        for page, pk in enumerate((third, second, first, self.entry.pk), start=1):
            response = self.client.get(self.url, {"page": page, "page_size": 1})
            self.assertEqual(response.data["count"], 4)
            self.assertEqual(response.data["results"][0]["id"], pk)
        response = self.client.get(self.url, {"ordering": "received_date", "page_size": 1})
        self.assertEqual(response.data["results"][0]["id"], self.entry.pk)

    def test_authentication_and_company_membership(self):
        for user, status in ((None, 401), (self.unassigned, 403)):
            with self.subTest(user=user):
                self.client.force_authenticate(user)
                self.assertEqual(self.client.get(self.url).status_code, status)
                self.assertEqual(self.create_entry().status_code, status)
                self.assertEqual(self.client.get(self.detail()).status_code, status)
                self.assertEqual(
                    self.client.patch(self.detail(), {"notes": ""}).status_code, status
                )

    def test_cross_company_parties_units_and_entries_are_rejected(self):
        for field, value in (("party", self.foreign_party.pk), ("unit", self.foreign_unit.pk)):
            with self.subTest(field=field):
                self.assert_field_error(self.create_entry(**{field: value}), field)
                self.assert_field_error(
                    self.client.patch(self.detail(), {field: value}, format="json"), field
                )
        foreign_url = self.detail(self.foreign_entry)
        self.assertEqual(self.client.get(foreign_url).status_code, 404)
        self.assertEqual(
            self.client.patch(foreign_url, {"notes": "Attempt"}, format="json").status_code, 404
        )
        self.assertEqual(self.client.get(self.url, {"search": "Private Textiles"}).data["count"], 0)
        self.assertEqual(
            self.client.get(self.url, {"party": self.foreign_party.pk}).data["count"], 0
        )
        scoped = self.client.get(self.url, {"challan_number": self.foreign_entry.challan_number})
        self.assertEqual([row["id"] for row in scoped.data["results"]], [self.entry.pk])

    def test_inactive_reference_can_be_retained_but_cannot_be_selected_for_a_new_entry(self):
        Party.objects.filter(pk=self.party.pk).update(is_active=False)
        Unit.objects.filter(pk=self.piece.pk).update(is_active=False)
        self.assert_field_error(self.create_entry(), "party")
        self.assert_field_error(self.create_entry(party=self.second_party.pk), "unit")
        response = self.client.patch(self.detail(), self.payload(), format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["party_name"], self.party.name)
        self.assertEqual(response.data["unit_name"], self.piece.name)

    def test_entries_cannot_be_deleted_and_protect_party_and_unit(self):
        self.assertEqual(self.client.delete(self.detail()).status_code, 405)
        for obj, route in ((self.party, "parties:party-detail"), (self.piece, "items:unit-detail")):
            with self.subTest(route=route):
                response = self.client.delete(reverse(route, args=[obj.pk]))
                self.assert_field_error(response, "non_field_errors")
                with self.assertRaises(ProtectedError):
                    obj.delete()

    def test_create_and_update_have_no_accounting_or_inventory_impact(self):
        models = (
            SalesInvoice,
            PurchaseBill,
            PaymentIn,
            PaymentOut,
            Expense,
            StockMovement,
            StockAdjustment,
        )
        counts = {model: model.objects.count() for model in models}
        ledger = get_party_ledger_summary(self.party, "CUSTOMER")
        cash = BankAccount.objects.create(
            company=self.company,
            account_name="Cash",
            account_type=BankAccount.AccountType.CASH,
            opening_balance=Decimal("300.00"),
        )
        balance = get_account_balance(cash)
        item = Item.objects.create(
            company=self.company,
            name="Owned Fabric",
            item_type=Item.ItemType.PRODUCT,
            category=ItemCategory.objects.filter(company=self.company).first(),
            unit=self.piece,
            track_inventory=True,
            current_stock=Decimal("5.000"),
        )
        created = self.create_entry()
        self.assertEqual(created.status_code, 201)
        updated = self.client.patch(
            reverse("job_work:entry-detail", args=[created.data["id"]]),
            {"quantity": "999.999", "unit": self.meter.pk},
            format="json",
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual({model: model.objects.count() for model in models}, counts)
        self.assertEqual(get_party_ledger_summary(self.party, "CUSTOMER"), ledger)
        self.assertEqual(get_account_balance(cash), balance)
        item.refresh_from_db()
        self.assertEqual(item.current_stock, Decimal("5.000"))
