from django.db.models import QuerySet
from rest_framework import filters, generics, permissions, status
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import HasCompany

from . import services
from .models import Party
from .serializers import PartyCreateUpdateSerializer, PartyDetailSerializer, PartyListSerializer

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
            queryset = queryset.filter(party_type=party_type.upper())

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
        party.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PartyLedgerView(PartyQuerysetMixin, APIView):
    """GET /api/parties/{id}/ledger/ -> opening balance + (currently empty) transaction entries."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get(self, request: Request, pk: int) -> Response:
        party = generics.get_object_or_404(self.get_base_queryset(), pk=pk)
        return Response(services.build_party_ledger(party))
