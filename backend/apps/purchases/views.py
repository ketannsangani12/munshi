"""Purchase Bill views — mirrors apps.sales.views closely (see that module for the precedent)."""

from datetime import date

from django.db.models import DecimalField, ExpressionWrapper, F, QuerySet
from django.http import HttpResponse
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import filters, generics, permissions, status
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import HasCompany

from . import services
from .models import PurchaseBill
from .pdf import render_purchase_bill_pdf
from .serializers import (
    DebitablePurchaseBillSerializer,
    OutstandingPurchaseBillSerializer,
    PurchaseBillCreateUpdateSerializer,
    PurchaseBillDetailSerializer,
    PurchaseBillListSerializer,
)


class PurchaseBillQuerysetMixin:
    """Shared queryset scoping: tenant isolation is non-negotiable."""

    request: Request

    def get_base_queryset(self) -> QuerySet[PurchaseBill]:
        # Scoped to the authenticated user's company — never trusts any
        # company/bill id supplied by the client. A bill belonging to a
        # different company simply doesn't exist from this queryset's
        # point of view, so a mismatched id 404s instead of leaking its
        # existence.
        return PurchaseBill.objects.filter(company=self.request.user.company).select_related(
            "party", "created_by"
        )


def _parse_int(raw: str | None) -> int | None:
    if raw and raw.isdigit():
        return int(raw)
    return None


def _parse_iso_date(raw: str | None) -> date | None:
    if not raw:
        return None
    return parse_date(raw)


class PurchaseBillListCreateView(PurchaseBillQuerysetMixin, generics.ListCreateAPIView):
    """
    GET  /api/purchase-bills/   -> paginated, searchable, filterable list
    POST /api/purchase-bills/   -> create a DRAFT bill for the current user's company
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["bill_number", "party__name"]
    ordering_fields = ["bill_date", "due_date", "total_amount", "created_at"]
    ordering = ["-bill_date", "-id"]

    def get_serializer_class(self):
        if self.request.method == "POST":
            return PurchaseBillCreateUpdateSerializer
        return PurchaseBillListSerializer

    def get_queryset(self) -> QuerySet[PurchaseBill]:
        queryset = self.get_base_queryset()
        params = self.request.query_params
        today = timezone.localdate()

        # Annotated once here so every "still owes money" filter below
        # compares against the same combined figure — a Debit Note
        # reduces the payable exactly like a payment does (see
        # apps.purchases.services._status_from_payment / docs/DEBIT_NOTE_MODULE.md).
        queryset = queryset.annotate(
            effective_paid=ExpressionWrapper(
                F("paid_amount") + F("debited_amount"), output_field=DecimalField()
            )
        )

        status_param = params.get("status", "").upper()
        if status_param == PurchaseBill.Status.OVERDUE:
            queryset = queryset.filter(
                status__in=[PurchaseBill.Status.UNPAID, PurchaseBill.Status.PARTIALLY_PAID],
                due_date__lt=today,
                effective_paid__lt=F("total_amount"),
            )
        elif status_param in (PurchaseBill.Status.UNPAID, PurchaseBill.Status.PARTIALLY_PAID):
            queryset = queryset.filter(status=status_param).exclude(
                due_date__lt=today, effective_paid__lt=F("total_amount")
            )
        elif status_param:
            queryset = queryset.filter(status=status_param)

        party_id = _parse_int(params.get("party"))
        if party_id is not None:
            queryset = queryset.filter(party_id=party_id)

        date_from = _parse_iso_date(params.get("date_from"))
        if date_from is not None:
            queryset = queryset.filter(bill_date__gte=date_from)

        date_to = _parse_iso_date(params.get("date_to"))
        if date_to is not None:
            queryset = queryset.filter(bill_date__lte=date_to)

        due_date_from = _parse_iso_date(params.get("due_date_from"))
        if due_date_from is not None:
            queryset = queryset.filter(due_date__gte=due_date_from)

        due_date_to = _parse_iso_date(params.get("due_date_to"))
        if due_date_to is not None:
            queryset = queryset.filter(due_date__lte=due_date_to)

        return queryset

    def perform_create(self, serializer: PurchaseBillCreateUpdateSerializer) -> None:
        serializer.save()


class PurchaseBillOutstandingView(PurchaseBillQuerysetMixin, generics.ListAPIView):
    """
    GET /api/purchase-bills/outstanding/?party={id} -> finalized, non-cancelled
    bills with a balance still owed, for the Payment Out allocation table.
    Unpaginated (a supplier's open bills are always a small, boundable
    set) and ordered oldest-due-first so both the frontend's default
    display and its "Auto Allocate" both use the same server-side order —
    neither hard-codes it independently. Mirrors
    ``apps.sales.views.SalesInvoiceOutstandingView`` exactly.
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    serializer_class = OutstandingPurchaseBillSerializer
    pagination_class = None

    def get_queryset(self) -> QuerySet[PurchaseBill]:
        party_id = _parse_int(self.request.query_params.get("party"))
        if party_id is None:
            return PurchaseBill.objects.none()

        return (
            self.get_base_queryset()
            .filter(party_id=party_id)
            .exclude(status__in=[PurchaseBill.Status.DRAFT, PurchaseBill.Status.CANCELLED])
            .annotate(
                effective_paid=ExpressionWrapper(
                    F("paid_amount") + F("debited_amount"), output_field=DecimalField()
                )
            )
            .filter(effective_paid__lt=F("total_amount"))
            .order_by("due_date", "bill_date", "id")
        )


class PurchaseBillDebitableView(PurchaseBillQuerysetMixin, generics.ListAPIView):
    """
    GET /api/purchase-bills/debitable/?party={id} -> finalized, non-cancelled
    bills for a supplier that a new Debit Note may be created against.
    Unlike ``PurchaseBillOutstandingView``, this deliberately does NOT
    require a remaining balance — a fully-paid bill can still validly
    receive a Debit Note (mirrors
    ``apps.sales.views.SalesInvoiceCreditableView`` exactly — see
    docs/DEBIT_NOTE_MODULE.md). Unpaginated, newest-first, for the Debit
    Note form's Purchase Bill selector.
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    serializer_class = DebitablePurchaseBillSerializer
    pagination_class = None

    def get_queryset(self) -> QuerySet[PurchaseBill]:
        party_id = _parse_int(self.request.query_params.get("party"))
        if party_id is None:
            return PurchaseBill.objects.none()

        return (
            self.get_base_queryset()
            .filter(party_id=party_id)
            .exclude(status__in=[PurchaseBill.Status.DRAFT, PurchaseBill.Status.CANCELLED])
            .order_by("-bill_date", "-id")
        )


class PurchaseBillDetailView(PurchaseBillQuerysetMixin, generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/purchase-bills/{id}/   -> full bill detail
    PUT    /api/purchase-bills/{id}/   -> replace (DRAFT only)
    PATCH  /api/purchase-bills/{id}/   -> partial update (DRAFT only)
    DELETE /api/purchase-bills/{id}/   -> delete (DRAFT only — finalized bills are never
                                           physically deleted, see services.cancel_bill)
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return PurchaseBillCreateUpdateSerializer
        return PurchaseBillDetailSerializer

    def get_queryset(self) -> QuerySet[PurchaseBill]:
        return self.get_base_queryset().prefetch_related("items", "items__item")

    def _require_draft(self, bill: PurchaseBill, action: str) -> None:
        if not bill.is_editable:
            raise ValidationError(
                {
                    "non_field_errors": [
                        f"Only draft bills can be {action}. Cancel or duplicate this bill instead."
                    ]
                }
            )

    def update(self, request: Request, *args, **kwargs) -> Response:
        self._require_draft(self.get_object(), "edited")
        return super().update(request, *args, **kwargs)

    def destroy(self, request: Request, *args, **kwargs) -> Response:
        self._require_draft(self.get_object(), "deleted")
        return super().destroy(request, *args, **kwargs)


class PurchaseBillFinalizeView(PurchaseBillQuerysetMixin, APIView):
    """POST /api/purchase-bills/{id}/finalize/ -> DRAFT becomes UNPAID."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def post(self, request: Request, pk: int) -> Response:
        bill = generics.get_object_or_404(self.get_base_queryset(), pk=pk)
        try:
            services.finalize_bill(bill)
        except services.PurchaseBillCalculationError as exc:
            raise ValidationError(exc.errors) from exc
        return Response(PurchaseBillDetailSerializer(bill, context={"request": request}).data)


class PurchaseBillCancelView(PurchaseBillQuerysetMixin, APIView):
    """POST /api/purchase-bills/{id}/cancel/ -> any non-cancelled status becomes CANCELLED."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def post(self, request: Request, pk: int) -> Response:
        bill = generics.get_object_or_404(self.get_base_queryset(), pk=pk)
        try:
            services.cancel_bill(bill)
        except services.PurchaseBillCalculationError as exc:
            raise ValidationError(exc.errors) from exc
        return Response(PurchaseBillDetailSerializer(bill, context={"request": request}).data)


class PurchaseBillDuplicateView(PurchaseBillQuerysetMixin, APIView):
    """POST /api/purchase-bills/{id}/duplicate/ -> a new, independent DRAFT copy."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def post(self, request: Request, pk: int) -> Response:
        bill = generics.get_object_or_404(self.get_base_queryset().prefetch_related("items"), pk=pk)
        new_bill = services.duplicate_bill(bill, created_by=request.user)
        serializer = PurchaseBillDetailSerializer(new_bill, context={"request": request})
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class PurchaseBillPDFView(PurchaseBillQuerysetMixin, APIView):
    """GET /api/purchase-bills/{id}/pdf/ -> a real, printable PDF (not a screenshot)."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get(self, request: Request, pk: int) -> HttpResponse:
        bill = generics.get_object_or_404(
            self.get_base_queryset().prefetch_related("items", "items__item"), pk=pk
        )
        pdf_bytes = render_purchase_bill_pdf(bill)
        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{bill.bill_number}.pdf"'
        return response
