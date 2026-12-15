# trace: SCR-003, SCR-004, FR-001, FR-002, FR-003, NFR-SC-09, NFR-SC-19
"""Screens: SCR-003 会員登録, SCR-004 ログイン and the common logout operation (UI-20)."""

from django.contrib import messages
from django.contrib.auth import login, logout
from django.http import HttpResponseRedirect
from django.shortcuts import render
from django.views.decorators.http import require_http_methods, require_POST

from accounts import services
from core import codes, jsonlog
from core.errors import BusinessError, InvalidCredentials, ValidationFailed
from core.middleware import mark_screen_activity
from core.screens import (
    LOGIN_REQUIRED_MESSAGE,
    error_page,
    field_errors,
    pop_login_next,
    required_role_for,
    screen,
)


# trace: SCR-003, FR-001
@require_http_methods(["GET", "POST"])
@screen()
def signup(request):
    """SCR-003: registration does not log the user in; success moves to SCR-004 (MSG-02)."""
    context = {"form": {"email": "", "name": ""}, "errors": {}}
    if request.method == "POST":
        form = {"email": request.POST.get("email", ""), "name": request.POST.get("name", "")}
        context["form"] = form  # passwords are never kept (CMN-17)
        try:
            services.register_member(
                request.POST.get("email"),
                request.POST.get("password"),
                request.POST.get("password_confirmation"),
                request.POST.get("name"),
            )
        except ValidationFailed as error:
            jsonlog.app_log("screen_error", "validation", error_code=error.code)
            context["errors"] = field_errors(error)
        except BusinessError as error:
            jsonlog.app_log("screen_error", "business", error_code=error.code)
            context["page_error"] = "このメールアドレスは既に登録されています。"
        else:
            messages.success(request, "会員登録が完了しました。ログインしてください。")
            return HttpResponseRedirect("/login/")
    return render(request, "screens/signup.html", context)


# trace: SCR-004, FR-002, NFR-SC-19
@require_http_methods(["GET", "POST"])
@screen()
def login_view(request):
    """SCR-004: on success go back to the screen that required login, otherwise SCR-001 (buyer) / SCR-102 (admin)."""
    if request.method == "GET" and request.GET.get("from") == "header":
        pop_login_next(request)  # SCR-004-NT05: header link has no screen to return to
    context = {"form": {"email": ""}, "errors": {}}
    if request.method == "POST":
        context["form"] = {"email": request.POST.get("email", "")}
        try:
            user = services.authenticate_member(request.POST.get("email"), request.POST.get("password"))
        except ValidationFailed as error:
            jsonlog.app_log("screen_error", "validation", error_code=error.code)
            context["errors"] = field_errors(error)
        except InvalidCredentials as error:
            jsonlog.app_log("screen_error", "authentication_failure", error_code=error.code)
            context["page_error"] = "メールアドレスまたはパスワードが正しくありません。"
        else:
            next_path = pop_login_next(request)
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")  # new session id
            mark_screen_activity(request)
            services.record_screen_login(user)
            if next_path:
                needed = required_role_for(next_path)
                if needed is not None and needed != user.role:
                    return error_page(request, "forbidden")
                return HttpResponseRedirect(next_path)
            return HttpResponseRedirect("/backoffice/orders/" if user.role == codes.ROLE_ADMIN else "/")
    return render(request, "screens/login.html", context)


# trace: FR-003
@require_POST
@screen()
def logout_view(request):
    """UI-20 / FR-003: ends the screen login state and returns to SCR-001 as a visitor."""
    if not request.user.is_authenticated:
        messages.info(request, LOGIN_REQUIRED_MESSAGE)
        return HttpResponseRedirect("/login/")
    user = request.user
    services.record_screen_logout(user)
    logout(request)
    messages.success(request, "ログアウトしました。")
    return HttpResponseRedirect("/")
