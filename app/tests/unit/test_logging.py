# trace: NFR-OM-01, NFR-OM-18, NFR-SC-06, NFR-SC-10
"""アプリケーションログ LOG-01 / エラーログ LOG-02 / アクセスログ LOG-03.

Expected content comes from 非機能要件 6.3（LOG-01〜LOG-03, LOG-06）, NFR-OM-01
（JSON Lines, 1行1イベント）, NFR-OM-18（1件の要求を要求の識別子で追跡できる）,
NFR-SC-06（出力禁止項目・検索条件を含めない）and NFR-SC-10.
"""

import json
import logging

import pytest
from django.http import Http404, HttpResponse
from django.test import RequestFactory

from core import errors
from core.errors import AppError
from core.logging import JsonLinesFormatter, request_id_var
from core.middleware import REQUEST_ID_HEADER, RequestLogMiddleware


# trace: NFR-OM-01
def format_record(**extra):
    """1件のログイベントを整形して読み取る."""
    record = logging.LogRecord(
        name="minicommerce.app",
        level=logging.INFO,
        pathname="",
        lineno=0,
        msg="operation",
        args=None,
        exc_info=None,
    )
    for key, value in extra.items():
        setattr(record, key, value)
    return json.loads(JsonLinesFormatter().format(record))


# trace: NFR-OM-18
def run_middleware(response=None, view=None, **request_kwargs):
    """1件の要求をミドルウェア経由で処理する."""
    request = RequestFactory().get(request_kwargs.pop("path", "/"), **request_kwargs)
    middleware = RequestLogMiddleware(lambda _request: response or HttpResponse("ok"))
    if view is not None:
        middleware.process_view(request, view, [], {})
    return request, middleware(request)


# trace: NFR-OM-01
def test_each_event_is_one_json_object_with_the_required_fields():
    """NFR-OM-01 / LOG-01: 日時・重要度・要求の識別子・処理名と結果を1行で出力する."""
    request_id_var.set("req-0001")
    payload = format_record(log="LOG-01", operation="order-detail", result="success", status=200)
    assert payload["level"] == "INFO"
    assert payload["logger"] == "minicommerce.app"
    assert payload["request_id"] == "req-0001"
    assert payload["operation"] == "order-detail"
    assert payload["result"] == "success"
    assert payload["timestamp"]


# trace: NFR-SC-06
def test_forbidden_fields_are_not_written_even_when_supplied():
    """NFR-SC-06: パスワード・メールアドレス・氏名・住所・電話番号は出力しない."""
    payload = format_record(
        log="LOG-01",
        email="buyer@example.test",
        password="Verify2027pass",
        recipient_name="検証 太郎",
        address1="検証市検証町1-2-3",
        phone_number="09012345678",
        token="secret-token",
    )
    text = json.dumps(payload, ensure_ascii=False)
    for value in (
        "buyer@example.test",
        "Verify2027pass",
        "検証 太郎",
        "検証市検証町1-2-3",
        "09012345678",
        "secret-token",
    ):
        assert value not in text


# trace: NFR-SC-06, NFR-SC-10
def test_exception_logging_keeps_the_type_and_location_but_not_the_message():
    """LOG-02: 例外の種類と発生箇所を記録し、例外の内容の項目値は出力しない."""
    try:
        raise ValueError("buyer@example.test is already registered")
    except ValueError:
        import sys

        record = logging.LogRecord(
            name="minicommerce.app",
            level=logging.ERROR,
            pathname="",
            lineno=0,
            msg="unhandled error",
            args=None,
            exc_info=sys.exc_info(),
        )
    payload = json.loads(JsonLinesFormatter().format(record))
    exception = payload["exception"]
    assert exception["types"] == ["builtins.ValueError"]
    assert exception["frames"]
    assert "buyer@example.test" not in json.dumps(payload, ensure_ascii=False)


# trace: NFR-OM-18
def test_the_request_identifier_is_generated_and_returned(db):
    """Steering 7.2 / NFR-OM-18: 要求の識別子を応答に付与する."""
    _request, response = run_middleware()
    assert response[REQUEST_ID_HEADER]


# trace: NFR-OM-18
def test_an_incoming_request_identifier_is_kept(db):
    """Steering 6 / NFR-OM-18: 受け取った X-Request-ID を引き継ぐ."""
    _request, response = run_middleware(HTTP_X_REQUEST_ID="given-id-123")
    assert response[REQUEST_ID_HEADER] == "given-id-123"


# trace: NFR-OM-01, NFR-OM-18
def test_start_and_end_of_the_processing_are_logged_with_one_identifier(db, capture_logs):
    """LOG-01 / LOG-03 / NFR-OM-18: 開始・終了・アクセスを同じ識別子で追跡できる."""
    application = capture_logs("minicommerce.app")
    access = capture_logs("minicommerce.access")

    def view(request):
        return HttpResponse("ok")

    view.__qualname__ = "order_detail"
    _request, response = run_middleware(view=view, path="/orders/1")

    assert [record.event for record in application] == ["start", "end"]
    assert application[1].result == "success"
    assert application[1].status == 200
    assert isinstance(application[1].duration_ms, int)
    assert access[0].log == "LOG-03"
    assert access[0].method == "GET"
    assert access[0].path == "/orders/1"
    assert access[0].status == 200
    assert access[0].request_id == response[REQUEST_ID_HEADER]


# trace: NFR-SC-06
def test_the_access_log_never_contains_the_search_conditions(db, capture_logs):
    """NFR-SC-06 / LOG-03: 要求先に検索条件（メールアドレスを含む）を含めない."""
    access = capture_logs("minicommerce.access")
    run_middleware(path="/manage/orders", QUERY_STRING="buyer_email=buyer@example.test")
    assert access[0].path == "/manage/orders"
    assert "buyer@example.test" not in access[0].path


# trace: NFR-OM-01
def test_a_business_error_is_recorded_with_its_kind(db, capture_logs):
    """LOG-01: 業務エラー時は結果とエラーの種類を記録する."""
    application = capture_logs("minicommerce.app")

    def failing(request):
        AppError.business(errors.OUT_OF_STOCK)
        return HttpResponse(status=303)

    request = RequestFactory().post("/cart/items")
    middleware = RequestLogMiddleware(failing)
    middleware(request)

    end = application[-1]
    assert end.result == "error"
    assert end.error_code == errors.OUT_OF_STOCK
    assert end.levelno == logging.WARNING


# trace: NFR-OM-01
def test_the_error_code_does_not_leak_into_the_next_request(db, capture_logs):
    """NFR-OM-18: 要求ごとに記録を分離する（前の要求の結果を引き継がない）."""
    application = capture_logs("minicommerce.app")

    def failing(request):
        AppError.business(errors.CART_EMPTY)
        return HttpResponse(status=409)

    RequestLogMiddleware(failing)(RequestFactory().post("/cart"))
    run_middleware()
    assert application[-2].error_code == errors.CART_EMPTY
    assert application[-1].result == "success"
    assert not hasattr(application[-1], "error_code")


# trace: NFR-OM-01, NFR-SC-10
def test_a_system_error_is_written_to_the_error_log(db, capture_logs):
    """LOG-02: システムエラーの発生時に種類と発生箇所を記録する."""
    application = capture_logs("minicommerce.app")
    request = RequestFactory().get("/")
    middleware = RequestLogMiddleware(lambda _request: HttpResponse("ok"))
    middleware.process_exception(request, RuntimeError("database is gone"))

    record = application[-1]
    assert record.log == "LOG-02"
    assert record.error_code == errors.INTERNAL_SERVER_ERROR
    assert record.error_type == "builtins.RuntimeError"
    assert record.levelno == logging.ERROR


# trace: NFR-OM-01
@pytest.mark.parametrize(
    "exception", [AppError.not_found(), Http404("missing")]
)
def test_business_and_not_found_errors_are_not_system_errors(db, capture_logs, exception):
    """LOG-01 / LOG-02: 入力・業務・対象なしエラーはシステムエラーとして記録しない."""
    application = capture_logs("minicommerce.app")
    request = RequestFactory().get("/")
    middleware = RequestLogMiddleware(lambda _request: HttpResponse("ok"))
    assert middleware.process_exception(request, exception) is None
    assert application == []


# trace: NFR-OM-01
def test_the_user_identifier_is_logged_only_for_a_signed_in_user(db, capture_logs, factory):
    """LOG-01 / LOG-03 / NFR-SC-06: 利用者は識別子だけを記録する."""
    access = capture_logs("minicommerce.access")
    buyer = factory.buyer()
    request = RequestFactory().get("/orders")
    request.user = buyer
    RequestLogMiddleware(lambda _request: HttpResponse("ok"))(request)
    assert access[-1].user_id == buyer.id

    run_middleware()
    assert access[-1].user_id is None
