"""
Party Ledger service-level tests — spec §43-§49 of the Party Ledger
module. Uses the real finalize/record/receive/pay lifecycle functions of
every source module (never pokes ``status`` directly) so these tests
exercise the exact same code paths the UI does.
"""

from datetime import timedelta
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
from apps.debit_notes.models import DebitNote
from apps.debit_notes.services import apply_calculated_items as apply_debit_note_items
from apps.debit_notes.services import (
    cancel_debit_note,
    generate_debit_note_number,
    record_debit_note,
)
from apps.items.models import Item, ItemCategory, Unit
from apps.parties.models import Party
from apps.parties.services import get_party_ledger_entries, get_party_ledger_summary
from apps.payments.models import PaymentIn, PaymentOut
from apps.payments.services import (
    cancel_payment_in,
    cancel_payment_out,
    create_payment_in,
    create_payment_out,
    pay_payment_out,
    receive_payment_in,
)
from apps.purchases.models import PurchaseBill
from apps.purchases.services import apply_calculated_items as apply_bill_items
from apps.purchases.services import cancel_bill, finalize_bill, generate_bill_number
from apps.sales.models import SalesInvoice
from apps.sales.services import apply_calculated_items as apply_invoice_items
from apps.sales.services import cancel_invoice, finalize_invoice, generate_invoice_number
from apps.users.models import User


class PartyLedgerTestBase(TestCase):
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
            company=self.company, name="ABC Sarees", party_type=Party.PartyType.CUSTOMER
        )
        self.supplier = Party.objects.create(
            company=self.company, name="ABC Textile", party_type=Party.PartyType.SUPPLIER
        )

    # --- Document creation helpers --------------------------------------

    def _invoice(self, party: Party, *, amount: Decimal, invoice_date=None) -> SalesInvoice:
        invoice = SalesInvoice.objects.create(
            company=self.company,
            invoice_number=generate_invoice_number(self.company),
            party=party,
            invoice_date=invoice_date or timezone.localdate(),
            due_date=invoice_date or timezone.localdate(),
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

    def _bill(self, party: Party, *, amount: Decimal, bill_date=None) -> PurchaseBill:
        bill = PurchaseBill.objects.create(
            company=self.company,
            bill_number=generate_bill_number(self.company),
            party=party,
            bill_date=bill_date or timezone.localdate(),
            due_date=bill_date or timezone.localdate(),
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

    def _payment_in(
        self, party: Party, *, amount: Decimal, allocations=None, payment_date=None
    ) -> PaymentIn:
        payment = create_payment_in(
            company=self.company,
            created_by=self.user,
            party=party,
            payment_date=payment_date or timezone.localdate(),
            amount=amount,
            payment_mode=PaymentIn.PaymentMode.OTHER,
            reference_number="",
            notes="",
            allocations=allocations or [],
        )
        receive_payment_in(payment)
        return payment

    def _payment_out(
        self, party: Party, *, amount: Decimal, allocations=None, payment_date=None
    ) -> PaymentOut:
        payment = create_payment_out(
            company=self.company,
            created_by=self.user,
            party=party,
            payment_date=payment_date or timezone.localdate(),
            amount=amount,
            payment_mode=PaymentOut.PaymentMode.OTHER,
            reference_number="",
            notes="",
            allocations=allocations or [],
        )
        pay_payment_out(payment)
        return payment

    def _credit_note(
        self, invoice: SalesInvoice, *, amount: Decimal, credit_note_date=None
    ) -> CreditNote:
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

    def _debit_note(
        self, bill: PurchaseBill, *, amount: Decimal, debit_note_date=None
    ) -> DebitNote:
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


class CustomerLedgerTests(PartyLedgerTestBase):
    """Spec §43."""

    def test_basic_invoice(self) -> None:
        self._invoice(self.customer, amount=Decimal("10000.00"))

        entries = get_party_ledger_entries(self.customer, "CUSTOMER")
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0]["entry_type"], "OPENING_BALANCE")
        self.assertEqual(entries[0]["balance"], Decimal("0.00"))
        self.assertEqual(entries[1]["entry_type"], "SALES_INVOICE")
        self.assertEqual(entries[1]["debit_amount"], Decimal("10000.00"))
        self.assertEqual(entries[1]["balance"], Decimal("10000.00"))

    def test_invoice_and_payment(self) -> None:
        invoice = self._invoice(self.customer, amount=Decimal("10000.00"))
        self._payment_in(
            self.customer, amount=Decimal("4000.00"), allocations=[{"invoice": invoice, "amount": Decimal("4000.00")}]
        )

        entries = get_party_ledger_entries(self.customer, "CUSTOMER")
        self.assertEqual(entries[-1]["balance"], Decimal("6000.00"))

    def test_invoice_and_credit_note(self) -> None:
        invoice = self._invoice(self.customer, amount=Decimal("10000.00"))
        self._credit_note(invoice, amount=Decimal("2000.00"))

        entries = get_party_ledger_entries(self.customer, "CUSTOMER")
        self.assertEqual(entries[-1]["balance"], Decimal("8000.00"))

    def test_combined_scenario(self) -> None:
        invoice = self._invoice(self.customer, amount=Decimal("10000.00"))
        self._payment_in(
            self.customer, amount=Decimal("4000.00"), allocations=[{"invoice": invoice, "amount": Decimal("4000.00")}]
        )
        self._credit_note(invoice, amount=Decimal("2000.00"))

        entries = get_party_ledger_entries(self.customer, "CUSTOMER")
        self.assertEqual(entries[-1]["balance"], Decimal("4000.00"))

        summary = get_party_ledger_summary(self.customer, "CUSTOMER")
        self.assertEqual(summary["closing_balance"], Decimal("4000.00"))
        self.assertEqual(summary["total_sales_invoices"], Decimal("10000.00"))
        self.assertEqual(summary["total_payments_in"], Decimal("4000.00"))
        self.assertEqual(summary["total_credit_notes"], Decimal("2000.00"))


class SupplierLedgerTests(PartyLedgerTestBase):
    """Spec §44."""

    def test_basic_purchase(self) -> None:
        self._bill(self.supplier, amount=Decimal("20000.00"))

        entries = get_party_ledger_entries(self.supplier, "SUPPLIER")
        self.assertEqual(entries[-1]["balance"], Decimal("20000.00"))

    def test_purchase_and_payment_out(self) -> None:
        bill = self._bill(self.supplier, amount=Decimal("20000.00"))
        self._payment_out(
            self.supplier,
            amount=Decimal("8000.00"),
            allocations=[{"purchase_bill": bill, "amount": Decimal("8000.00")}],
        )

        entries = get_party_ledger_entries(self.supplier, "SUPPLIER")
        self.assertEqual(entries[-1]["balance"], Decimal("12000.00"))

    def test_purchase_and_debit_note(self) -> None:
        bill = self._bill(self.supplier, amount=Decimal("20000.00"))
        self._debit_note(bill, amount=Decimal("5000.00"))

        entries = get_party_ledger_entries(self.supplier, "SUPPLIER")
        self.assertEqual(entries[-1]["balance"], Decimal("15000.00"))

    def test_combined_scenario(self) -> None:
        bill = self._bill(self.supplier, amount=Decimal("20000.00"))
        self._payment_out(
            self.supplier,
            amount=Decimal("8000.00"),
            allocations=[{"purchase_bill": bill, "amount": Decimal("8000.00")}],
        )
        self._debit_note(bill, amount=Decimal("5000.00"))

        entries = get_party_ledger_entries(self.supplier, "SUPPLIER")
        self.assertEqual(entries[-1]["balance"], Decimal("7000.00"))

        summary = get_party_ledger_summary(self.supplier, "SUPPLIER")
        self.assertEqual(summary["closing_balance"], Decimal("7000.00"))
        self.assertEqual(summary["total_purchase_bills"], Decimal("20000.00"))
        self.assertEqual(summary["total_payments_out"], Decimal("8000.00"))
        self.assertEqual(summary["total_debit_notes"], Decimal("5000.00"))


class DateRangeTests(PartyLedgerTestBase):
    """Spec §45/§15: opening balance re-based to the from_date, pagination-independent."""

    def test_opening_balance_recomputed_for_from_date(self) -> None:
        today = timezone.localdate()
        d1 = today - timedelta(days=20)
        d10 = today - timedelta(days=10)
        d20 = today

        invoice1 = self._invoice(self.customer, amount=Decimal("10000.00"), invoice_date=d1)
        self._payment_in(
            self.customer,
            amount=Decimal("4000.00"),
            allocations=[{"invoice": invoice1, "amount": Decimal("4000.00")}],
            payment_date=d10,
        )
        self._invoice(self.customer, amount=Decimal("5000.00"), invoice_date=d20)

        # From 5 days after d10 through d20 -> opening = 10000 - 4000 = 6000.
        from_date = d10 + timedelta(days=5)
        entries = get_party_ledger_entries(self.customer, "CUSTOMER", from_date=from_date, to_date=d20)

        self.assertEqual(entries[0]["entry_type"], "OPENING_BALANCE")
        self.assertEqual(entries[0]["balance"], Decimal("6000.00"))
        # Only the second invoice falls inside [from_date, d20].
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[1]["entry_type"], "SALES_INVOICE")
        self.assertEqual(entries[1]["balance"], Decimal("11000.00"))

    def test_pagination_does_not_change_running_balance(self) -> None:
        today = timezone.localdate()
        for i in range(5):
            self._invoice(self.customer, amount=Decimal("1000.00"), invoice_date=today - timedelta(days=10 - i))

        full = get_party_ledger_entries(self.customer, "CUSTOMER")
        # Simulate "page 2" (rows 3-4 of the 6 total: opening + 5 invoices)
        # the same way the view does — balances stay correct regardless of
        # where a page cuts, since they're computed over the whole list
        # first (see apps.parties.services.get_party_ledger_entries).
        page_two = full[3:5]
        self.assertEqual(page_two[0]["balance"], Decimal("3000.00"))
        self.assertEqual(page_two[1]["balance"], Decimal("4000.00"))


class CancellationTests(PartyLedgerTestBase):
    """Spec §46."""

    def test_cancelled_invoice_excluded(self) -> None:
        invoice = self._invoice(self.customer, amount=Decimal("10000.00"))
        cancel_invoice(invoice)

        entries = get_party_ledger_entries(self.customer, "CUSTOMER")
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["balance"], Decimal("0.00"))

    def test_cancelled_bill_excluded(self) -> None:
        bill = self._bill(self.supplier, amount=Decimal("20000.00"))
        cancel_bill(bill)

        entries = get_party_ledger_entries(self.supplier, "SUPPLIER")
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["balance"], Decimal("0.00"))

    def test_cancelled_payment_in_excluded(self) -> None:
        invoice = self._invoice(self.customer, amount=Decimal("10000.00"))
        payment = self._payment_in(
            self.customer, amount=Decimal("4000.00"), allocations=[{"invoice": invoice, "amount": Decimal("4000.00")}]
        )
        cancel_payment_in(payment)

        entries = get_party_ledger_entries(self.customer, "CUSTOMER")
        self.assertEqual(entries[-1]["balance"], Decimal("10000.00"))

    def test_cancelled_payment_out_excluded(self) -> None:
        bill = self._bill(self.supplier, amount=Decimal("20000.00"))
        payment = self._payment_out(
            self.supplier,
            amount=Decimal("8000.00"),
            allocations=[{"purchase_bill": bill, "amount": Decimal("8000.00")}],
        )
        cancel_payment_out(payment)

        entries = get_party_ledger_entries(self.supplier, "SUPPLIER")
        self.assertEqual(entries[-1]["balance"], Decimal("20000.00"))

    def test_cancelled_credit_note_excluded(self) -> None:
        invoice = self._invoice(self.customer, amount=Decimal("10000.00"))
        credit_note = self._credit_note(invoice, amount=Decimal("2000.00"))
        cancel_credit_note(credit_note)

        entries = get_party_ledger_entries(self.customer, "CUSTOMER")
        self.assertEqual(entries[-1]["balance"], Decimal("10000.00"))

    def test_cancelled_debit_note_excluded(self) -> None:
        bill = self._bill(self.supplier, amount=Decimal("20000.00"))
        debit_note = self._debit_note(bill, amount=Decimal("5000.00"))
        cancel_debit_note(debit_note)

        entries = get_party_ledger_entries(self.supplier, "SUPPLIER")
        self.assertEqual(entries[-1]["balance"], Decimal("20000.00"))


class AllocationTests(PartyLedgerTestBase):
    """Spec §37/§47: one payment, allocated across multiple invoices/bills, is one ledger entry."""

    def test_one_payment_in_across_two_invoices_is_one_entry(self) -> None:
        invoice_a = self._invoice(self.customer, amount=Decimal("30000.00"))
        invoice_b = self._invoice(self.customer, amount=Decimal("20000.00"))
        self._payment_in(
            self.customer,
            amount=Decimal("40000.00"),
            allocations=[
                {"invoice": invoice_a, "amount": Decimal("30000.00")},
                {"invoice": invoice_b, "amount": Decimal("10000.00")},
            ],
        )

        entries = get_party_ledger_entries(self.customer, "CUSTOMER")
        payment_entries = [e for e in entries if e["entry_type"] == "PAYMENT_IN"]
        self.assertEqual(len(payment_entries), 1)
        self.assertEqual(payment_entries[0]["credit_amount"], Decimal("40000.00"))
        self.assertEqual(entries[-1]["balance"], Decimal("10000.00"))

    def test_unallocated_advance_payment_in_still_shown(self) -> None:
        """Spec §38: an advance with no invoice allocation still appears."""
        self._payment_in(self.customer, amount=Decimal("10000.00"), allocations=[])

        entries = get_party_ledger_entries(self.customer, "CUSTOMER")
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[1]["entry_type"], "PAYMENT_IN")
        self.assertEqual(entries[-1]["balance"], Decimal("-10000.00"))


class BothPartyTests(PartyLedgerTestBase):
    """Spec §48."""

    def test_customer_and_supplier_ledgers_never_mix(self) -> None:
        both = Party.objects.create(company=self.company, name="Both Co", party_type=Party.PartyType.BOTH)

        invoice = self._invoice(both, amount=Decimal("20000.00"))
        bill = self._bill(both, amount=Decimal("30000.00"))
        self._payment_in(both, amount=Decimal("5000.00"), allocations=[{"invoice": invoice, "amount": Decimal("5000.00")}])
        self._payment_out(both, amount=Decimal("10000.00"), allocations=[{"purchase_bill": bill, "amount": Decimal("10000.00")}])

        customer_entries = get_party_ledger_entries(both, "CUSTOMER")
        customer_types = {e["entry_type"] for e in customer_entries}
        self.assertEqual(customer_types, {"OPENING_BALANCE", "SALES_INVOICE", "PAYMENT_IN"})
        self.assertEqual(customer_entries[-1]["balance"], Decimal("15000.00"))

        supplier_entries = get_party_ledger_entries(both, "SUPPLIER")
        supplier_types = {e["entry_type"] for e in supplier_entries}
        self.assertEqual(supplier_types, {"OPENING_BALANCE", "PURCHASE_BILL", "PAYMENT_OUT"})
        self.assertEqual(supplier_entries[-1]["balance"], Decimal("20000.00"))


class OpeningBalanceTests(PartyLedgerTestBase):
    def test_party_opening_balance_included(self) -> None:
        party = Party.objects.create(
            company=self.company,
            name="Has Opening Balance",
            party_type=Party.PartyType.CUSTOMER,
            opening_balance=Decimal("10000.00"),
            opening_balance_type=Party.OpeningBalanceType.RECEIVABLE,
        )
        self._invoice(party, amount=Decimal("5000.00"))

        entries = get_party_ledger_entries(party, "CUSTOMER")
        self.assertEqual(entries[0]["balance"], Decimal("10000.00"))
        self.assertEqual(entries[-1]["balance"], Decimal("15000.00"))

    def test_opposite_type_opening_balance_is_negative_in_this_ledger(self) -> None:
        party = Party.objects.create(
            company=self.company,
            name="Payable Opening On Customer Ledger",
            party_type=Party.PartyType.CUSTOMER,
            opening_balance=Decimal("3000.00"),
            opening_balance_type=Party.OpeningBalanceType.PAYABLE,
        )
        entries = get_party_ledger_entries(party, "CUSTOMER")
        self.assertEqual(entries[0]["balance"], Decimal("-3000.00"))
