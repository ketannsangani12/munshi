from django.urls import path

from .views import (
    PartyDetailView,
    PartyLedgerListView,
    PartyLedgerSummaryView,
    PartyListCreateView,
)

app_name = "parties"

urlpatterns = [
    path("", PartyListCreateView.as_view(), name="party-list"),
    path("<int:pk>/", PartyDetailView.as_view(), name="party-detail"),
    path("<int:pk>/ledger/", PartyLedgerListView.as_view(), name="party-ledger"),
    path("<int:pk>/ledger/summary/", PartyLedgerSummaryView.as_view(), name="party-ledger-summary"),
]
