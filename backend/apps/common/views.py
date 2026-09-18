from django.db import connection
from django.db.utils import OperationalError
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthCheckView(APIView):
    """Lightweight liveness/readiness probe: ``GET /api/health/``."""

    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes: list = []

    def get(self, request: Request) -> Response:
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
            database = "ok"
            http_status = status.HTTP_200_OK
        except OperationalError:
            database = "unavailable"
            http_status = status.HTTP_503_SERVICE_UNAVAILABLE

        return Response(
            {"status": "ok" if database == "ok" else "degraded", "database": database},
            status=http_status,
        )
