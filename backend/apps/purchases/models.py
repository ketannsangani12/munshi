"""
Purchase Bill module: bills received from suppliers — the mirror image of
Sales Invoices (apps.sales.models), which this module deliberately follows
field-for-field wherever the concepts are identical. See
docs/PURCHASE_BILL_MODULE.md for the full write-up, including exactly where
and why this model's naming/shape differs from SalesInvoice's.

Two models:

- ``PurchaseBill`` — the bill header (supplier, dates, discount, tax mode,
  aggregate totals, status). ``paid_amount``/``balance_amount`` are ready
  for a future Payment Out module to allocate against, the same way
  ``apps.payments`` allocates ``PaymentIn`` against ``SalesInvoice`` today
  — see the note at the top of ``apps.purchases.services``.
- ``PurchaseBillItem`` — one line per billed item. Stores a *snapshot* of
  the Item's name/code/HSN-SAC/unit/rate/GST rate at the time the line was
  added, exactly like ``SalesInvoiceItem`` — editing the master Item later
  must never change a historical bill.

Money is always ``DecimalField``; never a float. See
``apps.purchases.services`` for the calculation, numbering, and status
logic — kept out of the models so it's independently testable and reusable
(e.g. by the future Payment Out flow), exactly like Sales Invoice's own
services module.
"""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.common.models import TimeStampedModel


class PurchaseBill(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        UNPAID = "UNPAID", "Unpaid"
        PARTIALLY_PAID = "PARTIALLY_PAID", "Partially Paid"
        PAID = "PAID", "Paid"
        # OVERDUE is never written to this field — it's a display-only
        # overlay computed at read time, identical in spirit to
        # apps.sales.models.SalesInvoice.Status. See
        # apps.purchases.services.display_status.
        OVERDUE = "OVERDUE", "Overdue"
        CANCELLED = "CANCELLED", "Cancelled"

    # Mirrors apps.sales.models.SalesInvoice.TaxMode exactly (same string
    # values) — kept as this model's own choices class rather than
    # cross-importing SalesInvoice's, so the two modules stay decoupled
    # (see docs/PURCHASE_BILL_MODULE.md). apps.purchases.services reuses
    # apps.sales.services.calculate_invoice_totals directly for the actual
    # tax/discount math, which only ever compares these by string value.
    class TaxMode(models.TextChoices):
        INTRA_STATE = "INTRA_STATE", "Intra-state (CGST + SGST)"
        INTER_STATE = "INTER_STATE", "Inter-state (IGST)"
        NO_TAX = "NO_TAX", "No tax"

    class DiscountType(models.TextChoices):
        PERCENTAGE = "PERCENTAGE", "Percentage"
        FIXED = "FIXED", "Fixed"

    # Tenant scoping — always derived from the authenticated user
    # server-side (see apps.purchases.views), never accepted from the client.
    company = models.ForeignKey(
        "companies.Company", on_delete=models.PROTECT, related_name="purchase_bills"
    )

    # Generated once at creation by apps.purchases.services.generate_bill_number
    # and never changed afterward — including on edit. Same algorithm as
    # apps.sales.services.generate_invoice_number.
    bill_number = models.CharField(max_length=30, editable=False)

    # Supplier. Must be SUPPLIER or BOTH — enforced in
    # apps.purchases.serializers.PurchaseBillCreateUpdateSerializer, the
    # same way Sales Invoice restricts its own party field to CUSTOMER/BOTH.
    party = models.ForeignKey(
        "parties.Party", on_delete=models.PROTECT, related_name="purchase_bills"
    )

    bill_date = models.DateField()

    # Server-computed only (bill_date + payment_term.days) — never a
    # directly client-writable field. See
    # apps.purchases.services.stamp_payment_term, the one place this is
    # ever set. Identical discipline to SalesInvoice.due_date.
    due_date = models.DateField()

    # Live pointer to the resolved term, used only for "is this term in
    # use" checks (apps.settings.services.payment_term_in_use) — never read
    # directly for display. See the snapshot fields below for that.
    payment_term = models.ForeignKey(
        "settings.PaymentTerm",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="purchase_bills",
    )

    # --- Snapshot, frozen at the moment the term was resolved (bill
    # creation, or a draft edit that touches party/bill_date/payment_term —
    # see stamp_payment_term). Deliberately duplicated rather than read
    # through the live payment_term FK above — see
    # docs/PAYMENT_TERMS.md "Why the snapshot exists" (the same discipline,
    # applied here identically to how SalesInvoice applies it).
    payment_term_name = models.CharField(max_length=100, blank=True)
    payment_term_days = models.PositiveIntegerField(null=True, blank=True)

    tax_mode = models.CharField(max_length=15, choices=TaxMode.choices, default=TaxMode.INTRA_STATE)

    # Bill-level discount config, applied to the sum of line taxable
    # amounts, BEFORE GST. See apps.purchases.services (reuses
    # apps.sales.services.calculate_invoice_totals for the actual math).
    discount_type = models.CharField(
        max_length=10, choices=DiscountType.choices, default=DiscountType.PERCENTAGE
    )
    discount_value = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )

    # Everything below is computed by apps.purchases.services and
    # re-derived from the line items on every save — never trust a value
    # posted directly from the client for any of these.
    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    # Sum of every line's own item-level discount_amount — purely
    # informational (SalesInvoice doesn't surface this aggregate on its
    # header; Purchase Bill does, per its own spec).
    item_discount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    # The bill-level discount amount (computed from discount_type/discount_value
    # above) — equivalent to SalesInvoice.discount_amount, renamed to match
    # this module's field list.
    invoice_discount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    taxable_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    cgst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    sgst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    igst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    # Whole-rupee rounding applied to (taxable_amount + tax_amount) to reach
    # total_amount — standard Indian billing practice. Unlike Sales
    # Invoice's PDF (which rounds for display only, never storing it —
    # see apps.sales.pdf), Purchase Bill stores this so total_amount is a
    # single authoritative figure shown identically everywhere (list,
    # detail, PDF) rather than recomputed per view.
    round_off = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    # Always 0 until Payment Out exists. Stored (rather than purely
    # derived) so a future Payment Out can simply increment it — see
    # apps.purchases.services (module docstring) and docs/PURCHASE_BILL_MODULE.md.
    paid_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )

    # Sum of valid (non-cancelled) Debit Note adjustments against this
    # bill — a second, independent reduction of the payable, kept
    # deliberately separate from paid_amount (a Debit Note is not a
    # payment; see docs/DEBIT_NOTE_MODULE.md). The single place this is
    # ever written is apps.purchases.services.recalculate_debited_amount,
    # called by apps.debit_notes.services after recording/cancelling a
    # Debit Note — mirrors paid_amount/recalculate_paid_amount exactly.
    debited_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )

    status = models.CharField(max_length=15, choices=Status.choices, default=Status.DRAFT)

    notes = models.TextField(blank=True)
    terms_and_conditions = models.TextField(blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="purchase_bills_created",
    )

    class Meta:
        db_table = "purchase_bills"
        verbose_name = "purchase bill"
        verbose_name_plural = "purchase bills"
        ordering = ["-bill_date", "-id"]
        indexes = [
            models.Index(fields=["company", "status"]),
            models.Index(fields=["company", "bill_date"]),
            models.Index(fields=["company", "due_date"]),
            models.Index(fields=["company", "party"]),
            models.Index(fields=["bill_number"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "bill_number"], name="purchase_bill_company_number_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(discount_value__gte=0),
                name="purchase_bill_discount_value_gte_0",
            ),
            models.CheckConstraint(
                condition=models.Q(paid_amount__gte=0), name="purchase_bill_paid_amount_gte_0"
            ),
        ]

    def __str__(self) -> str:
        return self.bill_number

    @property
    def balance_amount(self):
        """
        total_amount owed minus what's been paid and minus any valid
        Debit Note adjustments. Never negative.
        """
        balance = self.total_amount - self.paid_amount - self.debited_amount
        return balance if balance > 0 else type(balance)(0)

    @property
    def is_editable(self) -> bool:
        """Only DRAFT bills can be freely edited or deleted."""
        return self.status == self.Status.DRAFT

    @property
    def is_finalized(self) -> bool:
        return self.status not in (self.Status.DRAFT, self.Status.CANCELLED)


class PurchaseBillItem(TimeStampedModel):
    class DiscountType(models.TextChoices):
        PERCENTAGE = "PERCENTAGE", "Percentage"
        FIXED = "FIXED", "Fixed"

    purchase_bill = models.ForeignKey(PurchaseBill, on_delete=models.CASCADE, related_name="items")

    # The live Item this line was created from. PROTECT — see
    # apps.items.services.item_has_transactions, which this relationship
    # makes real: an Item referenced by any bill line can no longer be
    # hard-deleted (only deactivated).
    item = models.ForeignKey("items.Item", on_delete=models.PROTECT, related_name="+")

    # --- Snapshots, copied from Item at the moment this line was added.
    # Deliberately duplicated rather than joined through to the live Item —
    # editing the Item later (renaming it, changing its GST rate or
    # purchase price) must never alter a historical bill. See
    # docs/PURCHASE_BILL_MODULE.md and, for the identical discipline on the
    # Sales side, docs/SALES_INVOICE_MODULE.md.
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

    # GST rate snapshot — defaults from Item.gst_rate when the line is
    # added but can be overridden per line (see apps.purchases.serializers).
    # Deliberately no separate cgst_rate/sgst_rate/igst_rate fields: those
    # are always fully derivable from gst_rate + the bill's tax_mode
    # (half/half for intra-state, all-igst for inter-state), so storing
    # them too would just be redundant, unvalidatable duplication.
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
        db_table = "purchase_bill_items"
        verbose_name = "purchase bill item"
        verbose_name_plural = "purchase bill items"
        ordering = ["sort_order", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="purchase_bill_item_quantity_gt_0"
            ),
            models.CheckConstraint(
                condition=models.Q(rate__gte=0), name="purchase_bill_item_rate_gte_0"
            ),
            models.CheckConstraint(
                condition=models.Q(discount_value__gte=0),
                name="purchase_bill_item_discount_value_gte_0",
            ),
            models.CheckConstraint(
                condition=models.Q(gst_rate__gte=0) & models.Q(gst_rate__lte=100),
                name="purchase_bill_item_gst_rate_between_0_and_100",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.item_name} x{self.quantity}"
