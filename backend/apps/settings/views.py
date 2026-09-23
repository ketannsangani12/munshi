from django.db.models import QuerySet
from rest_framework import generics, permissions
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import HasCompany

from . import services
from .models import PaymentTerm
from .serializers import PaymentTermSerializer


class PaymentTermQuerysetMixin:
    """Shared queryset scoping: tenant isolation is non-negotiable."""

    request: Request

    def get_base_queryset(self) -> QuerySet[PaymentTerm]:
        # Scoped to the authenticated user's company — never trusts any
        # company/term id supplied by the client. A term belonging to a
        # different company simply doesn't exist from this queryset's
        # point of view, so a mismatched id 404s instead of leaking its
        # existence.
        return PaymentTerm.objects.filter(company=self.request.user.company)


class PaymentTermListCreateView(PaymentTermQuerysetMixin, generics.ListCreateAPIView):
    """
    GET  /api/settings/payment-terms/   -> every term for the current company
    POST /api/settings/payment-terms/   -> create a new (never-default) term
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    serializer_class = PaymentTermSerializer
    # Unpaginated: a company's payment terms are a small, fully-shown
    # reference list (like Item categories/units), not a growing table —
    # same reasoning as the outstanding-invoices endpoint.
    pagination_class = None

    def get_queryset(self) -> QuerySet[PaymentTerm]:
        return self.get_base_queryset()

    def perform_create(self, serializer: PaymentTermSerializer) -> None:
        serializer.save(company=self.request.user.company)


class PaymentTermDetailView(PaymentTermQuerysetMixin, generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/settings/payment-terms/{id}/   -> retrieve
    PUT    /api/settings/payment-terms/{id}/   -> replace
    PATCH  /api/settings/payment-terms/{id}/   -> partial update (e.g. activate/deactivate)
    DELETE /api/settings/payment-terms/{id}/   -> delete (rejected if the default, or in use)
    """

    permission_classes = [permissions.IsAuthenticated, HasCompany]
    serializer_class = PaymentTermSerializer

    def get_queryset(self) -> QuerySet[PaymentTerm]:
        return self.get_base_queryset()

    def perform_update(self, serializer: PaymentTermSerializer) -> None:
        # Deactivating goes through the service layer so the
        # "can't deactivate the default" guard always applies, no matter
        # which HTTP verb the client used to flip is_active.
        instance: PaymentTerm = serializer.instance
        going_inactive = instance.is_active and serializer.validated_data.get("is_active") is False
        if going_inactive:
            try:
                services.deactivate_payment_term(instance)
            except services.PaymentTermValidationError as exc:
                raise ValidationError(exc.errors) from exc
            serializer.validated_data.pop("is_active", None)
        serializer.save()

    def perform_destroy(self, instance: PaymentTerm) -> None:
        try:
            services.delete_payment_term(instance)
        except services.PaymentTermValidationError as exc:
            raise ValidationError(exc.errors) from exc


class PaymentTermSetDefaultView(PaymentTermQuerysetMixin, APIView):
    """POST /api/settings/payment-terms/{id}/set-default/ -> makes this term the company's sole default."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def post(self, request: Request, pk: int) -> Response:
        term = generics.get_object_or_404(self.get_base_queryset(), pk=pk)
        try:
            services.set_default_payment_term(term)
        except services.PaymentTermValidationError as exc:
            raise ValidationError(exc.errors) from exc
        return Response(PaymentTermSerializer(term).data)
