"""
Basic Inventory module: a quantity-only stock ledger for
``track_inventory``-enabled Items. See docs/INVENTORY_MODULE.md for the
full write-up, including exactly how this integrates with Purchase Bills,
Sales Invoices, Credit Notes, Debit Notes and Stock Adjustments without
rewriting any of them.

Two document shapes:

- ``StockMovement`` — the immutable, append-only ledger itself. Never
  updated or deleted once created (see apps.inventory.services); every
  quantity change — opening stock, a finalized Purchase Bill, a recorded
  Sales Invoice, a return-to-stock Credit Note, a return-to-supplier
  Debit Note, a Stock Adjustment, or the reversal of any of those on
  cancellation — is one row here. This ledger, not
  ``apps.items.models.Item.current_stock`` (a cache of it), is the
  authoritative source of "how much stock does this item have, and why".
- ``StockAdjustment``/``StockAdjustmentItem`` — the one *manual* way stock
  can change, for physical-count corrections. Mirrors every other
  multi-line document in this app (DRAFT -> RECORDED -> CANCELLED,
  snapshot item fields on each line) rather than inventing a new shape.

No accounting valuation (FIFO/LIFO/weighted-average/COGS) happens here —
this module tracks quantity only. ``rate``/``opening_stock_rate`` fields
elsewhere are informational, never a costing engine.
"""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from apps.common.models import TimeStampedModel


class StockMovement(TimeStampedModel):
    class MovementType(models.TextChoices):
        OPENING_STOCK = "OPENING_STOCK", "Opening Stock"
        PURCHASE = "PURCHASE", "Purchase"
        PURCHASE_REVERSAL = "PURCHASE_REVERSAL", "Purchase Reversal"
        SALE = "SALE", "Sale"
        SALE_REVERSAL = "SALE_REVERSAL", "Sale Reversal"
        CREDIT_NOTE = "CREDIT_NOTE", "Credit Note"
        CREDIT_NOTE_REVERSAL = "CREDIT_NOTE_REVERSAL", "Credit Note Reversal"
        DEBIT_NOTE = "DEBIT_NOTE", "Debit Note"
        DEBIT_NOTE_REVERSAL = "DEBIT_NOTE_REVERSAL", "Debit Note Reversal"
        ADJUSTMENT_IN = "ADJUSTMENT_IN", "Adjustment In"
        ADJUSTMENT_OUT = "ADJUSTMENT_OUT", "Adjustment Out"
        ADJUSTMENT_REVERSAL = "ADJUSTMENT_REVERSAL", "Adjustment Reversal"

    class ReferenceType(models.TextChoices):
        OPENING = "OPENING", "Opening Stock"
        PURCHASE_BILL = "PURCHASE_BILL", "Purchase Bill"
        SALES_INVOICE = "SALES_INVOICE", "Sales Invoice"
        CREDIT_NOTE = "CREDIT_NOTE", "Credit Note"
        DEBIT_NOTE = "DEBIT_NOTE", "Debit Note"
        STOCK_ADJUSTMENT = "STOCK_ADJUSTMENT", "Stock Adjustment"

    company = models.ForeignKey(
        "companies.Company", on_delete=models.PROTECT, related_name="stock_movements"
    )
    item = models.ForeignKey("items.Item", on_delete=models.PROTECT, related_name="stock_movements")

    movement_date = models.DateField()
    movement_type = models.CharField(max_length=25, choices=MovementType.choices)

    # Signed: positive = stock in, negative = stock out. Deliberately one
    # field rather than a quantity_in/quantity_out pair — direction and
    # magnitude are unambiguous from the sign alone, and every arithmetic
    # consumer (get_current_stock, get_stock_as_of) is a plain Sum().
    quantity_change = models.DecimalField(max_digits=14, decimal_places=3)

    # Where this movement came from. ``reference_id`` is the source
    # document's own id (or the Item's id, for OPENING); ``reference_line_id``
    # is the specific line row's id (e.g. a PurchaseBillItem id) and is the
    # basis of this module's idempotency guarantee — see the unique
    # constraint below and apps.inventory.services._create_movement.
    # Deliberately plain integers, not real ForeignKeys: the referenced
    # table differs by reference_type, and this codebase doesn't use
    # GenericForeignKey anywhere else — see docs/INVENTORY_MODULE.md.
    reference_type = models.CharField(max_length=20, choices=ReferenceType.choices)
    reference_id = models.PositiveIntegerField(null=True, blank=True)
    reference_line_id = models.PositiveIntegerField(null=True, blank=True)
    # Denormalized display string (e.g. "PB-0001") so the movement history
    # table never needs to join out to a document that itself belongs to a
    # different app — see apps.inventory.serializers.
    reference_number = models.CharField(max_length=30, blank=True)

    # Snapshots, copied from Item at the moment this movement was created
    # — identical discipline to every line-item document in this app
    # (SalesInvoiceItem, PurchaseBillItem, ...). Editing the Item later
    # must never change historical stock movement display.
    item_name = models.CharField(max_length=255)
    item_code = models.CharField(max_length=50, blank=True)
    unit_name = models.CharField(max_length=100, blank=True)

    notes = models.TextField(blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="stock_movements_created",
    )

    class Meta:
        db_table = "stock_movements"
        verbose_name = "stock movement"
        verbose_name_plural = "stock movements"
        ordering = ["movement_date", "id"]
        indexes = [
            models.Index(fields=["company", "item"]),
            models.Index(fields=["company", "movement_date"]),
            models.Index(fields=["company", "movement_type"]),
            models.Index(fields=["reference_type", "reference_id"]),
        ]
        constraints = [
            # The idempotency guarantee (spec §7): at most one movement per
            # (reference_type, reference_line_id, movement_type) triple —
            # calling "record this document's stock effect" twice is a
            # no-op the second time, and a reversal is its own distinct
            # movement_type so it can coexist with the (now-superseded)
            # original forward movement without either constraint firing.
            # Doesn't apply to OPENING_STOCK (reference_line_id is null
            # there; that movement's own idempotency/rewrite rules live in
            # apps.inventory.services.set_opening_stock instead).
            models.UniqueConstraint(
                fields=["reference_type", "reference_line_id", "movement_type"],
                condition=models.Q(reference_line_id__isnull=False),
                name="stock_movement_idempotency_unique",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.item_name}: {self.movement_type} {self.quantity_change}"


class StockAdjustment(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        RECORDED = "RECORDED", "Recorded"
        CANCELLED = "CANCELLED", "Cancelled"

    class Reason(models.TextChoices):
        PHYSICAL_COUNT = "PHYSICAL_COUNT", "Physical Count Correction"
        DAMAGED = "DAMAGED", "Damaged Stock"
        LOST = "LOST", "Lost Stock"
        FOUND = "FOUND", "Found Stock"
        OPENING_CORRECTION = "OPENING_CORRECTION", "Opening Correction"
        OTHER = "OTHER", "Other"

    company = models.ForeignKey(
        "companies.Company", on_delete=models.PROTECT, related_name="stock_adjustments"
    )
    adjustment_number = models.CharField(max_length=30, editable=False)
    adjustment_date = models.DateField()
    reason = models.CharField(max_length=20, choices=Reason.choices)
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="stock_adjustments_created",
    )

    class Meta:
        db_table = "stock_adjustments"
        verbose_name = "stock adjustment"
        verbose_name_plural = "stock adjustments"
        ordering = ["-adjustment_date", "-id"]
        indexes = [
            models.Index(fields=["company", "status"]),
            models.Index(fields=["company", "adjustment_date"]),
            models.Index(fields=["adjustment_number"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "adjustment_number"],
                name="stock_adjustment_company_number_unique",
            ),
        ]

    def __str__(self) -> str:
        return self.adjustment_number

    @property
    def is_editable(self) -> bool:
        return self.status == self.Status.DRAFT


class StockAdjustmentItem(TimeStampedModel):
    class AdjustmentType(models.TextChoices):
        ADJUSTMENT_IN = "ADJUSTMENT_IN", "Adjustment In"
        ADJUSTMENT_OUT = "ADJUSTMENT_OUT", "Adjustment Out"

    adjustment = models.ForeignKey(StockAdjustment, on_delete=models.CASCADE, related_name="items")
    item = models.ForeignKey("items.Item", on_delete=models.PROTECT, related_name="+")

    # Snapshots, copied from Item at the moment this line was added — same
    # discipline as every other line-item model in this app.
    item_name = models.CharField(max_length=255)
    item_code = models.CharField(max_length=50, blank=True)
    unit_name = models.CharField(max_length=100, blank=True)

    adjustment_type = models.CharField(max_length=20, choices=AdjustmentType.choices)
    quantity = models.DecimalField(
        max_digits=14, decimal_places=3, validators=[MinValueValidator(Decimal("0.001"))]
    )
    notes = models.TextField(blank=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "stock_adjustment_items"
        verbose_name = "stock adjustment item"
        verbose_name_plural = "stock adjustment items"
        ordering = ["sort_order", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="stock_adjustment_item_quantity_gt_0"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.item_name}: {self.adjustment_type} {self.quantity}"
