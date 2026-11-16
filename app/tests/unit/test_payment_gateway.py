# trace: FR-031, NFR-EN-05, NFR-OM-11, NFR-SC-06
"""模擬決済 IF-01（EXT-01 決済要求（売上確定））.

Expected behaviour comes from 外部インターフェース要件 IF-01-DAT-04/05/06,
IF-01-PRF-05（応答待ち10秒）, IF-01-EXC-01〜05, IF-01-CON-01（自動再送なし）,
FCN-01/FCN-10（本システム内の模擬決済、外部へ接続しない）, LOG-06 and
NFR-SC-06（ログ出力禁止項目）.
"""

import json
import logging
import socket

import pytest

from core import constants, errors
from core.logging import JsonLinesFormatter
from core.services import payment_gateway
from core.services.payment_gateway import (
    PaymentRequest,
    PaymentResponse,
    PaymentUnavailableError,
    generate_transaction_reference,
    is_valid_response,
    request_payment,
)


# trace: FR-031
def a_request(instruction=constants.PaymentInstruction.APPROVE):
    """IF-01 要求（注文番号・決済金額・通貨・模擬決済指示）."""
    return PaymentRequest(
        order_number="PO-00000001",
        amount=5500,
        currency=constants.PAYMENT_CURRENCY,
        instruction=instruction,
    )


# trace: FR-031
def a_response(result, reference=None, reason=None, processed_at="2027-04-15T10:00:00"):
    """IF-01 応答（結果・取引参照番号・否認理由・処理日時）."""
    return PaymentResponse(
        result=result,
        transaction_reference=reference,
        decline_reason=reason,
        processed_at=processed_at,
    )


# trace: FR-031
def test_approval_instruction_returns_an_approved_result(db):
    """IF-01-DAT-05 / AC-UC-007-001: 承認の指示には承認を返す."""
    response = request_payment(a_request(constants.PaymentInstruction.APPROVE))
    assert response.result == constants.PaymentResult.APPROVED
    assert response.decline_reason is None
    assert response.processed_at is not None


# trace: FR-031
def test_decline_instruction_returns_a_declined_result_with_a_reason(db):
    """IF-01-DAT-05 / IF-01-EXC-01: 否認の指示には否認理由付きの否認を返す."""
    response = request_payment(a_request(constants.PaymentInstruction.DECLINE))
    assert response.result == constants.PaymentResult.DECLINED
    assert response.transaction_reference is None
    assert response.decline_reason


# trace: FR-031
def test_transaction_reference_has_the_required_format(db):
    """IF-01-DAT-06 / D-13-05: 「MOCK-」に続く半角英数字16文字."""
    response = request_payment(a_request())
    reference = response.transaction_reference
    assert reference.startswith("MOCK-")
    body = reference[len("MOCK-") :]
    assert len(body) == 16
    assert body.isalnum() and body.isascii()


# trace: FR-031
def test_transaction_references_are_not_reused():
    """IF-01-DAT-06: 取引を特定する番号であるため、要求ごとに異なる値とする."""
    references = {generate_transaction_reference() for _ in range(20)}
    assert len(references) == 20


# trace: FR-031
@pytest.mark.parametrize(
    "response",
    [
        a_response(constants.PaymentResult.APPROVED, reference=None),  # 取引参照番号の欠落
        a_response(constants.PaymentResult.APPROVED, reference="XXXX-ABCDEFGHIJ123456"),
        a_response(constants.PaymentResult.APPROVED, reference="MOCK-SHORT"),
        a_response(constants.PaymentResult.APPROVED, reference="MOCK-ABCDEFGHIJ12345_"),
        a_response(constants.PaymentResult.APPROVED, reference="MOCK-ＡＢＣＤＥＦＧＨＩＪ123456"),
        a_response(constants.PaymentResult.DECLINED, reason=None),  # 否認理由の欠落
        a_response("unknown", reference="MOCK-ABCDEFGHIJ123456"),  # 承認・否認以外
        a_response(constants.PaymentResult.APPROVED, reference="MOCK-ABCDEFGHIJ123456", processed_at=None),
    ],
)
def test_malformed_responses_are_rejected(response):
    """IF-01-EXC-04: 結果・処理日時・取引参照番号・否認理由の不正を応答不正とする."""
    assert is_valid_response(response) is False


# trace: FR-031
@pytest.mark.parametrize(
    "response",
    [
        a_response(constants.PaymentResult.APPROVED, reference="MOCK-ABCDEFGHIJ123456"),
        a_response(constants.PaymentResult.DECLINED, reason=constants.PAYMENT_DECLINE_REASON),
    ],
)
def test_well_formed_responses_are_accepted(response):
    """IF-01-DAT-05/06: 承認（取引参照番号あり）・否認（否認理由あり）は正しい応答."""
    assert is_valid_response(response) is True


# trace: FR-031
def scripted_clock(monkeypatch, *values):
    """Replace the elapsed-time source with scripted values (deterministic).

    Only the first calls are scripted; afterwards the real clock is used so
    that no other component is affected by the substitution.
    """
    real = payment_gateway.time.monotonic
    remaining = list(values)

    def fake():
        return remaining.pop(0) if remaining else real()

    monkeypatch.setattr(payment_gateway.time, "monotonic", fake)


# trace: FR-031
def test_response_later_than_ten_seconds_is_a_timeout(db, monkeypatch):
    """IF-01-PRF-05 / IF-01-EXC-02: 応答待ちの上限10秒を超えたらタイムアウト."""
    scripted_clock(monkeypatch, 0.0, 10.5)
    with pytest.raises(PaymentUnavailableError):
        request_payment(a_request())


# trace: FR-031
def test_response_at_exactly_ten_seconds_is_not_a_timeout(db, monkeypatch):
    """IF-01-PRF-05: 10秒以内に受信した応答はタイムアウトとしない（境界値）."""
    scripted_clock(monkeypatch, 0.0, 10.0)
    response = request_payment(a_request())
    assert response.result == constants.PaymentResult.APPROVED


# trace: FR-031
def test_malformed_response_raises_the_unavailable_error(db, monkeypatch):
    """IF-01-EXC-04: 応答不正は連携エラーとして扱う."""
    monkeypatch.setattr(
        payment_gateway,
        "_mock_service",
        lambda request: a_response(constants.PaymentResult.APPROVED, reference="MOCK-BAD"),
    )
    with pytest.raises(PaymentUnavailableError):
        request_payment(a_request())


# trace: FR-031
def test_a_failed_call_is_reported_as_unavailable(db, monkeypatch):
    """IF-01-EXC-03: 模擬機能の呼び出しが失敗した場合も連携エラーとする."""

    def failing(request):
        raise RuntimeError("call failed")

    monkeypatch.setattr(payment_gateway, "_mock_service", failing)
    with pytest.raises(PaymentUnavailableError):
        request_payment(a_request())


# trace: FR-031
def test_the_request_is_never_sent_twice(db, monkeypatch):
    """IF-01-CON-01: タイムアウト・応答不正の後に自動再送しない（二重決済防止）."""
    calls = []

    def counting(request):
        calls.append(request)
        return a_response(constants.PaymentResult.APPROVED, reference="MOCK-BAD")

    monkeypatch.setattr(payment_gateway, "_mock_service", counting)
    with pytest.raises(PaymentUnavailableError):
        request_payment(a_request())
    assert len(calls) == 1


# trace: FR-031, NFR-EN-05
def test_no_network_connection_is_opened(db, monkeypatch):
    """FCN-01 / FCN-10 / NFR-EN-05: 実在の決済サービスへ接続しない."""

    def forbidden(*args, **kwargs):
        raise AssertionError("the mock payment service must not open a socket")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    assert request_payment(a_request()).result == constants.PaymentResult.APPROVED


# trace: FR-031, NFR-OM-11
def test_both_the_request_and_the_response_are_logged(db, capture_logs):
    """LOG-06: 決済要求の送信時と応答受信時に外部連携ログを記録する."""
    records = capture_logs("minicommerce.payment")
    request_payment(a_request())
    assert [record.event for record in records] == [
        "payment_request_sent",
        "payment_response_received",
    ]
    received = records[-1]
    assert received.log == "LOG-06"
    assert received.order_number == "PO-00000001"
    assert received.amount == 5500
    assert received.currency == "JPY"
    assert received.result == constants.PaymentResult.APPROVED
    assert received.transaction_reference.startswith("MOCK-")
    assert isinstance(received.elapsed_ms, int)


# trace: FR-031, NFR-OM-11
def test_a_timeout_is_logged_as_an_interface_error(db, capture_logs, monkeypatch):
    """LOG-06 / LOG-02: 応答待ち超過も外部連携ログとエラーログに記録する."""
    records = capture_logs("minicommerce.payment")
    scripted_clock(monkeypatch, 0.0, 11.0)
    with pytest.raises(PaymentUnavailableError):
        request_payment(a_request())
    received, error_record = records[1], records[2]
    assert received.result == constants.PaymentResult.ERROR
    assert not hasattr(received, "transaction_reference")
    assert error_record.log == "LOG-02"
    assert error_record.error_code == errors.PAYMENT_SERVICE_ERROR
    assert error_record.levelno == logging.ERROR


# trace: FR-031, NFR-SC-06
def test_payment_logs_never_contain_forbidden_fields(db, capture_logs):
    """NFR-SC-06: ログにパスワード・メールアドレス・氏名・住所・電話番号を出力しない.

    実際に出力される1行（LOG-06 の JSON Lines）を本番の整形器で生成して判定する。
    LogRecord の属性ではなく出力結果を見るため、テスト実行環境が LogRecord へ
    付与する属性の違いに影響されない。
    """
    records = capture_logs("minicommerce.payment")
    request_payment(a_request())

    formatter = JsonLinesFormatter()
    allowed = {
        # 整形器が常に出力する項目
        "timestamp",
        "level",
        "logger",
        "message",
        "request_id",
        # LOG-06 外部連携ログの項目
        "log",
        "event",
        "order_number",
        "amount",
        "currency",
        "result",
        "elapsed_ms",
        "transaction_reference",
    }
    forbidden_values = (
        "@example.test",
        "Verify2027pass",
        "検証 太郎",
        "検証市",
        "09012345678",
        "Bearer",
    )
    assert records
    for record in records:
        line = formatter.format(record)
        assert "\n" not in line  # NFR-OM-01 1行1イベント
        payload = json.loads(line)
        assert set(payload) <= allowed
        for value in forbidden_values:
            assert value not in line
