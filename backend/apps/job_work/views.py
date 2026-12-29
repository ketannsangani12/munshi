from django.db.models import (
    CharField,
    Count,
    Exists,
    F,
    Func,
    OuterRef,
    Prefetch,
    QuerySet,
    Subquery,
    Value,
)
from django.db.models.functions import Coalesce
from rest_framework import filters, generics, permissions, serializers
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request

from apps.common.permissions import HasCompany

from .assignment_services import open_assignments_for_company
from .models import JobWorkAssignment, Karigar, Machine
from .serializers import (
    JobWorkMasterSerializer,
    KarigarOptionSerializer,
    KarigarSerializer,
    MachineOptionSerializer,
    MachineSerializer,
)


class CompanyMasterQuerysetMixin:
    permission_classes = [permissions.IsAuthenticated, HasCompany]
    request: Request

    def get_queryset(self) -> QuerySet:
        return self.serializer_class.Meta.model.objects.filter(
            company_id=self.request.user.company_id
        )


class MasterOrderingFilter(filters.OrderingFilter):
    def get_ordering(self, request, queryset, view):
        ordering = super().get_ordering(request, queryset, view)
        if ordering and not any(field.lstrip("-") == "id" for field in ordering):
            return [*ordering, "id"]
        return ordering


class MasterListCreateView(CompanyMasterQuerysetMixin, generics.ListCreateAPIView):
    filter_backends = [filters.SearchFilter, MasterOrderingFilter]

    def get_queryset(self) -> QuerySet:
        queryset = super().get_queryset()
        active = self.request.query_params.get("is_active")
        if active is None:
            return queryset
        try:
            is_active = serializers.BooleanField().run_validation(active)
        except ValidationError as error:
            raise ValidationError({"is_active": error.detail}) from error
        return queryset.filter(is_active=is_active)

    def perform_create(self, serializer: JobWorkMasterSerializer) -> None:
        user = self.request.user
        serializer.save(company_id=user.company_id, created_by=user)


class MasterOptionsView(CompanyMasterQuerysetMixin, generics.ListAPIView):
    pagination_class = None

    def get_queryset(self) -> QuerySet:
        return super().get_queryset().filter(is_active=True)


class ProductionMasterQuerysetMixin:
    def get_queryset(self):
        queryset = super().get_queryset()
        company = self.request.user.company_id
        status = JobWorkAssignment.Status
        scoped = JobWorkAssignment.objects.filter(
            company_id=company,
            job_work_entry__company_id=company,
            machine__company_id=company,
            karigar__company_id=company,
        )
        running = scoped.filter(status=status.IN_PROGRESS)
        # These endpoints use the same authenticated company-member read policy as entries.
        queryset = queryset.prefetch_related(
            Prefetch(
                "jobworkassignment_set",
                queryset=running.select_related(
                    "job_work_entry__party", "job_work_entry__unit", "machine", "karigar"
                ).order_by("started_at", "id"),
                to_attr="running_assignments",
            )
        )
        if queryset.model is not Machine:
            return queryset

        pending = (
            scoped.filter(machine_id=OuterRef("pk"), status=status.ASSIGNED)
            .order_by()
            .values("machine_id")
            .annotate(total=Count("pk"))
            .values("total")
        )
        queryset = queryset.annotate(pending_assignment_count=Coalesce(Subquery(pending), Value(0)))
        production_status = self.request.query_params.get("production_status")
        if production_status is not None and "pk" not in self.kwargs:
            if production_status not in ("RUNNING", "IDLE"):
                raise ValidationError({"production_status": ["Select Running or Idle."]})
            has_running = Exists(running.filter(machine_id=OuterRef("pk")))
            queryset = queryset.filter(
                has_running if production_status == "RUNNING" else ~has_running
            )
        return queryset


class MachineListCreateView(ProductionMasterQuerysetMixin, MasterListCreateView):
    serializer_class = MachineSerializer
    search_fields = ["machine_number", "machine_name"]
    ordering_fields = [
        "machine_number",
        "machine_name",
        "is_active",
        "created_at",
        "updated_at",
        "id",
    ]
    ordering = Machine._meta.ordering


class MachineDetailView(
    ProductionMasterQuerysetMixin, CompanyMasterQuerysetMixin, generics.RetrieveUpdateAPIView
):
    serializer_class = MachineSerializer


class MachineOptionsView(MasterOptionsView):
    serializer_class = MachineOptionSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.query_params.get("available_for_assignment") == "true":
            occupied = open_assignments_for_company(self.request.user.company_id)
            return queryset.filter(~Exists(occupied.filter(machine_id=OuterRef("pk"))))
        return queryset


class KarigarListCreateView(ProductionMasterQuerysetMixin, MasterListCreateView):
    serializer_class = KarigarSerializer
    search_fields = ["name", "mobile_number", "mobile_digits"]
    ordering_fields = ["name", "mobile_number", "is_active", "created_at", "updated_at", "id"]
    ordering = Karigar._meta.ordering

    def get_queryset(self) -> QuerySet[Karigar]:
        return (
            super()
            .get_queryset()
            .alias(
                mobile_digits=Func(
                    F("mobile_number"),
                    Value("[^0-9]"),
                    Value(""),
                    Value("g"),
                    function="REGEXP_REPLACE",
                    output_field=CharField(),
                )
            )
        )


class KarigarDetailView(
    ProductionMasterQuerysetMixin, CompanyMasterQuerysetMixin, generics.RetrieveUpdateAPIView
):
    serializer_class = KarigarSerializer


class KarigarOptionsView(MasterOptionsView):
    serializer_class = KarigarOptionSerializer
