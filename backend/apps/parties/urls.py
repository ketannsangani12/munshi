from django.urls import path

from .views import PartyDetailView, PartyLedgerView, PartyListCreateView

app_name = "parties"

urlpatterns = [
    path("", PartyListCreateView.as_view(), name="party-list"),
    path("<int:pk>/", PartyDetailView.as_view(), name="party-detail"),
    path("<int:pk>/ledger/", PartyLedgerView.as_view(), name="party-ledger"),
]
