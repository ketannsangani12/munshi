"""
Day Book and All Transactions — one normalized, transaction-oriented list
across Sales Invoices, Purchase Bills, Payment In/Out, Expenses and
Credit/Debit Notes. This is an operational list, not a double-entry
journal: there are no debit/credit columns and no running balance.

Each source is filtered in the database, mapped onto common columns and
combined with ``UNION ALL``, so ordering and pagination happen in SQL and
nothing is loaded wholesale into Python. Every document is one row: a
Payment In allocated across three invoices is still one row for its full
amount (allocations are never joined in).

Money In / Money Out are only the cash movements — Payment In received,
Payment Out and Expenses paid. Invoices, bills and notes show an amount but
move no money until they're paid.
"""

from __future__ import annotations

from typing import Any

from django.db.models import CharField, Count, DateField, F, Q, QuerySet, Value
from django.db.models.functions import Cast, Coalesce, NullIf
from django.utils import timezone

from ..definitions import INTEGER, MONEY, TEXT, Column, ReportData, Section
from ..params import ReportParams
from .common import (
    CREDIT_NOTE,
    DEBIT_NOTE,
    EXPENSE,
    MONEY_FIELD,
    PAYMENT_IN,
    PAYMENT_OUT,
    PURCHASE_BILL,
    SALES_INVOICE,
    TRANSACTION_TYPE_CHOICES,
    TRANSACTION_TYPE_LABELS,
    ZERO,
    effective_queryset,
    in_date_range,
    money_sum,
    status_label,
)

TRANSACTION_ORDERINGS = (
    ("date", "Oldest first"),
    ("-date", "Newest first"),
    ("-amount", "Amount: high to low"),
    ("amount", "Amount: low to high"),
    ("party", "Party name"),
)

# source: (date field, number field, amount field, direction, fixed description)
_SOURCES: dict[str, tuple[str, str, str, str | None, str]] = {
    SALES_INVOICE: ("invoice_date", "invoice_number", "grand_total", None, "Sales invoice"),
    PURCHASE_BILL: ("bill_date", "bill_number", "total_amount", None, "Purchase bill"),
    PAYMENT_IN: ("payment_date", "payment_number", "amount", "in", "Payment received"),
    PAYMENT_OUT: ("payment_date", "payment_number", "amount", "out", "Payment made"),
    EXPENSE: ("expense_date", "expense_number", "total_amount", "out", "Expense"),
    CREDIT_NOTE: ("credit_note_date", "credit_note_number", "total_amount", None, "Credit note"),
    DEBIT_NOTE: ("debit_note_date", "debit_note_number", "total_amount", None, "Debit note"),
}

_COLUMNS = (
    "row_type",
    "row_date",
    "row_created",
    "row_id",
    "row_number",
    "row_party_id",
    "row_party",
    "row_description",
    "row_amount",
    "row_in",
    "row_out",
    "row_status",
    "row_due_date",
)

_ORDER_BY = {
    "date": ("row_date", "row_created", "row_type", "row_id"),
    "-date": ("-row_date", "-row_created", "-row_type", "-row_id"),
    "amount": ("row_amount", "row_date", "row_type", "row_id"),
    "-amount": ("-row_amount", "-row_date", "-row_type", "-row_id"),
    "party": ("row_party", "row_date", "row_type", "row_id"),
}


def _description(source: str):
    fixed = _SOURCES[source][4]
    if source == EXPENSE:
        return Coalesce(
            NullIf(F("description"), Value("")), F("category__name"), output_field=CharField()
        )
    if source in (CREDIT_NOTE, DEBIT_NOTE):
        return Coalesce(NullIf(F("description"), Value("")), Value(fixed), output_field=CharField())
    return Value(fixed, output_field=CharField())


def _search_q(source: str, term: str) -> Q:
    number_field = _SOURCES[source][1]
    condition = Q(**{f"{number_field}__icontains": term}) | Q(party__name__icontains=term)
    if source == EXPENSE:
        condition |= Q(description__icontains=term) | Q(category__name__icontains=term)
    if source in (CREDIT_NOTE, DEBIT_NOTE):
        condition |= Q(description__icontains=term)
    if source in (PAYMENT_IN, PAYMENT_OUT, EXPENSE):
        condition |= Q(reference_number__icontains=term)
    return condition


def _filtered(source: str, company, params: ReportParams) -> QuerySet:
    date_field = _SOURCES[source][0]
    queryset = in_date_range(effective_queryset(source, company), date_field, params)
    if params.party:
        queryset = queryset.filter(party=params.party)
    if params.search:
        queryset = queryset.filter(_search_q(source, params.search))
    return queryset.order_by()


def _normalized(source: str, queryset: QuerySet) -> QuerySet:
    date_field, number_field, amount_field, direction, _ = _SOURCES[source]
    amount = Cast(F(amount_field), MONEY_FIELD)
    zero = Value(ZERO, output_field=MONEY_FIELD)
    return queryset.annotate(
        row_type=Value(source, output_field=CharField()),
        row_date=F(date_field),
        row_created=F("created_at"),
        row_id=F("id"),
        row_number=F(number_field),
        row_party_id=F("party_id"),
        row_party=F("party__name"),
        row_description=_description(source),
        row_amount=amount,
        row_in=amount if direction == "in" else zero,
        row_out=amount if direction == "out" else zero,
        row_status=F("status"),
        row_due_date=(
            F("due_date")
            if source in (SALES_INVOICE, PURCHASE_BILL)
            else Value(None, output_field=DateField())
        ),
    ).values(*_COLUMNS)


def _display_status(row: dict[str, Any]) -> str:
    """
    Invoices and bills show OVERDUE the way their own list pages do: an
    UNPAID/PARTIALLY_PAID document (so still owed) whose stored due date has
    passed. Everything else shows its stored status.
    """
    status = row["row_status"]
    due_date = row["row_due_date"]
    if status in ("UNPAID", "PARTIALLY_PAID") and due_date and due_date < timezone.localdate():
        return "OVERDUE"
    return status


def _to_row(row: dict[str, Any]) -> dict[str, Any]:
    source = row["row_type"]
    status = _display_status(row)
    return {
        "transaction_type": source,
        "transaction_type_label": TRANSACTION_TYPE_LABELS[source],
        "date": row["row_date"],
        "transaction_id": row["row_id"],
        "transaction_number": row["row_number"],
        "party_id": row["row_party_id"],
        "party_name": row["row_party"] or "",
        "description": row["row_description"] or "",
        "amount": row["row_amount"],
        "money_in": row["row_in"],
        "money_out": row["row_out"],
        "status": status,
        "status_label": status_label(source, status),
    }


BY_TYPE_COLUMNS = [
    Column("transaction_type_label", "Transaction Type", TEXT),
    Column("count", "Count", INTEGER),
    Column("amount", "Amount", MONEY),
    Column("money_in", "Money In", MONEY),
    Column("money_out", "Money Out", MONEY),
]


def build_transactions(company, params: ReportParams, *, default_ordering: str) -> ReportData:
    sources = [params.transaction_type] if params.transaction_type else list(_SOURCES)

    by_type = []
    parts = []
    for source, _label in TRANSACTION_TYPE_CHOICES:
        if source not in sources:
            continue
        queryset = _filtered(source, company, params)
        amount_field, direction = _SOURCES[source][2], _SOURCES[source][3]
        totals = queryset.aggregate(count=Count("id"), amount=money_sum(amount_field))
        by_type.append(
            {
                "transaction_type": source,
                "transaction_type_label": TRANSACTION_TYPE_LABELS[source],
                "count": totals["count"],
                "amount": totals["amount"],
                "money_in": totals["amount"] if direction == "in" else ZERO,
                "money_out": totals["amount"] if direction == "out" else ZERO,
            }
        )
        parts.append(_normalized(source, queryset))

    rows = parts[0].union(*parts[1:], all=True) if len(parts) > 1 else parts[0]
    rows = rows.order_by(*_ORDER_BY[params.ordering or default_ordering])

    summary = {
        "transaction_count": sum(entry["count"] for entry in by_type),
        "total_money_in": sum((entry["money_in"] for entry in by_type), ZERO),
        "total_money_out": sum((entry["money_out"] for entry in by_type), ZERO),
        **{f"{entry['transaction_type'].lower()}_count": entry["count"] for entry in by_type},
    }
    return ReportData(
        rows=rows,
        summary=summary,
        to_row=_to_row,
        sections=[Section("by_type", "By Transaction Type", BY_TYPE_COLUMNS, by_type)],
    )


def build_day_book(company, params: ReportParams) -> ReportData:
    return build_transactions(company, params, default_ordering="date")


def build_all_transactions(company, params: ReportParams) -> ReportData:
    return build_transactions(company, params, default_ordering="-date")
