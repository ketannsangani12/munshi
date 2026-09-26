from django.urls import path

from .views import ReceivableCustomerListView, ReceivableListView, ReceivableSummaryView

app_name = "receivables"

urlpatterns = [
    path("", ReceivableListView.as_view(), name="receivable-list"),
    path("summary/", ReceivableSummaryView.as_view(), name="receivable-summary"),
    path("customers/", ReceivableCustomerListView.as_view(), name="receivable-customers"),
]
