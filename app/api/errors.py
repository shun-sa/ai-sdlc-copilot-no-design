# trace: NFR-SC-10, NFR-SC-04, NFR-OM-11
"""Error responses of the Web API (受領補足条件 2.1).

The body is {"error": {"code", "message", "details", "context"}}.
Unexpected exceptions become INTERNAL_ERROR (500) without stack traces,
SQL or paths (NFR-SC-10); the exception type and location are written
to the error log (LOG-02).
"""
from __future__ import annotations

import logging

from django.http import Http404, JsonResponse
from rest_framework import exceptions as drf_exceptions
from rest_framework.response import Response

from core.errors import (
    AppError,
    AuthenticationRequired,
    NotFound,
    PermissionDenied,
    SystemFailure,
    ValidationFailed,
)
from core.logging import APP_LOGGER, log_event, log_system_error, note_outcome


# trace: NFR-SC-10, NFR-OM-11
def app_error_response(error: AppError) -> Response:
    note_outcome(error.kind, error.code)
    if error.status < 500:
        log_event(
            APP_LOGGER,
            "request_rejected",
            logging.INFO,
            error_kind=error.kind,
            error_code=error.code,
        )
    return Response(error.as_dict(), status=error.status)


# trace: NFR-SC-10, NFR-SC-04, NFR-OM-11
def exception_handler(exc, context):
    if isinstance(exc, AppError):
        return app_error_response(exc)
    if isinstance(exc, drf_exceptions.ParseError):
        reason = "要求本文を JSON として解釈できません。"
        return app_error_response(
            ValidationFailed(details=[{"field": "body", "reason": reason}])
        )
    if isinstance(exc, drf_exceptions.UnsupportedMediaType):
        reason = "要求本文は application/json で送信してください。"
        return app_error_response(
            ValidationFailed(details=[{"field": "body", "reason": reason}])
        )
    if isinstance(
        exc,
        (drf_exceptions.NotAuthenticated, drf_exceptions.AuthenticationFailed),
    ):
        return app_error_response(AuthenticationRequired())
    if isinstance(exc, drf_exceptions.PermissionDenied):
        return app_error_response(PermissionDenied())
    if isinstance(exc, (drf_exceptions.NotFound, Http404)):
        return app_error_response(NotFound(code="RESOURCE_NOT_FOUND"))
    if isinstance(exc, drf_exceptions.MethodNotAllowed):
        error = AppError(
            "この操作は許可されていません。", code="METHOD_NOT_ALLOWED"
        )
        return Response(error.as_dict(), status=405)
    if isinstance(exc, drf_exceptions.APIException):
        error = AppError(code="REQUEST_ERROR", message="要求を処理できません。")
        return Response(error.as_dict(), status=exc.status_code)
    log_system_error(exc)
    failure = SystemFailure()
    note_outcome(failure.kind, failure.code)
    return Response(failure.as_dict(), status=500)


# trace: NFR-SC-10, NFR-OM-11
def json_not_found(request) -> JsonResponse:
    error = NotFound(code="RESOURCE_NOT_FOUND")
    note_outcome(error.kind, error.code)
    return JsonResponse(error.as_dict(), status=404)


# trace: NFR-SC-10
def json_system_error(request) -> JsonResponse:
    return JsonResponse(SystemFailure().as_dict(), status=500)
