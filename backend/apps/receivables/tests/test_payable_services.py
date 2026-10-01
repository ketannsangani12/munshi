"""
Payable service-level tests — the Purchase Bill mirror of
test_receivable_services.py. See that file for the shared fixture
pattern this mirrors exactly.
"""

from datetime import date
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from apps.companies.models import Company
from apps.debit_notes.models import DebitNote
from apps.debit_notes.services import apply_calculated_items as apply_debit_note_items
from apps.debit_notes.services import (
    cancel_debit_note,
    generate_debit_note_number,
    record_debit_note,
)
from apps.items.models import Item, ItemCategory, Unit
from apps.parties.models import Party
from apps.parties.services import get_party_ledger_entries
from apps.payments.services import cancel_payment_out, create_payment_out, pay_payment_out
from apps.purchases.models import PurchaseBill
from apps.purchases.services import apply_calculated_items as apply_bill_items
from apps.purchases.services import cancel_bill, finalize_bill, generate_bill_number
from apps.receivables.services import (
    AgingBucket,
    calculate_days_overdue,
    get_aging_bucket,
    get_payable_queryset,
    get_payable_summary,
    get_payable_suppliers,
)
from apps.users.models import User


class PayableTestBase(TestCase):
    def setUp(self) -> None:
        self.company = Company.objects.create(name="Munshi Test Co")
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

    def _bill(self, party: Party, *, amount: Decimal, bill_date=None, due_date=None) -> PurchaseBill:
        bill = PurchaseBill.objects.create(
            company=self.company,
            bill_number=generate_bill_number(self.company),
            party=party,
            bill_date=bill_date or timezone.localdate(),
            due_date=due_date or bill_date or timezone.localdate(),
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

    def _payment_out(self, party: Party, *, amount: Decimal, allocations=None, payment_date=None):
        payment = create_payment_out(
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
        pay_payment_out(payment)
        return payment

    def _debit_note(self, bill: PurchaseBill, *, amount: Decimal, debit_note_date=None) -> DebitNote:
        debit_note = DebitNote.objects.create(
            company=self.company,
            debit_note_number=generate_debit_note_number(self.company),
            debit_note_date=debit_note_date or timezone.localdate(),
            party=bill.party,
            purchase_bill=bill,
            reason=DebitNote.Reason.PURCHASE_RETURN,
        )
        apply_debit_note_items(
            debit_note,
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
        record_debit_note(debit_note)
        return debit_note


class SpecScenarioTests(PayableTestBase):
    """Spec §53 — the module's own exact worked example, used verbatim."""

    def test_spec_53_scenario(self) -> None:
        bill = self._bill(
            self.supplier,
            amount=Decimal("80000.00"),
            bill_date=date(2026, 8, 19),
            due_date=date(2026, 9, 18),
        )
        self._payment_out(
            self.supplier,
            amount=Decimal("20000.00"),
            allocations=[{"purchase_bill": bill, "amount": Decimal("20000.00")}],
        )
        self._debit_note(bill, amount=Decimal("10000.00"))

        as_of_date = date(2026, 9, 25)
        row = get_payable_queryset(self.company, as_of_date=as_of_date).get(pk=bill.pk)

        self.assertEqual(row.outstanding, Decimal("50000.00"))
        self.assertEqual(calculate_days_overdue(row.due_date, as_of_date), 7)
        self.assertEqual(get_aging_bucket(row.due_date, as_of_date), AgingBucket.OVERDUE_1_30)


class OutstandingCalculationTests(PayableTestBase):
    def test_one_unpaid_bill(self) -> None:
        bill = self._bill(self.supplier, amount=Decimal("20000.00"))
        row = get_payable_queryset(self.company, as_of_date=timezone.localdate()).get(pk=bill.pk)
        self.assertEqual(row.outstanding, Decimal("20000.00"))

    def test_partial_payment(self) -> None:
        bill = self._bill(self.supplier, amount=Decimal("20000.00"))
        self._payment_out(
            self.supplier, amount=Decimal("8000.00"), allocations=[{"purchase_bill": bill, "amount": Decimal("8000.00")}]
        )
        row = get_payable_queryset(self.company, as_of_date=timezone.localdate()).get(pk=bill.pk)
        self.assertEqual(row.outstanding, Decimal("12000.00"))

    def test_full_payment_excluded_from_open_list(self) -> None:
        bill = self._bill(self.supplier, amount=Decimal("20000.00"))
        self._payment_out(
            self.supplier, amount=Decimal("20000.00"), allocations=[{"purchase_bill": bill, "amount": Decimal("20000.00")}]
        )
        self.assertFalse(
            get_payable_queryset(self.company, as_of_date=timezone.localdate()).filter(pk=bill.pk).exists()
        )

    def test_debit_note_reduces_outstanding(self) -> None:
        bill = self._bill(self.supplier, amount=Decimal("60000.00"))
        self._debit_note(bill, amount=Decimal("15000.00"))
        row = get_payable_queryset(self.company, as_of_date=timezone.localdate()).get(pk=bill.pk)
        self.assertEqual(row.outstanding, Decimal("45000.00"))

    def test_combined_payment_and_debit_note(self) -> None:
        bill = self._bill(self.supplier, amount=Decimal("60000.00"))
        self._payment_out(
            self.supplier, amount=Decimal("20000.00"), allocations=[{"purchase_bill": bill, "amount": Decimal("20000.00")}]
        )
        self._debit_note(bill, amount=Decimal("15000.00"))
        row = get_payable_queryset(self.company, as_of_date=timezone.localdate()).get(pk=bill.pk)
        self.assertEqual(row.outstanding, Decimal("25000.00"))

    def test_fully_paid_never_shows_even_when_overdue(self) -> None:
        bill = self._bill(
            self.supplier,
            amount=Decimal("40000.00"),
            bill_date=date(2026, 8, 1),
            due_date=date(2026, 8, 10),
        )
        self._payment_out(
            self.supplier, amount=Decimal("40000.00"), allocations=[{"purchase_bill": bill, "amount": Decimal("40000.00")}]
        )
        self.assertFalse(
            get_payable_queryset(self.company, as_of_date=date(2026, 9, 25)).filter(pk=bill.pk).exists()
        )


class MultipleBillsAndSuppliersTests(PayableTestBase):
    def test_multiple_bills_same_supplier_sum_correctly(self) -> None:
        self._bill(self.supplier, amount=Decimal("20000.00"))
        self._bill(self.supplier, amount=Decimal("8000.00"))
        summary = get_payable_summary(self.company, as_of_date=timezone.localdate())
        self.assertEqual(summary["total_payable"], Decimal("28000.00"))

    def test_multiple_suppliers_kept_separate(self) -> None:
        other_supplier = Party.objects.create(
            company=self.company, name="Other Textiles", party_type=Party.PartyType.SUPPLIER
        )
        self._bill(self.supplier, amount=Decimal("20000.00"))
        self._bill(other_supplier, amount=Decimal("9000.00"))

        rows = get_payable_suppliers(self.company, as_of_date=timezone.localdate())
        by_party = {row["party_id"]: row["total_outstanding"] for row in rows}
        self.assertEqual(by_party[self.supplier.id], Decimal("20000.00"))
        self.assertEqual(by_party[other_supplier.id], Decimal("9000.00"))


class DueStatusTests(PayableTestBase):
    def test_not_due(self) -> None:
        self._bill(self.supplier, amount=Decimal("50000.00"), due_date=date(2026, 9, 30))
        summary = get_payable_summary(self.company, as_of_date=date(2026, 9, 25))
        self.assertEqual(summary["not_due"], Decimal("50000.00"))
        self.assertEqual(summary["overdue"], Decimal("0.00"))

    def test_due_today(self) -> None:
        self._bill(self.supplier, amount=Decimal("25000.00"), due_date=date(2026, 9, 25))
        summary = get_payable_summary(self.company, as_of_date=date(2026, 9, 25))
        self.assertEqual(summary["due_today"], Decimal("25000.00"))
        self.assertEqual(summary["overdue"], Decimal("0.00"))

    def test_overdue(self) -> None:
        self._bill(self.supplier, amount=Decimal("10000.00"), due_date=date(2026, 9, 18))
        summary = get_payable_summary(self.company, as_of_date=date(2026, 9, 25))
        self.assertEqual(summary["overdue"], Decimal("10000.00"))
        self.assertEqual(summary["overdue_1_30"], Decimal("10000.00"))

    def test_as_of_date_change_reclassifies(self) -> None:
        self._bill(self.supplier, amount=Decimal("10000.00"), due_date=date(2026, 9, 25))
        earlier = get_payable_summary(self.company, as_of_date=date(2026, 9, 20))
        later = get_payable_summary(self.company, as_of_date=date(2026, 9, 26))
        self.assertEqual(earlier["not_due"], Decimal("10000.00"))
        self.assertEqual(later["overdue_1_30"], Decimal("10000.00"))


class ReconciliationTests(PayableTestBase):
    """Spec §36/§62/§63."""

    def test_total_equals_not_due_plus_due_today_plus_overdue(self) -> None:
        self._bill(self.supplier, amount=Decimal("10000.00"), due_date=date(2026, 10, 1))
        self._bill(self.supplier, amount=Decimal("5000.00"), due_date=date(2026, 9, 25))
        self._bill(self.supplier, amount=Decimal("3000.00"), due_date=date(2026, 9, 1))
        summary = get_payable_summary(self.company, as_of_date=date(2026, 9, 25))
        self.assertEqual(
            summary["total_payable"], summary["not_due"] + summary["due_today"] + summary["overdue"]
        )

    def test_overdue_equals_sum_of_its_five_buckets(self) -> None:
        self._bill(self.supplier, amount=Decimal("1000.00"), due_date=date(2026, 9, 18))
        self._bill(self.supplier, amount=Decimal("1000.00"), due_date=date(2026, 8, 1))
        self._bill(self.supplier, amount=Decimal("1000.00"), due_date=date(2026, 1, 1))
        summary = get_payable_summary(self.company, as_of_date=date(2026, 9, 25))
        bucket_sum = (
            summary["overdue_1_30"]
            + summary["overdue_31_60"]
            + summary["overdue_61_90"]
            + summary["overdue_91_180"]
            + summary["overdue_180_plus"]
        )
        self.assertEqual(summary["overdue"], bucket_sum)

    def test_payable_total_equals_sum_of_open_bill_outstanding(self) -> None:
        self._bill(self.supplier, amount=Decimal("20000.00"))
        self._bill(self.supplier, amount=Decimal("9000.00"))
        as_of_date = timezone.localdate()
        summary = get_payable_summary(self.company, as_of_date=as_of_date)
        raw_total = sum(
            (row.outstanding for row in get_payable_queryset(self.company, as_of_date=as_of_date)),
            Decimal("0.00"),
        )
        self.assertEqual(summary["total_payable"], raw_total)

    def test_party_ledger_closing_balance_matches_payable_total(self) -> None:
        bill_a = self._bill(self.supplier, amount=Decimal("30000.00"))
        bill_b = self._bill(self.supplier, amount=Decimal("20000.00"))
        self._payment_out(
            self.supplier,
            amount=Decimal("15000.00"),
            allocations=[{"purchase_bill": bill_a, "amount": Decimal("15000.00")}],
        )
        self._debit_note(bill_b, amount=Decimal("2000.00"))

        as_of_date = timezone.localdate()
        summary = get_payable_summary(self.company, as_of_date=as_of_date, party_id=self.supplier.id)

        ledger_entries = get_party_ledger_entries(self.supplier, "SUPPLIER")
        ledger_closing_balance = ledger_entries[-1]["balance"]

        self.assertEqual(summary["total_payable"], ledger_closing_balance)


class CancellationTests(PayableTestBase):
    def test_cancelled_bill_excluded(self) -> None:
        bill = self._bill(self.supplier, amount=Decimal("20000.00"))
        cancel_bill(bill)
        self.assertFalse(
            get_payable_queryset(self.company, as_of_date=timezone.localdate()).filter(pk=bill.pk).exists()
        )

    def test_cancelled_payment_does_not_reduce_payable(self) -> None:
        bill = self._bill(self.supplier, amount=Decimal("20000.00"))
        payment = self._payment_out(
            self.supplier, amount=Decimal("8000.00"), allocations=[{"purchase_bill": bill, "amount": Decimal("8000.00")}]
        )
        cancel_payment_out(payment)
        row = get_payable_queryset(self.company, as_of_date=timezone.localdate()).get(pk=bill.pk)
        self.assertEqual(row.outstanding, Decimal("20000.00"))

    def test_cancelled_debit_note_does_not_reduce_payable(self) -> None:
        bill = self._bill(self.supplier, amount=Decimal("20000.00"))
        debit_note = self._debit_note(bill, amount=Decimal("5000.00"))
        cancel_debit_note(debit_note)
        row = get_payable_queryset(self.company, as_of_date=timezone.localdate()).get(pk=bill.pk)
        self.assertEqual(row.outstanding, Decimal("20000.00"))


class BothPartyTests(PayableTestBase):
    def test_both_party_payable_only_counts_supplier_side(self) -> None:
        from apps.sales.models import SalesInvoice
        from apps.sales.services import apply_calculated_items as apply_invoice_items
        from apps.sales.services import finalize_invoice, generate_invoice_number

        both = Party.objects.create(company=self.company, name="Both Co", party_type=Party.PartyType.BOTH)
        self._bill(both, amount=Decimal("15000.00"))

        invoice = SalesInvoice.objects.create(
            company=self.company,
            invoice_number=generate_invoice_number(self.company),
            party=both,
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
                    "rate": Decimal("40000.00"),
                    "discount_type": "PERCENTAGE",
                    "discount_value": Decimal("0"),
                    "gst_rate": Decimal("0"),
                }
            ],
        )
        finalize_invoice(invoice)

        summary = get_payable_summary(self.company, as_of_date=timezone.localdate(), party_id=both.id)
        self.assertEqual(summary["total_payable"], Decimal("15000.00"))
