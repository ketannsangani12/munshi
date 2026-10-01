"""
Expense business logic, kept out of views/serializers — this codebase's
established service-layer convention (plain functions in one
``services.py`` per app; see docs/ARCHITECTURE.md §2.2).

This module is the single source of truth for:

- Expense numbering (``generate_expense_number``) — identical algorithm to
  ``apps.purchases.services.generate_bill_number``.
- All money calculation (``calculate_expense_totals``) — a thin wrapper
  around ``apps.sales.services.calculate_invoice_totals``, called with one
  synthetic line representing the whole expense (quantity=1, rate=amount).
  This is genuine reuse of that function (it's pure, takes only
  primitives, and only ever compares ``tax_mode``/``discount_type`` by
  string value — see that function's docstring), not a second, independent
  GST engine. ``apply_calculated_totals`` is the one place that result is
  written onto an ``Expense`` instance.
- Status transitions (``record_expense``, ``cancel_expense``) and
  duplication (``duplicate_expense``) — same shape as
  ``apps.payments.services``' ``pay_payment_out``/``cancel_payment_out``
  (DRAFT -> RECORDED -> CANCELLED, not the richer UNPAID/PARTIALLY_PAID/
  PAID/OVERDUE shape Purchase Bill uses — an Expense has no balance to pay
  off).
- Category-in-use checks (``category_in_use``) — identical to
  ``apps.items.services.category_in_use``.
- New-company category seeding (``ensure_default_expense_categories``) —
  identical pattern to ``apps.settings.services.ensure_default_payment_terms``.

Nothing here imports Django REST Framework — calculation/validation
failures raise ``ExpenseCalculationError`` (a plain exception carrying a
field-keyed error dict), which the serializer's ``validate()``/``create()``/
``update()`` catches and re-raises as ``serializers.ValidationError``.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.companies.models import Company
from apps.sales.services import InvoiceCalculationError, calculate_invoice_totals
from apps.users.models import User

from .models import Expense, ExpenseCategory

EXPENSE_NUMBER_SEQUENCE_RE = re.compile(r"(\d+)\s*$")

# Maps the synthetic single-line error keys calculate_invoice_totals raises
# (it always addresses "the line at index 0") back onto this module's real,
# user-facing field names.
_ERROR_KEY_REMAP = {
    "items": "non_field_errors",
    "items.0.quantity": "amount",
    "items.0.rate": "amount",
    "items.0.gst_rate": "gst_rate",
}


class ExpenseCalculationError(Exception):
    """Raised for any invalid expense input. ``errors`` is a DRF-style field-keyed dict."""

    def __init__(self, errors: dict[str, list[str]]) -> None:
        self.errors = errors
        super().__init__(str(errors))


# ---------------------------------------------------------------------------
# Expense numbering
# ---------------------------------------------------------------------------


def generate_expense_number(company: Company) -> str:
    """
    Generate the next sequential expense number for ``company``, e.g. "EXP-0001".

    Identical algorithm to ``apps.purchases.services.generate_bill_number``:
    locks the company's existing expense rows (``select_for_update``) while
    computing the next sequence, so two concurrent expense creations for the
    same company can never collide. Never changes once assigned.
    """
    prefix = company.expense_prefix or "EXP-"
    with transaction.atomic():
        existing_numbers = list(
            Expense.objects.select_for_update()
            .filter(company=company)
            .values_list("expense_number", flat=True)
        )
        max_sequence = 0
        for number in existing_numbers:
            match = EXPENSE_NUMBER_SEQUENCE_RE.search(number)
            if match:
                max_sequence = max(max_sequence, int(match.group(1)))
        return f"{prefix}{max_sequence + 1:04d}"


# ---------------------------------------------------------------------------
# Calculation
# ---------------------------------------------------------------------------


def calculate_expense_totals(
    *, gst_applicable: bool, tax_mode: str, gst_rate: Decimal, amount: Decimal
) -> dict[str, Any]:
    """
    An expense's totals, built on top of the shared ``calculate_invoice_totals``
    engine (see module docstring for why this is reuse, not duplication).

    When ``gst_applicable`` is False, tax is always zero regardless of
    whatever ``tax_mode``/``gst_rate`` were passed — the effective values
    used (and returned via ``effective_tax_mode``/``effective_gst_rate``,
    for the caller to persist) are forced to NO_TAX/0. This is the one
    place that forcing happens, so a saved Expense's own fields always
    accurately reflect what was actually used to compute its tax.

    Raises ``ExpenseCalculationError`` for any invalid input. Pure and
    DB-free — safe to call from tests without a database.
    """
    effective_tax_mode = tax_mode if gst_applicable else Expense.TaxMode.NO_TAX
    effective_gst_rate = gst_rate if gst_applicable else Decimal("0")

    lines = [
        {
            "quantity": Decimal("1"),
            "rate": amount,
            "discount_type": "FIXED",
            "discount_value": Decimal("0"),
            "gst_rate": effective_gst_rate,
        }
    ]

    try:
        result = calculate_invoice_totals(
            tax_mode=effective_tax_mode,
            discount_type="FIXED",
            discount_value=Decimal("0"),
            lines=lines,
        )
    except InvoiceCalculationError as exc:
        remapped: dict[str, list[str]] = {}
        for key, messages in exc.errors.items():
            remapped.setdefault(_ERROR_KEY_REMAP.get(key, key), []).extend(messages)
        raise ExpenseCalculationError(remapped) from exc

    return {
        "effective_tax_mode": effective_tax_mode,
        "effective_gst_rate": effective_gst_rate,
        "taxable_amount": result["taxable_amount"],
        "cgst_amount": result["cgst_amount"],
        "sgst_amount": result["sgst_amount"],
        "igst_amount": result["igst_amount"],
        "tax_amount": result["tax_amount"],
        "total_amount": result["grand_total"],
    }


def apply_calculated_totals(expense: Expense) -> Expense:
    """
    Recalculate every money field on ``expense`` from its own
    ``gst_applicable``/``tax_mode``/``gst_rate``/``amount`` inputs (see
    ``calculate_expense_totals``) and save. The one place calculated
    financial data is written — used by create and update.
    """
    result = calculate_expense_totals(
        gst_applicable=expense.gst_applicable,
        tax_mode=expense.tax_mode,
        gst_rate=expense.gst_rate,
        amount=expense.amount,
    )

    expense.tax_mode = result["effective_tax_mode"]
    expense.gst_rate = result["effective_gst_rate"]
    expense.taxable_amount = result["taxable_amount"]
    expense.cgst_amount = result["cgst_amount"]
    expense.sgst_amount = result["sgst_amount"]
    expense.igst_amount = result["igst_amount"]
    expense.tax_amount = result["tax_amount"]
    expense.total_amount = result["total_amount"]
    expense.save()
    return expense


# ---------------------------------------------------------------------------
# Lifecycle actions
# ---------------------------------------------------------------------------


def record_expense(expense: Expense) -> Expense:
    """
    DRAFT -> RECORDED. Once recorded, an expense counts toward expense
    totals/reports (future work) and can no longer be freely edited —
    only cancelled. Identical shape to
    ``apps.payments.services.pay_payment_out``.
    """
    if expense.status != Expense.Status.DRAFT:
        raise ExpenseCalculationError(
            {"non_field_errors": ["Only draft expenses can be recorded."]}
        )

    from apps.banking import services as banking_services

    with transaction.atomic():
        try:
            banking_services.validate_finalize_account(
                bank_account_id=expense.bank_account_id,
                company=expense.company,
                payment_mode=expense.payment_mode,
            )
        except banking_services.BankingValidationError as exc:
            raise ExpenseCalculationError(exc.errors) from exc
        expense.status = Expense.Status.RECORDED
        expense.save(update_fields=["status", "updated_at"])
    return expense


def cancel_expense(expense: Expense) -> Expense:
    """
    RECORDED -> CANCELLED only. A DRAFT expense isn't "cancelled" — it's
    simply deleted (see ExpenseDetailView.destroy); an already-cancelled
    expense can't be cancelled again. Never physically deletes a recorded
    record. Identical rule to ``apps.payments.services.cancel_payment_out``.
    """
    if expense.status == Expense.Status.CANCELLED:
        raise ExpenseCalculationError({"non_field_errors": ["This expense is already cancelled."]})
    if expense.status == Expense.Status.DRAFT:
        raise ExpenseCalculationError(
            {"non_field_errors": ["Draft expenses cannot be cancelled. Delete it instead."]}
        )

    with transaction.atomic():
        expense.status = Expense.Status.CANCELLED
        expense.save(update_fields=["status", "updated_at"])
    return expense


def duplicate_expense(expense: Expense, *, created_by: User) -> Expense:
    """
    Create a new independent DRAFT copying category/party/description/
    payment mode/account/GST config/notes — never the original's number,
    status, or timestamps. The expense date resets to today, exactly like
    ``apps.purchases.services.duplicate_bill`` resets its own bill date.
    """
    with transaction.atomic():
        new_expense = Expense(
            company=expense.company,
            expense_number=generate_expense_number(expense.company),
            expense_date=timezone.localdate(),
            category=expense.category,
            party=expense.party,
            description=expense.description,
            payment_mode=expense.payment_mode,
            bank_account=expense.bank_account,
            gst_applicable=expense.gst_applicable,
            tax_mode=expense.tax_mode,
            amount=expense.amount,
            gst_rate=expense.gst_rate,
            reference_number=expense.reference_number,
            notes=expense.notes,
            status=Expense.Status.DRAFT,
            created_by=created_by,
        )
        new_expense.save()
        apply_calculated_totals(new_expense)
    return new_expense


# ---------------------------------------------------------------------------
# Category
# ---------------------------------------------------------------------------


def category_in_use(category: ExpenseCategory) -> bool:
    """Whether any expense still references this category (blocks deletion)."""
    return category.expenses.exists()


DEFAULT_EXPENSE_CATEGORY_NAMES = [
    "Electricity",
    "Rent",
    "Salary & Wages",
    "Telephone & Internet",
    "Stationery",
    "Repairs & Maintenance",
    "Transportation",
    "Bank Charges",
    "Professional Fees",
    "Advertisement",
    "Travel",
    "Office Expenses",
    "Insurance",
    "Legal & Compliance",
    "Other",
]


def ensure_default_expense_categories(company: Company) -> None:
    """
    Create the standard default expense categories for ``company`` if it
    has none yet. Idempotent and safe to call multiple times — never
    touches a company that already has at least one category (whether
    from this seeding or created manually). Identical pattern to
    ``apps.settings.services.ensure_default_payment_terms``.
    """
    if ExpenseCategory.objects.filter(company=company).exists():
        return
    ExpenseCategory.objects.bulk_create(
        [ExpenseCategory(company=company, name=name) for name in DEFAULT_EXPENSE_CATEGORY_NAMES]
    )
