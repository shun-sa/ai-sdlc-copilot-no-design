# trace: SCR-001, SCR-003, SCR-004, SCR-005, SCR-006, SCR-009, SCR-101
# trace: SCR-102, SCR-103, SCR-901, NFR-SC-03, NFR-SC-10, NFR-US-10
# trace: NFR-OM-11, NFR-US-04
"""Shared screen helpers.

Login redirection with a safe return path (UI-16 / UI-17), SCR-901
rendering (UI-18) and one-time form tokens (UI-15).
"""
from __future__ import annotations

import functools
import logging
from urllib.parse import urlencode

from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme

from core import formguard
from core.errors import AppError, AuthenticationRequired, NotFound, PermissionDenied
from core.logging import APP_LOGGER, log_event, log_system_error, note_outcome

LOGIN_REQUIRED_MESSAGE = (
    "ログインが必要です。ログインしていないか、30分間操作がなかったためログインが切れています。"
)
INPUT_ERROR_SUMMARY = "検索条件に誤りがあります。条件を指定し直してください。"
ERROR_KINDS = {
    "not_found": (
        404,
        "お探しのページ・データが見つかりません",
        "指定されたページまたはデータは存在しないか、表示できません。一覧から選び直してください。",
    ),
    "forbidden": (
        403,
        "この画面・操作を利用する権限がありません",
        "権限のある利用者でログインしてください。",
    ),
    "system": (
        500,
        "システムエラーが発生しました",
        "時間をおいて再度操作してください。解消しない場合は当社までお問い合わせください。",
    ),
}


# trace: SCR-004, NFR-SC-03
def safe_next(request, value) -> str | None:
    """Return path limited to this site's screens (no external / API
    redirects).
    """
    if not value or not isinstance(value, str):
        return None
    if (
        not value.startswith("/")
        or value.startswith("//")
        or value.startswith("/\\")
        or value.startswith("/api/")
    ):
        return None
    if not url_has_allowed_host_and_scheme(
        value, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return None
    return value


# trace: SCR-004
def login_redirect(request, next_path: str | None = None):
    messages.warning(request, LOGIN_REQUIRED_MESSAGE)
    target = safe_next(request, next_path)
    url = reverse("web:login")
    if target:
        url += "?" + urlencode({"next": target})
    return redirect(url)


# trace: SCR-901
def render_error(request, kind: str):
    status, title, message = ERROR_KINDS[kind]
    return render(
        request, "web/error.html", {"error_title": title, "error_message": message}, status=status
    )


# trace: SCR-901, NFR-SC-10, NFR-OM-11
def log_rejection(error: AppError) -> None:
    """LOG-01: the kind / code of an error answered on a screen.

    No values are logged (NFR-SC-06).
    """
    note_outcome(error.kind, error.code)
    log_event(
        APP_LOGGER,
        "request_rejected",
        logging.INFO,
        error_kind=error.kind,
        error_code=error.code,
        channel="screen",
    )


# trace: SCR-901, NFR-SC-10, NFR-OM-11
def screen(view):
    """Map authentication / permission / not-found / unexpected errors
    to UI-16〜UI-18.
    """

    @functools.wraps(view)
    def wrapper(request, *args, **kwargs):
        try:
            return view(request, *args, **kwargs)
        except AuthenticationRequired as error:
            log_rejection(error)
            if request.method == "GET":
                return login_redirect(request, request.get_full_path())
            return login_redirect(request, request.POST.get("return_to"))
        except PermissionDenied as error:
            log_rejection(error)
            return render_error(request, "forbidden")
        except NotFound as error:
            log_rejection(error)
            return render_error(request, "not_found")
        except AppError as error:
            if error.status >= 500:
                log_system_error(error)
                note_outcome(error.kind, error.code)
                return render_error(request, "system")
            raise
        # SCR-901 system error without internal details
        except Exception as exc:  # noqa: BLE001
            log_system_error(exc)
            note_outcome("system", "INTERNAL_ERROR")
            return render_error(request, "system")

    return wrapper


# trace: NFR-US-10
def first_submission(request) -> bool:
    """False when the same rendered form was already submitted (UI-15).
    """
    return formguard.consume(request.POST.get(formguard.FIELD_NAME))


# trace: SCR-001, SCR-009, SCR-101, SCR-102
def page_links(meta: dict, query: dict) -> dict | None:
    """UI-13 pagination: previous / next, pages within 2 of the current
    one, first and last.
    """
    total = meta["total_pages"]
    if total <= 1:
        return None
    page = meta["page"]

    def link(number):
        params = {k: v for k, v in query.items() if v not in (None, "", [])}
        params["page"] = number
        return "?" + urlencode(params, doseq=True)

    numbers = [n for n in range(max(1, page - 2), min(total, page + 2) + 1)]
    return {
        "page": page,
        "total": total,
        "first": link(1),
        "last": link(total),
        "prev": link(page - 1) if 1 < page <= total else None,
        "next": link(page + 1) if page < total else None,
        "numbers": [{"number": n, "url": link(n), "current": n == page} for n in numbers],
    }


# trace: SCR-001, SCR-009, SCR-101, SCR-102
def range_text(meta: dict, shown: int) -> str | None:
    if not shown:
        return None
    start = (meta["page"] - 1) * meta["page_size"] + 1
    return f"全{meta['total_count']}件（{start}〜{start + shown - 1}件目を表示）"


# trace: NFR-US-04, SCR-003, SCR-004, SCR-006, SCR-101
def field_errors(details: list[dict]) -> dict:
    result: dict[str, list[str]] = {}
    for item in details:
        result.setdefault(item["field"], []).append(item["reason"])
    return result
