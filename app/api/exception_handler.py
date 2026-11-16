# trace: FR-001, FR-031, NFR-SC-10, NFR-OM-01, NFR-SC-06
"""Single place where an exception becomes a JSON error response.

Body shape (Project AI Steering 6):
``{"error": {"code": ..., "message": ..., "details": [...], "context": {}}}``.
Stack traces and SQL are written to the application log only, never to the
response (NFR-SC-10, ERR-08).
"""

import logging

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework.exceptions import APIException, MethodNotAllowed, NotAuthenticated, ParseError
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from core import errors
from core.errors import AppError

logger = logging.getLogger("minicommerce.api")


# trace: FR-001, FR-031, NFR-SC-10
def api_exception_handler(exc, context):
    """Convert any exception into the fixed error response body."""
    if isinstance(exc, AppError):
        return _response(exc)
    if isinstance(exc, Http404):
        return _response(AppError.not_found())
    if isinstance(exc, DjangoPermissionDenied):
        return _response(AppError.permission_denied())
    if isinstance(exc, (NotAuthenticated,)):
        return _response(AppError.authentication_required())
    if isinstance(exc, ParseError):
        return _response(
            AppError.validation(
                [AppError.field("body", "要求本文を JSON として解釈できません。")]
            )
        )
    if isinstance(exc, MethodNotAllowed):
        response = drf_exception_handler(exc, context)
        payload = AppError(
            errors.VALIDATION_ERROR, message="この URL ではその操作を行えません。"
        ).to_payload()
        return Response(payload, status=response.status_code if response else 405)
    if isinstance(exc, APIException):
        response = drf_exception_handler(exc, context)
        if response is not None:
            payload = AppError(
                errors.VALIDATION_ERROR, message=str(exc.detail)
            ).to_payload()
            return Response(payload, status=response.status_code)

    logger.exception(
        "unhandled error",
        extra={
            "log": "LOG-02",
            "event": "system_error",
            "error_code": errors.INTERNAL_SERVER_ERROR,
            "error_type": f"{type(exc).__module__}.{type(exc).__qualname__}",
            "user_id": _user_id(context),
        },
    )
    return _response(AppError(errors.INTERNAL_SERVER_ERROR))


# trace: NFR-OM-01, NFR-SC-06
def _user_id(context) -> int | None:
    """利用者 (LOG-02). Only the identifier, never the e-mail address."""
    request = (context or {}).get("request")
    user = getattr(request, "user", None)
    if getattr(user, "is_authenticated", False):
        return getattr(user, "pk", None)
    return None


# trace: FR-001
def _response(error: AppError) -> Response:
    return Response(error.to_payload(), status=error.http_status)
