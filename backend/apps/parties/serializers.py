"""
Party serializers.

Format/range validation (GSTIN, PAN, non-negative amounts, choice fields) is
declared once as validators on the ``Party`` model fields
(apps/parties/models.py) and picked up automatically by these
``ModelSerializer``s — it is not repeated here. ``company`` is deliberately
never a serializer field: it is always set server-side from the
authenticated user (see apps.parties.views), never accepted from the client.

Pincode format is the one exception: it's country-specific (a 6-digit
Indian PIN vs. e.g. an alphanumeric UK postcode), so it can't be a fixed
field-level validator. ``PartyCreateUpdateSerializer.validate()`` checks it
against the Indian format only when that same address's own country is
India (or blank, which defaults to India — see the model).
"""

import re
from typing import Any

from rest_framework import serializers

from apps.settings.models import PaymentTerm
from apps.settings.services import resolve_payment_term

from .models import Party

# Indian PIN codes: 6 digits, first digit non-zero.
INDIA_PINCODE_RE = re.compile(r"^[1-9][0-9]{5}$")

# Shared by both write serializers so the field list only lives in one place.
WRITABLE_FIELDS = [
    "name",
    "party_type",
    "contact_person",
    "phone",
    "alternate_phone",
    "email",
    "billing_address",
    "billing_city",
    "billing_state",
    "billing_pincode",
    "billing_country",
    "shipping_address",
    "shipping_city",
    "shipping_state",
    "shipping_pincode",
    "shipping_country",
    "gstin",
    "pan",
    "opening_balance",
    "opening_balance_type",
    "opening_balance_date",
    "credit_limit",
    "payment_term",
    "notes",
    "is_active",
]


class PartyListSerializer(serializers.ModelSerializer):
    """Lean representation for the parties table."""

    class Meta:
        model = Party
        fields = [
            "id",
            "name",
            "party_type",
            "contact_person",
            "phone",
            "gstin",
            "opening_balance",
            "opening_balance_type",
            "is_active",
        ]
        read_only_fields = fields


class PartyDetailSerializer(serializers.ModelSerializer):
    """Full representation for the party detail page."""

    # Read-only, derived via the same resolution used everywhere else
    # (apps.settings.services.resolve_payment_term) so the detail page can
    # clearly show "Payment Terms: 60 Days" vs. "Payment Terms: Company
    # Default (30 Days)" without re-deriving the fallback logic itself.
    payment_term_name = serializers.SerializerMethodField()
    payment_term_days = serializers.SerializerMethodField()
    uses_company_default = serializers.SerializerMethodField()
    # The id of the PaymentTerm that would actually apply to a new invoice
    # for this party right now — lets a caller (e.g. the Sales Invoice
    # form) preselect the right dropdown option without re-implementing
    # resolve_payment_term's fallback logic itself.
    resolved_payment_term_id = serializers.SerializerMethodField()

    class Meta:
        model = Party
        fields = [
            "id",
            *WRITABLE_FIELDS,
            "payment_term_name",
            "payment_term_days",
            "uses_company_default",
            "resolved_payment_term_id",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def get_payment_term_name(self, obj: Party) -> str | None:
        term = resolve_payment_term(obj.company, obj)
        return term.name if term else None

    def get_payment_term_days(self, obj: Party) -> int | None:
        term = resolve_payment_term(obj.company, obj)
        return term.days if term else None

    def get_uses_company_default(self, obj: Party) -> bool:
        return obj.payment_term_id is None

    def get_resolved_payment_term_id(self, obj: Party) -> int | None:
        term = resolve_payment_term(obj.company, obj)
        return term.id if term else None


class PartyCreateUpdateSerializer(serializers.ModelSerializer):
    """
    Validates create/update payloads. ``company`` is injected by the view,
    never accepted here. The response after a successful create/update
    reuses ``PartyDetailSerializer`` so callers always get the full object
    back (including ``id``/timestamps) without duplicating the field list.
    """

    payment_term = serializers.PrimaryKeyRelatedField(
        queryset=PaymentTerm.objects.none(), required=False, allow_null=True
    )

    class Meta:
        model = Party
        fields = WRITABLE_FIELDS

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        company = getattr(getattr(request, "user", None), "company", None)
        if company is not None:
            queryset = PaymentTerm.objects.filter(company=company, is_active=True)
            # A party already pointing at a term that's since been
            # deactivated must still be able to re-save its OTHER fields
            # without that now-inactive term failing validation here.
            if self.instance is not None and self.instance.payment_term_id:
                queryset = queryset | PaymentTerm.objects.filter(
                    pk=self.instance.payment_term_id, company=company
                )
            self.fields["payment_term"].queryset = queryset

    def validate_name(self, value: str) -> str:
        value = value.strip()
        if not value:
            raise serializers.ValidationError("This field is required.")
        return value

    def validate(self, attrs: dict) -> dict:
        for prefix in ("billing", "shipping"):
            pincode = attrs.get(f"{prefix}_pincode", "")
            if not pincode:
                continue
            country_field = f"{prefix}_country"
            if country_field in attrs:
                country = attrs[country_field]
            elif self.instance is not None:
                country = getattr(self.instance, country_field)
            else:
                country = "India"
            if country in ("", "India") and not INDIA_PINCODE_RE.match(pincode):
                raise serializers.ValidationError(
                    {f"{prefix}_pincode": ["Enter a valid 6-digit pincode."]}
                )
        return attrs

    def to_representation(self, instance: Party) -> dict:
        return PartyDetailSerializer(instance, context=self.context).data


# ---------------------------------------------------------------------------
# Party Ledger
# ---------------------------------------------------------------------------


class PartyLedgerEntrySerializer(serializers.Serializer):
    """
    One row of ``GET /api/parties/{id}/ledger/`` — a plain ``Serializer``
    (not ``ModelSerializer``) since entries are normalized dicts built by
    ``apps.parties.services.get_party_ledger_entries``, not a Django model
    (see that module's docstring for why there's deliberately no
    ``LedgerEntry`` model at all).
    """

    id = serializers.CharField()
    entry_type = serializers.CharField()
    entry_type_display = serializers.CharField()
    transaction_date = serializers.DateField(allow_null=True)
    transaction_number = serializers.CharField()
    description = serializers.CharField()
    debit_amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    credit_amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    balance = serializers.DecimalField(max_digits=12, decimal_places=2)
    balance_label = serializers.SerializerMethodField()
    reference_type = serializers.CharField()
    reference_id = serializers.IntegerField(allow_null=True)
    payment_mode = serializers.CharField(allow_null=True)
    notes = serializers.CharField()

    def get_balance_label(self, entry: dict) -> str:
        ledger_type = self.context["ledger_type"]
        balance = entry["balance"]
        if balance == 0:
            return "Settled"
        in_natural_direction = balance > 0
        if ledger_type == "CUSTOMER":
            return "Receivable" if in_natural_direction else "Advance"
        return "Payable" if in_natural_direction else "Advance"


class PartyLedgerSummarySerializer(serializers.Serializer):
    """``GET /api/parties/{id}/ledger/summary/`` — the ledger page's summary cards (spec §21/§25)."""

    party = serializers.SerializerMethodField()
    ledger_type = serializers.SerializerMethodField()
    from_date = serializers.SerializerMethodField()
    to_date = serializers.SerializerMethodField()
    opening_balance = serializers.DecimalField(max_digits=12, decimal_places=2)
    opening_balance_label = serializers.SerializerMethodField()
    total_debit = serializers.DecimalField(max_digits=12, decimal_places=2)
    total_credit = serializers.DecimalField(max_digits=12, decimal_places=2)
    closing_balance = serializers.DecimalField(max_digits=12, decimal_places=2)
    closing_balance_label = serializers.SerializerMethodField()
    entry_count = serializers.IntegerField()
    total_sales_invoices = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False
    )
    total_payments_in = serializers.DecimalField(max_digits=12, decimal_places=2, required=False)
    total_credit_notes = serializers.DecimalField(max_digits=12, decimal_places=2, required=False)
    total_purchase_bills = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False
    )
    total_payments_out = serializers.DecimalField(max_digits=12, decimal_places=2, required=False)
    total_debit_notes = serializers.DecimalField(max_digits=12, decimal_places=2, required=False)

    def get_party(self, _obj: dict) -> dict:
        party: Party = self.context["party"]
        return {
            "id": party.id,
            "name": party.name,
            "party_type": party.party_type,
            "phone": party.phone,
            "email": party.email,
        }

    def get_ledger_type(self, _obj: dict) -> str:
        return self.context["ledger_type"]

    def get_from_date(self, _obj: dict) -> Any:
        return self.context.get("from_date")

    def get_to_date(self, _obj: dict) -> Any:
        return self.context.get("to_date")

    def _label(self, balance, natural_label: str) -> str:
        if balance == 0:
            return "Settled"
        return natural_label if balance > 0 else "Advance"

    def get_opening_balance_label(self, obj: dict) -> str:
        natural = "Receivable" if self.context["ledger_type"] == "CUSTOMER" else "Payable"
        return self._label(obj["opening_balance"], natural)

    def get_closing_balance_label(self, obj: dict) -> str:
        natural = "Receivable" if self.context["ledger_type"] == "CUSTOMER" else "Payable"
        return self._label(obj["closing_balance"], natural)
