from datetime import datetime, time
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Max, Min, Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .models import (
    RUNNING_MACHINE_CONSTRAINT,
    JobWorkAssignment,
    JobWorkDelivery,
    JobWorkEntry,
    JobWorkHistory,
    Karigar,
    Machine,
)

ASSIGNABLE_STATUSES = (
    JobWorkEntry.Status.RECEIVED,
    JobWorkEntry.Status.ASSIGNED,
    JobWorkEntry.Status.IN_PROGRESS,
)
ZERO = Decimal("0.000")


def effective_assignments(queryset=None):
    if queryset is None:
        queryset = JobWorkAssignment.objects.all()
    return queryset.exclude(status=JobWorkAssignment.Status.CANCELLED)


def open_assignments_for_company(company_id):
    status = JobWorkAssignment.Status
    return JobWorkAssignment.objects.filter(
        company_id=company_id,
        job_work_entry__company_id=company_id,
        status__in=(status.ASSIGNED, status.IN_PROGRESS),
    )


def _locked_entry(entry_id, user):
    # Take locks in order: parent, assignment (if any), machine, then karigar.
    entry = get_object_or_404(
        JobWorkEntry.objects.select_related("unit", "party").select_for_update(of=("self",)),
        pk=entry_id,
        company_id=user.company_id,
    )
    if entry.status not in ASSIGNABLE_STATUSES:
        raise ValidationError(
            {
                "non_field_errors": [
                    "This job work entry is closed to assignment and production changes."
                ]
            }
        )
    return entry


def _locked_assignment(entry, assignment_id):
    return get_object_or_404(
        entry.assignments.select_for_update(of=("self",)).select_related("machine", "karigar"),
        company_id=entry.company_id,
        pk=assignment_id,
    )


def _effective_quantity(entry, excluding=None):
    return (
        effective_assignments(entry.assignments.filter(company_id=entry.company_id))
        .exclude(pk=excluding)
        .aggregate(total=Sum("assigned_quantity", default=ZERO))["total"]
    )


def _validate_allocation(entry, quantity, date, other_quantity):
    if date < entry.received_date:
        raise ValidationError({"assignment_date": ["Assignment date cannot be before receipt."]})
    if date > timezone.localdate():
        raise ValidationError({"assignment_date": ["Assignment date cannot be in the future."]})
    available = entry.quantity - other_quantity
    if quantity <= ZERO:
        raise ValidationError({"assigned_quantity": ["Assigned quantity must be positive."]})
    if quantity > available:
        raise ValidationError(
            {
                "assigned_quantity": [
                    f"Assigned quantity cannot exceed the available {available} {entry.unit.name}."
                ]
            }
        )


def _resolve_master(model, pk, entry, field):
    instance = (
        model.objects.select_for_update()
        .filter(pk=pk, company_id=entry.company_id, is_active=True)
        .first()
    )
    if instance is None:
        raise ValidationError({field: [f"Select an active {field} from your company."]})
    return instance


def _event(entry, user, action, description, *, assignment=None, old=None, new=None):
    return JobWorkHistory.objects.create(
        company_id=entry.company_id,
        job_work_entry=entry,
        assignment=assignment,
        action_type=action,
        description=description,
        old_values=old,
        new_values=new,
        performed_by=user,
    )


def sync_entry_assignment_status(entry, user, total, *, assignment=None):
    """Called with the parent locked in the same transaction as the assignment write."""
    status = JobWorkAssignment.Status
    production = entry.assignments.filter(company_id=entry.company_id).aggregate(
        completed=Sum("assigned_quantity", filter=Q(status=status.COMPLETED), default=ZERO),
        running=Sum("assigned_quantity", filter=Q(status=status.IN_PROGRESS), default=ZERO),
    )
    before = entry.status
    if production["completed"] == entry.quantity:
        after = JobWorkEntry.Status.COMPLETED
    elif production["completed"] or production["running"]:
        after = JobWorkEntry.Status.IN_PROGRESS
    elif total:
        after = JobWorkEntry.Status.ASSIGNED
    else:
        after = JobWorkEntry.Status.RECEIVED
    if before != after:
        entry.status = after
        entry.save(update_fields=["status", "updated_at"])
        _event(
            entry,
            user,
            JobWorkHistory.Action.STATUS_CHANGED,
            f"Job Work Entry status changed from {JobWorkEntry.Status(before).label} to {after.label}.",
            assignment=assignment,
            old={"status": before},
            new={"status": after},
        )


def _snapshot(assignment, entry, total):
    return {
        "started_at": assignment.started_at.isoformat() if assignment.started_at else None,
        "completed_at": assignment.completed_at.isoformat() if assignment.completed_at else None,
        "machine": assignment.machine_id,
        "machine_number": assignment.machine.machine_number,
        "karigar": assignment.karigar_id,
        "karigar_name": assignment.karigar.name,
        "assigned_quantity": str(assignment.assigned_quantity),
        "assignment_date": assignment.assignment_date.isoformat(),
        "notes": assignment.notes,
        "status": assignment.status,
        "cancellation_reason": assignment.cancellation_reason,
        "total_assigned_quantity": str(total),
        "party_name": entry.party.name,
        "challan_number": entry.challan_number,
        "design_number": entry.design_number,
        "received_date": entry.received_date.isoformat(),
        "received_quantity": str(entry.quantity),
        "unit_name": entry.unit.name,
    }


@transaction.atomic
def create_assignment(entry_id, user, data, *, start_immediately=True):
    entry = _locked_entry(entry_id, user)
    data = dict(data)
    quantity = data["assigned_quantity"]
    other_quantity = _effective_quantity(entry)
    _validate_allocation(entry, quantity, data["assignment_date"], other_quantity)
    machine = _resolve_master(Machine, data.pop("machine"), entry, "machine")
    if start_immediately:
        _validate_machine_availability(machine)
    karigar = _resolve_master(Karigar, data.pop("karigar"), entry, "karigar")
    assignment = JobWorkAssignment.objects.create(
        company_id=entry.company_id,
        job_work_entry=entry,
        machine=machine,
        karigar=karigar,
        assigned_by=user,
        **data,
    )
    total = other_quantity + quantity
    _event(
        entry,
        user,
        JobWorkHistory.Action.ASSIGNMENT_CREATED,
        f"{quantity} {entry.unit.name} assigned to Machine {machine.machine_number} and Karigar {karigar.name}.",
        assignment=assignment,
        new=_snapshot(assignment, entry, total),
    )
    if start_immediately:
        return _start_locked_production(entry, assignment, user, total)
    sync_entry_assignment_status(entry, user, total)
    return assignment


@transaction.atomic
def update_assignment(entry_id, assignment_id, user, data):
    entry = _locked_entry(entry_id, user)
    assignment = _locked_assignment(entry, assignment_id)
    if assignment.status != JobWorkAssignment.Status.ASSIGNED:
        raise ValidationError({"non_field_errors": ["Only assigned work can be edited."]})
    other_quantity = _effective_quantity(entry, excluding=assignment.pk)
    old = _snapshot(assignment, entry, other_quantity + assignment.assigned_quantity)
    quantity = data.get("assigned_quantity", assignment.assigned_quantity)
    date = data.get("assignment_date", assignment.assignment_date)
    _validate_allocation(entry, quantity, date, other_quantity)
    changed = []
    fields = []
    for field, model, labels in (
        ("machine", Machine, "machine_number"),
        ("karigar", Karigar, "name"),
    ):
        if field in data and data[field] != getattr(assignment, f"{field}_id"):
            current = getattr(assignment, field)
            replacement = _resolve_master(model, data[field], entry, field)
            if field == "machine":
                _validate_machine_availability(replacement)
            changed.append(
                f"{field.title()} changed from {getattr(current, labels)} to {getattr(replacement, labels)}."
            )
            setattr(assignment, field, replacement)
            fields.append(field)
    for field, description in (
        (
            "assigned_quantity",
            f"Assigned quantity changed from {assignment.assigned_quantity} to {quantity} {entry.unit.name}.",
        ),
        (
            "assignment_date",
            f"Assignment date changed from {assignment.assignment_date} to {date}.",
        ),
        ("notes", "Assignment notes updated."),
    ):
        if field in data and data[field] != getattr(assignment, field):
            setattr(assignment, field, data[field])
            fields.append(field)
            changed.append(description)
    if fields:
        assignment.save(update_fields=[*fields, "updated_at"])
        total = other_quantity + quantity
        _event(
            entry,
            user,
            JobWorkHistory.Action.ASSIGNMENT_UPDATED,
            " ".join(changed),
            assignment=assignment,
            old=old,
            new=_snapshot(assignment, entry, total),
        )
        sync_entry_assignment_status(entry, user, total)
    return assignment


@transaction.atomic
def cancel_assignment(entry_id, assignment_id, user, reason):
    entry = _locked_entry(entry_id, user)
    assignment = _locked_assignment(entry, assignment_id)
    if assignment.status != JobWorkAssignment.Status.ASSIGNED:
        raise ValidationError({"non_field_errors": ["Only assigned work can be cancelled."]})
    remaining_total = _effective_quantity(entry, excluding=assignment.pk)
    quantity = assignment.assigned_quantity
    old = _snapshot(assignment, entry, remaining_total + quantity)
    assignment.status = JobWorkAssignment.Status.CANCELLED
    assignment.cancelled_at = timezone.now()
    assignment.cancelled_by = user
    assignment.cancellation_reason = reason
    assignment.save(
        update_fields=[
            "status",
            "cancelled_at",
            "cancelled_by",
            "cancellation_reason",
            "updated_at",
        ]
    )
    description = (
        f"Assignment cancelled. {quantity} {entry.unit.name} returned to the unassigned quantity."
    )
    if reason:
        description = f"{description} Reason: {reason}"
    _event(
        entry,
        user,
        JobWorkHistory.Action.ASSIGNMENT_CANCELLED,
        description,
        assignment=assignment,
        old=old,
        new=_snapshot(assignment, entry, remaining_total),
    )
    sync_entry_assignment_status(entry, user, remaining_total)
    return assignment


def validate_entry_correction(entry, attrs):
    assignments = entry.assignments.filter(company_id=entry.company_id)
    protected = {"party", "challan_number", "design_number", "received_date", "quantity", "unit"}
    changes = {field for field in protected & attrs.keys() if attrs[field] != getattr(entry, field)}
    if effective_assignments(assignments).exists():
        if entry.status not in (*ASSIGNABLE_STATUSES, JobWorkEntry.Status.COMPLETED):
            raise ValidationError({"non_field_errors": ["This job work entry is read-only."]})
        if changes:
            raise ValidationError(
                {
                    field: ["This field is locked while effective assignments exist."]
                    for field in sorted(changes)
                }
            )
        return
    if entry.status != JobWorkEntry.Status.RECEIVED:
        raise ValidationError(
            {"non_field_errors": ["Only received job work entries can be edited."]}
        )
    if not changes.intersection({"unit", "quantity", "received_date"}):
        return
    limits = assignments.aggregate(earliest=Min("assignment_date"), peak=Max("assigned_quantity"))
    if limits["earliest"] is None:
        return
    if "unit" in changes:
        raise ValidationError(
            {"unit": ["The unit cannot change because historical quantities use it."]}
        )

    earliest = limits["earliest"].isoformat()
    peak = limits["peak"]
    for before, after in (
        entry.history.filter(company_id=entry.company_id)
        .values_list("old_values", "new_values")
        .iterator()
    ):
        for values in (before, after):
            if values:
                if values.get("assignment_date"):
                    earliest = min(earliest, values["assignment_date"])
                if values.get("total_assigned_quantity") is not None:
                    peak = max(peak, Decimal(values["total_assigned_quantity"]))
    if "received_date" in changes and attrs["received_date"].isoformat() > earliest:
        raise ValidationError(
            {"received_date": ["Received date cannot be after a historical assignment."]}
        )
    if "quantity" in changes and attrs["quantity"] < peak:
        raise ValidationError(
            {"quantity": [f"Quantity cannot be below the historical allocation of {peak}."]}
        )


def _validate_machine_availability(machine, *, allow_pending=False):
    # Call with the destination machine locked. Legacy pending work can still transition to running.
    conflicts = open_assignments_for_company(machine.company_id).filter(machine=machine)
    if allow_pending:
        conflicts = conflicts.filter(status=JobWorkAssignment.Status.IN_PROGRESS)
    conflict = conflicts.order_by("-status", "pk").first()
    if conflict is not None:
        raise _machine_busy_error(machine, conflict)


def _machine_busy_error(machine, conflict=None):
    if conflict and conflict.status == JobWorkAssignment.Status.ASSIGNED:
        message = (
            f"Machine {machine.machine_number} already has an assigned job. "
            "Complete or cancel that assignment before assigning another job."
        )
    else:
        message = (
            f"Machine {machine.machine_number} is currently running another job. "
            "Complete the current production before starting a new job."
        )
    details = {"machine": [message]}
    if conflict is not None:
        details.update(
            current_assignment=[str(conflict.pk)],
            current_job_work_entry=[str(conflict.job_work_entry_id)],
        )
    return ValidationError(details)


@transaction.atomic
def start_production(entry_id, assignment_id, user):
    entry = _locked_entry(entry_id, user)
    assignment = _locked_assignment(entry, assignment_id)
    status = JobWorkAssignment.Status
    if assignment.status != status.ASSIGNED:
        raise ValidationError({"non_field_errors": ["Only assigned work can start production."]})
    total = _effective_quantity(entry)
    if assignment.assigned_quantity <= ZERO or total > entry.quantity:
        raise ValidationError(
            {"assigned_quantity": ["The assignment exceeds the valid allocation."]}
        )
    assignment.machine = _resolve_master(Machine, assignment.machine_id, entry, "machine")
    _validate_machine_availability(assignment.machine, allow_pending=True)
    assignment.karigar = _resolve_master(Karigar, assignment.karigar_id, entry, "karigar")
    return _start_locked_production(entry, assignment, user, total)


def _start_locked_production(entry, assignment, user, total):
    machine = assignment.machine
    karigar = assignment.karigar
    status = JobWorkAssignment.Status
    old = _snapshot(assignment, entry, total)
    assignment.status = status.IN_PROGRESS
    assignment.started_at = timezone.now()
    assignment.started_by = user
    try:
        with transaction.atomic():
            assignment.save(update_fields=["status", "started_at", "started_by", "updated_at"])
    except IntegrityError as error:
        constraint = getattr(getattr(error.__cause__, "diag", None), "constraint_name", None)
        if constraint == RUNNING_MACHINE_CONSTRAINT:
            raise _machine_busy_error(machine) from error
        raise
    _event(
        entry,
        user,
        JobWorkHistory.Action.PRODUCTION_STARTED,
        f"Production started for {assignment.assigned_quantity.normalize():f} {entry.unit.name} "
        f"on Machine {machine.machine_number} by Karigar {karigar.name}.",
        assignment=assignment,
        old=old,
        new=_snapshot(assignment, entry, total),
    )
    sync_entry_assignment_status(entry, user, total, assignment=assignment)
    return assignment


@transaction.atomic
def complete_production(entry_id, assignment_id, user, *, completion_date):
    entry = _locked_entry(entry_id, user)
    assignment = _locked_assignment(entry, assignment_id)
    if assignment.status != JobWorkAssignment.Status.IN_PROGRESS:
        raise ValidationError(
            {"non_field_errors": ["Only running work can be marked as completed."]}
        )
    assignment.machine = get_object_or_404(
        Machine.objects.select_for_update(), pk=assignment.machine_id, company_id=entry.company_id
    )
    now = timezone.now()
    if assignment.started_at is None or assignment.started_at > now:
        raise ValidationError({"started_at": ["A valid production start time is required."]})

    today = timezone.localdate(now)
    if completion_date < timezone.localdate(assignment.started_at):
        raise ValidationError(
            {"completion_date": ["Completion date cannot be before production started."]}
        )
    if completion_date > today:
        raise ValidationError({"completion_date": ["Completion date cannot be in the future."]})

    total = _effective_quantity(entry)
    old = _snapshot(assignment, entry, total)
    assignment.status = JobWorkAssignment.Status.COMPLETED
    # Date-only backdating uses the end of the selected local day for duration.
    assignment.completed_at = min(
        now, datetime.combine(completion_date, time.max, tzinfo=timezone.get_current_timezone())
    )
    assignment.completed_by = user
    assignment.save(update_fields=["status", "completed_at", "completed_by", "updated_at"])
    description = (
        f"Embroidery production completed for {assignment.assigned_quantity.normalize():f} "
        f"{entry.unit.name} on Machine {assignment.machine.machine_number}."
    )
    if completion_date < today:
        description += f" Completion date {completion_date:%d/%m/%Y}."
    _event(
        entry,
        user,
        JobWorkHistory.Action.PRODUCTION_COMPLETED,
        description,
        assignment=assignment,
        old=old,
        new=_snapshot(assignment, entry, total),
    )
    sync_entry_assignment_status(entry, user, total, assignment=assignment)
    return assignment


@transaction.atomic
def mark_assignment_ready(entry_id, assignment_id, user):
    entry = get_object_or_404(
        JobWorkEntry.objects.select_for_update(of=("self",)),
        pk=entry_id,
        company_id=user.company_id,
    )
    assignment = _locked_assignment(entry, assignment_id)
    if assignment.status != JobWorkAssignment.Status.COMPLETED or not assignment.completed_at:
        raise ValidationError(
            {"non_field_errors": ["Only completed production can be marked ready."]}
        )
    if assignment.ready_at:
        raise ValidationError(
            {"non_field_errors": ["This assignment is already ready to deliver."]}
        )
    assignment.ready_at = timezone.now()
    assignment.ready_by = user
    assignment.save(update_fields=["ready_at", "ready_by", "updated_at"])
    quantity = assignment.assigned_quantity
    _event(
        entry,
        user,
        JobWorkHistory.Action.READY_TO_DELIVER,
        f"{quantity.normalize():f} {entry.unit.name} marked ready to deliver.",
        assignment=assignment,
        new={"ready_quantity": str(quantity)},
    )
    return assignment


@transaction.atomic
def record_delivery(entry_id, user, *, challan_number, delivery_date, quantity, notes=""):
    entry = get_object_or_404(
        JobWorkEntry.objects.select_for_update(of=("self",)).select_related("unit"),
        pk=entry_id,
        company_id=user.company_id,
    )
    if delivery_date < entry.received_date or delivery_date > timezone.localdate():
        raise ValidationError(
            {"delivery_date": ["Delivery date must be on or after receipt and not in the future."]}
        )
    challan_number = challan_number.strip()
    if not challan_number:
        raise ValidationError({"challan_number": ["Physical delivery challan number is required."]})
    if quantity <= ZERO:
        raise ValidationError({"quantity": ["Delivery quantity must be greater than zero."]})
    ready = entry.assignments.filter(
        company_id=entry.company_id,
        status=JobWorkAssignment.Status.COMPLETED,
        ready_at__isnull=False,
    ).aggregate(total=Sum("assigned_quantity", default=ZERO))["total"]
    delivered = entry.deliveries.aggregate(total=Sum("quantity", default=ZERO))["total"]
    available = ready - delivered
    if quantity > available:
        raise ValidationError(
            {
                "quantity": [
                    f"Delivery quantity cannot exceed the available ready quantity of {available} {entry.unit.name}."
                ]
            }
        )
    if delivered + quantity > entry.quantity:
        raise ValidationError(
            {"quantity": ["Cumulative delivered quantity cannot exceed received quantity."]}
        )
    if entry.deliveries.filter(challan_number=challan_number).exists():
        raise ValidationError(
            {
                "challan_number": [
                    "This physical challan is already recorded for this Job Work entry."
                ]
            }
        )
    delivery = JobWorkDelivery.objects.create(
        company_id=entry.company_id,
        job_work_entry=entry,
        challan_number=challan_number,
        delivery_date=delivery_date,
        quantity=quantity,
        notes=notes.strip(),
        created_by=user,
    )
    new_delivered = delivered + quantity
    _event(
        entry,
        user,
        JobWorkHistory.Action.DELIVERY_RECORDED,
        f"Delivered {quantity.normalize():f} {entry.unit.name} on physical challan {challan_number}.",
        new={
            "delivery_id": delivery.pk,
            "challan_number": challan_number,
            "quantity": str(quantity),
            "delivered_quantity": str(new_delivered),
        },
    )
    previous_status = (
        "PARTIALLY_DELIVERED"
        if delivered > ZERO
        else "READY_TO_DELIVER"
        if available > ZERO
        else "PENDING"
    )
    next_status = "DELIVERED" if new_delivered == entry.quantity else "PARTIALLY_DELIVERED"
    if previous_status != next_status:
        _event(
            entry,
            user,
            JobWorkHistory.Action.STATUS_CHANGED,
            f"Delivery status changed to {next_status.replace('_', ' ').title()}.",
            old={"delivery_status": previous_status},
            new={"delivery_status": next_status},
        )
    return delivery
