# trace: NFR-SC-10, NFR-US-04
"""Application error types shared by the Web API and the screens (機能要
件10章 ERR-01〜ERR-08).

Business services raise these; the API turns them into the agreed error
JSON and the screens map them to on-screen messages / SCR-901. Messages
never contain internal details (NFR-SC-10).
"""
from __future__ import annotations

SYSTEM_ERROR_MESSAGE = (
    "システムエラーが発生しました。時間をおいて再実行し、解消しない場合はお問い合わせください。"
)


# trace: NFR-SC-10
class AppError(Exception):
    status = 500
    code = "INTERNAL_ERROR"
    kind = "system"
    default_message = SYSTEM_ERROR_MESSAGE

    def __init__(self, message: str | None = None, *, code: str | None = None,
                 details: list[dict] | None = None, context: dict | None = None):
        self.message = message or self.default_message
        if code:
            self.code = code
        self.details = list(details or [])
        self.context = dict(context or {})
        super().__init__(self.code)

    def as_dict(self) -> dict:
        return {"error": {"code": self.code, "message": self.message,
                          "details": self.details, "context": self.context}}


# trace: NFR-SC-10
class ValidationFailed(AppError):
    """ERR-01 入力エラー (400)."""

    status = 400
    code = "VALIDATION_ERROR"
    kind = "input"
    default_message = "入力内容に誤りがあります。"


# trace: NFR-SC-10
class AuthenticationRequired(AppError):
    """ERR-04 認証エラー (401)."""

    status = 401
    code = "AUTHENTICATION_REQUIRED"
    kind = "authentication"
    default_message = (
        "ログインが必要です。ログインしていないか、ログイン状態の有効期限が切れています。"
    )


# trace: NFR-SC-10
class InvalidCredentials(AppError):
    """ERR-05 認証失敗 (401)."""

    status = 401
    code = "INVALID_CREDENTIALS"
    kind = "authentication_failure"
    default_message = "メールアドレスまたはパスワードが正しくありません。"


# trace: NFR-SC-10
class PermissionDenied(AppError):
    """ERR-03 権限エラー (403)."""

    status = 403
    code = "PERMISSION_DENIED"
    kind = "permission"
    default_message = "この操作を行う権限がありません。"


# trace: NFR-SC-10
class NotFound(AppError):
    """ERR-06 対象なしエラー (404)."""

    status = 404
    code = "NOT_FOUND"
    kind = "not_found"
    default_message = "指定した対象が見つかりません。"


# trace: NFR-SC-10
class BusinessError(AppError):
    """ERR-02 業務エラー (409)."""

    status = 409
    code = "BUSINESS_ERROR"
    kind = "business"
    default_message = "業務ルールにより処理できません。"


# trace: NFR-SC-10
class PaymentServiceError(AppError):
    """ERR-07 外部連携エラー (502)."""

    status = 502
    code = "PAYMENT_SERVICE_ERROR"
    kind = "external"
    default_message = ("決済サービスとの連携に失敗したため、支払は完了していません。"
                       "注文は注文受付のままです。時間をおいて支払を再実行してください。")


# trace: NFR-SC-10
class SystemFailure(AppError):
    """ERR-08 システムエラー (500)."""

    status = 500
    code = "INTERNAL_ERROR"
    kind = "system"


# trace: NFR-US-04
class FieldErrors:
    """Collects every invalid field so that all of them are reported at
    once (CMN-16).
    """

    def __init__(self) -> None:
        self.items: list[dict] = []

    def add(self, field: str, reason: str) -> None:
        self.items.append({"field": field, "reason": reason})

    def has(self, field: str) -> bool:
        return any(item["field"] == field for item in self.items)

    def __bool__(self) -> bool:
        return bool(self.items)

    def raise_if_any(self, message: str | None = None) -> None:
        if self.items:
            raise ValidationFailed(message, details=self.items)
