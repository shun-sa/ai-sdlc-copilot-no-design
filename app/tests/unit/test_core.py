# trace: NFR-SC-04, NFR-SC-06, NFR-SC-10, NFR-SC-03, NFR-OM-01, NFR-OM-18, NFR-EN-04, NFR-LG-02, FR-011, FR-012
# trace: FR-033, FR-032, FR-040, FR-041, NFR-OM-06, NFR-SC-05, NFR-US-03
"""Unit tests of the shared foundation: input helpers (CMN-13/15/16/18/35), clock (CMN-29), request identifier and
JSON Lines logs (NFR-OM-01/18, NFR-SC-06), error representation (NFR-SC-10), authorization helpers (NFR-SC-03) and
display formats (NFR-LG-02, UI-23..UI-33). Expected values come from the requirements, not from the code."""

import json
import logging
import re
import uuid
from datetime import datetime, timedelta

import pytest
from django.test import RequestFactory
from rest_framework import exceptions as drf_exceptions

from core import access, clock, codes, jsonlog, request_context, testhooks
from core.api import api_exception_handler
from core.errors import (
    AuthenticationRequired,
    BusinessError,
    NotFound,
    PaymentServiceError,
    PermissionDenied,
    ValidationFailed,
)
from core.pagination import paginate
from core.templatetags import mc_format
from core.validation import Errors, parse_identifier, parse_int, parse_page, strip_text

UUID_TEXT = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")


# trace: NFR-SC-04
def test_strip_text_removes_surrounding_whitespace_only():
    """[NFR-SC-04] normal-case: CMN-15 前後の半角・全角空白・タブ・改行だけを除去し、内部の空白・全半角は変換しない"""
    assert strip_text(" \u3000\t\n商品 名\u3000\r\n") == "商品 名"
    assert strip_text("ＡＢＣ") == "ＡＢＣ"
    assert strip_text(None) == ""
    assert strip_text(123) == "123"


# trace: NFR-SC-04
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("12", 12),
        (" +3 ", 3),
        ("-4", -4),
        (7, 7),
        (True, None),
        (1.0, None),
        ("1.5", None),
        ("abc", None),
        ("", None),
        ("１２", None),
        ("9" * 40, 10**30),
        ("-" + "9" * 40, -(10**30)),
    ],
)
def test_parse_int_accepts_only_integer_values(raw, expected):
    """[NFR-SC-04] invalid-input: 整数として解釈できる値だけを整数とし、真偽値・小数・全角数字・文字は整数としない"""
    assert parse_int(raw) == expected


# trace: FR-012
@pytest.mark.parametrize(
    ("raw", "expected"),
    [("1", 1), (str(2**63 - 1), 2**63 - 1), ("0", None), ("-1", None), (str(2**63), None), ("abc", None), (None, None)],
)
def test_parse_identifier_treats_uninterpretable_values_as_absent(raw, expected):
    """[FR-012] boundary-value: CMN-18 識別子は1以上の整数のみ有効。0・負数・DB整数範囲外・文字は対象なし(None)"""
    assert parse_identifier(raw) == expected


# trace: FR-011, FR-032
@pytest.mark.parametrize(
    ("raw", "page", "has_error"),
    [
        (None, 1, False),
        ("", 1, False),
        ("  ", 1, False),
        ("1", 1, False),
        ("2", 2, False),
        ("0", 1, True),
        ("-1", 1, True),
        ("1.5", 1, True),
        ("x", 1, True),
    ],
)
def test_parse_page_follows_cmn35(raw, page, has_error):
    """[FR-011, FR-032] boundary-value: CMN-35 ページ番号は1以上の整数、省略時1、0以下・整数以外は入力エラー"""
    errors = Errors()
    assert parse_page(raw, errors) == page
    assert bool(errors) is has_error
    if has_error:
        assert errors.items[0]["field"] == "page"


# trace: NFR-SC-04, NFR-SC-10
def test_errors_report_every_invalid_item_at_once():
    """[NFR-SC-04, NFR-SC-10] invalid-input:
    CMN-16 複数項目の入力エラーを全項目まとめて1回で通知し、応答形式はerror.code/message/details/context
    """
    errors = Errors()
    errors.add("email", "理由1")
    errors.add("name", "理由2")
    assert errors.has("email") and not errors.has("password")
    with pytest.raises(ValidationFailed) as raised:
        errors.raise_if_any()
    payload = raised.value.as_payload()
    assert payload == {
        "error": {
            "code": "VALIDATION_ERROR",
            "message": "入力内容に誤りがあります。",
            "details": [{"field": "email", "reason": "理由1"}, {"field": "name", "reason": "理由2"}],
            "context": {},
        }
    }
    assert raised.value.http_status == 400
    Errors().raise_if_any()  # no error -> no exception


# trace: NFR-SC-10
def test_application_errors_never_render_values():
    """[NFR-SC-10] security: エラーの文字列表現にはコードのみを出し、業務文脈の値（入力値等）を含めない"""
    error = BusinessError("INSUFFICIENT_STOCK", "在庫が不足しています。", {"items": [{"sku": "SECRET-SKU"}]})
    assert str(error) == "INSUFFICIENT_STOCK"
    assert error.http_status == 409
    assert str(AuthenticationRequired()) == "AUTHENTICATION_REQUIRED"
    assert PaymentServiceError().http_status == 502


# trace: FR-011, FR-032, FR-040, FR-041
def test_paginate_follows_cmn35_page_counts():
    """[FR-011, FR-032, FR-040, FR-041] boundary-value:
    CMN-35 総ページ数＝切上げ、0件は0ページ、総ページ超過は0件（エラーにしない）
    """
    rows, meta = paginate(list(range(41)), 3, 20)
    assert rows == [40]
    assert meta == {"page": 3, "page_size": 20, "total_count": 41, "total_pages": 3}
    rows, meta = paginate(list(range(40)), 2, 20)
    assert rows == list(range(20, 40)) and meta["total_pages"] == 2
    rows, meta = paginate(list(range(40)), 3, 20)
    assert rows == [] and meta["total_pages"] == 2
    rows, meta = paginate([], 1, 20)
    assert rows == [] and meta["total_count"] == 0 and meta["total_pages"] == 0


# trace: NFR-EN-04, NFR-OM-06
def test_clock_uses_fixed_time_in_jst_and_truncates_to_seconds(clock_at):
    """[NFR-EN-04, NFR-OM-06] normal-case:
    CMN-29 処理時刻はJST、判定は秒単位（ミリ秒以下切捨て）。試験用状態(1)で時刻固定できる
    """
    clock_at("2027-04-30T23:59:59.900+09:00")
    assert clock.now().microsecond == 900000
    assert clock.now_seconds() == datetime.fromisoformat("2027-04-30T23:59:59+09:00")
    assert clock.now_seconds().utcoffset() == timedelta(hours=9)
    testhooks.set_state(fixed_now="2027-05-01T00:00:00")  # naive value is JST
    assert clock.iso(clock.now()) == "2027-05-01T00:00:00+09:00"
    testhooks.set_state(fixed_now="2027-05-01T00:00:00Z")
    assert clock.iso(clock.now()) == "2027-05-01T09:00:00+09:00"


# trace: NFR-EN-04
def test_clock_iso_and_conversion_helpers():
    """[NFR-EN-04] normal-case: 日時はISO 8601の+09:00・秒精度で返し、未設定はNone（なし）"""
    assert clock.iso(None) is None
    assert clock.to_jst(None) is None
    assert clock.iso(datetime(2027, 4, 1, 1, 2, 3, 456)) == "2027-04-01T01:02:03+09:00"
    real = clock.now()
    assert real.utcoffset() == timedelta(hours=9)


# trace: NFR-EN-04, NFR-OM-06
def test_clock_ignores_unparsable_fixed_time(settings):
    """[NFR-EN-04, NFR-OM-06] exception: 試験用状態の時刻が解釈できない場合は実時刻(JST)を使い処理を止めない"""
    with open(settings.TEST_HOOKS_FILE, "w", encoding="utf-8") as handle:
        json.dump({"fixed_now": "not-a-date"}, handle)
    before = datetime.now(clock.JST) - timedelta(seconds=5)
    assert clock.now() >= before


# trace: NFR-OM-18, NFR-SC-04
@pytest.mark.parametrize(
    "incoming",
    ["123e4567-e89b-12d3-a456-426614174000", "123E4567-E89B-12D3-A456-426614174000"],
)
def test_request_id_takes_over_canonical_uuid(incoming):
    """[NFR-OM-18, NFR-SC-04] normal-case:
    受領指定2.1 要求識別子の引継ぎ。正準UUID形式の値はそのまま要求の識別子とする
    """
    assert request_context.resolve_request_id(incoming) == incoming


# trace: NFR-SC-06, NFR-OM-18, NFR-SC-04
@pytest.mark.parametrize(
    "incoming",
    [
        None,
        "",
        "abc",
        "090-1234-5678",
        "buyer@example.com",
        "a" * 43,
        "123e4567-e89b-12d3-a456-42661417400Z",
        "123e4567e89b12d3a456426614174000",
    ],
)
def test_request_id_replaces_other_values_with_new_identifier(incoming):
    """[NFR-SC-06, NFR-OM-18, NFR-SC-04] security:
    正準形式でない受信値は破棄して新しい識別子を生成し、禁止項目の形の値をログへ運ばない
    """
    result = request_context.resolve_request_id(incoming)
    assert result != incoming
    assert UUID_TEXT.fullmatch(result)


# trace: NFR-SC-06, NFR-OM-18
def test_request_id_matching_a_credential_header_is_not_taken_over():
    """[NFR-SC-06, NFR-OM-18] security:
    資格情報ヘッダー値に含まれる値は要求の識別子として引き継がない（ログイン状態をログへ出さない）
    """
    value = "123e4567-e89b-12d3-a456-426614174000"
    result = request_context.resolve_request_id(value, (f"Bearer {value}", ""))
    assert result != value and UUID_TEXT.fullmatch(result)
    assert request_context.resolve_request_id(value, ("Bearer other", "sessionid=abc")) == value


# trace: NFR-OM-01, NFR-SC-06
def test_json_lines_formatter_writes_required_items_and_drops_prohibited_keys(app_logs):
    """[NFR-OM-01, NFR-SC-06] security:
    JSON Lines 1行1オブジェクトに日時(JST)・レベル・要求識別子・利用者IDを出し、禁止項目のキーは出力しない
    """
    request_context.set_request("11111111-2222-4333-8444-555555555555", 7)
    try:
        jsonlog.app_log(
            "sample",
            "success",
            email="buyer@example.com",
            password="pw",
            token="tk",
            recipient_name="氏名",
            address1="住所",
            phone_number="0312345678",
            postal_code="1234567",
            order_number="PO-00000001",
        )
    finally:
        request_context.clear()
    [line] = app_logs.lines()
    assert line["request_id"] == "11111111-2222-4333-8444-555555555555"
    assert line["user_id"] == 7
    assert line["level"] == "INFO" and line["event"] == "sample"
    assert line["log_type"] == "application" and line["result"] == "success"
    assert line["order_number"] == "PO-00000001"
    assert line["timestamp"].endswith("+09:00")
    for forbidden in ("buyer@example.com", "pw", '"tk"', "氏名", "住所", "0312345678", "1234567"):
        assert forbidden not in app_logs.text()


# trace: NFR-OM-01, NFR-SC-06
def test_error_log_records_exception_type_and_location_but_not_message(app_logs):
    """[NFR-OM-01, NFR-SC-06] security:
    LOG-02 は例外の種類と発生箇所のみ記録し、例外メッセージ（入力値・SQLを含み得る）を出さない
    """
    try:
        raise ValueError("secret-input buyer@example.com")
    except ValueError as exc:
        jsonlog.error_log("system_error", exc)
    jsonlog.error_log("payment_service_error")
    first, second = app_logs.lines()
    assert first["log_type"] == "error" and first["level"] == "ERROR"
    assert first["exception"] == "ValueError"
    assert first["location"].startswith("test_core.py:")
    assert "secret-input" not in app_logs.text() and "buyer@example.com" not in app_logs.text()
    assert second["error_type"] == "payment_service_error" and "exception" not in second


# trace: NFR-OM-01
@pytest.mark.parametrize(("status", "level"), [(200, "INFO"), (404, "WARNING"), (500, "ERROR")])
def test_access_log_level_follows_status(app_logs, status, level):
    """[NFR-OM-01] normal-case:
    LOG-03 アクセスログは1要求1行で、方法・パス・状態・処理時間を出し、状態に応じたレベルとする
    """
    jsonlog.access_log("GET", "/api/products", status, 12, 3)
    [line] = app_logs.lines()
    assert line == {
        **line,
        "log_type": "access",
        "method": "GET",
        "path": "/api/products",
        "status": status,
        "duration_ms": 12,
        "user_id": 3,
        "level": level,
    }


# trace: NFR-OM-01
def test_logged_operation_writes_start_and_success(app_logs):
    """[NFR-OM-01] normal-case: LOG-01 業務処理の開始と正常終了を記録する"""

    @jsonlog.logged_operation("sample.operation")
    def operation(value):
        return value * 2

    assert operation(4) == 8
    assert [(line["event"], line["result"]) for line in app_logs.lines()] == [
        ("sample.operation", "start"),
        ("sample.operation", "success"),
    ]
    jsonlog.job_log("initial_data_load", "success", counts={"users": 1})
    jsonlog.external_log("request", order_number="PO-00000001", amount=1100)
    job, external = app_logs.lines()[2:]
    assert job["log_type"] == "job" and job["counts"] == {"users": 1}
    assert external["log_type"] == "external" and external["direction"] == "request"


# trace: NFR-OM-18, NFR-OM-01, NFR-SC-06
@pytest.mark.django_db
def test_middleware_logs_every_request_with_one_identifier_and_no_query(client, app_logs):
    """[NFR-OM-18, NFR-OM-01, NFR-SC-06] normal-case:
    1要求の全ログに同じ要求識別子を付け、応答ヘッダーで返し、アクセスログのパスに検索条件（クエリ）を含めない
    """
    response = client.get(
        "/api/products?keyword=buyer@example.com", HTTP_X_REQUEST_ID="0a0b0c0d-1111-4222-8333-444455556666"
    )
    assert response.status_code == 200
    assert response["X-Request-ID"] == "0a0b0c0d-1111-4222-8333-444455556666"
    lines = app_logs.lines()
    assert lines, "the request must be logged"
    assert {line["request_id"] for line in lines} == {"0a0b0c0d-1111-4222-8333-444455556666"}
    access_lines = [line for line in lines if line.get("log_type") == "access"]
    assert len(access_lines) == 1 and access_lines[0]["path"] == "/api/products"
    assert "buyer@example.com" not in app_logs.text()


# trace: NFR-SC-06, NFR-OM-18, NFR-SC-04
@pytest.mark.django_db
def test_middleware_replaces_invalid_request_identifier(client, app_logs):
    """[NFR-SC-06, NFR-OM-18, NFR-SC-04] security:
    不正形式（電話番号形式）の受信識別子はログ・応答へ出さず、生成した識別子で全ログを関連付ける
    """
    response = client.get("/api/categories", HTTP_X_REQUEST_ID="090-1234-5678")
    generated = response["X-Request-ID"]
    assert generated != "090-1234-5678" and UUID_TEXT.fullmatch(generated)
    assert "090-1234-5678" not in app_logs.text()
    assert {line["request_id"] for line in app_logs.lines()} == {generated}


# trace: NFR-SC-03
def test_access_helpers_check_authentication_before_role():
    """[NFR-SC-03] security: CMN-14 未ログインは認証エラー(401)、ログイン済みで区分違いは権限エラー(403)"""

    class Anonymous:
        is_authenticated = False

    class Member:
        is_authenticated = True

        def __init__(self, role):
            self.role = role

    for check in (access.require_login, access.require_buyer, access.require_admin):
        with pytest.raises(AuthenticationRequired):
            check(Anonymous())
        with pytest.raises(AuthenticationRequired):
            check(None)
    buyer, admin = Member("buyer"), Member("admin")
    assert access.require_buyer(buyer) is buyer and access.require_admin(admin) is admin
    assert access.require_login(admin) is admin
    with pytest.raises(PermissionDenied):
        access.require_buyer(admin)
    with pytest.raises(PermissionDenied):
        access.require_admin(buyer)


# trace: NFR-SC-10
# Received constraint "HTTP Status Mapping" (400 ERR-01, 401 ERR-04/05, 403 ERR-03, 404 ERR-06, 409 ERR-02, 500 ERR-08,
# 502 ERR-07) with the common error code used for each kind (409 business errors carry the individual business code).
MAPPED_STATUSES = {
    400: "VALIDATION_ERROR",
    401: "AUTHENTICATION_REQUIRED",
    403: "PERMISSION_DENIED",
    404: "NOT_FOUND",
    409: None,
    500: "SYSTEM_ERROR",
    502: "PAYMENT_SERVICE_ERROR",
}


# trace: NFR-SC-10
@pytest.mark.parametrize(
    ("exc", "statuses"),
    [
        (drf_exceptions.NotAuthenticated(), (401,)),
        (drf_exceptions.AuthenticationFailed(), (401,)),
        (drf_exceptions.PermissionDenied(), (403,)),
        (drf_exceptions.ParseError(), (400,)),
        (drf_exceptions.UnsupportedMediaType("text/plain"), (400,)),
        (drf_exceptions.NotAcceptable(), (400,)),
        (drf_exceptions.NotFound(), (404,)),
        (drf_exceptions.MethodNotAllowed("PUT"), tuple(MAPPED_STATUSES)),
        (drf_exceptions.Throttled(), tuple(MAPPED_STATUSES)),
        (NotFound(), (404,)),
    ],
)
def test_api_errors_use_the_common_error_representation(exc, statuses):
    """[NFR-SC-10] exception:
    受領指定 HTTP Status Mapping の状態（認証401・権限403・入力形式400・対象なし404。要件が種別を
    定めない要求は定義済みの状態のいずれか）と共通エラー形式（code・message・details・context。
    入力エラーは項目と理由を列挙）へ変換し、内部情報を返さない
    """
    response = api_exception_handler(exc, {})
    assert response.status_code in statuses
    body = response.data["error"]
    assert set(body) == {"code", "message", "details", "context"}
    if MAPPED_STATUSES[response.status_code]:
        assert body["code"] == MAPPED_STATUSES[response.status_code]
    assert isinstance(body["message"], str) and body["message"].strip()
    assert body["context"] == {}
    if response.status_code == 400:
        assert body["details"] and all(
            isinstance(item["field"], str) and item["field"] and isinstance(item["reason"], str) and item["reason"]
            for item in body["details"]
        )
    else:
        assert body["details"] == []
    rendered = json.dumps(response.data, ensure_ascii=False)
    assert type(exc).__name__ not in rendered and "Traceback" not in rendered and "rest_framework" not in rendered


# trace: NFR-SC-10, NFR-OM-01
def test_unexpected_api_exception_becomes_system_error_without_details(app_logs):
    """[NFR-SC-10, NFR-OM-01] exception:
    想定外の例外は500 SYSTEM_ERROR（内部の詳細を含めない）とし、LOG-02へ種類のみ記録する
    """
    try:
        raise KeyError("SELECT * FROM mc_user /app/core/x.py")
    except KeyError as exc:
        response = api_exception_handler(exc, {})
    assert response.status_code == 500
    rendered = json.dumps(response.data, ensure_ascii=False)
    assert response.data["error"]["code"] == "SYSTEM_ERROR"
    assert "SELECT" not in rendered and "/app/" not in rendered and "Traceback" not in rendered
    errors = [line for line in app_logs.lines() if line.get("log_type") == "error"]
    assert errors and errors[0]["exception"] == "KeyError" and "SELECT" not in app_logs.text()


# trace: NFR-SC-10, NFR-OM-01
def test_payment_service_error_is_logged_to_the_error_log(app_logs):
    """[NFR-SC-10, NFR-OM-01] exception: ERR-07 外部連携エラーは502で返し、LOG-02(payment_service_error)へ記録する"""
    response = api_exception_handler(PaymentServiceError(), {})
    assert response.status_code == 502 and response.data["error"]["code"] == "PAYMENT_SERVICE_ERROR"
    assert any(line.get("error_type") == "payment_service_error" for line in app_logs.lines())


# trace: NFR-SC-10
@pytest.mark.django_db
@pytest.mark.parametrize(
    ("handler", "path", "status", "code"),
    [
        ("handler404", "/api/unknown", 404, "NOT_FOUND"),
        ("handler500", "/api/orders", 500, "SYSTEM_ERROR"),
        ("handler400", "/api/orders", 400, "VALIDATION_ERROR"),
        ("handler403", "/api/orders", 403, "PERMISSION_DENIED"),
        ("csrf_failure", "/api/orders", 403, "PERMISSION_DENIED"),
    ],
)
def test_framework_error_handlers_answer_api_paths_in_json(handler, path, status, code):
    """[NFR-SC-10] exception: Django既定のエラー(400/403/404/500)もAPIでは共通エラー形式のJSONで返す（内部情報なし）"""
    from core import screens

    request = RequestFactory().get(path)
    response = (
        getattr(screens, handler)(request) if handler == "handler500" else getattr(screens, handler)(request, None)
    )
    assert response.status_code == status
    assert json.loads(response.content)["error"]["code"] == code


# trace: NFR-SC-10, NFR-SC-05
SCR_901_KINDS = {
    # SCR-901-V01 / V02 / V03 (heading, message) and the corresponding status of the HTTP Status Mapping.
    404: (
        "お探しのページ・データが見つかりません",
        "指定されたページまたはデータは存在しないか、表示できません。一覧から選び直してください。",
    ),
    403: ("この画面・操作を利用する権限がありません", "権限のある利用者でログインしてください。"),
    500: (
        "システムエラーが発生しました",
        "時間をおいて再度操作してください。解消しない場合は当社までお問い合わせください。",
    ),
}


# trace: NFR-SC-10, NFR-SC-05
@pytest.mark.django_db
@pytest.mark.parametrize(
    ("handler", "statuses"),
    [
        ("handler404", (404,)),
        ("handler500", (500,)),
        ("handler400", (404, 403, 500)),
        ("handler403", (403,)),
        ("csrf_failure", (404, 403)),
    ],
)
def test_framework_error_handlers_show_scr901_on_screens(handler, statuses):
    """[NFR-SC-10, NFR-SC-05] exception:
    画面ではSCR-901の定義済み種別（対象なし・権限なし・システムエラー）の見出しとメッセージを内部情報（スタックトレース・ファイル
    パス・ライブラリ名）なしで表示する。CSRF不正の更新要求は処理せず拒否する（要件が種別を定めない要求は定義済み種別のいずれか）
    """
    from django.contrib.auth.models import AnonymousUser

    from core import screens

    request = RequestFactory().get("/orders/")
    request.user = AnonymousUser()
    response = (
        getattr(screens, handler)(request) if handler == "handler500" else getattr(screens, handler)(request, None)
    )
    assert response.status_code in statuses
    content = response.content.decode()
    heading, message = SCR_901_KINDS[response.status_code]
    assert heading in content and message in content
    assert "Traceback" not in content and "Django" not in content and ".py" not in content


# trace: NFR-SC-03, NFR-SC-10
@pytest.mark.django_db
def test_undefined_api_method_is_checked_for_login_and_role_before_not_found(make, api_as, anon_api):
    """[NFR-SC-03, NFR-SC-10] security:
    定義外メソッドもCMN-14の順（認証401→権限403）で判定し、その後は存在しないAPI(404)。説明を返さない
    """
    buyer = make.buyer()
    assert anon_api.put("/api/cart", {}, format="json").status_code == 401
    client = api_as(buyer)
    response = client.put("/api/cart", {}, format="json")
    assert response.status_code == 404 and response.json()["error"]["code"] == "NOT_FOUND"
    assert client.put("/api/admin/orders", {}, format="json").status_code == 403
    options = anon_api.options("/api/products")
    assert options.status_code == 404
    assert "description" not in options.json() and "name" not in options.json()


# trace: NFR-SC-04
@pytest.mark.django_db
def test_api_rejects_bodies_that_are_not_json_objects(anon_api):
    """[NFR-SC-04] invalid-input:
    要求本文がJSONとして解釈できない・JSONでない・オブジェクトでない場合は入力エラー(400)とし処理しない
    """
    malformed = anon_api.generic("POST", "/api/auth/login", "{bad", content_type="application/json")
    assert malformed.status_code == 400 and malformed.json()["error"]["details"][0]["field"] == "body"
    text = anon_api.generic("POST", "/api/auth/login", "email=x", content_type="text/plain")
    assert text.status_code == 400 and text.json()["error"]["code"] == "VALIDATION_ERROR"
    array = anon_api.post("/api/auth/login", [1, 2], format="json")
    assert array.status_code == 400 and array.json()["error"]["details"][0]["field"] == "body"


# trace: NFR-SC-03, NFR-SC-10
@pytest.mark.django_db
def test_unauthenticated_api_request_is_authentication_error_before_input_checks(anon_api):
    """[NFR-SC-03, NFR-SC-10] security:
    CMN-14 ①認証は③入力より先。未ログインの認証必須APIは要求形式(Accept)によらず401 AUTHENTICATION_REQUIRED
    """
    plain = anon_api.get("/api/cart")
    assert plain.status_code == 401 and plain.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"
    html = anon_api.get("/api/cart", HTTP_ACCEPT="text/html")
    assert html.status_code == 401


# trace: NFR-EN-04
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (datetime(2027, 4, 1, 1, 2, 59, tzinfo=clock.JST), "2027/04/01 01:02"),
        ("2027-04-01T00:30:00+00:00", "2027/04/01 09:30"),
        ("invalid", "－"),
        (None, "－"),
    ],
)
def test_display_datetime_format(value, expected):
    """[NFR-EN-04] normal-case: UI-23 日時は YYYY/MM/DD HH:MM（JST）で表示し、未設定は「－」"""
    assert mc_format.jst(value) == expected


# trace: NFR-LG-02
def test_display_price_formats_show_tax_included_first():
    """[NFR-LG-02] normal-case: UI-24/UI-25 金額は3桁区切り+円、商品価格は税込（1円未満切捨て）を先に税抜を併記する"""
    assert mc_format.yen(1234) == "1,234円"
    assert mc_format.yen(None) == "－" and mc_format.yen("") == "－"
    assert mc_format.price_both(1000) == "1,100円（税込）／1,000円（税抜）"
    assert mc_format.price_both(1999) == "2,198円（税込）／1,999円（税抜）"
    assert mc_format.price_both(None) == "－"
    assert mc_format.discount_label({"discount_type": "fixed", "discount_value": 1000}) == "1,000円引き"
    assert mc_format.discount_label({"discount_type": "percentage", "discount_value": 10}) == "10%引き"
    assert mc_format.discount_label(None) == "－"


# trace: FR-033, NFR-US-03
def test_display_labels_for_codes():
    """[FR-033, NFR-US-03] normal-case:
    MSG-06/UI-27 コード値は表示名（注文状態5種・決済結果3種・利用者区分2種・適用不可理由4種・
    都道府県名）で表示し、UI-32 未設定は「－」、UI-33 郵便番号は123-4567形式
    """
    statuses = {
        codes.ORDER_CREATED: "注文受付",
        codes.ORDER_PAID: "支払済",
        codes.ORDER_SHIPPED: "出荷済",
        codes.ORDER_DELIVERED: "配達完了",
        codes.ORDER_CANCELLED: "キャンセル済",
    }
    assert {code: mc_format.status_label(code) for code in statuses} == statuses
    assert mc_format.status_label(None) == "－" and mc_format.status_label("") == "－"
    assert {code: mc_format.role_label(code) for code in ("buyer", "admin")} == {"buyer": "購入者", "admin": "管理者"}
    assert {code: mc_format.payment_label(code) for code in ("approved", "declined", "error")} == {
        "approved": "承認",
        "declined": "否認",
        "error": "連携エラー",
    }
    reasons = {
        codes.COUPON_REASON_NOT_YET_VALID: "有効期間前",
        codes.COUPON_REASON_EXPIRED: "有効期間終了",
        codes.COUPON_REASON_BELOW_MINIMUM: "最低購入金額未満",
        codes.COUPON_REASON_CART_EMPTY: "カート明細0件",
    }
    assert {code: mc_format.coupon_reason_label(code) for code in reasons} == reasons
    assert mc_format.dash("") == "－" and mc_format.dash(None) == "－" and mc_format.dash("x") == "x"
    assert mc_format.postal("1234567") == "123-4567" and mc_format.postal("") == "－"
    assert [mc_format.prefecture(code) for code in ("01", "13", "27", "47")] == ["北海道", "東京都", "大阪府", "沖縄県"]


# trace: NFR-OM-18
def test_request_context_is_cleared_after_use():
    """[NFR-OM-18] normal-case:
    要求の識別子・利用者IDは要求ごとに設定し、終了後は残さない（他の要求のログへ混入しない）
    """
    request_context.set_request(str(uuid.uuid4()), 5)
    request_context.set_user(9)
    assert request_context.user_id() == 9
    request_context.clear()
    assert request_context.request_id() is None and request_context.user_id() is None


# trace: NFR-SC-10
def test_screen_error_page_kinds():
    """[NFR-SC-10] normal-case: SCR-901 の種別（対象なし404・権限なし403・システムエラー500）"""
    from core.screens import ERROR_KINDS, field_errors, required_role_for

    assert {kind: value[0] for kind, value in ERROR_KINDS.items()} == {
        "not_found": 404,
        "forbidden": 403,
        "system": 500,
    }
    assert required_role_for("/backoffice/orders/") == "admin"
    assert required_role_for("/orders/3/") == "buyer" and required_role_for("/cart/") == "buyer"
    assert required_role_for("/products/1/") is None
    error = ValidationFailed([{"field": "a", "reason": "r1"}, {"field": "a", "reason": "r2"}])
    assert field_errors(error) == {"a": ["r1", "r2"]}
    assert field_errors(None) == {}


# trace: NFR-OM-01
def test_log_level_names_are_standard():
    """[NFR-OM-01] normal-case: ログレベルは機械解析可能な標準名(INFO/WARNING/ERROR)で出力する"""
    record = logging.LogRecord("minicommerce", logging.WARNING, __file__, 1, "access", None, None)
    record.fields = {"log_type": "access"}
    payload = json.loads(jsonlog.JsonLinesFormatter().format(record))
    assert payload["level"] == "WARNING" and payload["log_type"] == "access"
