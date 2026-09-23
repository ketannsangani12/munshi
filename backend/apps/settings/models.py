"""
Application-wide configuration that belongs to a company rather than to any
one business module. ``PaymentTerm`` is the first (and, for now, only)
resident — see docs/PAYMENT_TERMS.md for the full write-up.

This app loads early (see ``LOCAL_APPS`` in config/settings/base.py — right
after ``apps.users``, before ``apps.parties``/``apps.items``/``apps.sales``)
specifically so those later apps can reference ``PaymentTerm`` with a
normal, top-level import instead of the local-import workaround used
elsewhere in this codebase for *backward* references.
"""

from django.db import models

from apps.common.models import TimeStampedModel


class PaymentTerm(TimeStampedModel):
    """
    A named, reusable "pay within N days" rule — e.g. "Due in 30 Days".
    Company-scoped (never shared across tenants) and reused by both Party
    (as an optional override of the company default) and SalesInvoice (as
    a FK *plus* a historical snapshot — see docs/PAYMENT_TERMS.md for why
    the snapshot is required).
    """

    company = models.ForeignKey(
        "companies.Company", on_delete=models.PROTECT, related_name="payment_terms"
    )

    name = models.CharField(max_length=100)
    days = models.IntegerField(help_text="0 means due on the invoice date itself.")
    description = models.TextField(blank=True)

    # Exactly one PaymentTerm per company may have is_default=True — enforced
    # by the partial unique constraint below, not just application code, so
    # a race between two "set as default" requests can never leave a company
    # with two (or zero, mid-transition aside) defaults.
    is_default = models.BooleanField(default=False)

    # Soft deactivation, same convention as Party/Item: an inactive term is
    # hidden from *new* selection (Party form, Invoice form) but a Party or
    # SalesInvoice already pointing at it keeps working — see
    # apps.settings.services for the guards that keep this true.
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "payment_terms"
        verbose_name = "payment term"
        verbose_name_plural = "payment terms"
        ordering = ["days", "name"]
        indexes = [
            models.Index(fields=["company", "is_active"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "name"], name="payment_term_company_name_unique"
            ),
            models.UniqueConstraint(
                fields=["company"],
                condition=models.Q(is_default=True),
                name="payment_term_one_default_per_company",
            ),
            models.CheckConstraint(condition=models.Q(days__gte=0), name="payment_term_days_gte_0"),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def display_label(self) -> str:
        """Human-readable form used everywhere in the UI — see services.format_payment_term_label."""
        if self.days == 0:
            return "Due on Invoice Date"
        if self.days == 1:
            return "Due in 1 Day"
        return f"Due in {self.days} Days"
