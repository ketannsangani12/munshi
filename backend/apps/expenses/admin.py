from django.contrib import admin

from .models import Expense, ExpenseCategory


@admin.register(ExpenseCategory)
class ExpenseCategoryAdmin(admin.ModelAdmin):
    list_display = ["name", "company", "is_active"]
    list_filter = ["is_active", "company"]
    search_fields = ["name"]


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = [
        "expense_number",
        "company",
        "category",
        "party",
        "expense_date",
        "amount",
        "total_amount",
        "status",
    ]
    list_filter = ["status", "payment_mode", "gst_applicable", "company"]
    search_fields = ["expense_number", "description", "reference_number", "party__name"]
    readonly_fields = [
        "expense_number",
        "taxable_amount",
        "cgst_amount",
        "sgst_amount",
        "igst_amount",
        "tax_amount",
        "total_amount",
        "created_at",
        "updated_at",
    ]
