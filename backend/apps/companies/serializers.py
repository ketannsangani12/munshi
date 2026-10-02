"""
Firm profile (Settings → Edit Firm). The company is always the requesting
user's own (``request.user.company``) — there is no company id in the URL
or body to tamper with.
"""

from __future__ import annotations

import re
from typing import Any

from rest_framework import serializers

from apps.parties.models import GSTIN_VALIDATOR

from .models import Company

MAX_IMAGE_BYTES = 2 * 1024 * 1024
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_ADDITIONAL_FIELDS = 10
PHONE_RE = re.compile(r"^[0-9+\-\s()]{6,20}$")
PINCODE_RE = re.compile(r"^[1-9][0-9]{5}$")


def _validate_image(image):
    if image is None:
        return image
    if image.size > MAX_IMAGE_BYTES:
        raise serializers.ValidationError("Image must be 2 MB or smaller.")
    # ImageField has already opened it with Pillow; only accept web formats.
    format_ = getattr(getattr(image, "image", None), "format", None)
    if format_ and format_.upper() not in ALLOWED_IMAGE_FORMATS:
        raise serializers.ValidationError("Upload a PNG, JPG or WEBP image.")
    return image


class AdditionalFieldSerializer(serializers.Serializer):
    label = serializers.CharField(max_length=40)
    value = serializers.CharField(max_length=100, allow_blank=True)
    show_on_invoice = serializers.BooleanField(default=True)


class CompanyProfileSerializer(serializers.ModelSerializer):
    logo_url = serializers.SerializerMethodField()
    signature_url = serializers.SerializerMethodField()
    additional_fields = AdditionalFieldSerializer(many=True, required=False)
    # Write-only switches to clear an image (a multipart form can't send "null").
    remove_logo = serializers.BooleanField(write_only=True, required=False, default=False)
    remove_signature = serializers.BooleanField(write_only=True, required=False, default=False)

    class Meta:
        model = Company
        fields = [
            "name",
            "gstin",
            "phone",
            "email",
            "address",
            "pincode",
            "state",
            "business_type",
            "business_category",
            "description",
            "logo",
            "signature",
            "logo_url",
            "signature_url",
            "additional_fields",
            "remove_logo",
            "remove_signature",
        ]
        extra_kwargs = {
            "name": {"label": "Business name"},
            "logo": {"write_only": True, "required": False},
            "signature": {"write_only": True, "required": False},
        }

    def _absolute(self, field) -> str | None:
        if not field:
            return None
        request = self.context.get("request")
        return request.build_absolute_uri(field.url) if request else field.url

    def get_logo_url(self, company: Company) -> str | None:
        return self._absolute(company.logo)

    def get_signature_url(self, company: Company) -> str | None:
        return self._absolute(company.signature)

    def validate_name(self, value: str) -> str:
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Business name is required.")
        if Company.objects.exclude(pk=self.instance.pk).filter(name__iexact=value).exists():
            raise serializers.ValidationError("Another business already uses this name.")
        return value

    def validate_gstin(self, value: str) -> str:
        value = value.strip().upper()
        if value:
            GSTIN_VALIDATOR(value)
        return value

    def validate_phone(self, value: str) -> str:
        value = value.strip()
        if value and not PHONE_RE.match(value):
            raise serializers.ValidationError("Enter a valid phone number.")
        return value

    def validate_pincode(self, value: str) -> str:
        value = value.strip()
        if value and not PINCODE_RE.match(value):
            raise serializers.ValidationError("Enter a valid 6-digit pincode.")
        return value

    def validate_logo(self, value):
        return _validate_image(value)

    def validate_signature(self, value):
        return _validate_image(value)

    def validate_additional_fields(self, value: list[dict]) -> list[dict]:
        if len(value) > MAX_ADDITIONAL_FIELDS:
            raise serializers.ValidationError(f"Add at most {MAX_ADDITIONAL_FIELDS} fields.")
        labels = [field["label"].strip().lower() for field in value]
        if len(labels) != len(set(labels)):
            raise serializers.ValidationError("Each field needs a different name.")
        # PATCH (partial) skips field defaults, so apply show_on_invoice's here.
        return [
            {
                "label": field["label"].strip(),
                "value": field.get("value", "").strip(),
                "show_on_invoice": field.get("show_on_invoice", True),
            }
            for field in value
        ]

    def update(self, instance: Company, validated_data: dict[str, Any]) -> Company:
        for image_field in ("logo", "signature"):
            remove = validated_data.pop(f"remove_{image_field}", False)
            new_image = validated_data.get(image_field)
            old_image = getattr(instance, image_field)
            if (remove or new_image) and old_image:
                # Don't leave orphaned files behind when an image is replaced or cleared.
                old_image.delete(save=False)
            if remove and not new_image:
                setattr(instance, image_field, "")
        return super().update(instance, validated_data)
