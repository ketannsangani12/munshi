"""
Sales Invoice serializers.

``SalesInvoiceCreateUpdateSerializer`` accepts only *inputs* (party, dates,
tax mode, invoice-level discount, and a list of line inputs). It never
accepts any computed financial field (subtotal, taxable_amount, CGST/SGST/
IGST, grand_total, line amounts, ...) from the client — every one of those
is recalculated server-side by ``apps.sales.services.calculate_invoice_totals``
and returned via ``SalesInvoiceDetailSerializer``. This is the "never trust
totals sent by React" rule from docs/SALES_INVOICE_MODULE.md, enforced
structurally: those fields simply aren't writable serializer fields at all.

``party``/``item`` choices are re-scoped to the current company (and, for
``party``, to CUSTOMER/BOTH types only) in ``__init__`` — an id belonging to
another company, or a supplier-only party, is never a valid choice, exactly
like the Items module's category/unit scoping (IDOR guard).
"""

from decimal import Decimal
from typing import Any

from django.db import transaction
from rest_framework import serializers

from apps.items.models import Item
from apps.parties.models import Party

from . import services
from .models import SalesInvoice, SalesInvoiceItem

# ---------------------------------------------------------------------------
# Read-only party/item summaries embedded in invoice responses
# ---------------------------------------------------------------------------


class InvoicePartySerializer(serializers.ModelSerializer):
    class Meta:
        model = Party
        fields = ["id", "name", "phone", "gstin", "billing_address"]
        read_only_fields = fields


# ---------------------------------------------------------------------------
# Line items
# ---------------------------------------------------------------------------


class SalesInvoiceItemSerializer(serializers.ModelSerializer):
    """Read-only representation of one invoice line, including its snapshot fields."""

    class Meta:
        model = SalesInvoiceItem
        fields = [
            "id",
            "item",
            "item_name",
            "item_code",
            "hsn_sac",
            "unit",
            "description",
            "quantity",
            "rate",
            "discount_type",
            "discount_value",
            "discount_amount",
            "taxable_amount",
            "gst_rate",
            "cgst_amount",
            "sgst_amount",
            "igst_amount",
            "tax_amount",
            "amount",
            "sort_order",
        ]
        read_only_fields = fields


class SalesInvoiceItemInputSerializer(serializers.Serializer):
    """
    One line's *input* — everything else (snapshots, discount/tax amounts)
    is derived server-side. Not a ModelSerializer: this never creates a
    ``SalesInvoiceItem`` directly: see
    ``SalesInvoiceCreateUpdateSerializer._build_lines`` /
    ``apps.sales.services.apply_calculated_items``.
    """

    item = serializers.PrimaryKeyRelatedField(queryset=Item.objects.none())
    description = serializers.CharField(required=False, allow_blank=True, default="")
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3, min_value=Decimal("0.001"))
    rate = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
    discount_type = serializers.ChoiceField(
        choices=SalesInvoiceItem.DiscountType.choices,
        default=SalesInvoiceItem.DiscountType.PERCENTAGE,
    )
    discount_value = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=0, default=0
    )
    gst_rate = serializers.DecimalField(max_digits=5, decimal_places=2, min_value=0, max_value=100)


# ---------------------------------------------------------------------------
# Invoice
# ---------------------------------------------------------------------------


class SalesInvoiceListSerializer(serializers.ModelSerializer):
    """Lean representation for the invoice table."""

    party_name = serializers.CharField(source="party.name", read_only=True)
    balance_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    status = serializers.SerializerMethodField()

    class Meta:
        model = SalesInvoice
        fields = [
            "id",
            "invoice_number",
            "invoice_date",
            "due_date",
            "party",
            "party_name",
            "grand_total",
            "paid_amount",
            "balance_amount",
            "status",
        ]
        read_only_fields = fields

    def get_status(self, invoice: SalesInvoice) -> str:
        return services.display_status(invoice)


class OutstandingInvoiceSerializer(serializers.ModelSerializer):
    """
    Lean shape for ``GET /api/sales/invoices/outstanding/`` — the Payment In
    allocation table only needs enough to let the user pick an amount per
    invoice, not the full detail payload.
    """

    balance_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    status = serializers.SerializerMethodField()

    class Meta:
        model = SalesInvoice
        fields = [
            "id",
            "invoice_number",
            "invoice_date",
            "due_date",
            "grand_total",
            "paid_amount",
            "balance_amount",
            "status",
        ]
        read_only_fields = fields

    def get_status(self, invoice: SalesInvoice) -> str:
        return services.display_status(invoice)


class SalesInvoiceDetailSerializer(serializers.ModelSerializer):
    """Full representation for the invoice detail page, print view, and PDF."""

    party = InvoicePartySerializer(read_only=True)
    items = SalesInvoiceItemSerializer(many=True, read_only=True)
    balance_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    status = serializers.SerializerMethodField()
    created_by_name = serializers.CharField(source="created_by.name", read_only=True, default="")

    class Meta:
        model = SalesInvoice
        fields = [
            "id",
            "invoice_number",
            "party",
            "invoice_date",
            "due_date",
            "tax_mode",
            "discount_type",
            "discount_value",
            "subtotal",
            "discount_amount",
            "taxable_amount",
            "cgst_amount",
            "sgst_amount",
            "igst_amount",
            "tax_amount",
            "grand_total",
            "paid_amount",
            "balance_amount",
            "status",
            "notes",
            "terms_and_conditions",
            "items",
            "created_by_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_status(self, invoice: SalesInvoice) -> str:
        return services.display_status(invoice)


class SalesInvoiceCreateUpdateSerializer(serializers.ModelSerializer):
    """
    Validates create/update payloads. ``company``/``invoice_number``/
    ``created_by``/every computed financial field are never accepted here —
    see the module docstring. Response reuses ``SalesInvoiceDetailSerializer``
    so callers always get the full recalculated object back.
    """

    items = SalesInvoiceItemInputSerializer(many=True)

    class Meta:
        model = SalesInvoice
        fields = [
            "party",
            "invoice_date",
            "due_date",
            "tax_mode",
            "discount_type",
            "discount_value",
            "notes",
            "terms_and_conditions",
            "items",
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
            self.fields["items"].child.fields["item"].queryset = Item.objects.filter(
                company=company, is_active=True
            )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if self.instance is not None and "items" not in self.initial_data:
            raise serializers.ValidationError(
                {"items": ["This field is required when updating an invoice."]}
            )

        invoice_date = attrs.get("invoice_date", getattr(self.instance, "invoice_date", None))
        due_date = attrs.get("due_date", getattr(self.instance, "due_date", None))
        if invoice_date and due_date and due_date < invoice_date:
            raise serializers.ValidationError(
                {"due_date": ["Due date cannot be before the invoice date."]}
            )
        return attrs

    def _build_lines(self, items_data: list[dict[str, Any]]) -> list[dict[str, Any]]:
        lines = []
        for entry in items_data:
            item: Item = entry["item"]
            lines.append(
                {
                    "item_id": item.id,
                    "item_name": item.name,
                    "item_code": item.item_code,
                    "hsn_sac": item.hsn_sac,
                    "unit": item.unit.name,
                    "description": entry.get("description", ""),
                    "quantity": entry["quantity"],
                    "rate": entry["rate"],
                    "discount_type": entry["discount_type"],
                    "discount_value": entry["discount_value"],
                    "gst_rate": entry["gst_rate"],
                }
            )
        return lines

    def create(self, validated_data: dict[str, Any]) -> SalesInvoice:

        items_data = validated_data.pop("items")
        request = self.context["request"]
        company = request.user.company

        with transaction.atomic():
            invoice = SalesInvoice.objects.create(
                company=company,
                invoice_number=services.generate_invoice_number(company),
                created_by=request.user,
                **validated_data,
            )
            lines = self._build_lines(items_data)
            try:
                services.apply_calculated_items(invoice, lines)
            except services.InvoiceCalculationError as exc:
                raise serializers.ValidationError(exc.errors) from exc
        return invoice

    def update(self, instance: SalesInvoice, validated_data: dict[str, Any]) -> SalesInvoice:

        items_data = validated_data.pop("items")

        with transaction.atomic():
            for attr, value in validated_data.items():
                setattr(instance, attr, value)
            lines = self._build_lines(items_data)
            try:
                services.apply_calculated_items(instance, lines)
            except services.InvoiceCalculationError as exc:
                raise serializers.ValidationError(exc.errors) from exc
        return instance

    def to_representation(self, instance: SalesInvoice) -> dict:
        return SalesInvoiceDetailSerializer(instance, context=self.context).data
