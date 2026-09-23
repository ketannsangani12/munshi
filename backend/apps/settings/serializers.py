"""
Payment Term serializers.

``is_default`` is deliberately read-only here — it can only be changed via
the dedicated ``POST /api/settings/payment-terms/{id}/set-default/``
action (see views.py), which does the atomic "clear the old default, set
the new one" dance in ``apps.settings.services.set_default_payment_term``.
Allowing it through the plain create/update payload would make that
invariant easy to violate by accident.
"""

from rest_framework import serializers

from .models import PaymentTerm


class PaymentTermSerializer(serializers.ModelSerializer):
    display_label = serializers.CharField(read_only=True)

    class Meta:
        model = PaymentTerm
        fields = [
            "id",
            "name",
            "days",
            "description",
            "is_default",
            "is_active",
            "display_label",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "is_default", "display_label", "created_at", "updated_at"]

    def validate_name(self, value: str) -> str:
        value = value.strip()
        if not value:
            raise serializers.ValidationError("This field is required.")
        return value

    def validate_days(self, value: int) -> int:
        if value < 0:
            raise serializers.ValidationError("Days cannot be negative.")
        return value

    def validate(self, attrs: dict) -> dict:
        name = attrs.get("name", getattr(self.instance, "name", None))
        request = self.context.get("request")
        company = getattr(getattr(request, "user", None), "company", None)
        if company is not None and name:
            queryset = PaymentTerm.objects.filter(company=company, name=name)
            if self.instance is not None:
                queryset = queryset.exclude(pk=self.instance.pk)
            if queryset.exists():
                raise serializers.ValidationError(
                    {"name": ["A payment term with this name already exists."]}
                )
        return attrs
