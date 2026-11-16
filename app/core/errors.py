# trace: FR-001, FR-002, FR-021, FR-024, FR-030, FR-031, FR-043, FR-060, NFR-SC-10
"""Error codes and the single error type raised by the business logic.

Every error-code string used anywhere in MiniCommerce is defined here so that
the code list can be realigned in one place if an API contract document is
supplied later. Business logic raises :class:`AppError`; the API layer
(``api/exception_handler.py``) and the screen layer (``web/views.py``) turn it
into an HTTP response.

HTTP status mapping (Project AI Steering 6, functional requirements ERR-01..ERR-08):
400 ERR-01 / 401 ERR-04, ERR-05 / 403 ERR-03 / 404 ERR-06 / 409 ERR-02 /
500 ERR-08 / 502 ERR-07. Internal details (stack traces, SQL) are never
exposed to the user (NFR-SC-10).
"""

from typing import Any

from core.logging import error_code_var

# --- ERR-01 input error ---
VALIDATION_ERROR = "VALIDATION_ERROR"

# --- ERR-04 authentication error / ERR-05 authentication failure ---
AUTHENTICATION_REQUIRED = "AUTHENTICATION_REQUIRED"
INVALID_CREDENTIALS = "INVALID_CREDENTIALS"

# --- ERR-03 permission error ---
PERMISSION_DENIED = "PERMISSION_DENIED"

# --- ERR-06 target not found ---
NOT_FOUND = "NOT_FOUND"

# --- ERR-02 business errors ---
EMAIL_ALREADY_REGISTERED = "EMAIL_ALREADY_REGISTERED"
QUANTITY_LIMIT_EXCEEDED = "QUANTITY_LIMIT_EXCEEDED"
OUT_OF_STOCK = "OUT_OF_STOCK"
PRODUCT_UNAVAILABLE = "PRODUCT_UNAVAILABLE"
CART_EMPTY = "CART_EMPTY"
COUPON_ALREADY_APPLIED = "COUPON_ALREADY_APPLIED"
COUPON_NOT_FOUND = "COUPON_NOT_FOUND"
COUPON_NOT_STARTED = "COUPON_NOT_STARTED"
COUPON_EXPIRED = "COUPON_EXPIRED"
COUPON_MIN_PURCHASE_NOT_MET = "COUPON_MIN_PURCHASE_NOT_MET"
ORDER_STATE_INVALID = "ORDER_STATE_INVALID"
PAYMENT_DECLINED = "PAYMENT_DECLINED"

# --- ERR-07 external interface error ---
PAYMENT_SERVICE_ERROR = "PAYMENT_SERVICE_ERROR"

# --- ERR-08 system error ---
INTERNAL_SERVER_ERROR = "INTERNAL_SERVER_ERROR"

HTTP_STATUS_BY_CODE: dict[str, int] = {
    VALIDATION_ERROR: 400,
    AUTHENTICATION_REQUIRED: 401,
    INVALID_CREDENTIALS: 401,
    PERMISSION_DENIED: 403,
    NOT_FOUND: 404,
    EMAIL_ALREADY_REGISTERED: 409,
    QUANTITY_LIMIT_EXCEEDED: 409,
    OUT_OF_STOCK: 409,
    PRODUCT_UNAVAILABLE: 409,
    CART_EMPTY: 409,
    COUPON_ALREADY_APPLIED: 409,
    COUPON_NOT_FOUND: 409,
    COUPON_NOT_STARTED: 409,
    COUPON_EXPIRED: 409,
    COUPON_MIN_PURCHASE_NOT_MET: 409,
    ORDER_STATE_INVALID: 409,
    PAYMENT_DECLINED: 409,
    PAYMENT_SERVICE_ERROR: 502,
    INTERNAL_SERVER_ERROR: 500,
}

DEFAULT_MESSAGES: dict[str, str] = {
    VALIDATION_ERROR: "入力内容に誤りがあります。項目ごとの理由を確認して修正してください。",
    AUTHENTICATION_REQUIRED: "ログインが必要です。ログインしていないか、ログイン状態が終了しています。",
    INVALID_CREDENTIALS: "メールアドレスまたはパスワードが誤っています。",
    PERMISSION_DENIED: "この操作を行う権限がありません。",
    NOT_FOUND: "指定した対象が見つかりません。",
    EMAIL_ALREADY_REGISTERED: "入力したメールアドレスは登録済みです。",
    QUANTITY_LIMIT_EXCEEDED: "同一の在庫単位の数量の上限を超えています。",
    OUT_OF_STOCK: "在庫が不足しています。",
    PRODUCT_UNAVAILABLE: "現在販売していない商品が含まれているため、注文を確定できません。",
    CART_EMPTY: "カートに商品がありません。",
    COUPON_ALREADY_APPLIED: "クーポンは1枚まで適用できます。別のクーポンを適用するには、適用中のクーポンを解除してください。",
    COUPON_NOT_FOUND: "入力したクーポンコードのクーポンが見つかりません。",
    COUPON_NOT_STARTED: "クーポンの有効期間前です。",
    COUPON_EXPIRED: "クーポンの有効期間が終了しています。",
    COUPON_MIN_PURCHASE_NOT_MET: "カートの小計がクーポンの最低購入金額に達していません。",
    ORDER_STATE_INVALID: "現在の注文状態ではこの操作を行えません。",
    PAYMENT_DECLINED: "決済が否認されたため支払が完了していません。注文は注文受付のままのため、再度支払えます。",
    PAYMENT_SERVICE_ERROR: (
        "決済サービスとの連携に失敗したため支払が完了していません。"
        "注文は注文受付のままのため、時間をおいて支払を再実行してください。"
    ),
    INTERNAL_SERVER_ERROR: "システムエラーが発生しました。時間をおいて再実行し、解消しない場合はお問い合わせください。",
}


# trace: FR-001, FR-002, FR-021, FR-024, FR-030, FR-031, FR-043, FR-060, NFR-SC-10
class AppError(Exception):
    """Business/validation error raised by the service layer.

    ``details`` carries per-field input errors (ERR-01, listed for every invalid
    field), ``context`` carries machine readable values of a business error
    (ERR-02) such as the current order status or the short stock quantities.
    """

    def __init__(
        self,
        code: str,
        message: str | None = None,
        details: list[dict[str, str]] | None = None,
        context: dict[str, Any] | None = None,
    ) -> None:
        if code not in HTTP_STATUS_BY_CODE:
            raise ValueError(f"unknown error code: {code}")
        self.code = code
        self.message = message or DEFAULT_MESSAGES[code]
        self.details = details or []
        self.context = context or {}
        # LOG-01 records エラーの種類 for the response; only the code is kept,
        # never the message or the entered values (NFR-SC-06).
        error_code_var.set(code)
        super().__init__(self.message)

    @property
    def http_status(self) -> int:
        return HTTP_STATUS_BY_CODE[self.code]

    def to_payload(self) -> dict[str, Any]:
        """Response body fixed by Project AI Steering 6."""
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "details": self.details,
                "context": self.context,
            }
        }

    def field_reasons(self) -> dict[str, list[str]]:
        """Input errors grouped by field, used by the screens (UI-29)."""
        grouped: dict[str, list[str]] = {}
        for item in self.details:
            grouped.setdefault(item.get("field", ""), []).append(item.get("reason", ""))
        return grouped

    @staticmethod
    def field(field: str, reason: str) -> dict[str, str]:
        return {"field": field, "reason": reason}

    @classmethod
    def validation(cls, details: list[dict[str, str]]) -> "AppError":
        return cls(VALIDATION_ERROR, details=details)

    @classmethod
    def authentication_required(cls, message: str | None = None) -> "AppError":
        return cls(AUTHENTICATION_REQUIRED, message=message)

    @classmethod
    def permission_denied(cls) -> "AppError":
        return cls(PERMISSION_DENIED)

    @classmethod
    def not_found(cls, message: str | None = None) -> "AppError":
        return cls(NOT_FOUND, message=message)

    @classmethod
    def business(
        cls,
        code: str,
        message: str | None = None,
        context: dict[str, Any] | None = None,
    ) -> "AppError":
        return cls(code, message=message, context=context)
