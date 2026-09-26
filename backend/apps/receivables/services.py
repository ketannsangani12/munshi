"""
Receivable/Payable: an outstanding-balance + aging view derived entirely
from existing Sales Invoice / Purchase Bill / Payment In / Payment Out /
Credit Note / Debit Note data — never a second source of truth. See
docs/RECEIVABLE_PAYABLE_MODULE.md.

Reuses this codebase's own existing "open document" query idiom exactly —
``exclude(status__in=[DRAFT, CANCELLED])`` plus an ``effective_paid``
annotation compared against the document total — already established in
``apps.sales.views.SalesInvoiceOutstandingView`` and
``apps.purchases.views.PurchaseBillListCreateView``'s own OVERDUE filter
branch, rather than inventing a different outstanding formula here.

Aging buckets are computed two ways, deliberately kept independent so
neither can silently drift from the other:

- Per-row (``get_receivable_rows``/``get_payable_rows``): a ``Case/When``
  SQL annotation comparing ``due_date`` against threshold dates computed
  once from ``as_of_date`` in Python — a plain annotated column, safe to
  both ``.filter()`` on and select directly.
- Summary totals (``get_receivable_summary``/``get_payable_summary``):
  independent ``Sum(..., filter=Q(due_date__...))`` aggregates per bucket,
  using ``due_date`` comparisons directly (never referencing the
  ``aging_bucket`` annotation from an aggregate's own ``filter=``, which
  Django does not reliably support). ``overdue``/``total_*`` are then
  *added up from the bucket sums in Python*, not computed as a separate
  parallel aggregate — so spec §36's reconciliation identities
  (Total = Not Due + Due Today + Overdue; Overdue = sum of its 5 buckets)
  hold by construction, not by coincidence.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import (
    Case,
    CharField,
    Count,
    DecimalField,
    ExpressionWrapper,
    F,
    Max,
    Min,
    Q,
    QuerySet,
    Sum,
    Value,
    When,
)
from django.db.models.functions import Coalesce

from apps.companies.models import Company

ZERO = Decimal("0.00")
MONEY_FIELD = DecimalField(max_digits=12, decimal_places=2)


class AgingBucket:
    NOT_DUE = "NOT_DUE"
    DUE_TODAY = "DUE_TODAY"
    OVERDUE_1_30 = "OVERDUE_1_30"
    OVERDUE_31_60 = "OVERDUE_31_60"
    OVERDUE_61_90 = "OVERDUE_61_90"
    OVERDUE_91_180 = "OVERDUE_91_180"
    OVERDUE_180_PLUS = "OVERDUE_180_PLUS"


AGING_BUCKET_LABELS = {
    AgingBucket.NOT_DUE: "Not Due",
    AgingBucket.DUE_TODAY: "Due Today",
    AgingBucket.OVERDUE_1_30: "1-30 Days Overdue",
    AgingBucket.OVERDUE_31_60: "31-60 Days Overdue",
    AgingBucket.OVERDUE_61_90: "61-90 Days Overdue",
    AgingBucket.OVERDUE_91_180: "91-180 Days Overdue",
    AgingBucket.OVERDUE_180_PLUS: "180+ Days Overdue",
}

DUE_STATUS_BUCKETS = {
    "NOT_DUE": [AgingBucket.NOT_DUE],
    "DUE_TODAY": [AgingBucket.DUE_TODAY],
    "OVERDUE": [
        AgingBucket.OVERDUE_1_30,
        AgingBucket.OVERDUE_31_60,
        AgingBucket.OVERDUE_61_90,
        AgingBucket.OVERDUE_91_180,
        AgingBucket.OVERDUE_180_PLUS,
    ],
}


@dataclass(frozen=True)
class _BucketThresholds:
    due_today: date
    b1_30_start: date
    b31_60_start: date
    b61_90_start: date
    b91_180_start: date


def _thresholds(as_of_date: date) -> _BucketThresholds:
    return _BucketThresholds(
        due_today=as_of_date,
        b1_30_start=as_of_date - timedelta(days=30),
        b31_60_start=as_of_date - timedelta(days=60),
        b61_90_start=as_of_date - timedelta(days=90),
        b91_180_start=as_of_date - timedelta(days=180),
    )


def calculate_days_overdue(due_date: date, as_of_date: date) -> int:
    """Spec §28: 0 for not-due/due-today, otherwise the positive day count."""
    days = (as_of_date - due_date).days
    return days if days > 0 else 0


def get_aging_bucket(due_date: date, as_of_date: date) -> str:
    """The single row-level classification rule (spec §10/§11), in Python — used by serializers."""
    days = (as_of_date - due_date).days
    if days < 0:
        return AgingBucket.NOT_DUE
    if days == 0:
        return AgingBucket.DUE_TODAY
    if days <= 30:
        return AgingBucket.OVERDUE_1_30
    if days <= 60:
        return AgingBucket.OVERDUE_31_60
    if days <= 90:
        return AgingBucket.OVERDUE_61_90
    if days <= 180:
        return AgingBucket.OVERDUE_91_180
    return AgingBucket.OVERDUE_180_PLUS


def _aging_bucket_case(as_of_date: date) -> Case:
    """The same classification as ``get_aging_bucket``, as a SQL CASE/WHEN annotation."""
    t = _thresholds(as_of_date)
    return Case(
        When(due_date__gt=t.due_today, then=Value(AgingBucket.NOT_DUE)),
        When(due_date=t.due_today, then=Value(AgingBucket.DUE_TODAY)),
        When(due_date__gte=t.b1_30_start, then=Value(AgingBucket.OVERDUE_1_30)),
        When(due_date__gte=t.b31_60_start, then=Value(AgingBucket.OVERDUE_31_60)),
        When(due_date__gte=t.b61_90_start, then=Value(AgingBucket.OVERDUE_61_90)),
        When(due_date__gte=t.b91_180_start, then=Value(AgingBucket.OVERDUE_91_180)),
        default=Value(AgingBucket.OVERDUE_180_PLUS),
        output_field=CharField(),
    )


def _bucket_sum_filters(as_of_date: date) -> dict[str, Q]:
    """One ``Q()`` per bucket, expressed directly against ``due_date`` — see module docstring for why."""
    t = _thresholds(as_of_date)
    return {
        AgingBucket.NOT_DUE: Q(due_date__gt=t.due_today),
        AgingBucket.DUE_TODAY: Q(due_date=t.due_today),
        AgingBucket.OVERDUE_1_30: Q(due_date__gte=t.b1_30_start, due_date__lt=t.due_today),
        AgingBucket.OVERDUE_31_60: Q(due_date__gte=t.b31_60_start, due_date__lt=t.b1_30_start),
        AgingBucket.OVERDUE_61_90: Q(due_date__gte=t.b61_90_start, due_date__lt=t.b31_60_start),
        AgingBucket.OVERDUE_91_180: Q(due_date__gte=t.b91_180_start, due_date__lt=t.b61_90_start),
        AgingBucket.OVERDUE_180_PLUS: Q(due_date__lt=t.b91_180_start),
    }


# ---------------------------------------------------------------------------
# Receivable (customer side — Sales Invoice / Payment In / Credit Note)
# ---------------------------------------------------------------------------


def get_receivable_queryset(company: Company, *, as_of_date: date) -> QuerySet:
    """
    Every open (non-draft, non-cancelled, not-yet-fully-settled) Sales
    Invoice for ``company``, annotated with ``outstanding`` and
    ``aging_bucket`` (relative to ``as_of_date``) — never company- or
    party-unscoped.
    """
    from apps.sales.models import SalesInvoice
    from apps.sales.services import OVERDUE_ELIGIBLE_STATUSES

    outstanding_expr = ExpressionWrapper(
        F("grand_total") - F("paid_amount") - F("credited_amount"), output_field=MONEY_FIELD
    )
    return (
        SalesInvoice.objects.filter(company=company, status__in=OVERDUE_ELIGIBLE_STATUSES)
        .select_related("party")
        .annotate(
            effective_paid=ExpressionWrapper(
                F("paid_amount") + F("credited_amount"), output_field=MONEY_FIELD
            )
        )
        .filter(effective_paid__lt=F("grand_total"))
        .annotate(outstanding=outstanding_expr, aging_bucket=_aging_bucket_case(as_of_date))
    )


def get_receivable_summary(
    company: Company,
    *,
    as_of_date: date,
    party_id: int | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
) -> dict:
    """Spec §6/§21/§36 — company-wide, or scoped to one customer via ``party_id``."""
    queryset = get_receivable_queryset(company, as_of_date=as_of_date)
    if party_id is not None:
        queryset = queryset.filter(party_id=party_id)
    if from_date is not None:
        queryset = queryset.filter(invoice_date__gte=from_date)
    if to_date is not None:
        queryset = queryset.filter(invoice_date__lte=to_date)

    filters = _bucket_sum_filters(as_of_date)
    aggregates = queryset.aggregate(
        not_due=Coalesce(Sum("outstanding", filter=filters[AgingBucket.NOT_DUE]), ZERO),
        due_today=Coalesce(Sum("outstanding", filter=filters[AgingBucket.DUE_TODAY]), ZERO),
        overdue_1_30=Coalesce(Sum("outstanding", filter=filters[AgingBucket.OVERDUE_1_30]), ZERO),
        overdue_31_60=Coalesce(Sum("outstanding", filter=filters[AgingBucket.OVERDUE_31_60]), ZERO),
        overdue_61_90=Coalesce(Sum("outstanding", filter=filters[AgingBucket.OVERDUE_61_90]), ZERO),
        overdue_91_180=Coalesce(Sum("outstanding", filter=filters[AgingBucket.OVERDUE_91_180]), ZERO),
        overdue_180_plus=Coalesce(
            Sum("outstanding", filter=filters[AgingBucket.OVERDUE_180_PLUS]), ZERO
        ),
        customers_with_outstanding=Count("party_id", distinct=True),
    )
    overdue = (
        aggregates["overdue_1_30"]
        + aggregates["overdue_31_60"]
        + aggregates["overdue_61_90"]
        + aggregates["overdue_91_180"]
        + aggregates["overdue_180_plus"]
    )
    total_receivable = aggregates["not_due"] + aggregates["due_today"] + overdue
    return {
        "as_of_date": as_of_date,
        "total_receivable": total_receivable,
        "not_due": aggregates["not_due"],
        "due_today": aggregates["due_today"],
        "overdue": overdue,
        "overdue_1_30": aggregates["overdue_1_30"],
        "overdue_31_60": aggregates["overdue_31_60"],
        "overdue_61_90": aggregates["overdue_61_90"],
        "overdue_91_180": aggregates["overdue_91_180"],
        "overdue_180_plus": aggregates["overdue_180_plus"],
        "customers_with_outstanding": aggregates["customers_with_outstanding"],
    }


def get_receivable_customers(
    company: Company, *, as_of_date: date, search: str = ""
) -> list[dict]:
    """
    Spec §13 — one row per customer with any open Sales Invoice: total
    outstanding, the three coarse buckets, oldest due date, and last
    (RECEIVED) Payment In date. Two queries total (never N+1): the grouped
    invoice aggregate, then one batched lookup of each customer's most
    recent payment.
    """
    from apps.payments.models import PaymentIn

    queryset = get_receivable_queryset(company, as_of_date=as_of_date)
    if search:
        queryset = queryset.filter(
            Q(party__name__icontains=search) | Q(invoice_number__icontains=search)
        )

    filters = _bucket_sum_filters(as_of_date)
    rows = list(
        queryset.values("party_id")
        .annotate(
            customer_name=F("party__name"),
            total_outstanding=Sum("outstanding"),
            not_due=Coalesce(Sum("outstanding", filter=filters[AgingBucket.NOT_DUE]), ZERO),
            due_today=Coalesce(Sum("outstanding", filter=filters[AgingBucket.DUE_TODAY]), ZERO),
            overdue=Coalesce(
                Sum("outstanding", filter=Q(due_date__lt=as_of_date)), ZERO
            ),
            oldest_due_date=Min("due_date"),
            invoice_count=Count("id"),
        )
        .order_by("-total_outstanding")
    )

    party_ids = [row["party_id"] for row in rows]
    last_payments = dict(
        PaymentIn.objects.filter(
            company=company, status=PaymentIn.Status.RECEIVED, party_id__in=party_ids
        )
        .values("party_id")
        .annotate(last_payment=Max("payment_date"))
        .values_list("party_id", "last_payment")
    )
    for row in rows:
        row["last_payment_date"] = last_payments.get(row["party_id"])
    return rows


# ---------------------------------------------------------------------------
# Payable (supplier side — Purchase Bill / Payment Out / Debit Note)
# ---------------------------------------------------------------------------


def get_payable_queryset(company: Company, *, as_of_date: date) -> QuerySet:
    """The Purchase Bill mirror of ``get_receivable_queryset`` — see that function's docstring."""
    from apps.purchases.models import PurchaseBill
    from apps.purchases.services import OVERDUE_ELIGIBLE_STATUSES

    outstanding_expr = ExpressionWrapper(
        F("total_amount") - F("paid_amount") - F("debited_amount"), output_field=MONEY_FIELD
    )
    return (
        PurchaseBill.objects.filter(company=company, status__in=OVERDUE_ELIGIBLE_STATUSES)
        .select_related("party")
        .annotate(
            effective_paid=ExpressionWrapper(
                F("paid_amount") + F("debited_amount"), output_field=MONEY_FIELD
            )
        )
        .filter(effective_paid__lt=F("total_amount"))
        .annotate(outstanding=outstanding_expr, aging_bucket=_aging_bucket_case(as_of_date))
    )


def get_payable_summary(
    company: Company,
    *,
    as_of_date: date,
    party_id: int | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
) -> dict:
    """Spec §7/§21/§36 — company-wide, or scoped to one supplier via ``party_id``."""
    queryset = get_payable_queryset(company, as_of_date=as_of_date)
    if party_id is not None:
        queryset = queryset.filter(party_id=party_id)
    if from_date is not None:
        queryset = queryset.filter(bill_date__gte=from_date)
    if to_date is not None:
        queryset = queryset.filter(bill_date__lte=to_date)

    filters = _bucket_sum_filters(as_of_date)
    aggregates = queryset.aggregate(
        not_due=Coalesce(Sum("outstanding", filter=filters[AgingBucket.NOT_DUE]), ZERO),
        due_today=Coalesce(Sum("outstanding", filter=filters[AgingBucket.DUE_TODAY]), ZERO),
        overdue_1_30=Coalesce(Sum("outstanding", filter=filters[AgingBucket.OVERDUE_1_30]), ZERO),
        overdue_31_60=Coalesce(Sum("outstanding", filter=filters[AgingBucket.OVERDUE_31_60]), ZERO),
        overdue_61_90=Coalesce(Sum("outstanding", filter=filters[AgingBucket.OVERDUE_61_90]), ZERO),
        overdue_91_180=Coalesce(Sum("outstanding", filter=filters[AgingBucket.OVERDUE_91_180]), ZERO),
        overdue_180_plus=Coalesce(
            Sum("outstanding", filter=filters[AgingBucket.OVERDUE_180_PLUS]), ZERO
        ),
        suppliers_with_outstanding=Count("party_id", distinct=True),
    )
    overdue = (
        aggregates["overdue_1_30"]
        + aggregates["overdue_31_60"]
        + aggregates["overdue_61_90"]
        + aggregates["overdue_91_180"]
        + aggregates["overdue_180_plus"]
    )
    total_payable = aggregates["not_due"] + aggregates["due_today"] + overdue
    return {
        "as_of_date": as_of_date,
        "total_payable": total_payable,
        "not_due": aggregates["not_due"],
        "due_today": aggregates["due_today"],
        "overdue": overdue,
        "overdue_1_30": aggregates["overdue_1_30"],
        "overdue_31_60": aggregates["overdue_31_60"],
        "overdue_61_90": aggregates["overdue_61_90"],
        "overdue_91_180": aggregates["overdue_91_180"],
        "overdue_180_plus": aggregates["overdue_180_plus"],
        "suppliers_with_outstanding": aggregates["suppliers_with_outstanding"],
    }


def get_payable_suppliers(company: Company, *, as_of_date: date, search: str = "") -> list[dict]:
    """The supplier mirror of ``get_receivable_customers`` — see that function's docstring."""
    from apps.payments.models import PaymentOut

    queryset = get_payable_queryset(company, as_of_date=as_of_date)
    if search:
        queryset = queryset.filter(
            Q(party__name__icontains=search) | Q(bill_number__icontains=search)
        )

    filters = _bucket_sum_filters(as_of_date)
    rows = list(
        queryset.values("party_id")
        .annotate(
            supplier_name=F("party__name"),
            total_outstanding=Sum("outstanding"),
            not_due=Coalesce(Sum("outstanding", filter=filters[AgingBucket.NOT_DUE]), ZERO),
            due_today=Coalesce(Sum("outstanding", filter=filters[AgingBucket.DUE_TODAY]), ZERO),
            overdue=Coalesce(
                Sum("outstanding", filter=Q(due_date__lt=as_of_date)), ZERO
            ),
            oldest_due_date=Min("due_date"),
            bill_count=Count("id"),
        )
        .order_by("-total_outstanding")
    )

    party_ids = [row["party_id"] for row in rows]
    last_payments = dict(
        PaymentOut.objects.filter(
            company=company, status=PaymentOut.Status.PAID, party_id__in=party_ids
        )
        .values("party_id")
        .annotate(last_payment=Max("payment_date"))
        .values_list("party_id", "last_payment")
    )
    for row in rows:
        row["last_payment_date"] = last_payments.get(row["party_id"])
    return rows
