from django.urls import path

from .views import (
    PurchaseBillCancelView,
    PurchaseBillDetailView,
    PurchaseBillDuplicateView,
    PurchaseBillFinalizeView,
    PurchaseBillListCreateView,
    PurchaseBillPDFView,
)

app_name = "purchases"

urlpatterns = [
    path("", PurchaseBillListCreateView.as_view(), name="purchase-bill-list"),
    path("<int:pk>/", PurchaseBillDetailView.as_view(), name="purchase-bill-detail"),
    path(
        "<int:pk>/finalize/",
        PurchaseBillFinalizeView.as_view(),
        name="purchase-bill-finalize",
    ),
    path("<int:pk>/cancel/", PurchaseBillCancelView.as_view(), name="purchase-bill-cancel"),
    path(
        "<int:pk>/duplicate/",
        PurchaseBillDuplicateView.as_view(),
        name="purchase-bill-duplicate",
    ),
    path("<int:pk>/pdf/", PurchaseBillPDFView.as_view(), name="purchase-bill-pdf"),
]
