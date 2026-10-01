"""
Payment In, Payment Out and Expense reports — effective (RECEIVED / PAID /
RECORDED) documents only, with their stored amounts.

Allocation safety (spec §78): a payment's ``amount`` is summed once, from
the payment table itself. Its allocated portion comes from a correlated
subquery per row and from a separate aggregate over the allocation table
for the summary — allocation rows are never joined onto the payments, so a
₹50,000 payment split ₹30,000 + ₹20,000 is ₹50,000, never ₹100,000.
Allocations can never exceed the payment (``apps.payments.services.
validate_allocations``), so unallocated = amount − allocated.
"""

from __future__ import annotations

from typing import Any

from django.db.models import Count, OuterRef, Q, QuerySet, Subquery, Sum
from django.db.models.functions import Coalesce

from ..definitions import INTEGER, MONEY, TEXT, Column, ReportData, Section
from ..params import ReportParams
from .common import (
    EXPENSE,
    MONEY_FIELD,
    PAYMENT_IN,
    PAYMENT_OUT,
    ZERO,
    effective_queryset,
    in_date_range,
    money_sum,
    order_by_key,
    status_label,
)

CASH_ORDERINGS = (
    ("-date", "Newest first"),
    ("date", "Oldest first"),
    ("-amount", "Amount: high to low"),
    ("amount", "Amount: low to high"),
    ("party", "Party name"),
)


def payment_mode_choices() -> tuple[tuple[str, str], ...]:
    from apps.payments.models import PaymentIn

    return tuple(PaymentIn.PaymentMode.choices)


def _apply_cash_filters(queryset: QuerySet, params: ReportParams) -> QuerySet:
    if params.party:
        queryset = queryset.filter(party=params.party)
    if params.payment_mode:
        queryset = queryset.filter(payment_mode=params.payment_mode)
    if params.bank_account:
        queryset = queryset.filter(bank_account=params.bank_account)
    return queryset


def _orderings(date_field: str, amount_field: str) -> dict[str, tuple[str, ...]]:
    return {
        "date": (date_field, "created_at", "id"),
        "-date": (f"-{date_field}", "-created_at", "-id"),
        "amount": (amount_field, "id"),
        "-amount": (f"-{amount_field}", "-id"),
        "party": ("party__name", date_field, "id"),
    }


# ---------------------------------------------------------------------------
# Payment In / Payment Out
# ---------------------------------------------------------------------------


def _build_payments(company, params: ReportParams, *, source: str) -> ReportData:
    from apps.payments.models import PaymentInAllocation, PaymentOutAllocation

    allocation_model = PaymentInAllocation if source == PAYMENT_IN else PaymentOutAllocation

    queryset = in_date_range(
        effective_queryset(source, company).select_related("party", "bank_account"),
        "payment_date",
        params,
    )
    queryset = _apply_cash_filters(queryset, params)
    if params.search:
        term = params.search
        queryset = queryset.filter(
            Q(payment_number__icontains=term)
            | Q(party__name__icontains=term)
            | Q(reference_number__icontains=term)
        )

    totals = queryset.aggregate(payment_count=Count("id"), total_amount=money_sum("amount"))
    allocated = (
        allocation_model.objects.filter(payment__in=queryset.values("id")).aggregate(
            total=Sum("amount")
        )["total"]
        or ZERO
    )
    summary = {
        **totals,
        "allocated_amount": allocated,
        "unallocated_amount": totals["total_amount"] - allocated,
    }

    allocated_per_payment = (
        allocation_model.objects.filter(payment=OuterRef("pk"))
        .order_by()
        .values("payment")
        .annotate(total=Sum("amount"))
        .values("total")
    )
    queryset = queryset.annotate(
        report_allocated=Coalesce(Subquery(allocated_per_payment), ZERO, output_field=MONEY_FIELD)
    )
    queryset = order_by_key(
        queryset, params.ordering or "-date", _orderings("payment_date", "amount")
    )

    def to_row(payment) -> dict[str, Any]:
        account = payment.bank_account
        return {
            "id": payment.id,
            "date": payment.payment_date,
            "number": payment.payment_number,
            "party_id": payment.party_id,
            "party_name": payment.party.name,
            "payment_mode": payment.payment_mode,
            "payment_mode_label": payment.get_payment_mode_display(),
            "bank_account_id": payment.bank_account_id,
            "bank_account_name": account.account_name if account else "",
            "amount": payment.amount,
            "allocated_amount": payment.report_allocated,
            "unallocated_amount": payment.amount - payment.report_allocated,
            "reference_number": payment.reference_number,
            "status": payment.status,
            "status_label": status_label(source, payment.status),
        }

    return ReportData(rows=queryset, summary=summary, to_row=to_row)


def build_payment_in_report(company, params: ReportParams) -> ReportData:
    return _build_payments(company, params, source=PAYMENT_IN)


def build_payment_out_report(company, params: ReportParams) -> ReportData:
    return _build_payments(company, params, source=PAYMENT_OUT)


# ---------------------------------------------------------------------------
# Expenses
# ---------------------------------------------------------------------------

CATEGORY_COLUMNS = [
    # Clicking a category narrows the report to it (a filter link, not a page).
    Column(
        "category_name", "Category", TEXT, link_type="FILTER:category", link_id_key="category_id"
    ),
    Column("count", "Expenses", INTEGER),
    Column("total_amount", "Total Amount", MONEY),
]


def build_expense_report(company, params: ReportParams) -> ReportData:
    queryset = in_date_range(
        effective_queryset(EXPENSE, company).select_related("category", "party", "bank_account"),
        "expense_date",
        params,
    )
    queryset = _apply_cash_filters(queryset, params)
    if params.category:
        queryset = queryset.filter(category=params.category)
    if params.search:
        term = params.search
        queryset = queryset.filter(
            Q(expense_number__icontains=term)
            | Q(description__icontains=term)
            | Q(category__name__icontains=term)
            | Q(party__name__icontains=term)
            | Q(reference_number__icontains=term)
        )

    summary = queryset.aggregate(
        expense_count=Count("id"),
        total_amount=money_sum("total_amount"),
        taxable_amount=money_sum("taxable_amount"),
        cgst_amount=money_sum("cgst_amount"),
        sgst_amount=money_sum("sgst_amount"),
        igst_amount=money_sum("igst_amount"),
        tax_amount=money_sum("tax_amount"),
    )
    by_category = [
        {
            "category_id": entry["category_id"],
            "category_name": entry["category__name"],
            "count": entry["count"],
            "total_amount": entry["total_amount"],
        }
        for entry in queryset.order_by()
        .values("category_id", "category__name")
        .annotate(count=Count("id"), total_amount=money_sum("total_amount"))
        .order_by("-total_amount", "category__name")
    ]

    queryset = order_by_key(
        queryset, params.ordering or "-date", _orderings("expense_date", "total_amount")
    )

    def to_row(expense) -> dict[str, Any]:
        account = expense.bank_account
        party = expense.party
        return {
            "id": expense.id,
            "date": expense.expense_date,
            "number": expense.expense_number,
            "category_id": expense.category_id,
            "category_name": expense.category.name,
            "party_id": expense.party_id,
            "party_name": party.name if party else "",
            "description": expense.description,
            "payment_mode": expense.payment_mode,
            "payment_mode_label": expense.get_payment_mode_display(),
            "bank_account_id": expense.bank_account_id,
            "bank_account_name": account.account_name if account else "",
            "taxable_amount": expense.taxable_amount,
            "cgst_amount": expense.cgst_amount,
            "sgst_amount": expense.sgst_amount,
            "igst_amount": expense.igst_amount,
            "tax_amount": expense.tax_amount,
            "total_amount": expense.total_amount,
            "status": expense.status,
            "status_label": status_label(EXPENSE, expense.status),
        }

    return ReportData(
        rows=queryset,
        summary=summary,
        to_row=to_row,
        sections=[Section("by_category", "Expenses by Category", CATEGORY_COLUMNS, by_category)],
    )
