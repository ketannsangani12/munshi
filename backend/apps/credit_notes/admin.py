from django.contrib import admin

from .models import CreditNote, CreditNoteAdjustment, CreditNoteItem


class CreditNoteItemInline(admin.TabularInline):
    model = CreditNoteItem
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


class CreditNoteAdjustmentInline(admin.TabularInline):
    model = CreditNoteAdjustment
    extra = 0
    readonly_fields = ["sales_invoice", "adjusted_amount"]
    can_delete = False


@admin.register(CreditNote)
class CreditNoteAdmin(admin.ModelAdmin):
    list_display = [
        "credit_note_number",
        "company",
        "party",
        "sales_invoice",
        "credit_note_date",
        "total_amount",
        "adjusted_amount",
        "status",
    ]
    list_filter = ["status", "reason", "tax_mode", "company"]
    search_fields = ["credit_note_number", "party__name", "sales_invoice__invoice_number"]
    readonly_fields = [
        "credit_note_number",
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
        "adjusted_amount",
        "created_at",
        "updated_at",
    ]
    inlines = [CreditNoteItemInline, CreditNoteAdjustmentInline]
