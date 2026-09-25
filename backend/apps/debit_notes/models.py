"""
Debit Notes module: purchase-side documents that reduce a supplier's
outstanding payable (purchase returns, price adjustments, billing
corrections, ...) — the exact mirror image of Credit Notes (see
apps.credit_notes.models), against Purchase Bills instead of Sales
Invoices. Never a payment, never physically deleted once recorded. See
docs/DEBIT_NOTE_MODULE.md for the full write-up.

Three models:

- ``DebitNote`` — the header (supplier, referenced Purchase Bill, reason,
  aggregate totals, status). Mirrors ``apps.credit_notes.models.CreditNote``
  field-for-field.
- ``DebitNoteItem`` — one line per debited item. Stores a *snapshot* of
  the Item's name/code/HSN-SAC/unit/rate/GST rate at the time the line
  was added, exactly like ``CreditNoteItem``/``PurchaseBillItem``.
- ``DebitNoteAdjustment`` — how much of a Debit Note has been applied
  against a Purchase Bill. A plain join table (mirrors
  ``CreditNoteAdjustment``/``PaymentOutAllocation``) so a future
  enhancement can let one Debit Note apply across multiple bills without
  a schema change, even though v1's UI only ever creates exactly one row
  per Debit Note (see ``apps.debit_notes.services.record_debit_note``).

Money is always ``DecimalField``; never a float.
"""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.common.models import TimeStampedModel


class DebitNote(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        RECORDED = "RECORDED", "Recorded"
        PARTIALLY_ADJUSTED = "PARTIALLY_ADJUSTED", "Partially Adjusted"
        FULLY_ADJUSTED = "FULLY_ADJUSTED", "Fully Adjusted"
        CANCELLED = "CANCELLED", "Cancelled"

    class Reason(models.TextChoices):
        PURCHASE_RETURN = "PURCHASE_RETURN", "Purchase Return"
        PRICE_ADJUSTMENT = "PRICE_ADJUSTMENT", "Price Adjustment"
        BILLING_CORRECTION = "BILLING_CORRECTION", "Billing Correction"
        DISCOUNT = "DISCOUNT", "Discount"
        DAMAGED_GOODS = "DAMAGED_GOODS", "Damaged Goods"
        OTHER = "OTHER", "Other"

    # Same string values as apps.sales/apps.purchases/apps.credit_notes'
    # own TaxMode classes, kept independent so apps.debit_notes stays
    # decoupled — see apps.debit_notes.services.calculate_debit_note_totals,
    # which reuses apps.sales.services.calculate_invoice_totals purely by
    # string value (identical pattern to Purchase Bill/Credit Note).
    class TaxMode(models.TextChoices):
        INTRA_STATE = "INTRA_STATE", "Intra-state (CGST + SGST)"
        INTER_STATE = "INTER_STATE", "Inter-state (IGST)"
        NO_TAX = "NO_TAX", "No tax"

    class DiscountType(models.TextChoices):
        PERCENTAGE = "PERCENTAGE", "Percentage"
        FIXED = "FIXED", "Fixed"

    # Tenant scoping — always derived from the authenticated user
    # server-side (see apps.debit_notes.views), never accepted from the client.
    company = models.ForeignKey(
        "companies.Company", on_delete=models.PROTECT, related_name="debit_notes"
    )

    # Generated once at creation by
    # apps.debit_notes.services.generate_debit_note_number and never
    # changed afterward. Its own independent sequence — never reuses a
    # Purchase Bill number.
    debit_note_number = models.CharField(max_length=30, editable=False)

    debit_note_date = models.DateField()

    # Purchase-side only: must be SUPPLIER or BOTH — enforced in
    # apps.debit_notes.serializers.DebitNoteCreateUpdateSerializer, the
    # inverse of Credit Note's CUSTOMER/BOTH restriction.
    party = models.ForeignKey("parties.Party", on_delete=models.PROTECT, related_name="debit_notes")

    # The bill this debit note is issued against. Required in this first
    # implementation (mirrors CreditNote.sales_invoice's "one document, one
    # bill" v1 simplification — see docs/DEBIT_NOTE_MODULE.md). Must belong
    # to the same company and party, and not be cancelled — enforced in
    # the serializer.
    purchase_bill = models.ForeignKey(
        "purchases.PurchaseBill", on_delete=models.PROTECT, related_name="debit_notes"
    )

    reason = models.CharField(max_length=20, choices=Reason.choices)
    description = models.TextField(blank=True)

    # A Debit Note does NOT always mean goods were physically returned to
    # the supplier — it may just be a price/billing correction. Only when
    # this is True does recording the debit note also create inventory
    # movements (apps.inventory.services.record_debit_note_movements) —
    # see docs/INVENTORY_MODULE.md §Debit Note integration. Never inferred
    # from `reason`; always an explicit, separate choice.
    return_to_supplier = models.BooleanField(default=False)

    tax_mode = models.CharField(max_length=15, choices=TaxMode.choices, default=TaxMode.INTRA_STATE)

    discount_type = models.CharField(
        max_length=10, choices=DiscountType.choices, default=DiscountType.PERCENTAGE
    )
    discount_value = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )

    # Everything below is computed by apps.debit_notes.services and
    # re-derived from the line items on every save — never trust a value
    # posted directly from the client for any of these.
    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    item_discount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    invoice_discount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    taxable_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    cgst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    sgst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    igst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    round_off = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    # Always 0 until recorded. Stored (rather than purely derived) so
    # recording can simply set it — see
    # apps.debit_notes.services.recalculate_adjusted_amount.
    adjusted_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)

    notes = models.TextField(blank=True)
    terms_and_conditions = models.TextField(blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="debit_notes_created",
    )

    class Meta:
        db_table = "debit_notes"
        verbose_name = "debit note"
        verbose_name_plural = "debit notes"
        ordering = ["-debit_note_date", "-id"]
        indexes = [
            models.Index(fields=["company", "status"]),
            models.Index(fields=["company", "debit_note_date"]),
            models.Index(fields=["company", "party"]),
            models.Index(fields=["company", "purchase_bill"]),
            models.Index(fields=["debit_note_number"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "debit_note_number"], name="debit_note_company_number_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(discount_value__gte=0),
                name="debit_note_discount_value_gte_0",
            ),
            models.CheckConstraint(
                condition=models.Q(adjusted_amount__gte=0),
                name="debit_note_adjusted_amount_gte_0",
            ),
        ]

    def __str__(self) -> str:
        return self.debit_note_number

    @property
    def remaining_amount(self):
        """total_amount not yet applied to any bill. Never negative."""
        remaining = self.total_amount - self.adjusted_amount
        return remaining if remaining > 0 else type(remaining)(0)

    @property
    def is_editable(self) -> bool:
        """Only DRAFT debit notes can be freely edited or deleted."""
        return self.status == self.Status.DRAFT

    @property
    def is_finalized(self) -> bool:
        return self.status not in (self.Status.DRAFT, self.Status.CANCELLED)


class DebitNoteItem(TimeStampedModel):
    class DiscountType(models.TextChoices):
        PERCENTAGE = "PERCENTAGE", "Percentage"
        FIXED = "FIXED", "Fixed"

    debit_note = models.ForeignKey(DebitNote, on_delete=models.CASCADE, related_name="items")

    # The live Item this line was created from. PROTECT — same discipline
    # as CreditNoteItem/PurchaseBillItem: an Item referenced by any debit
    # note line can no longer be hard-deleted (only deactivated).
    item = models.ForeignKey("items.Item", on_delete=models.PROTECT, related_name="+")

    # --- Snapshots, copied from Item (or from the referenced bill line,
    # when loaded via "load bill items") at the moment this line was
    # added. Deliberately duplicated rather than joined through to the
    # live Item — editing the Item later must never alter a historical
    # debit note.
    item_name = models.CharField(max_length=255)
    item_code = models.CharField(max_length=50, blank=True)
    hsn_sac = models.CharField("HSN/SAC", max_length=20, blank=True)
    unit_name = models.CharField(max_length=100, blank=True)

    description = models.TextField(blank=True)

    quantity = models.DecimalField(
        max_digits=12, decimal_places=3, validators=[MinValueValidator(Decimal("0.001"))]
    )
    rate = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0)])

    discount_type = models.CharField(
        max_length=10, choices=DiscountType.choices, default=DiscountType.PERCENTAGE
    )
    discount_value = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    discount_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    taxable_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    # GST rate snapshot. Deliberately no separate cgst_rate/sgst_rate/
    # igst_rate fields: those are always fully derivable from gst_rate +
    # the debit note's tax_mode — see PurchaseBillItem/CreditNoteItem's
    # identical note.
    gst_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    cgst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    sgst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    igst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    # taxable_amount + tax_amount — the line's own total.
    line_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "debit_note_items"
        verbose_name = "debit note item"
        verbose_name_plural = "debit note items"
        ordering = ["sort_order", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="debit_note_item_quantity_gt_0"
            ),
            models.CheckConstraint(
                condition=models.Q(rate__gte=0), name="debit_note_item_rate_gte_0"
            ),
            models.CheckConstraint(
                condition=models.Q(discount_value__gte=0),
                name="debit_note_item_discount_value_gte_0",
            ),
            models.CheckConstraint(
                condition=models.Q(gst_rate__gte=0) & models.Q(gst_rate__lte=100),
                name="debit_note_item_gst_rate_between_0_and_100",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.item_name} x{self.quantity}"


class DebitNoteAdjustment(TimeStampedModel):
    """
    How much of a Debit Note has been applied against a Purchase Bill. A
    plain join table (mirrors ``CreditNoteAdjustment``/``PaymentOutAllocation``)
    — see the module docstring for why this shape exists even though v1
    only ever creates one row per Debit Note.
    """

    debit_note = models.ForeignKey(DebitNote, on_delete=models.CASCADE, related_name="adjustments")
    purchase_bill = models.ForeignKey(
        "purchases.PurchaseBill", on_delete=models.PROTECT, related_name="debit_note_adjustments"
    )
    adjusted_amount = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )

    class Meta:
        db_table = "debit_note_adjustments"
        constraints = [
            models.UniqueConstraint(
                fields=["debit_note", "purchase_bill"], name="debit_note_adjustment_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(adjusted_amount__gt=0),
                name="debit_note_adjustment_amount_gt_0",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.debit_note.debit_note_number} -> {self.purchase_bill.bill_number}"
