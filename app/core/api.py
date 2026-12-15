# trace: NFR-SC-10, NFR-OM-01, NFR-SC-03
"""Web API foundation (Django REST Framework).

- api_exception_handler: every error is returned as {"error": {code, message, details, context}} without internal
  information (NFR-SC-10); unexpected exceptions become SYSTEM_ERROR and are written to the error log (LOG-02).
"""

import logging

from rest_framework import exceptions as drf_exceptions
from rest_framework.response import Response
from rest_framework.views import APIView

from core import access, jsonlog
from core.errors import (
    AppError,
    AuthenticationRequired,
    NotFound,
    PermissionDenied,
    SystemFailure,
    ValidationFailed,
    detail,
)


# trace: NFR-SC-10, NFR-OM-01
def error_response(error: AppError) -> Response:
    return Response(error.as_payload(), status=error.http_status)


# trace: NFR-SC-10, NFR-OM-01
def api_exception_handler(exc, context):
    if isinstance(exc, AppError):
        error = exc
    elif isinstance(exc, (drf_exceptions.NotAuthenticated, drf_exceptions.AuthenticationFailed)):
        error = AuthenticationRequired()
    elif isinstance(exc, drf_exceptions.PermissionDenied):
        error = PermissionDenied()
    elif isinstance(exc, drf_exceptions.ParseError):
        error = ValidationFailed([detail("body", "要求本文をJSONとして解釈できません。")])
    elif isinstance(exc, drf_exceptions.UnsupportedMediaType):
        error = ValidationFailed([detail("body", "要求本文はJSON（application/json）で送信してください。")])
    elif isinstance(exc, drf_exceptions.NotAcceptable):
        # The Web API answers only in JSON (received API Style); another Accept is a client input error (ERR-01).
        error = ValidationFailed([detail("Accept", "応答はJSON（application/json）だけです。")])
    elif isinstance(exc, (drf_exceptions.NotFound, drf_exceptions.MethodNotAllowed)):
        # An undefined method of an API path is an API that does not exist (ERR-06); 405 is not in the received
        # HTTP Status Mapping. ApiView.http_method_not_allowed checks login / role first (CMN-14).
        error = NotFound()
    elif isinstance(exc, drf_exceptions.APIException) and 400 <= exc.status_code < 500:
        error = ValidationFailed([detail("request", "要求の形式に誤りがあります。")])
    else:
        jsonlog.error_log("system_error", exc)
        error = SystemFailure()
    if error.kind == "external":
        jsonlog.error_log("payment_service_error")
    elif error.kind != "system":
        jsonlog.app_log("api_error", error.kind, level=logging.INFO, error_code=error.code)
    return error_response(error)


_ACCESS_RULES = {"login": access.require_login, "buyer": access.require_buyer, "admin": access.require_admin}


# trace: NFR-SC-10, NFR-SC-03
class ApiView(APIView):
    """Base class: JSON in / JSON out; CSRF is not involved because the login state is a bearer value.

    ``access_rule`` names the login / role requirement shared by all methods of the endpoint ("login", "buyer",
    "admin" or None). ``initial`` applies it before DRF's content negotiation (the Accept check, an input error
    ERR-01), before an undefined method (including OPTIONS, which has no metadata response) is reported and
    before the handler reads the request body, so the judgement order authentication -> permission -> input ->
    others is kept (CMN-14) and no endpoint description is disclosed (NFR-SC-10).
    """

    access_rule: str | None = None

    def initial(self, request, *args, **kwargs):
        # CMN-14 ① authentication / ② permission first; DRF's initial() negotiates the response format before
        # authenticating, which would report an unsupported Accept (③ input) ahead of 401 / 403.
        self.perform_authentication(request)
        rule = _ACCESS_RULES.get(self.access_rule)
        if rule is not None:
            rule(request.user)
        super().initial(request, *args, **kwargs)

    def http_method_not_allowed(self, request, *args, **kwargs):
        # Login / role were already checked in initial() (CMN-14); an undefined method is ERR-06.
        raise NotFound()

    def body(self, request) -> dict:
        data = request.data
        if not isinstance(data, dict):
            raise ValidationFailed([detail("body", "要求本文はJSONオブジェクトで送信してください。")])
        return data
