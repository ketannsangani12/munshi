"""Credit Note views — mirrors apps.purchases.views closely."""

from datetime import date

from django.db.models import QuerySet
from django.http import HttpResponse
from django.utils.dateparse import parse_date
from rest_framework import filters, generics, permissions, status
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import HasCompany

from . import services
from .models import CreditNote
from .pdf import render_credit_note_pdf
from .serializers import (
    CreditNoteCreateUpdateSerializer,
    CreditNoteDetailSerializer,
    CreditNoteListSerializer,
)


class CreditNoteQuerysetMixin:
    """Shared queryset scoping: tenant isolation is non-negotiable."""

    request: Request

    def get_base_queryset(self) -> QuerySet[CreditNote]:
        # Scoped to the authenticated user's company — never trusts any
        # company/credit-note id supplied by the client. A credit note
        # belonging to a different company simply doesn't exist from this
        # queryset's point of view, so a mismatched id 404s instead of
        # leaking its existence.
        return CreditNote.objects.filter(company=self.request.user.company).select_related(
            "party", "sales_invoice", "created_by"
        )


def _parse_int(raw: str | None) -> int | None:
    if raw and raw.isdigit():
        return int(raw)
    return None


def _parse_iso_date(raw: str | None) -> date | None:
    if not raw:
        return None
    return parse_date(raw)


class CreditNoteListCreateView(CreditNoteQuerysetMixin, generics.ListCreateAPIView):
    """
    GET  /api/credit-notes/   -> paginated, searchable, filterable list
    POST /api/credit-notes/   -> create a DRAFT credit note for the current user's company
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["credit_note_number", "sales_invoice__invoice_number", "party__name"]
    ordering_fields = ["credit_note_date", "total_amount", "created_at"]
    ordering = ["-credit_note_date", "-id"]

    def get_serializer_class(self):
        if self.request.method == "POST":
            return CreditNoteCreateUpdateSerializer
        return CreditNoteListSerializer

    def get_queryset(self) -> QuerySet[CreditNote]:
        queryset = self.get_base_queryset()
        params = self.request.query_params

        status_param = params.get("status", "").upper()
        if status_param:
            queryset = queryset.filter(status=status_param)

        reason_param = params.get("reason", "").upper()
        if reason_param:
            queryset = queryset.filter(reason=reason_param)

        party_id = _parse_int(params.get("party"))
        if party_id is not None:
            queryset = queryset.filter(party_id=party_id)

        invoice_id = _parse_int(params.get("sales_invoice"))
        if invoice_id is not None:
            queryset = queryset.filter(sales_invoice_id=invoice_id)

        date_from = _parse_iso_date(params.get("date_from"))
        if date_from is not None:
            queryset = queryset.filter(credit_note_date__gte=date_from)

        date_to = _parse_iso_date(params.get("date_to"))
        if date_to is not None:
            queryset = queryset.filter(credit_note_date__lte=date_to)

        return queryset

    def perform_create(self, serializer: CreditNoteCreateUpdateSerializer) -> None:
        serializer.save()


class CreditNoteDetailView(CreditNoteQuerysetMixin, generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/credit-notes/{id}/   -> full credit note detail
    PUT    /api/credit-notes/{id}/   -> replace (DRAFT only)
    PATCH  /api/credit-notes/{id}/   -> partial update (DRAFT only)
    DELETE /api/credit-notes/{id}/   -> delete (DRAFT only — recorded credit notes are never
                                        physically deleted, see services.cancel_credit_note)
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return CreditNoteCreateUpdateSerializer
        return CreditNoteDetailSerializer

    def get_queryset(self) -> QuerySet[CreditNote]:
        return self.get_base_queryset().prefetch_related("items", "items__item")

    def _require_draft(self, credit_note: CreditNote, action: str) -> None:
        if not credit_note.is_editable:
            raise ValidationError(
                {
                    "non_field_errors": [
                        f"Only draft credit notes can be {action}. Cancel or duplicate this "
                        "credit note instead."
                    ]
                }
            )

    def update(self, request: Request, *args, **kwargs) -> Response:
        self._require_draft(self.get_object(), "edited")
        return super().update(request, *args, **kwargs)

    def destroy(self, request: Request, *args, **kwargs) -> Response:
        self._require_draft(self.get_object(), "deleted")
        return super().destroy(request, *args, **kwargs)


class CreditNoteRecordView(CreditNoteQuerysetMixin, APIView):
    """POST /api/credit-notes/{id}/record/ -> DRAFT becomes RECORDED (and immediately adjusted)."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def post(self, request: Request, pk: int) -> Response:
        credit_note = generics.get_object_or_404(self.get_base_queryset(), pk=pk)
        try:
            services.record_credit_note(credit_note)
        except services.CreditNoteCalculationError as exc:
            raise ValidationError(exc.errors) from exc
        return Response(CreditNoteDetailSerializer(credit_note, context={"request": request}).data)


class CreditNoteCancelView(CreditNoteQuerysetMixin, APIView):
    """POST /api/credit-notes/{id}/cancel/ -> recorded/adjusted status becomes CANCELLED."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def post(self, request: Request, pk: int) -> Response:
        credit_note = generics.get_object_or_404(self.get_base_queryset(), pk=pk)
        try:
            services.cancel_credit_note(credit_note)
        except services.CreditNoteCalculationError as exc:
            raise ValidationError(exc.errors) from exc
        return Response(CreditNoteDetailSerializer(credit_note, context={"request": request}).data)


class CreditNoteDuplicateView(CreditNoteQuerysetMixin, APIView):
    """POST /api/credit-notes/{id}/duplicate/ -> a new, independent DRAFT copy."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def post(self, request: Request, pk: int) -> Response:
        credit_note = generics.get_object_or_404(
            self.get_base_queryset().prefetch_related("items"), pk=pk
        )
        new_credit_note = services.duplicate_credit_note(credit_note, created_by=request.user)
        serializer = CreditNoteDetailSerializer(new_credit_note, context={"request": request})
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class CreditNotePDFView(CreditNoteQuerysetMixin, APIView):
    """GET /api/credit-notes/{id}/pdf/ -> a real, printable PDF (not a screenshot)."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get(self, request: Request, pk: int) -> HttpResponse:
        credit_note = generics.get_object_or_404(
            self.get_base_queryset().prefetch_related("items", "items__item"), pk=pk
        )
        pdf_bytes = render_credit_note_pdf(credit_note)
        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = (
            f'attachment; filename="{credit_note.credit_note_number}.pdf"'
        )
        return response
