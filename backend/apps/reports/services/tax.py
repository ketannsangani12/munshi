"""
GST / Tax Summary — the tax already stored on effective Sales Invoices,
Credit Notes, Purchase Bills, Debit Notes and Expenses, by source and by
GST rate.

Per-rate figures come from ``apps.sales.services.allocate_document_tax`` —
the exact step ``calculate_invoice_totals`` used to produce each document's
stored CGST/SGST/IGST (the document-level discount spread across lines by
taxable share). Summed across a document's rates they reproduce its stored
tax to the paisa. Per-line discount shares are rounded, so the rate split
of *taxable* value can differ from the stored header by a paisa; that
residue is assigned to the document's largest line so taxable totals also
reconcile exactly. Documents in NO_TAX mode carry no tax at any line rate
and are reported at 0%.

Expenses have a single rate each and are grouped in the database.

Sources are reported side by side; no net GST liability is computed — that
needs an input-credit treatment this app doesn't model yet.
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any

from django.db.models import Count

from ..definitions import MONEY, TEXT, Column, ReportData, Section
from ..params import ReportParams
from .common import (
    CREDIT_NOTE,
    DEBIT_NOTE,
    EXPENSE,
    PURCHASE_BILL,
    SALES_INVOICE,
    ZERO,
    effective_queryset,
    in_date_range,
    money_sum,
)

TAX_SOURCE_CHOICES = (
    (SALES_INVOICE, "Sales"),
    (CREDIT_NOTE, "Credit Notes"),
    (PURCHASE_BILL, "Purchase"),
    (DEBIT_NOTE, "Debit Notes"),
    (EXPENSE, "Expenses"),
)
_SOURCE_LABELS = dict(TAX_SOURCE_CHOICES)
_MONEY_KEYS = ("taxable_amount", "cgst_amount", "sgst_amount", "igst_amount", "tax_amount")

# source: (date field, document discount field, line model path, line FK name)
_LINED_SOURCES = {
    SALES_INVOICE: ("invoice_date", "discount_amount", "sales.SalesInvoiceItem", "invoice"),
    PURCHASE_BILL: ("bill_date", "invoice_discount", "purchases.PurchaseBillItem", "purchase_bill"),
    CREDIT_NOTE: (
        "credit_note_date",
        "invoice_discount",
        "credit_notes.CreditNoteItem",
        "credit_note",
    ),
    DEBIT_NOTE: ("debit_note_date", "invoice_discount", "debit_notes.DebitNoteItem", "debit_note"),
}

BY_SOURCE_COLUMNS = [
    Column("transaction_type_label", "Source", TEXT),
    Column("taxable_amount", "Taxable Amount", MONEY),
    Column("cgst_amount", "CGST", MONEY),
    Column("sgst_amount", "SGST", MONEY),
    Column("igst_amount", "IGST", MONEY),
    Column("tax_amount", "Total Tax", MONEY),
]


def _empty_bucket() -> dict[str, Any]:
    return {key: ZERO for key in _MONEY_KEYS} | {"documents": set()}


def _documents(source: str, company, params: ReportParams):
    date_field = _LINED_SOURCES[source][0] if source in _LINED_SOURCES else "expense_date"
    queryset = in_date_range(effective_queryset(source, company), date_field, params)
    if params.party:
        queryset = queryset.filter(party=params.party)
    return queryset


def _lined_buckets(source: str, company, params: ReportParams) -> dict[Decimal, dict[str, Any]]:
    from django.apps import apps as django_apps

    from apps.sales.services import allocate_document_tax

    _date_field, discount_field, line_model_path, parent = _LINED_SOURCES[source]
    documents = {
        document["id"]: document
        for document in _documents(source, company, params)
        .order_by()
        .values("id", "subtotal", "taxable_amount", "tax_mode", discount_field)
    }
    lines_by_document: dict[int, list[dict[str, Any]]] = defaultdict(list)
    line_model = django_apps.get_model(line_model_path)
    for line in (
        line_model.objects.filter(**{f"{parent}_id__in": list(documents)})
        .order_by(f"{parent}_id", "sort_order", "id")
        .values(f"{parent}_id", "taxable_amount", "gst_rate")
    ):
        lines_by_document[line[f"{parent}_id"]].append(line)

    buckets: dict[Decimal, dict[str, Any]] = defaultdict(_empty_bucket)
    for document_id, lines in lines_by_document.items():
        document = documents[document_id]
        shares = allocate_document_tax(
            lines,
            subtotal=document["subtotal"],
            invoice_discount_amount=document[discount_field],
            tax_mode=document["tax_mode"],
        )
        residue = document["taxable_amount"] - sum(
            (share["taxable_amount"] for share in shares), ZERO
        )
        if residue:
            max(shares, key=lambda share: share["taxable_amount"])["taxable_amount"] += residue
        for share in shares:
            rate = Decimal("0") if document["tax_mode"] == "NO_TAX" else share["gst_rate"]
            bucket = buckets[rate.normalize()]
            for key in ("taxable_amount", "cgst_amount", "sgst_amount", "igst_amount"):
                bucket[key] += share[key]
            bucket["tax_amount"] += (
                share["cgst_amount"] + share["sgst_amount"] + share["igst_amount"]
            )
            bucket["documents"].add(document_id)
    return buckets


def _expense_buckets(company, params: ReportParams) -> dict[Decimal, dict[str, Any]]:
    buckets: dict[Decimal, dict[str, Any]] = {}
    for entry in (
        _documents(EXPENSE, company, params)
        .order_by()
        .values("gst_rate")
        .annotate(
            document_count=Count("id"),
            **{key: money_sum(key) for key in _MONEY_KEYS},
        )
    ):
        buckets[entry["gst_rate"].normalize()] = {
            **{key: entry[key] for key in _MONEY_KEYS},
            "document_count": entry["document_count"],
        }
    return buckets


def build_tax_report(company, params: ReportParams) -> ReportData:
    sources = (
        [params.transaction_type] if params.transaction_type else [s for s, _ in TAX_SOURCE_CHOICES]
    )

    rows: list[dict[str, Any]] = []
    for source, label in TAX_SOURCE_CHOICES:
        if source not in sources:
            continue
        buckets = (
            _expense_buckets(company, params)
            if source == EXPENSE
            else _lined_buckets(source, company, params)
        )
        for rate in sorted(buckets):
            if params.gst_rate is not None and rate != params.gst_rate:
                continue
            bucket = buckets[rate]
            rows.append(
                {
                    "transaction_type": source,
                    "transaction_type_label": label,
                    "gst_rate": rate,
                    "document_count": bucket.get(
                        "document_count", len(bucket.get("documents", ()))
                    ),
                    **{key: bucket[key] for key in _MONEY_KEYS},
                }
            )

    by_source = []
    for source, label in TAX_SOURCE_CHOICES:
        if source not in sources:
            continue
        source_rows = [row for row in rows if row["transaction_type"] == source]
        by_source.append(
            {
                "transaction_type": source,
                "transaction_type_label": label,
                **{key: sum((row[key] for row in source_rows), ZERO) for key in _MONEY_KEYS},
            }
        )

    totals = {entry["transaction_type"]: entry for entry in by_source}
    summary = {
        f"{source.lower()}_tax": totals[source]["tax_amount"] if source in totals else ZERO
        for source, _label in TAX_SOURCE_CHOICES
    }
    summary["row_count"] = len(rows)
    return ReportData(
        rows=rows,
        summary=summary,
        sections=[Section("by_source", "Tax by Source", BY_SOURCE_COLUMNS, by_source)],
    )
