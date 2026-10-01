"""
Expenses module: direct business/operating expenses (electricity, rent,
salaries, stationery, ...) — deliberately distinct from Purchase Bills.

A Purchase Bill records a supplier payable that a later Payment Out
settles; an Expense is a direct cost with no payable of its own — its
``payment_mode`` is simply how it was paid, not a link to any other
document. Recording an Expense never creates a Purchase Bill or a
Payment Out (see docs/EXPENSE_MODULE.md).

Two models:

- ``ExpenseCategory`` — a simple, company-scoped grouping (e.g.
  "Electricity", "Rent"), identical in shape to ``apps.items.models.ItemCategory``.
- ``Expense`` — the expense record itself. Optionally linked to a Party
  (SUPPLIER/BOTH only, never mandatory), with a simple GST-applicable
  toggle. All money is Decimal; the backend (``apps.expenses.services``)
  is the sole source of truth for ``taxable_amount``/``cgst_amount``/
  ``sgst_amount``/``igst_amount``/``tax_amount``/``total_amount`` — never
  trust a client-supplied total.

Status is a simple three-state DRAFT -> RECORDED -> CANCELLED, the same
shape as Payment In/Payment Out (see ``apps.payments.models``), not the
DRAFT/UNPAID/PARTIALLY_PAID/PAID/OVERDUE/CANCELLED shape Sales Invoice and
Purchase Bill use — an Expense has no balance to pay off, so there's
nothing for that richer shape to represent.
"""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.common.models import TimeStampedModel
from apps.payments.models import PaymentIn


class ExpenseCategory(TimeStampedModel):
    """A company-scoped grouping for expenses (e.g. Electricity, Rent, Stationery)."""

    company = models.ForeignKey(
        "companies.Company",
        on_delete=models.PROTECT,
        related_name="expense_categories",
    )
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "expense_categories"
        verbose_name = "expense category"
        verbose_name_plural = "expense categories"
        ordering = ["name"]
        indexes = [
            models.Index(fields=["company", "is_active"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "name"], name="expense_category_company_name_unique"
            ),
        ]

    def __str__(self) -> str:
        return self.name


class Expense(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        RECORDED = "RECORDED", "Recorded"
        CANCELLED = "CANCELLED", "Cancelled"

    # Same string values as apps.sales.models.SalesInvoice.TaxMode /
    # apps.purchases.models.PurchaseBill.TaxMode, kept as this module's own
    # choices class so apps.expenses stays decoupled from apps.sales — see
    # apps.expenses.services.calculate_expense_totals, which reuses
    # apps.sales.services.calculate_invoice_totals purely by string value.
    class TaxMode(models.TextChoices):
        INTRA_STATE = "INTRA_STATE", "Intra-state (CGST + SGST)"
        INTER_STATE = "INTER_STATE", "Inter-state (IGST)"
        NO_TAX = "NO_TAX", "No tax"

    # Alias, not a second declaration: apps.payments is registered before
    # apps.expenses in LOCAL_APPS, so this module-level import is a safe,
    # forward-direction dependency (never the reverse). Lets callers write
    # ``Expense.PaymentMode.CASH`` naturally. See
    # apps.payments.models.PaymentOut for the identical pattern.
    PaymentMode = PaymentIn.PaymentMode

    company = models.ForeignKey(
        "companies.Company", on_delete=models.PROTECT, related_name="expenses"
    )

    # Generated once at creation by apps.expenses.services.generate_expense_number
    # and never changed afterward. Same algorithm as
    # apps.purchases.services.generate_bill_number.
    expense_number = models.CharField(max_length=30, editable=False)

    expense_date = models.DateField()

    category = models.ForeignKey(ExpenseCategory, on_delete=models.PROTECT, related_name="expenses")

    # Optional vendor/party this expense was paid to. Must be SUPPLIER or
    # BOTH — enforced in apps.expenses.serializers.ExpenseCreateUpdateSerializer,
    # the same restriction Purchase Bill applies to its own party field. A
    # pure CUSTOMER is never a valid choice; a plain electricity bill with
    # no party at all is equally valid (null=True).
    party = models.ForeignKey(
        "parties.Party",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="expenses",
    )

    description = models.TextField(blank=True)

    payment_mode = models.CharField(
        max_length=10, choices=PaymentIn.PaymentMode.choices, default=PaymentIn.PaymentMode.CASH
    )
    # Which bank/cash account this expense was paid from — same nullable-
    # for-backward-compatibility convention as
    # apps.payments.models.PaymentIn.bank_account (see that field's comment).
    bank_account = models.ForeignKey(
        "banking.BankAccount",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="expenses",
    )

    # --- Amount / GST -------------------------------------------------------
    # ``amount`` is the user-entered base (pre-tax) value. ``gst_applicable``
    # is a simple Yes/No toggle (spec requirement, kept independent of
    # tax_mode so "GST: No" always reads back exactly as entered, never as
    # a tax_mode the user never chose). Everything below is computed by
    # apps.expenses.services.calculate_expense_totals and re-derived on
    # every save — never trust a value posted directly from the client.
    # When gst_applicable is False, tax_mode/gst_rate are force-reset to
    # NO_TAX/0 by that same service, so a stored Expense's fields always
    # accurately reflect what was actually used to compute its tax.
    gst_applicable = models.BooleanField(default=False)
    tax_mode = models.CharField(max_length=15, choices=TaxMode.choices, default=TaxMode.NO_TAX)
    amount = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    gst_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    taxable_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    cgst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    sgst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    igst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    reference_number = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)

    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="expenses_created",
    )

    class Meta:
        db_table = "expenses"
        verbose_name = "expense"
        verbose_name_plural = "expenses"
        ordering = ["-expense_date", "-id"]
        indexes = [
            models.Index(fields=["company", "status"]),
            models.Index(fields=["company", "expense_date"]),
            models.Index(fields=["company", "category"]),
            models.Index(fields=["company", "party"]),
            models.Index(fields=["company", "payment_mode"]),
            models.Index(fields=["expense_number"]),
            # Bank Ledger / balance queries: bank_account + effective status + date range.
            models.Index(fields=["bank_account", "status", "expense_date"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "expense_number"], name="expense_company_number_unique"
            ),
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="expense_amount_gt_0"),
            models.CheckConstraint(
                condition=models.Q(gst_rate__gte=0) & models.Q(gst_rate__lte=100),
                name="expense_gst_rate_between_0_and_100",
            ),
        ]

    def __str__(self) -> str:
        return self.expense_number

    @property
    def is_editable(self) -> bool:
        """Only DRAFT expenses can be freely edited or deleted."""
        return self.status == self.Status.DRAFT
