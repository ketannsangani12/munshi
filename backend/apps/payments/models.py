"""
Payment In module: money received from customers, optionally allocated
against one or more Sales Invoices.

Two models:

- ``PaymentIn`` — the payment header (party, date, amount, mode,
  reference, status). ``amount`` is the total received; how much of it is
  actually allocated to invoices is derived from its ``allocations``
  (see ``allocated_amount``/``unallocated_amount`` below), never stored
  independently.
- ``PaymentInAllocation`` — one row per (payment, invoice) pair, the
  many-to-many join that lets a single payment cover several invoices and
  a single invoice be paid off across several payments.

Money is always ``DecimalField``; never a float. See
``apps.payments.services`` for allocation validation, numbering, and
status transitions, and ``apps.sales.services.recalculate_paid_amount``
for how a received/cancelled payment's allocations feed back into
``SalesInvoice.paid_amount``/``status`` — that logic lives on the invoice
side so it's never duplicated. Full write-up: docs/PAYMENT_IN_MODULE.md.
"""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from apps.common.models import TimeStampedModel


class PaymentIn(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        RECEIVED = "RECEIVED", "Received"
        CANCELLED = "CANCELLED", "Cancelled"

    class PaymentMode(models.TextChoices):
        CASH = "CASH", "Cash"
        BANK = "BANK", "Bank"
        UPI = "UPI", "UPI"
        CHEQUE = "CHEQUE", "Cheque"
        # Deliberately not Credit Card/Debit Card/NEFT/RTGS/IMPS yet — the
        # module spec asks for exactly these five modes; add more choices
        # here later rather than a separate lookup table when a real need
        # appears (see docs/PAYMENT_IN_MODULE.md).
        OTHER = "OTHER", "Other"

    # Tenant scoping — always derived from the authenticated user
    # server-side (see apps.payments.views), never accepted from the client.
    company = models.ForeignKey(
        "companies.Company", on_delete=models.PROTECT, related_name="payments_in"
    )

    # Generated once at creation by apps.payments.services.generate_payment_number
    # and never changed afterward — including on edit.
    payment_number = models.CharField(max_length=30, editable=False)

    # Only CUSTOMER/BOTH parties are valid choices — enforced in
    # apps.payments.serializers.PaymentInCreateUpdateSerializer, the same
    # way Sales Invoice restricts its own party field.
    party = models.ForeignKey("parties.Party", on_delete=models.PROTECT, related_name="payments_in")

    payment_date = models.DateField()
    amount = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    payment_mode = models.CharField(
        max_length=10, choices=PaymentMode.choices, default=PaymentMode.CASH
    )
    reference_number = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)

    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="payments_in_created",
    )

    class Meta:
        db_table = "payments_in"
        verbose_name = "payment in"
        verbose_name_plural = "payments in"
        ordering = ["-payment_date", "-id"]
        indexes = [
            models.Index(fields=["company", "status"]),
            models.Index(fields=["company", "payment_date"]),
            models.Index(fields=["payment_number"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "payment_number"], name="payment_in_company_number_unique"
            ),
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="payment_in_amount_gt_0"),
        ]

    def __str__(self) -> str:
        return self.payment_number

    @property
    def allocated_amount(self) -> Decimal:
        """
        Sum of this payment's own allocation rows — a fact about the
        payment record itself (kept for audit purposes even after
        cancellation), independent of whether those allocations currently
        count toward any invoice's paid_amount (see
        ``apps.sales.services.recalculate_paid_amount``, which only counts
        allocations belonging to a ``RECEIVED`` payment).
        """
        total = sum((allocation.amount for allocation in self.allocations.all()), Decimal("0.00"))
        return total

    @property
    def unallocated_amount(self) -> Decimal:
        """The advance/unallocated portion of this payment. Never negative."""
        remaining = self.amount - self.allocated_amount
        return remaining if remaining > 0 else Decimal("0.00")

    @property
    def is_editable(self) -> bool:
        """Only DRAFT payments can be freely edited or deleted."""
        return self.status == self.Status.DRAFT


class PaymentInAllocation(TimeStampedModel):
    payment = models.ForeignKey(PaymentIn, on_delete=models.CASCADE, related_name="allocations")

    # PROTECT: an invoice that has ever had a payment allocated against it
    # is real financial history and must never be silently orphaned.
    invoice = models.ForeignKey(
        "sales.SalesInvoice", on_delete=models.PROTECT, related_name="payment_allocations"
    )

    amount = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )

    class Meta:
        db_table = "payment_in_allocations"
        verbose_name = "payment in allocation"
        verbose_name_plural = "payment in allocations"
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["payment", "invoice"], name="payment_allocation_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="payment_allocation_amount_gt_0"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.payment.payment_number} -> {self.invoice.invoice_number}: {self.amount}"
