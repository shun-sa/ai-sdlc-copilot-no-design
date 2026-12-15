# trace: FR-030, FR-031, FR-032, FR-033, FR-034, FR-026, IFR-001, NFR-OM-06, NFR-OM-18, NFR-SC-24, NFR-SC-23, DR-010
# trace: DR-011, DR-012, DR-013, DR-014, NFR-LG-09, NFR-SC-03
"""Unit tests of buyer orders: FR-030 注文確定, FR-031 支払（模擬決済, IFR-001）, FR-032 注文履歴一覧照会,
FR-033 注文詳細照会, FR-034 注文キャンセル (service, Web API, screens SCR-006 .. SCR-010)."""

import threading
from datetime import datetime

import pytest
from django.db import DatabaseError

from cart.models import Cart, CartItem
from catalog.models import StockUnit
from core.clock import JST
from core.errors import BusinessError, NotFound, PaymentServiceError, ValidationFailed
from orders import payment_gateway, services
from orders.models import Order, OrderItem, OrderStatusHistory, PaymentRecord, ShippingAddress
from tests.unit.conftest import VALID_SHIPPING

pytestmark = pytest.mark.django_db


# trace: FR-030
def _sent_requests():
    return list(payment_gateway.MockPaymentGateway.received_requests)


# trace: FR-031
@pytest.fixture(autouse=True)
def _fresh_mock_payment_service():
    """The in-system mock keeps the received requests per process; start each test from an empty record."""
    payment_gateway.MockPaymentGateway.received_requests.clear()
    yield


# trace: FR-030, FR-026
def test_confirm_order_allocates_stock_and_records_the_order(make, api_as, clock_at):
    """[FR-030, FR-026] normal-case:
    注文確定で注文（PO-+8桁、注文受付、確定時刻）、確定時点の明細・金額・クーポン、配送先、履歴1件を登録し在庫を引当
    て、カートを注文済にする
    """
    clock_at("2027-04-01T10:00:00.800+09:00")
    buyer = make.buyer()
    first = make.unit(price=1850, stock=5, spec_name="赤")
    second = make.unit(price=1000, stock=2, spec_name="青")
    coupon = make.coupon(code="TEN", discount_type="percentage", value=10)
    make.cart(buyer, [(first, 3), (second, 2)], coupon=coupon)
    response = api_as(buyer).post("/api/orders", {**VALID_SHIPPING, "address2": "  "}, format="json")
    assert response.status_code == 201
    data = response.json()
    order = Order.objects.get(pk=data["order_id"])
    assert order.order_number == "PO-00000001" and order.status == "created"
    assert order.ordered_at == datetime(2027, 4, 1, 10, 0, 0, tzinfo=JST)
    assert data["ordered_at"] == "2027-04-01T10:00:00+09:00" and data["paid_at"] is None
    assert data["amounts"] == {
        "subtotal": 7550,
        "discount_amount": 755,
        "discounted_subtotal": 6795,
        "shipping_fee": 0,
        "tax_amount": 679,
        "total": 7474,
    }
    assert data["coupon"] == {"coupon_code": "TEN", "discount_type": "percentage", "discount_value": 10}
    assert [(i["sku"], i["spec_name"], i["unit_price"], i["quantity"], i["line_amount"]) for i in data["items"]] == [
        (first.sku, "赤", 1850, 3, 5550),
        (second.sku, "青", 1000, 2, 2000),
    ]
    assert data["shipping_address"] == {
        "recipient_name": "受取 太郎",
        "postal_code": "1234567",
        "prefecture_code": "13",
        "prefecture_name": "東京都",
        "address1": "千代田区千代田1-1",
        "address2": None,
        "phone_number": "0312345678",
    }
    assert data["status_history"] == [
        {"from_status": None, "to_status": "created", "changed_at": "2027-04-01T10:00:00+09:00", "actor_role": "buyer"}
    ]
    assert "payments" not in data and "buyer" not in data
    assert data["can_pay"] is True and data["can_cancel"] is True
    assert sorted(StockUnit.objects.values_list("stock_quantity", flat=True)) == [0, 2]
    cart = Cart.objects.get(buyer=buyer)
    assert cart.status == "ordered" and cart.ordered_at == order.ordered_at
    assert not Cart.objects.filter(buyer=buyer, status="active").exists()
    second_order = make.order(make.buyer(), [(make.unit(), 1)])
    assert second_order.order_number == "PO-00000002"


# trace: FR-030
def test_confirm_order_reports_every_shipping_item(make):
    """[FR-030] invalid-input:
    E-030-03 配送先の未入力を全項目まとめて通知し、カートの判定より先に行う（カート空でも入力エラー）
    """
    buyer = make.buyer()
    with pytest.raises(ValidationFailed) as raised:
        services.confirm_order(buyer, {})
    assert [d["field"] for d in raised.value.details] == [
        "recipient_name",
        "postal_code",
        "prefecture_code",
        "address1",
        "phone_number",
    ]


# trace: FR-030, NFR-LG-09
@pytest.mark.parametrize(
    ("field", "value", "ok"),
    [
        ("recipient_name", "あ" * 50, True),
        ("recipient_name", "あ" * 51, False),
        ("postal_code", "1234567", True),
        ("postal_code", " 123-4567 ", True),
        ("postal_code", "12345678", False),
        ("postal_code", "1234-567", False),
        ("postal_code", "１２３４５６７", False),
        ("prefecture_code", "01", True),
        ("prefecture_code", "47", True),
        ("prefecture_code", "00", False),
        ("prefecture_code", "48", False),
        ("address1", "あ" * 100, True),
        ("address1", "あ" * 101, False),
        ("address2", "あ" * 100, True),
        ("address2", "あ" * 101, False),
        ("phone_number", "0312345678", True),
        ("phone_number", "090-1234-5678", True),
        ("phone_number", "031234567", False),
        ("phone_number", "090123456789", False),
        ("phone_number", "03-ABCD-5678", False),
        ("phone_number", "03 1234 5678", False),
    ],
)
def test_shipping_address_boundaries(field, value, ok):
    """[FR-030, NFR-LG-09] boundary-value:
    受取人1〜50文字、郵便番号7桁/3-4桁、47都道府県（JIS X 0401）、住所1 1〜100・住所2 0〜100文字、電話番号は数字とハ
    イフンで数字10〜11桁
    """
    data = {**VALID_SHIPPING, field: value}
    if ok:
        normalized = services.validate_shipping(data)
        assert len(normalized["postal_code"]) == 7 and normalized["phone_number"].isdigit()
    else:
        with pytest.raises(ValidationFailed) as raised:
            services.validate_shipping(data)
        assert [d["field"] for d in raised.value.details] == [field]


# trace: FR-030
def test_confirm_order_requires_cart_items(make, api_as):
    """[FR-030] invalid-input: E-030-04 利用中カートがない・明細0件の場合は409 CART_EMPTYで注文を作らない"""
    buyer = make.buyer()
    client = api_as(buyer)
    assert client.post("/api/orders", VALID_SHIPPING, format="json").json()["error"]["code"] == "CART_EMPTY"
    make.cart(buyer, [])
    response = client.post("/api/orders", VALID_SHIPPING, format="json")
    assert response.status_code == 409 and response.json()["error"]["code"] == "CART_EMPTY"
    assert Order.objects.count() == 0


# trace: FR-030
def test_confirm_order_rechecks_publication_limit_coupon_and_stock_in_order(make, clock_at):
    """[FR-030] invalid-input:
    E-030-05〜10 非公開→数量上限→クーポン期間前/終了/最低購入金額→在庫不足（不足の全明細）の順に再判定し、在庫・カー
    トを変更しない
    """
    clock_at("2027-04-01T10:00:00+09:00")
    buyer = make.buyer()
    hidden_product = make.product(published=False)
    hidden = make.unit(hidden_product, stock=50)
    many = make.unit(stock=50)
    short_a = make.unit(stock=1)
    short_b = make.unit(stock=0)
    coupon = make.coupon(code="LATER", valid_from="2027-04-01T10:00:01+09:00")
    cart = make.cart(buyer, [(hidden, 1), (many, 11), (short_a, 2), (short_b, 1)], coupon=coupon)

    def attempt():
        with pytest.raises(BusinessError) as raised:
            services.confirm_order(buyer, dict(VALID_SHIPPING))
        return raised.value

    error = attempt()
    assert (error.code, error.context) == ("PRODUCT_NOT_AVAILABLE", {"stock_unit_ids": [hidden.pk]})
    hidden_product.is_published = True
    hidden_product.save()
    error = attempt()
    assert error.code == "QUANTITY_LIMIT_EXCEEDED" and error.context["stock_unit_id"] == many.pk
    assert error.context["current_quantity"] == 11 and error.context["limit"] == 10
    CartItem.objects.filter(stock_unit=many).update(quantity=10)
    assert attempt().code == "COUPON_NOT_YET_VALID"
    coupon.valid_from = datetime(2027, 1, 1, tzinfo=JST)
    coupon.valid_to = datetime(2027, 4, 1, 9, 59, 59, tzinfo=JST)
    coupon.save()
    error = attempt()
    assert error.code == "COUPON_EXPIRED" and error.context["valid_to"] == "2027-04-01T09:59:59+09:00"
    coupon.valid_to = datetime(2027, 12, 31, tzinfo=JST)
    coupon.min_purchase_amount = 10**6
    coupon.save()
    error = attempt()
    assert error.code == "COUPON_MIN_PURCHASE_NOT_MET" and error.context["min_purchase_amount"] == 10**6
    cart.coupon = None
    cart.save()
    error = attempt()
    assert error.code == "INSUFFICIENT_STOCK"
    assert [(i["stock_unit_id"], i["requested_quantity"], i["stock_quantity"]) for i in error.context["items"]] == [
        (short_a.pk, 2, 1),
        (short_b.pk, 1, 0),
    ]
    assert sorted(StockUnit.objects.values_list("stock_quantity", flat=True)) == [0, 1, 50, 50]
    assert Order.objects.count() == 0 and Cart.objects.get().status == "active"


# trace: FR-030, NFR-OM-06
def test_injected_fault_during_confirmation_rolls_everything_back(make, api_as, settings):
    """[FR-030, NFR-OM-06] exception:
    E-030-11 試験用状態(3)で注文確定途中に障害を発生させると500 SYSTEM_ERRORとし、在庫引当・注文登録を含め全変更を取
    り消す
    """
    from core import testhooks

    buyer = make.buyer()
    unit = make.unit(stock=3)
    make.cart(buyer, [(unit, 2)])
    testhooks.set_state(fail_order_confirmation=True)
    response = api_as(buyer).post("/api/orders", VALID_SHIPPING, format="json")
    assert response.status_code == 500 and response.json()["error"]["code"] == "SYSTEM_ERROR"
    unit.refresh_from_db()
    assert unit.stock_quantity == 3
    assert Order.objects.count() == 0 and OrderItem.objects.count() == 0
    assert Cart.objects.get(buyer=buyer).status == "active"


# trace: FR-030
def test_database_failure_while_registering_items_leaves_no_partial_order(make, monkeypatch):
    """[FR-030] exception:
    E-030-11 注文明細の登録中にDB障害が起きた場合は例外を伝播し、在庫・注文・カートを処理前の状態に戻す（Mockで障害
    を再現）
    """
    buyer = make.buyer()
    unit = make.unit(stock=3)
    make.cart(buyer, [(unit, 1)])

    def broken(**kwargs):
        raise DatabaseError("simulated")

    monkeypatch.setattr(OrderItem.objects, "create", broken)
    with pytest.raises(DatabaseError):
        services.confirm_order(buyer, dict(VALID_SHIPPING))
    unit.refresh_from_db()
    assert unit.stock_quantity == 3 and Order.objects.count() == 0 and ShippingAddress.objects.count() == 0


# trace: FR-031, IFR-001, NFR-SC-24
def test_payment_approval_marks_order_paid(make, api_as, clock_at):
    """[FR-031, IFR-001, NFR-SC-24] normal-case:
    承認で決済記録（承認・取引参照MOCK-16桁・合計）を登録し支払済・支払日時・履歴を記録。決済要求は注文番号・金額・
    通貨・指示のみ
    """
    clock_at("2027-04-01T11:00:00+09:00")
    buyer = make.buyer()
    order = make.order(buyer, [(make.unit(price=2000), 1)])
    before = len(_sent_requests())
    response = api_as(buyer).post(f"/api/orders/{order.pk}/payment", {}, format="json")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "paid" and data["paid_at"] == "2027-04-01T11:00:00+09:00"
    assert data["can_pay"] is False and data["can_cancel"] is True and "payments" not in data
    assert [h["to_status"] for h in data["status_history"]] == ["created", "paid"]
    record = PaymentRecord.objects.get(order=order)
    assert record.result == "approved" and record.amount == order.total == 2750
    assert record.transaction_ref.startswith("MOCK-") and len(record.transaction_ref) == 21
    sent = _sent_requests()[before:]
    assert len(sent) == 1
    assert (sent[0].order_number, sent[0].amount, sent[0].currency, sent[0].instruction) == (
        order.order_number,
        2750,
        "JPY",
        "approve",
    )
    assert set(sent[0].__dataclass_fields__) == {"order_number", "amount", "currency", "instruction"}


# trace: FR-031
@pytest.mark.parametrize("instruction", [None, "", "  ", "approve"])
def test_omitted_instruction_means_approve(instruction):
    """[FR-031] normal-case: 模擬決済指示の省略（未指定・空・空白のみ）は承認"""
    assert services.validate_instruction(instruction) == "approve"
    assert services.validate_instruction("decline") == "decline"


# trace: FR-031
@pytest.mark.parametrize("instruction", ["maybe", "APPROVE", 1, True])
def test_invalid_instruction_is_input_error_before_existence(make, api_as, instruction):
    """[FR-031] invalid-input:
    E-031-03 承認・否認以外の指示は入力エラー(400)で、注文の存在判定より先に行い決済要求を送らない
    """
    buyer = make.buyer()
    before = len(_sent_requests())
    response = api_as(buyer).post("/api/orders/999999/payment", {"mock_instruction": instruction}, format="json")
    assert response.status_code == 400
    assert response.json()["error"]["details"][0]["field"] == "mock_instruction"
    assert len(_sent_requests()) == before


# trace: FR-031
def test_declined_payment_keeps_order_created(make, api_as):
    """[FR-031] exception:
    E-031-06 否認は409 PAYMENT_DECLINEDで、否認の決済記録を残し、注文は注文受付のまま（支払日時・履歴・在庫を変更し
    ない）
    """
    buyer = make.buyer()
    order = make.order(buyer, [(make.unit(), 1)])
    response = api_as(buyer).post(f"/api/orders/{order.pk}/payment", {"mock_instruction": "decline"}, format="json")
    assert response.status_code == 409 and response.json()["error"]["code"] == "PAYMENT_DECLINED"
    assert response.json()["error"]["context"] == {}
    order.refresh_from_db()
    assert order.status == "created" and order.paid_at is None
    assert list(PaymentRecord.objects.values_list("result", "transaction_ref")) == [("declined", None)]
    assert OrderStatusHistory.objects.filter(order=order).count() == 1
    retry = api_as(buyer).post(f"/api/orders/{order.pk}/payment", {"mock_instruction": "approve"}, format="json")
    assert retry.status_code == 200


# trace: FR-031, IFR-001, NFR-OM-06
@pytest.mark.parametrize(
    "fault",
    [
        "connection_error",
        "invalid_result",
        "approved_missing_reference",
        "approved_invalid_reference",
        "missing_result",
        "missing_processed_at",
        "declined_missing_reason",
    ],
)
def test_payment_link_errors_keep_order_created(make, api_as, app_logs, fault):
    """[FR-031, IFR-001, NFR-OM-06] exception:
    E-031-07 接続不可・応答不正は502 PAYMENT_SERVICE_ERROR、連携エラーの決済記録を残し注文受付のまま、LOG-02に記録（
    自動再送しない）
    """
    from core import testhooks

    buyer = make.buyer()
    order = make.order(buyer, [(make.unit(), 1)])
    testhooks.set_state(payment_fault=fault)
    before = len(_sent_requests())
    response = api_as(buyer).post(f"/api/orders/{order.pk}/payment", {}, format="json")
    assert response.status_code == 502 and response.json()["error"]["code"] == "PAYMENT_SERVICE_ERROR"
    assert len(_sent_requests()) == before + 1
    order.refresh_from_db()
    assert order.status == "created"
    assert list(PaymentRecord.objects.values_list("result", flat=True)) == ["error"]
    assert any(line.get("error_type") == "payment_service_error" for line in app_logs.lines())


# trace: FR-031, IFR-001
def test_payment_without_answer_within_timeout_is_link_error(make, monkeypatch, settings):
    """[FR-031, IFR-001] exception:
    E-031-07 決済要求から待ち上限内に結果を受信しない場合は連携エラー（応答待ちを打ち切り、再送しない）。Mockで応答
    しない決済サービスを再現
    """
    release = threading.Event()
    calls = []

    class SilentGateway:
        def send(self, request):
            calls.append(request)
            release.wait(5)
            return {
                "result": "approved",
                "transaction_ref": "MOCK-" + "A" * 16,
                "processed_at": "2027-04-01T10:00:00+09:00",
            }

    buyer = make.buyer()
    order = make.order(buyer, [(make.unit(), 1)])
    settings.PAYMENT_RESPONSE_TIMEOUT_SECONDS = 0.05
    monkeypatch.setattr(payment_gateway, "get_gateway", SilentGateway)
    try:
        with pytest.raises(PaymentServiceError):
            services.pay_order(buyer, order.pk, "approve")
    finally:
        release.set()
    assert len(calls) == 1
    order.refresh_from_db()
    assert order.status == "created" and PaymentRecord.objects.get().result == "error"


# trace: FR-031, IFR-001
@pytest.mark.parametrize(
    ("response", "result"),
    [
        (
            {
                "result": "approved",
                "transaction_ref": "MOCK-ABCDEFGHijklmn12",
                "processed_at": "2027-04-01T10:00:00.5+09:00",
            },
            "approved",
        ),
        ({"result": "declined", "decline_reason": "DECLINED", "processed_at": "2027-04-01T10:00:00+09:00"}, "declined"),
        ({"result": "declined", "decline_reason": "", "processed_at": "2027-04-01T10:00:00+09:00"}, "error"),
        ({"result": "approved", "transaction_ref": "MOCK-SHORT", "processed_at": "2027-04-01T10:00:00+09:00"}, "error"),
        ({"result": "approved", "transaction_ref": "MOCK-ABCDEFGHijklmn12", "processed_at": "yesterday"}, "error"),
        ({"result": "approved", "transaction_ref": "MOCK-ABCDEFGHijklmn12", "processed_at": 12}, "error"),
        ({"result": "pending", "processed_at": "2027-04-01T10:00:00+09:00"}, "error"),
        (["approved"], "error"),
    ],
)
def test_payment_response_validation(response, result):
    """[FR-031, IFR-001] invalid-input:
    IF-01-EXC-04 承認は取引参照MOCK-+16桁と処理日時、否認は理由と処理日時が必要。それ以外は応答不正（連携エラー）
    """
    outcome = payment_gateway.interpret_response(response)
    assert outcome.result == result
    if result == "approved":
        assert outcome.processed_at == datetime(2027, 4, 1, 10, 0, tzinfo=JST)
        assert outcome.transaction_ref == "MOCK-ABCDEFGHijklmn12"
    if result == "error":
        assert outcome.transaction_ref is None


# trace: FR-031, NFR-OM-06
def test_mock_payment_delay_is_applied(make, settings):
    """[FR-031, NFR-OM-06] normal-case: 試験用状態(2)で模擬決済の応答を遅延させ、待ち上限内なら承認として処理される"""
    from core import testhooks

    testhooks.set_state(payment_delay_seconds=0.01)
    outcome = payment_gateway.request_payment("PO-00000099", 1100, "approve")
    assert outcome.result == "approved"


# trace: FR-031
def test_payment_target_must_be_own_created_order(make, api_as):
    """[FR-031] security:
    E-031-04/05 他人の注文・存在しない注文は404、注文受付以外は409 INVALID_ORDER_STATUS（現在の状態）。いずれも決済
    要求を送らない
    """
    owner, other = make.buyer(), make.buyer()
    order = make.order(owner, [(make.unit(), 1)])
    before = len(_sent_requests())
    for identifier in (order.pk, 999999, "abc"):
        assert api_as(other).post(f"/api/orders/{identifier}/payment", {}, format="json").status_code == 404
    services.pay_order(owner, order.pk, "approve")
    sent_after_paying = len(_sent_requests())
    again = api_as(owner).post(f"/api/orders/{order.pk}/payment", {}, format="json")
    assert again.status_code == 409
    assert again.json()["error"] == {
        **again.json()["error"],
        "code": "INVALID_ORDER_STATUS",
        "context": {"current_status": "paid"},
    }
    assert len(_sent_requests()) == sent_after_paying == before + 1
    assert PaymentRecord.objects.filter(order=order).count() == 1


# trace: NFR-OM-18, FR-031
def test_all_logs_of_one_payment_request_share_the_request_identifier(make, api_as, app_logs):
    """[NFR-OM-18, FR-031] normal-case:
    支払要求に関するLOG-01・LOG-03・LOG-06を要求の識別子で漏れなく抽出でき、決済要求・応答のログに注文番号・金額・結
    果を記録
    """
    buyer = make.buyer()
    order = make.order(buyer, [(make.unit(price=1000), 1)])
    request_id = "1b4e28ba-2fa1-4d2a-883f-0016d3cca427"
    api_as(buyer).post(f"/api/orders/{order.pk}/payment", {}, format="json", HTTP_X_REQUEST_ID=request_id)
    lines = [line for line in app_logs.lines() if line["request_id"] == request_id]
    types = {line["log_type"] for line in lines}
    assert {"application", "access", "external"} <= types
    external = [line for line in lines if line["log_type"] == "external"]
    assert [line["direction"] for line in external] == ["request", "response"]
    assert external[1]["result"] == "approved" and external[1]["order_number"] == order.order_number
    assert external[0]["amount"] == 1650 and external[0]["currency"] == "JPY"
    assert buyer.email not in app_logs.text() and "受取" not in app_logs.text()


# trace: FR-032
def test_order_history_lists_own_orders_newest_first(make, api_as, clock_at):
    """[FR-032] normal-case:
    注文履歴は自分の注文だけを注文日時降順・同値は注文番号降順で、注文番号・日時・状態・合計・合計点数を返す
    """
    buyer, other = make.buyer(), make.buyer()
    clock_at("2027-04-01T10:00:00+09:00")
    first = make.order(buyer, [(make.unit(), 2), (make.unit(), 1)])
    same_time = make.order(make.buyer(), [(make.unit(), 1)])
    clock_at("2027-04-02T10:00:00+09:00")
    second = make.order(buyer, [(make.unit(), 1)])
    make.order(other, [(make.unit(), 1)])
    Order.objects.filter(pk=same_time.pk).update(buyer=buyer)
    data = api_as(buyer).get("/api/orders").json()
    assert [row["order_number"] for row in data["results"]] == [
        second.order_number,
        same_time.order_number,
        first.order_number,
    ]
    assert data["results"][2] == {
        "order_id": first.pk,
        "order_number": first.order_number,
        "ordered_at": "2027-04-01T10:00:00+09:00",
        "status": "created",
        "total": first.total,
        "total_quantity": 3,
    }
    assert data["page_size"] == 20 and data["total_count"] == 3


# trace: FR-032
def test_order_history_paging_and_input_error(make, api_as):
    """[FR-032] boundary-value: CMN-35 20件ごとに分割し、ページ番号が整数でない・1未満は400"""
    buyer = make.buyer()
    for _ in range(21):
        make.order(buyer, [(make.unit(), 1)])
    client = api_as(buyer)
    assert len(client.get("/api/orders", {"page": 2}).json()["results"]) == 1
    assert client.get("/api/orders", {"page": 3}).json()["results"] == []
    assert client.get("/api/orders", {"page": "0"}).status_code == 400
    assert client.get("/api/orders", {"page": "x"}).json()["error"]["details"][0]["field"] == "page"


# trace: FR-033, NFR-SC-24
def test_order_detail_for_buyer_hides_payment_records(make, api_as):
    """[FR-033, NFR-SC-24] security:
    購入者の注文詳細に決済記録・実行者の利用者IDを含めず、他の購入者の注文・存在しない注文は404（区別しない）
    """
    owner, other = make.buyer(), make.buyer()
    order = make.paid_order(owner, [(make.unit(), 1)])
    data = api_as(owner).get(f"/api/orders/{order.pk}").json()
    assert data["status"] == "paid" and "payments" not in data
    assert all("actor_user_id" not in row for row in data["status_history"])
    assert [row["actor_role"] for row in data["status_history"]] == ["buyer", "buyer"]
    bodies = [api_as(other).get(f"/api/orders/{identifier}").json() for identifier in (order.pk, 999999, "x")]
    assert all(body == bodies[0] for body in bodies) and bodies[0]["error"]["code"] == "NOT_FOUND"


# trace: FR-034
@pytest.mark.parametrize("paid", [False, True])
def test_buyer_cancellation_returns_stock(make, api_as, clock_at, paid):
    """[FR-034] normal-case:
    注文受付・支払済の注文をキャンセル済にし、在庫数量を明細数量だけ戻し、履歴を記録。決済記録は変更しない
    """
    buyer = make.buyer()
    unit = make.unit(stock=5)
    order = make.paid_order(buyer, [(unit, 2)]) if paid else make.order(buyer, [(unit, 2)])
    clock_at("2027-04-03T09:00:00+09:00")
    response = api_as(buyer).post(f"/api/orders/{order.pk}/cancel")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "cancelled" and data["cancelled_at"] == "2027-04-03T09:00:00+09:00"
    assert data["can_cancel"] is False and data["can_pay"] is False
    assert data["status_history"][-1] == {
        "from_status": "paid" if paid else "created",
        "to_status": "cancelled",
        "changed_at": "2027-04-03T09:00:00+09:00",
        "actor_role": "buyer",
    }
    unit.refresh_from_db()
    assert unit.stock_quantity == 5
    assert PaymentRecord.objects.filter(order=order).count() == (1 if paid else 0)


# trace: FR-034
def test_buyer_cannot_cancel_shipped_or_others_orders(make, api_as):
    """[FR-034] invalid-input:
    E-034-03/04 他人・存在しない注文は404、出荷済・キャンセル済は409 INVALID_ORDER_STATUSで在庫を戻さない
    """
    owner, other, admin = make.buyer(), make.buyer(), make.admin()
    unit = make.unit(stock=5)
    order = make.paid_order(owner, [(unit, 1)])
    assert api_as(other).post(f"/api/orders/{order.pk}/cancel").status_code == 404
    services.ship_order(admin, order.pk, "")
    response = api_as(owner).post(f"/api/orders/{order.pk}/cancel")
    assert response.status_code == 409 and response.json()["error"]["context"] == {"current_status": "shipped"}
    unit.refresh_from_db()
    assert unit.stock_quantity == 4
    cancelled = make.order(owner, [(make.unit(), 1)])
    services.cancel_by_buyer(owner, cancelled.pk)
    with pytest.raises(BusinessError):
        services.cancel_by_buyer(owner, cancelled.pk)


# trace: FR-030, FR-031, FR-032, FR-033, FR-034, NFR-SC-03
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/orders"),
        ("post", "/api/orders"),
        ("get", "/api/orders/1"),
        ("post", "/api/orders/1/payment"),
        ("post", "/api/orders/1/cancel"),
    ],
)
def test_order_api_is_for_buyers_only(make, api_as, anon_api, method, path):
    """[FR-030, FR-031, FR-032, FR-033, FR-034, NFR-SC-03] security: 購入者向け注文APIは未ログイン401、管理者403"""
    assert getattr(anon_api, method)(path).status_code == 401
    assert getattr(api_as(make.admin()), method)(path).status_code == 403


# trace: NFR-SC-23
def test_order_status_history_is_append_only(make):
    """[NFR-SC-23] security: 注文状態履歴は追記のみで、登録後に更新できない"""
    order = make.order(make.buyer(), [(make.unit(), 1)])
    history = OrderStatusHistory.objects.get(order=order)
    history.to_status = "paid"
    with pytest.raises(PermissionError):
        history.save()
    with pytest.raises(PermissionError):
        OrderStatusHistory.objects.filter(pk=history.pk).update(to_status="paid")


# trace: FR-030
def test_checkout_screen_shows_form_and_confirms(make, screen_as):
    """[FR-030] normal-case: SCR-006 受取人氏名の初期値は会員の氏名、確定でSCR-007（注文番号・合計）へ遷移する"""
    buyer = make.buyer(name="画面 太郎")
    make.cart(buyer, [(make.unit(price=1000), 1)])
    client = screen_as(buyer)
    page = client.get("/checkout/")
    assert page.status_code == 200 and page.context["form"]["recipient_name"] == "画面 太郎"
    assert len(page.context["prefectures"]) == 47
    done = client.post("/checkout/", VALID_SHIPPING)
    order = Order.objects.get()
    assert done["Location"] == f"/orders/{order.pk}/complete/"
    complete = client.get(done["Location"]).content.decode()
    assert order.order_number in complete and "1,650円" in complete


# trace: FR-030
def test_checkout_screen_errors(make, screen_as, clock_at):
    """[FR-030] invalid-input: SCR-006 入力エラーは項目別、業務エラーは理由と対象を表示、カート空はSCR-005へ戻す"""
    buyer = make.buyer()
    client = screen_as(buyer)
    hidden_product = make.product(name="終売品", published=False)
    hidden = make.unit(hidden_product, spec_name="赤")
    cart = make.cart(buyer, [(hidden, 1)])
    invalid = client.post("/checkout/", {**VALID_SHIPPING, "phone_number": "abc"})
    assert list(invalid.context["errors"]) == ["phone_number"]
    unavailable = client.post("/checkout/", VALID_SHIPPING)
    assert (
        unavailable.context["page_error"] == "販売を終了した商品がカートに含まれています。カートから削除してください。"
    )
    assert unavailable.context["error_list"] == ["終売品（赤）"]
    hidden_product.is_published = True
    hidden_product.save()
    CartItem.objects.filter(cart=cart).update(quantity=11)
    hidden.stock_quantity = 50
    hidden.save()
    limit = client.post("/checkout/", VALID_SHIPPING)
    assert limit.context["page_error"].startswith(
        "同じ規格は1注文につき10個までです（対象：終売品（赤）、カート内数量：11個）。"
    )
    CartItem.objects.filter(cart=cart).update(quantity=2)
    clock_at("2027-04-01T10:00:00+09:00")
    cart.coupon = make.coupon(valid_from="2027-05-01T00:00:00+09:00")
    cart.save()
    assert "有効期間の開始前" in client.post("/checkout/", VALID_SHIPPING).context["page_error"]
    cart.coupon = make.coupon(valid_to="2027-03-01T00:00:00+09:00")
    cart.save()
    assert "有効期間の終了" in client.post("/checkout/", VALID_SHIPPING).context["page_error"]
    cart.coupon = make.coupon(minimum=10**6)
    cart.save()
    assert "最低購入金額未満" in client.post("/checkout/", VALID_SHIPPING).context["page_error"]
    cart.coupon = None
    cart.save()
    hidden.stock_quantity = 1
    hidden.save()
    short = client.post("/checkout/", VALID_SHIPPING)
    assert short.context["error_list"] == [f"{hidden.sku}（現在の在庫数量：1個）"]
    CartItem.objects.all().delete()
    emptied = client.post("/checkout/", VALID_SHIPPING)
    assert emptied["Location"] == "/cart/"
    assert client.get("/checkout/")["Location"] == "/cart/"


# trace: FR-031, FR-033
def test_payment_screen(make, screen_as, app_logs):
    """[FR-031, FR-033] normal-case:
    SCR-008 注文受付だけ表示（既定は承認）、承認でSCR-010へ、否認・連携エラーは理由を表示（連携エラーはLOG-02）
    """
    from core import testhooks

    buyer = make.buyer()
    client = screen_as(buyer)
    order = make.order(buyer, [(make.unit(), 1)])
    page = client.get(f"/orders/{order.pk}/payment/")
    assert page.status_code == 200 and page.context["selected"] == "approve"
    declined = client.post(f"/orders/{order.pk}/payment/", {"mock_instruction": "decline"})
    assert (
        declined.context["page_error"]
        == "決済が承認されませんでした。お支払いは完了していません。再度お支払いください。"
    )
    testhooks.set_state(payment_fault="connection_error")
    failed = client.post(f"/orders/{order.pk}/payment/", {"mock_instruction": "approve"})
    assert failed.context["page_error"].startswith("決済サービスとの通信でエラーが発生しました。")
    assert any(line.get("error_type") == "payment_service_error" for line in app_logs.lines())
    testhooks.clear()
    paid = client.post(f"/orders/{order.pk}/payment/", {"mock_instruction": "approve"})
    assert paid["Location"] == f"/orders/{order.pk}/"
    assert "支払が完了しました。" in client.get(paid["Location"]).content.decode()
    again = client.get(f"/orders/{order.pk}/payment/")
    assert again["Location"] == f"/orders/{order.pk}/"
    assert "この注文は支払できません（現在の状態：支払済）。" in client.get(again["Location"]).content.decode()
    repost = client.post(f"/orders/{order.pk}/payment/", {"mock_instruction": "approve"})
    assert repost["Location"] == f"/orders/{order.pk}/"


# trace: FR-031
def test_payment_screen_input_error_is_judged_before_existence(make, screen_as):
    """[FR-031] invalid-input:
    SCR-008 指示未選択は入力エラー（入力値保持）。存在しない・他人の注文では注文情報を出さず入力エラーのみ。正しい指
    示で存在しない注文は404
    """
    buyer = make.buyer()
    client = screen_as(buyer)
    own = make.order(buyer, [(make.unit(), 1)])
    others = make.order(make.buyer(), [(make.unit(), 1)])
    missing = client.post(f"/orders/{own.pk}/payment/", {})
    assert missing.context["field_error"] == "模擬決済の結果を選択してください。"
    assert missing.context["order"]["order_number"] == own.order_number
    hidden = client.post(f"/orders/{others.pk}/payment/", {"mock_instruction": "x"})
    assert hidden.context["field_error"] and hidden.context["order"] == {"order_id": str(others.pk)}
    assert others.order_number not in hidden.content.decode()
    assert client.post(f"/orders/{others.pk}/payment/", {"mock_instruction": "approve"}).status_code == 404
    assert client.get(f"/orders/{others.pk}/payment/").status_code == 404


# trace: FR-032, FR-033
def test_order_history_and_detail_screens(make, screen_as):
    """[FR-032, FR-033] normal-case:
    SCR-009 注文履歴（入力エラーは検索条件エラー）、SCR-010 自分の注文詳細のみ表示（他人は404）
    """
    buyer = make.buyer()
    client = screen_as(buyer)
    order = make.order(buyer, [(make.unit(), 1)])
    history = client.get("/orders/")
    assert history.status_code == 200 and order.order_number in history.content.decode()
    assert (
        client.get("/orders/?page=0").context["search_error"]
        == "検索条件に誤りがあります。条件を指定し直してください。"
    )
    detail = client.get(f"/orders/{order.pk}/")
    assert detail.status_code == 200 and detail.context["order"]["order_number"] == order.order_number
    other = make.order(make.buyer(), [(make.unit(), 1)])
    assert client.get(f"/orders/{other.pk}/").status_code == 404
    assert client.get(f"/orders/{other.pk}/complete/").status_code == 404


# trace: FR-034
def test_order_cancel_screen(make, screen_as, client):
    """[FR-034] normal-case:
    SCR-010 キャンセル完了（支払済は返金案内付き）、キャンセル不可は理由表示、未ログインはSCR-004（ログイン後SCR-010
    へ戻る）
    """
    buyer = make.buyer()
    logged_in = screen_as(buyer)
    created = make.order(buyer, [(make.unit(), 1)])
    paid = make.paid_order(buyer, [(make.unit(), 1)])
    logged_in.post(f"/orders/{created.pk}/cancel/")
    assert "注文をキャンセルしました。" in logged_in.get(f"/orders/{created.pk}/").content.decode()
    logged_in.post(f"/orders/{paid.pk}/cancel/")
    assert "返金は当社が5営業日以内に行います。" in logged_in.get(f"/orders/{paid.pk}/").content.decode()
    logged_in.post(f"/orders/{paid.pk}/cancel/")
    assert (
        "この注文はキャンセルできません（現在の状態：キャンセル済）。"
        in logged_in.get(f"/orders/{paid.pk}/").content.decode()
    )
    anonymous = client.post(f"/orders/{created.pk}/cancel/")
    assert anonymous["Location"] == "/login/" and client.session["mc_login_next"] == f"/orders/{created.pk}/"
    with pytest.raises(NotFound):
        services.buyer_order(make.buyer(), created.pk)
