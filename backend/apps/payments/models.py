"""
Payment In / Payment Out module.

Payment In: money received from customers, optionally allocated against
one or more Sales Invoices. Payment Out: money paid to suppliers,
optionally allocated against one or more Purchase Bills — the mirror
image, living in the same app since both are fundamentally the same
concept (a money-movement record with many-to-many allocations against a
company's own financial documents) pointed in opposite directions. See
docs/PAYMENT_OUT_MODULE.md for everywhere Payment Out's shape/behavior
differs from Payment In's, and why.

Four models:

- ``PaymentIn`` — the payment header (party, date, amount, mode,
  reference, status). ``amount`` is the total received; how much of it is
  actually allocated to invoices is derived from its ``allocations``
  (see ``allocated_amount``/``unallocated_amount`` below), never stored
  independently.
- ``PaymentInAllocation`` — one row per (payment, invoice) pair, the
  many-to-many join that lets a single payment cover several invoices and
  a single invoice be paid off across several payments.
- ``PaymentOut`` — the same shape as ``PaymentIn``, against suppliers.
- ``PaymentOutAllocation`` — the same shape as ``PaymentInAllocation``,
  against ``PurchaseBill``.

Money is always ``DecimalField``; never a float. See
``apps.payments.services`` for allocation validation, numbering, and
status transitions, ``apps.sales.services.recalculate_paid_amount`` for
how a received/cancelled Payment In's allocations feed back into
``SalesInvoice.paid_amount``/``status``, and
``apps.purchases.services.recalculate_paid_amount`` for the Payment Out
equivalent against ``PurchaseBill`` — that logic lives on the
invoice/bill side in both cases so it's never duplicated. Full write-up:
docs/PAYMENT_IN_MODULE.md and docs/PAYMENT_OUT_MODULE.md.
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
    # Which bank/cash account received this payment (apps.banking.models.BankAccount).
    # Nullable for backward compatibility: rows created before the Banking
    # module existed have — and keep — bank_account=NULL forever (never
    # guessed retroactively; see apps.banking.services module docstring and
    # docs/BANKING_MODULE.md). A NULL row simply never counts toward any
    # account's balance. Required on new saves whenever payment_mode calls
    # for one — enforced in
    # apps.payments.serializers.PaymentInCreateUpdateSerializer.validate via
    # apps.banking.services.validate_transaction_account, never here.
    bank_account = models.ForeignKey(
        "banking.BankAccount",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="payments_in",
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
            # Bank Ledger / balance queries: bank_account + effective status + date range.
            models.Index(fields=["bank_account", "status", "payment_date"]),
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


class PaymentOut(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        # Named "Paid" rather than "Received" (PaymentIn's equivalent
        # state) — the mirror-image verb for money going out rather than
        # coming in. Structurally identical 3-state DRAFT -> action-done ->
        # CANCELLED lifecycle as PaymentIn.Status.
        PAID = "PAID", "Paid"
        CANCELLED = "CANCELLED", "Cancelled"

    # Alias, not a second declaration: lets callers write
    # ``PaymentOut.PaymentMode.CASH`` naturally (services, serializers,
    # tests) while the field's ``choices=`` below (and every value that
    # produces) stays byte-for-byte PaymentIn's own enum — see the
    # ``payment_mode`` field comment.
    PaymentMode = PaymentIn.PaymentMode

    # Tenant scoping — always derived from the authenticated user
    # server-side (see apps.payments.views), never accepted from the client.
    company = models.ForeignKey(
        "companies.Company", on_delete=models.PROTECT, related_name="payments_out"
    )

    # Generated once at creation by apps.payments.services.generate_payment_out_number
    # and never changed afterward — including on edit.
    payment_number = models.CharField(max_length=30, editable=False)

    # Only SUPPLIER/BOTH parties are valid choices — enforced in
    # apps.payments.serializers.PaymentOutCreateUpdateSerializer, the same
    # way Purchase Bill restricts its own party field (the inverse of
    # PaymentIn's CUSTOMER/BOTH restriction).
    party = models.ForeignKey(
        "parties.Party", on_delete=models.PROTECT, related_name="payments_out"
    )

    payment_date = models.DateField()
    amount = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    # Reuses PaymentIn's own PaymentMode choices directly (same file, same
    # concept — how money changes hands is identical in both directions) —
    # never a second, independently-maintained set of payment modes.
    payment_mode = models.CharField(
        max_length=10, choices=PaymentIn.PaymentMode.choices, default=PaymentIn.PaymentMode.CASH
    )
    # Which bank/cash account paid this out — same nullable-for-backward-
    # compatibility convention as PaymentIn.bank_account above.
    bank_account = models.ForeignKey(
        "banking.BankAccount",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="payments_out",
    )
    reference_number = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)

    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="payments_out_created",
    )

    class Meta:
        db_table = "payments_out"
        verbose_name = "payment out"
        verbose_name_plural = "payments out"
        ordering = ["-payment_date", "-id"]
        indexes = [
            models.Index(fields=["company", "status"]),
            models.Index(fields=["company", "payment_date"]),
            models.Index(fields=["payment_number"]),
            # Bank Ledger / balance queries: bank_account + effective status + date range.
            models.Index(fields=["bank_account", "status", "payment_date"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "payment_number"], name="payment_out_company_number_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="payment_out_amount_gt_0"
            ),
        ]

    def __str__(self) -> str:
        return self.payment_number

    @property
    def allocated_amount(self) -> Decimal:
        """Sum of this payment's own allocation rows — identical semantics to PaymentIn's."""
        total = sum((allocation.amount for allocation in self.allocations.all()), Decimal("0.00"))
        return total

    @property
    def unallocated_amount(self) -> Decimal:
        """The supplier-advance/unallocated portion of this payment. Never negative."""
        remaining = self.amount - self.allocated_amount
        return remaining if remaining > 0 else Decimal("0.00")

    @property
    def is_editable(self) -> bool:
        """Only DRAFT payments can be freely edited or deleted."""
        return self.status == self.Status.DRAFT


class PaymentOutAllocation(TimeStampedModel):
    payment = models.ForeignKey(PaymentOut, on_delete=models.CASCADE, related_name="allocations")

    # PROTECT: a bill that has ever had a payment allocated against it is
    # real financial history and must never be silently orphaned.
    purchase_bill = models.ForeignKey(
        "purchases.PurchaseBill", on_delete=models.PROTECT, related_name="payment_allocations"
    )

    amount = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )

    class Meta:
        db_table = "payment_out_allocations"
        verbose_name = "payment out allocation"
        verbose_name_plural = "payment out allocations"
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["payment", "purchase_bill"], name="payment_out_allocation_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="payment_out_allocation_amount_gt_0"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.payment.payment_number} -> {self.purchase_bill.bill_number}: {self.amount}"
