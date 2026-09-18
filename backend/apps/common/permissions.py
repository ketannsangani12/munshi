"""Reusable DRF permissions shared across business modules."""

from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView


class HasCompany(BasePermission):
    """
    Require the authenticated user to belong to a company.

    Every tenant-scoped model (starting with Party) is filtered by the
    requesting user's company; this permission gives a clear, explicit error
    instead of a confusing empty queryset or a database error when a user
    has no company assigned.
    """

    message = "Your account is not associated with a company yet. Contact an administrator."

    def has_permission(self, request: Request, view: APIView) -> bool:
        user = request.user
        return bool(user and user.is_authenticated and user.company_id)
