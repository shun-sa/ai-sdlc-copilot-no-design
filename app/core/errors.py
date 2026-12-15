# trace: NFR-SC-10
"""Application error types shared by Web API and screens.

Each error maps to an error kind of the functional requirements (ERR-01 .. ERR-08) and to the HTTP status of the
received project constraints (400/401/403/404/409/500/502). Messages are Japanese, user oriented, and never
contain internal details (stack traces, SQL, file paths) (NFR-SC-10).
"""

from dataclasses import dataclass, field

MSG_VALIDATION = "入力内容に誤りがあります。"
MSG_AUTH_REQUIRED = "ログインが必要です。"
MSG_INVALID_CREDENTIALS = "メールアドレスまたはパスワードが正しくありません。"
MSG_PERMISSION = "この操作を行う権限がありません。"
MSG_SYSTEM = "システムエラーが発生しました。時間をおいて再度操作し、解消しない場合はお問い合わせください。"
MSG_NOT_FOUND = "指定した対象が見つかりません。"


@dataclass(eq=False)
class AppError(Exception):
    code: str
    message: str
    http_status: int
    details: list = field(default_factory=list)
    context: dict = field(default_factory=dict)
    kind: str = "business"

    def __str__(self) -> str:  # never include values
        return self.code

    def as_payload(self) -> dict:
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "details": list(self.details),
                "context": dict(self.context),
            }
        }


class ValidationFailed(AppError):
    """ERR-01 入力エラー (400). details: [{"field": name, "reason": text}, ...] for every failing item."""

    def __init__(self, details: list):
        super().__init__("VALIDATION_ERROR", MSG_VALIDATION, 400, details=details, kind="validation")


class AuthenticationRequired(AppError):
    """ERR-04 認証エラー (401)."""

    def __init__(self):
        super().__init__("AUTHENTICATION_REQUIRED", MSG_AUTH_REQUIRED, 401, kind="authentication")


class InvalidCredentials(AppError):
    """ERR-05 認証失敗 (401)."""

    def __init__(self):
        super().__init__("INVALID_CREDENTIALS", MSG_INVALID_CREDENTIALS, 401, kind="authentication_failure")


class PermissionDenied(AppError):
    """ERR-03 権限エラー (403)."""

    def __init__(self):
        super().__init__("PERMISSION_DENIED", MSG_PERMISSION, 403, kind="permission")


class NotFound(AppError):
    """ERR-06 対象なしエラー (404). The message never distinguishes absent / unpublished / other buyer's data."""

    def __init__(self, message: str = MSG_NOT_FOUND):
        super().__init__("NOT_FOUND", message, 404, kind="not_found")


class BusinessError(AppError):
    """ERR-02 業務エラー (409)."""

    def __init__(self, code: str, message: str, context: dict | None = None):
        super().__init__(code, message, 409, context=context or {}, kind="business")


class PaymentServiceError(AppError):
    """ERR-07 外部連携エラー (502)."""

    def __init__(self):
        super().__init__(
            "PAYMENT_SERVICE_ERROR",
            "決済サービスとの連携に失敗したため、支払は完了していません。注文は注文受付のままです。"
            "時間をおいて支払を再実行してください。",
            502,
            kind="external",
        )


class SystemFailure(AppError):
    """ERR-08 システムエラー (500)."""

    def __init__(self):
        super().__init__("SYSTEM_ERROR", MSG_SYSTEM, 500, kind="system")


def detail(field_name: str, reason: str) -> dict:
    return {"field": field_name, "reason": reason}
