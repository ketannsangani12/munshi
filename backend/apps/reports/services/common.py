"""
Building blocks shared by the report services.

``effective_queryset`` is the one definition, for every report, of which
source documents count: the same rules the source modules apply themselves
(finalized invoices/bills/notes — anything but DRAFT/CANCELLED; payments
only once RECEIVED/PAID; expenses only once RECORDED). Drafts and cancelled
records never contribute to a report total.

Model imports are local throughout: ``apps.reports`` sits on top of every
other app, and importing their models at module load would couple app
loading order to this package.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db.models import DecimalField, QuerySet, Sum
from django.db.models.functions import Coalesce

from ..params import ReportParams

ZERO = Decimal("0.00")
MONEY_FIELD = DecimalField(max_digits=14, decimal_places=2)

SALES_INVOICE = "SALES_INVOICE"
PURCHASE_BILL = "PURCHASE_BILL"
PAYMENT_IN = "PAYMENT_IN"
PAYMENT_OUT = "PAYMENT_OUT"
EXPENSE = "EXPENSE"
CREDIT_NOTE = "CREDIT_NOTE"
DEBIT_NOTE = "DEBIT_NOTE"

TRANSACTION_TYPE_CHOICES = (
    (SALES_INVOICE, "Sales Invoice"),
    (PURCHASE_BILL, "Purchase Bill"),
    (PAYMENT_IN, "Payment In"),
    (PAYMENT_OUT, "Payment Out"),
    (EXPENSE, "Expense"),
    (CREDIT_NOTE, "Credit Note"),
    (DEBIT_NOTE, "Debit Note"),
)
TRANSACTION_TYPE_LABELS = dict(TRANSACTION_TYPE_CHOICES)


def _source_model(source: str):
    from apps.credit_notes.models import CreditNote
    from apps.debit_notes.models import DebitNote
    from apps.expenses.models import Expense
    from apps.payments.models import PaymentIn, PaymentOut
    from apps.purchases.models import PurchaseBill
    from apps.sales.models import SalesInvoice

    return {
        SALES_INVOICE: SalesInvoice,
        PURCHASE_BILL: PurchaseBill,
        PAYMENT_IN: PaymentIn,
        PAYMENT_OUT: PaymentOut,
        EXPENSE: Expense,
        CREDIT_NOTE: CreditNote,
        DEBIT_NOTE: DebitNote,
    }[source]


def effective_queryset(source: str, company) -> QuerySet:
    """Every document of ``source`` that counts toward a report, for ``company`` only."""
    model = _source_model(source)
    queryset = model.objects.filter(company=company)
    effective_status = {PAYMENT_IN: "RECEIVED", PAYMENT_OUT: "PAID", EXPENSE: "RECORDED"}.get(
        source
    )
    if effective_status is not None:
        return queryset.filter(status=model.Status(effective_status))
    return queryset.exclude(status__in=[model.Status.DRAFT, model.Status.CANCELLED])


def status_label(source: str, code: str) -> str:
    return _source_model(source).Status(code).label


def in_date_range(queryset: QuerySet, date_field: str, params: ReportParams) -> QuerySet:
    if params.from_date:
        queryset = queryset.filter(**{f"{date_field}__gte": params.from_date})
    if params.to_date:
        queryset = queryset.filter(**{f"{date_field}__lte": params.to_date})
    return queryset


def money_sum(expression: Any) -> Coalesce:
    return Coalesce(Sum(expression), ZERO, output_field=MONEY_FIELD)


def order_by_key(queryset: QuerySet, key: str, mapping: dict[str, tuple[str, ...]]) -> QuerySet:
    """Apply a public ordering key; every mapping ends in a unique field so ties are deterministic."""
    return queryset.order_by(*mapping[key])
