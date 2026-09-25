from django.contrib import admin

from .models import StockAdjustment, StockAdjustmentItem, StockMovement


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = [
        "item_name",
        "company",
        "movement_date",
        "movement_type",
        "quantity_change",
        "reference_number",
    ]
    list_filter = ["movement_type", "reference_type", "company"]
    search_fields = ["item_name", "item_code", "reference_number"]
    readonly_fields = [field.name for field in StockMovement._meta.fields]

    def has_add_permission(self, request) -> bool:
        # Stock movements are only ever created through apps.inventory.services
        # — see the module docstring on views.py.
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


class StockAdjustmentItemInline(admin.TabularInline):
    model = StockAdjustmentItem
    extra = 0
    readonly_fields = ["item", "item_name", "item_code", "adjustment_type", "quantity"]
    can_delete = False


@admin.register(StockAdjustment)
class StockAdjustmentAdmin(admin.ModelAdmin):
    list_display = ["adjustment_number", "company", "adjustment_date", "reason", "status"]
    list_filter = ["status", "reason", "company"]
    search_fields = ["adjustment_number"]
    readonly_fields = ["adjustment_number", "created_at", "updated_at"]
    inlines = [StockAdjustmentItemInline]
