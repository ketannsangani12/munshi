"""
Payment Term business logic, kept out of views/serializers — this module
is the single source of truth for resolving which payment term applies to
a party/invoice and for the date arithmetic that turns a term into a due
date. Every caller (Party defaults display, Sales Invoice creation, future
Purchase Bills) goes through these functions rather than re-deriving the
logic independently. See docs/PAYMENT_TERMS.md.

Nothing here imports Django REST Framework — validation failures raise
``PaymentTermValidationError`` (the same framework-agnostic pattern as
``apps.sales.services.InvoiceCalculationError``), which the serializer
layer catches and re-raises as ``serializers.ValidationError``.
"""

from __future__ import annotations

from datetime import date, timedelta

from django.db import transaction

from apps.companies.models import Company

from .models import PaymentTerm

DEFAULT_TERMS = [
    ("Due in 1 Day", 1),
    ("Due in 30 Days", 30, True),  # is_default
    ("Due in 60 Days", 60),
    ("Due in 90 Days", 90),
]


class PaymentTermValidationError(Exception):
    """Raised for any invalid payment term operation. ``errors`` is a DRF-style field-keyed dict."""

    def __init__(self, errors: dict[str, list[str]]) -> None:
        self.errors = errors
        super().__init__(str(errors))


def ensure_default_payment_terms(company: Company) -> None:
    """
    Seed the standard 1/30/60/90-day terms for ``company`` if it has none
    yet (idempotent — safe to call on every Company save, and from the
    backfill management command). Never overwrites/duplicates terms a user
    has already customized: it only fires when the company has zero terms.
    """
    if PaymentTerm.objects.filter(company=company).exists():
        return
    for entry in DEFAULT_TERMS:
        name, days = entry[0], entry[1]
        is_default = len(entry) > 2 and entry[2]
        PaymentTerm.objects.get_or_create(
            company=company, name=name, defaults={"days": days, "is_default": is_default}
        )


def get_company_default_payment_term(company: Company) -> PaymentTerm | None:
    return PaymentTerm.objects.filter(company=company, is_default=True, is_active=True).first()


def resolve_payment_term(company: Company, party=None) -> PaymentTerm | None:
    """
    1. If ``party`` has its own *active* payment term, use it.
    2. Otherwise (no party override, or the override has since been
       deactivated — see docs/PAYMENT_TERMS.md "Deactivating a term in
       use"), fall back to the company's active default term.
    3. If neither exists (a company with no payment terms configured at
       all), return ``None`` — callers treat that as "due on invoice
       date" rather than raising, so the system never breaks just because
       Payment Terms hasn't been set up yet.
    """
    if party is not None and party.payment_term_id and party.payment_term.is_active:
        return party.payment_term
    # Falls through here even when the party HAS a payment_term set but
    # it's since been deactivated — an inactive term must not silently
    # keep steering new invoices, only historical ones that already
    # snapshot it (see docs/PAYMENT_TERMS.md "Deactivating a term in use").
    return get_company_default_payment_term(company)


def calculate_due_date(invoice_date: date, days: int) -> date:
    """Pure date arithmetic — the one place "invoice_date + N days" is computed."""
    return invoice_date + timedelta(days=days)


def set_default_payment_term(term: PaymentTerm) -> PaymentTerm:
    """
    Atomically make ``term`` the sole default for its company: clears the
    flag on whichever term currently holds it (if any) before setting it
    on ``term``, so the partial-unique-index constraint is never violated
    mid-transaction.
    """
    if not term.is_active:
        raise PaymentTermValidationError(
            {"is_default": ["Cannot set an inactive payment term as default. Activate it first."]}
        )
    with transaction.atomic():
        PaymentTerm.objects.filter(company=term.company, is_default=True).exclude(
            pk=term.pk
        ).update(is_default=False)
        term.is_default = True
        term.save(update_fields=["is_default", "updated_at"])
    return term


def deactivate_payment_term(term: PaymentTerm) -> PaymentTerm:
    """A company must always have a usable default, so the default term can't be deactivated directly."""
    if term.is_default:
        raise PaymentTermValidationError(
            {
                "is_active": [
                    "Cannot deactivate the default payment term. Set a different term as default first."
                ]
            }
        )
    term.is_active = False
    term.save(update_fields=["is_active", "updated_at"])
    return term


def payment_term_in_use(term: PaymentTerm) -> bool:
    """
    Whether ``term`` is referenced by any Party or SalesInvoice, making
    hard deletion unsafe (deactivate instead).
    """
    # Local imports: apps.parties/apps.sales depend on apps.settings (they
    # FK PaymentTerm), so importing them at module level here — the
    # reverse direction — would risk a circular import at Django's
    # app-loading time (same pattern used throughout this codebase, e.g.
    # apps.parties.services.party_has_transactions).
    from apps.parties.models import Party
    from apps.sales.models import SalesInvoice

    if Party.objects.filter(payment_term=term).exists():
        return True
    return SalesInvoice.objects.filter(payment_term=term).exists()


def delete_payment_term(term: PaymentTerm) -> None:
    if term.is_default:
        raise PaymentTermValidationError(
            {"non_field_errors": ["Cannot delete the default payment term."]}
        )
    if payment_term_in_use(term):
        raise PaymentTermValidationError(
            {
                "non_field_errors": [
                    "This payment term is used by existing parties or invoices and cannot be "
                    "deleted. Deactivate it instead."
                ]
            }
        )
    term.delete()
