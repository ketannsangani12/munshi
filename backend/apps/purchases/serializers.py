"""
Purchase Bill serializers — mirrors ``apps.sales.serializers`` closely.

``PurchaseBillCreateUpdateSerializer`` accepts only *inputs* (supplier,
dates, tax mode, bill-level discount, and a list of line inputs). It never
accepts any computed financial field (subtotal, taxable_amount, CGST/SGST/
IGST, total_amount, line totals, ...) from the client — every one of those
is recalculated server-side by ``apps.purchases.services.calculate_bill_totals``
and returned via ``PurchaseBillDetailSerializer``. Same "never trust totals
sent by React" rule as Sales Invoice, enforced structurally: those fields
simply aren't writable serializer fields at all.

``party``/``item``/``payment_term`` choices are re-scoped to the current
company (and, for ``party``, to SUPPLIER/BOTH types only — the inverse of
Sales Invoice's CUSTOMER/BOTH restriction) in ``__init__`` — an id
belonging to another company, or a customer-only party, is never a valid
choice, exactly like Sales Invoice's own IDOR guard.
"""

from decimal import Decimal
from typing import Any

from django.db import transaction
from rest_framework import serializers

from apps.items.models import Item
from apps.parties.models import Party
from apps.sales.serializers import InvoicePaymentHistorySerializer
from apps.settings.models import PaymentTerm
from apps.settings.services import resolve_payment_term

from . import services
from .models import PurchaseBill, PurchaseBillItem

# ---------------------------------------------------------------------------
# Read-only party summary embedded in bill responses
# ---------------------------------------------------------------------------


class BillPartySerializer(serializers.ModelSerializer):
    class Meta:
        model = Party
        fields = ["id", "name", "phone", "gstin", "billing_address"]
        read_only_fields = fields


# ---------------------------------------------------------------------------
# Line items
# ---------------------------------------------------------------------------


class PurchaseBillItemSerializer(serializers.ModelSerializer):
    """Read-only representation of one bill line, including its snapshot fields."""

    class Meta:
        model = PurchaseBillItem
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


class PurchaseBillItemInputSerializer(serializers.Serializer):
    """
    One line's *input* — everything else (snapshots, discount/tax amounts)
    is derived server-side. Not a ModelSerializer: this never creates a
    ``PurchaseBillItem`` directly: see
    ``PurchaseBillCreateUpdateSerializer._build_lines`` /
    ``apps.purchases.services.apply_calculated_items``.
    """

    item = serializers.PrimaryKeyRelatedField(queryset=Item.objects.none())
    description = serializers.CharField(required=False, allow_blank=True, default="")
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3, min_value=Decimal("0.001"))
    rate = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
    discount_type = serializers.ChoiceField(
        choices=PurchaseBillItem.DiscountType.choices,
        default=PurchaseBillItem.DiscountType.PERCENTAGE,
    )
    discount_value = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=0, default=0
    )
    gst_rate = serializers.DecimalField(max_digits=5, decimal_places=2, min_value=0, max_value=100)


# ---------------------------------------------------------------------------
# Purchase Bill
# ---------------------------------------------------------------------------


class PurchaseBillListSerializer(serializers.ModelSerializer):
    """Lean representation for the bill table."""

    party_name = serializers.CharField(source="party.name", read_only=True)
    balance_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    status = serializers.SerializerMethodField()

    class Meta:
        model = PurchaseBill
        fields = [
            "id",
            "bill_number",
            "bill_date",
            "due_date",
            "payment_term_name",
            "party",
            "party_name",
            "total_amount",
            "paid_amount",
            "debited_amount",
            "balance_amount",
            "status",
        ]
        read_only_fields = fields

    def get_status(self, bill: PurchaseBill) -> str:
        return services.display_status(bill)


class OutstandingPurchaseBillSerializer(serializers.ModelSerializer):
    """
    Lean shape for ``GET /api/purchase-bills/outstanding/`` — the Payment
    Out allocation table only needs enough to let the user pick an amount
    per bill, not the full detail payload. Mirrors
    ``apps.sales.serializers.OutstandingInvoiceSerializer`` exactly.
    """

    balance_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    status = serializers.SerializerMethodField()

    class Meta:
        model = PurchaseBill
        fields = [
            "id",
            "bill_number",
            "bill_date",
            "due_date",
            "total_amount",
            "paid_amount",
            "debited_amount",
            "balance_amount",
            "status",
        ]
        read_only_fields = fields

    def get_status(self, bill: PurchaseBill) -> str:
        return services.display_status(bill)


class DebitablePurchaseBillSerializer(serializers.ModelSerializer):
    """
    Lean shape for ``GET /api/purchase-bills/debitable/`` — the Debit
    Note form's Purchase Bill selector and its "Bill Information" panel
    (original total, paid, existing debit notes, outstanding). Mirrors
    ``apps.sales.serializers.CreditableInvoiceSerializer`` — deliberately
    includes fully-paid bills too, see the view's own docstring.
    """

    balance_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    status = serializers.SerializerMethodField()

    class Meta:
        model = PurchaseBill
        fields = [
            "id",
            "bill_number",
            "bill_date",
            "due_date",
            "total_amount",
            "paid_amount",
            "debited_amount",
            "balance_amount",
            "status",
        ]
        read_only_fields = fields

    def get_status(self, bill: PurchaseBill) -> str:
        return services.display_status(bill)


class PurchaseBillDetailSerializer(serializers.ModelSerializer):
    """Full representation for the bill detail page, print view, and PDF."""

    party = BillPartySerializer(read_only=True)
    items = PurchaseBillItemSerializer(many=True, read_only=True)
    balance_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    status = serializers.SerializerMethodField()
    payment_history = serializers.SerializerMethodField()
    created_by_name = serializers.CharField(source="created_by.name", read_only=True, default="")

    class Meta:
        model = PurchaseBill
        fields = [
            "id",
            "bill_number",
            "party",
            "bill_date",
            "due_date",
            "payment_term",
            "payment_term_name",
            "payment_term_days",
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
            "paid_amount",
            "debited_amount",
            "balance_amount",
            "status",
            "notes",
            "terms_and_conditions",
            "items",
            "payment_history",
            "created_by_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_status(self, bill: PurchaseBill) -> str:
        return services.display_status(bill)

    def get_payment_history(self, bill: PurchaseBill) -> list[dict]:
        """
        Every PAID or CANCELLED Payment Out ever allocated to this bill, most
        recent first — the mirror of the Sales Invoice's own payment history
        (drafts excluded: nothing has happened for them yet). Each row's
        ``amount`` is that allocation's share, not the whole payment.
        """
        # Local import: apps.payments FKs PurchaseBill, so a module-level
        # import here would be circular at app-loading time.
        from apps.payments.models import PaymentOut

        allocations = (
            bill.payment_allocations.exclude(payment__status=PaymentOut.Status.DRAFT)
            .select_related("payment")
            .order_by("-payment__payment_date", "-id")
        )
        # The invoice serializer reads only ``payment.*`` and ``amount``,
        # which a Payment Out allocation has identically.
        return InvoicePaymentHistorySerializer(allocations, many=True).data


class PurchaseBillCreateUpdateSerializer(serializers.ModelSerializer):
    """
    Validates create/update payloads. ``company``/``bill_number``/
    ``created_by``/every computed financial field are never accepted here —
    see the module docstring. Response reuses ``PurchaseBillDetailSerializer``
    so callers always get the full recalculated object back.
    """

    items = PurchaseBillItemInputSerializer(many=True)
    payment_term = serializers.PrimaryKeyRelatedField(
        queryset=PaymentTerm.objects.none(), required=False, allow_null=True
    )

    class Meta:
        model = PurchaseBill
        fields = [
            "party",
            "bill_date",
            "payment_term",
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
            self.fields["items"].child.fields["item"].queryset = Item.objects.filter(
                company=company, is_active=True
            )
            term_queryset = PaymentTerm.objects.filter(company=company, is_active=True)
            # A bill already pointing at a term that's since been
            # deactivated must still be able to re-save without that
            # now-inactive term failing validation here.
            if self.instance is not None and self.instance.payment_term_id:
                term_queryset = term_queryset | PaymentTerm.objects.filter(
                    pk=self.instance.payment_term_id, company=company
                )
            self.fields["payment_term"].queryset = term_queryset

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if self.instance is not None and "items" not in self.initial_data:
            raise serializers.ValidationError(
                {"items": ["This field is required when updating a bill."]}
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

    def create(self, validated_data: dict[str, Any]) -> PurchaseBill:

        items_data = validated_data.pop("items")
        # Explicit client override (may be an id or an explicit null); absent
        # entirely if the client didn't send the field at all. Either way, no
        # explicit choice means "resolve the party/company default" — never
        # left unset. See apps.purchases.services.stamp_payment_term.
        explicit_term = validated_data.pop("payment_term", None)
        request = self.context["request"]
        company = request.user.company

        with transaction.atomic():
            bill = PurchaseBill(
                company=company,
                bill_number=services.generate_bill_number(company),
                created_by=request.user,
                **validated_data,
            )
            term = explicit_term or resolve_payment_term(company, bill.party)
            services.stamp_payment_term(bill, term)
            bill.save()

            lines = self._build_lines(items_data)
            try:
                services.apply_calculated_items(bill, lines)
            except services.PurchaseBillCalculationError as exc:
                raise serializers.ValidationError(exc.errors) from exc
        return bill

    def update(self, instance: PurchaseBill, validated_data: dict[str, Any]) -> PurchaseBill:

        items_data = validated_data.pop("items")
        term_explicit = "payment_term" in validated_data
        explicit_term = validated_data.pop("payment_term", None)
        party_changed = "party" in validated_data and validated_data["party"] != instance.party

        with transaction.atomic():
            for attr, value in validated_data.items():
                setattr(instance, attr, value)

            if term_explicit:
                # An explicit null means "re-resolve", same as create() —
                # not "clear the term", since a bill always needs one (or
                # the None-term/due-on-bill-date fallback).
                term = explicit_term or resolve_payment_term(instance.company, instance.party)
            elif party_changed:
                # Party changed but the term wasn't explicitly touched —
                # resolve fresh for the new party, same rule create() uses.
                term = resolve_payment_term(instance.company, instance.party)
            else:
                # Neither party nor payment_term explicitly changed (e.g.
                # only bill_date changed) — keep the same term, just
                # recompute due_date from it via stamp_payment_term below.
                term = instance.payment_term
            services.stamp_payment_term(instance, term)

            lines = self._build_lines(items_data)
            try:
                services.apply_calculated_items(instance, lines)
            except services.PurchaseBillCalculationError as exc:
                raise serializers.ValidationError(exc.errors) from exc
        return instance

    def to_representation(self, instance: PurchaseBill) -> dict:
        return PurchaseBillDetailSerializer(instance, context=self.context).data
