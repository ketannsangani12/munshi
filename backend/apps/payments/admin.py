from django.contrib import admin

from .models import PaymentIn, PaymentInAllocation


class PaymentInAllocationInline(admin.TabularInline):
    model = PaymentInAllocation
    extra = 0
    readonly_fields = ["invoice", "amount"]
    can_delete = False


@admin.register(PaymentIn)
class PaymentInAdmin(admin.ModelAdmin):
    list_display = [
        "payment_number",
        "company",
        "party",
        "payment_date",
        "amount",
        "payment_mode",
        "status",
    ]
    list_filter = ["status", "payment_mode", "company"]
    search_fields = ["payment_number", "party__name", "reference_number"]
    readonly_fields = ["payment_number", "created_at", "updated_at"]
    inlines = [PaymentInAllocationInline]
