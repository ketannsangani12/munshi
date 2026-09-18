"""
Authentication-related business logic.

Views stay thin and delegate anything beyond request/response plumbing here.
"""

from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from .models import User


class InvalidRefreshToken(Exception):
    """Raised when a refresh token cannot be parsed or is already blacklisted."""


def blacklist_refresh_token(raw_token: str) -> None:
    """Invalidate a refresh token so it can no longer mint access tokens."""
    try:
        RefreshToken(raw_token).blacklist()
    except TokenError as exc:
        raise InvalidRefreshToken(str(exc)) from exc


def issue_tokens_for_user(user: User) -> dict[str, str]:
    """Create a fresh access/refresh pair for ``user`` (used by tests and future flows)."""
    refresh = RefreshToken.for_user(user)
    return {"access": str(refresh.access_token), "refresh": str(refresh)}
