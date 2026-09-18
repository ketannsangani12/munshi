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

from apps.parties.models import Party
from apps.sales.models import SalesInvoice

from . import services
from .models import PaymentIn, PaymentInAllocation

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

    class Meta:
        model = PaymentIn
        fields = [
            "party",
            "payment_date",
            "amount",
            "payment_mode",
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
