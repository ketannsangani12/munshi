"""
Banking module — Phase 1: where the business's money is actually held.

``BankAccount`` covers both real bank accounts and cash-in-hand under one
model/``account_type`` (BANK/CASH) rather than two parallel schemas — a
"Cash in Hand" row is simply an account with ``account_type=CASH`` and its
bank-specific fields left blank. This mirrors how ``apps.parties.models.Party``
uses one model with a ``party_type`` choice instead of separate Customer/
Supplier tables, and makes future reporting across both kinds of account
trivial (one queryset, not a UNION).

There is deliberately no ``current_balance`` column here. A cached number
that can drift from its source transactions is worse than no cache at
all — see ``apps.banking.services`` (this module's centralized balance
service) for how the balance is derived, on every read, from:

    opening_balance
    + effective Payment In  (apps.payments.models.PaymentIn, status=RECEIVED)
    - effective Payment Out (apps.payments.models.PaymentOut, status=PAID)
    - effective Expense     (apps.expenses.models.Expense, status=RECORDED)

Sales Invoices, Purchase Bills, and Credit/Debit Notes never touch a bank
account directly (an invoice doesn't move money; only a payment against it
does) — see docs note in ``apps.banking.services`` module docstring.
"""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from apps.common.models import TimeStampedModel


class BankAccount(TimeStampedModel):
    class AccountType(models.TextChoices):
        BANK = "BANK", "Bank"
        CASH = "CASH", "Cash"

    # Tenant scoping — always derived from the authenticated user
    # server-side (see apps.banking.views), never accepted from the client.
    company = models.ForeignKey(
        "companies.Company", on_delete=models.PROTECT, related_name="bank_accounts"
    )

    account_name = models.CharField(max_length=150)
    account_type = models.CharField(max_length=10, choices=AccountType.choices)

    # Bank-only fields — required by apps.banking.serializers when
    # account_type=BANK, left blank for CASH (enforced in the serializer,
    # not here, the same way Party's country-dependent pincode format is
    # serializer-level rather than a model-level validator — see
    # apps.parties.serializers.PartyCreateUpdateSerializer.validate).
    bank_name = models.CharField(max_length=150, blank=True)
    account_number = models.CharField(max_length=30, blank=True)
    ifsc_code = models.CharField(max_length=11, blank=True)
    branch_name = models.CharField(max_length=150, blank=True)

    # Money available in the account as of opening_balance_date — never
    # negative (Party's own opening_balance carries the same constraint;
    # this codebase's accounting architecture has no concept of a negative
    # opening balance anywhere else, so Banking doesn't introduce one).
    # Never edited directly once effective transactions exist — see
    # apps.banking.serializers.BankAccountCreateUpdateSerializer.validate.
    opening_balance = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(0)],
    )
    # Null means "always in effect, no specific date" — identical
    # nullability/semantics convention to apps.parties.models.Party.opening_balance_date.
    opening_balance_date = models.DateField(null=True, blank=True)

    # Soft deactivation, same convention as Party/PaymentTerm/ExpenseCategory:
    # hidden from *new* selection but never removed while history exists —
    # see apps.banking.services.account_has_transactions.
    is_active = models.BooleanField(default=True)

    notes = models.TextField(blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="bank_accounts_created",
    )

    class Meta:
        db_table = "bank_accounts"
        verbose_name = "bank account"
        verbose_name_plural = "bank accounts"
        ordering = ["account_name"]
        indexes = [
            models.Index(fields=["company", "is_active"]),
            models.Index(fields=["company", "account_type"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "account_name"], name="bank_account_company_name_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(opening_balance__gte=0),
                name="bank_account_opening_balance_gte_0",
            ),
        ]

    def __str__(self) -> str:
        return self.account_name

    @property
    def masked_account_number(self) -> str:
        """
        e.g. "XXXX XXXX 1234" — every digit but the last 4 replaced with
        ``X``, then grouped in 4s for readability. Used everywhere the
        account number is *displayed* (list, detail); the raw
        ``account_number`` is only ever serialized back for the company's
        own create flow, never re-shown afterward — see
        apps.banking.serializers module docstring.
        """
        raw = self.account_number
        if not raw:
            return ""
        if len(raw) <= 4:
            return "X" * len(raw)
        masked = ("X" * (len(raw) - 4)) + raw[-4:]
        return " ".join(masked[i : i + 4] for i in range(0, len(masked), 4))
