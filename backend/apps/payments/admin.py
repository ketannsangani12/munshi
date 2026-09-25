from django.contrib import admin

from .models import PaymentIn, PaymentInAllocation, PaymentOut, PaymentOutAllocation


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


class PaymentOutAllocationInline(admin.TabularInline):
    model = PaymentOutAllocation
    extra = 0
    readonly_fields = ["purchase_bill", "amount"]
    can_delete = False


@admin.register(PaymentOut)
class PaymentOutAdmin(admin.ModelAdmin):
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
    inlines = [PaymentOutAllocationInline]
