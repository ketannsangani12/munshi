from django.urls import path

from .views import PayableListView, PayableSummaryView, PayableSupplierListView

app_name = "payables"

urlpatterns = [
    path("", PayableListView.as_view(), name="payable-list"),
    path("summary/", PayableSummaryView.as_view(), name="payable-summary"),
    path("suppliers/", PayableSupplierListView.as_view(), name="payable-suppliers"),
]
