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
from apps.settings.models import PaymentTerm
from apps.settings.services import resolve_payment_term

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


class InvoiceCompanySerializer(serializers.Serializer):
    """
    The seller's letterhead for the print view — the invoice's own company
    (never another), the same fields the PDF header prints.
    """

    name = serializers.CharField()
    address = serializers.CharField()
    pincode = serializers.CharField()
    phone = serializers.CharField()
    email = serializers.CharField()
    gstin = serializers.CharField()
    state = serializers.CharField()
    logo_url = serializers.SerializerMethodField()
    signature_url = serializers.SerializerMethodField()
    additional_fields = serializers.SerializerMethodField()

    def _absolute(self, field) -> str | None:
        if not field:
            return None
        request = self.context.get("request")
        return request.build_absolute_uri(field.url) if request else field.url

    def get_logo_url(self, company) -> str | None:
        return self._absolute(company.logo)

    def get_signature_url(self, company) -> str | None:
        return self._absolute(company.signature)

    def get_additional_fields(self, company) -> list[dict]:
        """Only the firm's custom fields marked to print, with a value."""
        return [
            {"label": field["label"], "value": field["value"]}
            for field in company.additional_fields or []
            if field.get("show_on_invoice", True) and field.get("value")
        ]


class InvoicePaymentHistorySerializer(serializers.Serializer):
    """
    One row of an invoice's payment history — a receipt of money actually
    applied to it via ``apps.payments.models.PaymentInAllocation``. Built
    from an allocation row (not a ``PaymentIn`` directly), so ``amount`` is
    this specific allocation's share, not the whole payment.
    """

    payment_id = serializers.IntegerField(source="payment.id")
    payment_number = serializers.CharField(source="payment.payment_number")
    payment_date = serializers.DateField(source="payment.payment_date")
    payment_mode = serializers.CharField(source="payment.payment_mode")
    reference_number = serializers.CharField(source="payment.reference_number")
    payment_status = serializers.CharField(source="payment.status")
    amount = serializers.DecimalField(max_digits=12, decimal_places=2)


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
            "payment_term_name",
            "party",
            "party_name",
            "grand_total",
            "paid_amount",
            "credited_amount",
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
            "credited_amount",
            "balance_amount",
            "status",
        ]
        read_only_fields = fields

    def get_status(self, invoice: SalesInvoice) -> str:
        return services.display_status(invoice)


class CreditableInvoiceSerializer(serializers.ModelSerializer):
    """
    Lean shape for ``GET /api/sales/invoices/creditable/`` — the Credit
    Note form's Sales Invoice selector and its "Invoice Information" panel
    (original total, paid, existing credit notes, outstanding). Mirrors
    ``OutstandingInvoiceSerializer`` but deliberately includes fully-paid
    invoices too — see the view's own docstring.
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
            "credited_amount",
            "balance_amount",
            "status",
        ]
        read_only_fields = fields

    def get_status(self, invoice: SalesInvoice) -> str:
        return services.display_status(invoice)


class SalesInvoiceDetailSerializer(serializers.ModelSerializer):
    """Full representation for the invoice detail page, print view, and PDF."""

    company = InvoiceCompanySerializer(read_only=True)
    party = InvoicePartySerializer(read_only=True)
    items = SalesInvoiceItemSerializer(many=True, read_only=True)
    balance_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    status = serializers.SerializerMethodField()
    created_by_name = serializers.CharField(source="created_by.name", read_only=True, default="")
    payment_history = serializers.SerializerMethodField()

    class Meta:
        model = SalesInvoice
        fields = [
            "id",
            "invoice_number",
            "company",
            "party",
            "invoice_date",
            "due_date",
            "payment_term",
            "payment_term_name",
            "payment_term_days",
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
            "credited_amount",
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

    def get_status(self, invoice: SalesInvoice) -> str:
        return services.display_status(invoice)

    def get_payment_history(self, invoice: SalesInvoice) -> list[dict]:
        """
        Every RECEIVED or CANCELLED payment ever allocated to this invoice
        (most recent first) — draft allocations are excluded since nothing
        has actually happened for them yet (see
        ``apps.payments.services.receive_payment_in``: a draft's
        allocations don't count toward ``paid_amount`` until received, so
        they aren't "history").
        """
        # Local import: apps.payments depends on apps.sales (it FKs
        # SalesInvoice), so importing it at module level here — the
        # reverse direction — would be a circular import at Django's
        # app-loading time (same pattern as
        # apps.sales.services.recalculate_paid_amount).
        from apps.payments.models import PaymentIn

        allocations = (
            invoice.payment_allocations.exclude(payment__status=PaymentIn.Status.DRAFT)
            .select_related("payment")
            .order_by("-payment__payment_date", "-id")
        )
        return InvoicePaymentHistorySerializer(allocations, many=True).data


class SalesInvoiceCreateUpdateSerializer(serializers.ModelSerializer):
    """
    Validates create/update payloads. ``company``/``invoice_number``/
    ``created_by``/every computed financial field are never accepted here —
    see the module docstring. Response reuses ``SalesInvoiceDetailSerializer``
    so callers always get the full recalculated object back.
    """

    items = SalesInvoiceItemInputSerializer(many=True)
    payment_term = serializers.PrimaryKeyRelatedField(
        queryset=PaymentTerm.objects.none(), required=False, allow_null=True
    )

    class Meta:
        model = SalesInvoice
        fields = [
            "party",
            "invoice_date",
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
                party_type__in=[Party.PartyType.CUSTOMER, Party.PartyType.BOTH],
            )
            self.fields["items"].child.fields["item"].queryset = Item.objects.filter(
                company=company, is_active=True
            )
            term_queryset = PaymentTerm.objects.filter(company=company, is_active=True)
            # An invoice already pointing at a term that's since been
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
                {"items": ["This field is required when updating an invoice."]}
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
        # Explicit client override (may be an id or an explicit null); absent
        # entirely if the client didn't send the field at all. Either way, no
        # explicit choice means "resolve the party/company default" — never
        # left unset. See apps.sales.services.stamp_payment_term.
        explicit_term = validated_data.pop("payment_term", None)
        request = self.context["request"]
        company = request.user.company

        with transaction.atomic():
            invoice = SalesInvoice(
                company=company,
                invoice_number=services.generate_invoice_number(company),
                created_by=request.user,
                **validated_data,
            )
            term = explicit_term or resolve_payment_term(company, invoice.party)
            services.stamp_payment_term(invoice, term)
            invoice.save()

            lines = self._build_lines(items_data)
            try:
                services.apply_calculated_items(invoice, lines)
            except services.InvoiceCalculationError as exc:
                raise serializers.ValidationError(exc.errors) from exc
        return invoice

    def update(self, instance: SalesInvoice, validated_data: dict[str, Any]) -> SalesInvoice:

        items_data = validated_data.pop("items")
        term_explicit = "payment_term" in validated_data
        explicit_term = validated_data.pop("payment_term", None)
        party_changed = "party" in validated_data and validated_data["party"] != instance.party

        with transaction.atomic():
            for attr, value in validated_data.items():
                setattr(instance, attr, value)

            if term_explicit:
                # An explicit null means "re-resolve", same as create() —
                # not "clear the term", since an invoice always needs one
                # (or the None-term/due-on-invoice-date fallback).
                term = explicit_term or resolve_payment_term(instance.company, instance.party)
            elif party_changed:
                # Party changed but the term wasn't explicitly touched —
                # resolve fresh for the new party, same rule create() uses.
                term = resolve_payment_term(instance.company, instance.party)
            else:
                # Neither party nor payment_term explicitly changed (e.g.
                # only invoice_date changed) — keep the same term, just
                # recompute due_date from it via stamp_payment_term below.
                term = instance.payment_term
            services.stamp_payment_term(instance, term)

            lines = self._build_lines(items_data)
            try:
                services.apply_calculated_items(instance, lines)
            except services.InvoiceCalculationError as exc:
                raise serializers.ValidationError(exc.errors) from exc
        return instance

    def to_representation(self, instance: SalesInvoice) -> dict:
        return SalesInvoiceDetailSerializer(instance, context=self.context).data
