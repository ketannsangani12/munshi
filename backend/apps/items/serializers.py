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

``current_stock`` is deliberately absent from ``ITEM_WRITABLE_FIELDS`` —
it's a cache of the ``apps.inventory`` movement ledger, never directly
editable (see that field's docstring on the model). ``ItemCreateUpdateSerializer``
calls ``apps.inventory.services.set_opening_stock`` after every save where
``track_inventory`` is on, so opening-stock changes always go through that
service's own safety checks (see docs/INVENTORY_MODULE.md) rather than
silently writing ``opening_stock`` with no ledger effect.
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
    "track_inventory",
    "opening_stock",
    "opening_stock_rate",
    "opening_stock_date",
    "minimum_stock_level",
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
            "track_inventory",
            "current_stock",
            "minimum_stock_level",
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
            "track_inventory",
            "opening_stock",
            "opening_stock_rate",
            "opening_stock_date",
            "minimum_stock_level",
            "current_stock",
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
        self._validate_service_item_does_not_track_inventory(attrs)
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

    def _validate_service_item_does_not_track_inventory(self, attrs: dict[str, Any]) -> None:
        item_type = attrs.get("item_type", getattr(self.instance, "item_type", None))
        if item_type != Item.ItemType.SERVICE:
            return

        track_inventory = attrs.get(
            "track_inventory", getattr(self.instance, "track_inventory", False)
        )
        if track_inventory:
            raise serializers.ValidationError(
                {"track_inventory": ["Service items cannot track inventory."]}
            )

    def create(self, validated_data: dict[str, Any]) -> Item:
        item = super().create(validated_data)
        self._sync_opening_stock(item)
        return item

    def update(self, instance: Item, validated_data: dict[str, Any]) -> Item:
        item = super().update(instance, validated_data)
        self._sync_opening_stock(item)
        return item

    def _sync_opening_stock(self, item: Item) -> None:
        """
        Whenever the item tracks inventory, hand ``opening_stock``/
        ``opening_stock_date`` to ``apps.inventory.services.set_opening_stock``
        so the OPENING_STOCK movement (and cached ``current_stock``) stay
        consistent with it — that service is the one place allowed to
        decide whether the change is safe (see its own docstring) or must
        be rejected in favor of a Stock Adjustment.
        """
        if not item.track_inventory:
            return

        from apps.inventory.services import InventoryError, set_opening_stock

        request = self.context.get("request")
        user = getattr(request, "user", None)
        try:
            set_opening_stock(
                item,
                quantity=item.opening_stock,
                as_of_date=item.opening_stock_date,
                created_by=user,
            )
        except InventoryError as exc:
            raise serializers.ValidationError(exc.errors) from exc

    def to_representation(self, instance: Item) -> dict:
        return ItemDetailSerializer(instance, context=self.context).data
