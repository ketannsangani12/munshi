from django.contrib import admin

from .models import PurchaseBill, PurchaseBillItem


class PurchaseBillItemInline(admin.TabularInline):
    model = PurchaseBillItem
    extra = 0
    readonly_fields = [
        "item",
        "item_name",
        "item_code",
        "quantity",
        "rate",
        "discount_amount",
        "taxable_amount",
        "gst_rate",
        "tax_amount",
        "line_total",
    ]
    can_delete = False


@admin.register(PurchaseBill)
class PurchaseBillAdmin(admin.ModelAdmin):
    list_display = [
        "bill_number",
        "company",
        "party",
        "bill_date",
        "due_date",
        "total_amount",
        "paid_amount",
        "status",
    ]
    list_filter = ["status", "tax_mode", "company"]
    search_fields = ["bill_number", "party__name"]
    readonly_fields = [
        "bill_number",
        "subtotal",
        "item_discount",
        "invoice_discount",
        "taxable_amount",
        "cgst_amount",
        "sgst_amount",
        "igst_amount",
        "tax_amount",
        "round_off",
        "total_amount",
        "created_at",
        "updated_at",
    ]
    inlines = [PurchaseBillItemInline]
