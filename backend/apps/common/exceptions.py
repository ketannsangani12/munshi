"""
Consistent API error responses.

Every error returned by the API has the shape::

    {
        "error": {
            "code": "validation_error",
            "message": "Please correct the highlighted fields.",
            "details": {"email": ["This field is required."]}   # or null
        }
    }

``details`` is only populated for validation errors and maps field names to a
list of messages. Non-field errors are reported under ``non_field_errors``.
Unexpected exceptions are logged server-side and returned as a generic 500 so
internal details are never leaked to clients.
"""

import logging
from typing import Any

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import (
    APIException,
    ErrorDetail,
    NotFound,
    PermissionDenied,
    ValidationError,
)
from rest_framework.response import Response
from rest_framework.serializers import as_serializer_error
from rest_framework.views import set_rollback

logger = logging.getLogger(__name__)

VALIDATION_ERROR_CODE = "validation_error"
VALIDATION_ERROR_MESSAGE = "Please correct the highlighted fields."
SERVER_ERROR_CODE = "server_error"
SERVER_ERROR_MESSAGE = "Something went wrong on our side. Please try again."

NON_FIELD_ERRORS_KEY = "non_field_errors"


def build_error_body(code: str, message: str, details: Any = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details}}


def api_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    """DRF ``EXCEPTION_HANDLER`` producing the unified error envelope."""
    exc = _translate_django_exception(exc)

    if isinstance(exc, APIException):
        return _handle_api_exception(exc)

    return _handle_unexpected_exception(exc, context)


def _translate_django_exception(exc: Exception) -> Exception:
    if isinstance(exc, DjangoValidationError):
        return ValidationError(as_serializer_error(exc))
    if isinstance(exc, Http404):
        return NotFound()
    if isinstance(exc, DjangoPermissionDenied):
        return PermissionDenied()
    return exc


def _handle_api_exception(exc: APIException) -> Response:
    headers: dict[str, str] = {}
    auth_header = getattr(exc, "auth_header", None)
    if auth_header:
        headers["WWW-Authenticate"] = auth_header
    wait = getattr(exc, "wait", None)
    if wait is not None:
        headers["Retry-After"] = str(int(wait))

    detail = exc.detail

    if isinstance(exc, ValidationError):
        body = build_error_body(
            VALIDATION_ERROR_CODE,
            VALIDATION_ERROR_MESSAGE,
            _normalize_validation_details(detail),
        )
    elif isinstance(detail, dict) and "detail" in detail:
        # simplejwt raises AuthenticationFailed/InvalidToken with a dict payload.
        code = str(detail.get("code") or exc.default_code)
        body = build_error_body(code, str(detail["detail"]))
    elif isinstance(detail, dict | list):
        body = build_error_body(
            exc.default_code, str(exc.default_detail), _normalize_validation_details(detail)
        )
    else:
        code = getattr(detail, "code", None) or exc.default_code
        body = build_error_body(str(code), str(detail))

    set_rollback()
    return Response(body, status=exc.status_code, headers=headers)


def _handle_unexpected_exception(exc: Exception, context: dict[str, Any]) -> Response:
    request = context.get("request")
    logger.exception(
        "Unhandled exception while processing %s %s",
        getattr(request, "method", "?"),
        getattr(request, "path", "?"),
        exc_info=exc,
    )
    set_rollback()
    return Response(
        build_error_body(SERVER_ERROR_CODE, SERVER_ERROR_MESSAGE),
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )


def _normalize_validation_details(detail: Any) -> dict[str, Any]:
    """Coerce DRF's ErrorDetail structures into plain ``{field: [messages]}``."""
    if isinstance(detail, dict):
        return {str(key): _normalize_value(value) for key, value in detail.items()}
    return {NON_FIELD_ERRORS_KEY: _normalize_value(detail)}


def _normalize_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _normalize_value(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        # Flatten a list of messages; keep nested structures (e.g. list serializers).
        if all(isinstance(item, str | ErrorDetail) for item in value):
            return [str(item) for item in value]
        return [_normalize_value(item) for item in value]
    return [str(value)]
