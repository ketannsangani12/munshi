from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

from apps.common.models import TimeStampedModel

RUNNING_MACHINE_CONSTRAINT = "uq_jw_one_running_per_machine"
MACHINE_NUMBER_UNIQUE_CONSTRAINT = "uq_job_work_machine_company_number"


class Machine(TimeStampedModel):
    company = models.ForeignKey("companies.Company", on_delete=models.PROTECT)
    machine_number = models.CharField(max_length=50)
    machine_name = models.CharField(max_length=150, blank=True)
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="machines_created",
    )

    class Meta:
        db_table = "job_work_machines"
        ordering = ["machine_number", "id"]
        constraints = [
            models.UniqueConstraint(
                Lower("machine_number"), "company", name=MACHINE_NUMBER_UNIQUE_CONSTRAINT
            ),
            models.CheckConstraint(
                condition=~models.Q(machine_number__regex=r"^\s|\s$|^$"),
                name="ck_job_work_machine_number_trimmed",
            ),
        ]

    def save(self, *args, **kwargs):
        self.machine_number = self.machine_number.strip()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.machine_number


class Karigar(TimeStampedModel):
    company = models.ForeignKey("companies.Company", on_delete=models.PROTECT)
    name = models.CharField(max_length=150)
    mobile_number = models.CharField(max_length=20, blank=True)
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="karigars_created",
    )

    class Meta:
        db_table = "job_work_karigars"
        ordering = ["name", "id"]
        indexes = [
            models.Index(
                fields=["company", "is_active", "name", "id"], name="jw_karigar_company_status_idx"
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(name__regex=r"^\s|\s$|^$"),
                name="ck_job_work_karigar_name_trimmed",
            ),
        ]

    def save(self, *args, **kwargs):
        self.name = self.name.strip()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class JobWorkEntry(TimeStampedModel):
    class Status(models.TextChoices):
        RECEIVED = "RECEIVED", "Received"
        ASSIGNED = "ASSIGNED", "Assigned"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        COMPLETED = "COMPLETED", "Completed"
        READY_TO_DELIVER = "READY_TO_DELIVER", "Ready to Deliver"
        DELIVERED = "DELIVERED", "Delivered"

    company = models.ForeignKey("companies.Company", on_delete=models.PROTECT)
    party = models.ForeignKey("parties.Party", on_delete=models.PROTECT)
    challan_number = models.CharField(max_length=100)
    design_number = models.CharField(max_length=100)
    received_date = models.DateField(default=timezone.localdate)
    quantity = models.DecimalField(
        max_digits=14, decimal_places=3, validators=[MinValueValidator(Decimal("0.001"))]
    )
    unit = models.ForeignKey("items.Unit", on_delete=models.PROTECT)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.RECEIVED)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="job_work_entries_created",
    )

    class Meta:
        db_table = "job_work_entries"
        ordering = ["-received_date", "-created_at", "-id"]
        indexes = [
            models.Index(
                fields=["company", "-received_date", "-created_at", "-id"],
                name="jw_entry_company_received_idx",
            ),
            models.Index("company", Lower("challan_number"), name="jw_entry_company_challan_idx"),
            models.Index(fields=["company", "party"], name="jw_entry_company_party_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="ck_jw_entry_qty_positive"
            ),
            models.CheckConstraint(
                condition=~models.Q(challan_number__regex=r"^\s|\s$|^$")
                & ~models.Q(design_number__regex=r"^\s|\s$|^$"),
                name="ck_jw_entry_numbers_trimmed",
            ),
        ]

    def save(self, *args, **kwargs):
        self.challan_number = self.challan_number.strip()
        self.design_number = self.design_number.strip()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.challan_number} / {self.design_number}"


class JobWorkAssignment(TimeStampedModel):
    class Status(models.TextChoices):
        ASSIGNED = "ASSIGNED", "Assigned"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    company = models.ForeignKey("companies.Company", on_delete=models.PROTECT)
    job_work_entry = models.ForeignKey(
        JobWorkEntry, on_delete=models.PROTECT, related_name="assignments"
    )
    machine = models.ForeignKey(Machine, on_delete=models.PROTECT)
    karigar = models.ForeignKey(Karigar, on_delete=models.PROTECT)
    assigned_quantity = models.DecimalField(
        max_digits=14, decimal_places=3, validators=[MinValueValidator(Decimal("0.001"))]
    )
    assignment_date = models.DateField(default=timezone.localdate)
    status = models.CharField(max_length=11, choices=Status.choices, default=Status.ASSIGNED)
    notes = models.TextField(blank=True)
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    started_at = models.DateTimeField(null=True, blank=True)
    started_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    completed_at = models.DateTimeField(null=True, blank=True)
    completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    ready_at = models.DateTimeField(null=True, blank=True)
    ready_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    cancellation_reason = models.TextField(blank=True)

    class Meta:
        db_table = "job_work_assignments"
        ordering = ["-assignment_date", "-id"]
        indexes = [
            models.Index(fields=["company", "status"], name="jw_assignment_company_status"),
            models.Index(
                fields=["company", "machine", "status"], name="jw_assignment_machine_status"
            ),
            models.Index(
                fields=["company", "karigar", "status"], name="jw_assignment_karigar_status"
            ),
            models.Index(
                fields=["job_work_entry", "status"], name="jw_assignment_entry_status_idx"
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(assigned_quantity__gt=0), name="ck_jw_assignment_qty_positive"
            ),
            models.UniqueConstraint(
                fields=["machine"],
                condition=models.Q(status="IN_PROGRESS"),
                name=RUNNING_MACHINE_CONSTRAINT,
            ),
            models.CheckConstraint(
                condition=models.Q(completed_at__isnull=True)
                | (
                    models.Q(started_at__isnull=False)
                    & models.Q(completed_at__gte=models.F("started_at"))
                ),
                name="ck_jw_production_timestamp_order",
            ),
            models.CheckConstraint(
                condition=~models.Q(status__in=["IN_PROGRESS", "COMPLETED"])
                | models.Q(started_at__isnull=False),
                name="ck_jw_started_production_has_time",
            ),
            models.CheckConstraint(
                condition=~models.Q(status="COMPLETED") | models.Q(completed_at__isnull=False),
                name="ck_jw_completed_has_time",
            ),
        ]

    def __str__(self) -> str:
        return f"Assignment {self.pk} for entry {self.job_work_entry_id}"


class JobWorkHistory(models.Model):
    class Action(models.TextChoices):
        ASSIGNMENT_CREATED = "ASSIGNMENT_CREATED", "Assignment created"
        ASSIGNMENT_UPDATED = "ASSIGNMENT_UPDATED", "Assignment updated"
        ASSIGNMENT_CANCELLED = "ASSIGNMENT_CANCELLED", "Assignment cancelled"
        PRODUCTION_STARTED = "PRODUCTION_STARTED", "Production started"
        PRODUCTION_COMPLETED = "PRODUCTION_COMPLETED", "Production completed"
        READY_TO_DELIVER = "READY_TO_DELIVER", "Ready to deliver"
        DELIVERY_RECORDED = "DELIVERY_RECORDED", "Delivery recorded"
        STATUS_CHANGED = "STATUS_CHANGED", "Status changed"

    company = models.ForeignKey("companies.Company", on_delete=models.PROTECT)
    job_work_entry = models.ForeignKey(
        JobWorkEntry, on_delete=models.PROTECT, related_name="history"
    )
    assignment = models.ForeignKey(
        JobWorkAssignment, on_delete=models.PROTECT, null=True, blank=True
    )
    action_type = models.CharField(max_length=24, choices=Action.choices)
    description = models.TextField()
    old_values = models.JSONField(null=True, blank=True)
    new_values = models.JSONField(null=True, blank=True)
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "job_work_history"
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(
                fields=["job_work_entry", "created_at", "id"], name="jw_history_entry_created_idx"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_action_type_display()} for entry {self.job_work_entry_id}"


class JobWorkDelivery(TimeStampedModel):
    company = models.ForeignKey("companies.Company", on_delete=models.PROTECT)
    job_work_entry = models.ForeignKey(
        JobWorkEntry, on_delete=models.PROTECT, related_name="deliveries"
    )
    challan_number = models.CharField(max_length=100)
    delivery_date = models.DateField()
    quantity = models.DecimalField(
        max_digits=14, decimal_places=3, validators=[MinValueValidator(Decimal("0.001"))]
    )
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="job_work_deliveries_created",
    )

    class Meta:
        db_table = "job_work_deliveries"
        ordering = ["delivery_date", "created_at", "id"]
        indexes = [
            models.Index(
                fields=["job_work_entry", "delivery_date", "id"], name="jw_delivery_entry_date_idx"
            )
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="ck_jw_delivery_qty_positive"
            ),
            models.CheckConstraint(
                condition=~models.Q(challan_number__regex=r"^\s|\s$|^$"),
                name="ck_jw_delivery_challan_trimmed",
            ),
        ]

    def save(self, *args, **kwargs):
        self.challan_number = self.challan_number.strip()
        return super().save(*args, **kwargs)
