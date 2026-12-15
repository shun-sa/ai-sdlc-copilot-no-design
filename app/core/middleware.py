# trace: NFR-OM-01, NFR-OM-11, NFR-OM-18, NFR-SC-09, NFR-SC-21
# trace: NFR-EN-05
"""Request-level middleware.

RequestContextMiddleware: X-Request-ID propagation, the application log
(LOG-01) at the start and the end of every process and one access log
line per request (LOG-03).
SessionInactivityMiddleware: the screen login state ends after 30
minutes without any request (CMN-10, NFR-SC-09).
SecurityHeadersMiddleware: Content-Security-Policy on every response
(NFR-SC-21, VUL-08).
"""
from __future__ import annotations

import logging
import re
import time
import uuid

from django.conf import settings
from django.contrib.auth import logout

from core import clock
from core.logging import (
    ACCESS_LOGGER,
    APP_LOGGER,
    log_event,
    outcome_var,
    request_id_var,
    user_id_var,
)

_REQUEST_ID_RE = re.compile(r"[\x21-\x7e]{1,128}")
LAST_ACTIVITY_KEY = "mc_last_activity"
# LOG-01: error kind of a response that no error handler has noted.
_STATUS_KINDS = {
    400: "input",
    401: "authentication",
    403: "permission",
    404: "not_found",
    409: "business",
}


# trace: NFR-OM-01, NFR-OM-11, NFR-OM-18
class RequestContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.headers.get("X-Request-ID")
        if incoming and _REQUEST_ID_RE.fullmatch(incoming):
            request_id = incoming
        else:
            request_id = uuid.uuid4().hex
        request.request_id = request_id
        rid_token = request_id_var.set(request_id)
        uid_token = user_id_var.set(None)
        outcome_token = outcome_var.set(None)
        started = time.monotonic()
        try:
            response = self.get_response(request)
            response["X-Request-ID"] = request_id
            user_id = _resolved_user_id(request)
            status = response.status_code
            process = getattr(request, "mc_process", None)
            if process is not None:
                _log_process_end(request, process, status, user_id)
            log_event(
                ACCESS_LOGGER,
                "access",
                logging.WARNING if status >= 500 else logging.INFO,
                method=request.method,
                # query strings are never logged (NFR-SC-06)
                path=request.path,
                status=status,
                user_id=user_id,
                duration_ms=round((time.monotonic() - started) * 1000, 1),
            )
            return response
        finally:
            request_id_var.reset(rid_token)
            user_id_var.reset(uid_token)
            outcome_var.reset(outcome_token)

    def process_view(self, request, view_func, view_args, view_kwargs):
        """LOG-01 at the start of the process selected for the request.

        The process name is the URL name (path parameters and query
        strings are never logged: NFR-SC-06).  A Web API caller is
        identified first so that the entry carries the logged-in user.
        """
        match = request.resolver_match
        process = match.view_name if match is not None else None
        process = process or getattr(view_func, "__name__", "unknown")
        request.mc_process = process
        if request.path.startswith("/api/"):
            _identify_api_user(request)
        log_event(
            APP_LOGGER,
            "process_start",
            process=process,
            method=request.method,
            user_id=getattr(request, "mc_user_id", None),
        )
        return None


# trace: NFR-OM-11
def _identify_api_user(request) -> None:
    """Resolve the bearer token once; the API authentication reuses it.

    A failure here (e.g. the database is unreachable) is left to the
    view, which answers it through the common error handling (LOG-02).
    """
    from api.authentication import request_token

    try:
        request_token(request)
    except Exception:  # noqa: BLE001 - re-raised by the view's own check
        return


# trace: NFR-OM-11
def _log_process_end(request, process: str, status: int, user_id) -> None:
    """LOG-01 at the end of the process: the result and the error kind.
    """
    outcome = outcome_var.get()
    fields: dict = {"result": "success"}
    if outcome is not None:
        fields = {
            "result": "failure",
            "error_kind": outcome[0],
            "error_code": outcome[1],
        }
    elif status >= 500:
        fields = {"result": "failure", "error_kind": "system"}
    elif status >= 400:
        kind = _STATUS_KINDS.get(status, "request_error")
        fields = {"result": "failure", "error_kind": kind}
    log_event(
        APP_LOGGER,
        "process_end",
        logging.WARNING if status >= 500 else logging.INFO,
        process=process,
        method=request.method,
        status=status,
        user_id=user_id,
        **fields,
    )


# trace: NFR-OM-01
def _resolved_user_id(request):
    user_id = getattr(request, "mc_user_id", None)
    if user_id is not None:
        return user_id
    user = getattr(request, "user", None)
    if user is not None and getattr(user, "is_authenticated", False):
        return user.pk
    return None


# trace: NFR-SC-09
class SessionInactivityMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.session_expired = False
        if not request.path.startswith("/api/"):
            user = getattr(request, "user", None)
            if user is not None and user.is_authenticated:
                now_ts = clock.now_precise().timestamp()
                last = request.session.get(LAST_ACTIVITY_KEY)
                limit = settings.MC_SESSION_INACTIVITY_SECONDS
                if last is not None and now_ts - float(last) >= limit:
                    logout(request)
                    request.session_expired = True
                else:
                    request.session[LAST_ACTIVITY_KEY] = now_ts
                    request.mc_user_id = user.pk
                    user_id_var.set(user.pk)
        return self.get_response(request)


# trace: NFR-SC-21, NFR-EN-05
class SecurityHeadersMiddleware:
    """Content-Security-Policy on every response (NFR-SC-21, VUL-08).

    The policy (settings.MC_CONTENT_SECURITY_POLICY) allows scripts,
    styles and other resources from this site only, which also keeps
    the screens free of external CDNs (NFR-EN-05).
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        policy = settings.MC_CONTENT_SECURITY_POLICY
        if policy and "Content-Security-Policy" not in response:
            response["Content-Security-Policy"] = policy
        return response
