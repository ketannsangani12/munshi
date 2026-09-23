from django.contrib import admin

from .models import PaymentTerm


@admin.register(PaymentTerm)
class PaymentTermAdmin(admin.ModelAdmin):
    list_display = ["name", "company", "days", "is_default", "is_active"]
    list_filter = ["is_default", "is_active", "company"]
    search_fields = ["name"]
    readonly_fields = ["created_at", "updated_at"]
