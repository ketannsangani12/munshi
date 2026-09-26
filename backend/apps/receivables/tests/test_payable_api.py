"""
Payable API tests — the Purchase Bill mirror of test_receivable_api.py.
"""

from datetime import date
from decimal import Decimal

from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.companies.models import Company
from apps.items.models import Item, ItemCategory, Unit
from apps.parties.models import Party
from apps.purchases.models import PurchaseBill
from apps.purchases.services import apply_calculated_items as apply_bill_items
from apps.purchases.services import finalize_bill, generate_bill_number
from apps.users.models import User


class PayableApiTestCase(APITestCase):
    def setUp(self) -> None:
        self.company = Company.objects.create(name="Munshi Test Co")
        self.other_company = Company.objects.create(name="Another Co")

        self.user = User.objects.create_user(
            email="owner@example.com", password="Str0ng-Passw0rd!", company=self.company
        )

        self.category = ItemCategory.objects.get(company=self.company, name="Chundadi")
        self.unit = Unit.objects.get(company=self.company, name="Piece")
        self.item = Item.objects.create(
            company=self.company,
            name="Thread A",
            item_type=Item.ItemType.MATERIAL,
            category=self.category,
            unit=self.unit,
            sale_price=Decimal("1000.00"),
            purchase_price=Decimal("800.00"),
            gst_rate=Decimal("0"),
        )
        self.supplier = Party.objects.create(
            company=self.company, name="XYZ Textiles", party_type=Party.PartyType.SUPPLIER
        )
        self.other_company_supplier = Party.objects.create(
            company=self.other_company, name="Other Co Supplier", party_type=Party.PartyType.SUPPLIER
        )

        self.client.force_authenticate(user=self.user)

    def list_url(self) -> str:
        return reverse("payables:payable-list")

    def summary_url(self) -> str:
        return reverse("payables:payable-summary")

    def suppliers_url(self) -> str:
        return reverse("payables:payable-suppliers")

    def _bill(self, party: Party, *, amount: Decimal, due_date=None) -> PurchaseBill:
        bill = PurchaseBill.objects.create(
            company=party.company,
            bill_number=generate_bill_number(party.company),
            party=party,
            bill_date=timezone.localdate(),
            due_date=due_date or timezone.localdate(),
            tax_mode=PurchaseBill.TaxMode.NO_TAX,
        )
        apply_bill_items(
            bill,
            [
                {
                    "item_id": self.item.id,
                    "item_name": self.item.name,
                    "item_code": self.item.item_code,
                    "hsn_sac": self.item.hsn_sac,
                    "unit_name": self.unit.name,
                    "description": "",
                    "quantity": Decimal("1"),
                    "rate": amount,
                    "discount_type": "PERCENTAGE",
                    "discount_value": Decimal("0"),
                    "gst_rate": Decimal("0"),
                }
            ],
        )
        finalize_bill(bill)
        return bill


class ListApiTests(PayableApiTestCase):
    def test_list_returns_open_bill(self) -> None:
        bill = self._bill(self.supplier, amount=Decimal("20000.00"))
        response = self.client.get(self.list_url())
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        row = response.data["results"][0]
        self.assertEqual(row["id"], bill.id)
        self.assertEqual(row["outstanding"], "20000.00")
        self.assertEqual(row["supplier_name"], self.supplier.name)

    def test_supplier_filter(self) -> None:
        other_supplier = Party.objects.create(
            company=self.company, name="Other", party_type=Party.PartyType.SUPPLIER
        )
        self._bill(self.supplier, amount=Decimal("20000.00"))
        self._bill(other_supplier, amount=Decimal("5000.00"))

        response = self.client.get(self.list_url(), {"supplier": self.supplier.id})
        self.assertEqual(response.data["count"], 1)

    def test_aging_bucket_filter(self) -> None:
        self._bill(self.supplier, amount=Decimal("10000.00"), due_date=date(2026, 9, 18))
        self._bill(self.supplier, amount=Decimal("5000.00"), due_date=date(2026, 10, 1))

        response = self.client.get(
            self.list_url(), {"as_of_date": "2026-09-25", "aging_bucket": "OVERDUE_1_30"}
        )
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["outstanding"], "10000.00")

    def test_due_status_overdue_filter(self) -> None:
        self._bill(self.supplier, amount=Decimal("10000.00"), due_date=date(2026, 9, 18))
        self._bill(self.supplier, amount=Decimal("5000.00"), due_date=date(2026, 10, 1))

        response = self.client.get(
            self.list_url(), {"as_of_date": "2026-09-25", "due_status": "OVERDUE"}
        )
        self.assertEqual(response.data["count"], 1)

    def test_search_by_bill_number(self) -> None:
        bill = self._bill(self.supplier, amount=Decimal("20000.00"))
        response = self.client.get(self.list_url(), {"search": bill.bill_number})
        self.assertEqual(response.data["count"], 1)


class SummaryApiTests(PayableApiTestCase):
    def test_summary_reconciles(self) -> None:
        self._bill(self.supplier, amount=Decimal("10000.00"), due_date=date(2026, 9, 18))
        self._bill(self.supplier, amount=Decimal("5000.00"), due_date=date(2026, 10, 1))

        response = self.client.get(self.summary_url(), {"as_of_date": "2026-09-25"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data
        total = Decimal(data["total_payable"])
        parts = Decimal(data["not_due"]) + Decimal(data["due_today"]) + Decimal(data["overdue"])
        self.assertEqual(total, parts)
        self.assertEqual(total, Decimal("15000.00"))

    def test_summary_scoped_to_supplier(self) -> None:
        other_supplier = Party.objects.create(
            company=self.company, name="Other", party_type=Party.PartyType.SUPPLIER
        )
        self._bill(self.supplier, amount=Decimal("10000.00"))
        self._bill(other_supplier, amount=Decimal("5000.00"))

        response = self.client.get(self.summary_url(), {"supplier": self.supplier.id})
        self.assertEqual(response.data["total_payable"], "10000.00")


class SupplierListApiTests(PayableApiTestCase):
    def test_supplier_wise_list(self) -> None:
        self._bill(self.supplier, amount=Decimal("20000.00"))
        response = self.client.get(self.suppliers_url())
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        row = response.data["results"][0]
        self.assertEqual(row["party_id"], self.supplier.id)
        self.assertEqual(row["total_outstanding"], "20000.00")


class CompanyIsolationTests(PayableApiTestCase):
    """Spec §48."""

    def test_list_never_includes_other_companys_bills(self) -> None:
        self._bill(self.other_company_supplier, amount=Decimal("99999.00"))
        response = self.client.get(self.list_url())
        self.assertEqual(response.data["count"], 0)

    def test_summary_never_includes_other_companys_bills(self) -> None:
        self._bill(self.other_company_supplier, amount=Decimal("99999.00"))
        response = self.client.get(self.summary_url())
        self.assertEqual(response.data["total_payable"], "0.00")

    def test_unauthenticated_request_rejected(self) -> None:
        self.client.force_authenticate(user=None)
        response = self.client.get(self.list_url())
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
