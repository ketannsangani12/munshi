"""
Expense categories are mounted at the top-level ``/api/expense-categories/``
(not nested under ``/api/expenses/categories/``, unlike
``apps.items.urls``' item categories) — this is the exact path the Expenses
module spec calls for, so this lives in its own urlconf file with its own
``app_name`` rather than being folded into ``apps.expenses.urls``.
"""

from django.urls import path

from .views import ExpenseCategoryDetailView, ExpenseCategoryListCreateView

app_name = "expense_categories"

urlpatterns = [
    path("", ExpenseCategoryListCreateView.as_view(), name="category-list"),
    path("<int:pk>/", ExpenseCategoryDetailView.as_view(), name="category-detail"),
]
