"""
Receivable API tests: authentication/company isolation (spec §48),
pagination, query-param filters (customer/aging_bucket/due_status/
as_of_date/search), and the default as_of_date (spec §9).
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
from apps.sales.models import SalesInvoice
from apps.sales.services import apply_calculated_items as apply_invoice_items
from apps.sales.services import finalize_invoice, generate_invoice_number
from apps.users.models import User


class ReceivableApiTestCase(APITestCase):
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
            name="Saree A",
            item_type=Item.ItemType.PRODUCT,
            category=self.category,
            unit=self.unit,
            sale_price=Decimal("1000.00"),
            purchase_price=Decimal("800.00"),
            gst_rate=Decimal("0"),
        )
        self.customer = Party.objects.create(
            company=self.company, name="ABC Traders", party_type=Party.PartyType.CUSTOMER
        )
        self.other_company_customer = Party.objects.create(
            company=self.other_company, name="Other Co Customer", party_type=Party.PartyType.CUSTOMER
        )

        self.client.force_authenticate(user=self.user)

    def list_url(self) -> str:
        return reverse("receivables:receivable-list")

    def summary_url(self) -> str:
        return reverse("receivables:receivable-summary")

    def customers_url(self) -> str:
        return reverse("receivables:receivable-customers")

    def _invoice(self, party: Party, *, amount: Decimal, due_date=None) -> SalesInvoice:
        invoice = SalesInvoice.objects.create(
            company=party.company,
            invoice_number=generate_invoice_number(party.company),
            party=party,
            invoice_date=timezone.localdate(),
            due_date=due_date or timezone.localdate(),
            tax_mode=SalesInvoice.TaxMode.NO_TAX,
        )
        apply_invoice_items(
            invoice,
            [
                {
                    "item_id": self.item.id,
                    "item_name": self.item.name,
                    "item_code": self.item.item_code,
                    "hsn_sac": self.item.hsn_sac,
                    "unit": self.unit.name,
                    "description": "",
                    "quantity": Decimal("1"),
                    "rate": amount,
                    "discount_type": "PERCENTAGE",
                    "discount_value": Decimal("0"),
                    "gst_rate": Decimal("0"),
                }
            ],
        )
        finalize_invoice(invoice)
        return invoice


class ListApiTests(ReceivableApiTestCase):
    def test_list_returns_open_invoice(self) -> None:
        invoice = self._invoice(self.customer, amount=Decimal("10000.00"))
        response = self.client.get(self.list_url())
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        row = response.data["results"][0]
        self.assertEqual(row["id"], invoice.id)
        self.assertEqual(row["outstanding"], "10000.00")
        self.assertEqual(row["customer_name"], self.customer.name)

    def test_default_as_of_date_is_today(self) -> None:
        self._invoice(self.customer, amount=Decimal("10000.00"), due_date=timezone.localdate())
        response = self.client.get(self.list_url())
        self.assertEqual(response.data["results"][0]["aging_bucket"], "DUE_TODAY")

    def test_customer_filter(self) -> None:
        other_customer = Party.objects.create(
            company=self.company, name="Other", party_type=Party.PartyType.CUSTOMER
        )
        self._invoice(self.customer, amount=Decimal("10000.00"))
        self._invoice(other_customer, amount=Decimal("5000.00"))

        response = self.client.get(self.list_url(), {"customer": self.customer.id})
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["customer_name"], self.customer.name)

    def test_aging_bucket_filter(self) -> None:
        self._invoice(self.customer, amount=Decimal("10000.00"), due_date=date(2026, 9, 20))
        self._invoice(self.customer, amount=Decimal("5000.00"), due_date=date(2026, 10, 1))

        response = self.client.get(
            self.list_url(), {"as_of_date": "2026-09-25", "aging_bucket": "OVERDUE_1_30"}
        )
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["outstanding"], "10000.00")

    def test_due_status_overdue_filter(self) -> None:
        self._invoice(self.customer, amount=Decimal("10000.00"), due_date=date(2026, 9, 20))
        self._invoice(self.customer, amount=Decimal("5000.00"), due_date=date(2026, 10, 1))

        response = self.client.get(
            self.list_url(), {"as_of_date": "2026-09-25", "due_status": "OVERDUE"}
        )
        self.assertEqual(response.data["count"], 1)

    def test_invalid_as_of_date_rejected(self) -> None:
        response = self.client.get(self.list_url(), {"as_of_date": "not-a-date"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_search_by_invoice_number(self) -> None:
        invoice = self._invoice(self.customer, amount=Decimal("10000.00"))
        response = self.client.get(self.list_url(), {"search": invoice.invoice_number})
        self.assertEqual(response.data["count"], 1)

    def test_pagination_envelope(self) -> None:
        for i in range(3):
            self._invoice(self.customer, amount=Decimal(f"{1000 * (i + 1)}.00"))
        response = self.client.get(self.list_url(), {"page_size": 2})
        self.assertEqual(response.data["count"], 3)
        self.assertEqual(len(response.data["results"]), 2)


class SummaryApiTests(ReceivableApiTestCase):
    def test_summary_reconciles(self) -> None:
        self._invoice(self.customer, amount=Decimal("10000.00"), due_date=date(2026, 9, 20))
        self._invoice(self.customer, amount=Decimal("5000.00"), due_date=date(2026, 10, 1))

        response = self.client.get(self.summary_url(), {"as_of_date": "2026-09-25"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data
        total = Decimal(data["total_receivable"])
        parts = Decimal(data["not_due"]) + Decimal(data["due_today"]) + Decimal(data["overdue"])
        self.assertEqual(total, parts)
        self.assertEqual(total, Decimal("15000.00"))

    def test_summary_scoped_to_customer(self) -> None:
        other_customer = Party.objects.create(
            company=self.company, name="Other", party_type=Party.PartyType.CUSTOMER
        )
        self._invoice(self.customer, amount=Decimal("10000.00"))
        self._invoice(other_customer, amount=Decimal("5000.00"))

        response = self.client.get(self.summary_url(), {"customer": self.customer.id})
        self.assertEqual(response.data["total_receivable"], "10000.00")


class CustomerListApiTests(ReceivableApiTestCase):
    def test_customer_wise_list(self) -> None:
        self._invoice(self.customer, amount=Decimal("10000.00"))
        response = self.client.get(self.customers_url())
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        row = response.data["results"][0]
        self.assertEqual(row["party_id"], self.customer.id)
        self.assertEqual(row["total_outstanding"], "10000.00")


class CompanyIsolationTests(ReceivableApiTestCase):
    """Spec §48."""

    def test_list_never_includes_other_companys_invoices(self) -> None:
        self._invoice(self.other_company_customer, amount=Decimal("99999.00"))
        response = self.client.get(self.list_url())
        self.assertEqual(response.data["count"], 0)

    def test_customer_filter_across_company_returns_empty(self) -> None:
        self._invoice(self.other_company_customer, amount=Decimal("99999.00"))
        response = self.client.get(self.list_url(), {"customer": self.other_company_customer.id})
        self.assertEqual(response.data["count"], 0)

    def test_summary_never_includes_other_companys_invoices(self) -> None:
        self._invoice(self.other_company_customer, amount=Decimal("99999.00"))
        response = self.client.get(self.summary_url())
        self.assertEqual(response.data["total_receivable"], "0.00")

    def test_unauthenticated_request_rejected(self) -> None:
        self.client.force_authenticate(user=None)
        response = self.client.get(self.list_url())
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
