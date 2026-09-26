"""
Payment In serializers.

``PaymentInCreateUpdateSerializer`` accepts only *inputs* (party, date,
amount, mode, reference, notes, and a list of allocation inputs). It never
accepts ``payment_number``/``company``/``created_by``/``status`` from the
client — every one of those is derived server-side. ``party`` is re-scoped
to CUSTOMER/BOTH active parties of the current company in ``__init__``
(IDOR guard, identical to Sales Invoice's own party scoping); each
allocation's ``invoice`` is re-scoped to the current company, with the
invoice-belongs-to-this-party check happening in
``apps.payments.services.validate_allocations`` (the party isn't known
until the payload is parsed, so it can't be baked into a static queryset).
"""

from decimal import Decimal
from typing import Any

from rest_framework import serializers

from apps.banking import services as banking_services
from apps.banking.models import BankAccount
from apps.banking.serializers import BankAccountBriefSerializer
from apps.parties.models import Party
from apps.purchases.models import PurchaseBill
from apps.sales.models import SalesInvoice

from . import services
from .models import PaymentIn, PaymentInAllocation, PaymentOut, PaymentOutAllocation

# ---------------------------------------------------------------------------
# Read-only party/invoice summaries embedded in payment responses
# ---------------------------------------------------------------------------


class PaymentPartySerializer(serializers.ModelSerializer):
    class Meta:
        model = Party
        fields = ["id", "name", "phone", "email", "gstin", "billing_address"]
        read_only_fields = fields


class AllocationInvoiceSerializer(serializers.ModelSerializer):
    """Lean invoice summary embedded in an allocation row — not the full invoice detail."""

    class Meta:
        model = SalesInvoice
        fields = ["id", "invoice_number", "invoice_date", "due_date", "grand_total"]
        read_only_fields = fields


# ---------------------------------------------------------------------------
# Allocations
# ---------------------------------------------------------------------------


class PaymentInAllocationSerializer(serializers.ModelSerializer):
    """Read-only representation of one allocation row, for payment detail/list responses."""

    invoice = AllocationInvoiceSerializer(read_only=True)

    class Meta:
        model = PaymentInAllocation
        fields = ["id", "invoice", "amount"]
        read_only_fields = fields


class AllocationInputSerializer(serializers.Serializer):
    """
    One allocation's *input*. Not a ModelSerializer — allocations are
    never created directly from this; see
    ``PaymentInCreateUpdateSerializer._build_allocations`` /
    ``apps.payments.services.validate_allocations``.
    """

    invoice = serializers.PrimaryKeyRelatedField(queryset=SalesInvoice.objects.none())
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))


# ---------------------------------------------------------------------------
# Payment In
# ---------------------------------------------------------------------------


class PaymentInListSerializer(serializers.ModelSerializer):
    """Lean representation for the payment table."""

    party_name = serializers.CharField(source="party.name", read_only=True)
    allocated_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    unallocated_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = PaymentIn
        fields = [
            "id",
            "payment_number",
            "payment_date",
            "party",
            "party_name",
            "amount",
            "allocated_amount",
            "unallocated_amount",
            "payment_mode",
            "reference_number",
            "status",
        ]
        read_only_fields = fields


class PaymentInDetailSerializer(serializers.ModelSerializer):
    """Full representation for the payment detail page, print view, and PDF."""

    party = PaymentPartySerializer(read_only=True)
    bank_account = BankAccountBriefSerializer(read_only=True)
    allocations = PaymentInAllocationSerializer(many=True, read_only=True)
    allocated_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    unallocated_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    created_by_name = serializers.CharField(source="created_by.name", read_only=True, default="")

    class Meta:
        model = PaymentIn
        fields = [
            "id",
            "payment_number",
            "party",
            "payment_date",
            "amount",
            "payment_mode",
            "bank_account",
            "reference_number",
            "notes",
            "status",
            "allocated_amount",
            "unallocated_amount",
            "allocations",
            "created_by_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class PaymentInCreateUpdateSerializer(serializers.ModelSerializer):
    """
    Validates create/update payloads. ``company``/``payment_number``/
    ``created_by``/``status``/every allocation's derived state are never
    accepted here — see the module docstring. Response reuses
    ``PaymentInDetailSerializer`` so callers always get the full,
    recalculated object back.
    """

    allocations = AllocationInputSerializer(many=True, required=False, default=list)
    bank_account = serializers.PrimaryKeyRelatedField(
        queryset=BankAccount.objects.none(), required=False, allow_null=True
    )

    class Meta:
        model = PaymentIn
        fields = [
            "party",
            "payment_date",
            "amount",
            "payment_mode",
            "bank_account",
            "reference_number",
            "notes",
            "allocations",
        ]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        company = getattr(getattr(request, "user", None), "company", None)
        if company is not None:
            self.fields["party"].queryset = Party.objects.filter(
                company=company,
                is_active=True,
                party_type__in=[Party.PartyType.CUSTOMER, Party.PartyType.BOTH],
            )
            self.fields["allocations"].child.fields[
                "invoice"
            ].queryset = SalesInvoice.objects.filter(company=company)

            account_queryset = BankAccount.objects.filter(company=company, is_active=True)
            # A payment already pointing at an account that's since been
            # deactivated must still be able to re-save its OTHER fields
            # without that now-inactive account failing validation here —
            # same widening as ExpenseCreateUpdateSerializer's category field.
            if self.instance is not None and self.instance.bank_account_id:
                account_queryset = account_queryset | BankAccount.objects.filter(
                    pk=self.instance.bank_account_id, company=company
                )
            self.fields["bank_account"].queryset = account_queryset

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if self.instance is not None and "allocations" not in self.initial_data:
            raise serializers.ValidationError(
                {"allocations": ["This field is required when updating a payment."]}
            )
        if self.instance is not None and not self.instance.is_editable:
            raise serializers.ValidationError(
                {
                    "non_field_errors": [
                        "Only draft payments can be edited. Cancel this payment and record a "
                        "new one instead."
                    ]
                }
            )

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

    def _build_allocations(self, allocations_data: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [
            {"invoice": entry["invoice"], "amount": entry["amount"]} for entry in allocations_data
        ]

    def create(self, validated_data: dict[str, Any]) -> PaymentIn:
        allocations_data = validated_data.pop("allocations")
        request = self.context["request"]
        try:
            return services.create_payment_in(
                company=request.user.company,
                created_by=request.user,
                allocations=self._build_allocations(allocations_data),
                **validated_data,
            )
        except services.PaymentValidationError as exc:
            raise serializers.ValidationError(exc.errors) from exc

    def update(self, instance: PaymentIn, validated_data: dict[str, Any]) -> PaymentIn:
        allocations_data = validated_data.pop("allocations")
        try:
            return services.update_payment_in(
                instance,
                allocations=self._build_allocations(allocations_data),
                **validated_data,
            )
        except services.PaymentValidationError as exc:
            raise serializers.ValidationError(exc.errors) from exc

    def to_representation(self, instance: PaymentIn) -> dict:
        return PaymentInDetailSerializer(instance, context=self.context).data


# ---------------------------------------------------------------------------
# Payment Out — parallel mirror of everything above, against PurchaseBill.
# ``PaymentPartySerializer`` above is reused as-is (a supplier's contact
# fields are identical in shape to a customer's).
# ---------------------------------------------------------------------------


class AllocationPurchaseBillSerializer(serializers.ModelSerializer):
    """Lean purchase bill summary embedded in an allocation row — not the full bill detail."""

    class Meta:
        model = PurchaseBill
        fields = ["id", "bill_number", "bill_date", "due_date", "total_amount"]
        read_only_fields = fields


class PaymentOutAllocationSerializer(serializers.ModelSerializer):
    """Read-only representation of one allocation row, for payment detail/list responses."""

    purchase_bill = AllocationPurchaseBillSerializer(read_only=True)

    class Meta:
        model = PaymentOutAllocation
        fields = ["id", "purchase_bill", "amount"]
        read_only_fields = fields


class OutAllocationInputSerializer(serializers.Serializer):
    """
    One allocation's *input*. Not a ModelSerializer — allocations are
    never created directly from this; see
    ``PaymentOutCreateUpdateSerializer._build_allocations`` /
    ``apps.payments.services.validate_out_allocations``.
    """

    purchase_bill = serializers.PrimaryKeyRelatedField(queryset=PurchaseBill.objects.none())
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))


class PaymentOutListSerializer(serializers.ModelSerializer):
    """Lean representation for the payment table."""

    party_name = serializers.CharField(source="party.name", read_only=True)
    allocated_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    unallocated_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = PaymentOut
        fields = [
            "id",
            "payment_number",
            "payment_date",
            "party",
            "party_name",
            "amount",
            "allocated_amount",
            "unallocated_amount",
            "payment_mode",
            "reference_number",
            "status",
        ]
        read_only_fields = fields


class PaymentOutDetailSerializer(serializers.ModelSerializer):
    """Full representation for the payment detail page, print view, and PDF."""

    party = PaymentPartySerializer(read_only=True)
    bank_account = BankAccountBriefSerializer(read_only=True)
    allocations = PaymentOutAllocationSerializer(many=True, read_only=True)
    allocated_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    unallocated_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    created_by_name = serializers.CharField(source="created_by.name", read_only=True, default="")

    class Meta:
        model = PaymentOut
        fields = [
            "id",
            "payment_number",
            "party",
            "payment_date",
            "amount",
            "payment_mode",
            "bank_account",
            "reference_number",
            "notes",
            "status",
            "allocated_amount",
            "unallocated_amount",
            "allocations",
            "created_by_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class PaymentOutCreateUpdateSerializer(serializers.ModelSerializer):
    """
    Validates create/update payloads. ``company``/``payment_number``/
    ``created_by``/``status``/every allocation's derived state are never
    accepted here. Response reuses ``PaymentOutDetailSerializer`` so
    callers always get the full, recalculated object back.
    """

    allocations = OutAllocationInputSerializer(many=True, required=False, default=list)
    bank_account = serializers.PrimaryKeyRelatedField(
        queryset=BankAccount.objects.none(), required=False, allow_null=True
    )

    class Meta:
        model = PaymentOut
        fields = [
            "party",
            "payment_date",
            "amount",
            "payment_mode",
            "bank_account",
            "reference_number",
            "notes",
            "allocations",
        ]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        company = getattr(getattr(request, "user", None), "company", None)
        if company is not None:
            self.fields["party"].queryset = Party.objects.filter(
                company=company,
                is_active=True,
                party_type__in=[Party.PartyType.SUPPLIER, Party.PartyType.BOTH],
            )
            self.fields["allocations"].child.fields[
                "purchase_bill"
            ].queryset = PurchaseBill.objects.filter(company=company)

            account_queryset = BankAccount.objects.filter(company=company, is_active=True)
            if self.instance is not None and self.instance.bank_account_id:
                account_queryset = account_queryset | BankAccount.objects.filter(
                    pk=self.instance.bank_account_id, company=company
                )
            self.fields["bank_account"].queryset = account_queryset

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if self.instance is not None and "allocations" not in self.initial_data:
            raise serializers.ValidationError(
                {"allocations": ["This field is required when updating a payment."]}
            )
        if self.instance is not None and not self.instance.is_editable:
            raise serializers.ValidationError(
                {
                    "non_field_errors": [
                        "Only draft payments can be edited. Cancel this payment and record a "
                        "new one instead."
                    ]
                }
            )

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

    def _build_allocations(self, allocations_data: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [
            {"purchase_bill": entry["purchase_bill"], "amount": entry["amount"]}
            for entry in allocations_data
        ]

    def create(self, validated_data: dict[str, Any]) -> PaymentOut:
        allocations_data = validated_data.pop("allocations")
        request = self.context["request"]
        try:
            return services.create_payment_out(
                company=request.user.company,
                created_by=request.user,
                allocations=self._build_allocations(allocations_data),
                **validated_data,
            )
        except services.PaymentValidationError as exc:
            raise serializers.ValidationError(exc.errors) from exc

    def update(self, instance: PaymentOut, validated_data: dict[str, Any]) -> PaymentOut:
        allocations_data = validated_data.pop("allocations")
        try:
            return services.update_payment_out(
                instance,
                allocations=self._build_allocations(allocations_data),
                **validated_data,
            )
        except services.PaymentValidationError as exc:
            raise serializers.ValidationError(exc.errors) from exc

    def to_representation(self, instance: PaymentOut) -> dict:
        return PaymentOutDetailSerializer(instance, context=self.context).data
