# trace: NFR-OM-01, NFR-OM-18, NFR-SC-09, NFR-SC-10
"""Request-level middleware.

RequestContextMiddleware: assigns the request identifier (X-Request-ID), writes the access log (LOG-03) and the
response header, and turns unexpected exceptions into a system error without internal details (NFR-SC-10).

ScreenInactivityMiddleware: ends a screen login state after 30 minutes without screen requests (NFR-SC-09,
CMN-10) using the system clock, so the boundary can be verified with a fixed clock (NFR-OM-06).
"""

import time

from django.contrib.auth import logout

from core import clock, jsonlog, request_context

SCREEN_IDLE_LIMIT_SECONDS = 30 * 60
_LAST_ACTIVITY_KEY = "mc_last_activity"


# trace: NFR-OM-01, NFR-OM-18, NFR-SC-10
class RequestContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        started = time.monotonic()
        request_id = request_context.resolve_request_id(
            request.headers.get("X-Request-ID"),
            (request.headers.get("Authorization", ""), request.headers.get("Cookie", "")),
        )
        request.request_id = request_id
        request_context.set_request(request_id)
        status = 500
        try:
            response = self.get_response(request)
            status = response.status_code
            response["X-Request-ID"] = request_id
            return response
        finally:
            user = getattr(request, "user", None)
            user_id = user.pk if user is not None and getattr(user, "is_authenticated", False) else None
            duration_ms = int((time.monotonic() - started) * 1000)
            jsonlog.access_log(request.method, request.path, status, duration_ms, user_id)
            request_context.clear()


# trace: NFR-SC-09
class ScreenInactivityMiddleware:
    """Screen (non-API) login state expires after 30 minutes of inactivity (CMN-10)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.path.startswith("/api/") and getattr(request, "user", None) is not None:
            if request.user.is_authenticated:
                now_epoch = int(clock.now_seconds().timestamp())
                last = request.session.get(_LAST_ACTIVITY_KEY)
                if last is not None and now_epoch - int(last) >= SCREEN_IDLE_LIMIT_SECONDS:
                    logout(request)
                    request.session_expired = True
                else:
                    request.session[_LAST_ACTIVITY_KEY] = now_epoch
                    request_context.set_user(request.user.pk)
        return self.get_response(request)


# trace: NFR-SC-09
def mark_screen_activity(request) -> None:
    """Called right after a screen login so the inactivity window starts at login time."""
    request.session[_LAST_ACTIVITY_KEY] = int(clock.now_seconds().timestamp())
