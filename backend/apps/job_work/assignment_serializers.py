from decimal import Decimal

from django.utils import timezone
from rest_framework import serializers

from .models import JobWorkAssignment, JobWorkDelivery, JobWorkHistory


class JobWorkAssignmentSerializer(serializers.ModelSerializer):
    machine_number = serializers.CharField(source="machine.machine_number")
    machine_name = serializers.CharField(source="machine.machine_name")
    karigar_name = serializers.CharField(source="karigar.name")
    unit = serializers.IntegerField(source="job_work_entry.unit_id")
    unit_name = serializers.CharField(source="job_work_entry.unit.name")
    assigned_at = serializers.DateTimeField(source="created_at")
    assigned_by_name = serializers.CharField(source="assigned_by.name", default="")
    cancelled_by_name = serializers.CharField(source="cancelled_by.name", default="")

    production_duration_seconds = serializers.SerializerMethodField()

    def get_production_duration_seconds(self, assignment):
        if assignment.started_at is None:
            return None
        end = assignment.completed_at or timezone.now()
        return max(0, int((end - assignment.started_at).total_seconds()))

    class Meta:
        model = JobWorkAssignment
        fields = [
            "id",
            "job_work_entry",
            "machine",
            "machine_number",
            "machine_name",
            "karigar",
            "karigar_name",
            "assigned_quantity",
            "unit",
            "unit_name",
            "assignment_date",
            "status",
            "notes",
            "assigned_by",
            "assigned_by_name",
            "assigned_at",
            "updated_at",
            "started_at",
            "started_by",
            "completed_at",
            "completed_by",
            "ready_at",
            "ready_by",
            "production_duration_seconds",
            "cancelled_at",
            "cancelled_by",
            "cancelled_by_name",
            "cancellation_reason",
        ]
        read_only_fields = fields


class JobWorkAssignmentWriteSerializer(serializers.Serializer):
    machine = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    karigar = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    assigned_quantity = serializers.DecimalField(
        max_digits=14, decimal_places=3, min_value=Decimal("0.001")
    )
    assignment_date = serializers.DateField()
    notes = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        read_only = {
            "status",
            "job_work_entry",
            "job_work_entry_id",
            "unit",
            "unit_id",
            "started_at",
            "started_by",
            "started_by_id",
            "completed_at",
            "completed_by",
            "ready_at",
            "ready_by",
            "completed_by_id",
            "production_duration_seconds",
        }
        attempted = sorted(read_only.intersection(self.initial_data))
        if attempted:
            raise serializers.ValidationError(
                {field: ["This field is read-only."] for field in attempted}
            )
        return attrs


class CancelAssignmentSerializer(serializers.Serializer):
    cancellation_reason = serializers.CharField(required=False, default="", allow_blank=True)


class CompleteProductionSerializer(serializers.Serializer):
    completion_date = serializers.DateField()


class JobWorkHistorySerializer(serializers.ModelSerializer):
    performed_by_name = serializers.CharField(source="performed_by.name", default="")

    class Meta:
        model = JobWorkHistory
        fields = [
            "id",
            "job_work_entry",
            "assignment",
            "action_type",
            "description",
            "old_values",
            "new_values",
            "performed_by",
            "performed_by_name",
            "created_at",
        ]
        read_only_fields = fields


class JobWorkDeliverySerializer(serializers.ModelSerializer):
    party_name = serializers.CharField(source="job_work_entry.party.name", read_only=True)
    created_by_name = serializers.CharField(source="created_by.name", read_only=True, default="")

    class Meta:
        model = JobWorkDelivery
        fields = [
            "id",
            "job_work_entry",
            "party_name",
            "challan_number",
            "delivery_date",
            "quantity",
            "notes",
            "created_by",
            "created_by_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "job_work_entry",
            "party_name",
            "created_by",
            "created_by_name",
            "created_at",
            "updated_at",
        ]


class JobWorkDeliveryWriteSerializer(serializers.Serializer):
    challan_number = serializers.CharField(max_length=100, trim_whitespace=True)
    delivery_date = serializers.DateField()
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, min_value=Decimal("0.001"))
    notes = serializers.CharField(required=False, allow_blank=True, max_length=5000)
