from django.contrib import admin

from .models import BankAccount


@admin.register(BankAccount)
class BankAccountAdmin(admin.ModelAdmin):
    list_display = [
        "account_name",
        "company",
        "account_type",
        "bank_name",
        "opening_balance",
        "is_active",
        "created_at",
    ]
    list_filter = ["account_type", "is_active", "company"]
    search_fields = ["account_name", "bank_name", "account_number"]
    readonly_fields = ["created_at", "updated_at"]
