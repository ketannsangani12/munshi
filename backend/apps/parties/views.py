from datetime import date

from django.db.models import QuerySet
from django.db.models.deletion import ProtectedError
from django.utils.dateparse import parse_date
from rest_framework import filters, generics, permissions, status
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.pagination import StandardPageNumberPagination
from apps.common.permissions import HasCompany

from . import services
from .models import Party
from .serializers import (
    PartyCreateUpdateSerializer,
    PartyDetailSerializer,
    PartyLedgerEntrySerializer,
    PartyLedgerSummarySerializer,
    PartyListSerializer,
)

TRUE_VALUES = {"true", "1", "yes"}
FALSE_VALUES = {"false", "0", "no"}


class PartyQuerysetMixin:
    """Shared queryset scoping for every party view: tenant isolation is non-negotiable."""

    request: Request

    def get_base_queryset(self) -> QuerySet[Party]:
        # Scoped to the authenticated user's company — never trusts any
        # company/party id supplied by the client. A party belonging to a
        # different company simply doesn't exist from this queryset's point
        # of view, so a mismatched id 404s instead of leaking its existence.
        return Party.objects.filter(company=self.request.user.company)


class PartyListCreateView(PartyQuerysetMixin, generics.ListCreateAPIView):
    """
    GET  /api/parties/   -> paginated, searchable, filterable list
    POST /api/parties/   -> create a party for the current user's company
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["name", "contact_person", "phone", "alternate_phone", "email", "gstin", "pan"]
    ordering_fields = ["name", "created_at", "opening_balance", "credit_limit"]
    ordering = ["name"]

    def get_serializer_class(self):
        if self.request.method == "POST":
            return PartyCreateUpdateSerializer
        return PartyListSerializer

    def get_queryset(self) -> QuerySet[Party]:
        queryset = self.get_base_queryset()

        party_type = self.request.query_params.get("party_type")
        if party_type:
            # Comma-separated values let a caller ask for e.g. "CUSTOMER,BOTH"
            # in one request (the Customers tab on the Parties list needs
            # both, since a BOTH party is also a customer) without changing
            # the single-value exact-match behaviour existing callers rely on.
            values = [value.strip().upper() for value in party_type.split(",") if value.strip()]
            queryset = queryset.filter(party_type__in=values)

        is_active = self._parse_bool(self.request.query_params.get("is_active"))
        if is_active is not None:
            queryset = queryset.filter(is_active=is_active)

        return queryset

    @staticmethod
    def _parse_bool(raw: str | None) -> bool | None:
        if raw is None:
            return None
        lowered = raw.lower()
        if lowered in TRUE_VALUES:
            return True
        if lowered in FALSE_VALUES:
            return False
        return None

    def perform_create(self, serializer: PartyCreateUpdateSerializer) -> None:
        serializer.save(company=self.request.user.company)


class PartyDetailView(PartyQuerysetMixin, generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/parties/{id}/   -> full party detail
    PUT    /api/parties/{id}/   -> replace
    PATCH  /api/parties/{id}/   -> partial update (e.g. activate/deactivate)
    DELETE /api/parties/{id}/   -> hard delete, only if the party has no transactions
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return PartyCreateUpdateSerializer
        return PartyDetailSerializer

    def get_queryset(self) -> QuerySet[Party]:
        return self.get_base_queryset()

    def destroy(self, request: Request, *args, **kwargs) -> Response:
        party = self.get_object()
        if services.party_has_transactions(party):
            raise ValidationError(
                {
                    "non_field_errors": [
                        "This party has transactions and cannot be deleted. Deactivate it instead."
                    ]
                }
            )
        try:
            party.delete()
        except ProtectedError as error:
            raise ValidationError(
                {"non_field_errors": ["This party has linked records. Deactivate it instead."]}
            ) from error
        return Response(status=status.HTTP_204_NO_CONTENT)


def _resolve_ledger_type(party: Party, requested: str | None) -> str:
    """
    A ``BOTH`` party must explicitly pick a perspective (spec §8/§22) —
    its customer-side and supplier-side transactions are never combined
    into one balance. A CUSTOMER-only/SUPPLIER-only party only ever has
    one valid ledger_type, so it's used as the default and any mismatched
    request is rejected rather than silently switched.
    """
    requested = (requested or "").upper() or None
    if requested not in (None, "CUSTOMER", "SUPPLIER"):
        raise ValidationError({"ledger_type": ["Must be CUSTOMER or SUPPLIER."]})

    if party.party_type == Party.PartyType.BOTH:
        if requested is None:
            raise ValidationError(
                {
                    "ledger_type": [
                        "Required for a party of type BOTH — choose CUSTOMER or SUPPLIER."
                    ]
                }
            )
        return requested

    natural = "CUSTOMER" if party.party_type == Party.PartyType.CUSTOMER else "SUPPLIER"
    if requested is not None and requested != natural:
        raise ValidationError(
            {
                "ledger_type": [
                    f"This party is {party.get_party_type_display()} — ledger_type must be {natural}."
                ]
            }
        )
    return natural


def _parse_ledger_date(raw: str | None, field_name: str) -> date | None:
    if not raw:
        return None
    parsed = parse_date(raw)
    if parsed is None:
        raise ValidationError({field_name: ["Enter a valid date (YYYY-MM-DD)."]})
    return parsed


class PartyLedgerQueryMixin(PartyQuerysetMixin):
    """Shared query-param parsing for both ledger endpoints, so the two views can't drift apart."""

    def _get_party(self, pk: int) -> Party:
        return generics.get_object_or_404(self.get_base_queryset(), pk=pk)

    def _parse_params(self, party: Party) -> dict:
        params = self.request.query_params
        return {
            "ledger_type": _resolve_ledger_type(party, params.get("ledger_type")),
            "from_date": _parse_ledger_date(params.get("from_date"), "from_date"),
            "to_date": _parse_ledger_date(params.get("to_date"), "to_date"),
        }


class PartyLedgerListView(PartyLedgerQueryMixin, generics.GenericAPIView):
    """
    GET /api/parties/{id}/ledger/ -> paginated ledger entries (spec §23),
    each carrying its own true running balance (spec §27 — computed over
    the party's whole history, never just the visible page). Read-only:
    a ledger entry is never created/edited/deleted directly (spec §35).
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    serializer_class = PartyLedgerEntrySerializer
    pagination_class = StandardPageNumberPagination

    def get(self, request: Request, pk: int) -> Response:
        party = self._get_party(pk)
        parsed = self._parse_params(party)

        entries = services.get_party_ledger_entries(
            party, parsed["ledger_type"], from_date=parsed["from_date"], to_date=parsed["to_date"]
        )
        entries = services.filter_ledger_entries(
            entries,
            transaction_type=request.query_params.get("transaction_type"),
            search=request.query_params.get("search", ""),
        )

        page = self.paginate_queryset(entries)
        serializer = self.get_serializer(
            page,
            many=True,
            context={**self.get_serializer_context(), "ledger_type": parsed["ledger_type"]},
        )
        return self.get_paginated_response(serializer.data)


class PartyLedgerSummaryView(PartyLedgerQueryMixin, APIView):
    """GET /api/parties/{id}/ledger/summary/ -> opening/closing balance + per-type totals (spec §21/§25/§29)."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get(self, request: Request, pk: int) -> Response:
        party = self._get_party(pk)
        parsed = self._parse_params(party)

        summary = services.get_party_ledger_summary(
            party, parsed["ledger_type"], from_date=parsed["from_date"], to_date=parsed["to_date"]
        )
        serializer = PartyLedgerSummarySerializer(
            summary,
            context={
                "party": party,
                "ledger_type": parsed["ledger_type"],
                "from_date": parsed["from_date"],
                "to_date": parsed["to_date"],
            },
        )
        return Response(serializer.data)
