from django.db import transaction
from django.db.models import QuerySet, Value
from django.db.models.functions import Lower
from django.shortcuts import get_object_or_404
from rest_framework import filters, generics

from .assignment_summary import (
    filter_by_assignment,
    filter_by_delivery,
    filter_by_production,
    with_assignment_summary,
)
from .assignment_views import CanManageProduction
from .entry_serializers import (
    JobWorkEntryFiltersSerializer,
    JobWorkEntrySerializer,
    MachineJobWorkEntrySerializer,
)
from .models import JobWorkEntry, Machine
from .views import CompanyMasterQuerysetMixin, MasterOrderingFilter


class JobWorkEntryQuerysetMixin(CompanyMasterQuerysetMixin):
    serializer_class = JobWorkEntrySerializer

    def get_queryset(self) -> QuerySet[JobWorkEntry]:
        queryset = super().get_queryset().select_related("party", "unit", "created_by")
        if self.request.method in ("GET", "HEAD"):
            return with_assignment_summary(queryset, self.request.user.company_id)
        return queryset


class JobWorkEntryListCreateView(JobWorkEntryQuerysetMixin, generics.ListCreateAPIView):
    filter_backends = [filters.SearchFilter, MasterOrderingFilter]
    search_fields = ["party__name", "challan_number", "design_number"]
    ordering_fields = [
        "received_date",
        "created_at",
        "party__name",
        "challan_number",
        "design_number",
        "quantity",
        "unit__name",
        "status",
        "id",
    ]
    ordering = JobWorkEntry._meta.ordering

    def filter_queryset(self, queryset):
        params = JobWorkEntryFiltersSerializer(data=self.request.query_params)
        params.is_valid(raise_exception=True)
        lookups = {
            "party": "party_id",
            "unit": "unit_id",
            "received_date_from": "received_date__gte",
            "received_date_to": "received_date__lte",
            "status": "status",
        }
        queryset = queryset.filter(
            **{
                lookup: params.validated_data[key]
                for key, lookup in lookups.items()
                if key in params.validated_data
            }
        )
        for field in ("challan_number", "design_number"):
            if field in params.validated_data:
                queryset = queryset.alias(**{f"lower_{field}": Lower(field)}).filter(
                    **{f"lower_{field}": Lower(Value(params.validated_data[field]))}
                )
        queryset = filter_by_assignment(queryset, params.validated_data)
        queryset = filter_by_production(queryset, params.validated_data.get("production_progress"))
        queryset = filter_by_delivery(queryset, params.validated_data.get("delivery_status"))
        return super().filter_queryset(queryset)

    def perform_create(self, serializer):
        user = self.request.user
        serializer.save(
            company_id=user.company_id, created_by=user, status=JobWorkEntry.Status.RECEIVED
        )


class MachineJobWorkEntryCreateView(CompanyMasterQuerysetMixin, generics.CreateAPIView):
    serializer_class = MachineJobWorkEntrySerializer
    permission_classes = [*CompanyMasterQuerysetMixin.permission_classes, CanManageProduction]

    @transaction.atomic
    def perform_create(self, serializer):
        user = self.request.user
        machine = get_object_or_404(Machine, pk=self.kwargs["pk"], company_id=user.company_id)
        serializer.save(
            company_id=user.company_id,
            created_by=user,
            status=JobWorkEntry.Status.RECEIVED,
            machine_id=machine.pk,
        )


class JobWorkEntryDetailView(JobWorkEntryQuerysetMixin, generics.RetrieveUpdateAPIView):
    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.method in ("PATCH", "PUT"):
            return queryset.select_for_update(of=("self",))
        return queryset

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        return super().update(request, *args, **kwargs)
