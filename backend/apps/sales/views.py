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
from .models import SalesInvoice
from .pdf import render_invoice_pdf
from .serializers import (
    CreditableInvoiceSerializer,
    OutstandingInvoiceSerializer,
    SalesInvoiceCreateUpdateSerializer,
    SalesInvoiceDetailSerializer,
    SalesInvoiceListSerializer,
)


class SalesInvoiceQuerysetMixin:
    """Shared queryset scoping: tenant isolation is non-negotiable."""

    request: Request

    def get_base_queryset(self) -> QuerySet[SalesInvoice]:
        # Scoped to the authenticated user's company — never trusts any
        # company/invoice id supplied by the client. An invoice belonging
        # to a different company simply doesn't exist from this queryset's
        # point of view, so a mismatched id 404s instead of leaking its
        # existence.
        return SalesInvoice.objects.filter(company=self.request.user.company).select_related(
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


class SalesInvoiceListCreateView(SalesInvoiceQuerysetMixin, generics.ListCreateAPIView):
    """
    GET  /api/sales/invoices/   -> paginated, searchable, filterable list
    POST /api/sales/invoices/   -> create a DRAFT invoice for the current user's company
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["invoice_number", "party__name"]
    ordering_fields = ["invoice_date", "due_date", "grand_total", "created_at"]
    ordering = ["-invoice_date", "-id"]

    def get_serializer_class(self):
        if self.request.method == "POST":
            return SalesInvoiceCreateUpdateSerializer
        return SalesInvoiceListSerializer

    def get_queryset(self) -> QuerySet[SalesInvoice]:
        queryset = self.get_base_queryset()
        params = self.request.query_params
        today = timezone.localdate()

        # Annotated once here so every "still owes money" filter below
        # compares against the same combined figure — a Credit Note
        # reduces the receivable exactly like a payment does (see
        # apps.sales.services._status_from_payment / docs/CREDIT_NOTE_MODULE.md).
        queryset = queryset.annotate(
            effective_paid=ExpressionWrapper(
                F("paid_amount") + F("credited_amount"), output_field=DecimalField()
            )
        )

        status_param = params.get("status", "").upper()
        if status_param == SalesInvoice.Status.OVERDUE:
            queryset = queryset.filter(
                status__in=[SalesInvoice.Status.UNPAID, SalesInvoice.Status.PARTIALLY_PAID],
                due_date__lt=today,
                effective_paid__lt=F("grand_total"),
            )
        elif status_param in (SalesInvoice.Status.UNPAID, SalesInvoice.Status.PARTIALLY_PAID):
            queryset = queryset.filter(status=status_param).exclude(
                due_date__lt=today, effective_paid__lt=F("grand_total")
            )
        elif status_param:
            queryset = queryset.filter(status=status_param)

        party_id = _parse_int(params.get("party"))
        if party_id is not None:
            queryset = queryset.filter(party_id=party_id)

        date_from = _parse_iso_date(params.get("date_from"))
        if date_from is not None:
            queryset = queryset.filter(invoice_date__gte=date_from)

        date_to = _parse_iso_date(params.get("date_to"))
        if date_to is not None:
            queryset = queryset.filter(invoice_date__lte=date_to)

        return queryset

    def perform_create(self, serializer: SalesInvoiceCreateUpdateSerializer) -> None:
        serializer.save()


class SalesInvoiceOutstandingView(SalesInvoiceQuerysetMixin, generics.ListAPIView):
    """
    GET /api/sales/invoices/outstanding/?party={id} -> finalized, non-cancelled
    invoices with a balance still owed, for the Payment In allocation table.
    Unpaginated (a party's open invoices are always a small, boundable
    set) and ordered oldest-due-first so both the frontend's default
    display and its "Auto Allocate" both use the same server-side order —
    neither hard-codes it independently.
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    serializer_class = OutstandingInvoiceSerializer
    pagination_class = None

    def get_queryset(self) -> QuerySet[SalesInvoice]:
        party_id = _parse_int(self.request.query_params.get("party"))
        if party_id is None:
            return SalesInvoice.objects.none()

        return (
            self.get_base_queryset()
            .filter(party_id=party_id)
            .exclude(status__in=[SalesInvoice.Status.DRAFT, SalesInvoice.Status.CANCELLED])
            .annotate(
                effective_paid=ExpressionWrapper(
                    F("paid_amount") + F("credited_amount"), output_field=DecimalField()
                )
            )
            .filter(effective_paid__lt=F("grand_total"))
            .order_by("due_date", "invoice_date", "id")
        )


class SalesInvoiceCreditableView(SalesInvoiceQuerysetMixin, generics.ListAPIView):
    """
    GET /api/sales/invoices/creditable/?party={id} -> finalized, non-cancelled
    invoices for a customer that a new Credit Note may be created against.
    Unlike ``SalesInvoiceOutstandingView``, this deliberately does NOT
    require a remaining balance — a fully-paid invoice can still validly
    receive a Credit Note (see docs/CREDIT_NOTE_MODULE.md §14, "Customer
    Credit / Refund Preparation"). Unpaginated, newest-first, for the
    Credit Note form's Sales Invoice selector.
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    serializer_class = CreditableInvoiceSerializer
    pagination_class = None

    def get_queryset(self) -> QuerySet[SalesInvoice]:
        party_id = _parse_int(self.request.query_params.get("party"))
        if party_id is None:
            return SalesInvoice.objects.none()

        return (
            self.get_base_queryset()
            .filter(party_id=party_id)
            .exclude(status__in=[SalesInvoice.Status.DRAFT, SalesInvoice.Status.CANCELLED])
            .order_by("-invoice_date", "-id")
        )


class SalesInvoiceDetailView(SalesInvoiceQuerysetMixin, generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/sales/invoices/{id}/   -> full invoice detail
    PUT    /api/sales/invoices/{id}/   -> replace (DRAFT only)
    PATCH  /api/sales/invoices/{id}/   -> partial update (DRAFT only)
    DELETE /api/sales/invoices/{id}/   -> delete (DRAFT only — finalized invoices are never
                                           physically deleted, see services.cancel_invoice)
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return SalesInvoiceCreateUpdateSerializer
        return SalesInvoiceDetailSerializer

    def get_queryset(self) -> QuerySet[SalesInvoice]:
        # payment_allocations isn't prefetched here: get_payment_history()
        # always re-queries it with its own filter/order (excluding drafts,
        # newest first), so a broad prefetch would just be a wasted query.
        return self.get_base_queryset().prefetch_related("items", "items__item")

    def _require_draft(self, invoice: SalesInvoice, action: str) -> None:
        if not invoice.is_editable:
            raise ValidationError(
                {
                    "non_field_errors": [
                        f"Only draft invoices can be {action}. Cancel or duplicate this "
                        "invoice instead."
                    ]
                }
            )

    def update(self, request: Request, *args, **kwargs) -> Response:
        self._require_draft(self.get_object(), "edited")
        return super().update(request, *args, **kwargs)

    def destroy(self, request: Request, *args, **kwargs) -> Response:
        self._require_draft(self.get_object(), "deleted")
        return super().destroy(request, *args, **kwargs)


class SalesInvoiceFinalizeView(SalesInvoiceQuerysetMixin, APIView):
    """POST /api/sales/invoices/{id}/finalize/ -> DRAFT becomes UNPAID."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def post(self, request: Request, pk: int) -> Response:
        invoice = generics.get_object_or_404(self.get_base_queryset(), pk=pk)
        try:
            services.finalize_invoice(invoice)
        except services.InvoiceCalculationError as exc:
            raise ValidationError(exc.errors) from exc
        return Response(SalesInvoiceDetailSerializer(invoice, context={"request": request}).data)


class SalesInvoiceCancelView(SalesInvoiceQuerysetMixin, APIView):
    """POST /api/sales/invoices/{id}/cancel/ -> any non-cancelled status becomes CANCELLED."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def post(self, request: Request, pk: int) -> Response:
        invoice = generics.get_object_or_404(self.get_base_queryset(), pk=pk)
        try:
            services.cancel_invoice(invoice)
        except services.InvoiceCalculationError as exc:
            raise ValidationError(exc.errors) from exc
        return Response(SalesInvoiceDetailSerializer(invoice, context={"request": request}).data)


class SalesInvoiceDuplicateView(SalesInvoiceQuerysetMixin, APIView):
    """POST /api/sales/invoices/{id}/duplicate/ -> a new, independent DRAFT copy."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def post(self, request: Request, pk: int) -> Response:
        invoice = generics.get_object_or_404(
            self.get_base_queryset().prefetch_related("items"), pk=pk
        )
        new_invoice = services.duplicate_invoice(invoice, created_by=request.user)
        serializer = SalesInvoiceDetailSerializer(new_invoice, context={"request": request})
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class SalesInvoicePDFView(SalesInvoiceQuerysetMixin, APIView):
    """GET /api/sales/invoices/{id}/pdf/ -> a real, printable PDF (not a screenshot)."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get(self, request: Request, pk: int) -> HttpResponse:
        invoice = generics.get_object_or_404(
            self.get_base_queryset().prefetch_related("items", "items__item"), pk=pk
        )
        pdf_bytes = render_invoice_pdf(invoice)
        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{invoice.invoice_number}.pdf"'
        return response
