from django.urls import path

from .views import (
    BankAccountDetailView,
    BankAccountListCreateView,
    BankAccountSummaryView,
    BankAccountTransactionsView,
)

app_name = "banking"

urlpatterns = [
    path("accounts/", BankAccountListCreateView.as_view(), name="account-list"),
    path("accounts/<int:pk>/", BankAccountDetailView.as_view(), name="account-detail"),
    path("accounts/<int:pk>/summary/", BankAccountSummaryView.as_view(), name="account-summary"),
    path(
        "accounts/<int:pk>/transactions/",
        BankAccountTransactionsView.as_view(),
        name="account-transactions",
    ),
]
