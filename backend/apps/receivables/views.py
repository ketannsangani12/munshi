"""
Receivable/Payable views — all read-only (spec §50): no create/update/
delete anywhere in this module. Every view is company-scoped from the
authenticated user (never a client-supplied company id) via each
service function's own ``company=`` argument.
"""

from datetime import date

from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import generics, permissions
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.pagination import StandardPageNumberPagination
from apps.common.permissions import HasCompany

from . import services
from .serializers import (
    PayableBillSerializer,
    PayableSummarySerializer,
    PayableSupplierSerializer,
    ReceivableCustomerSerializer,
    ReceivableInvoiceSerializer,
    ReceivableSummarySerializer,
)


def _parse_int(raw: str | None) -> int | None:
    if raw is None or not raw.isdigit():
        return None
    return int(raw)


def _parse_as_of_date(raw: str | None) -> date:
    """Defaults to today (spec §9) — backend logic must never silently assume today otherwise."""
    if not raw:
        return timezone.localdate()
    parsed = parse_date(raw)
    if parsed is None:
        raise ValidationError({"as_of_date": ["Enter a valid date (YYYY-MM-DD)."]})
    return parsed


def _parse_optional_date(raw: str | None, field_name: str) -> date | None:
    if not raw:
        return None
    parsed = parse_date(raw)
    if parsed is None:
        raise ValidationError({field_name: ["Enter a valid date (YYYY-MM-DD)."]})
    return parsed


# ---------------------------------------------------------------------------
# Receivable
# ---------------------------------------------------------------------------


class ReceivableListView(generics.GenericAPIView):
    """
    GET /api/receivables/ -> paginated, open (non-draft/non-cancelled,
    not-yet-fully-settled) Sales Invoices, each with its outstanding
    balance and aging classification relative to ``as_of_date`` (spec §15).
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    serializer_class = ReceivableInvoiceSerializer
    pagination_class = StandardPageNumberPagination

    def get(self, request: Request) -> Response:
        params = request.query_params
        as_of_date = _parse_as_of_date(params.get("as_of_date"))

        queryset = services.get_receivable_queryset(request.user.company, as_of_date=as_of_date)

        party_id = _parse_int(params.get("customer") or params.get("party"))
        if party_id is not None:
            queryset = queryset.filter(party_id=party_id)

        aging_bucket = params.get("aging_bucket", "").upper()
        if aging_bucket:
            queryset = queryset.filter(aging_bucket=aging_bucket)

        due_status = params.get("due_status", "").upper()
        if due_status and due_status != "ALL":
            buckets = services.DUE_STATUS_BUCKETS.get(due_status)
            if buckets is None:
                raise ValidationError({"due_status": ["Must be one of ALL, NOT_DUE, DUE_TODAY, OVERDUE."]})
            queryset = queryset.filter(aging_bucket__in=buckets)

        from_date = _parse_optional_date(params.get("from_date"), "from_date")
        if from_date is not None:
            queryset = queryset.filter(invoice_date__gte=from_date)

        to_date = _parse_optional_date(params.get("to_date"), "to_date")
        if to_date is not None:
            queryset = queryset.filter(invoice_date__lte=to_date)

        search = params.get("search", "").strip()
        if search:
            queryset = queryset.filter(
                Q(invoice_number__icontains=search) | Q(party__name__icontains=search)
            )

        ordering = params.get("ordering") or "due_date"
        allowed_ordering = {
            "due_date",
            "-due_date",
            "invoice_date",
            "-invoice_date",
            "outstanding",
            "-outstanding",
        }
        if ordering not in allowed_ordering:
            ordering = "due_date"
        queryset = queryset.order_by(ordering, "id")

        page = self.paginate_queryset(queryset)
        serializer = self.get_serializer(
            page, many=True, context={**self.get_serializer_context(), "as_of_date": as_of_date}
        )
        return self.get_paginated_response(serializer.data)


class ReceivableSummaryView(APIView):
    """GET /api/receivables/summary/ -> spec §6/§21, optionally scoped to one customer via ?customer=."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get(self, request: Request) -> Response:
        params = request.query_params
        as_of_date = _parse_as_of_date(params.get("as_of_date"))
        party_id = _parse_int(params.get("customer") or params.get("party"))
        from_date = _parse_optional_date(params.get("from_date"), "from_date")
        to_date = _parse_optional_date(params.get("to_date"), "to_date")

        summary = services.get_receivable_summary(
            request.user.company,
            as_of_date=as_of_date,
            party_id=party_id,
            from_date=from_date,
            to_date=to_date,
        )
        return Response(ReceivableSummarySerializer(summary).data)


class ReceivableCustomerListView(generics.GenericAPIView):
    """GET /api/receivables/customers/ -> customer-wise outstanding list (spec §13)."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    serializer_class = ReceivableCustomerSerializer
    pagination_class = StandardPageNumberPagination

    def get(self, request: Request) -> Response:
        params = request.query_params
        as_of_date = _parse_as_of_date(params.get("as_of_date"))
        search = params.get("search", "").strip()

        rows = services.get_receivable_customers(
            request.user.company, as_of_date=as_of_date, search=search
        )
        page = self.paginate_queryset(rows)
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)


# ---------------------------------------------------------------------------
# Payable
# ---------------------------------------------------------------------------


class PayableListView(generics.GenericAPIView):
    """The Purchase Bill mirror of ``ReceivableListView`` (spec §16)."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    serializer_class = PayableBillSerializer
    pagination_class = StandardPageNumberPagination

    def get(self, request: Request) -> Response:
        params = request.query_params
        as_of_date = _parse_as_of_date(params.get("as_of_date"))

        queryset = services.get_payable_queryset(request.user.company, as_of_date=as_of_date)

        party_id = _parse_int(params.get("supplier") or params.get("party"))
        if party_id is not None:
            queryset = queryset.filter(party_id=party_id)

        aging_bucket = params.get("aging_bucket", "").upper()
        if aging_bucket:
            queryset = queryset.filter(aging_bucket=aging_bucket)

        due_status = params.get("due_status", "").upper()
        if due_status and due_status != "ALL":
            buckets = services.DUE_STATUS_BUCKETS.get(due_status)
            if buckets is None:
                raise ValidationError({"due_status": ["Must be one of ALL, NOT_DUE, DUE_TODAY, OVERDUE."]})
            queryset = queryset.filter(aging_bucket__in=buckets)

        from_date = _parse_optional_date(params.get("from_date"), "from_date")
        if from_date is not None:
            queryset = queryset.filter(bill_date__gte=from_date)

        to_date = _parse_optional_date(params.get("to_date"), "to_date")
        if to_date is not None:
            queryset = queryset.filter(bill_date__lte=to_date)

        search = params.get("search", "").strip()
        if search:
            queryset = queryset.filter(
                Q(bill_number__icontains=search) | Q(party__name__icontains=search)
            )

        ordering = params.get("ordering") or "due_date"
        allowed_ordering = {
            "due_date",
            "-due_date",
            "bill_date",
            "-bill_date",
            "outstanding",
            "-outstanding",
        }
        if ordering not in allowed_ordering:
            ordering = "due_date"
        queryset = queryset.order_by(ordering, "id")

        page = self.paginate_queryset(queryset)
        serializer = self.get_serializer(
            page, many=True, context={**self.get_serializer_context(), "as_of_date": as_of_date}
        )
        return self.get_paginated_response(serializer.data)


class PayableSummaryView(APIView):
    """GET /api/payables/summary/ -> spec §7/§21, optionally scoped to one supplier via ?supplier=."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get(self, request: Request) -> Response:
        params = request.query_params
        as_of_date = _parse_as_of_date(params.get("as_of_date"))
        party_id = _parse_int(params.get("supplier") or params.get("party"))
        from_date = _parse_optional_date(params.get("from_date"), "from_date")
        to_date = _parse_optional_date(params.get("to_date"), "to_date")

        summary = services.get_payable_summary(
            request.user.company,
            as_of_date=as_of_date,
            party_id=party_id,
            from_date=from_date,
            to_date=to_date,
        )
        return Response(PayableSummarySerializer(summary).data)


class PayableSupplierListView(generics.GenericAPIView):
    """GET /api/payables/suppliers/ -> supplier-wise outstanding list (spec §14)."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    serializer_class = PayableSupplierSerializer
    pagination_class = StandardPageNumberPagination

    def get(self, request: Request) -> Response:
        params = request.query_params
        as_of_date = _parse_as_of_date(params.get("as_of_date"))
        search = params.get("search", "").strip()

        rows = services.get_payable_suppliers(
            request.user.company, as_of_date=as_of_date, search=search
        )
        page = self.paginate_queryset(rows)
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)
