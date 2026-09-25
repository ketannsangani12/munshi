from django.urls import path

from .views import (
    SalesInvoiceCancelView,
    SalesInvoiceCreditableView,
    SalesInvoiceDetailView,
    SalesInvoiceDuplicateView,
    SalesInvoiceFinalizeView,
    SalesInvoiceListCreateView,
    SalesInvoiceOutstandingView,
    SalesInvoicePDFView,
)

app_name = "sales"

urlpatterns = [
    path("invoices/", SalesInvoiceListCreateView.as_view(), name="invoice-list"),
    path(
        "invoices/outstanding/",
        SalesInvoiceOutstandingView.as_view(),
        name="invoice-outstanding",
    ),
    path(
        "invoices/creditable/",
        SalesInvoiceCreditableView.as_view(),
        name="invoice-creditable",
    ),
    path("invoices/<int:pk>/", SalesInvoiceDetailView.as_view(), name="invoice-detail"),
    path(
        "invoices/<int:pk>/finalize/",
        SalesInvoiceFinalizeView.as_view(),
        name="invoice-finalize",
    ),
    path("invoices/<int:pk>/cancel/", SalesInvoiceCancelView.as_view(), name="invoice-cancel"),
    path(
        "invoices/<int:pk>/duplicate/",
        SalesInvoiceDuplicateView.as_view(),
        name="invoice-duplicate",
    ),
    path("invoices/<int:pk>/pdf/", SalesInvoicePDFView.as_view(), name="invoice-pdf"),
]
