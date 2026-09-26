from django.contrib import admin

from .models import Party


@admin.register(Party)
class PartyAdmin(admin.ModelAdmin):
    list_display = [
        "name",
        "company",
        "party_type",
        "phone",
        "opening_balance",
        "opening_balance_type",
        "is_active",
        "created_at",
    ]
    list_filter = ["party_type", "is_active", "company"]
    search_fields = ["name", "contact_person", "phone", "email", "gstin", "pan"]
    readonly_fields = ["created_at", "updated_at"]
