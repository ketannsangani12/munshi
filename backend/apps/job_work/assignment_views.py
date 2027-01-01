from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.users.models import User

from . import assignment_services
from .assignment_serializers import (
    CancelAssignmentSerializer,
    CompleteProductionSerializer,
    JobWorkAssignmentSerializer,
    JobWorkAssignmentWriteSerializer,
    JobWorkDeliverySerializer,
    JobWorkDeliveryWriteSerializer,
    JobWorkHistorySerializer,
)
from .models import JobWorkAssignment, JobWorkEntry
from .views import CompanyMasterQuerysetMixin


class EntryParentMixin:
    def get_entry(self):
        return get_object_or_404(
            JobWorkEntry, pk=self.kwargs["entry_id"], company_id=self.request.user.company_id
        )


class AssignmentQuerysetMixin(CompanyMasterQuerysetMixin):
    serializer_class = JobWorkAssignmentSerializer

    def get_queryset(self):
        company = self.request.user.company_id
        return (
            super()
            .get_queryset()
            .filter(job_work_entry__company_id=company)
            .select_related(
                "job_work_entry__unit", "machine", "karigar", "assigned_by", "cancelled_by"
            )
        )


class CanManageProduction(permissions.BasePermission):
    message = "Only administrators and staff can update production."

    def has_permission(self, request, view):
        return request.user.role in (User.Role.ADMIN, User.Role.STAFF)


class AssignmentListCreateView(
    EntryParentMixin, AssignmentQuerysetMixin, generics.ListCreateAPIView
):
    def get_permissions(self):
        access = super().get_permissions()
        if self.request.method == "POST":
            access.append(CanManageProduction())
        return access

    def get_queryset(self):
        return super().get_queryset().filter(job_work_entry=self.get_entry())

    def filter_queryset(self, queryset):
        raw = self.request.query_params.get("status")
        if raw is None:
            return queryset
        try:
            value = serializers.ChoiceField(
                choices=JobWorkAssignment.Status.choices
            ).run_validation(raw)
        except ValidationError as error:
            raise ValidationError({"status": error.detail}) from error
        return queryset.filter(status=value)

    def create(self, request, *args, **kwargs):
        entry = self.get_entry()
        serializer = JobWorkAssignmentWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        saved = assignment_services.create_assignment(
            entry.pk, request.user, serializer.validated_data
        )
        return Response(self.get_serializer(saved).data, status=status.HTTP_201_CREATED)


class AssignmentDetailView(AssignmentQuerysetMixin, generics.RetrieveAPIView):
    def patch(self, request, *args, **kwargs):
        assignment = self.get_object()
        serializer = JobWorkAssignmentWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        updated = assignment_services.update_assignment(
            assignment.job_work_entry_id, assignment.pk, request.user, serializer.validated_data
        )
        return Response(self.get_serializer(updated).data)


class AssignmentCancelView(AssignmentQuerysetMixin, generics.GenericAPIView):
    def post(self, request, *args, **kwargs):
        assignment = self.get_object()
        serializer = CancelAssignmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = assignment_services.cancel_assignment(
            assignment.job_work_entry_id,
            assignment.pk,
            request.user,
            serializer.validated_data["cancellation_reason"],
        )
        return Response(self.get_serializer(updated).data)


class AssignmentReadyView(AssignmentQuerysetMixin, generics.GenericAPIView):
    permission_classes = [*AssignmentQuerysetMixin.permission_classes, CanManageProduction]

    def post(self, request, *args, **kwargs):
        assignment = self.get_object()
        updated = assignment_services.mark_assignment_ready(
            assignment.job_work_entry_id, assignment.pk, request.user
        )
        return Response(self.get_serializer(updated).data)


class JobWorkDeliveryListCreateView(
    EntryParentMixin, CompanyMasterQuerysetMixin, generics.ListCreateAPIView
):
    serializer_class = JobWorkDeliverySerializer

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .filter(job_work_entry=self.get_entry())
            .select_related("job_work_entry__party", "created_by")
        )

    def create(self, request, *args, **kwargs):
        entry = self.get_entry()
        serializer = JobWorkDeliveryWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        delivery = assignment_services.record_delivery(
            entry.pk, request.user, **serializer.validated_data
        )
        return Response(self.get_serializer(delivery).data, status=201)


class JobWorkHistoryView(EntryParentMixin, CompanyMasterQuerysetMixin, generics.ListAPIView):
    serializer_class = JobWorkHistorySerializer

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .filter(job_work_entry=self.get_entry())
            .select_related("performed_by")
        )


class AssignmentProductionView(AssignmentQuerysetMixin, generics.GenericAPIView):
    permission_classes = [*AssignmentQuerysetMixin.permission_classes, CanManageProduction]
    operation = None

    def get_operation_data(self, request):
        return {}

    def post(self, request, *args, **kwargs):
        assignment = self.get_object()
        updated = self.operation(
            assignment.job_work_entry_id,
            assignment.pk,
            request.user,
            **self.get_operation_data(request),
        )
        return Response(self.get_serializer(updated).data)


class AssignmentCompleteProductionView(AssignmentProductionView):
    operation = staticmethod(assignment_services.complete_production)

    def get_operation_data(self, request):
        serializer = CompleteProductionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data
