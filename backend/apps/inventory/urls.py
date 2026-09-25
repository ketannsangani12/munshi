from django.urls import path

from .views import InventoryListView, StockDetailView, StockMovementListView

app_name = "inventory"

urlpatterns = [
    path("", InventoryListView.as_view(), name="inventory-list"),
    path("<int:pk>/", StockDetailView.as_view(), name="stock-detail"),
    path("<int:item_id>/movements/", StockMovementListView.as_view(), name="stock-movements"),
]
