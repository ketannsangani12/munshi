from django.urls import path

from . import assignment_services
from .assignment_views import (
    AssignmentCancelView,
    AssignmentCompleteProductionView,
    AssignmentDetailView,
    AssignmentListCreateView,
    AssignmentProductionView,
    AssignmentReadyView,
    JobWorkDeliveryListCreateView,
    JobWorkHistoryView,
)
from .entry_views import (
    JobWorkEntryDetailView,
    JobWorkEntryListCreateView,
    MachineJobWorkEntryCreateView,
)
from .dashboard_views import JobWorkDashboardView
from .views import (
    KarigarDetailView,
    KarigarListCreateView,
    KarigarOptionsView,
    MachineDetailView,
    MachineListCreateView,
    MachineOptionsView,
)

app_name = "job_work"

urlpatterns = [
    path("dashboard/", JobWorkDashboardView.as_view(), name="dashboard"),
    path("entries/", JobWorkEntryListCreateView.as_view(), name="entry-list"),
    path("entries/<int:pk>/", JobWorkEntryDetailView.as_view(), name="entry-detail"),
    path(
        "entries/<int:entry_id>/assignments/",
        AssignmentListCreateView.as_view(),
        name="assignment-list",
    ),
    path("entries/<int:entry_id>/history/", JobWorkHistoryView.as_view(), name="entry-history"),
    path(
        "entries/<int:entry_id>/deliveries/",
        JobWorkDeliveryListCreateView.as_view(),
        name="entry-deliveries",
    ),
    path("assignments/<int:pk>/", AssignmentDetailView.as_view(), name="assignment-detail"),
    path("assignments/<int:pk>/cancel/", AssignmentCancelView.as_view(), name="assignment-cancel"),
    path(
        "assignments/<int:pk>/ready-to-deliver/",
        AssignmentReadyView.as_view(),
        name="assignment-ready",
    ),
    path(
        "assignments/<int:pk>/start-production/",
        AssignmentProductionView.as_view(operation=assignment_services.start_production),
        name="assignment-start-production",
    ),
    path(
        "assignments/<int:pk>/complete-production/",
        AssignmentCompleteProductionView.as_view(),
        name="assignment-complete-production",
    ),
    path("machines/", MachineListCreateView.as_view(), name="machine-list"),
    path("machines/options/", MachineOptionsView.as_view(), name="machine-options"),
    path("machines/<int:pk>/", MachineDetailView.as_view(), name="machine-detail"),
    path(
        "machines/<int:pk>/entries/",
        MachineJobWorkEntryCreateView.as_view(),
        name="machine-entry-create",
    ),
    path("karigars/", KarigarListCreateView.as_view(), name="karigar-list"),
    path("karigars/options/", KarigarOptionsView.as_view(), name="karigar-options"),
    path("karigars/<int:pk>/", KarigarDetailView.as_view(), name="karigar-detail"),
]
