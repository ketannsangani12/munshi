"""
Credit Note serializers — mirrors ``apps.purchases.serializers`` closely.

``CreditNoteCreateUpdateSerializer`` accepts only *inputs* (customer,
referenced sales invoice, dates, reason, tax mode, credit-note-level
discount, and a list of line inputs). It never accepts any computed
financial field (subtotal, taxable_amount, CGST/SGST/IGST, total_amount,
adjusted_amount, ...) from the client — every one of those is
recalculated server-side by
``apps.credit_notes.services.calculate_credit_note_totals``/
``apply_calculated_items`` and returned via ``CreditNoteDetailSerializer``.

``party``/``sales_invoice``/``item`` choices are re-scoped to the current
company (and, for ``party``, to CUSTOMER/BOTH types only — the inverse of
Purchase Bill's SUPPLIER/BOTH restriction; for ``sales_invoice``, to
non-draft, non-cancelled invoices belonging to the selected party) in
``__init__`` — an id belonging to another company, a supplier-only party,
or a mismatched/cancelled/draft invoice is never a valid choice.
"""

from decimal import Decimal
from typing import Any

from django.db import transaction
from rest_framework import serializers

from apps.items.models import Item
from apps.parties.models import Party
from apps.sales.models import SalesInvoice

from . import services
from .models import CreditNote, CreditNoteItem

# ---------------------------------------------------------------------------
# Read-only party/invoice summaries embedded in credit note responses
# ---------------------------------------------------------------------------


class CreditNotePartySerializer(serializers.ModelSerializer):
    class Meta:
        model = Party
        fields = ["id", "name", "phone", "gstin", "billing_address"]
        read_only_fields = fields


class CreditNoteInvoiceSerializer(serializers.ModelSerializer):
    """
    Read-only Sales Invoice summary embedded in a credit note response —
    everything the detail page's "Reference" section (spec §32) needs,
    without the full invoice payload.
    """

    balance_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = SalesInvoice
        fields = [
            "id",
            "invoice_number",
            "invoice_date",
            "grand_total",
            "paid_amount",
            "credited_amount",
            "balance_amount",
        ]
        read_only_fields = fields


# ---------------------------------------------------------------------------
# Line items
# ---------------------------------------------------------------------------


class CreditNoteItemSerializer(serializers.ModelSerializer):
    """Read-only representation of one credit note line, including its snapshot fields."""

    class Meta:
        model = CreditNoteItem
        fields = [
            "id",
            "item",
            "item_name",
            "item_code",
            "hsn_sac",
            "unit_name",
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
            "line_total",
            "sort_order",
        ]
        read_only_fields = fields


class CreditNoteItemInputSerializer(serializers.Serializer):
    """
    One line's *input* — everything else (snapshots, discount/tax amounts)
    is derived server-side. Not a ModelSerializer: this never creates a
    ``CreditNoteItem`` directly — see
    ``CreditNoteCreateUpdateSerializer._build_lines`` /
    ``apps.credit_notes.services.apply_calculated_items``.
    """

    item = serializers.PrimaryKeyRelatedField(queryset=Item.objects.none())
    description = serializers.CharField(required=False, allow_blank=True, default="")
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3, min_value=Decimal("0.001"))
    rate = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
    discount_type = serializers.ChoiceField(
        choices=CreditNoteItem.DiscountType.choices,
        default=CreditNoteItem.DiscountType.PERCENTAGE,
    )
    discount_value = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=0, default=0
    )
    gst_rate = serializers.DecimalField(max_digits=5, decimal_places=2, min_value=0, max_value=100)


# ---------------------------------------------------------------------------
# Credit Note
# ---------------------------------------------------------------------------


class CreditNoteListSerializer(serializers.ModelSerializer):
    """Lean representation for the credit note table."""

    party_name = serializers.CharField(source="party.name", read_only=True)
    sales_invoice_number = serializers.CharField(
        source="sales_invoice.invoice_number", read_only=True
    )
    remaining_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = CreditNote
        fields = [
            "id",
            "credit_note_number",
            "credit_note_date",
            "party",
            "party_name",
            "sales_invoice",
            "sales_invoice_number",
            "reason",
            "total_amount",
            "adjusted_amount",
            "remaining_amount",
            "status",
        ]
        read_only_fields = fields


class CreditNoteDetailSerializer(serializers.ModelSerializer):
    """Full representation for the credit note detail page, print view, and PDF."""

    party = CreditNotePartySerializer(read_only=True)
    sales_invoice = CreditNoteInvoiceSerializer(read_only=True)
    items = CreditNoteItemSerializer(many=True, read_only=True)
    remaining_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    created_by_name = serializers.CharField(source="created_by.name", read_only=True, default="")

    class Meta:
        model = CreditNote
        fields = [
            "id",
            "credit_note_number",
            "party",
            "sales_invoice",
            "credit_note_date",
            "reason",
            "description",
            "return_to_stock",
            "tax_mode",
            "discount_type",
            "discount_value",
            "subtotal",
            "item_discount",
            "invoice_discount",
            "taxable_amount",
            "cgst_amount",
            "sgst_amount",
            "igst_amount",
            "tax_amount",
            "round_off",
            "total_amount",
            "adjusted_amount",
            "remaining_amount",
            "status",
            "notes",
            "terms_and_conditions",
            "items",
            "created_by_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class CreditNoteCreateUpdateSerializer(serializers.ModelSerializer):
    """
    Validates create/update payloads. ``company``/``credit_note_number``/
    ``created_by``/every computed financial field are never accepted here
    — see the module docstring. Response reuses
    ``CreditNoteDetailSerializer`` so callers always get the full
    recalculated object back.
    """

    items = CreditNoteItemInputSerializer(many=True)

    class Meta:
        model = CreditNote
        fields = [
            "party",
            "sales_invoice",
            "credit_note_date",
            "reason",
            "description",
            "return_to_stock",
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
            self.fields["sales_invoice"].queryset = SalesInvoice.objects.filter(
                company=company
            ).exclude(status__in=[SalesInvoice.Status.DRAFT, SalesInvoice.Status.CANCELLED])
            self.fields["items"].child.fields["item"].queryset = Item.objects.filter(
                company=company, is_active=True
            )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if self.instance is not None and "items" not in self.initial_data:
            raise serializers.ValidationError(
                {"items": ["This field is required when updating a credit note."]}
            )

        party = attrs.get("party", self.instance.party if self.instance else None)
        sales_invoice = attrs.get(
            "sales_invoice", self.instance.sales_invoice if self.instance else None
        )
        if party is not None and sales_invoice is not None and sales_invoice.party_id != party.id:
            raise serializers.ValidationError(
                {"sales_invoice": ["This invoice does not belong to the selected customer."]}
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
                    "unit_name": item.unit.name,
                    "description": entry.get("description", ""),
                    "quantity": entry["quantity"],
                    "rate": entry["rate"],
                    "discount_type": entry["discount_type"],
                    "discount_value": entry["discount_value"],
                    "gst_rate": entry["gst_rate"],
                }
            )
        return lines

    def create(self, validated_data: dict[str, Any]) -> CreditNote:
        items_data = validated_data.pop("items")
        request = self.context["request"]
        company = request.user.company

        with transaction.atomic():
            credit_note = CreditNote(
                company=company,
                credit_note_number=services.generate_credit_note_number(company),
                created_by=request.user,
                **validated_data,
            )
            credit_note.save()

            lines = self._build_lines(items_data)
            try:
                services.apply_calculated_items(credit_note, lines)
            except services.CreditNoteCalculationError as exc:
                raise serializers.ValidationError(exc.errors) from exc
        return credit_note

    def update(self, instance: CreditNote, validated_data: dict[str, Any]) -> CreditNote:
        items_data = validated_data.pop("items")

        with transaction.atomic():
            for attr, value in validated_data.items():
                setattr(instance, attr, value)

            lines = self._build_lines(items_data)
            try:
                services.apply_calculated_items(instance, lines)
            except services.CreditNoteCalculationError as exc:
                raise serializers.ValidationError(exc.errors) from exc
        return instance

    def to_representation(self, instance: CreditNote) -> dict:
        return CreditNoteDetailSerializer(instance, context=self.context).data
