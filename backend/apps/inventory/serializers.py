"""
Inventory serializers — the Inventory list/detail/movement-history side is
read-only (StockMovement rows are never created directly by a client, see
the module docstring on views.py); Stock Adjustment serializers follow the
same create/update pattern as every other multi-line document in this
app (Credit Note, Debit Note, ...), just with quantities only — no GST/
money calculation at all.
"""

from decimal import Decimal
from typing import Any

from django.db import transaction
from django.db.models import Sum
from rest_framework import serializers

from apps.items.models import Item

from . import services
from .models import StockAdjustment, StockAdjustmentItem, StockMovement

# ---------------------------------------------------------------------------
# Inventory list / stock detail
# ---------------------------------------------------------------------------


class InventoryListSerializer(serializers.ModelSerializer):
    """
    One row of ``GET /api/inventory/`` — a ``track_inventory`` Item with
    its cached stock figures. ``last_movement_date`` is expected to be
    annotated onto the queryset (see views.py) rather than computed here,
    to avoid a per-row query.
    """

    category_name = serializers.CharField(source="category.name", read_only=True)
    unit_name = serializers.CharField(source="unit.name", read_only=True)
    stock_status = serializers.SerializerMethodField()
    last_movement_date = serializers.DateField(read_only=True, allow_null=True)

    class Meta:
        model = Item
        fields = [
            "id",
            "name",
            "item_code",
            "category_name",
            "unit_name",
            "current_stock",
            "minimum_stock_level",
            "stock_status",
            "last_movement_date",
        ]
        read_only_fields = fields

    def get_stock_status(self, item: Item) -> str:
        if item.current_stock <= 0:
            return "OUT_OF_STOCK"
        if item.current_stock <= item.minimum_stock_level:
            return "LOW_STOCK"
        return "IN_STOCK"


class StockDetailSerializer(serializers.ModelSerializer):
    """
    ``GET /api/inventory/{item_id}/`` — the summary cards on the Stock
    Detail page (spec §28): current/minimum stock plus total stock in/out
    across the item's entire history.
    """

    category_name = serializers.CharField(source="category.name", read_only=True)
    unit_name = serializers.CharField(source="unit.name", read_only=True)
    stock_status = serializers.SerializerMethodField()
    total_stock_in = serializers.SerializerMethodField()
    total_stock_out = serializers.SerializerMethodField()

    class Meta:
        model = Item
        fields = [
            "id",
            "name",
            "item_code",
            "category_name",
            "unit_name",
            "current_stock",
            "minimum_stock_level",
            "stock_status",
            "total_stock_in",
            "total_stock_out",
        ]
        read_only_fields = fields

    def get_stock_status(self, item: Item) -> str:
        if item.current_stock <= 0:
            return "OUT_OF_STOCK"
        if item.current_stock <= item.minimum_stock_level:
            return "LOW_STOCK"
        return "IN_STOCK"

    def get_total_stock_in(self, item: Item) -> Decimal:
        total = item.stock_movements.filter(quantity_change__gt=0).aggregate(
            total=Sum("quantity_change")
        )["total"]
        return total or Decimal("0.000")

    def get_total_stock_out(self, item: Item) -> Decimal:
        total = item.stock_movements.filter(quantity_change__lt=0).aggregate(
            total=Sum("quantity_change")
        )["total"]
        return abs(total) if total else Decimal("0.000")


class StockMovementSerializer(serializers.ModelSerializer):
    """One row of an item's movement history, including the running balance annotated in views.py."""

    movement_type_display = serializers.CharField(
        source="get_movement_type_display", read_only=True
    )
    reference_type_display = serializers.CharField(
        source="get_reference_type_display", read_only=True
    )
    quantity_in = serializers.SerializerMethodField()
    quantity_out = serializers.SerializerMethodField()
    balance = serializers.DecimalField(max_digits=14, decimal_places=3, read_only=True)

    class Meta:
        model = StockMovement
        fields = [
            "id",
            "movement_date",
            "movement_type",
            "movement_type_display",
            "reference_type",
            "reference_type_display",
            "reference_id",
            "reference_number",
            "quantity_change",
            "quantity_in",
            "quantity_out",
            "balance",
            "notes",
            "created_at",
        ]
        read_only_fields = fields

    def get_quantity_in(self, movement: StockMovement) -> Decimal:
        return movement.quantity_change if movement.quantity_change > 0 else Decimal("0.000")

    def get_quantity_out(self, movement: StockMovement) -> Decimal:
        return abs(movement.quantity_change) if movement.quantity_change < 0 else Decimal("0.000")


# ---------------------------------------------------------------------------
# Stock Adjustments
# ---------------------------------------------------------------------------


class StockAdjustmentItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = StockAdjustmentItem
        fields = [
            "id",
            "item",
            "item_name",
            "item_code",
            "unit_name",
            "adjustment_type",
            "quantity",
            "notes",
            "sort_order",
        ]
        read_only_fields = fields


class StockAdjustmentItemInputSerializer(serializers.Serializer):
    """One line's input — snapshots are derived server-side, same pattern as every other line-item input serializer."""

    item = serializers.PrimaryKeyRelatedField(queryset=Item.objects.none())
    adjustment_type = serializers.ChoiceField(choices=StockAdjustmentItem.AdjustmentType.choices)
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, min_value=Decimal("0.001"))
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class StockAdjustmentListSerializer(serializers.ModelSerializer):
    reason_display = serializers.CharField(source="get_reason_display", read_only=True)
    created_by_name = serializers.CharField(source="created_by.name", read_only=True, default="")
    item_count = serializers.IntegerField(source="items.count", read_only=True)

    class Meta:
        model = StockAdjustment
        fields = [
            "id",
            "adjustment_number",
            "adjustment_date",
            "reason",
            "reason_display",
            "item_count",
            "status",
            "created_by_name",
        ]
        read_only_fields = fields


class StockAdjustmentDetailSerializer(serializers.ModelSerializer):
    reason_display = serializers.CharField(source="get_reason_display", read_only=True)
    items = StockAdjustmentItemSerializer(many=True, read_only=True)
    created_by_name = serializers.CharField(source="created_by.name", read_only=True, default="")

    class Meta:
        model = StockAdjustment
        fields = [
            "id",
            "adjustment_number",
            "adjustment_date",
            "reason",
            "reason_display",
            "notes",
            "status",
            "items",
            "created_by_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class StockAdjustmentCreateUpdateSerializer(serializers.ModelSerializer):
    items = StockAdjustmentItemInputSerializer(many=True)

    class Meta:
        model = StockAdjustment
        fields = ["adjustment_date", "reason", "notes", "items"]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        company = getattr(getattr(request, "user", None), "company", None)
        if company is not None:
            # Only inventory-tracked items are ever valid on an adjustment
            # line — adjusting a non-tracked item's stock is meaningless.
            self.fields["items"].child.fields["item"].queryset = Item.objects.filter(
                company=company, track_inventory=True
            )

    def validate_items(self, value: list[dict]) -> list[dict]:
        if not value:
            raise serializers.ValidationError("Add at least one item.")
        return value

    def _build_lines(self, items_data: list[dict[str, Any]]) -> list[dict[str, Any]]:
        lines = []
        for entry in items_data:
            item: Item = entry["item"]
            lines.append(
                {
                    "item": item,
                    "item_name": item.name,
                    "item_code": item.item_code,
                    "unit_name": item.unit.name if item.unit_id else "",
                    "adjustment_type": entry["adjustment_type"],
                    "quantity": entry["quantity"],
                    "notes": entry.get("notes", ""),
                }
            )
        return lines

    def create(self, validated_data: dict[str, Any]) -> StockAdjustment:
        items_data = validated_data.pop("items")
        request = self.context["request"]
        company = request.user.company

        with transaction.atomic():
            adjustment = StockAdjustment.objects.create(
                company=company,
                adjustment_number=services.generate_adjustment_number(company),
                created_by=request.user,
                **validated_data,
            )
            lines = self._build_lines(items_data)
            StockAdjustmentItem.objects.bulk_create(
                [
                    StockAdjustmentItem(adjustment=adjustment, sort_order=index, **line)
                    for index, line in enumerate(lines)
                ]
            )
        return adjustment

    def update(self, instance: StockAdjustment, validated_data: dict[str, Any]) -> StockAdjustment:
        items_data = validated_data.pop("items")
        with transaction.atomic():
            for attr, value in validated_data.items():
                setattr(instance, attr, value)
            instance.save()

            instance.items.all().delete()
            lines = self._build_lines(items_data)
            StockAdjustmentItem.objects.bulk_create(
                [
                    StockAdjustmentItem(adjustment=instance, sort_order=index, **line)
                    for index, line in enumerate(lines)
                ]
            )
        return instance

    def to_representation(self, instance: StockAdjustment) -> dict:
        return StockAdjustmentDetailSerializer(instance, context=self.context).data
