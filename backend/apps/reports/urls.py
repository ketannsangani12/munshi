from django.urls import path

from .views import ReportCatalogView, ReportDataView, ReportExportView

app_name = "reports"

urlpatterns = [
    path("", ReportCatalogView.as_view(), name="catalog"),
    path("<slug:slug>/", ReportDataView.as_view(), name="data"),
    path("<slug:slug>/pdf/", ReportExportView.as_view(export_format="pdf"), name="pdf"),
    path("<slug:slug>/csv/", ReportExportView.as_view(export_format="csv"), name="csv"),
]
