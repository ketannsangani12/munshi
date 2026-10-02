"""``GET`` / ``PATCH /api/company/`` — the signed-in user's own firm profile."""

from rest_framework import generics, permissions
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser

from apps.common.permissions import HasCompany

from .serializers import CompanyProfileSerializer


class CompanyProfileView(generics.RetrieveUpdateAPIView):
    permission_classes = [permissions.IsAuthenticated, HasCompany]
    serializer_class = CompanyProfileSerializer
    # JSON for text fields; multipart when a logo/signature file is attached.
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        return self.request.user.company
