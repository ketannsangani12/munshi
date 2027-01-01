from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Exists, F, OuterRef, Prefetch, Subquery, Sum, Value
from django.db.models.functions import Coalesce

from .assignment_services import ZERO, effective_assignments
from .models import JobWorkAssignment, JobWorkDelivery

PROGRESS_CHOICES = ("UNASSIGNED", "PARTIALLY_ASSIGNED", "FULLY_ASSIGNED")


PRODUCTION_PROGRESS_CHOICES = ("NOT_STARTED", "PARTIALLY_COMPLETED", "FULLY_COMPLETED")


def _effective_for_entry():
    return effective_assignments(
        JobWorkAssignment.objects.filter(
            job_work_entry_id=OuterRef("pk"), company_id=OuterRef("company_id")
        )
    )


def with_assignment_summary(queryset, company_id):
    active = (
        effective_assignments(JobWorkAssignment.objects.filter(company_id=company_id))
        .select_related("machine", "karigar")
        .order_by("id")
    )
    history_exists = JobWorkAssignment.objects.filter(
        job_work_entry_id=OuterRef("pk"), company_id=OuterRef("company_id")
    )
    return queryset.annotate(has_assignments=Exists(history_exists)).prefetch_related(
        Prefetch("assignments", queryset=active, to_attr="effective_assignments"),
        Prefetch(
            "deliveries",
            queryset=JobWorkDelivery.objects.filter(company_id=company_id),
            to_attr="job_work_deliveries",
        ),
    )


def filter_by_assignment(queryset, params):
    references = {f"{key}_id": params[key] for key in ("machine", "karigar") if key in params}
    if references:
        queryset = queryset.filter(Exists(_effective_for_entry().filter(**references)))

    progress = params.get("assignment_progress")
    if not progress:
        return queryset
    if progress == "UNASSIGNED":
        return queryset.filter(~Exists(_effective_for_entry()))
    total = (
        _effective_for_entry()
        .order_by()
        .values("job_work_entry_id")
        .annotate(total=Sum("assigned_quantity"))
        .values("total")
    )
    queryset = queryset.alias(effective_assigned=Coalesce(Subquery(total), Value(ZERO)))
    if progress == "FULLY_ASSIGNED":
        return queryset.filter(effective_assigned=F("quantity"))
    return queryset.filter(effective_assigned__gt=ZERO, effective_assigned__lt=F("quantity"))


def filter_by_production(queryset, progress):
    if not progress:
        return queryset
    status = JobWorkAssignment.Status
    assignments = _effective_for_entry()
    if progress == "NOT_STARTED":
        return queryset.filter(
            ~Exists(assignments.filter(status__in=[status.IN_PROGRESS, status.COMPLETED]))
        )
    completed_total = (
        assignments.filter(status=status.COMPLETED)
        .order_by()
        .values("job_work_entry_id")
        .annotate(total=Sum("assigned_quantity"))
        .values("total")
    )
    queryset = queryset.alias(production_completed=Coalesce(Subquery(completed_total), Value(ZERO)))
    if progress == "FULLY_COMPLETED":
        return queryset.filter(production_completed=F("quantity"))
    return queryset.filter(production_completed__gt=ZERO, production_completed__lt=F("quantity"))


def filter_by_delivery(queryset, delivery_status):
    if not delivery_status:
        return queryset
    ready = (
        JobWorkAssignment.objects.filter(
            job_work_entry_id=OuterRef("pk"),
            company_id=OuterRef("company_id"),
            status=JobWorkAssignment.Status.COMPLETED,
            ready_at__isnull=False,
        )
        .order_by()
        .values("job_work_entry_id")
        .annotate(total=Sum("assigned_quantity"))
        .values("total")
    )
    delivered = (
        JobWorkDelivery.objects.filter(
            job_work_entry_id=OuterRef("pk"), company_id=OuterRef("company_id")
        )
        .order_by()
        .values("job_work_entry_id")
        .annotate(total=Sum("quantity"))
        .values("total")
    )
    queryset = queryset.alias(
        delivery_ready=Coalesce(Subquery(ready), Value(ZERO)),
        delivery_total=Coalesce(Subquery(delivered), Value(ZERO)),
    )
    if delivery_status == "READY_TO_DELIVER":
        return queryset.filter(delivery_ready__gt=F("delivery_total"))
    if delivery_status == "PARTIALLY_DELIVERED":
        return queryset.filter(delivery_total__gt=ZERO, delivery_total__lt=F("quantity"))
    if delivery_status == "DELIVERED":
        return queryset.filter(delivery_total=F("quantity"))
    return queryset.filter(delivery_total=ZERO, delivery_ready=ZERO)


def assignment_summary(entry):
    active = getattr(entry, "effective_assignments", None)
    if active is None:
        active = list(
            effective_assignments(entry.assignments.filter(company_id=entry.company_id))
            .select_related("machine", "karigar")
            .order_by("id")
        )
    received = entry.quantity
    quantities = dict.fromkeys(JobWorkAssignment.Status.values, ZERO)
    for item in active:
        quantities[item.status] += item.assigned_quantity
    status = JobWorkAssignment.Status
    completed = quantities[status.COMPLETED]
    ready = sum(
        (
            item.assigned_quantity
            for item in active
            if item.status == status.COMPLETED and item.ready_at
        ),
        ZERO,
    )
    deliveries = getattr(entry, "job_work_deliveries", None)
    if deliveries is None:
        deliveries = list(entry.deliveries.filter(company_id=entry.company_id))
    delivered = sum((item.quantity for item in deliveries), ZERO)
    available_ready = ready - delivered
    remaining_to_deliver = received - delivered
    delivery_status = (
        "DELIVERED"
        if delivered == received
        else "PARTIALLY_DELIVERED"
        if delivered > ZERO
        else "READY_TO_DELIVER"
        if available_ready > ZERO
        else "PENDING"
    )
    assigned = quantities[status.ASSIGNED] + quantities[status.IN_PROGRESS] + completed
    completion = ((completed * 100) / received).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    remaining = received - assigned
    percentage = ((assigned * 100) / received).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    progress = (
        "UNASSIGNED"
        if not assigned
        else "FULLY_ASSIGNED"
        if not remaining
        else "PARTIALLY_ASSIGNED"
    )
    machines = {}
    karigars = {}
    for item in active:
        machines[item.machine_id] = {
            "id": item.machine_id,
            "machine_number": item.machine.machine_number,
        }
        karigars[item.karigar_id] = {"id": item.karigar_id, "name": item.karigar.name}

    has_assignments = getattr(entry, "has_assignments", None)
    if has_assignments is None:
        has_assignments = (
            bool(active) or entry.assignments.filter(company_id=entry.company_id).exists()
        )
    return {
        "received_quantity": format(received, ".3f"),
        "assigned_quantity": format(assigned, ".3f"),
        "unassigned_quantity": format(remaining, ".3f"),
        "pending_production_quantity": format(quantities[status.ASSIGNED], ".3f"),
        "in_production_quantity": format(quantities[status.IN_PROGRESS], ".3f"),
        "completed_quantity": format(completed, ".3f"),
        "ready_quantity": format(ready, ".3f"),
        "available_ready_quantity": format(available_ready, ".3f"),
        "delivered_quantity": format(delivered, ".3f"),
        "remaining_to_deliver_quantity": format(remaining_to_deliver, ".3f"),
        "delivery_status": delivery_status,
        "remaining_production_quantity": format(received - completed, ".3f"),
        "production_completion_percentage": format(completion, ".2f"),
        "assignment_percentage": format(percentage, ".2f"),
        "assignment_progress": progress,
        "active_assignment_count": len(active),
        "has_assignments": has_assignments,
        "assigned_machines": list(machines.values()),
        "assigned_karigars": list(karigars.values()),
    }
