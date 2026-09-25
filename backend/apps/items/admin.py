from django.contrib import admin

from .models import Item, ItemCategory, Unit


@admin.register(ItemCategory)
class ItemCategoryAdmin(admin.ModelAdmin):
    list_display = ["name", "company", "is_active", "created_at"]
    list_filter = ["is_active", "company"]
    search_fields = ["name"]
    readonly_fields = ["created_at", "updated_at"]


@admin.register(Unit)
class UnitAdmin(admin.ModelAdmin):
    list_display = ["name", "short_name", "company", "is_active", "created_at"]
    list_filter = ["is_active", "company"]
    search_fields = ["name", "short_name"]
    readonly_fields = ["created_at", "updated_at"]


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = [
        "name",
        "item_code",
        "company",
        "item_type",
        "category",
        "unit",
        "sale_price",
        "track_inventory",
        "current_stock",
        "is_active",
    ]
    list_filter = ["item_type", "track_inventory", "is_active", "company", "category"]
    search_fields = ["name", "item_code", "hsn_sac"]
    readonly_fields = ["created_at", "updated_at", "current_stock"]
    autocomplete_fields = ["category", "unit"]
