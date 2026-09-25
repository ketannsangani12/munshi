"""Debit Note views — mirrors apps.credit_notes.views closely."""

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
from .models import DebitNote
from .pdf import render_debit_note_pdf
from .serializers import (
    DebitNoteCreateUpdateSerializer,
    DebitNoteDetailSerializer,
    DebitNoteListSerializer,
)


class DebitNoteQuerysetMixin:
    """Shared queryset scoping: tenant isolation is non-negotiable."""

    request: Request

    def get_base_queryset(self) -> QuerySet[DebitNote]:
        # Scoped to the authenticated user's company — never trusts any
        # company/debit-note id supplied by the client. A debit note
        # belonging to a different company simply doesn't exist from this
        # queryset's point of view, so a mismatched id 404s instead of
        # leaking its existence.
        return DebitNote.objects.filter(company=self.request.user.company).select_related(
            "party", "purchase_bill", "created_by"
        )


def _parse_int(raw: str | None) -> int | None:
    if raw and raw.isdigit():
        return int(raw)
    return None


def _parse_iso_date(raw: str | None) -> date | None:
    if not raw:
        return None
    return parse_date(raw)


class DebitNoteListCreateView(DebitNoteQuerysetMixin, generics.ListCreateAPIView):
    """
    GET  /api/debit-notes/   -> paginated, searchable, filterable list
    POST /api/debit-notes/   -> create a DRAFT debit note for the current user's company
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["debit_note_number", "purchase_bill__bill_number", "party__name"]
    ordering_fields = ["debit_note_date", "total_amount", "created_at"]
    ordering = ["-debit_note_date", "-id"]

    def get_serializer_class(self):
        if self.request.method == "POST":
            return DebitNoteCreateUpdateSerializer
        return DebitNoteListSerializer

    def get_queryset(self) -> QuerySet[DebitNote]:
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

        bill_id = _parse_int(params.get("purchase_bill"))
        if bill_id is not None:
            queryset = queryset.filter(purchase_bill_id=bill_id)

        date_from = _parse_iso_date(params.get("date_from"))
        if date_from is not None:
            queryset = queryset.filter(debit_note_date__gte=date_from)

        date_to = _parse_iso_date(params.get("date_to"))
        if date_to is not None:
            queryset = queryset.filter(debit_note_date__lte=date_to)

        return queryset

    def perform_create(self, serializer: DebitNoteCreateUpdateSerializer) -> None:
        serializer.save()


class DebitNoteDetailView(DebitNoteQuerysetMixin, generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/debit-notes/{id}/   -> full debit note detail
    PUT    /api/debit-notes/{id}/   -> replace (DRAFT only)
    PATCH  /api/debit-notes/{id}/   -> partial update (DRAFT only)
    DELETE /api/debit-notes/{id}/   -> delete (DRAFT only — recorded debit notes are never
                                       physically deleted, see services.cancel_debit_note)
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return DebitNoteCreateUpdateSerializer
        return DebitNoteDetailSerializer

    def get_queryset(self) -> QuerySet[DebitNote]:
        return self.get_base_queryset().prefetch_related("items", "items__item")

    def _require_draft(self, debit_note: DebitNote, action: str) -> None:
        if not debit_note.is_editable:
            raise ValidationError(
                {
                    "non_field_errors": [
                        f"Only draft debit notes can be {action}. Cancel or duplicate this "
                        "debit note instead."
                    ]
                }
            )

    def update(self, request: Request, *args, **kwargs) -> Response:
        self._require_draft(self.get_object(), "edited")
        return super().update(request, *args, **kwargs)

    def destroy(self, request: Request, *args, **kwargs) -> Response:
        self._require_draft(self.get_object(), "deleted")
        return super().destroy(request, *args, **kwargs)


class DebitNoteRecordView(DebitNoteQuerysetMixin, APIView):
    """POST /api/debit-notes/{id}/record/ -> DRAFT becomes RECORDED (and immediately adjusted)."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def post(self, request: Request, pk: int) -> Response:
        debit_note = generics.get_object_or_404(self.get_base_queryset(), pk=pk)
        try:
            services.record_debit_note(debit_note)
        except services.DebitNoteCalculationError as exc:
            raise ValidationError(exc.errors) from exc
        return Response(DebitNoteDetailSerializer(debit_note, context={"request": request}).data)


class DebitNoteCancelView(DebitNoteQuerysetMixin, APIView):
    """POST /api/debit-notes/{id}/cancel/ -> recorded/adjusted status becomes CANCELLED."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def post(self, request: Request, pk: int) -> Response:
        debit_note = generics.get_object_or_404(self.get_base_queryset(), pk=pk)
        try:
            services.cancel_debit_note(debit_note)
        except services.DebitNoteCalculationError as exc:
            raise ValidationError(exc.errors) from exc
        return Response(DebitNoteDetailSerializer(debit_note, context={"request": request}).data)


class DebitNoteDuplicateView(DebitNoteQuerysetMixin, APIView):
    """POST /api/debit-notes/{id}/duplicate/ -> a new, independent DRAFT copy."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def post(self, request: Request, pk: int) -> Response:
        debit_note = generics.get_object_or_404(
            self.get_base_queryset().prefetch_related("items"), pk=pk
        )
        new_debit_note = services.duplicate_debit_note(debit_note, created_by=request.user)
        serializer = DebitNoteDetailSerializer(new_debit_note, context={"request": request})
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class DebitNotePDFView(DebitNoteQuerysetMixin, APIView):
    """GET /api/debit-notes/{id}/pdf/ -> a real, printable PDF (not a screenshot)."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get(self, request: Request, pk: int) -> HttpResponse:
        debit_note = generics.get_object_or_404(
            self.get_base_queryset().prefetch_related("items", "items__item"), pk=pk
        )
        pdf_bytes = render_debit_note_pdf(debit_note)
        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = (
            f'attachment; filename="{debit_note.debit_note_number}.pdf"'
        )
        return response
