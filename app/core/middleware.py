# trace: NFR-OM-01, NFR-OM-18, NFR-SC-06, NFR-PF-01
"""Request correlation, application logging and access logging middleware.

``X-Request-ID`` is taken from the request when present and generated
otherwise; it is returned in the response and written to every log line
(Project AI Steering 6/7.2), which is what ties LOG-01, LOG-02, LOG-03 and
LOG-06 of one request together (NFR-OM-18). The logged path never contains
the query string because search conditions may contain an e-mail address
(NFR-SC-06).
"""

import logging
import time
import uuid

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404

from core import errors
from core.errors import AppError
from core.logging import error_code_var, request_id_var

logger = logging.getLogger("minicommerce.access")
app_logger = logging.getLogger("minicommerce.app")

REQUEST_ID_HEADER = "X-Request-ID"

# 処理名 (LOG-01) が存在しない場合の値。URL を解決できなかった要求には
# 処理が存在しないため、経路名を創作せずこの値を記録する。要求先そのもの
# （検索条件を含みうる）は処理名に入れない（NFR-SC-06）。
UNRESOLVED_OPERATION = "(unresolved)"


# trace: NFR-OM-01, NFR-OM-18, NFR-SC-06
def current_user_id(request):
    """Primary key of the signed-in user, or ``None`` for a visitor."""
    user = getattr(request, "user", None)
    if getattr(user, "is_authenticated", False):
        return getattr(user, "pk", None)
    return None


# trace: NFR-OM-01, NFR-OM-18, NFR-SC-06, NFR-PF-01
class RequestLogMiddleware:
    """Write the LOG-01 application events and the LOG-03 access event."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.headers.get(REQUEST_ID_HEADER, "").strip()
        request_id = incoming[:64] if incoming else uuid.uuid4().hex
        token = request_id_var.set(request_id)
        code_token = error_code_var.set("")
        request.request_id = request_id
        started = time.monotonic()
        try:
            response = self.get_response(request)
            duration_ms = int((time.monotonic() - started) * 1000)
            self._log_end(request, response, duration_ms)
            self._log_access(request, response, duration_ms)
        finally:
            request_id_var.reset(token)
            error_code_var.reset(code_token)
        response[REQUEST_ID_HEADER] = request_id
        return response

    def process_view(self, request, view_func, view_args, view_kwargs):
        """LOG-01 処理の開始時."""
        operation = self._operation(request, view_func)
        request.log_operation = operation
        app_logger.info(
            "operation",
            extra={
                "log": "LOG-01",
                "event": "start",
                "operation": operation,
                "user_id": current_user_id(request),
            },
        )
        return None

    def process_exception(self, request, exception):
        """LOG-02 システムエラー・外部連携エラー・DB接続断の発生時（画面層）.

        Input, business, authentication, permission and not-found errors are
        handled inside the view and belong to LOG-01, so they are not system
        errors. Only the exception type and the code locations are written;
        the message text may quote entered or stored values (NFR-SC-06).
        """
        if isinstance(exception, (AppError, Http404, DjangoPermissionDenied)):
            return None
        app_logger.error(
            "unhandled error",
            exc_info=exception,
            extra={
                "log": "LOG-02",
                "event": "system_error",
                "error_code": errors.INTERNAL_SERVER_ERROR,
                "error_type": f"{type(exception).__module__}.{type(exception).__qualname__}",
                "operation": getattr(request, "log_operation", ""),
                "user_id": current_user_id(request),
            },
        )
        return None

    @staticmethod
    def _operation(request, view_func=None):
        """処理名. URL name of the resolved view; never a query string."""
        match = getattr(request, "resolver_match", None)
        if match is not None and match.view_name:
            return match.view_name
        if view_func is not None:
            return f"{view_func.__module__}.{getattr(view_func, '__qualname__', '')}"
        return ""

    def _log_end(self, request, response, duration_ms):
        """LOG-01 処理の終了時、および業務・入力・認証・権限・対象なしエラーの応答時.

        結果は応答状態だけでは決まらない。画面層は入力エラー・業務エラーを
        PRG（303/302）で応答するため、要求の処理中に AppError が発生していれば
        （``error_code_var`` が設定されていれば）成功ではない。応答結果を実態の
        とおり記録しないと障害調査に使えない（NFR-OM-01、NFR-OM-18）。
        """
        # URL を解決できなかった要求は process_view を通らないが、対象なし
        # エラーの応答も LOG-01 の出力契機であるため終了の記録は行う（6.3）。
        operation = (
            getattr(request, "log_operation", "")
            or self._operation(request)
            or UNRESOLVED_OPERATION
        )
        status = response.status_code
        error_code = error_code_var.get("")
        failed = status >= 400 or bool(error_code)
        extra = {
            "log": "LOG-01",
            "event": "end",
            "operation": operation,
            "result": "error" if failed else "success",
            "status": status,
            "user_id": current_user_id(request),
            "duration_ms": duration_ms,
        }
        if error_code:
            # 業務エラー時はエラーの種類を記録する (LOG-01).
            extra["error_code"] = error_code
        # 要求そのものに起因する応答（400番台、および画面層が転送で返す
        # 入力・業務エラー）は警告、5xx は LOG-02 側で記録済みのため、
        # ここでは処理の終了として情報で残す。
        if failed and status < 500:
            app_logger.warning("operation", extra=extra)
        else:
            app_logger.info("operation", extra=extra)

    def _log_access(self, request, response, duration_ms):
        """LOG-03 アクセスログ."""
        logger.info(
            "request",
            extra={
                "log": "LOG-03",
                "request_id": getattr(request, "request_id", ""),
                "method": request.method,
                "path": request.path,
                "status": response.status_code,
                "user_id": current_user_id(request),
                "duration_ms": duration_ms,
            },
        )
