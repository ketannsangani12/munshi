from django.urls import path

from .views import (
    PaymentInCancelView,
    PaymentInDetailView,
    PaymentInListCreateView,
    PaymentInPDFView,
    PaymentInReceiveView,
)

app_name = "payments"

urlpatterns = [
    path("in/", PaymentInListCreateView.as_view(), name="payment-in-list"),
    path("in/<int:pk>/", PaymentInDetailView.as_view(), name="payment-in-detail"),
    path("in/<int:pk>/receive/", PaymentInReceiveView.as_view(), name="payment-in-receive"),
    path("in/<int:pk>/cancel/", PaymentInCancelView.as_view(), name="payment-in-cancel"),
    path("in/<int:pk>/pdf/", PaymentInPDFView.as_view(), name="payment-in-pdf"),
]
