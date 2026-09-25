"""
Sales Invoice module.

Two models:

- ``SalesInvoice`` — the invoice header (party, dates, discount, tax mode,
  aggregate totals, status).
- ``SalesInvoiceItem`` — one line per invoiced item. Stores a *snapshot* of
  the Item's name/code/HSN-SAC/unit/GST rate at the time the line was added
  (see the docstring on that model) — editing the master Item later must
  never change a historical invoice.

Money is always ``DecimalField``; never a float. See
``apps.sales.services`` for the calculation, numbering, and status logic —
kept out of the models so it's independently testable and reusable (e.g. by
the future duplicate-invoice and Payment In flows).

Full write-up: docs/SALES_INVOICE_MODULE.md.
"""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.common.models import TimeStampedModel


class SalesInvoice(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        UNPAID = "UNPAID", "Unpaid"
        PARTIALLY_PAID = "PARTIALLY_PAID", "Partially Paid"
        PAID = "PAID", "Paid"
        # OVERDUE is never written to this field — it's a display-only
        # overlay computed at read time from (UNPAID/PARTIALLY_PAID + due
        # date passed). Kept in the choices so the enum is the single
        # source of truth for every valid status a client might see. See
        # apps.sales.services.display_status / OVERDUE_ELIGIBLE_STATUSES.
        OVERDUE = "OVERDUE", "Overdue"
        CANCELLED = "CANCELLED", "Cancelled"

    class TaxMode(models.TextChoices):
        INTRA_STATE = "INTRA_STATE", "Intra-state (CGST + SGST)"
        INTER_STATE = "INTER_STATE", "Inter-state (IGST)"
        NO_TAX = "NO_TAX", "No tax"

    class DiscountType(models.TextChoices):
        PERCENTAGE = "PERCENTAGE", "Percentage"
        FIXED = "FIXED", "Fixed"

    # Tenant scoping — always derived from the authenticated user
    # server-side (see apps.sales.views), never accepted from the client.
    company = models.ForeignKey(
        "companies.Company", on_delete=models.PROTECT, related_name="sales_invoices"
    )

    # Generated once at creation by apps.sales.services.generate_invoice_number
    # and never changed afterward — including on edit. See docs/SALES_INVOICE_MODULE.md.
    invoice_number = models.CharField(max_length=30, editable=False)

    party = models.ForeignKey(
        "parties.Party", on_delete=models.PROTECT, related_name="sales_invoices"
    )

    invoice_date = models.DateField()

    # Server-computed only (invoice_date + payment_term.days) — never a
    # directly client-writable field. See apps.sales.services.stamp_payment_term,
    # the one place this is ever set.
    due_date = models.DateField()

    # Live pointer to the resolved term, used only for "is this term in use"
    # checks (apps.settings.services.payment_term_in_use) — never read
    # directly for display. See the snapshot fields below for that.
    payment_term = models.ForeignKey(
        "settings.PaymentTerm",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="sales_invoices",
    )

    # --- Snapshot, frozen at the moment the term was resolved (invoice
    # creation, or a draft edit that touches party/invoice_date/payment_term
    # — see stamp_payment_term). Deliberately duplicated rather than read
    # through the live payment_term FK above: editing a PaymentTerm's
    # name/days later, or changing a party's payment term, must never alter
    # an already-created invoice's displayed terms or due date. Example: an
    # invoice created when "Net 30" meant 30 days must still show "Net 30"
    # and its original due date even if someone later edits that
    # PaymentTerm to mean 45 days. Blank/null on invoices that predate this
    # module (due_date alone remains authoritative for those). See
    # docs/PAYMENT_TERMS.md.
    payment_term_name = models.CharField(max_length=100, blank=True)
    payment_term_days = models.PositiveIntegerField(null=True, blank=True)

    tax_mode = models.CharField(max_length=15, choices=TaxMode.choices, default=TaxMode.INTRA_STATE)

    # Invoice-level discount, applied to the sum of line taxable amounts,
    # BEFORE GST. See apps.sales.services.calculate_invoice_totals.
    discount_type = models.CharField(
        max_length=10, choices=DiscountType.choices, default=DiscountType.PERCENTAGE
    )
    discount_value = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )

    # Everything below is computed by apps.sales.services.calculate_invoice_totals
    # and re-derived from the line items on every save — never trust a
    # value posted directly from the client for any of these.
    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    discount_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    taxable_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    cgst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    sgst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    igst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    grand_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    # Always 0 until Payment In exists. Stored (rather than purely derived)
    # so a future Payment In can simply increment it — see
    # apps.sales.services.recompute_paid_amount and docs/SALES_INVOICE_MODULE.md.
    paid_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )

    # Sum of valid (non-cancelled) Credit Note adjustments against this
    # invoice — a second, independent reduction of the receivable, kept
    # deliberately separate from paid_amount (a Credit Note is not a
    # payment; see docs/CREDIT_NOTE_MODULE.md). The single place this is
    # ever written is apps.sales.services.recalculate_credited_amount,
    # called by apps.credit_notes.services after recording/cancelling a
    # Credit Note — mirrors paid_amount/recalculate_paid_amount exactly.
    credited_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )

    status = models.CharField(max_length=15, choices=Status.choices, default=Status.DRAFT)

    notes = models.TextField(blank=True)
    terms_and_conditions = models.TextField(blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="sales_invoices_created",
    )

    class Meta:
        db_table = "sales_invoices"
        verbose_name = "sales invoice"
        verbose_name_plural = "sales invoices"
        ordering = ["-invoice_date", "-id"]
        indexes = [
            models.Index(fields=["company", "status"]),
            models.Index(fields=["company", "invoice_date"]),
            models.Index(fields=["company", "due_date"]),
            models.Index(fields=["invoice_number"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "invoice_number"], name="invoice_company_number_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(discount_value__gte=0), name="invoice_discount_value_gte_0"
            ),
            models.CheckConstraint(
                condition=models.Q(paid_amount__gte=0), name="invoice_paid_amount_gte_0"
            ),
        ]

    def __str__(self) -> str:
        return self.invoice_number

    @property
    def balance_amount(self):
        """
        grand_total owed minus what's been paid and minus any valid Credit
        Note adjustments. Never negative.
        """
        balance = self.grand_total - self.paid_amount - self.credited_amount
        return balance if balance > 0 else type(balance)(0)

    @property
    def is_editable(self) -> bool:
        """Only DRAFT invoices can be freely edited or deleted."""
        return self.status == self.Status.DRAFT

    @property
    def is_finalized(self) -> bool:
        return self.status not in (self.Status.DRAFT, self.Status.CANCELLED)


class SalesInvoiceItem(TimeStampedModel):
    class DiscountType(models.TextChoices):
        PERCENTAGE = "PERCENTAGE", "Percentage"
        FIXED = "FIXED", "Fixed"

    invoice = models.ForeignKey(SalesInvoice, on_delete=models.CASCADE, related_name="items")

    # The live Item this line was created from. PROTECT — see
    # apps.items.services.item_has_transactions, which this relationship
    # makes real: an Item referenced by any invoice line can no longer be
    # hard-deleted (only deactivated).
    item = models.ForeignKey("items.Item", on_delete=models.PROTECT, related_name="+")

    # --- Snapshots, copied from Item at the moment this line was added.
    # Deliberately duplicated rather than joined through to the live Item —
    # editing the Item later (renaming it, changing its GST rate or price)
    # must never alter a historical invoice. See docs/SALES_INVOICE_MODULE.md.
    item_name = models.CharField(max_length=255)
    item_code = models.CharField(max_length=50, blank=True)
    hsn_sac = models.CharField("HSN/SAC", max_length=20, blank=True)
    unit = models.CharField(max_length=100, blank=True)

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
    # added but can be overridden per line (see apps.sales.serializers).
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

    # taxable_amount + tax_amount — the line's grand total.
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "sales_invoice_items"
        verbose_name = "sales invoice item"
        verbose_name_plural = "sales invoice items"
        ordering = ["sort_order", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="invoice_item_quantity_gt_0"
            ),
            models.CheckConstraint(condition=models.Q(rate__gte=0), name="invoice_item_rate_gte_0"),
            models.CheckConstraint(
                condition=models.Q(discount_value__gte=0),
                name="invoice_item_discount_value_gte_0",
            ),
            models.CheckConstraint(
                condition=models.Q(gst_rate__gte=0) & models.Q(gst_rate__lte=100),
                name="invoice_item_gst_rate_between_0_and_100",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.item_name} x{self.quantity}"
