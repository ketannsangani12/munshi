"""
Expense serializers — mirrors ``apps.purchases.serializers``/
``apps.items.serializers`` closely.

``ExpenseCreateUpdateSerializer`` accepts only *inputs* (date, category,
optional party, description, payment mode, GST toggle/mode/rate, amount,
reference number, notes). It never accepts any computed financial field
(taxable_amount, CGST/SGST/IGST, tax_amount, total_amount) from the
client — every one of those is recalculated server-side by
``apps.expenses.services.apply_calculated_totals``. Same "never trust
totals sent by React" rule as every other financial module here.

``category``/``party`` choices are re-scoped to the current company (and,
for ``party``, to SUPPLIER/BOTH types only) in ``__init__`` — an id
belonging to another company, or a customer-only party, is never a valid
choice.
"""

from typing import Any

from django.db import transaction
from rest_framework import serializers

from apps.banking import services as banking_services
from apps.banking.models import BankAccount
from apps.banking.serializers import BankAccountBriefSerializer
from apps.parties.models import Party

from . import services
from .models import Expense, ExpenseCategory

# ---------------------------------------------------------------------------
# Category
# ---------------------------------------------------------------------------

CATEGORY_WRITABLE_FIELDS = ["name", "description", "is_active"]


class ExpenseCategoryListSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExpenseCategory
        fields = ["id", *CATEGORY_WRITABLE_FIELDS]
        read_only_fields = fields


class ExpenseCategoryCreateUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExpenseCategory
        fields = CATEGORY_WRITABLE_FIELDS

    def validate_name(self, value: str) -> str:
        value = value.strip()
        if not value:
            raise serializers.ValidationError("This field is required.")

        request = self.context.get("request")
        company = getattr(getattr(request, "user", None), "company", None)
        queryset = ExpenseCategory.objects.filter(company=company, name=value)
        if self.instance is not None:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("A category with this name already exists.")

        return value

    def to_representation(self, instance: ExpenseCategory) -> dict:
        return ExpenseCategoryListSerializer(instance, context=self.context).data


class ExpenseCategorySummarySerializer(serializers.ModelSerializer):
    """Read-only category summary embedded in expense responses."""

    class Meta:
        model = ExpenseCategory
        fields = ["id", "name"]
        read_only_fields = fields


# ---------------------------------------------------------------------------
# Read-only party summary embedded in expense responses
# ---------------------------------------------------------------------------


class ExpensePartySerializer(serializers.ModelSerializer):
    class Meta:
        model = Party
        fields = ["id", "name", "phone", "gstin", "billing_address"]
        read_only_fields = fields


# ---------------------------------------------------------------------------
# Expense
# ---------------------------------------------------------------------------


class ExpenseListSerializer(serializers.ModelSerializer):
    """Lean representation for the expense table."""

    category_name = serializers.CharField(source="category.name", read_only=True)
    party_name = serializers.CharField(source="party.name", read_only=True, default="")

    class Meta:
        model = Expense
        fields = [
            "id",
            "expense_number",
            "expense_date",
            "category",
            "category_name",
            "party",
            "party_name",
            "payment_mode",
            "amount",
            "tax_amount",
            "total_amount",
            "status",
        ]
        read_only_fields = fields


class ExpenseDetailSerializer(serializers.ModelSerializer):
    """Full representation for the expense detail page, print view, and PDF."""

    category = ExpenseCategorySummarySerializer(read_only=True)
    party = ExpensePartySerializer(read_only=True)
    bank_account = BankAccountBriefSerializer(read_only=True)
    created_by_name = serializers.CharField(source="created_by.name", read_only=True, default="")

    class Meta:
        model = Expense
        fields = [
            "id",
            "expense_number",
            "expense_date",
            "category",
            "party",
            "description",
            "payment_mode",
            "bank_account",
            "gst_applicable",
            "tax_mode",
            "amount",
            "gst_rate",
            "taxable_amount",
            "cgst_amount",
            "sgst_amount",
            "igst_amount",
            "tax_amount",
            "total_amount",
            "reference_number",
            "notes",
            "status",
            "created_by_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class ExpenseCreateUpdateSerializer(serializers.ModelSerializer):
    """
    Validates create/update payloads. ``company``/``expense_number``/
    ``created_by``/every computed financial field are never accepted here —
    see the module docstring. Response reuses ``ExpenseDetailSerializer``
    so callers always get the full recalculated object back.
    """

    party = serializers.PrimaryKeyRelatedField(
        queryset=Party.objects.none(), required=False, allow_null=True
    )
    bank_account = serializers.PrimaryKeyRelatedField(
        queryset=BankAccount.objects.none(), required=False, allow_null=True
    )

    class Meta:
        model = Expense
        fields = [
            "expense_date",
            "category",
            "party",
            "description",
            "payment_mode",
            "bank_account",
            "gst_applicable",
            "tax_mode",
            "gst_rate",
            "amount",
            "reference_number",
            "notes",
        ]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        company = getattr(getattr(request, "user", None), "company", None)
        if company is not None:
            category_queryset = ExpenseCategory.objects.filter(company=company, is_active=True)
            # An expense already pointing at a category that's since been
            # deactivated must still be able to re-save without that
            # now-inactive category failing validation here.
            if self.instance is not None and self.instance.category_id:
                category_queryset = category_queryset | ExpenseCategory.objects.filter(
                    pk=self.instance.category_id, company=company
                )
            self.fields["category"].queryset = category_queryset

            self.fields["party"].queryset = Party.objects.filter(
                company=company,
                is_active=True,
                party_type__in=[Party.PartyType.SUPPLIER, Party.PartyType.BOTH],
            )

            account_queryset = BankAccount.objects.filter(company=company, is_active=True)
            if self.instance is not None and self.instance.bank_account_id:
                account_queryset = account_queryset | BankAccount.objects.filter(
                    pk=self.instance.bank_account_id, company=company
                )
            self.fields["bank_account"].queryset = account_queryset

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        request = self.context["request"]
        payment_mode = attrs.get("payment_mode", getattr(self.instance, "payment_mode", None))
        bank_account = attrs.get(
            "bank_account", getattr(self.instance, "bank_account", None) if self.instance else None
        )
        try:
            banking_services.validate_transaction_account(
                account=bank_account, company=request.user.company, payment_mode=payment_mode
            )
        except banking_services.BankingValidationError as exc:
            raise serializers.ValidationError(exc.errors) from exc
        return attrs

    def create(self, validated_data: dict[str, Any]) -> Expense:
        request = self.context["request"]
        company = request.user.company

        with transaction.atomic():
            expense = Expense(
                company=company,
                expense_number=services.generate_expense_number(company),
                created_by=request.user,
                **validated_data,
            )
            expense.save()
            try:
                services.apply_calculated_totals(expense)
            except services.ExpenseCalculationError as exc:
                raise serializers.ValidationError(exc.errors) from exc
        return expense

    def update(self, instance: Expense, validated_data: dict[str, Any]) -> Expense:
        with transaction.atomic():
            for attr, value in validated_data.items():
                setattr(instance, attr, value)
            try:
                services.apply_calculated_totals(instance)
            except services.ExpenseCalculationError as exc:
                raise serializers.ValidationError(exc.errors) from exc
        return instance

    def to_representation(self, instance: Expense) -> dict:
        return ExpenseDetailSerializer(instance, context=self.context).data
