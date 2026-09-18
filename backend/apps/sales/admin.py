from django.contrib import admin

from .models import SalesInvoice, SalesInvoiceItem


class SalesInvoiceItemInline(admin.TabularInline):
    model = SalesInvoiceItem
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
        "amount",
    ]
    can_delete = False


@admin.register(SalesInvoice)
class SalesInvoiceAdmin(admin.ModelAdmin):
    list_display = [
        "invoice_number",
        "company",
        "party",
        "invoice_date",
        "due_date",
        "grand_total",
        "paid_amount",
        "status",
    ]
    list_filter = ["status", "tax_mode", "company"]
    search_fields = ["invoice_number", "party__name"]
    readonly_fields = [
        "invoice_number",
        "subtotal",
        "discount_amount",
        "taxable_amount",
        "cgst_amount",
        "sgst_amount",
        "igst_amount",
        "tax_amount",
        "grand_total",
        "created_at",
        "updated_at",
    ]
    inlines = [SalesInvoiceItemInline]
