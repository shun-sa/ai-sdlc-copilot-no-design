# trace: FR-001, FR-002, FR-003, SCR-003, SCR-004, NFR-US-04, NFR-SC-12
# trace: NFR-SC-18, NFR-SC-09, NFR-US-05
"""SCR-003 会員登録, SCR-004 ログイン and the common 「ログアウト」
operation (UI-20), and the explicit extension of the screen login state
offered by the warning before the inactivity limit (NFR-US-05).
"""
from __future__ import annotations

from django.contrib import messages
from django.contrib.auth import login as auth_login
from django.contrib.auth import logout as auth_logout
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from accounts import services as account_services
from accounts.access import require_login
from core import clock
from core.errors import AuthenticationRequired, BusinessError, InvalidCredentials, ValidationFailed
from core.middleware import LAST_ACTIVITY_KEY
from web.views.base import (
    field_errors,
    first_submission,
    log_rejection,
    login_redirect,
    safe_next,
    screen,
)


# trace: FR-001, SCR-003, NFR-US-04
@require_http_methods(["GET", "POST"])
@screen
def signup(request):
    context = {"form": {"email": "", "name": ""}, "errors": {}, "error_message": None}
    if request.method == "GET":
        return render(request, "web/signup.html", context)
    if not first_submission(request):
        return redirect("web:signup")
    data = {
        key: request.POST.get(key, "")
        for key in ("email", "password", "password_confirmation", "name")
    }
    context["form"] = {"email": data["email"], "name": data["name"]}
    try:
        account_services.register_member(data)
    except ValidationFailed as error:
        log_rejection(error)
        context["errors"] = field_errors(error.details)
        return render(request, "web/signup.html", context)
    except BusinessError as error:
        log_rejection(error)
        context["error_message"] = error.message
        return render(request, "web/signup.html", context)
    messages.success(request, "会員登録が完了しました。ログインしてください。")
    return redirect("web:login")


# trace: FR-002, SCR-004
def _default_destination(user) -> str:
    return reverse("web:admin-orders") if user.is_admin else reverse("web:product-list")


# trace: FR-002, SCR-004, NFR-US-04, NFR-SC-12, NFR-SC-18
@require_http_methods(["GET", "POST"])
@screen
def login(request):
    next_path = safe_next(
        request, request.POST.get("next") if request.method == "POST" else request.GET.get("next")
    )
    context = {"email": "", "next": next_path or "", "errors": {}, "error_message": None}
    if request.method == "GET":
        return render(request, "web/login.html", context)
    if not first_submission(request):
        return redirect(reverse("web:login"))
    context["email"] = request.POST.get("email", "")
    try:
        user = account_services.verify_credentials(
            request.POST.get("email", ""), request.POST.get("password", "")
        )
    except ValidationFailed as error:
        log_rejection(error)
        context["errors"] = field_errors(error.details)
        return render(request, "web/login.html", context)
    except InvalidCredentials as error:
        log_rejection(error)
        context["error_message"] = error.message
        return render(request, "web/login.html", context)
    with transaction.atomic():
        account_services.record_screen_login(user)
        auth_login(request, user)  # new session key: protects against session fixation (NFR-SC-19)
    request.session[LAST_ACTIVITY_KEY] = clock.now_precise().timestamp()
    return redirect(next_path or _default_destination(user))


# trace: FR-003, NFR-SC-18
@require_POST
@screen
def logout(request):
    if not request.user.is_authenticated:
        return login_redirect(request, None)
    with transaction.atomic():
        account_services.record_screen_logout(request.user.pk)
    auth_logout(request)  # ends only this login state (CMN-12)
    messages.success(request, "ログアウトしました。")
    return redirect("web:product-list")


# trace: NFR-US-05, NFR-SC-09
@require_POST
@screen
def extend_session(request):
    """「ログインを延長する」 on the warning before the time limit.

    Accepting this screen request is itself the operation that restarts
    the 30 minutes (SessionInactivityMiddleware, CMN-10); nothing else
    is changed.  It is sent only when the user presses the button (no
    automatic extension) and needs the CSRF token of the form.  A login
    state that has already ended is not revived: the script's request
    gets 401 and then submits the form itself, which goes to SCR-004
    with the message and returns to the screen after login (CMN-10).
    The header X-MC-Session-Extend marks that request of app.js.
    """
    if not request.user.is_authenticated and request.headers.get("X-MC-Session-Extend"):
        log_rejection(AuthenticationRequired())
        return HttpResponse(status=401)
    require_login(request.user)
    return HttpResponse(status=204)
