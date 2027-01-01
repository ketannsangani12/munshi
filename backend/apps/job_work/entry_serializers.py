from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers

from apps.items.models import Unit
from apps.parties.models import Party

from .assignment_services import create_assignment, validate_entry_correction
from .assignment_summary import PRODUCTION_PROGRESS_CHOICES, PROGRESS_CHOICES, assignment_summary
from .models import JobWorkEntry
from .serializers import JobWorkMasterSerializer


class JobWorkEntrySerializer(JobWorkMasterSerializer):
    party_name = serializers.CharField(source="party.name", read_only=True)
    unit_name = serializers.CharField(source="unit.name", read_only=True)
    created_by_name = serializers.CharField(source="created_by.name", read_only=True, default="")

    class Meta:
        model = JobWorkEntry
        fields = [
            "id",
            "party",
            "party_name",
            "challan_number",
            "design_number",
            "received_date",
            "quantity",
            "unit",
            "unit_name",
            "status",
            "notes",
            "created_by",
            "created_by_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "status", "created_by", "created_at", "updated_at"]
        extra_kwargs = {"received_date": {"required": True}}

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        company_id = getattr(getattr(request, "user", None), "company_id", None)
        for name, model in (("party", Party), ("unit", Unit)):
            current_id = getattr(self.instance, f"{name}_id", None)
            fields[name].queryset = model.objects.filter(
                Q(is_active=True) | Q(pk=current_id), company_id=company_id
            )
        return fields

    def validate_received_date(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("Received date cannot be in the future.")
        return value

    def validate(self, attrs):
        if "status" in self.initial_data:
            raise serializers.ValidationError({"status": ["Status is read-only."]})
        if self.instance is not None:
            validate_entry_correction(self.instance, attrs)
        return attrs

    def to_representation(self, instance):
        return {**super().to_representation(instance), **assignment_summary(instance)}


class MachineJobWorkEntrySerializer(JobWorkEntrySerializer):
    karigar = serializers.IntegerField(min_value=1, max_value=2**63 - 1, write_only=True)

    class Meta(JobWorkEntrySerializer.Meta):
        fields = [*JobWorkEntrySerializer.Meta.fields, "karigar"]

    def create(self, validated_data):
        machine_id = validated_data.pop("machine_id")
        karigar_id = validated_data.pop("karigar")
        entry = super().create(validated_data)
        assignment = create_assignment(
            entry.pk,
            entry.created_by,
            {
                "machine": machine_id,
                "karigar": karigar_id,
                "assigned_quantity": entry.quantity,
                "assignment_date": timezone.localdate(),
            },
        )
        return assignment.job_work_entry


class JobWorkEntryFiltersSerializer(serializers.Serializer):
    party = serializers.IntegerField(required=False, min_value=1, max_value=2**63 - 1)
    unit = serializers.IntegerField(required=False, min_value=1, max_value=2**63 - 1)
    challan_number = serializers.CharField(required=False, max_length=100)
    design_number = serializers.CharField(required=False, max_length=100)
    received_date_from = serializers.DateField(required=False)
    received_date_to = serializers.DateField(required=False)
    status = serializers.ChoiceField(choices=JobWorkEntry.Status.choices, required=False)
    machine = serializers.IntegerField(required=False, min_value=1, max_value=2**63 - 1)
    karigar = serializers.IntegerField(required=False, min_value=1, max_value=2**63 - 1)
    assignment_progress = serializers.ChoiceField(choices=PROGRESS_CHOICES, required=False)

    production_progress = serializers.ChoiceField(
        choices=PRODUCTION_PROGRESS_CHOICES, required=False
    )
    delivery_status = serializers.ChoiceField(
        choices=("PENDING", "READY_TO_DELIVER", "PARTIALLY_DELIVERED", "DELIVERED"),
        required=False,
    )

    def validate(self, attrs):
        start = attrs.get("received_date_from")
        end = attrs.get("received_date_to")
        if start and end and start > end:
            raise serializers.ValidationError(
                {"received_date_to": ["Received to date must be on or after the from date."]}
            )
        return attrs
