from django.urls import path

from .views import PaymentTermDetailView, PaymentTermListCreateView, PaymentTermSetDefaultView

app_name = "settings"

urlpatterns = [
    path("payment-terms/", PaymentTermListCreateView.as_view(), name="payment-term-list"),
    path("payment-terms/<int:pk>/", PaymentTermDetailView.as_view(), name="payment-term-detail"),
    path(
        "payment-terms/<int:pk>/set-default/",
        PaymentTermSetDefaultView.as_view(),
        name="payment-term-set-default",
    ),
]
