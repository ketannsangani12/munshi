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

from rest_framework import serializers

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
    "credit_limit",
    "payment_terms_days",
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

    class Meta:
        model = Party
        fields = [
            "id",
            *WRITABLE_FIELDS,
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class PartyCreateUpdateSerializer(serializers.ModelSerializer):
    """
    Validates create/update payloads. ``company`` is injected by the view,
    never accepted here. The response after a successful create/update
    reuses ``PartyDetailSerializer`` so callers always get the full object
    back (including ``id``/timestamps) without duplicating the field list.
    """

    class Meta:
        model = Party
        fields = WRITABLE_FIELDS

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
