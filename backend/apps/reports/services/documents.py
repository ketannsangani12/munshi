"""
Sales Report and Purchase Report — the stored, already-calculated totals of
effective Sales Invoices / Purchase Bills (``apps.sales.services.
calculate_invoice_totals`` produced them; nothing is recalculated here).

The two are one implementation configured per side, since Purchase Bill
mirrors Sales Invoice field for field (``grand_total`` vs ``total_amount``,
``discount_amount`` vs ``invoice_discount``, and only bills store
``round_off``).

Credit Notes / Debit Notes are reported alongside, never netted into the
documents: Gross − Notes = Net, with each note counted once on its own
date. They follow the period, party and item filters (a status or search
filter describes invoices, not notes).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.contrib.postgres.aggregates import ArrayAgg
from django.db.models import (
    Count,
    Exists,
    ExpressionWrapper,
    F,
    OuterRef,
    Q,
    QuerySet,
    Subquery,
    Value,
)
from django.db.models.functions import Greatest
from django.utils import timezone

from ..definitions import ReportData
from ..params import ReportParams
from .common import (
    CREDIT_NOTE,
    DEBIT_NOTE,
    MONEY_FIELD,
    PURCHASE_BILL,
    SALES_INVOICE,
    ZERO,
    effective_queryset,
    in_date_range,
    money_sum,
    order_by_key,
)

DOCUMENT_STATUS_CHOICES = (
    ("UNPAID", "Unpaid"),
    ("PARTIALLY_PAID", "Partially Paid"),
    ("PAID", "Paid"),
    ("OVERDUE", "Overdue"),
)
DOCUMENT_ORDERINGS = (
    ("-date", "Newest first"),
    ("date", "Oldest first"),
    ("-amount", "Amount: high to low"),
    ("amount", "Amount: low to high"),
    ("party", "Party name"),
)


@dataclass(frozen=True)
class _Side:
    source: str
    note_source: str
    date_field: str
    number_field: str
    total_field: str
    discount_field: str
    reduction_field: str  # credited_amount / debited_amount
    line_parent: str  # the line model's FK to its document
    note_date_field: str
    note_line_parent: str

    def line_model(self):
        if self.source == SALES_INVOICE:
            from apps.sales.models import SalesInvoiceItem

            return SalesInvoiceItem
        from apps.purchases.models import PurchaseBillItem

        return PurchaseBillItem

    def note_line_model(self):
        if self.note_source == CREDIT_NOTE:
            from apps.credit_notes.models import CreditNoteItem

            return CreditNoteItem
        from apps.debit_notes.models import DebitNoteItem

        return DebitNoteItem

    def display_status(self, document) -> str:
        if self.source == SALES_INVOICE:
            from apps.sales.services import display_status
        else:
            from apps.purchases.services import display_status
        return display_status(document)


SALES = _Side(
    source=SALES_INVOICE,
    note_source=CREDIT_NOTE,
    date_field="invoice_date",
    number_field="invoice_number",
    total_field="grand_total",
    discount_field="discount_amount",
    reduction_field="credited_amount",
    line_parent="invoice",
    note_date_field="credit_note_date",
    note_line_parent="credit_note",
)
PURCHASES = _Side(
    source=PURCHASE_BILL,
    note_source=DEBIT_NOTE,
    date_field="bill_date",
    number_field="bill_number",
    total_field="total_amount",
    discount_field="invoice_discount",
    reduction_field="debited_amount",
    line_parent="purchase_bill",
    note_date_field="debit_note_date",
    note_line_parent="debit_note",
)


def _has_line(side: _Side, line_model, parent: str, condition: Q) -> Exists:
    """An ``Exists`` on the document's lines — filters by item without duplicating documents."""
    return Exists(line_model.objects.filter(condition, **{parent: OuterRef("pk")}))


def _filter_status(queryset: QuerySet, side: _Side, status: str) -> QuerySet:
    """
    The Sales Invoice / Purchase Bill list views' own status rule: OVERDUE
    is UNPAID/PARTIALLY_PAID with an unsettled balance past its due date,
    and those two statuses then exclude what's overdue.
    """
    today = timezone.localdate()
    queryset = queryset.annotate(
        report_effective_paid=ExpressionWrapper(
            F("paid_amount") + F(side.reduction_field), output_field=MONEY_FIELD
        )
    )
    overdue = Q(due_date__lt=today, report_effective_paid__lt=F(side.total_field))
    if status == "OVERDUE":
        return queryset.filter(overdue, status__in=["UNPAID", "PARTIALLY_PAID"])
    if status in ("UNPAID", "PARTIALLY_PAID"):
        return queryset.filter(status=status).exclude(overdue)
    return queryset.filter(status=status)


def _documents(side: _Side, company, params: ReportParams) -> QuerySet:
    queryset = in_date_range(
        effective_queryset(side.source, company).select_related("party"), side.date_field, params
    )
    line_model = side.line_model()
    if params.party:
        queryset = queryset.filter(party=params.party)
    if params.item:
        queryset = queryset.filter(
            _has_line(side, line_model, side.line_parent, Q(item=params.item))
        )
    if params.status:
        queryset = _filter_status(queryset, side, params.status)
    if params.search:
        term = params.search
        queryset = queryset.filter(
            Q(**{f"{side.number_field}__icontains": term})
            | Q(party__name__icontains=term)
            | _has_line(
                side,
                line_model,
                side.line_parent,
                Q(item_name__icontains=term) | Q(item_code__icontains=term),
            )
        )
    return queryset


def _notes_total(side: _Side, company, params: ReportParams) -> dict[str, Any]:
    queryset = in_date_range(
        effective_queryset(side.note_source, company), side.note_date_field, params
    )
    if params.party:
        queryset = queryset.filter(party=params.party)
    if params.item:
        queryset = queryset.filter(
            _has_line(side, side.note_line_model(), side.note_line_parent, Q(item=params.item))
        )
    return queryset.aggregate(count=Count("id"), total=money_sum("total_amount"))


def _payment_mode_labels() -> dict[str, str]:
    from apps.payments.models import PaymentIn

    return dict(PaymentIn.PaymentMode.choices)


def _settled_payment_modes(side: _Side) -> Subquery:
    """
    A document's Payment Type: the distinct modes of the effective payments
    allocated to it — RECEIVED Payment In for an invoice, PAID Payment Out
    for a bill (neither document has a mode of its own). One correlated
    subquery, so the page's query count doesn't grow with its rows.
    """
    from apps.payments.models import PaymentInAllocation, PaymentOutAllocation

    if side.source == SALES_INVOICE:
        model, document_fk, effective = PaymentInAllocation, "invoice", "RECEIVED"
    else:
        model, document_fk, effective = PaymentOutAllocation, "purchase_bill", "PAID"
    return Subquery(
        model.objects.filter(**{document_fk: OuterRef("pk")}, payment__status=effective)
        .order_by()
        .values(document_fk)
        .annotate(modes=ArrayAgg("payment__payment_mode", distinct=True))
        .values("modes")
    )


def _build(side: _Side, company, params: ReportParams) -> ReportData:
    queryset = _documents(side, company, params)
    aggregates = queryset.aggregate(
        document_count=Count("id"),
        subtotal=money_sum("subtotal"),
        discount_amount=money_sum(side.discount_field),
        taxable_amount=money_sum("taxable_amount"),
        cgst_amount=money_sum("cgst_amount"),
        sgst_amount=money_sum("sgst_amount"),
        igst_amount=money_sum("igst_amount"),
        tax_amount=money_sum("tax_amount"),
        **({"round_off": money_sum("round_off")} if side.source == PURCHASE_BILL else {}),
        gross_total=money_sum(side.total_field),
        received_amount=money_sum("paid_amount"),
        # Valid Credit/Debit Notes applied to the listed documents. With it,
        # Total = Received + Notes + Balance for every document, so the
        # headline card always adds up (a note reduces what's owed, but is
        # never a payment).
        notes_applied=money_sum(side.reduction_field),
        # Outstanding per document, never negative — the Receivables/Payables
        # formula (total − valid payments − valid notes).
        balance_amount=money_sum(
            Greatest(
                F(side.total_field) - F("paid_amount") - F(side.reduction_field),
                Value(ZERO),
                output_field=MONEY_FIELD,
            )
        ),
    )
    notes = _notes_total(side, company, params)
    summary = {
        **aggregates,
        "note_count": notes["count"],
        "note_total": notes["total"] or ZERO,
        "net_total": aggregates["gross_total"] - (notes["total"] or ZERO),
    }

    orderings = {
        "date": (side.date_field, "id"),
        "-date": (f"-{side.date_field}", "-id"),
        "amount": (side.total_field, "id"),
        "-amount": (f"-{side.total_field}", "-id"),
        "party": ("party__name", side.date_field, "id"),
    }
    queryset = order_by_key(queryset, params.ordering or "-date", orderings)
    queryset = queryset.annotate(report_payment_modes=_settled_payment_modes(side))
    mode_labels = _payment_mode_labels()

    def to_row(document) -> dict[str, Any]:
        status = side.display_status(document)
        row = {
            "id": document.id,
            "date": getattr(document, side.date_field),
            "number": getattr(document, side.number_field),
            "party_id": document.party_id,
            "party_name": document.party.name,
            "subtotal": document.subtotal,
            "discount_amount": getattr(document, side.discount_field),
            "taxable_amount": document.taxable_amount,
            "cgst_amount": document.cgst_amount,
            "sgst_amount": document.sgst_amount,
            "igst_amount": document.igst_amount,
            "tax_amount": document.tax_amount,
            "total": getattr(document, side.total_field),
            "status": status,
            "status_label": type(document).Status(status).label,
        }
        if side.source == PURCHASE_BILL:
            row["round_off"] = document.round_off
        row["transaction"] = "Sale" if side.source == SALES_INVOICE else "Purchase"
        # The document's own outstanding: total − payments − notes, never negative.
        row["balance"] = document.balance_amount
        row["due_date"] = document.due_date
        modes = document.report_payment_modes or []
        row["payment_type"] = ", ".join(mode_labels[mode] for mode in sorted(modes))
        return row

    return ReportData(rows=queryset, summary=summary, to_row=to_row)


def build_sales_report(company, params: ReportParams) -> ReportData:
    return _build(SALES, company, params)


def build_purchase_report(company, params: ReportParams) -> ReportData:
    return _build(PURCHASES, company, params)
