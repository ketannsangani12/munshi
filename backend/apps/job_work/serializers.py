from django.db import IntegrityError, transaction
from django.db.models import Value
from django.db.models.functions import Lower
from rest_framework import serializers

from apps.common.validators import PHONE_RE

from .models import MACHINE_NUMBER_UNIQUE_CONSTRAINT, JobWorkAssignment, Karigar, Machine

DUPLICATE_MACHINE_NUMBER = "A machine with this number already exists in your company."


class JobWorkMasterSerializer(serializers.ModelSerializer):
    def update(self, instance, validated_data):
        if validated_data:
            for field, value in validated_data.items():
                setattr(instance, field, value)
            instance.save(update_fields=[*validated_data, "updated_at"])
        return instance


class CurrentProductionSerializer(serializers.ModelSerializer):
    party_name = serializers.CharField(source="job_work_entry.party.name")
    challan_number = serializers.CharField(source="job_work_entry.challan_number")
    design_number = serializers.CharField(source="job_work_entry.design_number")
    unit_name = serializers.CharField(source="job_work_entry.unit.name")
    machine_number = serializers.CharField(source="machine.machine_number")
    karigar_name = serializers.CharField(source="karigar.name")

    class Meta:
        model = JobWorkAssignment
        fields = [
            "id",
            "job_work_entry",
            "party_name",
            "challan_number",
            "design_number",
            "machine_number",
            "karigar_name",
            "assigned_quantity",
            "unit_name",
            "started_at",
        ]
        read_only_fields = fields


class MachineSerializer(JobWorkMasterSerializer):
    class Meta:
        model = Machine
        fields = [
            "id",
            "machine_number",
            "machine_name",
            "is_active",
            "notes",
            "created_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_by", "created_at", "updated_at"]

    def to_representation(self, instance):
        running = getattr(instance, "running_assignments", [])
        return {
            **super().to_representation(instance),
            "production_status": "RUNNING" if running else "IDLE",
            "current_assignment": CurrentProductionSerializer(running[0]).data if running else None,
            "pending_assignment_count": getattr(instance, "pending_assignment_count", 0),
        }

    def validate_machine_number(self, value: str) -> str:
        company_id = self.context["request"].user.company_id
        machines = Machine.objects.filter(company_id=company_id).alias(
            lower_number=Lower("machine_number")
        )
        if self.instance is not None:
            machines = machines.exclude(pk=self.instance.pk)
        if machines.filter(lower_number=Lower(Value(value))).exists():
            raise serializers.ValidationError(DUPLICATE_MACHINE_NUMBER)
        return value

    def save(self, **kwargs) -> Machine:
        try:
            with transaction.atomic():
                return super().save(**kwargs)
        except IntegrityError as error:
            # The database also enforces uniqueness if two valid requests race.
            constraint = getattr(getattr(error.__cause__, "diag", None), "constraint_name", None)
            if constraint == MACHINE_NUMBER_UNIQUE_CONSTRAINT:
                raise serializers.ValidationError(
                    {"machine_number": [DUPLICATE_MACHINE_NUMBER]}
                ) from error
            raise


class MachineOptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Machine
        fields = ["id", "machine_number", "machine_name"]
        read_only_fields = fields


class KarigarSerializer(JobWorkMasterSerializer):
    class Meta:
        model = Karigar
        fields = [
            "id",
            "name",
            "mobile_number",
            "is_active",
            "notes",
            "created_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_by", "created_at", "updated_at"]

    def to_representation(self, instance):
        running = getattr(instance, "running_assignments", [])
        return {
            **super().to_representation(instance),
            "running_assignment_count": len(running),
            "current_machine_numbers": list(
                dict.fromkeys(item.machine.machine_number for item in running)
            ),
            "current_challan_numbers": list(
                dict.fromkeys(item.job_work_entry.challan_number for item in running)
            ),
            "current_assignments": CurrentProductionSerializer(running, many=True).data,
        }

    def validate_mobile_number(self, value: str) -> str:
        digits = sum(character in "0123456789" for character in value)
        if value and (not PHONE_RE.fullmatch(value) or digits < 6 or "+" in value[1:]):
            raise serializers.ValidationError("Enter a valid mobile number.")
        return value


class KarigarOptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Karigar
        fields = ["id", "name"]
        read_only_fields = fields
