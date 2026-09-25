"""
Credit Notes module: sales-side documents that reduce a customer's
outstanding receivable (sales returns, price adjustments, billing
corrections, ...) — never a payment, never physically deleted once
recorded. See docs/CREDIT_NOTE_MODULE.md for the full write-up, including
exactly how this integrates with Sales Invoice/Payment In without
rewriting either.

Three models:

- ``CreditNote`` — the header (customer, referenced Sales Invoice, reason,
  aggregate totals, status). Mirrors ``apps.sales.models.SalesInvoice``
  field-for-field wherever the concepts are identical, and
  ``apps.purchases.models.PurchaseBill`` for the ``item_discount``/
  ``round_off``/``total_amount`` field shape this module's own spec asks
  for.
- ``CreditNoteItem`` — one line per credited item. Stores a *snapshot* of
  the Item's name/code/HSN-SAC/unit/rate/GST rate at the time the line was
  added, exactly like ``SalesInvoiceItem``/``PurchaseBillItem`` — editing
  the master Item later must never change a historical credit note.
- ``CreditNoteAdjustment`` — how much of a Credit Note has been applied
  against a Sales Invoice. A plain join table (mirrors
  ``apps.payments.models.PaymentInAllocation``) so a future enhancement
  can let one Credit Note apply across multiple invoices without a schema
  change, even though v1's UI only ever creates exactly one row per
  Credit Note (see ``apps.credit_notes.services.record_credit_note``).

Money is always ``DecimalField``; never a float. See
``apps.credit_notes.services`` for the calculation, numbering, and status
logic.
"""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.common.models import TimeStampedModel


class CreditNote(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        RECORDED = "RECORDED", "Recorded"
        PARTIALLY_ADJUSTED = "PARTIALLY_ADJUSTED", "Partially Adjusted"
        FULLY_ADJUSTED = "FULLY_ADJUSTED", "Fully Adjusted"
        CANCELLED = "CANCELLED", "Cancelled"

    class Reason(models.TextChoices):
        SALES_RETURN = "SALES_RETURN", "Sales Return"
        PRICE_ADJUSTMENT = "PRICE_ADJUSTMENT", "Price Adjustment"
        BILLING_CORRECTION = "BILLING_CORRECTION", "Billing Correction"
        DISCOUNT = "DISCOUNT", "Discount"
        DAMAGED_GOODS = "DAMAGED_GOODS", "Damaged Goods"
        OTHER = "OTHER", "Other"

    # Same string values as apps.sales.models.SalesInvoice.TaxMode /
    # apps.purchases.models.PurchaseBill.TaxMode, kept as this module's own
    # choices class so apps.credit_notes stays decoupled from apps.sales —
    # see apps.credit_notes.services.calculate_credit_note_totals, which
    # reuses apps.sales.services.calculate_invoice_totals purely by string
    # value (identical pattern to Purchase Bill's own TaxMode).
    class TaxMode(models.TextChoices):
        INTRA_STATE = "INTRA_STATE", "Intra-state (CGST + SGST)"
        INTER_STATE = "INTER_STATE", "Inter-state (IGST)"
        NO_TAX = "NO_TAX", "No tax"

    class DiscountType(models.TextChoices):
        PERCENTAGE = "PERCENTAGE", "Percentage"
        FIXED = "FIXED", "Fixed"

    # Tenant scoping — always derived from the authenticated user
    # server-side (see apps.credit_notes.views), never accepted from the client.
    company = models.ForeignKey(
        "companies.Company", on_delete=models.PROTECT, related_name="credit_notes"
    )

    # Generated once at creation by
    # apps.credit_notes.services.generate_credit_note_number and never
    # changed afterward. Its own independent sequence — never reuses a
    # Sales Invoice number. Same algorithm as
    # apps.purchases.services.generate_bill_number.
    credit_note_number = models.CharField(max_length=30, editable=False)

    credit_note_date = models.DateField()

    # Sales-side only: must be CUSTOMER or BOTH — enforced in
    # apps.credit_notes.serializers.CreditNoteCreateUpdateSerializer, the
    # inverse of Purchase Bill's SUPPLIER/BOTH restriction.
    party = models.ForeignKey(
        "parties.Party", on_delete=models.PROTECT, related_name="credit_notes"
    )

    # The invoice this credit note is issued against. Required in this
    # first implementation (§11/§12 of the module spec: "the first
    # implementation may allow a Credit Note to be created against one
    # Sales Invoice") — the schema doesn't prevent a future multi-invoice
    # UI (see CreditNoteAdjustment), it just isn't built yet. Must belong
    # to the same company and party, and not be cancelled — enforced in
    # the serializer.
    sales_invoice = models.ForeignKey(
        "sales.SalesInvoice", on_delete=models.PROTECT, related_name="credit_notes"
    )

    reason = models.CharField(max_length=20, choices=Reason.choices)
    # Optional free-text explanation, in addition to the required `reason`
    # enum (e.g. "Customer returned 10 damaged sarees.") — spec §20.
    description = models.TextField(blank=True)

    # A Credit Note does NOT always mean goods were physically returned —
    # it may just be a price/billing correction or discount adjustment.
    # Only when this is True does recording the credit note also create
    # inventory movements (apps.inventory.services.record_credit_note_movements)
    # — see docs/INVENTORY_MODULE.md §Credit Note integration. Never
    # inferred from `reason`; always an explicit, separate choice.
    return_to_stock = models.BooleanField(default=False)

    tax_mode = models.CharField(max_length=15, choices=TaxMode.choices, default=TaxMode.INTRA_STATE)

    # Credit-note-level discount, applied to the sum of line taxable
    # amounts, BEFORE GST. See apps.credit_notes.services (reuses
    # apps.sales.services.calculate_invoice_totals for the actual math).
    discount_type = models.CharField(
        max_length=10, choices=DiscountType.choices, default=DiscountType.PERCENTAGE
    )
    discount_value = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )

    # Everything below is computed by apps.credit_notes.services and
    # re-derived from the line items on every save — never trust a value
    # posted directly from the client for any of these.
    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    # Sum of every line's own item-level discount_amount — purely
    # informational, mirrors PurchaseBill.item_discount.
    item_discount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    invoice_discount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    taxable_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    cgst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    sgst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    igst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    # Whole-rupee rounding applied to (taxable_amount + tax_amount) to
    # reach total_amount — same standard Indian billing practice Purchase
    # Bill already stores authoritatively (see
    # apps.purchases.models.PurchaseBill.round_off).
    round_off = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    # Always 0 until recorded. Stored (rather than purely derived) so
    # recording can simply set it — see
    # apps.credit_notes.services.recalculate_adjusted_amount.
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
        related_name="credit_notes_created",
    )

    class Meta:
        db_table = "credit_notes"
        verbose_name = "credit note"
        verbose_name_plural = "credit notes"
        ordering = ["-credit_note_date", "-id"]
        indexes = [
            models.Index(fields=["company", "status"]),
            models.Index(fields=["company", "credit_note_date"]),
            models.Index(fields=["company", "party"]),
            models.Index(fields=["company", "sales_invoice"]),
            models.Index(fields=["credit_note_number"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "credit_note_number"], name="credit_note_company_number_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(discount_value__gte=0),
                name="credit_note_discount_value_gte_0",
            ),
            models.CheckConstraint(
                condition=models.Q(adjusted_amount__gte=0),
                name="credit_note_adjusted_amount_gte_0",
            ),
        ]

    def __str__(self) -> str:
        return self.credit_note_number

    @property
    def remaining_amount(self):
        """total_amount not yet applied to any invoice. Never negative."""
        remaining = self.total_amount - self.adjusted_amount
        return remaining if remaining > 0 else type(remaining)(0)

    @property
    def is_editable(self) -> bool:
        """Only DRAFT credit notes can be freely edited or deleted."""
        return self.status == self.Status.DRAFT

    @property
    def is_finalized(self) -> bool:
        return self.status not in (self.Status.DRAFT, self.Status.CANCELLED)


class CreditNoteItem(TimeStampedModel):
    class DiscountType(models.TextChoices):
        PERCENTAGE = "PERCENTAGE", "Percentage"
        FIXED = "FIXED", "Fixed"

    credit_note = models.ForeignKey(CreditNote, on_delete=models.CASCADE, related_name="items")

    # The live Item this line was created from. PROTECT — same discipline
    # as SalesInvoiceItem/PurchaseBillItem: an Item referenced by any
    # credit note line can no longer be hard-deleted (only deactivated).
    item = models.ForeignKey("items.Item", on_delete=models.PROTECT, related_name="+")

    # --- Snapshots, copied from Item (or from the referenced invoice
    # line, when loaded via "load invoice items") at the moment this line
    # was added. Deliberately duplicated rather than joined through to the
    # live Item — editing the Item later must never alter a historical
    # credit note. See docs/CREDIT_NOTE_MODULE.md.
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
    # the credit note's tax_mode — see PurchaseBillItem's identical note.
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
        db_table = "credit_note_items"
        verbose_name = "credit note item"
        verbose_name_plural = "credit note items"
        ordering = ["sort_order", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="credit_note_item_quantity_gt_0"
            ),
            models.CheckConstraint(
                condition=models.Q(rate__gte=0), name="credit_note_item_rate_gte_0"
            ),
            models.CheckConstraint(
                condition=models.Q(discount_value__gte=0),
                name="credit_note_item_discount_value_gte_0",
            ),
            models.CheckConstraint(
                condition=models.Q(gst_rate__gte=0) & models.Q(gst_rate__lte=100),
                name="credit_note_item_gst_rate_between_0_and_100",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.item_name} x{self.quantity}"


class CreditNoteAdjustment(TimeStampedModel):
    """
    How much of a Credit Note has been applied against a Sales Invoice. A
    plain join table (mirrors ``PaymentInAllocation``) — see the module
    docstring for why this shape exists even though v1 only ever creates
    one row per Credit Note.
    """

    credit_note = models.ForeignKey(
        CreditNote, on_delete=models.CASCADE, related_name="adjustments"
    )
    sales_invoice = models.ForeignKey(
        "sales.SalesInvoice", on_delete=models.PROTECT, related_name="credit_note_adjustments"
    )
    adjusted_amount = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )

    class Meta:
        db_table = "credit_note_adjustments"
        constraints = [
            models.UniqueConstraint(
                fields=["credit_note", "sales_invoice"], name="credit_note_adjustment_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(adjusted_amount__gt=0),
                name="credit_note_adjustment_amount_gt_0",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.credit_note.credit_note_number} -> {self.sales_invoice.invoice_number}"
