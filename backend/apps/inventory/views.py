"""
Inventory views.

The Inventory list/stock-detail/movement-history endpoints are
deliberately read-only: ``StockMovement`` rows are never created directly
through a public API (spec §31/§63) — they only ever come from the
service-layer integration points in ``apps.inventory.services``, called
by Purchase Bill/Sales Invoice/Credit Note/Debit Note's own finalize/
record/cancel functions, or from Stock Adjustment's own record/cancel
views below. A user who wants to manually change stock uses a Stock
Adjustment, which *is* a normal create/record/cancel document like every
other one in this app.
"""

from datetime import date

from django.db.models import DecimalField, F, Max, QuerySet, Sum, Window
from django.utils.dateparse import parse_date
from rest_framework import filters, generics, permissions
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import HasCompany
from apps.items.models import Item

from . import services
from .models import StockAdjustment, StockMovement
from .serializers import (
    InventoryListSerializer,
    StockAdjustmentCreateUpdateSerializer,
    StockAdjustmentDetailSerializer,
    StockAdjustmentListSerializer,
    StockDetailSerializer,
    StockMovementSerializer,
)


def _parse_iso_date(raw: str | None) -> date | None:
    if not raw:
        return None
    return parse_date(raw)


# ---------------------------------------------------------------------------
# Inventory list / stock detail / movement history
# ---------------------------------------------------------------------------


class InventoryListView(generics.ListAPIView):
    """
    GET /api/inventory/ -> paginated, searchable, filterable list of
    track_inventory Items with their current stock figures.
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    serializer_class = InventoryListSerializer
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["name", "item_code"]
    ordering_fields = ["name", "current_stock", "minimum_stock_level"]
    ordering = ["name"]

    def get_queryset(self) -> QuerySet[Item]:
        queryset = (
            Item.objects.filter(company=self.request.user.company, track_inventory=True)
            .select_related("category", "unit")
            .annotate(last_movement_date=Max("stock_movements__movement_date"))
        )
        params = self.request.query_params

        category_id = params.get("category")
        if category_id and category_id.isdigit():
            queryset = queryset.filter(category_id=category_id)

        stock_status = params.get("stock_status", "").upper()
        if stock_status == "OUT_OF_STOCK":
            queryset = queryset.filter(current_stock__lte=0)
        elif stock_status == "LOW_STOCK":
            queryset = queryset.filter(
                current_stock__gt=0, current_stock__lte=F("minimum_stock_level")
            )
        elif stock_status == "IN_STOCK":
            queryset = queryset.filter(current_stock__gt=F("minimum_stock_level"))

        return queryset


class StockDetailView(generics.RetrieveAPIView):
    """GET /api/inventory/{item_id}/ -> the Stock Detail page's summary cards."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    serializer_class = StockDetailSerializer

    def get_queryset(self) -> QuerySet[Item]:
        return Item.objects.filter(
            company=self.request.user.company, track_inventory=True
        ).select_related("category", "unit")


class StockMovementListView(generics.ListAPIView):
    """
    GET /api/inventory/{item_id}/movements/ -> paginated movement history
    for one item, with a running balance computed via a window function
    (correct under pagination — see the serializer) so the frontend never
    has to compute it client-side.
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    serializer_class = StockMovementSerializer
    filter_backends = [filters.OrderingFilter]
    ordering_fields = ["movement_date", "created_at"]
    ordering = ["movement_date", "id"]

    def get_queryset(self) -> QuerySet[StockMovement]:
        item = generics.get_object_or_404(
            Item.objects.filter(company=self.request.user.company, track_inventory=True),
            pk=self.kwargs["item_id"],
        )
        queryset = StockMovement.objects.filter(
            company=self.request.user.company, item=item
        ).annotate(
            balance=Window(
                expression=Sum("quantity_change"),
                order_by=[F("movement_date").asc(), F("id").asc()],
                output_field=DecimalField(max_digits=14, decimal_places=3),
            )
        )

        params = self.request.query_params
        movement_type = params.get("movement_type", "").upper()
        if movement_type:
            queryset = queryset.filter(movement_type=movement_type)

        date_from = _parse_iso_date(params.get("date_from"))
        if date_from is not None:
            queryset = queryset.filter(movement_date__gte=date_from)

        date_to = _parse_iso_date(params.get("date_to"))
        if date_to is not None:
            queryset = queryset.filter(movement_date__lte=date_to)

        return queryset


# ---------------------------------------------------------------------------
# Stock Adjustments
# ---------------------------------------------------------------------------


class StockAdjustmentQuerysetMixin:
    request: Request

    def get_base_queryset(self) -> QuerySet[StockAdjustment]:
        return StockAdjustment.objects.filter(company=self.request.user.company).select_related(
            "created_by"
        )


class StockAdjustmentListCreateView(StockAdjustmentQuerysetMixin, generics.ListCreateAPIView):
    """
    GET  /api/stock-adjustments/   -> paginated, filterable list
    POST /api/stock-adjustments/   -> create a DRAFT adjustment for the current user's company
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["adjustment_number"]
    ordering_fields = ["adjustment_date", "created_at"]
    ordering = ["-adjustment_date", "-id"]

    def get_serializer_class(self):
        if self.request.method == "POST":
            return StockAdjustmentCreateUpdateSerializer
        return StockAdjustmentListSerializer

    def get_queryset(self) -> QuerySet[StockAdjustment]:
        queryset = self.get_base_queryset()
        params = self.request.query_params

        status_param = params.get("status", "").upper()
        if status_param:
            queryset = queryset.filter(status=status_param)

        reason_param = params.get("reason", "").upper()
        if reason_param:
            queryset = queryset.filter(reason=reason_param)

        date_from = _parse_iso_date(params.get("date_from"))
        if date_from is not None:
            queryset = queryset.filter(adjustment_date__gte=date_from)

        date_to = _parse_iso_date(params.get("date_to"))
        if date_to is not None:
            queryset = queryset.filter(adjustment_date__lte=date_to)

        return queryset

    def perform_create(self, serializer: StockAdjustmentCreateUpdateSerializer) -> None:
        serializer.save()


class StockAdjustmentDetailView(
    StockAdjustmentQuerysetMixin, generics.RetrieveUpdateDestroyAPIView
):
    """
    GET    /api/stock-adjustments/{id}/   -> full detail
    PUT    /api/stock-adjustments/{id}/   -> replace (DRAFT only)
    PATCH  /api/stock-adjustments/{id}/   -> partial update (DRAFT only)
    DELETE /api/stock-adjustments/{id}/   -> delete (DRAFT only — recorded adjustments are never
                                             physically deleted, see services.cancel_stock_adjustment)
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return StockAdjustmentCreateUpdateSerializer
        return StockAdjustmentDetailSerializer

    def get_queryset(self) -> QuerySet[StockAdjustment]:
        return self.get_base_queryset().prefetch_related("items", "items__item")

    def _require_draft(self, adjustment: StockAdjustment, action: str) -> None:
        if not adjustment.is_editable:
            raise ValidationError(
                {
                    "non_field_errors": [
                        f"Only draft stock adjustments can be {action}. Cancel this "
                        "adjustment instead."
                    ]
                }
            )

    def update(self, request: Request, *args, **kwargs) -> Response:
        self._require_draft(self.get_object(), "edited")
        return super().update(request, *args, **kwargs)

    def destroy(self, request: Request, *args, **kwargs) -> Response:
        self._require_draft(self.get_object(), "deleted")
        return super().destroy(request, *args, **kwargs)


class StockAdjustmentRecordView(StockAdjustmentQuerysetMixin, APIView):
    """POST /api/stock-adjustments/{id}/record/ -> DRAFT becomes RECORDED (creates stock movements)."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def post(self, request: Request, pk: int) -> Response:
        adjustment = generics.get_object_or_404(self.get_base_queryset(), pk=pk)
        try:
            services.record_stock_adjustment(adjustment, created_by=request.user)
        except services.InventoryError as exc:
            raise ValidationError(exc.errors) from exc
        return Response(
            StockAdjustmentDetailSerializer(adjustment, context={"request": request}).data
        )


class StockAdjustmentCancelView(StockAdjustmentQuerysetMixin, APIView):
    """POST /api/stock-adjustments/{id}/cancel/ -> RECORDED becomes CANCELLED (reverses stock movements)."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def post(self, request: Request, pk: int) -> Response:
        adjustment = generics.get_object_or_404(self.get_base_queryset(), pk=pk)
        try:
            services.cancel_stock_adjustment(adjustment)
        except services.InventoryError as exc:
            raise ValidationError(exc.errors) from exc
        return Response(
            StockAdjustmentDetailSerializer(adjustment, context={"request": request}).data
        )
