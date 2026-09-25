from django.contrib import admin

from .models import DebitNote, DebitNoteAdjustment, DebitNoteItem


class DebitNoteItemInline(admin.TabularInline):
    model = DebitNoteItem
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


class DebitNoteAdjustmentInline(admin.TabularInline):
    model = DebitNoteAdjustment
    extra = 0
    readonly_fields = ["purchase_bill", "adjusted_amount"]
    can_delete = False


@admin.register(DebitNote)
class DebitNoteAdmin(admin.ModelAdmin):
    list_display = [
        "debit_note_number",
        "company",
        "party",
        "purchase_bill",
        "debit_note_date",
        "total_amount",
        "adjusted_amount",
        "status",
    ]
    list_filter = ["status", "reason", "tax_mode", "company"]
    search_fields = ["debit_note_number", "party__name", "purchase_bill__bill_number"]
    readonly_fields = [
        "debit_note_number",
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
    inlines = [DebitNoteItemInline, DebitNoteAdjustmentInline]
