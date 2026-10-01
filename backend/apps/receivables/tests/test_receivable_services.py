"""
Receivable service-level tests — spec §52/§54-58/§61-64. Uses the real
finalize/receive/record/cancel lifecycle functions of every source module
(never pokes ``status`` directly), exactly like
apps/parties/tests/test_party_ledger_services.py.
"""

from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from apps.companies.models import Company
from apps.credit_notes.models import CreditNote
from apps.credit_notes.services import apply_calculated_items as apply_credit_note_items
from apps.credit_notes.services import (
    cancel_credit_note,
    generate_credit_note_number,
    record_credit_note,
)
from apps.items.models import Item, ItemCategory, Unit
from apps.parties.models import Party
from apps.parties.services import get_party_ledger_entries
from apps.payments.services import cancel_payment_in, create_payment_in, receive_payment_in
from apps.receivables.services import (
    AgingBucket,
    calculate_days_overdue,
    get_aging_bucket,
    get_receivable_customers,
    get_receivable_queryset,
    get_receivable_summary,
)
from apps.sales.models import SalesInvoice
from apps.sales.services import apply_calculated_items as apply_invoice_items
from apps.sales.services import cancel_invoice, finalize_invoice, generate_invoice_number
from apps.users.models import User


class ReceivableTestBase(TestCase):
    def setUp(self) -> None:
        self.company = Company.objects.create(name="Munshi Test Co")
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

    def _invoice(self, party: Party, *, amount: Decimal, invoice_date=None, due_date=None) -> SalesInvoice:
        invoice = SalesInvoice.objects.create(
            company=self.company,
            invoice_number=generate_invoice_number(self.company),
            party=party,
            invoice_date=invoice_date or timezone.localdate(),
            due_date=due_date or invoice_date or timezone.localdate(),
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

    def _payment_in(self, party: Party, *, amount: Decimal, allocations=None, payment_date=None):
        payment = create_payment_in(
            company=self.company,
            created_by=self.user,
            party=party,
            payment_date=payment_date or timezone.localdate(),
            amount=amount,
            payment_mode="OTHER",
            reference_number="",
            notes="",
            allocations=allocations or [],
        )
        receive_payment_in(payment)
        return payment

    def _credit_note(self, invoice: SalesInvoice, *, amount: Decimal, credit_note_date=None) -> CreditNote:
        credit_note = CreditNote.objects.create(
            company=self.company,
            credit_note_number=generate_credit_note_number(self.company),
            credit_note_date=credit_note_date or timezone.localdate(),
            party=invoice.party,
            sales_invoice=invoice,
            reason=CreditNote.Reason.SALES_RETURN,
        )
        apply_credit_note_items(
            credit_note,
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
        record_credit_note(credit_note)
        return credit_note


class AgingBucketTests(TestCase):
    """Spec §10/§11/§28 — pure classification rules, no DB needed."""

    def test_not_due(self) -> None:
        self.assertEqual(get_aging_bucket(date(2026, 9, 30), date(2026, 9, 25)), AgingBucket.NOT_DUE)
        self.assertEqual(calculate_days_overdue(date(2026, 9, 30), date(2026, 9, 25)), 0)

    def test_due_today(self) -> None:
        self.assertEqual(get_aging_bucket(date(2026, 9, 25), date(2026, 9, 25)), AgingBucket.DUE_TODAY)
        self.assertEqual(calculate_days_overdue(date(2026, 9, 25), date(2026, 9, 25)), 0)

    def test_boundary_1_and_30_days(self) -> None:
        as_of = date(2026, 9, 25)
        self.assertEqual(get_aging_bucket(as_of - timedelta(days=1), as_of), AgingBucket.OVERDUE_1_30)
        self.assertEqual(get_aging_bucket(as_of - timedelta(days=30), as_of), AgingBucket.OVERDUE_1_30)

    def test_boundary_31_and_60_days(self) -> None:
        as_of = date(2026, 9, 25)
        self.assertEqual(get_aging_bucket(as_of - timedelta(days=31), as_of), AgingBucket.OVERDUE_31_60)
        self.assertEqual(get_aging_bucket(as_of - timedelta(days=60), as_of), AgingBucket.OVERDUE_31_60)

    def test_boundary_61_and_90_days(self) -> None:
        as_of = date(2026, 9, 25)
        self.assertEqual(get_aging_bucket(as_of - timedelta(days=61), as_of), AgingBucket.OVERDUE_61_90)
        self.assertEqual(get_aging_bucket(as_of - timedelta(days=90), as_of), AgingBucket.OVERDUE_61_90)

    def test_boundary_91_and_180_days(self) -> None:
        as_of = date(2026, 9, 25)
        self.assertEqual(get_aging_bucket(as_of - timedelta(days=91), as_of), AgingBucket.OVERDUE_91_180)
        self.assertEqual(get_aging_bucket(as_of - timedelta(days=180), as_of), AgingBucket.OVERDUE_91_180)

    def test_boundary_181_days(self) -> None:
        as_of = date(2026, 9, 25)
        self.assertEqual(
            get_aging_bucket(as_of - timedelta(days=181), as_of), AgingBucket.OVERDUE_180_PLUS
        )
        self.assertEqual(calculate_days_overdue(as_of - timedelta(days=181), as_of), 181)


class SpecScenarioTests(ReceivableTestBase):
    """Spec §52 — the module's own exact worked example, used verbatim."""

    def test_spec_52_scenario(self) -> None:
        invoice = self._invoice(
            self.customer,
            amount=Decimal("100000.00"),
            invoice_date=date(2026, 8, 21),
            due_date=date(2026, 9, 20),
        )
        self._payment_in(
            self.customer,
            amount=Decimal("40000.00"),
            allocations=[{"invoice": invoice, "amount": Decimal("40000.00")}],
        )
        self._credit_note(invoice, amount=Decimal("10000.00"))

        as_of_date = date(2026, 9, 25)
        row = get_receivable_queryset(self.company, as_of_date=as_of_date).get(pk=invoice.pk)

        self.assertEqual(row.outstanding, Decimal("50000.00"))
        self.assertEqual(calculate_days_overdue(row.due_date, as_of_date), 5)
        self.assertEqual(get_aging_bucket(row.due_date, as_of_date), AgingBucket.OVERDUE_1_30)


class OutstandingCalculationTests(ReceivableTestBase):
    """Spec §61: one unpaid / partial / full payment / credit note / combined."""

    def test_one_unpaid_invoice(self) -> None:
        invoice = self._invoice(self.customer, amount=Decimal("10000.00"))
        row = get_receivable_queryset(self.company, as_of_date=timezone.localdate()).get(pk=invoice.pk)
        self.assertEqual(row.outstanding, Decimal("10000.00"))

    def test_partial_payment(self) -> None:
        invoice = self._invoice(self.customer, amount=Decimal("10000.00"))
        self._payment_in(
            self.customer, amount=Decimal("4000.00"), allocations=[{"invoice": invoice, "amount": Decimal("4000.00")}]
        )
        row = get_receivable_queryset(self.company, as_of_date=timezone.localdate()).get(pk=invoice.pk)
        self.assertEqual(row.outstanding, Decimal("6000.00"))

    def test_full_payment_excluded_from_open_list(self) -> None:
        invoice = self._invoice(self.customer, amount=Decimal("10000.00"))
        self._payment_in(
            self.customer, amount=Decimal("10000.00"), allocations=[{"invoice": invoice, "amount": Decimal("10000.00")}]
        )
        self.assertFalse(
            get_receivable_queryset(self.company, as_of_date=timezone.localdate()).filter(pk=invoice.pk).exists()
        )

    def test_credit_note_reduces_outstanding(self) -> None:
        invoice = self._invoice(self.customer, amount=Decimal("50000.00"))
        self._credit_note(invoice, amount=Decimal("10000.00"))
        row = get_receivable_queryset(self.company, as_of_date=timezone.localdate()).get(pk=invoice.pk)
        self.assertEqual(row.outstanding, Decimal("40000.00"))

    def test_combined_payment_and_credit_note(self) -> None:
        invoice = self._invoice(self.customer, amount=Decimal("50000.00"))
        self._payment_in(
            self.customer, amount=Decimal("20000.00"), allocations=[{"invoice": invoice, "amount": Decimal("20000.00")}]
        )
        self._credit_note(invoice, amount=Decimal("5000.00"))
        row = get_receivable_queryset(self.company, as_of_date=timezone.localdate()).get(pk=invoice.pk)
        self.assertEqual(row.outstanding, Decimal("25000.00"))

    def test_fully_paid_never_shows_even_when_overdue(self) -> None:
        """Spec §26/§56: a fully-settled invoice is excluded even with a past due date."""
        invoice = self._invoice(
            self.customer,
            amount=Decimal("50000.00"),
            invoice_date=date(2026, 8, 1),
            due_date=date(2026, 8, 10),
        )
        self._payment_in(
            self.customer, amount=Decimal("50000.00"), allocations=[{"invoice": invoice, "amount": Decimal("50000.00")}]
        )
        self.assertFalse(
            get_receivable_queryset(self.company, as_of_date=date(2026, 9, 25)).filter(pk=invoice.pk).exists()
        )


class MultipleInvoicesAndCustomersTests(ReceivableTestBase):
    def test_multiple_invoices_same_customer_sum_correctly(self) -> None:
        self._invoice(self.customer, amount=Decimal("10000.00"))
        self._invoice(self.customer, amount=Decimal("5000.00"))
        summary = get_receivable_summary(self.company, as_of_date=timezone.localdate())
        self.assertEqual(summary["total_receivable"], Decimal("15000.00"))

    def test_multiple_customers_kept_separate(self) -> None:
        other_customer = Party.objects.create(
            company=self.company, name="XYZ Traders", party_type=Party.PartyType.CUSTOMER
        )
        self._invoice(self.customer, amount=Decimal("10000.00"))
        self._invoice(other_customer, amount=Decimal("7000.00"))

        rows = get_receivable_customers(self.company, as_of_date=timezone.localdate())
        by_party = {row["party_id"]: row["total_outstanding"] for row in rows}
        self.assertEqual(by_party[self.customer.id], Decimal("10000.00"))
        self.assertEqual(by_party[other_customer.id], Decimal("7000.00"))


class DueStatusTests(ReceivableTestBase):
    """Spec §11/§27/§54/§55."""

    def test_not_due(self) -> None:
        self._invoice(self.customer, amount=Decimal("50000.00"), due_date=date(2026, 9, 30))
        summary = get_receivable_summary(self.company, as_of_date=date(2026, 9, 25))
        self.assertEqual(summary["not_due"], Decimal("50000.00"))
        self.assertEqual(summary["due_today"], Decimal("0.00"))
        self.assertEqual(summary["overdue"], Decimal("0.00"))

    def test_due_today(self) -> None:
        self._invoice(self.customer, amount=Decimal("25000.00"), due_date=date(2026, 9, 25))
        summary = get_receivable_summary(self.company, as_of_date=date(2026, 9, 25))
        self.assertEqual(summary["due_today"], Decimal("25000.00"))
        self.assertEqual(summary["overdue"], Decimal("0.00"))

    def test_overdue(self) -> None:
        self._invoice(self.customer, amount=Decimal("10000.00"), due_date=date(2026, 9, 20))
        summary = get_receivable_summary(self.company, as_of_date=date(2026, 9, 25))
        self.assertEqual(summary["overdue"], Decimal("10000.00"))
        self.assertEqual(summary["overdue_1_30"], Decimal("10000.00"))

    def test_as_of_date_change_reclassifies(self) -> None:
        self._invoice(self.customer, amount=Decimal("10000.00"), due_date=date(2026, 9, 25))
        # Same invoice, different as_of_date -> different bucket.
        earlier = get_receivable_summary(self.company, as_of_date=date(2026, 9, 20))
        later = get_receivable_summary(self.company, as_of_date=date(2026, 9, 26))
        self.assertEqual(earlier["not_due"], Decimal("10000.00"))
        self.assertEqual(later["overdue_1_30"], Decimal("10000.00"))


class ReconciliationTests(ReceivableTestBase):
    """Spec §36/§62/§63."""

    def test_total_equals_not_due_plus_due_today_plus_overdue(self) -> None:
        self._invoice(self.customer, amount=Decimal("10000.00"), due_date=date(2026, 10, 1))
        self._invoice(self.customer, amount=Decimal("5000.00"), due_date=date(2026, 9, 25))
        self._invoice(self.customer, amount=Decimal("3000.00"), due_date=date(2026, 9, 1))
        summary = get_receivable_summary(self.company, as_of_date=date(2026, 9, 25))
        self.assertEqual(
            summary["total_receivable"], summary["not_due"] + summary["due_today"] + summary["overdue"]
        )

    def test_overdue_equals_sum_of_its_five_buckets(self) -> None:
        self._invoice(self.customer, amount=Decimal("1000.00"), due_date=date(2026, 9, 20))
        self._invoice(self.customer, amount=Decimal("1000.00"), due_date=date(2026, 8, 1))
        self._invoice(self.customer, amount=Decimal("1000.00"), due_date=date(2026, 1, 1))
        summary = get_receivable_summary(self.company, as_of_date=date(2026, 9, 25))
        bucket_sum = (
            summary["overdue_1_30"]
            + summary["overdue_31_60"]
            + summary["overdue_61_90"]
            + summary["overdue_91_180"]
            + summary["overdue_180_plus"]
        )
        self.assertEqual(summary["overdue"], bucket_sum)

    def test_receivable_total_equals_sum_of_open_invoice_outstanding(self) -> None:
        """Spec §62: Receivable total must match the underlying document-level outstanding sum."""
        self._invoice(self.customer, amount=Decimal("10000.00"))
        self._invoice(self.customer, amount=Decimal("5000.00"))
        as_of_date = timezone.localdate()
        summary = get_receivable_summary(self.company, as_of_date=as_of_date)
        raw_total = sum(
            (row.outstanding for row in get_receivable_queryset(self.company, as_of_date=as_of_date)),
            Decimal("0.00"),
        )
        self.assertEqual(summary["total_receivable"], raw_total)

    def test_party_ledger_closing_balance_matches_receivable_total(self) -> None:
        """
        Spec §63. Holds exactly when every Payment In is fully allocated —
        see docs/RECEIVABLE_PAYABLE_MODULE.md for why an unallocated
        advance (counted in the Party Ledger, spec's own §38) is a
        documented, deliberate exception to this identity.
        """
        invoice_a = self._invoice(self.customer, amount=Decimal("30000.00"))
        invoice_b = self._invoice(self.customer, amount=Decimal("20000.00"))
        self._payment_in(
            self.customer,
            amount=Decimal("15000.00"),
            allocations=[{"invoice": invoice_a, "amount": Decimal("15000.00")}],
        )
        self._credit_note(invoice_b, amount=Decimal("2000.00"))

        as_of_date = timezone.localdate()
        summary = get_receivable_summary(self.company, as_of_date=as_of_date, party_id=self.customer.id)

        ledger_entries = get_party_ledger_entries(self.customer, "CUSTOMER")
        ledger_closing_balance = ledger_entries[-1]["balance"]

        self.assertEqual(summary["total_receivable"], ledger_closing_balance)


class CancellationTests(ReceivableTestBase):
    """Spec §61 cancellation scenarios."""

    def test_cancelled_invoice_excluded(self) -> None:
        invoice = self._invoice(self.customer, amount=Decimal("10000.00"))
        cancel_invoice(invoice)
        self.assertFalse(
            get_receivable_queryset(self.company, as_of_date=timezone.localdate()).filter(pk=invoice.pk).exists()
        )

    def test_cancelled_payment_does_not_reduce_receivable(self) -> None:
        invoice = self._invoice(self.customer, amount=Decimal("10000.00"))
        payment = self._payment_in(
            self.customer, amount=Decimal("4000.00"), allocations=[{"invoice": invoice, "amount": Decimal("4000.00")}]
        )
        cancel_payment_in(payment)
        row = get_receivable_queryset(self.company, as_of_date=timezone.localdate()).get(pk=invoice.pk)
        self.assertEqual(row.outstanding, Decimal("10000.00"))

    def test_cancelled_credit_note_does_not_reduce_receivable(self) -> None:
        invoice = self._invoice(self.customer, amount=Decimal("10000.00"))
        credit_note = self._credit_note(invoice, amount=Decimal("2000.00"))
        cancel_credit_note(credit_note)
        row = get_receivable_queryset(self.company, as_of_date=timezone.localdate()).get(pk=invoice.pk)
        self.assertEqual(row.outstanding, Decimal("10000.00"))


class BothPartyTests(ReceivableTestBase):
    """Spec §20/§61 BOTH party."""

    def test_both_party_receivable_only_counts_customer_side(self) -> None:
        from apps.purchases.models import PurchaseBill
        from apps.purchases.services import apply_calculated_items as apply_bill_items
        from apps.purchases.services import finalize_bill, generate_bill_number

        both = Party.objects.create(company=self.company, name="Both Co", party_type=Party.PartyType.BOTH)
        self._invoice(both, amount=Decimal("20000.00"))

        bill = PurchaseBill.objects.create(
            company=self.company,
            bill_number=generate_bill_number(self.company),
            party=both,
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
                    "rate": Decimal("30000.00"),
                    "discount_type": "PERCENTAGE",
                    "discount_value": Decimal("0"),
                    "gst_rate": Decimal("0"),
                }
            ],
        )
        finalize_bill(bill)

        summary = get_receivable_summary(self.company, as_of_date=timezone.localdate(), party_id=both.id)
        self.assertEqual(summary["total_receivable"], Decimal("20000.00"))
