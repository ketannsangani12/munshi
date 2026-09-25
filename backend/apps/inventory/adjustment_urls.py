"""
Stock Adjustments are mounted at the top-level ``/api/stock-adjustments/``
(not nested under ``/api/inventory/``) — mirrors how
``apps.expenses.category_urls`` mounts Expense Categories at their own
top-level path per that module's own spec; this module's spec (§32) asks
for the same shape.
"""

from django.urls import path

from .views import (
    StockAdjustmentCancelView,
    StockAdjustmentDetailView,
    StockAdjustmentListCreateView,
    StockAdjustmentRecordView,
)

app_name = "stock_adjustments"

urlpatterns = [
    path("", StockAdjustmentListCreateView.as_view(), name="stock-adjustment-list"),
    path("<int:pk>/", StockAdjustmentDetailView.as_view(), name="stock-adjustment-detail"),
    path("<int:pk>/record/", StockAdjustmentRecordView.as_view(), name="stock-adjustment-record"),
    path("<int:pk>/cancel/", StockAdjustmentCancelView.as_view(), name="stock-adjustment-cancel"),
]
