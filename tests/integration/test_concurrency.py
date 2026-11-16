# trace: FR-001, FR-021, FR-030, FR-031, FR-034, FR-043, FR-045, NFR-PF-07, NFR-US-10
"""Concurrency / double submission cases (ITC-CONC-001 .. ITC-CONC-013).

Expected results: CMN-19 (同時実行は逐次実行と同じ結果), CMN-20 (在庫数量は0未満に
ならない), CMN-22/CMN-23 (二重送信), NFR-PF-07, NFR-US-10, BR-01, BR-10, BR-14,
BR-19, IF-01-CON-01 and AC-UC-001-017, AC-UC-004-025, AC-UC-006-019/020/021,
AC-UC-007-013/019, AC-UC-009-007, AC-UC-011-020, AC-UC-012-009/010.
"""

import threading
import time

import pytest
from django.db import connections, transaction
from django.test import Client

from conftest import (
    PASSWORD,
    SHIPPING,
    Api,
    _bound_worker_connection,
    api_login,
    run_parallel,
    screen_login,
)
from core import constants
from core.models import Cart, CartItem, Order, OrderItem, OrderStatusHistory, PaymentRecord, Sku, User


# trace: FR-030, FR-031, FR-034, FR-043
def _status_codes(responses):
    return sorted(response.status_code for response in responses)


# trace: FR-001, FR-021, FR-030, FR-031, FR-034, FR-043
def _error_codes(responses):
    return [
        response.json()["error"]["code"]
        for response in responses
        if response.status_code >= 400
    ]


# trace: FR-021, FR-030
def _buyer_with_cart(factory, sku, email, quantity=1):
    buyer = factory.buyer(email=email)
    cart = factory.cart(buyer)
    factory.cart_item(cart, sku, quantity=quantity)
    return buyer


# trace: FR-030, NFR-PF-07
@pytest.mark.django_db(transaction=True)
def test_itc_conc_001_stock_one_two_orders(tfactory):
    """ITC-CONC-001 在庫1の在庫単位への2件同時の注文確定は1件だけ成功する (AC-UC-006-019)."""
    sku = tfactory.sku(price=1000, stock_quantity=1)
    first = _buyer_with_cart(tfactory, sku, "conc1.a@example.test")
    second = _buyer_with_cart(tfactory, sku, "conc1.b@example.test")
    clients = [api_login(first.email), api_login(second.email)]

    responses = run_parallel([lambda c=c: c.post("/api/orders", SHIPPING) for c in clients])
    assert _status_codes(responses) == [201, 409]
    assert _error_codes(responses) == ["OUT_OF_STOCK"]

    sku.refresh_from_db()
    assert sku.stock_quantity == 0
    assert Order.objects.count() == 1
    assert sum(item.quantity for item in OrderItem.objects.all()) == 1


# trace: FR-030, NFR-PF-07
@pytest.mark.django_db(transaction=True)
def test_itc_conc_002_ten_parallel_orders(tfactory):
    """ITC-CONC-002 在庫5への10並列の注文確定で引当合計が在庫を超えない (NFR-PF-07)."""
    sku = tfactory.sku(price=1000, stock_quantity=5)
    clients = []
    for index in range(10):
        buyer = _buyer_with_cart(tfactory, sku, f"conc2.{index}@example.test")
        clients.append(api_login(buyer.email))

    responses = run_parallel([lambda c=c: c.post("/api/orders", SHIPPING) for c in clients])
    created = [response for response in responses if response.status_code == 201]
    refused = [response for response in responses if response.status_code == 409]
    assert len(created) == 5 and len(refused) == 5
    assert set(_error_codes(refused)) == {"OUT_OF_STOCK"}

    sku.refresh_from_db()
    assert sku.stock_quantity == 0  # 0未満にならない
    assert Order.objects.count() == 5
    assert sum(item.quantity for item in OrderItem.objects.all()) == 5


# trace: FR-030, NFR-US-10
@pytest.mark.django_db(transaction=True)
def test_itc_conc_003_api_double_submit_order(tfactory):
    """ITC-CONC-003 同一カートの注文確定を同時に2回要求しても注文は1件 (AC-UC-006-021)."""
    sku = tfactory.sku(price=1000, stock_quantity=10)
    buyer = _buyer_with_cart(tfactory, sku, "conc3@example.test", quantity=2)
    token = api_login(buyer.email).token
    clients = [Api(token=token), Api(token=token)]

    responses = run_parallel([lambda c=c: c.post("/api/orders", SHIPPING) for c in clients])
    assert _status_codes(responses) == [201, 409]
    assert _error_codes(responses) == ["CART_EMPTY"]

    sku.refresh_from_db()
    assert sku.stock_quantity == 8  # 1回分だけ引き当てる
    assert Order.objects.filter(buyer=buyer).count() == 1
    assert Cart.objects.filter(buyer=buyer, status=constants.CartStatus.ORDERED).count() == 1


# trace: FR-030, NFR-US-10
@pytest.mark.django_db(transaction=True)
def test_itc_conc_004_screen_double_submit_checkout(tfactory):
    """ITC-CONC-004 画面の注文確定を繰り返し操作しても二重に確定しない (CMN-22, NFR-US-10)."""
    sku = tfactory.sku(price=1000, stock_quantity=10)
    buyer = _buyer_with_cart(tfactory, sku, "conc4@example.test", quantity=2)
    session = screen_login(buyer.email)
    cookie = session.cookies["sessionid"].value

    def submit():
        client = Client()
        client.cookies["sessionid"] = cookie
        return client.post("/checkout", dict(SHIPPING))

    responses = run_parallel([submit, submit])
    assert all(response.status_code == 302 for response in responses)

    sku.refresh_from_db()
    assert sku.stock_quantity == 8
    assert Order.objects.filter(buyer=buyer).count() == 1
    assert Cart.objects.filter(buyer=buyer, status=constants.CartStatus.ORDERED).count() == 1


# trace: FR-031
@pytest.mark.django_db(transaction=True)
def test_itc_conc_005_concurrent_payment(tfactory):
    """ITC-CONC-005 同一注文への同時支払で承認の決済記録は1件だけ (AC-UC-007-013)."""
    sku = tfactory.sku(price=1000, stock_quantity=10)
    buyer = tfactory.buyer(email="conc5@example.test")
    order = tfactory.order(buyer, lines=[(sku, 1)])
    token = api_login(buyer.email).token
    clients = [Api(token=token), Api(token=token)]

    responses = run_parallel(
        [
            lambda c=c: c.post(f"/api/orders/{order.id}/payment", {"instruction": "approve"})
            for c in clients
        ]
    )
    assert _status_codes(responses) == [200, 409]
    assert _error_codes(responses) == ["ORDER_STATE_INVALID"]

    order.refresh_from_db()
    assert order.status == constants.OrderStatus.PAID
    assert PaymentRecord.objects.filter(
        order=order, result=constants.PaymentResult.APPROVED
    ).count() == 1
    assert OrderStatusHistory.objects.filter(
        order=order, to_status=constants.OrderStatus.PAID
    ).count() == 1


# trace: FR-031, NFR-US-10
@pytest.mark.django_db(transaction=True)
def test_itc_conc_006_screen_double_submit_payment(tfactory):
    """ITC-CONC-006 画面の支払を繰り返し操作しても決済記録は1件 (CMN-22, NFR-US-10)."""
    sku = tfactory.sku(price=1000, stock_quantity=10)
    buyer = tfactory.buyer(email="conc6@example.test")
    order = tfactory.order(buyer, lines=[(sku, 1)])
    session = screen_login(buyer.email)
    cookie = session.cookies["sessionid"].value

    def pay():
        client = Client()
        client.cookies["sessionid"] = cookie
        return client.post(f"/orders/{order.id}/payment", {"instruction": "approve"})

    responses = run_parallel([pay, pay])
    assert all(response.status_code == 302 for response in responses)

    order.refresh_from_db()
    assert order.status == constants.OrderStatus.PAID
    assert PaymentRecord.objects.filter(order=order).count() == 1
    assert PaymentRecord.objects.get(order=order).result == constants.PaymentResult.APPROVED


# trace: FR-031, FR-034
@pytest.mark.django_db(transaction=True)
def test_itc_conc_007_payment_vs_cancel(tfactory):
    """ITC-CONC-007 支払とキャンセルの同時実行は逐次実行と同じ結果になる (AC-UC-007-019)."""
    sku = tfactory.sku(price=1000, stock_quantity=9)
    buyer = tfactory.buyer(email="conc7@example.test")
    order = tfactory.order(buyer, lines=[(sku, 2)])
    token = api_login(buyer.email).token
    payer, canceller = Api(token=token), Api(token=token)

    payment, cancellation = run_parallel(
        [
            lambda: payer.post(f"/api/orders/{order.id}/payment", {"instruction": "approve"}),
            lambda: canceller.post(f"/api/orders/{order.id}/cancellation"),
        ]
    )

    order.refresh_from_db()
    sku.refresh_from_db()
    records = list(PaymentRecord.objects.filter(order=order))
    histories = list(OrderStatusHistory.objects.filter(order=order).order_by("id"))

    if payment.status_code == 200:
        # 逐次「支払 -> キャンセル」と同じ結果
        assert cancellation.status_code == 200
        assert order.status == constants.OrderStatus.CANCELLED and order.paid_at is not None
        assert [record.result for record in records] == [constants.PaymentResult.APPROVED]
        assert [row.to_status for row in histories] == [
            constants.OrderStatus.CREATED,
            constants.OrderStatus.PAID,
            constants.OrderStatus.CANCELLED,
        ]
    else:
        # 逐次「キャンセル -> 支払（状態不正）」と同じ結果
        assert payment.status_code == 409
        assert payment.json()["error"]["code"] == "ORDER_STATE_INVALID"
        assert cancellation.status_code == 200
        assert order.status == constants.OrderStatus.CANCELLED and order.paid_at is None
        assert records == []
        assert [row.to_status for row in histories] == [
            constants.OrderStatus.CREATED,
            constants.OrderStatus.CANCELLED,
        ]
    assert sku.stock_quantity == 11  # 在庫戻しは1回だけ


# trace: FR-034
@pytest.mark.django_db(transaction=True)
def test_itc_conc_008_concurrent_cancel(tfactory):
    """ITC-CONC-008 同一注文への同時キャンセルで在庫は1回だけ戻る (AC-UC-009-007)."""
    sku = tfactory.sku(price=1000, stock_quantity=8)
    buyer = tfactory.buyer(email="conc8@example.test")
    order = tfactory.order(buyer, lines=[(sku, 2)])
    token = api_login(buyer.email).token
    clients = [Api(token=token), Api(token=token)]

    responses = run_parallel(
        [lambda c=c: c.post(f"/api/orders/{order.id}/cancellation") for c in clients]
    )
    assert _status_codes(responses) == [200, 409]
    assert _error_codes(responses) == ["ORDER_STATE_INVALID"]

    sku.refresh_from_db()
    assert sku.stock_quantity == 10
    order.refresh_from_db()
    assert order.status == constants.OrderStatus.CANCELLED
    assert OrderStatusHistory.objects.filter(
        order=order, to_status=constants.OrderStatus.CANCELLED
    ).count() == 1


# trace: FR-043
@pytest.mark.django_db(transaction=True)
def test_itc_conc_009_concurrent_shipment(tfactory):
    """ITC-CONC-009 同一注文への同時の出荷登録は1件だけ成功する (AC-UC-011-020)."""
    sku = tfactory.sku(price=1000, stock_quantity=10)
    buyer = tfactory.buyer(email="conc9@example.test")
    order = tfactory.order(buyer, lines=[(sku, 1)], status=constants.OrderStatus.PAID)
    first_admin = tfactory.admin(email="conc9.admin1@example.test")
    second_admin = tfactory.admin(email="conc9.admin2@example.test")
    clients = [api_login(first_admin.email), api_login(second_admin.email)]

    responses = run_parallel(
        [
            lambda c=c: c.post(
                f"/api/admin/orders/{order.id}/shipment", {"tracking_number": "TRK-CONC"}
            )
            for c in clients
        ]
    )
    assert _status_codes(responses) == [200, 409]
    assert _error_codes(responses) == ["ORDER_STATE_INVALID"]

    order.refresh_from_db()
    assert order.status == constants.OrderStatus.SHIPPED
    assert OrderStatusHistory.objects.filter(
        order=order, to_status=constants.OrderStatus.SHIPPED
    ).count() == 1


# trace: FR-034, FR-043, FR-045
@pytest.mark.django_db(transaction=True)
def test_itc_conc_010_admin_cancel_vs_others(tfactory):
    """ITC-CONC-010 管理者キャンセルと出荷登録／購入者キャンセルの同時実行 (AC-UC-012-009/010)."""
    sku = tfactory.sku(price=1000, stock_quantity=10)
    buyer = tfactory.buyer(email="conc10@example.test")
    admin = tfactory.admin(email="conc10.admin@example.test")
    paid_order = tfactory.order(buyer, lines=[(sku, 1)], status=constants.OrderStatus.PAID)
    created_order = tfactory.order(buyer, lines=[(sku, 2)])
    buyer_token = api_login(buyer.email).token
    admin_token = api_login(admin.email).token

    cancel, ship = run_parallel(
        [
            lambda: Api(token=admin_token).post(
                f"/api/admin/orders/{paid_order.id}/cancellation"
            ),
            lambda: Api(token=admin_token).post(
                f"/api/admin/orders/{paid_order.id}/shipment", {"tracking_number": "TRK-X"}
            ),
        ]
    )
    assert sorted([cancel.status_code, ship.status_code]) == [200, 409]
    paid_order.refresh_from_db()
    assert paid_order.status in (
        constants.OrderStatus.CANCELLED,
        constants.OrderStatus.SHIPPED,
    )

    admin_cancel, buyer_cancel = run_parallel(
        [
            lambda: Api(token=admin_token).post(
                f"/api/admin/orders/{created_order.id}/cancellation"
            ),
            lambda: Api(token=buyer_token).post(f"/api/orders/{created_order.id}/cancellation"),
        ]
    )
    assert sorted([admin_cancel.status_code, buyer_cancel.status_code]) == [200, 409]
    created_order.refresh_from_db()
    assert created_order.status == constants.OrderStatus.CANCELLED
    assert OrderStatusHistory.objects.filter(
        order=created_order, to_status=constants.OrderStatus.CANCELLED
    ).count() == 1

    sku.refresh_from_db()
    restored = 2 + (1 if paid_order.status == constants.OrderStatus.CANCELLED else 0)
    assert sku.stock_quantity == 10 + restored  # 在庫戻しは成功した分だけ1回ずつ


# trace: FR-021
@pytest.mark.django_db(transaction=True)
def test_itc_conc_011_concurrent_cart_add(tfactory):
    """ITC-CONC-011 同一在庫単位の同時追加でも合算数量は10個を超えない (AC-UC-004-025)."""
    sku = tfactory.sku(price=1000, stock_quantity=20)
    buyer = _buyer_with_cart(tfactory, sku, "conc11@example.test", quantity=8)
    token = api_login(buyer.email).token
    clients = [Api(token=token) for _ in range(3)]

    responses = run_parallel(
        [
            lambda c=c: c.post("/api/cart/items", {"sku_id": sku.id, "quantity": 2})
            for c in clients
        ]
    )
    accepted = [response for response in responses if response.status_code == 200]
    refused = [response for response in responses if response.status_code == 409]
    assert accepted and refused
    assert set(_error_codes(refused)) == {"QUANTITY_LIMIT_EXCEEDED"}

    item = CartItem.objects.get(cart__buyer=buyer, sku=sku)
    assert item.quantity == 10  # 上限を超えない
    sku.refresh_from_db()
    assert sku.stock_quantity == 20  # カート追加では在庫を引き当てない


# trace: FR-001
@pytest.mark.django_db(transaction=True)
def test_itc_conc_012_concurrent_registration(transactional_db):
    """ITC-CONC-012 同一メールアドレスの同時会員登録は1件だけ成功する (AC-UC-001-017)."""
    payload = {
        "email": "conc12@example.test",
        "password": "Concurrent2027pass",
        "password_confirm": "Concurrent2027pass",
        "name": "検証 同時子",
    }
    responses = run_parallel([lambda: Api().post("/api/members", payload) for _ in range(3)])
    created = [response for response in responses if response.status_code == 201]
    refused = [response for response in responses if response.status_code == 409]
    assert len(created) == 1
    assert len(refused) == 2
    assert set(_error_codes(refused)) == {"EMAIL_ALREADY_REGISTERED"}
    assert User.objects.filter(email="conc12@example.test").count() == 1


# trace: FR-030, NFR-PF-07
@pytest.mark.django_db(transaction=True)
def test_itc_conc_013_price_change_vs_order(tfactory):
    """ITC-CONC-013 価格変更と注文確定の競合でも逐次実行と同じ単価で確定する (BR-19, CMN-19/20).

    先行トランザクションが在庫単位の行をロックしたまま価格を1,000円から2,000円へ
    変更して確定する。注文確定はロック解放後に処理されるため、逐次実行（価格変更 ->
    注文確定）と同じ結果、すなわち確定時点の価格2,000円で確定しなければならない。
    """
    sku = tfactory.sku(price=1000, stock_quantity=10)
    buyer = _buyer_with_cart(tfactory, sku, "conc13@example.test", quantity=2)
    client = api_login(buyer.email)

    locked = threading.Event()
    outcome = {}

    def change_price():
        try:
            _bound_worker_connection()
            with transaction.atomic():
                row = Sku.objects.select_for_update().get(pk=sku.id)
                locked.set()
                time.sleep(1.5)  # 注文確定が行ロック待ちに入るまで保持する
                row.price = 2000
                row.save(update_fields=["price"])
        finally:
            connections.close_all()

    def place_order():
        try:
            _bound_worker_connection()
            assert locked.wait(timeout=10)
            outcome["response"] = client.post("/api/orders", SHIPPING)
        finally:
            connections.close_all()

    changer = threading.Thread(target=change_price, daemon=True)
    orderer = threading.Thread(target=place_order, daemon=True)
    changer.start()
    orderer.start()
    changer.join(timeout=30)
    orderer.join(timeout=30)
    assert not changer.is_alive() and not orderer.is_alive(), "並行実行の worker が終了しませんでした"

    response = outcome["response"]
    assert response.status_code == 201, response.content
    body = response.json()
    assert [item["unit_price"] for item in body["items"]] == [2000]
    assert body["amounts"]["subtotal"] == 4000
    assert body["amounts"]["shipping_fee"] == 500
    assert body["amounts"]["tax_amount"] == 450
    assert body["amounts"]["total_amount"] == 4950

    sku.refresh_from_db()
    assert sku.price == 2000 and sku.stock_quantity == 8
    item = OrderItem.objects.get(order_id=body["order_id"])
    assert item.unit_price == 2000 and item.line_amount == 4000
