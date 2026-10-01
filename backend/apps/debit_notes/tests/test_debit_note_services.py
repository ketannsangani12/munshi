from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from apps.companies.models import Company
from apps.debit_notes.models import DebitNote, DebitNoteAdjustment
from apps.debit_notes.services import (
    DebitNoteCalculationError,
    apply_calculated_items,
    calculate_debit_note_totals,
    cancel_debit_note,
    duplicate_debit_note,
    generate_debit_note_number,
    record_debit_note,
    validate_debit_amount,
)
from apps.items.models import Item, ItemCategory, Unit
from apps.parties.models import Party
from apps.purchases.models import PurchaseBill
from apps.purchases.services import apply_calculated_items as apply_bill_items
from apps.purchases.services import finalize_bill, generate_bill_number
from apps.users.models import User


class DebitNoteTestBase(TestCase):
    def setUp(self) -> None:
        self.company = Company.objects.create(name="Munshi Test Co")
        self.user = User.objects.create_user(
            email="owner@example.com", password="Str0ng-Passw0rd!", company=self.company
        )
        self.supplier = Party.objects.create(
            company=self.company, name="ABC Textile", party_type=Party.PartyType.SUPPLIER
        )
        self.category = ItemCategory.objects.get(company=self.company, name="Chundadi")
        self.unit = Unit.objects.get(company=self.company, name="Piece")
        self.item = Item.objects.create(
            company=self.company,
            name="Cotton Fabric",
            item_type=Item.ItemType.MATERIAL,
            category=self.category,
            unit=self.unit,
            purchase_price=Decimal("2000.00"),
            gst_rate=Decimal("5.00"),
        )

    def _create_finalized_bill(self, *, total: Decimal = Decimal("50000.00")) -> PurchaseBill:
        # NO_TAX + a quantity that divides evenly: total == taxable amount
        # exactly, with zero rounding drift.
        quantity = total / Decimal("2000.00")
        bill = PurchaseBill.objects.create(
            company=self.company,
            bill_number=generate_bill_number(self.company),
            party=self.supplier,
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
                    "quantity": quantity,
                    "rate": Decimal("2000.00"),
                    "discount_type": "PERCENTAGE",
                    "discount_value": Decimal("0"),
                    "gst_rate": Decimal("0"),
                }
            ],
        )
        finalize_bill(bill)
        return bill

    def _create_draft_debit_note(
        self, bill: PurchaseBill, *, amount: Decimal = Decimal("10000.00")
    ) -> DebitNote:
        debit_note = DebitNote.objects.create(
            company=self.company,
            debit_note_number=generate_debit_note_number(self.company),
            debit_note_date=timezone.localdate(),
            party=self.supplier,
            purchase_bill=bill,
            reason=DebitNote.Reason.PURCHASE_RETURN,
        )
        quantity = amount / Decimal("2000.00")
        apply_calculated_items(
            debit_note,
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
        return debit_note


class CalculationTests(DebitNoteTestBase):
    def test_no_tax(self) -> None:
        result = calculate_debit_note_totals(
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
        result = calculate_debit_note_totals(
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
        result = calculate_debit_note_totals(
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
        result = calculate_debit_note_totals(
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
        with self.assertRaises(DebitNoteCalculationError):
            calculate_debit_note_totals(
                tax_mode="NO_TAX", discount_type="PERCENTAGE", discount_value=Decimal("0"), lines=[]
            )


class NumberingTests(DebitNoteTestBase):
    def test_first_number_uses_company_prefix(self) -> None:
        self.assertEqual(generate_debit_note_number(self.company), "DN-0001")

    def test_custom_prefix_respected(self) -> None:
        self.company.debit_note_prefix = "DBN-"
        self.company.save(update_fields=["debit_note_prefix"])
        self.assertEqual(generate_debit_note_number(self.company), "DBN-0001")


class EligibleAmountTests(DebitNoteTestBase):
    """
    §10 of the spec: eligible debit amount = Bill Total - Payment Out -
    existing Debit Notes — deliberately DIFFERENT from Credit Note's own
    rule (which ignores payments) — see docs/DEBIT_NOTE_MODULE.md.
    """

    def test_debit_note_within_limit_allowed(self) -> None:
        bill = self._create_finalized_bill(total=Decimal("50000.00"))
        validate_debit_amount(purchase_bill=bill, total_amount=Decimal("50000.00"))

    def test_debit_note_exceeding_bill_total_rejected(self) -> None:
        bill = self._create_finalized_bill(total=Decimal("50000.00"))
        with self.assertRaises(DebitNoteCalculationError):
            validate_debit_amount(purchase_bill=bill, total_amount=Decimal("60000.00"))

    def test_payment_out_reduces_eligible_amount(self) -> None:
        from apps.payments.services import create_payment_out, pay_payment_out

        bill = self._create_finalized_bill(total=Decimal("50000.00"))
        payment = create_payment_out(
            company=self.company,
            created_by=self.user,
            party=self.supplier,
            payment_date=timezone.localdate(),
            amount=Decimal("20000.00"),
            payment_mode="OTHER",
            reference_number="",
            notes="",
            allocations=[{"purchase_bill": bill, "amount": Decimal("20000.00")}],
        )
        pay_payment_out(payment)
        bill.refresh_from_db()

        # Eligible: 50000 - 20000 (paid) - 0 (no debit notes yet) = 30000
        validate_debit_amount(purchase_bill=bill, total_amount=Decimal("30000.00"))
        with self.assertRaises(DebitNoteCalculationError):
            validate_debit_amount(purchase_bill=bill, total_amount=Decimal("30000.01"))

    def test_existing_debit_notes_reduce_eligible_amount(self) -> None:
        bill = self._create_finalized_bill(total=Decimal("50000.00"))
        first = self._create_draft_debit_note(bill, amount=Decimal("10000.00"))
        record_debit_note(first)
        bill.refresh_from_db()

        # Eligible: 50000 - 0 (paid) - 10000 (existing DN) = 40000
        validate_debit_amount(purchase_bill=bill, total_amount=Decimal("40000.00"))
        with self.assertRaises(DebitNoteCalculationError):
            validate_debit_amount(purchase_bill=bill, total_amount=Decimal("40000.01"))

    def test_draft_debit_notes_do_not_count_toward_eligible_amount(self) -> None:
        bill = self._create_finalized_bill(total=Decimal("50000.00"))
        self._create_draft_debit_note(bill, amount=Decimal("40000.00"))
        validate_debit_amount(purchase_bill=bill, total_amount=Decimal("50000.00"))

    def test_cancelled_debit_notes_do_not_count_toward_eligible_amount(self) -> None:
        bill = self._create_finalized_bill(total=Decimal("50000.00"))
        first = self._create_draft_debit_note(bill, amount=Decimal("10000.00"))
        record_debit_note(first)
        cancel_debit_note(first)
        bill.refresh_from_db()
        validate_debit_amount(purchase_bill=bill, total_amount=Decimal("50000.00"))


class LifecycleTests(DebitNoteTestBase):
    def test_record_creates_adjustment_and_updates_bill(self) -> None:
        bill = self._create_finalized_bill(total=Decimal("50000.00"))
        debit_note = self._create_draft_debit_note(bill, amount=Decimal("10000.00"))

        record_debit_note(debit_note)
        bill.refresh_from_db()

        self.assertEqual(debit_note.status, DebitNote.Status.FULLY_ADJUSTED)
        self.assertEqual(debit_note.adjusted_amount, Decimal("10000.00"))
        self.assertEqual(debit_note.remaining_amount, Decimal("0.00"))
        self.assertEqual(bill.debited_amount, Decimal("10000.00"))
        self.assertTrue(
            DebitNoteAdjustment.objects.filter(debit_note=debit_note, purchase_bill=bill).exists()
        )

    def test_record_rejects_non_draft(self) -> None:
        bill = self._create_finalized_bill()
        debit_note = self._create_draft_debit_note(bill)
        record_debit_note(debit_note)
        with self.assertRaises(DebitNoteCalculationError):
            record_debit_note(debit_note)

    def test_cancel_requires_non_draft(self) -> None:
        bill = self._create_finalized_bill()
        debit_note = self._create_draft_debit_note(bill)
        with self.assertRaises(DebitNoteCalculationError):
            cancel_debit_note(debit_note)

    def test_cancel_reverses_bill_debited_amount(self) -> None:
        bill = self._create_finalized_bill(total=Decimal("50000.00"))
        debit_note = self._create_draft_debit_note(bill, amount=Decimal("10000.00"))
        record_debit_note(debit_note)

        cancel_debit_note(debit_note)
        bill.refresh_from_db()

        self.assertEqual(debit_note.status, DebitNote.Status.CANCELLED)
        self.assertEqual(bill.debited_amount, Decimal("0.00"))

    def test_cancel_twice_rejected(self) -> None:
        bill = self._create_finalized_bill()
        debit_note = self._create_draft_debit_note(bill)
        record_debit_note(debit_note)
        cancel_debit_note(debit_note)
        with self.assertRaises(DebitNoteCalculationError):
            cancel_debit_note(debit_note)

    def test_duplicate_creates_new_draft_with_new_number(self) -> None:
        bill = self._create_finalized_bill()
        debit_note = self._create_draft_debit_note(bill, amount=Decimal("10000.00"))
        record_debit_note(debit_note)

        duplicate = duplicate_debit_note(debit_note, created_by=self.user)

        self.assertNotEqual(duplicate.id, debit_note.id)
        self.assertNotEqual(duplicate.debit_note_number, debit_note.debit_note_number)
        self.assertEqual(duplicate.status, DebitNote.Status.DRAFT)
        self.assertEqual(duplicate.adjusted_amount, Decimal("0.00"))
        self.assertEqual(duplicate.purchase_bill_id, debit_note.purchase_bill_id)
        self.assertEqual(duplicate.total_amount, debit_note.total_amount)

    def test_duplicate_succeeds_even_when_original_consumed_full_eligible_amount(self) -> None:
        bill = self._create_finalized_bill(total=Decimal("10000.00"))
        debit_note = self._create_draft_debit_note(bill, amount=Decimal("10000.00"))
        record_debit_note(debit_note)

        duplicate = duplicate_debit_note(debit_note, created_by=self.user)
        self.assertEqual(duplicate.status, DebitNote.Status.DRAFT)


class PaymentOutIntegrationTests(DebitNoteTestBase):
    def test_bill_payment_and_debit_note_combined_outstanding(self) -> None:
        """Spec §32 end-to-end scenario, at the service layer."""
        from apps.payments.services import create_payment_out, pay_payment_out

        bill = self._create_finalized_bill(total=Decimal("100000.00"))

        payment1 = create_payment_out(
            company=self.company,
            created_by=self.user,
            party=self.supplier,
            payment_date=timezone.localdate(),
            amount=Decimal("30000.00"),
            payment_mode="OTHER",
            reference_number="",
            notes="",
            allocations=[{"purchase_bill": bill, "amount": Decimal("30000.00")}],
        )
        pay_payment_out(payment1)
        bill.refresh_from_db()
        self.assertEqual(bill.balance_amount, Decimal("70000.00"))

        debit_note = self._create_draft_debit_note(bill, amount=Decimal("20000.00"))
        record_debit_note(debit_note)
        bill.refresh_from_db()

        self.assertEqual(bill.paid_amount, Decimal("30000.00"))
        self.assertEqual(bill.debited_amount, Decimal("20000.00"))
        self.assertEqual(bill.balance_amount, Decimal("50000.00"))
        self.assertEqual(bill.status, PurchaseBill.Status.PARTIALLY_PAID)

        payment2 = create_payment_out(
            company=self.company,
            created_by=self.user,
            party=self.supplier,
            payment_date=timezone.localdate(),
            amount=Decimal("50000.00"),
            payment_mode="OTHER",
            reference_number="",
            notes="",
            allocations=[{"purchase_bill": bill, "amount": Decimal("50000.00")}],
        )
        pay_payment_out(payment2)
        bill.refresh_from_db()

        self.assertEqual(bill.balance_amount, Decimal("0.00"))
        self.assertEqual(bill.status, PurchaseBill.Status.PAID)

        cancel_debit_note(debit_note)
        bill.refresh_from_db()
        self.assertEqual(bill.balance_amount, Decimal("20000.00"))

    def test_cannot_cancel_bill_with_valid_debit_note(self) -> None:
        from apps.purchases.services import PurchaseBillCalculationError, cancel_bill

        bill = self._create_finalized_bill()
        debit_note = self._create_draft_debit_note(bill, amount=Decimal("5000.00"))
        record_debit_note(debit_note)
        bill.refresh_from_db()

        with self.assertRaises(PurchaseBillCalculationError):
            cancel_bill(bill)
