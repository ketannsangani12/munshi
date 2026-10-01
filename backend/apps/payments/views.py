from datetime import date

from django.db.models import QuerySet
from django.http import HttpResponse
from django.utils.dateparse import parse_date
from rest_framework import filters, generics, permissions
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import HasCompany

from . import services
from .models import PaymentIn, PaymentOut
from .pdf import render_payment_out_receipt_pdf, render_payment_receipt_pdf
from .serializers import (
    PaymentInCreateUpdateSerializer,
    PaymentInDetailSerializer,
    PaymentInListSerializer,
    PaymentOutCreateUpdateSerializer,
    PaymentOutDetailSerializer,
    PaymentOutListSerializer,
)


class PaymentInQuerysetMixin:
    """Shared queryset scoping: tenant isolation is non-negotiable."""

    request: Request

    def get_base_queryset(self) -> QuerySet[PaymentIn]:
        # Scoped to the authenticated user's company — never trusts any
        # company/payment id supplied by the client. A payment belonging
        # to a different company simply doesn't exist from this
        # queryset's point of view, so a mismatched id 404s instead of
        # leaking its existence.
        return (
            PaymentIn.objects.filter(company=self.request.user.company)
            .select_related("party", "created_by", "bank_account")
            .prefetch_related("allocations", "allocations__invoice")
        )


def _parse_int(raw: str | None) -> int | None:
    if raw and raw.isdigit():
        return int(raw)
    return None


def _parse_iso_date(raw: str | None) -> date | None:
    if not raw:
        return None
    return parse_date(raw)


class PaymentInListCreateView(PaymentInQuerysetMixin, generics.ListCreateAPIView):
    """
    GET  /api/payments/in/   -> paginated, searchable, filterable list
    POST /api/payments/in/   -> create a DRAFT payment for the current user's company
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["payment_number", "party__name", "reference_number"]
    ordering_fields = ["payment_date", "amount", "created_at"]
    ordering = ["-payment_date", "-id"]

    def get_serializer_class(self):
        if self.request.method == "POST":
            return PaymentInCreateUpdateSerializer
        return PaymentInListSerializer

    def get_queryset(self) -> QuerySet[PaymentIn]:
        queryset = self.get_base_queryset()
        params = self.request.query_params

        status_param = params.get("status", "").upper()
        if status_param in PaymentIn.Status.values:
            queryset = queryset.filter(status=status_param)

        mode_param = params.get("payment_mode", "").upper()
        if mode_param in PaymentIn.PaymentMode.values:
            queryset = queryset.filter(payment_mode=mode_param)

        party_id = _parse_int(params.get("party"))
        if party_id is not None:
            queryset = queryset.filter(party_id=party_id)

        date_from = _parse_iso_date(params.get("date_from"))
        if date_from is not None:
            queryset = queryset.filter(payment_date__gte=date_from)

        date_to = _parse_iso_date(params.get("date_to"))
        if date_to is not None:
            queryset = queryset.filter(payment_date__lte=date_to)

        return queryset

    def perform_create(self, serializer: PaymentInCreateUpdateSerializer) -> None:
        serializer.save()


class PaymentInDetailView(PaymentInQuerysetMixin, generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/payments/in/{id}/   -> full payment detail
    PUT    /api/payments/in/{id}/   -> replace (DRAFT only)
    PATCH  /api/payments/in/{id}/   -> partial update (DRAFT only)
    DELETE /api/payments/in/{id}/   -> delete (DRAFT only — received/cancelled payments are
                                        never physically deleted, see services.cancel_payment_in)
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return PaymentInCreateUpdateSerializer
        return PaymentInDetailSerializer

    def get_queryset(self) -> QuerySet[PaymentIn]:
        return self.get_base_queryset()

    def _require_draft(self, payment: PaymentIn, action: str) -> None:
        if not payment.is_editable:
            raise ValidationError(
                {
                    "non_field_errors": [
                        f"Only draft payments can be {action}. Cancel this payment and record "
                        "a new one instead."
                    ]
                }
            )

    def update(self, request: Request, *args, **kwargs) -> Response:
        self._require_draft(self.get_object(), "edited")
        return super().update(request, *args, **kwargs)

    def destroy(self, request: Request, *args, **kwargs) -> Response:
        self._require_draft(self.get_object(), "deleted")
        return super().destroy(request, *args, **kwargs)


class PaymentInReceiveView(PaymentInQuerysetMixin, APIView):
    """POST /api/payments/in/{id}/receive/ -> DRAFT becomes RECEIVED, allocations take effect."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def post(self, request: Request, pk: int) -> Response:
        payment = generics.get_object_or_404(self.get_base_queryset(), pk=pk)
        try:
            services.receive_payment_in(payment)
        except services.PaymentValidationError as exc:
            raise ValidationError(exc.errors) from exc
        return Response(PaymentInDetailSerializer(payment, context={"request": request}).data)


class PaymentInCancelView(PaymentInQuerysetMixin, APIView):
    """POST /api/payments/in/{id}/cancel/ -> RECEIVED becomes CANCELLED, invoices recalculated."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def post(self, request: Request, pk: int) -> Response:
        payment = generics.get_object_or_404(self.get_base_queryset(), pk=pk)
        try:
            services.cancel_payment_in(payment)
        except services.PaymentValidationError as exc:
            raise ValidationError(exc.errors) from exc
        return Response(PaymentInDetailSerializer(payment, context={"request": request}).data)


class PaymentInPDFView(PaymentInQuerysetMixin, APIView):
    """GET /api/payments/in/{id}/pdf/ -> a real, printable receipt PDF (not a screenshot)."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get(self, request: Request, pk: int) -> HttpResponse:
        payment = generics.get_object_or_404(self.get_base_queryset(), pk=pk)
        pdf_bytes = render_payment_receipt_pdf(payment)
        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{payment.payment_number}.pdf"'
        return response


# ---------------------------------------------------------------------------
# Payment Out — parallel mirror of everything above, against PurchaseBill.
# ---------------------------------------------------------------------------


class PaymentOutQuerysetMixin:
    """Shared queryset scoping: tenant isolation is non-negotiable."""

    request: Request

    def get_base_queryset(self) -> QuerySet[PaymentOut]:
        # Scoped to the authenticated user's company — never trusts any
        # company/payment id supplied by the client. A payment belonging
        # to a different company simply doesn't exist from this
        # queryset's point of view, so a mismatched id 404s instead of
        # leaking its existence.
        return (
            PaymentOut.objects.filter(company=self.request.user.company)
            .select_related("party", "created_by", "bank_account")
            .prefetch_related("allocations", "allocations__purchase_bill")
        )


class PaymentOutListCreateView(PaymentOutQuerysetMixin, generics.ListCreateAPIView):
    """
    GET  /api/payments/out/   -> paginated, searchable, filterable list
    POST /api/payments/out/   -> create a DRAFT payment for the current user's company
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["payment_number", "party__name", "reference_number"]
    ordering_fields = ["payment_date", "amount", "created_at"]
    ordering = ["-payment_date", "-id"]

    def get_serializer_class(self):
        if self.request.method == "POST":
            return PaymentOutCreateUpdateSerializer
        return PaymentOutListSerializer

    def get_queryset(self) -> QuerySet[PaymentOut]:
        queryset = self.get_base_queryset()
        params = self.request.query_params

        status_param = params.get("status", "").upper()
        if status_param in PaymentOut.Status.values:
            queryset = queryset.filter(status=status_param)

        mode_param = params.get("payment_mode", "").upper()
        if mode_param in PaymentIn.PaymentMode.values:
            queryset = queryset.filter(payment_mode=mode_param)

        party_id = _parse_int(params.get("party"))
        if party_id is not None:
            queryset = queryset.filter(party_id=party_id)

        date_from = _parse_iso_date(params.get("date_from"))
        if date_from is not None:
            queryset = queryset.filter(payment_date__gte=date_from)

        date_to = _parse_iso_date(params.get("date_to"))
        if date_to is not None:
            queryset = queryset.filter(payment_date__lte=date_to)

        return queryset

    def perform_create(self, serializer: PaymentOutCreateUpdateSerializer) -> None:
        serializer.save()


class PaymentOutDetailView(PaymentOutQuerysetMixin, generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/payments/out/{id}/   -> full payment detail
    PUT    /api/payments/out/{id}/   -> replace (DRAFT only)
    PATCH  /api/payments/out/{id}/   -> partial update (DRAFT only)
    DELETE /api/payments/out/{id}/   -> delete (DRAFT only — paid/cancelled payments are
                                        never physically deleted, see services.cancel_payment_out)
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return PaymentOutCreateUpdateSerializer
        return PaymentOutDetailSerializer

    def get_queryset(self) -> QuerySet[PaymentOut]:
        return self.get_base_queryset()

    def _require_draft(self, payment: PaymentOut, action: str) -> None:
        if not payment.is_editable:
            raise ValidationError(
                {
                    "non_field_errors": [
                        f"Only draft payments can be {action}. Cancel this payment and record "
                        "a new one instead."
                    ]
                }
            )

    def update(self, request: Request, *args, **kwargs) -> Response:
        self._require_draft(self.get_object(), "edited")
        return super().update(request, *args, **kwargs)

    def destroy(self, request: Request, *args, **kwargs) -> Response:
        self._require_draft(self.get_object(), "deleted")
        return super().destroy(request, *args, **kwargs)


class PaymentOutPayView(PaymentOutQuerysetMixin, APIView):
    """POST /api/payments/out/{id}/pay/ -> DRAFT becomes PAID, allocations take effect."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def post(self, request: Request, pk: int) -> Response:
        payment = generics.get_object_or_404(self.get_base_queryset(), pk=pk)
        try:
            services.pay_payment_out(payment)
        except services.PaymentValidationError as exc:
            raise ValidationError(exc.errors) from exc
        return Response(PaymentOutDetailSerializer(payment, context={"request": request}).data)


class PaymentOutCancelView(PaymentOutQuerysetMixin, APIView):
    """POST /api/payments/out/{id}/cancel/ -> PAID becomes CANCELLED, bills recalculated."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def post(self, request: Request, pk: int) -> Response:
        payment = generics.get_object_or_404(self.get_base_queryset(), pk=pk)
        try:
            services.cancel_payment_out(payment)
        except services.PaymentValidationError as exc:
            raise ValidationError(exc.errors) from exc
        return Response(PaymentOutDetailSerializer(payment, context={"request": request}).data)


class PaymentOutPDFView(PaymentOutQuerysetMixin, APIView):
    """GET /api/payments/out/{id}/pdf/ -> a real, printable receipt PDF (not a screenshot)."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get(self, request: Request, pk: int) -> HttpResponse:
        payment = generics.get_object_or_404(self.get_base_queryset(), pk=pk)
        pdf_bytes = render_payment_out_receipt_pdf(payment)
        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{payment.payment_number}.pdf"'
        return response
