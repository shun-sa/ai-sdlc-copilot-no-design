# trace: FR-001, FR-031, NFR-OM-01, NFR-SC-10
"""Error specification ERR-01..ERR-08 and the response body.

Error type,通知内容 and 判定順序 come from 機能要件 10.1 (ERR-01..ERR-08),
CMN-14 and MSG-04/MSG-05; the HTTP status of each type is the mapping of
Project AI Steering 6 (400/401/403/404/409/500/502).
"""

import pytest

from core import errors
from core.errors import AppError
from core.logging import error_code_var


# trace: FR-001
@pytest.mark.parametrize(
    ("code", "expected_status"),
    [
        (errors.VALIDATION_ERROR, 400),  # ERR-01 入力エラー
        (errors.AUTHENTICATION_REQUIRED, 401),  # ERR-04 認証エラー
        (errors.INVALID_CREDENTIALS, 401),  # ERR-05 認証失敗
        (errors.PERMISSION_DENIED, 403),  # ERR-03 権限エラー
        (errors.NOT_FOUND, 404),  # ERR-06 対象なしエラー
        (errors.EMAIL_ALREADY_REGISTERED, 409),  # ERR-02 業務エラー
        (errors.QUANTITY_LIMIT_EXCEEDED, 409),
        (errors.OUT_OF_STOCK, 409),
        (errors.PRODUCT_UNAVAILABLE, 409),
        (errors.CART_EMPTY, 409),
        (errors.COUPON_ALREADY_APPLIED, 409),
        (errors.COUPON_NOT_FOUND, 409),
        (errors.COUPON_NOT_STARTED, 409),
        (errors.COUPON_EXPIRED, 409),
        (errors.COUPON_MIN_PURCHASE_NOT_MET, 409),
        (errors.ORDER_STATE_INVALID, 409),
        (errors.PAYMENT_DECLINED, 409),
        (errors.PAYMENT_SERVICE_ERROR, 502),  # ERR-07 外部連携エラー
        (errors.INTERNAL_SERVER_ERROR, 500),  # ERR-08 システムエラー
    ],
)
def test_every_error_type_maps_to_its_http_status(code, expected_status):
    """ERR-01〜ERR-08 の種別ごとの応答状態（Steering 6 HTTP Status Mapping）."""
    assert AppError(code).http_status == expected_status


# trace: FR-001
def test_every_business_error_kind_of_err02_is_available():
    """ERR-02: 通知に含める業務エラーの種類がすべて定義されている."""
    business_codes = {
        errors.EMAIL_ALREADY_REGISTERED,
        errors.QUANTITY_LIMIT_EXCEEDED,
        errors.OUT_OF_STOCK,
        errors.PRODUCT_UNAVAILABLE,
        errors.CART_EMPTY,
        errors.COUPON_ALREADY_APPLIED,
        errors.COUPON_NOT_FOUND,
        errors.COUPON_NOT_STARTED,
        errors.COUPON_EXPIRED,
        errors.COUPON_MIN_PURCHASE_NOT_MET,
        errors.ORDER_STATE_INVALID,
        errors.PAYMENT_DECLINED,
    }
    assert business_codes <= set(errors.HTTP_STATUS_BY_CODE)
    assert all(errors.HTTP_STATUS_BY_CODE[code] == 409 for code in business_codes)


# trace: FR-001
def test_validation_error_lists_every_invalid_field():
    """ERR-01 / CMN-16: 条件を満たさない全項目の項目名と理由をまとめて通知する."""
    error = AppError.validation(
        [
            AppError.field("recipient_name", "受取人氏名を入力してください。"),
            AppError.field("postal_code", "郵便番号の形式が誤っています。"),
        ]
    )
    assert error.code == errors.VALIDATION_ERROR
    assert [item["field"] for item in error.details] == ["recipient_name", "postal_code"]
    assert error.field_reasons() == {
        "recipient_name": ["受取人氏名を入力してください。"],
        "postal_code": ["郵便番号の形式が誤っています。"],
    }


# trace: FR-001
def test_field_reasons_groups_several_reasons_of_one_field():
    """ERR-01: 同じ項目に複数の理由がある場合も項目ごとにまとめて通知できる."""
    error = AppError.validation(
        [AppError.field("page", "整数で指定してください。"), AppError.field("page", "1以上で指定してください。")]
    )
    assert error.field_reasons() == {"page": ["整数で指定してください。", "1以上で指定してください。"]}


# trace: FR-031
def test_business_error_carries_the_values_used_for_the_judgement():
    """ERR-02 / MSG-05: 判定に用いた値を通知に含める."""
    error = AppError.business(
        errors.ORDER_STATE_INVALID, context={"order_status": "shipped"}
    )
    payload = error.to_payload()["error"]
    assert payload["code"] == errors.ORDER_STATE_INVALID
    assert payload["context"] == {"order_status": "shipped"}
    assert payload["details"] == []


# trace: FR-001
def test_payload_shape_is_code_message_details_context():
    """応答本文は error.code / message / details / context（Steering 6）."""
    payload = AppError.not_found().to_payload()
    assert set(payload) == {"error"}
    assert set(payload["error"]) == {"code", "message", "details", "context"}


# trace: FR-001, NFR-SC-10
@pytest.mark.parametrize("code", sorted(errors.HTTP_STATUS_BY_CODE))
def test_user_message_never_exposes_internal_details(code):
    """ERR-08 / NFR-SC-10 / MSG-04: 利用者向け文言に内部の詳細を含めない."""
    message = AppError(code).message
    assert message
    forbidden = ("Traceback", "SELECT ", "INSERT ", "psycopg", "django.", "Exception")
    assert not any(token in message for token in forbidden)


# trace: FR-001
def test_unknown_error_code_is_refused():
    """エラーコードの一覧にない種類で通知しない（ERR-01〜ERR-08 以外を作らない）."""
    with pytest.raises(ValueError):
        AppError("NO_SUCH_ERROR")


# trace: FR-001
def test_default_message_is_used_when_no_message_is_given():
    """ERR-05: どちらが誤りかを区別しない既定の文言を用いる（CMN-05）."""
    error = AppError(errors.INVALID_CREDENTIALS)
    assert error.message == errors.DEFAULT_MESSAGES[errors.INVALID_CREDENTIALS]
    assert "メールアドレスまたはパスワード" in error.message


# trace: FR-001, NFR-OM-01
def test_raising_an_error_records_its_kind_for_the_application_log():
    """LOG-01: 業務エラー時はエラーの種類を記録できる状態にする."""
    error_code_var.set("")
    AppError.business(errors.OUT_OF_STOCK)
    assert error_code_var.get("") == errors.OUT_OF_STOCK


# trace: FR-031
def test_payment_errors_are_distinguished_from_each_other():
    """ERR-02 決済否認 と ERR-07 外部連携エラー を区別して通知する（IF-01）."""
    declined = AppError.business(errors.PAYMENT_DECLINED)
    unavailable = AppError.business(errors.PAYMENT_SERVICE_ERROR)
    assert declined.http_status == 409
    assert unavailable.http_status == 502
    assert declined.message != unavailable.message
