"""Bank Account views — mirrors apps.parties.views / apps.settings.views closely."""

from datetime import date

from django.db.models import QuerySet
from django.utils.dateparse import parse_date
from rest_framework import filters, generics, permissions, status
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.pagination import StandardPageNumberPagination
from apps.common.permissions import HasCompany

from . import services
from .models import BankAccount
from .serializers import (
    BankAccountCreateUpdateSerializer,
    BankAccountDetailSerializer,
    BankAccountListSerializer,
    BankAccountSummarySerializer,
    BankAccountTransactionSerializer,
)

TRUE_VALUES = {"true", "1", "yes"}
FALSE_VALUES = {"false", "0", "no"}


def _parse_bool(raw: str | None) -> bool | None:
    if raw is None:
        return None
    lowered = raw.lower()
    if lowered in TRUE_VALUES:
        return True
    if lowered in FALSE_VALUES:
        return False
    return None


def _parse_iso_date(raw: str | None) -> date | None:
    if not raw:
        return None
    return parse_date(raw)


class BankAccountQuerysetMixin:
    """Shared queryset scoping: tenant isolation is non-negotiable."""

    request: Request

    def get_base_queryset(self) -> QuerySet[BankAccount]:
        # Scoped to the authenticated user's company — never trusts any
        # company/account id supplied by the client. An account belonging
        # to a different company simply doesn't exist from this
        # queryset's point of view, so a mismatched id 404s instead of
        # leaking its existence.
        return BankAccount.objects.filter(company=self.request.user.company).select_related(
            "created_by"
        )


class BankAccountListCreateView(BankAccountQuerysetMixin, generics.ListCreateAPIView):
    """
    GET  /api/banking/accounts/   -> every account for the current company
    POST /api/banking/accounts/   -> create a new account
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["account_name", "bank_name"]
    ordering_fields = ["account_name", "created_at"]
    ordering = ["account_name"]
    # Unpaginated: a company's bank/cash accounts are a small, fully-shown
    # reference list (like Payment Terms/Item categories), not a growing
    # transactional table — the Accounts page's summary cards also need
    # every account's balance in one response, not just one page's worth.
    pagination_class = None

    def get_serializer_class(self):
        if self.request.method == "POST":
            return BankAccountCreateUpdateSerializer
        return BankAccountListSerializer

    def get_queryset(self) -> QuerySet[BankAccount]:
        queryset = self.get_base_queryset()
        params = self.request.query_params

        account_type = params.get("account_type", "").upper()
        if account_type in BankAccount.AccountType.values:
            queryset = queryset.filter(account_type=account_type)

        is_active = _parse_bool(params.get("is_active"))
        if is_active is not None:
            queryset = queryset.filter(is_active=is_active)

        return queryset

    def perform_create(self, serializer: BankAccountCreateUpdateSerializer) -> None:
        serializer.save()


class BankAccountDetailView(BankAccountQuerysetMixin, generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/banking/accounts/{id}/   -> full account detail
    PUT    /api/banking/accounts/{id}/   -> replace
    PATCH  /api/banking/accounts/{id}/   -> partial update (e.g. activate/deactivate)
    DELETE /api/banking/accounts/{id}/   -> delete (rejected if it has any non-draft
                                            transaction history — deactivate instead)
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return BankAccountCreateUpdateSerializer
        return BankAccountDetailSerializer

    def get_queryset(self) -> QuerySet[BankAccount]:
        return self.get_base_queryset()

    def destroy(self, request: Request, *args, **kwargs) -> Response:
        account = self.get_object()
        if services.account_has_transactions(account):
            raise ValidationError(
                {
                    "non_field_errors": [
                        "This account has transactions and cannot be deleted. "
                        "Deactivate it instead."
                    ]
                }
            )
        account.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class BankAccountSummaryView(BankAccountQuerysetMixin, APIView):
    """GET /api/banking/accounts/{id}/summary/ -> opening/closing balance + money in/out totals (spec §29/§56)."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get(self, request: Request, pk: int) -> Response:
        account = generics.get_object_or_404(self.get_base_queryset(), pk=pk)
        from_date = _parse_iso_date(request.query_params.get("from_date"))
        to_date = _parse_iso_date(request.query_params.get("to_date"))

        summary = services.get_account_summary(account, from_date=from_date, to_date=to_date)
        serializer = BankAccountSummarySerializer(
            summary, context={"account": account, "from_date": from_date, "to_date": to_date}
        )
        return Response(serializer.data)


class BankAccountTransactionsView(BankAccountQuerysetMixin, generics.GenericAPIView):
    """
    GET /api/banking/accounts/{id}/transactions/ -> paginated transaction
    preview (spec §29/§30/§57/§58) — read-only; Payment In/Out and Expense
    remain the only way to actually create a money movement (spec §41).
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    serializer_class = BankAccountTransactionSerializer
    pagination_class = StandardPageNumberPagination

    def get(self, request: Request, pk: int) -> Response:
        account = generics.get_object_or_404(self.get_base_queryset(), pk=pk)
        from_date = _parse_iso_date(request.query_params.get("from_date"))
        to_date = _parse_iso_date(request.query_params.get("to_date"))

        entries = services.get_account_transactions(account, from_date=from_date, to_date=to_date)
        entries = services.filter_account_transactions(
            entries,
            transaction_type=request.query_params.get("transaction_type"),
            search=request.query_params.get("search", ""),
        )

        page = self.paginate_queryset(entries)
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)
