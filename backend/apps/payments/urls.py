from django.urls import path

from .views import (
    PaymentInCancelView,
    PaymentInDetailView,
    PaymentInListCreateView,
    PaymentInPDFView,
    PaymentInReceiveView,
    PaymentOutCancelView,
    PaymentOutDetailView,
    PaymentOutListCreateView,
    PaymentOutPayView,
    PaymentOutPDFView,
)

app_name = "payments"

urlpatterns = [
    path("in/", PaymentInListCreateView.as_view(), name="payment-in-list"),
    path("in/<int:pk>/", PaymentInDetailView.as_view(), name="payment-in-detail"),
    path("in/<int:pk>/receive/", PaymentInReceiveView.as_view(), name="payment-in-receive"),
    path("in/<int:pk>/cancel/", PaymentInCancelView.as_view(), name="payment-in-cancel"),
    path("in/<int:pk>/pdf/", PaymentInPDFView.as_view(), name="payment-in-pdf"),
    path("out/", PaymentOutListCreateView.as_view(), name="payment-out-list"),
    path("out/<int:pk>/", PaymentOutDetailView.as_view(), name="payment-out-detail"),
    path("out/<int:pk>/pay/", PaymentOutPayView.as_view(), name="payment-out-pay"),
    path("out/<int:pk>/cancel/", PaymentOutCancelView.as_view(), name="payment-out-cancel"),
    path("out/<int:pk>/pdf/", PaymentOutPDFView.as_view(), name="payment-out-pdf"),
]
