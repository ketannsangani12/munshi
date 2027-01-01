from datetime import datetime, time
from decimal import Decimal

from django.db.models import DecimalField, F, OuterRef, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from .models import (
    JobWorkAssignment,
    JobWorkDelivery,
    JobWorkEntry,
    JobWorkHistory,
    Karigar,
    Machine,
)

ZERO = Decimal("0.000")
QTY = DecimalField(max_digits=17, decimal_places=3)
RUNNING = (JobWorkAssignment.Status.ASSIGNED, JobWorkAssignment.Status.IN_PROGRESS)


def _scoped_entries(company_id, party_id=None):
    assignments = JobWorkAssignment.objects.filter(
        company_id=company_id,
        job_work_entry__company_id=company_id,
        job_work_entry_id=OuterRef("pk"),
    ).exclude(status=JobWorkAssignment.Status.CANCELLED)
    deliveries = JobWorkDelivery.objects.filter(
        company_id=company_id,
        job_work_entry__company_id=company_id,
        job_work_entry_id=OuterRef("pk"),
    )

    def total(qs, field="assigned_quantity"):
        return Coalesce(
            Subquery(
                qs.order_by()
                .values("job_work_entry_id")
                .annotate(total=Sum(field))
                .values("total")[:1],
                output_field=QTY,
            ),
            Value(ZERO, output_field=QTY),
            output_field=QTY,
        )

    qs = JobWorkEntry.objects.filter(company_id=company_id)
    if party_id:
        qs = qs.filter(party_id=party_id)
    return qs.annotate(
        assigned=total(assignments),
        completed=total(assignments.filter(status=JobWorkAssignment.Status.COMPLETED)),
        in_production=total(assignments.filter(status=JobWorkAssignment.Status.IN_PROGRESS)),
        pending_production=total(assignments.filter(status=JobWorkAssignment.Status.ASSIGNED)),
        ready=total(
            assignments.filter(status=JobWorkAssignment.Status.COMPLETED, ready_at__isnull=False)
        ),
        delivered=total(deliveries, "quantity"),
    ).annotate(
        pending_assignment=F("quantity") - F("assigned"),
        available_ready=F("ready") - F("delivered"),
        remaining_production=F("quantity") - F("completed"),
        remaining_delivery=F("quantity") - F("delivered"),
        completed_not_ready=F("completed") - F("ready"),
    )


def _quantity(value):
    return format(value or ZERO, ".3f")


def build_job_work_dashboard(company_id, start_date, end_date, party_id=None):
    entries = _scoped_entries(company_id, party_id)
    open_entries = entries.filter(delivered__lt=F("quantity"))
    current = {
        "active_job_works": open_entries.count(),
        "pending_assignment": open_entries.filter(pending_assignment__gt=0).count(),
        "in_production": open_entries.filter(in_production__gt=0).count(),
        "ready_to_deliver": open_entries.filter(available_ready__gt=0).count(),
        "partially_delivered": entries.filter(delivered__gt=0, delivered__lt=F("quantity")).count(),
    }
    quantity_rows = (
        open_entries.values("unit_id", "unit__name", "unit__short_name")
        .annotate(
            received=Sum("quantity"),
            assigned=Sum("assigned"),
            pending_assignment=Sum("pending_assignment"),
            completed=Sum("completed"),
            remaining_production=Sum("remaining_production"),
            in_production=Sum("in_production"),
            completed_not_ready=Sum("completed_not_ready"),
            available_ready=Sum("available_ready"),
            delivered=Sum("delivered"),
            remaining_delivery=Sum("remaining_delivery"),
        )
        .order_by("unit__name")
    )
    quantities = [
        {
            key: _quantity(row[key])
            for key in (
                "received",
                "assigned",
                "pending_assignment",
                "completed",
                "remaining_production",
                "in_production",
                "completed_not_ready",
                "available_ready",
                "delivered",
                "remaining_delivery",
            )
        }
        | {"unit_id": row["unit_id"], "unit": row["unit__name"], "symbol": row["unit__short_name"]}
        for row in quantity_rows
    ]

    start = (
        timezone.make_aware(datetime.combine(start_date, time.min), timezone.get_current_timezone())
        if start_date
        else None
    )
    end = (
        timezone.make_aware(datetime.combine(end_date, time.max), timezone.get_current_timezone())
        if end_date
        else None
    )
    activity_entries = entries
    if start_date and end_date:
        activity_entries = activity_entries.filter(received_date__range=(start_date, end_date))
    assignment_scope = JobWorkAssignment.objects.filter(
        company_id=company_id,
        job_work_entry__company_id=company_id,
        status=JobWorkAssignment.Status.COMPLETED,
    )
    if start and end:
        assignment_scope = assignment_scope.filter(completed_at__range=(start, end))
    delivery_scope = JobWorkDelivery.objects.filter(
        company_id=company_id,
        job_work_entry__company_id=company_id,
    )
    if start_date and end_date:
        delivery_scope = delivery_scope.filter(delivery_date__range=(start_date, end_date))
    history_scope = JobWorkHistory.objects.filter(
        company_id=company_id,
        job_work_entry__company_id=company_id,
        action_type=JobWorkHistory.Action.STATUS_CHANGED,
        new_values__delivery_status="DELIVERED",
    )
    if start and end:
        history_scope = history_scope.filter(created_at__range=(start, end))
    if party_id:
        assignment_scope = assignment_scope.filter(job_work_entry__party_id=party_id)
        delivery_scope = delivery_scope.filter(job_work_entry__party_id=party_id)
        history_scope = history_scope.filter(job_work_entry__party_id=party_id)
    current["fully_delivered_period"] = history_scope.values("job_work_entry_id").distinct().count()
    activity = {
        "job_works_received": activity_entries.count(),
        "received_quantity": _quantity(activity_entries.aggregate(value=Sum("quantity"))["value"]),
        "production_completed_quantity": _quantity(
            assignment_scope.aggregate(value=Sum("assigned_quantity"))["value"]
        ),
        "delivery_records": delivery_scope.count(),
        "delivered_quantity": _quantity(delivery_scope.aggregate(value=Sum("quantity"))["value"]),
        "fully_delivered_job_works": current["fully_delivered_period"],
    }

    def entry_data(entry):
        return {
            "id": entry.pk,
            "job_number": entry.challan_number,
            "challan_number": entry.challan_number,
            "design_number": entry.design_number,
            "party": entry.party.name,
            "received_date": entry.received_date,
            "unit": entry.unit.name,
            "status": entry.status,
            "received": _quantity(entry.quantity),
            "assigned": _quantity(entry.assigned),
            "pending_assignment": _quantity(entry.pending_assignment),
            "completed": _quantity(entry.completed),
            "in_production": _quantity(entry.in_production),
            "ready": _quantity(entry.available_ready),
            "delivered": _quantity(entry.delivered),
            "remaining_delivery": _quantity(entry.remaining_delivery),
            "delivery_status": "DELIVERED"
            if entry.delivered == entry.quantity
            else "PARTIALLY_DELIVERED"
            if entry.delivered > 0
            else "READY_TO_DELIVER"
            if entry.available_ready > 0
            else "PENDING",
        }

    pending = (
        open_entries.filter(pending_assignment__gt=0)
        .select_related("party", "unit")
        .order_by("received_date", "id")[:5]
    )
    oldest_ready_at = (
        JobWorkAssignment.objects.filter(
            company_id=company_id,
            job_work_entry__company_id=company_id,
            job_work_entry_id=OuterRef("pk"),
            status=JobWorkAssignment.Status.COMPLETED,
            ready_at__isnull=False,
        )
        .order_by("ready_at", "id")
        .values("ready_at")[:1]
    )
    ready = (
        entries.annotate(oldest_ready_at=Subquery(oldest_ready_at))
        .filter(available_ready__gt=0)
        .select_related("party", "unit")
        .order_by("oldest_ready_at", "received_date", "id")[:5]
    )
    production_qs = JobWorkAssignment.objects.filter(
        company_id=company_id,
        job_work_entry__company_id=company_id,
        status=JobWorkAssignment.Status.IN_PROGRESS,
    )
    if party_id:
        production_qs = production_qs.filter(job_work_entry__party_id=party_id)
    production = production_qs.select_related(
        "job_work_entry__party", "job_work_entry__unit", "machine", "karigar"
    ).order_by("started_at", "id")[:5]
    production_rows = [
        {
            "id": a.pk,
            "entry_id": a.job_work_entry_id,
            "job_number": a.job_work_entry.challan_number,
            "design_number": a.job_work_entry.design_number,
            "party": a.job_work_entry.party.name,
            "unit": a.job_work_entry.unit.name,
            "machine": a.machine.machine_number,
            "karigar": a.karigar.name,
            "assigned": _quantity(a.assigned_quantity),
            "completed": "0.000",
            "remaining": _quantity(a.assigned_quantity),
            "status": a.status,
        }
        for a in production
    ]

    machines = Machine.objects.filter(company_id=company_id, is_active=True)
    machine_running = (
        JobWorkAssignment.objects.filter(
            company_id=company_id,
            job_work_entry__company_id=company_id,
            status=JobWorkAssignment.Status.IN_PROGRESS,
            machine__company_id=company_id,
            machine__is_active=True,
        )
        .values("machine_id")
        .distinct()
    )
    machine_assigned = (
        JobWorkAssignment.objects.filter(
            company_id=company_id,
            job_work_entry__company_id=company_id,
            status=JobWorkAssignment.Status.ASSIGNED,
            machine__company_id=company_id,
            machine__is_active=True,
        )
        .values("machine_id")
        .distinct()
    )
    machine_blocking = (
        JobWorkAssignment.objects.filter(
            company_id=company_id,
            job_work_entry__company_id=company_id,
            status__in=RUNNING,
            machine__company_id=company_id,
            machine__is_active=True,
        )
        .values("machine_id")
        .distinct()
    )
    machine_count = machines.count()
    machine_workload_qs = JobWorkAssignment.objects.filter(
        company_id=company_id,
        job_work_entry__company_id=company_id,
        machine__company_id=company_id,
        machine__is_active=True,
        status__in=RUNNING,
    )
    karigar_workload_qs = JobWorkAssignment.objects.filter(
        company_id=company_id,
        job_work_entry__company_id=company_id,
        machine__company_id=company_id,
        karigar__company_id=company_id,
        status__in=RUNNING,
    )
    if party_id:
        machine_workload_qs = machine_workload_qs.filter(job_work_entry__party_id=party_id)
        karigar_workload_qs = karigar_workload_qs.filter(job_work_entry__party_id=party_id)
    machine_rows = machine_workload_qs.select_related(
        "machine", "karigar", "job_work_entry__party"
    ).order_by("machine__machine_number", "id")[:5]
    karigars = Karigar.objects.filter(company_id=company_id, is_active=True)
    assigned_karigars = (
        JobWorkAssignment.objects.filter(
            company_id=company_id,
            job_work_entry__company_id=company_id,
            status__in=RUNNING,
            karigar__company_id=company_id,
            karigar__is_active=True,
        )
        .values("karigar_id")
        .distinct()
    )
    karigar_rows = karigar_workload_qs.select_related(
        "karigar", "machine", "job_work_entry"
    ).order_by("karigar__name", "id")[:5]
    deliveries = delivery_scope.select_related(
        "job_work_entry__party", "job_work_entry__unit", "created_by"
    ).order_by("-delivery_date", "-created_at", "-id")[:5]
    history = JobWorkHistory.objects.filter(
        company_id=company_id, job_work_entry__company_id=company_id
    ).select_related("job_work_entry__party", "performed_by")
    if start and end:
        history = history.filter(created_at__range=(start, end))
    history = history.order_by("-created_at", "-id")
    if party_id:
        history = history.filter(job_work_entry__party_id=party_id)
    history_rows = [
        {
            "id": h.pk,
            "description": h.description,
            "job_number": h.job_work_entry.challan_number,
            "party": h.job_work_entry.party.name,
            "user": h.performed_by.name if h.performed_by else "",
            "created_at": h.created_at,
            "action": h.action_type,
        }
        for h in history[:10]
    ]
    delivery_rows = [
        {
            "id": d.pk,
            "delivery_date": d.delivery_date,
            "challan_number": d.challan_number,
            "job_number": d.job_work_entry.challan_number,
            "party": d.job_work_entry.party.name,
            "design_number": d.job_work_entry.design_number,
            "quantity": _quantity(d.quantity),
            "unit": d.job_work_entry.unit.name,
            "recorded_by": d.created_by.name if d.created_by else "",
        }
        for d in deliveries
    ]
    machine_workload = [
        {
            "assignment_id": a.pk,
            "machine": a.machine.machine_number,
            "job_number": a.job_work_entry.challan_number,
            "party": a.job_work_entry.party.name,
            "design_number": a.job_work_entry.design_number,
            "karigar": a.karigar.name,
            "quantity": _quantity(a.assigned_quantity),
            "completed": "0.000",
            "remaining": _quantity(a.assigned_quantity),
            "status": a.status,
        }
        for a in machine_rows
        if a.machine.is_active
    ]
    karigar_workload = [
        {
            "assignment_id": a.pk,
            "karigar": a.karigar.name,
            "machine": a.machine.machine_number,
            "job_number": a.job_work_entry.challan_number,
            "quantity": _quantity(a.assigned_quantity),
            "completed": "0.000",
            "remaining": _quantity(a.assigned_quantity),
            "status": a.status,
        }
        for a in karigar_rows
    ]
    return {
        "filters": {"start_date": start_date, "end_date": end_date, "party": party_id},
        "current": current,
        "quantities": quantities,
        "activity": activity,
        "machines": {
            "active": machine_count,
            "in_production": machine_running.count(),
            "assigned_not_started": machine_assigned.count(),
            "available": max(machine_count - machine_blocking.count(), 0),
            "global": True,
            "workload": machine_workload,
        },
        "karigars": {
            "active": karigars.count(),
            "with_assignments": assigned_karigars.count(),
            "without_assignments": max(karigars.count() - assigned_karigars.count(), 0),
            "global": True,
            "workload": karigar_workload,
        },
        "pending": [entry_data(e) for e in pending],
        "production": production_rows,
        "ready": [entry_data(e) for e in ready],
        "deliveries": delivery_rows,
        "history": history_rows,
    }
