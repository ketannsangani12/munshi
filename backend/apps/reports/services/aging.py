"""
Sale Aging and Purchase Aging — the existing Receivable/Payable engine
(``apps.receivables.services``), not a second one. Rows come from
``get_receivable_queryset``/``get_payable_queryset`` (outstanding =
total − valid payments − valid Credit/Debit Notes, positive only) and the
summary from ``summarize_receivables``/``summarize_payables`` over the very
same filtered queryset, so the report total always equals what the
Receivables/Payables pages show for the same as-of date and filters.

Buckets use each document's stored ``due_date`` snapshot — never the
party's current payment term.
"""

from __future__ import annotations

from typing import Any

from django.db.models import Q
from django.utils import timezone

from apps.receivables import services as receivables

from ..definitions import ReportData
from ..params import ReportParams
from .common import order_by_key

AGING_BUCKET_CHOICES = tuple(receivables.AGING_BUCKET_LABELS.items())
AGING_ORDERINGS = (
    ("due_date", "Due date: oldest first"),
    ("-due_date", "Due date: newest first"),
    ("-outstanding", "Outstanding: high to low"),
    ("party", "Party name"),
)


def _build(company, params: ReportParams, *, payable: bool) -> ReportData:
    as_of_date = params.as_of_date or timezone.localdate()
    if payable:
        queryset = receivables.get_payable_queryset(company, as_of_date=as_of_date)
        date_field, number_field, total_field = "bill_date", "bill_number", "total_amount"
        reduction_field = "debited_amount"
    else:
        queryset = receivables.get_receivable_queryset(company, as_of_date=as_of_date)
        date_field, number_field, total_field = "invoice_date", "invoice_number", "grand_total"
        reduction_field = "credited_amount"

    if params.party:
        queryset = queryset.filter(party=params.party)
    if params.from_date:
        queryset = queryset.filter(**{f"{date_field}__gte": params.from_date})
    if params.to_date:
        queryset = queryset.filter(**{f"{date_field}__lte": params.to_date})
    if params.aging_bucket:
        queryset = queryset.filter(aging_bucket=params.aging_bucket)
    if params.search:
        queryset = queryset.filter(
            Q(**{f"{number_field}__icontains": params.search})
            | Q(party__name__icontains=params.search)
        )

    summarize = receivables.summarize_payables if payable else receivables.summarize_receivables
    summary = summarize(queryset, as_of_date=as_of_date)
    summary["total"] = summary.pop("total_payable" if payable else "total_receivable")
    summary["party_count"] = summary.pop(
        "suppliers_with_outstanding" if payable else "customers_with_outstanding"
    )

    orderings = {
        "due_date": ("due_date", "id"),
        "-due_date": ("-due_date", "-id"),
        "-outstanding": ("-outstanding", "due_date", "id"),
        "party": ("party__name", "due_date", "id"),
    }
    queryset = order_by_key(queryset, params.ordering or "due_date", orderings)

    def to_row(document) -> dict[str, Any]:
        bucket = receivables.get_aging_bucket(document.due_date, as_of_date)
        return {
            "id": document.id,
            "party_id": document.party_id,
            "party_name": document.party.name,
            "number": getattr(document, number_field),
            "date": getattr(document, date_field),
            "due_date": document.due_date,
            "total": getattr(document, total_field),
            "paid_amount": document.paid_amount,
            "note_amount": getattr(document, reduction_field),
            "outstanding": document.outstanding,
            "days_overdue": receivables.calculate_days_overdue(document.due_date, as_of_date),
            "aging_bucket": bucket,
            "aging_bucket_label": receivables.AGING_BUCKET_LABELS[bucket],
        }

    return ReportData(rows=queryset, summary=summary, to_row=to_row)


def build_sale_aging(company, params: ReportParams) -> ReportData:
    return _build(company, params, payable=False)


def build_purchase_aging(company, params: ReportParams) -> ReportData:
    return _build(company, params, payable=True)
