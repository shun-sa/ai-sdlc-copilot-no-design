# trace: SCR-901, SCR-004, NFR-SC-03, NFR-SC-05, NFR-SC-09, NFR-SC-10, SCR-001, FR-020
"""Screen helpers shared by all screens.

- Login / permission checks on every screen request regardless of what is displayed (NFR-SC-03, UI-17, UI-18).
- SCR-901 error screen for not-found / no-permission / system errors without internal details (NFR-SC-10).
- Return-to-screen after login (UI-16, UI-17) and the CSRF failure screen (NFR-SC-05).
"""

import functools
import logging
from urllib.parse import quote

from django.contrib import messages
from django.http import HttpResponseRedirect, JsonResponse
from django.shortcuts import render
from django.utils.http import url_has_allowed_host_and_scheme

from core import codes, jsonlog
from core.context_processors import CartCountUnavailable
from core.errors import (
    AppError,
    AuthenticationRequired,
    NotFound,
    PermissionDenied,
    SystemFailure,
    ValidationFailed,
    detail,
)

LOGIN_REQUIRED_MESSAGE = "ログインが必要です。ログインしていないか、30分間操作がなかったためログインが切れています。"
LOGIN_NEXT_KEY = "mc_login_next"

ERROR_KINDS = {
    "not_found": (
        404,
        "お探しのページ・データが見つかりません",
        "指定されたページまたはデータは存在しないか、表示できません。一覧から選び直してください。",
    ),
    "forbidden": (403, "この画面・操作を利用する権限がありません", "権限のある利用者でログインしてください。"),
    "system": (
        500,
        "システムエラーが発生しました",
        "時間をおいて再度操作してください。解消しない場合は当社までお問い合わせください。",
    ),
}


# trace: SCR-901, NFR-SC-10, FR-020
def error_page(request, kind: str):
    """Render SCR-901. If the buyer header's cart quantity fails while rendering (E-020-03), SCR-901 (system
    error) is rendered instead; the header does not read the cart again in this request, so this cannot loop."""
    try:
        return _render_error(request, kind)
    except CartCountUnavailable:
        return _render_error(request, "system")

# trace: SCR-901
def _render_error(request, kind: str):
    status, heading, message = ERROR_KINDS[kind]
    return render(
        request, "screens/error.html", {"error_heading": heading, "error_message": message}, status=status
    )


# trace: SCR-004, NFR-SC-09
def required_role_for(path: str) -> str | None:
    """Role needed to show a screen path after login (used for the return-to-screen decision, UI-17)."""
    if path.startswith("/backoffice/"):
        return codes.ROLE_ADMIN
    if path.startswith(("/cart", "/checkout", "/orders")):
        return codes.ROLE_BUYER
    return None


# trace: SCR-004, NFR-SC-09
def login_redirect(request, next_path: str | None = None):
    """UI-16 / UI-17 / CMN-10: go to SCR-004 with the login-required message and remember the screen to return to.

    The remembered target is always a screen that can be displayed with GET (UI-16: after re-login the update
    operation is not executed and that screen is shown). Update operations that only accept POST therefore pass
    the screen they belong to as ``next_path`` (e.g. SCR-005 for cart operations, SCR-010 / SCR-103 for order
    operations); a POST to a screen that itself accepts GET (SCR-003, SCR-006, SCR-008) returns to that screen.
    """
    if next_path is not None:
        target = next_path
    elif request.method == "GET":
        target = request.get_full_path()
    else:
        target = request.path
    if url_has_allowed_host_and_scheme(target, allowed_hosts=None) and target.startswith("/"):
        request.session[LOGIN_NEXT_KEY] = target
    messages.info(request, LOGIN_REQUIRED_MESSAGE)
    return HttpResponseRedirect("/login/")


# trace: SCR-004, NFR-SC-09
def screen_path(template: str):
    """Build a ``next_path`` callable for @screen: the GET screen an update operation belongs to (UI-16).

    ``template`` uses the view keyword arguments, e.g. "/orders/{order_id}/". Values are percent-encoded so the
    remembered path always stays a same-site path.
    """

    def build(request, *args, **kwargs):
        return template.format(**{key: quote(str(value), safe="") for key, value in kwargs.items()})

    return build


# trace: SCR-004
def pop_login_next(request) -> str | None:
    return request.session.pop(LOGIN_NEXT_KEY, None)


# trace: NFR-SC-03, SCR-901
def screen(role: str | None = None, next_path=None):
    """Decorator for screen views: checks login and role first (CMN-14 order) and maps errors to SCR-901."""

    def decorator(view):
        @functools.wraps(view)
        def wrapper(request, *args, **kwargs):
            target = next_path(request, *args, **kwargs) if callable(next_path) else None
            if role is not None:
                user = request.user
                if not user.is_authenticated:
                    return login_redirect(request, target)
                if user.role != role:
                    jsonlog.app_log("screen_error", "permission", error_code="PERMISSION_DENIED")
                    return error_page(request, "forbidden")
            try:
                return view(request, *args, **kwargs)
            except AuthenticationRequired:
                return login_redirect(request, target)
            except PermissionDenied:
                jsonlog.app_log("screen_error", "permission", error_code="PERMISSION_DENIED")
                return error_page(request, "forbidden")
            except NotFound:
                jsonlog.app_log("screen_error", "not_found", error_code="NOT_FOUND")
                return error_page(request, "not_found")
            except SystemFailure:
                return error_page(request, "system")
            except AppError as error:
                jsonlog.app_log("screen_error", error.kind, level=logging.INFO, error_code=error.code)
                if error.kind == "external":
                    jsonlog.error_log("payment_service_error")
                return error_page(request, "system")
            except Exception as exc:  # noqa: BLE001 - ERR-08: no internal details on screens
                jsonlog.error_log("system_error", exc)
                return error_page(request, "system")

        return wrapper

    return decorator


# trace: NFR-SC-05, SCR-901
def csrf_failure(request, reason=""):
    """Requests without a valid CSRF token (e.g. sent from another site) are rejected (NFR-SC-05)."""
    jsonlog.app_log("screen_error", "csrf_rejected", error_code="CSRF_FAILED")
    if request.path.startswith("/api/"):
        return JsonResponse(PermissionDenied().as_payload(), status=403)
    return error_page(request, "forbidden")


# trace: SCR-901, NFR-SC-10
def handler404(request, exception=None):
    if request.path.startswith("/api/"):
        return JsonResponse(NotFound().as_payload(), status=404)
    return error_page(request, "not_found")


# trace: SCR-901, NFR-SC-10
def handler500(request):
    if request.path.startswith("/api/"):
        return JsonResponse(SystemFailure().as_payload(), status=500)
    return error_page(request, "system")


# trace: NFR-SC-10
def handler400(request, exception=None):
    """Malformed requests rejected by Django itself are reported as ERR-01 (400 VALIDATION_ERROR, received
    HTTP Status Mapping); no code outside the received error representation is returned."""
    if request.path.startswith("/api/"):
        error = ValidationFailed([detail("request", "要求の形式に誤りがあります。")])
        jsonlog.app_log("api_error", error.kind, level=logging.INFO, error_code=error.code)
        return JsonResponse(error.as_payload(), status=400)
    return error_page(request, "not_found")


# trace: NFR-SC-10
def handler403(request, exception=None):
    if request.path.startswith("/api/"):
        return JsonResponse(PermissionDenied().as_payload(), status=403)
    return error_page(request, "forbidden")


# trace: SCR-001
def field_errors(error) -> dict:
    """Map ValidationFailed details to {field: [reasons]} for templates (UI-29)."""
    result: dict = {}
    for item in getattr(error, "details", []) or []:
        result.setdefault(item["field"], []).append(item["reason"])
    return result
