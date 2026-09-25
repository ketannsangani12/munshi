from django.urls import path

from .views import (
    ExpenseCancelView,
    ExpenseDetailView,
    ExpenseDuplicateView,
    ExpenseListCreateView,
    ExpensePDFView,
    ExpenseRecordView,
)

app_name = "expenses"

urlpatterns = [
    path("", ExpenseListCreateView.as_view(), name="expense-list"),
    path("<int:pk>/", ExpenseDetailView.as_view(), name="expense-detail"),
    path("<int:pk>/record/", ExpenseRecordView.as_view(), name="expense-record"),
    path("<int:pk>/cancel/", ExpenseCancelView.as_view(), name="expense-cancel"),
    path("<int:pk>/duplicate/", ExpenseDuplicateView.as_view(), name="expense-duplicate"),
    path("<int:pk>/pdf/", ExpensePDFView.as_view(), name="expense-pdf"),
]
