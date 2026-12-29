from django.db.models import QuerySet
from django.db.models.deletion import ProtectedError
from rest_framework import filters, generics, permissions, status
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from apps.common.permissions import HasCompany

from . import services
from .models import Item, ItemCategory, Unit
from .serializers import (
    ItemCategoryCreateUpdateSerializer,
    ItemCategoryListSerializer,
    ItemCreateUpdateSerializer,
    ItemDetailSerializer,
    ItemListSerializer,
    UnitCreateUpdateSerializer,
    UnitListSerializer,
)

TRUE_VALUES = {"true", "1", "yes"}
FALSE_VALUES = {"false", "0", "no"}


def parse_bool(raw: str | None) -> bool | None:
    if raw is None:
        return None
    lowered = raw.lower()
    if lowered in TRUE_VALUES:
        return True
    if lowered in FALSE_VALUES:
        return False
    return None


# ---------------------------------------------------------------------------
# Items
# ---------------------------------------------------------------------------


class ItemQuerysetMixin:
    """Shared queryset scoping for every item view: tenant isolation is non-negotiable."""

    request: Request

    def get_base_queryset(self) -> QuerySet[Item]:
        # Scoped to the authenticated user's company — never trusts any
        # company/item id supplied by the client. An item belonging to a
        # different company simply doesn't exist from this queryset's point
        # of view, so a mismatched id 404s instead of leaking its existence.
        return Item.objects.filter(company=self.request.user.company).select_related(
            "category", "unit"
        )


class ItemListCreateView(ItemQuerysetMixin, generics.ListCreateAPIView):
    """
    GET  /api/items/   -> paginated, searchable, filterable list
    POST /api/items/   -> create an item for the current user's company
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["name", "item_code", "hsn_sac"]
    ordering_fields = ["name", "created_at", "sale_price", "purchase_price"]
    ordering = ["name"]

    def get_serializer_class(self):
        if self.request.method == "POST":
            return ItemCreateUpdateSerializer
        return ItemListSerializer

    def get_queryset(self) -> QuerySet[Item]:
        queryset = self.get_base_queryset()

        item_type = self.request.query_params.get("item_type")
        if item_type:
            queryset = queryset.filter(item_type=item_type.upper())

        category_id = self.request.query_params.get("category")
        if category_id and category_id.isdigit():
            queryset = queryset.filter(category_id=category_id)

        is_active = parse_bool(self.request.query_params.get("is_active"))
        if is_active is not None:
            queryset = queryset.filter(is_active=is_active)

        track_inventory = parse_bool(self.request.query_params.get("track_inventory"))
        if track_inventory is not None:
            queryset = queryset.filter(track_inventory=track_inventory)

        return queryset

    def perform_create(self, serializer: ItemCreateUpdateSerializer) -> None:
        serializer.save(company=self.request.user.company)


class ItemDetailView(ItemQuerysetMixin, generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/items/{id}/   -> full item detail
    PUT    /api/items/{id}/   -> replace
    PATCH  /api/items/{id}/   -> partial update (e.g. activate/deactivate)
    DELETE /api/items/{id}/   -> hard delete, only if the item has no transactions
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return ItemCreateUpdateSerializer
        return ItemDetailSerializer

    def get_queryset(self) -> QuerySet[Item]:
        return self.get_base_queryset()

    def destroy(self, request: Request, *args, **kwargs) -> Response:
        item = self.get_object()
        if services.item_has_transactions(item):
            raise ValidationError(
                {
                    "non_field_errors": [
                        "This item has transactions and cannot be deleted. Deactivate it instead."
                    ]
                }
            )
        item.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------


class ItemCategoryQuerysetMixin:
    request: Request

    def get_base_queryset(self) -> QuerySet[ItemCategory]:
        return ItemCategory.objects.filter(company=self.request.user.company)


class ItemCategoryListCreateView(ItemCategoryQuerysetMixin, generics.ListCreateAPIView):
    """GET/POST /api/items/categories/"""

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    filter_backends = [filters.OrderingFilter]
    ordering_fields = ["name", "created_at"]
    ordering = ["name"]

    def get_serializer_class(self):
        if self.request.method == "POST":
            return ItemCategoryCreateUpdateSerializer
        return ItemCategoryListSerializer

    def get_queryset(self) -> QuerySet[ItemCategory]:
        queryset = self.get_base_queryset()
        is_active = parse_bool(self.request.query_params.get("is_active"))
        if is_active is not None:
            queryset = queryset.filter(is_active=is_active)
        return queryset

    def perform_create(self, serializer: ItemCategoryCreateUpdateSerializer) -> None:
        serializer.save(company=self.request.user.company)


class ItemCategoryDetailView(ItemCategoryQuerysetMixin, generics.RetrieveUpdateDestroyAPIView):
    """GET/PUT/PATCH/DELETE /api/items/categories/{id}/"""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return ItemCategoryCreateUpdateSerializer
        return ItemCategoryListSerializer

    def get_queryset(self) -> QuerySet[ItemCategory]:
        return self.get_base_queryset()

    def destroy(self, request: Request, *args, **kwargs) -> Response:
        category = self.get_object()
        if services.category_in_use(category):
            raise ValidationError(
                {
                    "non_field_errors": [
                        "This category is used by one or more items and cannot be deleted. "
                        "Deactivate it instead."
                    ]
                }
            )
        category.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Units
# ---------------------------------------------------------------------------


class UnitQuerysetMixin:
    request: Request

    def get_base_queryset(self) -> QuerySet[Unit]:
        return Unit.objects.filter(company=self.request.user.company)


class UnitListCreateView(UnitQuerysetMixin, generics.ListCreateAPIView):
    """GET/POST /api/items/units/"""

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    filter_backends = [filters.OrderingFilter]
    ordering_fields = ["name", "created_at"]
    ordering = ["name"]

    def get_serializer_class(self):
        if self.request.method == "POST":
            return UnitCreateUpdateSerializer
        return UnitListSerializer

    def get_queryset(self) -> QuerySet[Unit]:
        queryset = self.get_base_queryset()
        is_active = parse_bool(self.request.query_params.get("is_active"))
        if is_active is not None:
            queryset = queryset.filter(is_active=is_active)
        return queryset

    def perform_create(self, serializer: UnitCreateUpdateSerializer) -> None:
        serializer.save(company=self.request.user.company)


class UnitDetailView(UnitQuerysetMixin, generics.RetrieveUpdateDestroyAPIView):
    """GET/PUT/PATCH/DELETE /api/items/units/{id}/"""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return UnitCreateUpdateSerializer
        return UnitListSerializer

    def get_queryset(self) -> QuerySet[Unit]:
        return self.get_base_queryset()

    def destroy(self, request: Request, *args, **kwargs) -> Response:
        unit = self.get_object()
        if services.unit_in_use(unit):
            raise ValidationError(
                {
                    "non_field_errors": [
                        "This unit is used by one or more items and cannot be deleted. "
                        "Deactivate it instead."
                    ]
                }
            )
        try:
            unit.delete()
        except ProtectedError as error:
            raise ValidationError(
                {"non_field_errors": ["This unit has linked records. Deactivate it instead."]}
            ) from error
        return Response(status=status.HTTP_204_NO_CONTENT)
