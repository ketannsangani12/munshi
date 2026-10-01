"""Expense views — mirrors apps.purchases.views / apps.items.views closely."""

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
from apps.items.views import parse_bool

from . import services
from .models import Expense, ExpenseCategory
from .pdf import render_expense_pdf
from .serializers import (
    ExpenseCategoryCreateUpdateSerializer,
    ExpenseCategoryListSerializer,
    ExpenseCreateUpdateSerializer,
    ExpenseDetailSerializer,
    ExpenseListSerializer,
)


def _parse_int(raw: str | None) -> int | None:
    if raw and raw.isdigit():
        return int(raw)
    return None


def _parse_iso_date(raw: str | None) -> date | None:
    if not raw:
        return None
    return parse_date(raw)


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------


class ExpenseCategoryQuerysetMixin:
    request: Request

    def get_base_queryset(self) -> QuerySet[ExpenseCategory]:
        return ExpenseCategory.objects.filter(company=self.request.user.company)


class ExpenseCategoryListCreateView(ExpenseCategoryQuerysetMixin, generics.ListCreateAPIView):
    """GET/POST /api/expense-categories/"""

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    filter_backends = [filters.OrderingFilter]
    ordering_fields = ["name", "created_at"]
    ordering = ["name"]

    def get_serializer_class(self):
        if self.request.method == "POST":
            return ExpenseCategoryCreateUpdateSerializer
        return ExpenseCategoryListSerializer

    def get_queryset(self) -> QuerySet[ExpenseCategory]:
        queryset = self.get_base_queryset()
        is_active = parse_bool(self.request.query_params.get("is_active"))
        if is_active is not None:
            queryset = queryset.filter(is_active=is_active)
        return queryset

    def perform_create(self, serializer: ExpenseCategoryCreateUpdateSerializer) -> None:
        serializer.save(company=self.request.user.company)


class ExpenseCategoryDetailView(
    ExpenseCategoryQuerysetMixin, generics.RetrieveUpdateDestroyAPIView
):
    """GET/PUT/PATCH/DELETE /api/expense-categories/{id}/"""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return ExpenseCategoryCreateUpdateSerializer
        return ExpenseCategoryListSerializer

    def get_queryset(self) -> QuerySet[ExpenseCategory]:
        return self.get_base_queryset()

    def destroy(self, request: Request, *args, **kwargs) -> Response:
        category = self.get_object()
        if services.category_in_use(category):
            raise ValidationError(
                {
                    "non_field_errors": [
                        "This category is used by one or more expenses and cannot be deleted. "
                        "Deactivate it instead."
                    ]
                }
            )
        category.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Expenses
# ---------------------------------------------------------------------------


class ExpenseQuerysetMixin:
    """Shared queryset scoping: tenant isolation is non-negotiable."""

    request: Request

    def get_base_queryset(self) -> QuerySet[Expense]:
        # Scoped to the authenticated user's company — never trusts any
        # company/expense id supplied by the client. An expense belonging
        # to a different company simply doesn't exist from this
        # queryset's point of view, so a mismatched id 404s instead of
        # leaking its existence.
        return Expense.objects.filter(company=self.request.user.company).select_related(
            "category", "party", "created_by", "bank_account"
        )


class ExpenseListCreateView(ExpenseQuerysetMixin, generics.ListCreateAPIView):
    """
    GET  /api/expenses/   -> paginated, searchable, filterable list
    POST /api/expenses/   -> create a DRAFT expense for the current user's company
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["expense_number", "description", "reference_number", "party__name"]
    ordering_fields = ["expense_date", "amount", "total_amount", "created_at"]
    ordering = ["-expense_date", "-id"]

    def get_serializer_class(self):
        if self.request.method == "POST":
            return ExpenseCreateUpdateSerializer
        return ExpenseListSerializer

    def get_queryset(self) -> QuerySet[Expense]:
        queryset = self.get_base_queryset()
        params = self.request.query_params

        status_param = params.get("status", "").upper()
        if status_param:
            queryset = queryset.filter(status=status_param)

        category_id = _parse_int(params.get("category"))
        if category_id is not None:
            queryset = queryset.filter(category_id=category_id)

        party_id = _parse_int(params.get("party"))
        if party_id is not None:
            queryset = queryset.filter(party_id=party_id)

        payment_mode = params.get("payment_mode", "").upper()
        if payment_mode:
            queryset = queryset.filter(payment_mode=payment_mode)

        date_from = _parse_iso_date(params.get("date_from"))
        if date_from is not None:
            queryset = queryset.filter(expense_date__gte=date_from)

        date_to = _parse_iso_date(params.get("date_to"))
        if date_to is not None:
            queryset = queryset.filter(expense_date__lte=date_to)

        return queryset

    def perform_create(self, serializer: ExpenseCreateUpdateSerializer) -> None:
        serializer.save()


class ExpenseDetailView(ExpenseQuerysetMixin, generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/expenses/{id}/   -> full expense detail
    PUT    /api/expenses/{id}/   -> replace (DRAFT only)
    PATCH  /api/expenses/{id}/   -> partial update (DRAFT only)
    DELETE /api/expenses/{id}/   -> delete (DRAFT only — recorded expenses are never
                                    physically deleted, see services.cancel_expense)
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return ExpenseCreateUpdateSerializer
        return ExpenseDetailSerializer

    def get_queryset(self) -> QuerySet[Expense]:
        return self.get_base_queryset()

    def _require_draft(self, expense: Expense, action: str) -> None:
        if not expense.is_editable:
            raise ValidationError(
                {
                    "non_field_errors": [
                        f"Only draft expenses can be {action}. Cancel or duplicate this "
                        "expense instead."
                    ]
                }
            )

    def update(self, request: Request, *args, **kwargs) -> Response:
        self._require_draft(self.get_object(), "edited")
        return super().update(request, *args, **kwargs)

    def destroy(self, request: Request, *args, **kwargs) -> Response:
        self._require_draft(self.get_object(), "deleted")
        return super().destroy(request, *args, **kwargs)


class ExpenseRecordView(ExpenseQuerysetMixin, APIView):
    """POST /api/expenses/{id}/record/ -> DRAFT becomes RECORDED."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def post(self, request: Request, pk: int) -> Response:
        expense = generics.get_object_or_404(self.get_base_queryset(), pk=pk)
        try:
            services.record_expense(expense)
        except services.ExpenseCalculationError as exc:
            raise ValidationError(exc.errors) from exc
        return Response(ExpenseDetailSerializer(expense, context={"request": request}).data)


class ExpenseCancelView(ExpenseQuerysetMixin, APIView):
    """POST /api/expenses/{id}/cancel/ -> RECORDED becomes CANCELLED."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def post(self, request: Request, pk: int) -> Response:
        expense = generics.get_object_or_404(self.get_base_queryset(), pk=pk)
        try:
            services.cancel_expense(expense)
        except services.ExpenseCalculationError as exc:
            raise ValidationError(exc.errors) from exc
        return Response(ExpenseDetailSerializer(expense, context={"request": request}).data)


class ExpenseDuplicateView(ExpenseQuerysetMixin, APIView):
    """POST /api/expenses/{id}/duplicate/ -> a new, independent DRAFT copy."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def post(self, request: Request, pk: int) -> Response:
        expense = generics.get_object_or_404(self.get_base_queryset(), pk=pk)
        new_expense = services.duplicate_expense(expense, created_by=request.user)
        serializer = ExpenseDetailSerializer(new_expense, context={"request": request})
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ExpensePDFView(ExpenseQuerysetMixin, APIView):
    """GET /api/expenses/{id}/pdf/ -> a real, printable PDF (not a screenshot)."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get(self, request: Request, pk: int) -> HttpResponse:
        expense = generics.get_object_or_404(self.get_base_queryset(), pk=pk)
        pdf_bytes = render_expense_pdf(expense)
        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{expense.expense_number}.pdf"'
        return response
