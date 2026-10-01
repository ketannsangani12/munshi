from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from apps.companies.models import Company
from apps.credit_notes.models import CreditNote, CreditNoteAdjustment
from apps.credit_notes.services import (
    CreditNoteCalculationError,
    apply_calculated_items,
    calculate_credit_note_totals,
    cancel_credit_note,
    duplicate_credit_note,
    generate_credit_note_number,
    record_credit_note,
    validate_credit_amount,
)
from apps.items.models import Item, ItemCategory, Unit
from apps.parties.models import Party
from apps.sales.models import SalesInvoice
from apps.sales.services import apply_calculated_items as apply_invoice_items
from apps.sales.services import finalize_invoice, generate_invoice_number
from apps.users.models import User


class CreditNoteTestBase(TestCase):
    def setUp(self) -> None:
        self.company = Company.objects.create(name="Munshi Test Co")
        self.user = User.objects.create_user(
            email="owner@example.com", password="Str0ng-Passw0rd!", company=self.company
        )
        self.customer = Party.objects.create(
            company=self.company, name="ABC Sarees", party_type=Party.PartyType.CUSTOMER
        )
        self.category = ItemCategory.objects.get(company=self.company, name="Chundadi")
        self.unit = Unit.objects.get(company=self.company, name="Piece")
        self.item = Item.objects.create(
            company=self.company,
            name="Cotton Saree",
            item_type=Item.ItemType.PRODUCT,
            category=self.category,
            unit=self.unit,
            sale_price=Decimal("2000.00"),
            gst_rate=Decimal("5.00"),
        )

    def _create_finalized_invoice(
        self, *, grand_total: Decimal = Decimal("50000.00")
    ) -> SalesInvoice:
        # NO_TAX + a quantity that divides evenly: grand_total == taxable
        # amount exactly, with zero rounding drift, so integration-test
        # assertions can compare exact Decimal amounts.
        quantity = grand_total / Decimal("2000.00")
        invoice = SalesInvoice.objects.create(
            company=self.company,
            invoice_number=generate_invoice_number(self.company),
            party=self.customer,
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
                    "quantity": quantity,
                    "rate": Decimal("2000.00"),
                    "discount_type": "PERCENTAGE",
                    "discount_value": Decimal("0"),
                    "gst_rate": Decimal("0"),
                }
            ],
        )
        finalize_invoice(invoice)
        return invoice

    def _create_draft_credit_note(
        self, invoice: SalesInvoice, *, amount: Decimal = Decimal("10000.00")
    ) -> CreditNote:
        credit_note = CreditNote.objects.create(
            company=self.company,
            credit_note_number=generate_credit_note_number(self.company),
            credit_note_date=timezone.localdate(),
            party=self.customer,
            sales_invoice=invoice,
            reason=CreditNote.Reason.SALES_RETURN,
        )
        quantity = amount / Decimal("2000.00")
        apply_calculated_items(
            credit_note,
            [
                {
                    "item_id": self.item.id,
                    "item_name": self.item.name,
                    "item_code": self.item.item_code,
                    "hsn_sac": self.item.hsn_sac,
                    "unit_name": self.unit.name,
                    "description": "",
                    "quantity": quantity,
                    "rate": Decimal("2000.00"),
                    "discount_type": "PERCENTAGE",
                    "discount_value": Decimal("0"),
                    "gst_rate": Decimal("0"),
                }
            ],
        )
        return credit_note


class CalculationTests(CreditNoteTestBase):
    def test_no_tax(self) -> None:
        result = calculate_credit_note_totals(
            tax_mode="NO_TAX",
            discount_type="PERCENTAGE",
            discount_value=Decimal("0"),
            lines=[
                {
                    "quantity": Decimal("1"),
                    "rate": Decimal("10000"),
                    "discount_type": "PERCENTAGE",
                    "discount_value": Decimal("0"),
                    "gst_rate": Decimal("0"),
                }
            ],
        )
        self.assertEqual(result["tax_amount"], Decimal("0.00"))
        self.assertEqual(result["total_amount"], Decimal("10000.00"))

    def test_intra_state_cgst_sgst(self) -> None:
        result = calculate_credit_note_totals(
            tax_mode="INTRA_STATE",
            discount_type="PERCENTAGE",
            discount_value=Decimal("0"),
            lines=[
                {
                    "quantity": Decimal("1"),
                    "rate": Decimal("10000"),
                    "discount_type": "PERCENTAGE",
                    "discount_value": Decimal("0"),
                    "gst_rate": Decimal("18"),
                }
            ],
        )
        self.assertEqual(result["cgst_amount"], Decimal("900.00"))
        self.assertEqual(result["sgst_amount"], Decimal("900.00"))
        self.assertEqual(result["total_amount"], Decimal("11800.00"))

    def test_inter_state_igst(self) -> None:
        result = calculate_credit_note_totals(
            tax_mode="INTER_STATE",
            discount_type="PERCENTAGE",
            discount_value=Decimal("0"),
            lines=[
                {
                    "quantity": Decimal("1"),
                    "rate": Decimal("10000"),
                    "discount_type": "PERCENTAGE",
                    "discount_value": Decimal("0"),
                    "gst_rate": Decimal("18"),
                }
            ],
        )
        self.assertEqual(result["igst_amount"], Decimal("1800.00"))
        self.assertEqual(result["cgst_amount"], Decimal("0.00"))

    def test_item_discount(self) -> None:
        result = calculate_credit_note_totals(
            tax_mode="NO_TAX",
            discount_type="PERCENTAGE",
            discount_value=Decimal("0"),
            lines=[
                {
                    "quantity": Decimal("2"),
                    "rate": Decimal("1000"),
                    "discount_type": "PERCENTAGE",
                    "discount_value": Decimal("10"),
                    "gst_rate": Decimal("0"),
                }
            ],
        )
        self.assertEqual(result["item_discount"], Decimal("200.00"))
        self.assertEqual(result["total_amount"], Decimal("1800.00"))

    def test_at_least_one_item_required(self) -> None:
        with self.assertRaises(CreditNoteCalculationError):
            calculate_credit_note_totals(
                tax_mode="NO_TAX", discount_type="PERCENTAGE", discount_value=Decimal("0"), lines=[]
            )


class NumberingTests(CreditNoteTestBase):
    def test_first_number_uses_company_prefix(self) -> None:
        self.assertEqual(generate_credit_note_number(self.company), "CN-0001")

    def test_custom_prefix_respected(self) -> None:
        self.company.credit_note_prefix = "CRN-"
        self.company.save(update_fields=["credit_note_prefix"])
        self.assertEqual(generate_credit_note_number(self.company), "CRN-0001")


class CreditLimitTests(CreditNoteTestBase):
    def test_credit_note_within_limit_allowed(self) -> None:
        invoice = self._create_finalized_invoice(grand_total=Decimal("50000.00"))
        validate_credit_amount(sales_invoice=invoice, total_amount=Decimal("40000.00"))

    def test_credit_note_exceeding_invoice_total_rejected(self) -> None:
        invoice = self._create_finalized_invoice(grand_total=Decimal("50000.00"))
        with self.assertRaises(CreditNoteCalculationError):
            validate_credit_amount(sales_invoice=invoice, total_amount=Decimal("60000.00"))

    def test_existing_credit_notes_reduce_eligible_amount(self) -> None:
        invoice = self._create_finalized_invoice(grand_total=Decimal("50000.00"))
        first = self._create_draft_credit_note(invoice, amount=Decimal("10000.00"))
        record_credit_note(first)

        # Remaining eligible: 50000 - 10000 = 40000
        validate_credit_amount(sales_invoice=invoice, total_amount=Decimal("40000.00"))
        with self.assertRaises(CreditNoteCalculationError):
            validate_credit_amount(sales_invoice=invoice, total_amount=Decimal("40000.01"))

    def test_draft_credit_notes_do_not_count_toward_eligible_amount(self) -> None:
        invoice = self._create_finalized_invoice(grand_total=Decimal("50000.00"))
        self._create_draft_credit_note(invoice, amount=Decimal("40000.00"))
        # Still a draft — hasn't consumed any credit capacity yet.
        validate_credit_amount(sales_invoice=invoice, total_amount=Decimal("50000.00"))

    def test_cancelled_credit_notes_do_not_count_toward_eligible_amount(self) -> None:
        invoice = self._create_finalized_invoice(grand_total=Decimal("50000.00"))
        first = self._create_draft_credit_note(invoice, amount=Decimal("10000.00"))
        record_credit_note(first)
        cancel_credit_note(first)
        validate_credit_amount(sales_invoice=invoice, total_amount=Decimal("50000.00"))


class LifecycleTests(CreditNoteTestBase):
    def test_record_creates_adjustment_and_updates_invoice(self) -> None:
        invoice = self._create_finalized_invoice(grand_total=Decimal("50000.00"))
        credit_note = self._create_draft_credit_note(invoice, amount=Decimal("10000.00"))

        record_credit_note(credit_note)
        invoice.refresh_from_db()

        self.assertEqual(credit_note.status, CreditNote.Status.FULLY_ADJUSTED)
        self.assertEqual(credit_note.adjusted_amount, Decimal("10000.00"))
        self.assertEqual(credit_note.remaining_amount, Decimal("0.00"))
        self.assertEqual(invoice.credited_amount, Decimal("10000.00"))
        self.assertTrue(
            CreditNoteAdjustment.objects.filter(
                credit_note=credit_note, sales_invoice=invoice
            ).exists()
        )

    def test_record_rejects_non_draft(self) -> None:
        invoice = self._create_finalized_invoice()
        credit_note = self._create_draft_credit_note(invoice)
        record_credit_note(credit_note)
        with self.assertRaises(CreditNoteCalculationError):
            record_credit_note(credit_note)

    def test_cancel_requires_non_draft(self) -> None:
        invoice = self._create_finalized_invoice()
        credit_note = self._create_draft_credit_note(invoice)
        with self.assertRaises(CreditNoteCalculationError):
            cancel_credit_note(credit_note)

    def test_cancel_reverses_invoice_credited_amount(self) -> None:
        invoice = self._create_finalized_invoice(grand_total=Decimal("50000.00"))
        credit_note = self._create_draft_credit_note(invoice, amount=Decimal("10000.00"))
        record_credit_note(credit_note)

        cancel_credit_note(credit_note)
        invoice.refresh_from_db()

        self.assertEqual(credit_note.status, CreditNote.Status.CANCELLED)
        self.assertEqual(invoice.credited_amount, Decimal("0.00"))

    def test_cancel_twice_rejected(self) -> None:
        invoice = self._create_finalized_invoice()
        credit_note = self._create_draft_credit_note(invoice)
        record_credit_note(credit_note)
        cancel_credit_note(credit_note)
        with self.assertRaises(CreditNoteCalculationError):
            cancel_credit_note(credit_note)

    def test_duplicate_creates_new_draft_with_new_number(self) -> None:
        invoice = self._create_finalized_invoice()
        credit_note = self._create_draft_credit_note(invoice, amount=Decimal("10000.00"))
        record_credit_note(credit_note)

        duplicate = duplicate_credit_note(credit_note, created_by=self.user)

        self.assertNotEqual(duplicate.id, credit_note.id)
        self.assertNotEqual(duplicate.credit_note_number, credit_note.credit_note_number)
        self.assertEqual(duplicate.status, CreditNote.Status.DRAFT)
        self.assertEqual(duplicate.adjusted_amount, Decimal("0.00"))
        self.assertEqual(duplicate.sales_invoice_id, credit_note.sales_invoice_id)
        self.assertEqual(duplicate.total_amount, credit_note.total_amount)

    def test_duplicate_succeeds_even_when_original_consumed_full_eligible_amount(self) -> None:
        """Duplicating must always succeed as an editable draft — see services docstring."""
        invoice = self._create_finalized_invoice(grand_total=Decimal("10000.00"))
        credit_note = self._create_draft_credit_note(invoice, amount=Decimal("10000.00"))
        record_credit_note(credit_note)

        duplicate = duplicate_credit_note(credit_note, created_by=self.user)
        self.assertEqual(duplicate.status, CreditNote.Status.DRAFT)


class InvoiceIntegrationTests(CreditNoteTestBase):
    def test_invoice_payment_and_credit_note_combined_outstanding(self) -> None:
        """Spec §51 end-to-end scenario, at the service layer."""
        from apps.payments.services import create_payment_in, receive_payment_in

        invoice = self._create_finalized_invoice(grand_total=Decimal("50000.00"))

        payment = create_payment_in(
            company=self.company,
            created_by=self.user,
            party=self.customer,
            payment_date=timezone.localdate(),
            amount=Decimal("20000.00"),
            payment_mode="OTHER",
            reference_number="",
            notes="",
            allocations=[{"invoice": invoice, "amount": Decimal("20000.00")}],
        )
        receive_payment_in(payment)
        invoice.refresh_from_db()
        self.assertEqual(invoice.balance_amount, Decimal("30000.00"))

        credit_note = self._create_draft_credit_note(invoice, amount=Decimal("10000.00"))
        record_credit_note(credit_note)
        invoice.refresh_from_db()

        self.assertEqual(invoice.paid_amount, Decimal("20000.00"))
        self.assertEqual(invoice.credited_amount, Decimal("10000.00"))
        self.assertEqual(invoice.balance_amount, Decimal("20000.00"))
        self.assertEqual(invoice.status, SalesInvoice.Status.PARTIALLY_PAID)

        cancel_credit_note(credit_note)
        invoice.refresh_from_db()
        self.assertEqual(invoice.balance_amount, Decimal("30000.00"))

    def test_invoice_fully_settled_by_payment_plus_credit_note(self) -> None:
        invoice = self._create_finalized_invoice(grand_total=Decimal("50000.00"))
        from apps.payments.services import create_payment_in, receive_payment_in

        payment = create_payment_in(
            company=self.company,
            created_by=self.user,
            party=self.customer,
            payment_date=timezone.localdate(),
            amount=Decimal("20000.00"),
            payment_mode="OTHER",
            reference_number="",
            notes="",
            allocations=[{"invoice": invoice, "amount": Decimal("20000.00")}],
        )
        receive_payment_in(payment)

        credit_note = self._create_draft_credit_note(invoice, amount=Decimal("30000.00"))
        record_credit_note(credit_note)
        invoice.refresh_from_db()

        self.assertEqual(invoice.balance_amount, Decimal("0.00"))
        self.assertEqual(invoice.status, SalesInvoice.Status.PAID)

    def test_cannot_cancel_invoice_with_valid_credit_note(self) -> None:
        from apps.sales.services import InvoiceCalculationError, cancel_invoice

        invoice = self._create_finalized_invoice()
        credit_note = self._create_draft_credit_note(invoice, amount=Decimal("5000.00"))
        record_credit_note(credit_note)
        invoice.refresh_from_db()

        with self.assertRaises(InvoiceCalculationError):
            cancel_invoice(invoice)
