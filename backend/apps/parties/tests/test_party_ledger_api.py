"""
Party Ledger API tests: authentication/company isolation (spec §33/§49),
pagination (spec §27), query-param validation (ledger_type/date), and
transaction_type/search filtering (spec §26).
"""

from decimal import Decimal

from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.companies.models import Company
from apps.items.models import Item, ItemCategory, Unit
from apps.parties.models import Party
from apps.payments.models import PaymentIn
from apps.payments.services import create_payment_in, receive_payment_in
from apps.purchases.models import PurchaseBill
from apps.purchases.services import apply_calculated_items as apply_bill_items
from apps.purchases.services import finalize_bill, generate_bill_number
from apps.sales.models import SalesInvoice
from apps.sales.services import apply_calculated_items as apply_invoice_items
from apps.sales.services import finalize_invoice, generate_invoice_number
from apps.users.models import User


class PartyLedgerApiTestCase(APITestCase):
    def setUp(self) -> None:
        self.company = Company.objects.create(name="Munshi Test Co")
        self.other_company = Company.objects.create(name="Another Co")

        self.user = User.objects.create_user(
            email="owner@example.com", password="Str0ng-Passw0rd!", company=self.company
        )
        self.other_user = User.objects.create_user(
            email="other@example.com", password="Str0ng-Passw0rd!", company=self.other_company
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
            company=self.company, name="ABC Sarees", party_type=Party.PartyType.CUSTOMER
        )
        self.both_party = Party.objects.create(
            company=self.company, name="Both Co", party_type=Party.PartyType.BOTH
        )
        self.other_company_customer = Party.objects.create(
            company=self.other_company, name="Other Co Customer", party_type=Party.PartyType.CUSTOMER
        )

        self.client.force_authenticate(user=self.user)

    def ledger_url(self, pk: int) -> str:
        return reverse("parties:party-ledger", args=[pk])

    def ledger_summary_url(self, pk: int) -> str:
        return reverse("parties:party-ledger-summary", args=[pk])

    def _invoice(self, party: Party, *, amount: Decimal) -> SalesInvoice:
        invoice = SalesInvoice.objects.create(
            company=party.company,
            invoice_number=generate_invoice_number(party.company),
            party=party,
            invoice_date=timezone.localdate(),
            due_date=timezone.localdate(),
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

    def _bill(self, party: Party, *, amount: Decimal) -> PurchaseBill:
        bill = PurchaseBill.objects.create(
            company=party.company,
            bill_number=generate_bill_number(party.company),
            party=party,
            bill_date=timezone.localdate(),
            due_date=timezone.localdate(),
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


class LedgerTypeResolutionTests(PartyLedgerApiTestCase):
    def test_both_party_requires_ledger_type(self) -> None:
        response = self.client.get(self.ledger_url(self.both_party.id))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("ledger_type", response.data["error"]["details"])

    def test_both_party_accepts_customer(self) -> None:
        response = self.client.get(self.ledger_url(self.both_party.id), {"ledger_type": "CUSTOMER"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_both_party_accepts_supplier(self) -> None:
        response = self.client.get(self.ledger_url(self.both_party.id), {"ledger_type": "SUPPLIER"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_customer_only_party_defaults_to_customer(self) -> None:
        response = self.client.get(self.ledger_url(self.customer.id))
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_customer_only_party_rejects_supplier_ledger_type(self) -> None:
        response = self.client.get(self.ledger_url(self.customer.id), {"ledger_type": "SUPPLIER"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_invalid_from_date_rejected(self) -> None:
        response = self.client.get(self.ledger_url(self.customer.id), {"from_date": "not-a-date"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class PaginationTests(PartyLedgerApiTestCase):
    def test_paginated_envelope_and_stable_balance_across_pages(self) -> None:
        for _ in range(5):
            self._invoice(self.customer, amount=Decimal("1000.00"))

        response = self.client.get(self.ledger_url(self.customer.id), {"page_size": 2, "page": 2})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 6)  # opening + 5 invoices
        self.assertEqual(len(response.data["results"]), 2)
        # Page 2 (rows at index 2-3 of the full 6-row list: opening +
        # 5 invoices) must still show the correct cumulative balance, not
        # one computed from only what's visible on this page.
        self.assertEqual(response.data["results"][0]["balance"], "2000.00")
        self.assertEqual(response.data["results"][1]["balance"], "3000.00")


class FilterTests(PartyLedgerApiTestCase):
    def test_transaction_type_filter_keeps_opening_balance_and_real_balances(self) -> None:
        invoice = self._invoice(self.customer, amount=Decimal("10000.00"))
        payment = create_payment_in(
            company=self.company,
            created_by=self.user,
            party=self.customer,
            payment_date=timezone.localdate(),
            amount=Decimal("4000.00"),
            payment_mode=PaymentIn.PaymentMode.OTHER,
            reference_number="",
            notes="",
            allocations=[{"invoice": invoice, "amount": Decimal("4000.00")}],
        )
        receive_payment_in(payment)

        response = self.client.get(
            self.ledger_url(self.customer.id), {"transaction_type": "PAYMENT_IN"}
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        types = {row["entry_type"] for row in response.data["results"]}
        self.assertEqual(types, {"OPENING_BALANCE", "PAYMENT_IN"})
        payment_row = next(r for r in response.data["results"] if r["entry_type"] == "PAYMENT_IN")
        # Balance still reflects the invoice that's filtered out of view.
        self.assertEqual(payment_row["balance"], "6000.00")

    def test_search_by_transaction_number(self) -> None:
        invoice = self._invoice(self.customer, amount=Decimal("10000.00"))

        response = self.client.get(self.ledger_url(self.customer.id), {"search": invoice.invoice_number})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        numbers = {row["transaction_number"] for row in response.data["results"] if row["transaction_number"]}
        self.assertEqual(numbers, {invoice.invoice_number})


class ReferenceNavigationTests(PartyLedgerApiTestCase):
    def test_sales_invoice_entry_carries_reference_id(self) -> None:
        invoice = self._invoice(self.customer, amount=Decimal("10000.00"))

        response = self.client.get(self.ledger_url(self.customer.id))
        row = next(r for r in response.data["results"] if r["entry_type"] == "SALES_INVOICE")
        self.assertEqual(row["reference_type"], "SALES_INVOICE")
        self.assertEqual(row["reference_id"], invoice.id)


class CompanyIsolationTests(PartyLedgerApiTestCase):
    """Spec §33/§49."""

    def test_cannot_view_another_companys_party_ledger(self) -> None:
        response = self.client.get(self.ledger_url(self.other_company_customer.id))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_cannot_view_another_companys_party_ledger_summary(self) -> None:
        response = self.client.get(self.ledger_summary_url(self.other_company_customer.id))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_other_companys_transactions_never_leak_into_search(self) -> None:
        # Numbering restarts per company, so the two invoices legitimately
        # share the same number (e.g. both "INV-0001") — isolation is
        # proven by reference_id/amount, not by the number differing.
        self._invoice(self.other_company_customer, amount=Decimal("99999.00"))
        my_invoice = self._invoice(self.customer, amount=Decimal("10000.00"))

        response = self.client.get(self.ledger_url(self.customer.id))
        invoice_rows = [row for row in response.data["results"] if row["entry_type"] == "SALES_INVOICE"]
        self.assertEqual(len(invoice_rows), 1)
        self.assertEqual(invoice_rows[0]["reference_id"], my_invoice.id)
        self.assertEqual(invoice_rows[0]["debit_amount"], "10000.00")

    def test_unauthenticated_request_rejected(self) -> None:
        self.client.force_authenticate(user=None)
        response = self.client.get(self.ledger_url(self.customer.id))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
