"""
Party model: customers and suppliers of the business.

A single Party row can represent a customer, a supplier, or both — the same
real-world business should never need two rows. Sales Invoices, Purchase
Bills, Payment In/Out, Credit/Debit Notes, and the Party Ledger
(docs/PARTY_LEDGER_MODULE.md) all reference Party by foreign key.
"""

from django.core.validators import MinValueValidator, RegexValidator
from django.db import models

from apps.common.models import TimeStampedModel

# 15 characters: 2-digit state code, 10-character PAN, 1 entity code digit,
# the fixed letter 'Z', and 1 checksum character.
GSTIN_VALIDATOR = RegexValidator(
    regex=r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$",
    message="Enter a valid 15-character GSTIN.",
)

# 10 characters: 5 letters, 4 digits, 1 letter.
PAN_VALIDATOR = RegexValidator(
    regex=r"^[A-Z]{5}[0-9]{4}[A-Z]{1}$",
    message="Enter a valid 10-character PAN.",
)


class Party(TimeStampedModel):
    class PartyType(models.TextChoices):
        CUSTOMER = "CUSTOMER", "Customer"
        SUPPLIER = "SUPPLIER", "Supplier"
        BOTH = "BOTH", "Both"

    class OpeningBalanceType(models.TextChoices):
        RECEIVABLE = "RECEIVABLE", "Receivable"
        PAYABLE = "PAYABLE", "Payable"

    # Tenant scoping. Always derived from the authenticated user server-side
    # (see apps.parties.views) — never accepted from client input.
    company = models.ForeignKey(
        "companies.Company",
        on_delete=models.PROTECT,
        related_name="parties",
    )

    name = models.CharField(max_length=255)
    party_type = models.CharField(max_length=10, choices=PartyType.choices)
    contact_person = models.CharField(max_length=150, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    alternate_phone = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)

    # Billing and shipping are two independent addresses — a party's
    # registered/billing office is often a different place from where
    # goods actually ship to. Each carries its own country/state/city/
    # pincode rather than sharing one location block, since they can
    # legitimately be in different states (relevant for §5's tax_mode).
    # Pincode has no field-level format validator (unlike GSTIN/PAN) because
    # the format is country-specific (e.g. alphanumeric UK postcodes) — the
    # 6-digit Indian format is checked in the serializer, only when that
    # address's own country is India.
    billing_address = models.TextField(blank=True)
    billing_city = models.CharField(max_length=100, blank=True)
    billing_state = models.CharField(max_length=100, blank=True)
    billing_pincode = models.CharField(max_length=10, blank=True)
    billing_country = models.CharField(max_length=100, default="India", blank=True)

    shipping_address = models.TextField(blank=True)
    shipping_city = models.CharField(max_length=100, blank=True)
    shipping_state = models.CharField(max_length=100, blank=True)
    shipping_pincode = models.CharField(max_length=10, blank=True)
    shipping_country = models.CharField(max_length=100, default="India", blank=True)

    # Neither GSTIN nor PAN is required — many small businesses and
    # individual parties won't have one.
    gstin = models.CharField(max_length=15, blank=True, validators=[GSTIN_VALIDATOR])
    pan = models.CharField(max_length=10, blank=True, validators=[PAN_VALIDATOR])

    # Outstanding balance carried over from before this software was used.
    # Stored once at creation; the Party Ledger layers real transactions on
    # top of it — see apps.parties.services.get_party_ledger_entries.
    opening_balance = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)],
    )
    opening_balance_type = models.CharField(
        max_length=10,
        choices=OpeningBalanceType.choices,
        default=OpeningBalanceType.RECEIVABLE,
    )
    # The date ``opening_balance`` is as of. Null means "always before any
    # ledger date filter" — the common case for a balance carried over from
    # before this software was used, with no specific transaction date of
    # its own. When set and a Party Ledger date-range filter's ``from_date``
    # falls at or before it, the opening balance is folded into the
    # period's base opening figure exactly as when null; when the filter's
    # ``from_date`` falls after it, it appears as its own dated "Opening
    # Balance" row instead — see apps.parties.services.get_party_ledger_entries.
    opening_balance_date = models.DateField(null=True, blank=True)

    credit_limit = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)],
    )

    # Null means "use the company's default payment term" (see
    # apps.settings.services.resolve_payment_term) — a party never silently
    # copies the company default's days at save time, so a later change to
    # the company default still applies to any party left on NULL.
    payment_term = models.ForeignKey(
        "settings.PaymentTerm",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="parties",
    )

    notes = models.TextField(blank=True)

    # Soft deactivation. Parties are never hard-deleted once they have
    # transactions (see apps.parties.services.party_has_transactions);
    # inactive parties are hidden from normal selection but remain visible
    # in the management list under the "Inactive" filter.
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "parties"
        verbose_name = "party"
        verbose_name_plural = "parties"
        ordering = ["name"]
        indexes = [
            models.Index(fields=["company", "name"]),
            models.Index(fields=["company", "party_type"]),
            models.Index(fields=["company", "is_active"]),
            models.Index(fields=["phone"]),
            models.Index(fields=["gstin"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(opening_balance__gte=0),
                name="party_opening_balance_gte_0",
            ),
            models.CheckConstraint(
                condition=models.Q(credit_limit__gte=0),
                name="party_credit_limit_gte_0",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def is_customer(self) -> bool:
        return self.party_type in (self.PartyType.CUSTOMER, self.PartyType.BOTH)

    @property
    def is_supplier(self) -> bool:
        return self.party_type in (self.PartyType.SUPPLIER, self.PartyType.BOTH)
