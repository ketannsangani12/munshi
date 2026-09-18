"""
Item / ItemCategory / Unit serializers.

Range/format validation that's declared once as validators on the model
fields (apps/items/models.py) is picked up automatically by these
``ModelSerializer``s and not repeated here. ``company`` is deliberately
never a serializer field on any of the three models: it is always set
server-side from the authenticated user (see apps.items.views).

``category``/``unit`` on the item write serializer are re-scoped to the
current company in ``__init__`` so a client can never attach an item to
another company's category or unit by guessing its id (IDOR).
"""

from typing import Any

from rest_framework import serializers

from .models import Item, ItemCategory, Unit

# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------

CATEGORY_WRITABLE_FIELDS = ["name", "description", "is_active"]


class ItemCategoryListSerializer(serializers.ModelSerializer):
    class Meta:
        model = ItemCategory
        fields = ["id", *CATEGORY_WRITABLE_FIELDS]
        read_only_fields = fields


class ItemCategoryCreateUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = ItemCategory
        fields = CATEGORY_WRITABLE_FIELDS

    def validate_name(self, value: str) -> str:
        value = value.strip()
        if not value:
            raise serializers.ValidationError("This field is required.")

        request = self.context.get("request")
        company = getattr(getattr(request, "user", None), "company", None)
        queryset = ItemCategory.objects.filter(company=company, name=value)
        if self.instance is not None:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("A category with this name already exists.")

        return value

    def to_representation(self, instance: ItemCategory) -> dict:
        return ItemCategoryListSerializer(instance, context=self.context).data


# ---------------------------------------------------------------------------
# Units
# ---------------------------------------------------------------------------

UNIT_WRITABLE_FIELDS = ["name", "short_name", "is_active"]


class UnitListSerializer(serializers.ModelSerializer):
    class Meta:
        model = Unit
        fields = ["id", *UNIT_WRITABLE_FIELDS]
        read_only_fields = fields


class UnitCreateUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Unit
        fields = UNIT_WRITABLE_FIELDS

    def validate_name(self, value: str) -> str:
        value = value.strip()
        if not value:
            raise serializers.ValidationError("This field is required.")

        request = self.context.get("request")
        company = getattr(getattr(request, "user", None), "company", None)
        queryset = Unit.objects.filter(company=company, name=value)
        if self.instance is not None:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("A unit with this name already exists.")

        return value

    def validate_short_name(self, value: str) -> str:
        value = value.strip()
        if not value:
            raise serializers.ValidationError("This field is required.")
        return value

    def to_representation(self, instance: Unit) -> dict:
        return UnitListSerializer(instance, context=self.context).data


# ---------------------------------------------------------------------------
# Items
# ---------------------------------------------------------------------------

ITEM_WRITABLE_FIELDS = [
    "name",
    "item_code",
    "item_type",
    "category",
    "unit",
    "hsn_sac",
    "gst_rate",
    "sale_price",
    "purchase_price",
    "opening_stock",
    "opening_stock_rate",
    "description",
    "is_active",
]


class ItemListSerializer(serializers.ModelSerializer):
    """Lean representation for the items table."""

    item_type_display = serializers.CharField(source="get_item_type_display", read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)
    unit_name = serializers.CharField(source="unit.name", read_only=True)

    class Meta:
        model = Item
        fields = [
            "id",
            "name",
            "item_code",
            "item_type",
            "item_type_display",
            "category",
            "category_name",
            "unit",
            "unit_name",
            "sale_price",
            "purchase_price",
            "gst_rate",
            "is_active",
        ]
        read_only_fields = fields


class ItemDetailSerializer(serializers.ModelSerializer):
    """Full representation for the item detail page."""

    item_type_display = serializers.CharField(source="get_item_type_display", read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)
    unit_name = serializers.CharField(source="unit.name", read_only=True)

    class Meta:
        model = Item
        fields = [
            "id",
            "name",
            "item_code",
            "item_type",
            "item_type_display",
            "category",
            "category_name",
            "unit",
            "unit_name",
            "hsn_sac",
            "gst_rate",
            "sale_price",
            "purchase_price",
            "opening_stock",
            "opening_stock_rate",
            "description",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class ItemCreateUpdateSerializer(serializers.ModelSerializer):
    """
    Validates create/update payloads. ``company`` is injected by the view,
    never accepted here. The response after a successful create/update
    reuses ``ItemDetailSerializer`` so callers always get the full object
    back (including computed display fields) without duplicating the field
    list.
    """

    class Meta:
        model = Item
        fields = ITEM_WRITABLE_FIELDS

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        company = getattr(getattr(request, "user", None), "company", None)
        if company is not None:
            # Scope the choices to the current company so an id belonging
            # to another company is never a valid choice (IDOR guard).
            self.fields["category"].queryset = ItemCategory.objects.filter(company=company)
            self.fields["unit"].queryset = Unit.objects.filter(company=company)

    def validate_name(self, value: str) -> str:
        value = value.strip()
        if not value:
            raise serializers.ValidationError("This field is required.")
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        self._validate_item_code_unique(attrs)
        self._validate_service_item_has_no_opening_stock(attrs)
        return attrs

    def _validate_item_code_unique(self, attrs: dict[str, Any]) -> None:
        item_code = attrs.get("item_code", getattr(self.instance, "item_code", ""))
        if not item_code:
            return

        request = self.context.get("request")
        company = getattr(getattr(request, "user", None), "company", None)
        queryset = Item.objects.filter(company=company, item_code=item_code)
        if self.instance is not None:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError(
                {"item_code": ["An item with this code already exists."]}
            )

    def _validate_service_item_has_no_opening_stock(self, attrs: dict[str, Any]) -> None:
        item_type = attrs.get("item_type", getattr(self.instance, "item_type", None))
        if item_type != Item.ItemType.SERVICE:
            return

        opening_stock = attrs.get("opening_stock", getattr(self.instance, "opening_stock", 0))
        if opening_stock:
            raise serializers.ValidationError(
                {"opening_stock": ["Service items cannot have opening stock."]}
            )

    def to_representation(self, instance: Item) -> dict:
        return ItemDetailSerializer(instance, context=self.context).data
