# trace: FR-031, NFR-EN-05, NFR-OM-11, NFR-SC-06, NFR-US-10
"""IF-01 決済要求（売上確定）integration cases (ITC-PAY-001 .. ITC-PAY-006).

Expected results: FR-031, IF-01-DAT-01..08, IF-01-EXC-01..05, IF-01-CON-01,
IF-01-PRF-04/05, IF-01-SEC-02/04, ERR-02/ERR-07 and AC-UC-007-001..019.
The connection target of the integration test is the mock payment service
inside this system (IF-01-TST-01); no real payment service exists.
"""

import socket
import time
from datetime import datetime

import pytest
from django.utils import timezone

from conftest import SHIPPING, Api, api_login
from core import constants
from core.models import OrderStatusHistory, PaymentRecord
from core.services import payment_gateway


# trace: FR-031
class MockRecorder:
    """Records every IF-01 request and lets the test choose the response."""

    def __init__(self, monkeypatch, response=None, delay=0.0):
        self.requests = []
        self.durations = []
        self.response = response
        self.delay = delay
        self.original = payment_gateway._mock_service
        monkeypatch.setattr(payment_gateway, "_mock_service", self)

    def __call__(self, request):
        self.requests.append(request)
        started = time.monotonic()
        if self.delay:
            time.sleep(self.delay)
        response = self.response(request) if callable(self.response) else self.original(request)
        self.durations.append(time.monotonic() - started)
        return response


# trace: FR-031
def _order(factory, buyer, sku, quantity=2):
    return factory.order(buyer, lines=[(sku, quantity)])


# trace: FR-031, NFR-EN-05, NFR-SC-06
@pytest.mark.django_db
def test_itc_pay_001_request_content_and_reference(factory, monkeypatch):
    """ITC-PAY-001 決済要求の内容・応答時間・取引参照番号 (IF-01-DAT, IF-01-PRF-04)."""
    sku = factory.sku(price=2500, stock_quantity=10)
    buyer = factory.buyer(email="pay.content@example.test", name="検証 花子")
    order = _order(factory, buyer, sku)
    recorder = MockRecorder(monkeypatch)
    client = api_login(buyer.email)

    opened = []
    original_connect = socket.socket.connect

    def recording_connect(self, address):
        opened.append(address)
        return original_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", recording_connect)
    response = client.post(f"/api/orders/{order.id}/payment", {"instruction": "approve"})
    monkeypatch.undo()

    assert response.status_code == 200
    assert len(recorder.requests) == 1
    request = recorder.requests[0]
    assert request.order_number == order.order_number
    assert request.amount == order.total_amount
    assert request.currency == "JPY"
    assert request.instruction == constants.PaymentInstruction.APPROVE
    payload = repr(request)
    for personal in (buyer.email, buyer.name, SHIPPING["address1"], SHIPPING["phone_number"]):
        assert personal not in payload  # IF-01-SEC-04 個人情報を含めない
    assert recorder.durations[0] < 1.0  # IF-01-PRF-04 模擬機能の応答は1秒以内
    # XCN-02: 外部ネットワークへ接続しない（開いた接続は試験データベースのみ）
    assert all(address[1] == 5432 for address in opened), opened

    record = PaymentRecord.objects.get(order=order)
    assert record.result == constants.PaymentResult.APPROVED
    assert record.amount == order.total_amount
    body = record.transaction_reference[len("MOCK-"):]
    assert record.transaction_reference.startswith("MOCK-")
    assert len(body) == 16 and body.isalnum() and body.isascii()
    order.refresh_from_db()
    assert order.status == constants.OrderStatus.PAID


# trace: FR-031
@pytest.mark.django_db
def test_itc_pay_002_declined(factory, monkeypatch):
    """ITC-PAY-002 否認では注文受付のまま否認の決済記録が残る (IF-01-EXC-01)."""
    sku = factory.sku(price=2500, stock_quantity=10)
    buyer = factory.buyer(email="pay.declined@example.test")
    order = _order(factory, buyer, sku)
    recorder = MockRecorder(monkeypatch)
    client = api_login(buyer.email)

    response = client.post(f"/api/orders/{order.id}/payment", {"instruction": "decline"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PAYMENT_DECLINED"
    assert len(recorder.requests) == 1
    assert recorder.requests[0].instruction == constants.PaymentInstruction.DECLINE

    order.refresh_from_db()
    sku.refresh_from_db()
    assert order.status == constants.OrderStatus.CREATED and order.paid_at is None
    assert sku.stock_quantity == 10
    records = list(PaymentRecord.objects.filter(order=order))
    assert len(records) == 1 and records[0].result == constants.PaymentResult.DECLINED
    assert OrderStatusHistory.objects.filter(order=order).count() == 1


# trace: FR-031
@pytest.mark.django_db
def test_itc_pay_003_timeout(factory, monkeypatch):
    """ITC-PAY-003 10秒を超える応答は外部連携エラーとなる (IF-01-EXC-02, IF-01-PRF-05)."""
    sku = factory.sku(price=2500, stock_quantity=10)
    buyer = factory.buyer(email="pay.timeout@example.test")
    order = _order(factory, buyer, sku)
    recorder = MockRecorder(monkeypatch, delay=10.05)
    client = api_login(buyer.email)

    response = client.post(f"/api/orders/{order.id}/payment", {"instruction": "approve"})
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "PAYMENT_SERVICE_ERROR"
    assert len(recorder.requests) == 1  # 自動再送しない

    order.refresh_from_db()
    sku.refresh_from_db()
    assert order.status == constants.OrderStatus.CREATED and order.paid_at is None
    assert sku.stock_quantity == 10
    records = list(PaymentRecord.objects.filter(order=order))
    assert len(records) == 1 and records[0].result == constants.PaymentResult.ERROR
    assert records[0].transaction_reference == ""
    assert OrderStatusHistory.objects.filter(order=order).count() == 1


# trace: FR-031
@pytest.mark.django_db
def test_itc_pay_004_malformed_response(factory, monkeypatch):
    """ITC-PAY-004 応答不正は外部連携エラーとなる (IF-01-EXC-04)."""
    sku = factory.sku(price=2500, stock_quantity=10)
    buyer = factory.buyer(email="pay.malformed@example.test")
    unknown_result = _order(factory, buyer, sku)
    bad_reference = _order(factory, buyer, sku)
    client = api_login(buyer.email)

    recorder = MockRecorder(
        monkeypatch,
        response=lambda request: payment_gateway.PaymentResponse(
            result="unknown", transaction_reference=None, decline_reason=None,
            processed_at=timezone.now(),
        ),
    )
    first = client.post(f"/api/orders/{unknown_result.id}/payment", {"instruction": "approve"})
    assert first.status_code == 502
    assert first.json()["error"]["code"] == "PAYMENT_SERVICE_ERROR"

    recorder.response = lambda request: payment_gateway.PaymentResponse(
        result=constants.PaymentResult.APPROVED,
        transaction_reference="MOCK-123",
        decline_reason=None,
        processed_at=timezone.now(),
    )
    second = client.post(f"/api/orders/{bad_reference.id}/payment", {"instruction": "approve"})
    assert second.status_code == 502
    assert second.json()["error"]["code"] == "PAYMENT_SERVICE_ERROR"

    for order in (unknown_result, bad_reference):
        order.refresh_from_db()
        assert order.status == constants.OrderStatus.CREATED
        records = list(PaymentRecord.objects.filter(order=order))
        assert len(records) == 1 and records[0].result == constants.PaymentResult.ERROR
        assert records[0].transaction_reference == ""


# trace: FR-031, NFR-US-10
@pytest.mark.django_db
def test_itc_pay_005_no_auto_retry(factory, monkeypatch):
    """ITC-PAY-005 自動再送せず、再実行は新たな支払として扱う (IF-01-CON-01, RSP-05)."""
    sku = factory.sku(price=2500, stock_quantity=10)
    buyer = factory.buyer(email="pay.retry@example.test")
    order = _order(factory, buyer, sku)
    recorder = MockRecorder(monkeypatch)
    client = api_login(buyer.email)

    declined = client.post(f"/api/orders/{order.id}/payment", {"instruction": "decline"})
    assert declined.status_code == 409 and len(recorder.requests) == 1

    recorder.response = lambda request: payment_gateway.PaymentResponse(
        result="unknown", transaction_reference=None, decline_reason=None,
        processed_at=timezone.now(),
    )
    failed = client.post(f"/api/orders/{order.id}/payment", {"instruction": "approve"})
    assert failed.status_code == 502 and len(recorder.requests) == 2

    recorder.response = None
    approved = client.post(f"/api/orders/{order.id}/payment", {"instruction": "approve"})
    assert approved.status_code == 200 and len(recorder.requests) == 3

    order.refresh_from_db()
    assert order.status == constants.OrderStatus.PAID
    results = list(
        PaymentRecord.objects.filter(order=order).order_by("id").values_list("result", flat=True)
    )
    assert results == [
        constants.PaymentResult.DECLINED,
        constants.PaymentResult.ERROR,
        constants.PaymentResult.APPROVED,
    ]


# trace: FR-031
@pytest.mark.django_db
def test_itc_pay_006_payment_guards(factory, monkeypatch):
    """ITC-PAY-006 IF-01 を起動しない条件 (IF-01-TRG-01, IF-01-SEC-02, CMN-14)."""
    sku = factory.sku(price=2500, stock_quantity=10)
    buyer = factory.buyer(email="pay.guard@example.test")
    other = factory.buyer(email="pay.guard.other@example.test")
    admin = factory.admin(email="pay.guard.admin@example.test")
    created = _order(factory, buyer, sku)
    paid = factory.order(buyer, lines=[(sku, 1)], status=constants.OrderStatus.PAID)
    others_order = factory.order(other, lines=[(sku, 1)])

    recorder = MockRecorder(monkeypatch)
    client = api_login(buyer.email)
    admin_client = api_login(admin.email)

    anonymous = Api().post(f"/api/orders/{created.id}/payment", {"instruction": "approve"})
    by_admin = admin_client.post(f"/api/orders/{created.id}/payment", {"instruction": "approve"})
    foreign = client.post(f"/api/orders/{others_order.id}/payment", {"instruction": "approve"})
    wrong_state = client.post(f"/api/orders/{paid.id}/payment", {"instruction": "approve"})
    bad_input = client.post(f"/api/orders/{created.id}/payment", {"instruction": "APPROVE_NOW"})

    assert anonymous.status_code == 401
    assert by_admin.status_code == 403
    assert foreign.status_code == 404
    assert wrong_state.status_code == 409
    assert wrong_state.json()["error"]["context"]["order_status"] == constants.OrderStatus.PAID
    assert bad_input.status_code == 400
    assert bad_input.json()["error"]["details"][0]["field"] == "instruction"

    assert recorder.requests == []  # IF-01 は一度も起動しない
    assert PaymentRecord.objects.count() == 0
