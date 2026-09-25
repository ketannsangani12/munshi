"""
Debit Note serializers — mirrors ``apps.credit_notes.serializers`` closely
(the purchase-side counterpart, against Purchase Bills instead of Sales
Invoices).

``DebitNoteCreateUpdateSerializer`` accepts only *inputs* (supplier,
referenced purchase bill, dates, reason, tax mode, debit-note-level
discount, and a list of line inputs). It never accepts any computed
financial field from the client — every one of those is recalculated
server-side by
``apps.debit_notes.services.calculate_debit_note_totals``/
``apply_calculated_items`` and returned via ``DebitNoteDetailSerializer``.

``party``/``purchase_bill``/``item`` choices are re-scoped to the current
company (and, for ``party``, to SUPPLIER/BOTH types only — the inverse of
Credit Note's CUSTOMER/BOTH restriction; for ``purchase_bill``, to
non-draft, non-cancelled bills belonging to the selected party) in
``__init__``.
"""

from decimal import Decimal
from typing import Any

from django.db import transaction
from rest_framework import serializers

from apps.items.models import Item
from apps.parties.models import Party
from apps.purchases.models import PurchaseBill

from . import services
from .models import DebitNote, DebitNoteItem

# ---------------------------------------------------------------------------
# Read-only party/bill summaries embedded in debit note responses
# ---------------------------------------------------------------------------


class DebitNotePartySerializer(serializers.ModelSerializer):
    class Meta:
        model = Party
        fields = ["id", "name", "phone", "gstin", "billing_address"]
        read_only_fields = fields


class DebitNoteBillSerializer(serializers.ModelSerializer):
    """
    Read-only Purchase Bill summary embedded in a debit note response —
    everything the detail page's "Purchase Bill" section (spec §19) needs,
    without the full bill payload.
    """

    balance_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = PurchaseBill
        fields = [
            "id",
            "bill_number",
            "bill_date",
            "total_amount",
            "paid_amount",
            "debited_amount",
            "balance_amount",
        ]
        read_only_fields = fields


# ---------------------------------------------------------------------------
# Line items
# ---------------------------------------------------------------------------


class DebitNoteItemSerializer(serializers.ModelSerializer):
    """Read-only representation of one debit note line, including its snapshot fields."""

    class Meta:
        model = DebitNoteItem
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


class DebitNoteItemInputSerializer(serializers.Serializer):
    """
    One line's *input* — everything else (snapshots, discount/tax amounts)
    is derived server-side. Not a ModelSerializer: this never creates a
    ``DebitNoteItem`` directly — see
    ``DebitNoteCreateUpdateSerializer._build_lines`` /
    ``apps.debit_notes.services.apply_calculated_items``.
    """

    item = serializers.PrimaryKeyRelatedField(queryset=Item.objects.none())
    description = serializers.CharField(required=False, allow_blank=True, default="")
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3, min_value=Decimal("0.001"))
    rate = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
    discount_type = serializers.ChoiceField(
        choices=DebitNoteItem.DiscountType.choices,
        default=DebitNoteItem.DiscountType.PERCENTAGE,
    )
    discount_value = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=0, default=0
    )
    gst_rate = serializers.DecimalField(max_digits=5, decimal_places=2, min_value=0, max_value=100)


# ---------------------------------------------------------------------------
# Debit Note
# ---------------------------------------------------------------------------


class DebitNoteListSerializer(serializers.ModelSerializer):
    """Lean representation for the debit note table."""

    party_name = serializers.CharField(source="party.name", read_only=True)
    purchase_bill_number = serializers.CharField(source="purchase_bill.bill_number", read_only=True)
    remaining_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = DebitNote
        fields = [
            "id",
            "debit_note_number",
            "debit_note_date",
            "party",
            "party_name",
            "purchase_bill",
            "purchase_bill_number",
            "reason",
            "total_amount",
            "adjusted_amount",
            "remaining_amount",
            "status",
        ]
        read_only_fields = fields


class DebitNoteDetailSerializer(serializers.ModelSerializer):
    """Full representation for the debit note detail page, print view, and PDF."""

    party = DebitNotePartySerializer(read_only=True)
    purchase_bill = DebitNoteBillSerializer(read_only=True)
    items = DebitNoteItemSerializer(many=True, read_only=True)
    remaining_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    created_by_name = serializers.CharField(source="created_by.name", read_only=True, default="")

    class Meta:
        model = DebitNote
        fields = [
            "id",
            "debit_note_number",
            "party",
            "purchase_bill",
            "debit_note_date",
            "reason",
            "description",
            "return_to_supplier",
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


class DebitNoteCreateUpdateSerializer(serializers.ModelSerializer):
    """
    Validates create/update payloads. ``company``/``debit_note_number``/
    ``created_by``/every computed financial field are never accepted here
    — see the module docstring. Response reuses ``DebitNoteDetailSerializer``
    so callers always get the full recalculated object back.
    """

    items = DebitNoteItemInputSerializer(many=True)

    class Meta:
        model = DebitNote
        fields = [
            "party",
            "purchase_bill",
            "debit_note_date",
            "reason",
            "description",
            "return_to_supplier",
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
                party_type__in=[Party.PartyType.SUPPLIER, Party.PartyType.BOTH],
            )
            self.fields["purchase_bill"].queryset = PurchaseBill.objects.filter(
                company=company
            ).exclude(status__in=[PurchaseBill.Status.DRAFT, PurchaseBill.Status.CANCELLED])
            self.fields["items"].child.fields["item"].queryset = Item.objects.filter(
                company=company, is_active=True
            )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if self.instance is not None and "items" not in self.initial_data:
            raise serializers.ValidationError(
                {"items": ["This field is required when updating a debit note."]}
            )

        party = attrs.get("party", self.instance.party if self.instance else None)
        purchase_bill = attrs.get(
            "purchase_bill", self.instance.purchase_bill if self.instance else None
        )
        if party is not None and purchase_bill is not None and purchase_bill.party_id != party.id:
            raise serializers.ValidationError(
                {"purchase_bill": ["This purchase bill does not belong to the selected supplier."]}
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

    def create(self, validated_data: dict[str, Any]) -> DebitNote:
        items_data = validated_data.pop("items")
        request = self.context["request"]
        company = request.user.company

        with transaction.atomic():
            debit_note = DebitNote(
                company=company,
                debit_note_number=services.generate_debit_note_number(company),
                created_by=request.user,
                **validated_data,
            )
            debit_note.save()

            lines = self._build_lines(items_data)
            try:
                services.apply_calculated_items(debit_note, lines)
            except services.DebitNoteCalculationError as exc:
                raise serializers.ValidationError(exc.errors) from exc
        return debit_note

    def update(self, instance: DebitNote, validated_data: dict[str, Any]) -> DebitNote:
        items_data = validated_data.pop("items")

        with transaction.atomic():
            for attr, value in validated_data.items():
                setattr(instance, attr, value)

            lines = self._build_lines(items_data)
            try:
                services.apply_calculated_items(instance, lines)
            except services.DebitNoteCalculationError as exc:
                raise serializers.ValidationError(exc.errors) from exc
        return instance

    def to_representation(self, instance: DebitNote) -> dict:
        return DebitNoteDetailSerializer(instance, context=self.context).data
