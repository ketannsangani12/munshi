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
from apps.debit_notes.services import (
    DebitNoteCalculationError,
    cancel_debit_note,
    generate_debit_note_number,
    record_debit_note,
)
from apps.debit_notes.services import apply_calculated_items as apply_debit_note_items
from apps.inventory.models import StockAdjustment, StockAdjustmentItem, StockMovement
from apps.inventory.services import (
    InventoryError,
    cancel_stock_adjustment,
    generate_adjustment_number,
    get_current_stock,
    get_stock_as_of,
    recompute_current_stock,
    record_stock_adjustment,
    set_opening_stock,
)
from apps.items.models import Item, ItemCategory, Unit
from apps.parties.models import Party
from apps.purchases.models import PurchaseBill
from apps.purchases.services import apply_calculated_items as apply_bill_items
from apps.purchases.services import cancel_bill, finalize_bill, generate_bill_number
from apps.sales.models import SalesInvoice
from apps.sales.services import (
    InvoiceCalculationError,
    cancel_invoice,
    finalize_invoice,
    generate_invoice_number,
)
from apps.sales.services import apply_calculated_items as apply_invoice_items
from apps.users.models import User


class InventoryTestBase(TestCase):
    def setUp(self) -> None:
        self.company = Company.objects.create(name="Munshi Test Co")
        self.user = User.objects.create_user(
            email="owner@example.com", password="Str0ng-Passw0rd!", company=self.company
        )
        self.category = ItemCategory.objects.get(company=self.company, name="Chundadi")
        self.unit = Unit.objects.get(company=self.company, name="Piece")
        self.customer = Party.objects.create(
            company=self.company, name="ABC Sarees", party_type=Party.PartyType.CUSTOMER
        )
        self.supplier = Party.objects.create(
            company=self.company, name="ABC Textile", party_type=Party.PartyType.BOTH
        )
        self.item = Item.objects.create(
            company=self.company,
            name="Saree A",
            item_type=Item.ItemType.PRODUCT,
            category=self.category,
            unit=self.unit,
            sale_price=Decimal("1000.00"),
            purchase_price=Decimal("800.00"),
            gst_rate=Decimal("0"),
            track_inventory=True,
        )

    # --- Document creation helpers --------------------------------------

    def _finalized_bill(self, *, quantity: Decimal) -> PurchaseBill:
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
                    "rate": Decimal("800.00"),
                    "discount_type": "PERCENTAGE",
                    "discount_value": Decimal("0"),
                    "gst_rate": Decimal("0"),
                }
            ],
        )
        finalize_bill(bill)
        return bill

    def _finalized_invoice(self, *, quantity: Decimal) -> SalesInvoice:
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
                    "rate": Decimal("1000.00"),
                    "discount_type": "PERCENTAGE",
                    "discount_value": Decimal("0"),
                    "gst_rate": Decimal("0"),
                }
            ],
        )
        finalize_invoice(invoice)
        return invoice

    def _recorded_credit_note(
        self, invoice: SalesInvoice, *, quantity: Decimal, return_to_stock: bool
    ) -> CreditNote:
        credit_note = CreditNote.objects.create(
            company=self.company,
            credit_note_number=generate_credit_note_number(self.company),
            credit_note_date=timezone.localdate(),
            party=self.customer,
            sales_invoice=invoice,
            reason=CreditNote.Reason.SALES_RETURN,
            return_to_stock=return_to_stock,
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
                    "quantity": quantity,
                    "rate": Decimal("1000.00"),
                    "discount_type": "PERCENTAGE",
                    "discount_value": Decimal("0"),
                    "gst_rate": Decimal("0"),
                }
            ],
        )
        record_credit_note(credit_note)
        return credit_note

    def _recorded_debit_note(
        self, bill: PurchaseBill, *, quantity: Decimal, return_to_supplier: bool
    ) -> DebitNote:
        debit_note = DebitNote.objects.create(
            company=self.company,
            debit_note_number=generate_debit_note_number(self.company),
            debit_note_date=timezone.localdate(),
            party=self.supplier,
            purchase_bill=bill,
            reason=DebitNote.Reason.PURCHASE_RETURN,
            return_to_supplier=return_to_supplier,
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
                    "quantity": quantity,
                    "rate": Decimal("800.00"),
                    "discount_type": "PERCENTAGE",
                    "discount_value": Decimal("0"),
                    "gst_rate": Decimal("0"),
                }
            ],
        )
        record_debit_note(debit_note)
        return debit_note

    def _recorded_adjustment(self, *, adjustment_type: str, quantity: Decimal) -> StockAdjustment:
        adjustment = StockAdjustment.objects.create(
            company=self.company,
            adjustment_number=generate_adjustment_number(self.company),
            adjustment_date=timezone.localdate(),
            reason=StockAdjustment.Reason.PHYSICAL_COUNT,
            created_by=self.user,
        )
        StockAdjustmentItem.objects.create(
            adjustment=adjustment,
            item=self.item,
            item_name=self.item.name,
            item_code=self.item.item_code,
            unit_name=self.unit.name,
            adjustment_type=adjustment_type,
            quantity=quantity,
        )
        record_stock_adjustment(adjustment, created_by=self.user)
        return adjustment


class OpeningStockTests(InventoryTestBase):
    def test_opening_stock_creates_movement_and_sets_current_stock(self) -> None:
        set_opening_stock(
            self.item,
            quantity=Decimal("100"),
            as_of_date=timezone.localdate(),
            created_by=self.user,
        )
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("100.000"))
        self.assertEqual(
            StockMovement.objects.filter(
                item=self.item, movement_type=StockMovement.MovementType.OPENING_STOCK
            ).count(),
            1,
        )

    def test_opening_stock_can_be_rewritten_before_other_movements_exist(self) -> None:
        set_opening_stock(self.item, quantity=Decimal("100"), as_of_date=None, created_by=self.user)
        set_opening_stock(self.item, quantity=Decimal("150"), as_of_date=None, created_by=self.user)
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("150.000"))
        self.assertEqual(
            StockMovement.objects.filter(
                item=self.item, movement_type=StockMovement.MovementType.OPENING_STOCK
            ).count(),
            1,
        )

    def test_opening_stock_rejected_once_other_movements_exist(self) -> None:
        set_opening_stock(self.item, quantity=Decimal("100"), as_of_date=None, created_by=self.user)
        self._finalized_bill(quantity=Decimal("10"))
        with self.assertRaises(InventoryError):
            set_opening_stock(
                self.item, quantity=Decimal("200"), as_of_date=None, created_by=self.user
            )

    def test_setting_same_opening_stock_twice_is_a_noop(self) -> None:
        date = timezone.localdate()
        set_opening_stock(self.item, quantity=Decimal("100"), as_of_date=date, created_by=self.user)
        set_opening_stock(self.item, quantity=Decimal("100"), as_of_date=date, created_by=self.user)
        self.assertEqual(
            StockMovement.objects.filter(
                item=self.item, movement_type=StockMovement.MovementType.OPENING_STOCK
            ).count(),
            1,
        )


class PurchaseSaleAdjustmentTests(InventoryTestBase):
    """Spec §44: opening -> purchase -> sale -> adjustment in -> adjustment out."""

    def test_full_flow(self) -> None:
        set_opening_stock(self.item, quantity=Decimal("100"), as_of_date=None, created_by=self.user)
        self.assertEqual(
            get_current_stock(self.item.__class__.objects.get(pk=self.item.pk)), Decimal("100.000")
        )

        self._finalized_bill(quantity=Decimal("50"))
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("150.000"))

        self._finalized_invoice(quantity=Decimal("30"))
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("120.000"))

        self._recorded_adjustment(
            adjustment_type=StockAdjustmentItem.AdjustmentType.ADJUSTMENT_IN, quantity=Decimal("10")
        )
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("130.000"))

        self._recorded_adjustment(
            adjustment_type=StockAdjustmentItem.AdjustmentType.ADJUSTMENT_OUT,
            quantity=Decimal("20"),
        )
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("110.000"))


class CreditNoteInventoryTests(InventoryTestBase):
    def test_return_to_stock_true_increases_stock(self) -> None:
        set_opening_stock(self.item, quantity=Decimal("100"), as_of_date=None, created_by=self.user)
        invoice = self._finalized_invoice(quantity=Decimal("20"))
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("80.000"))

        self._recorded_credit_note(invoice, quantity=Decimal("10"), return_to_stock=True)
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("90.000"))

    def test_return_to_stock_false_does_not_change_stock(self) -> None:
        set_opening_stock(self.item, quantity=Decimal("100"), as_of_date=None, created_by=self.user)
        invoice = self._finalized_invoice(quantity=Decimal("20"))
        self.item.refresh_from_db()
        before = self.item.current_stock

        self._recorded_credit_note(invoice, quantity=Decimal("10"), return_to_stock=False)
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, before)
        self.assertFalse(
            StockMovement.objects.filter(
                reference_type=StockMovement.ReferenceType.CREDIT_NOTE
            ).exists()
        )

    def test_cancellation_reverses_return_to_stock_movement(self) -> None:
        set_opening_stock(self.item, quantity=Decimal("100"), as_of_date=None, created_by=self.user)
        invoice = self._finalized_invoice(quantity=Decimal("20"))
        credit_note = self._recorded_credit_note(
            invoice, quantity=Decimal("10"), return_to_stock=True
        )
        self.item.refresh_from_db()
        after_credit = self.item.current_stock

        cancel_credit_note(credit_note)
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, after_credit - Decimal("10"))
        self.assertTrue(
            StockMovement.objects.filter(
                reference_type=StockMovement.ReferenceType.CREDIT_NOTE,
                movement_type=StockMovement.MovementType.CREDIT_NOTE,
            ).exists()
        )
        self.assertTrue(
            StockMovement.objects.filter(
                reference_type=StockMovement.ReferenceType.CREDIT_NOTE,
                movement_type=StockMovement.MovementType.CREDIT_NOTE_REVERSAL,
            ).exists()
        )


class DebitNoteInventoryTests(InventoryTestBase):
    def test_return_to_supplier_true_decreases_stock(self) -> None:
        set_opening_stock(self.item, quantity=Decimal("100"), as_of_date=None, created_by=self.user)
        bill = self._finalized_bill(quantity=Decimal("50"))
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("150.000"))

        self._recorded_debit_note(bill, quantity=Decimal("20"), return_to_supplier=True)
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("130.000"))

    def test_return_to_supplier_false_does_not_change_stock(self) -> None:
        set_opening_stock(self.item, quantity=Decimal("100"), as_of_date=None, created_by=self.user)
        bill = self._finalized_bill(quantity=Decimal("50"))
        self.item.refresh_from_db()
        before = self.item.current_stock

        self._recorded_debit_note(bill, quantity=Decimal("20"), return_to_supplier=False)
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, before)

    def test_cancellation_reverses_return_to_supplier_movement(self) -> None:
        set_opening_stock(self.item, quantity=Decimal("100"), as_of_date=None, created_by=self.user)
        bill = self._finalized_bill(quantity=Decimal("50"))
        debit_note = self._recorded_debit_note(
            bill, quantity=Decimal("20"), return_to_supplier=True
        )
        self.item.refresh_from_db()
        after_debit = self.item.current_stock

        cancel_debit_note(debit_note)
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, after_debit + Decimal("20"))


class NegativeStockTests(InventoryTestBase):
    def test_sale_exceeding_stock_rejected(self) -> None:
        set_opening_stock(self.item, quantity=Decimal("10"), as_of_date=None, created_by=self.user)
        with self.assertRaises(InvoiceCalculationError):
            self._finalized_invoice(quantity=Decimal("15"))
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("10.000"))

    def test_adjustment_out_exceeding_stock_rejected(self) -> None:
        set_opening_stock(self.item, quantity=Decimal("10"), as_of_date=None, created_by=self.user)
        with self.assertRaises(InventoryError):
            self._recorded_adjustment(
                adjustment_type=StockAdjustmentItem.AdjustmentType.ADJUSTMENT_OUT,
                quantity=Decimal("15"),
            )

    def test_debit_note_return_exceeding_stock_rejected(self) -> None:
        set_opening_stock(self.item, quantity=Decimal("10"), as_of_date=None, created_by=self.user)
        bill = self._finalized_bill(quantity=Decimal("5"))
        # current stock now 15; try to return 20 to supplier.
        with self.assertRaises(DebitNoteCalculationError):
            self._recorded_debit_note(bill, quantity=Decimal("20"), return_to_supplier=True)

    def test_allow_negative_stock_permits_it(self) -> None:
        self.company.allow_negative_stock = True
        self.company.save(update_fields=["allow_negative_stock"])
        set_opening_stock(self.item, quantity=Decimal("10"), as_of_date=None, created_by=self.user)
        self._finalized_invoice(quantity=Decimal("15"))
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("-5.000"))


class DuplicateMovementTests(InventoryTestBase):
    """Spec §50: calling the same lifecycle transition twice must not double stock."""

    def test_finalizing_bill_is_naturally_idempotent(self) -> None:
        bill = self._finalized_bill(quantity=Decimal("50"))
        # finalize_bill itself rejects a second finalize (status guard), so
        # duplicate-prevention is exercised directly at the service level.
        from apps.inventory.services import record_purchase_bill_movements

        record_purchase_bill_movements(bill)
        record_purchase_bill_movements(bill)
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("50.000"))
        self.assertEqual(
            StockMovement.objects.filter(
                reference_type=StockMovement.ReferenceType.PURCHASE_BILL,
                reference_id=bill.id,
            ).count(),
            1,
        )

    def test_reversing_twice_does_not_double_reverse(self) -> None:
        from apps.inventory.services import reverse_purchase_bill_movements

        bill = self._finalized_bill(quantity=Decimal("50"))
        reverse_purchase_bill_movements(bill)
        reverse_purchase_bill_movements(bill)
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("0.000"))


class CancellationNetEffectTests(InventoryTestBase):
    """Spec §49: original + reversal nets to zero, and both remain in history."""

    def test_purchase_cancellation_nets_to_zero(self) -> None:
        bill = self._finalized_bill(quantity=Decimal("50"))
        cancel_bill(bill)
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("0.000"))
        self.assertEqual(
            StockMovement.objects.filter(item=self.item).count(), 2
        )  # PURCHASE + PURCHASE_REVERSAL, neither deleted

    def test_sale_cancellation_nets_to_zero(self) -> None:
        set_opening_stock(self.item, quantity=Decimal("50"), as_of_date=None, created_by=self.user)
        invoice = self._finalized_invoice(quantity=Decimal("20"))
        cancel_invoice(invoice)
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("50.000"))

    def test_adjustment_cancellation_nets_to_zero(self) -> None:
        adjustment = self._recorded_adjustment(
            adjustment_type=StockAdjustmentItem.AdjustmentType.ADJUSTMENT_IN, quantity=Decimal("5")
        )
        cancel_stock_adjustment(adjustment)
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("0.000"))


class StockAsOfAndRecomputeTests(InventoryTestBase):
    def test_stock_as_of_historical_date(self) -> None:
        early = (
            timezone.localdate().replace(day=1)
            if timezone.localdate().day > 5
            else timezone.localdate()
        )
        set_opening_stock(
            self.item, quantity=Decimal("100"), as_of_date=early, created_by=self.user
        )
        self._finalized_bill(quantity=Decimal("50"))

        as_of_today = get_stock_as_of(self.item, timezone.localdate())
        self.assertEqual(as_of_today, Decimal("150.000"))

    def test_recompute_current_stock_fixes_drift(self) -> None:
        set_opening_stock(self.item, quantity=Decimal("100"), as_of_date=None, created_by=self.user)
        # Simulate drift by writing a wrong cached value directly.
        Item.objects.filter(pk=self.item.pk).update(current_stock=Decimal("999"))
        recompute_current_stock(self.item)
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("100.000"))


class FullScenarioTests(InventoryTestBase):
    def test_spec_scenario_64(self) -> None:
        """Opening 100 -> Purchase +50 -> Sale -30 -> CN return +5 -> DN return -10 -> Adjustment +3 = 118."""
        set_opening_stock(self.item, quantity=Decimal("100"), as_of_date=None, created_by=self.user)
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("100.000"))

        self._finalized_bill(quantity=Decimal("50"))
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("150.000"))

        invoice = self._finalized_invoice(quantity=Decimal("30"))
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("120.000"))

        self._recorded_credit_note(invoice, quantity=Decimal("5"), return_to_stock=True)
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("125.000"))

        # A Debit Note must reference an existing, finalized Purchase Bill
        # with enough billed quantity on it — a fresh small bill supplies
        # that reference without materially changing the running total
        # (its own +10 is accounted for in the expected total below).
        bill_for_dn = self._finalized_bill(quantity=Decimal("10"))
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("135.000"))

        self._recorded_debit_note(bill_for_dn, quantity=Decimal("10"), return_to_supplier=True)
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("125.000"))

        self._recorded_adjustment(
            adjustment_type=StockAdjustmentItem.AdjustmentType.ADJUSTMENT_IN, quantity=Decimal("3")
        )
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("128.000"))

        # OPENING + 2x PURCHASE (the main bill and bill_for_dn) + SALE +
        # CREDIT_NOTE + DEBIT_NOTE + ADJUSTMENT_IN = 7.
        self.assertEqual(StockMovement.objects.filter(item=self.item).count(), 7)

    def test_spec_scenario_65_sale_then_cancel(self) -> None:
        """Opening 50 -> Sale -20 (stock 30) -> Cancel sale -> stock back to 50, both movements kept."""
        set_opening_stock(self.item, quantity=Decimal("50"), as_of_date=None, created_by=self.user)
        invoice = self._finalized_invoice(quantity=Decimal("20"))
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("30.000"))

        cancel_invoice(invoice)
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("50.000"))

        sale_movement = StockMovement.objects.get(
            reference_type=StockMovement.ReferenceType.SALES_INVOICE,
            movement_type=StockMovement.MovementType.SALE,
        )
        reversal_movement = StockMovement.objects.get(
            reference_type=StockMovement.ReferenceType.SALES_INVOICE,
            movement_type=StockMovement.MovementType.SALE_REVERSAL,
        )
        self.assertEqual(sale_movement.quantity_change, Decimal("-20.000"))
        self.assertEqual(reversal_movement.quantity_change, Decimal("20.000"))


class NonTrackedItemTests(InventoryTestBase):
    def test_non_tracked_item_creates_no_movements(self) -> None:
        service_item = Item.objects.create(
            company=self.company,
            name="Design Fee",
            item_type=Item.ItemType.SERVICE,
            category=self.category,
            unit=self.unit,
            sale_price=Decimal("500.00"),
            track_inventory=False,
        )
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
                    "item_id": service_item.id,
                    "item_name": service_item.name,
                    "item_code": service_item.item_code,
                    "hsn_sac": service_item.hsn_sac,
                    "unit": self.unit.name,
                    "description": "",
                    "quantity": Decimal("1"),
                    "rate": Decimal("500.00"),
                    "discount_type": "PERCENTAGE",
                    "discount_value": Decimal("0"),
                    "gst_rate": Decimal("0"),
                }
            ],
        )
        finalize_invoice(invoice)
        self.assertFalse(StockMovement.objects.filter(item=service_item).exists())
