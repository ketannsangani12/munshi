from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.generics import RetrieveAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from . import services
from .serializers import LoginSerializer, LogoutSerializer, UserSerializer


class LoginView(TokenObtainPairView):
    """POST /api/auth/login/  ->  {access, refresh, user}"""

    serializer_class = LoginSerializer
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth_login"


class RefreshView(TokenRefreshView):
    """POST /api/auth/refresh/  ->  {access, refresh}  (refresh tokens rotate)"""


class LogoutView(APIView):
    """POST /api/auth/logout/  ->  204. Blacklists the supplied refresh token."""

    permission_classes = [IsAuthenticated]

    def post(self, request: Request) -> Response:
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            services.blacklist_refresh_token(serializer.validated_data["refresh"])
        except services.InvalidRefreshToken:
            raise ValidationError({"refresh": ["Token is invalid or expired."]}) from None
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(RetrieveAPIView):
    """GET /api/auth/me/  ->  the authenticated user."""

    permission_classes = [IsAuthenticated]
    serializer_class = UserSerializer

    def get_object(self):
        return self.request.user
