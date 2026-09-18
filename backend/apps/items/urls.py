from django.urls import path

from .views import (
    ItemCategoryDetailView,
    ItemCategoryListCreateView,
    ItemDetailView,
    ItemListCreateView,
    UnitDetailView,
    UnitListCreateView,
)

app_name = "items"

urlpatterns = [
    path("categories/", ItemCategoryListCreateView.as_view(), name="category-list"),
    path("categories/<int:pk>/", ItemCategoryDetailView.as_view(), name="category-detail"),
    path("units/", UnitListCreateView.as_view(), name="unit-list"),
    path("units/<int:pk>/", UnitDetailView.as_view(), name="unit-detail"),
    path("", ItemListCreateView.as_view(), name="item-list"),
    path("<int:pk>/", ItemDetailView.as_view(), name="item-detail"),
]
