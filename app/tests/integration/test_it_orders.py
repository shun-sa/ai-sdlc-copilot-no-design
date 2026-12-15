# trace: FR-030, FR-031, FR-032, FR-033, FR-034, FR-026, IFR-001
# trace: NFR-PF-07, NFR-SC-10, NFR-OM-06
"""Integration cases IT-028〜IT-045: order confirmation, mock payment,
history / detail and cancellation.

Real HTTP (live server) → services → PostgreSQL row locks /
transactions. Expected values: FR-030〜FR-034, IFR-001, CMN-19〜
CMN-23/26, 8.1 state transitions, NFR-PF-07 and the UC-006〜UC-009 ACs.
"""

from __future__ import annotations

import logging
import re
import time
from datetime import timedelta

import pytest

from tests.integration._helpers import (
    BASE_TIME,
    SHIPPING,
    Http,
    add_to_cart,
    api_login,
    concurrently,
    iso,
    make_user,
    order_with,
    place_order,
    statuses,
    stock_of,
)

pytestmark = pytest.mark.django_db(transaction=True)
INTERNAL_MARKERS = (
    "Traceback",
    'File "',
    ".py",
    "SELECT ",
    "INSERT ",
    "UPDATE ",
    "psycopg",
    "django",
    "/app/",
    "Exception",
    "Error:",
)


# trace: FR-030
def _buyer(base, email) -> Http:
    make_user(email)
    return api_login(base, email)


# trace: FR-034
def _admin(base, email="admin.orders@example.com") -> Http:
    make_user(email, role="admin", name="管理 一子")
    return api_login(base, email)


# trace: FR-030
def _counts():
    from orders.models import Order, OrderItem, OrderStatusHistory, PaymentRecord, ShippingAddress

    return (
        Order.objects.count(),
        OrderItem.objects.count(),
        ShippingAddress.objects.count(),
        OrderStatusHistory.objects.count(),
        PaymentRecord.objects.count(),
    )


# trace: FR-030
def test_it_028_place_order_persists_everything(base, hooks, catalog):
    from cart.models import Cart
    from catalog.models import Sku
    from orders.models import Order, OrderStatusHistory

    hooks.clock(BASE_TIME)
    catalog.coupon("PCT10")
    y = catalog.sku(catalog.product("ふきん"), price=400, stock=5, code="CLO-002-WH")
    x = catalog.sku(catalog.product("ステンレスマグ"), price=1500, stock=10, code="MUG-001-BL")
    client = _buyer(base, "placer@example.com")
    add_to_cart(client, x, 2)
    add_to_cart(client, y, 3)
    assert client.post("/api/cart/coupon", json={"coupon_code": "PCT10"}).status == 200
    shipping = {
        "recipient_name": " 山田 太郎\u3000",
        "postal_code": "123-4567",
        "prefecture_code": "13",
        "address1": " 千代田区千代田1-1 ",
        "address2": "",
        "phone": "03-1234-5678",
    }
    response = place_order(client, shipping)
    assert response.status == 201, response
    body = response.json()
    assert body["status"] == "created" and body["ordered_at"] == "2027-04-10T10:00:00+09:00"
    assert [(i["sku"], i["quantity"], i["unit_price"]) for i in body["items"]] == [
        ("MUG-001-BL", 2, 1500),
        ("CLO-002-WH", 3, 400),
    ]
    amounts = body["amounts"]
    assert (
        amounts["subtotal"],
        amounts["discount_amount"],
        amounts["discounted_subtotal"],
        amounts["shipping_fee"],
        amounts["tax"],
        amounts["total"],
    ) == (4200, 420, 3780, 500, 428, 4708)
    assert body["coupon"] == {"code": "PCT10", "discount_type": "percent", "discount_value": 10}
    order = Order.objects.get(pk=body["order_id"])
    address = order.shipping_address
    assert (address.recipient_name, address.postal_code, address.phone, address.address1) == (
        "山田 太郎",
        "1234567",
        "0312345678",
        "千代田区千代田1-1",
    )
    assert order.coupon_code == "PCT10" and order.total == 4708
    history = list(
        OrderStatusHistory.objects.filter(order=order).values_list(
            "from_status", "to_status", "actor_role"
        )
    )
    assert history == [(None, "created", "buyer")]
    assert stock_of(x) == 8 and stock_of(y) == 2
    cart = Cart.objects.get(buyer__email="placer@example.com", status="ordered")
    assert cart.ordered_at is not None and iso(cart.ordered_at) == "2027-04-10T10:00:00+09:00"
    assert not Cart.objects.filter(buyer__email="placer@example.com", status="active").exists()
    Sku.objects.filter(pk=x.pk).update(price=9999)
    detail = client.get(f"/api/orders/{order.pk}").json()
    assert detail["items"][0]["unit_price"] == 1500 and detail["amounts"]["total"] == 4708


# trace: FR-030, FR-026
def test_it_029_shipping_fee_boundary_at_confirmation(base, hooks, catalog):
    hooks.clock(BASE_TIME)
    catalog.coupon("FIX1", "fixed", 1)
    for email, price, expected in (
        ("ship4999@example.com", 5000, (4999, 500, 549, 6048)),
        ("ship5000@example.com", 5001, (5000, 0, 500, 5500)),
    ):
        client = _buyer(base, email)
        add_to_cart(client, catalog.sku(price=price, stock=3), 1)
        assert client.post("/api/cart/coupon", json={"coupon_code": "FIX1"}).status == 200
        response = place_order(client)
        assert response.status == 201, response
        a = response.json()["amounts"]
        assert (a["discounted_subtotal"], a["shipping_fee"], a["tax"], a["total"]) == expected


# trace: FR-030
def test_it_030_shipping_validation(base, hooks, catalog):
    hooks.clock(BASE_TIME)
    sku = catalog.sku(stock=50)
    client = _buyer(base, "shipval@example.com")
    add_to_cart(client, sku, 1)
    upper = {
        "recipient_name": "名" * 50,
        "postal_code": "1000001",
        "prefecture_code": "47",
        "address1": "住" * 100,
        "address2": "建" * 100,
        "phone": "09012345678",
    }
    assert place_order(client, upper).status == 201
    add_to_cart(client, sku, 1)
    before, stock_before = _counts(), stock_of(sku)
    invalid = [
        ("postal_code", v) for v in ("123456", "12345678", "1234-567", "123 4567", "〒1234567")
    ]
    invalid += [("prefecture_code", v) for v in ("00", "48")]
    invalid += [("phone", v) for v in ("031234567", "031234567890")]
    invalid += [("recipient_name", "名" * 51), ("address1", "住" * 101), ("address2", "建" * 101)]
    for field, value in invalid:
        response = place_order(client, {**SHIPPING, field: value})
        assert response.status == 400 and response.code == "VALIDATION_ERROR", (
            field,
            value,
            response,
        )
        assert {d["field"] for d in response.json()["error"]["details"]} == {field}, (field, value)
    response = place_order(
        client, {**SHIPPING, "recipient_name": "", "address1": "  ", "postal_code": "bad"}
    )
    assert response.status == 400
    assert {d["field"] for d in response.json()["error"]["details"]} == {
        "recipient_name",
        "address1",
        "postal_code",
    }
    assert _counts() == before and stock_of(sku) == stock_before
    empty = _buyer(base, "emptycart@example.com")
    empty.get("/api/cart")
    response = place_order(empty, {**SHIPPING, "phone": "1"})
    assert response.status == 400 and response.code == "VALIDATION_ERROR"
    response = place_order(empty)
    assert response.status == 409 and response.code == "CART_EMPTY"
    assert _counts() == before


# trace: FR-030
def test_it_031_business_errors_and_order_of_judgement(base, hooks, catalog):
    from cart.models import Cart
    from catalog.models import Product, Sku

    hooks.clock(BASE_TIME)
    edge = BASE_TIME  # coupon valid until exactly 2027-04-10 10:00:00
    catalog.coupon("EDGE", "fixed", 100, valid_to=edge)
    catalog.coupon("MIN3000", "fixed", 100, min_purchase=3000)

    def unchanged(client_email, skus, stocks):
        assert [stock_of(s) for s in skus] == stocks
        assert Cart.objects.filter(buyer__email=client_email, status="active").exists()

    p1 = catalog.product("非公開化商品")
    s1 = catalog.sku(p1, stock=5)
    c1 = _buyer(base, "unpub@example.com")
    add_to_cart(c1, s1, 1)
    Product.objects.filter(pk=p1.pk).update(is_published=False)
    before = _counts()
    response = place_order(c1)
    assert response.status == 409 and response.code == "PRODUCT_NOT_AVAILABLE", response
    assert s1.pk in response.json()["error"]["context"]["sku_ids"]
    unchanged("unpub@example.com", [s1], [5])

    a, b = catalog.sku(stock=5, code="SHORT-A"), catalog.sku(stock=5, code="SHORT-B")
    c2 = _buyer(base, "short@example.com")
    add_to_cart(c2, a, 3)
    add_to_cart(c2, b, 2)
    Sku.objects.filter(pk=a.pk).update(stock_quantity=2)
    Sku.objects.filter(pk=b.pk).update(stock_quantity=1)
    response = place_order(c2)
    assert response.status == 409 and response.code == "INSUFFICIENT_STOCK", response
    items = sorted(
        (i["sku"], i["requested_quantity"], i["stock_quantity"])
        for i in response.json()["error"]["context"]["items"]
    )
    assert items == [("SHORT-A", 3, 2), ("SHORT-B", 2, 1)]
    unchanged("short@example.com", [a, b], [2, 1])

    s3 = catalog.sku(price=1000, stock=10)
    c3 = _buyer(base, "edge@example.com")
    add_to_cart(c3, s3, 1)
    assert c3.post("/api/cart/coupon", json={"coupon_code": "EDGE"}).status == 200
    hooks.clock("2027-04-10T10:00:01+09:00")
    response = place_order(c3)
    assert response.status == 409 and response.code == "COUPON_EXPIRED", response
    unchanged("edge@example.com", [s3], [10])
    hooks.clock("2027-04-10T10:00:00.900+09:00")
    response = place_order(c3)
    assert response.status == 201 and response.json()["coupon"]["code"] == "EDGE", response
    hooks.clock(BASE_TIME)

    s4 = catalog.sku(price=1000, stock=10)
    c4 = _buyer(base, "min@example.com")
    item = add_to_cart(c4, s4, 3).json()["items"][0]["cart_item_id"]
    assert c4.post("/api/cart/coupon", json={"coupon_code": "MIN3000"}).status == 200
    c4.patch(f"/api/cart/items/{item}", json={"quantity": 2})
    response = place_order(c4)
    assert response.status == 409 and response.code == "COUPON_MINIMUM_NOT_MET", response
    unchanged("min@example.com", [s4], [10])

    p5 = catalog.product("全条件")
    s5, s6 = catalog.sku(p5, stock=5), catalog.sku(stock=5)
    c5 = _buyer(base, "allcond@example.com")
    add_to_cart(c5, s5, 1)
    add_to_cart(c5, s6, 3)
    assert c5.post("/api/cart/coupon", json={"coupon_code": "EDGE"}).status == 200
    hooks.clock("2027-04-10T10:00:01+09:00")
    Sku.objects.filter(pk=s6.pk).update(stock_quantity=1)
    Product.objects.filter(pk=p5.pk).update(is_published=False)
    assert place_order(c5).code == "PRODUCT_NOT_AVAILABLE"
    Product.objects.filter(pk=p5.pk).update(is_published=True)
    assert place_order(c5).code == "COUPON_EXPIRED"
    assert c5.delete("/api/cart/coupon").status == 200
    assert place_order(c5).code == "INSUFFICIENT_STOCK"
    unchanged("allcond@example.com", [s5, s6], [5, 1])
    assert _counts()[0] == before[0] + 1  # only the .900 confirmation created an order


# trace: FR-030, NFR-SC-10, NFR-OM-06
def test_it_032_failure_during_confirmation_rolls_back(base, hooks, catalog):
    from cart.models import CartItem

    hooks.clock(BASE_TIME)
    mug = catalog.sku(price=1500, stock=10, code="MUG-001-BL")
    cloth = catalog.sku(price=400, stock=5, code="CLO-002-WH")
    client = _buyer(base, "failure@example.com")
    add_to_cart(client, mug, 2)
    add_to_cart(client, cloth, 3)
    hooks.order_failure(True)
    response = place_order(client)
    assert response.status == 500 and response.code == "INTERNAL_ERROR", response
    for marker in INTERNAL_MARKERS:
        assert marker not in response.text, marker
    assert stock_of(mug) == 10 and stock_of(cloth) == 5
    assert _counts() == (0, 0, 0, 0, 0)
    items = CartItem.objects.filter(
        cart__buyer__email="failure@example.com", cart__status="active"
    )
    assert sorted(items.values_list("quantity", flat=True)) == [2, 3]
    hooks.order_failure(False)
    assert place_order(client).status == 201


# trace: FR-030, NFR-PF-07
def test_it_033_two_buyers_race_for_last_unit(base, hooks, catalog):
    from cart.models import CartItem
    from catalog.models import Sku
    from orders.models import Order, OrderStatusHistory

    hooks.clock(BASE_TIME)
    sku = catalog.sku(
        catalog.product("竹製トレー"), price=1000, stock=1, code="TRV-009-NA", spec="ナチュラル"
    )
    clients = [_buyer(base, "race.a@example.com"), _buyer(base, "race.b@example.com")]
    for trial in range(10):
        Sku.objects.filter(pk=sku.pk).update(stock_quantity=1)
        CartItem.objects.filter(cart__status="active").delete()
        for client in clients:
            assert add_to_cart(client, sku, 1).status == 200
        orders, history = Order.objects.count(), OrderStatusHistory.objects.count()
        results, spread = concurrently([lambda c=c: place_order(c) for c in clients])
        assert spread <= 0.010, f"trial {trial}: send spread {spread * 1000:.1f}ms"
        assert statuses(results) == [201, 409], (trial, results)
        loser = [r for r in results if r.status == 409][0]
        assert loser.code == "INSUFFICIENT_STOCK"
        assert loser.json()["error"]["context"]["items"] == [
            {"sku_id": sku.pk, "sku": "TRV-009-NA", "requested_quantity": 1, "stock_quantity": 0}
        ]
        assert stock_of(sku) == 0
        assert (
            Order.objects.count() == orders + 1
            and OrderStatusHistory.objects.count() == history + 1
        )
        assert CartItem.objects.filter(cart__status="active", sku=sku, quantity=1).count() == 1


# trace: NFR-PF-07, FR-030
@pytest.mark.parametrize("initial_stock", [3, 5])
def test_it_034_ten_parallel_confirmations(base, hooks, catalog, initial_stock):
    from cart.models import CartItem
    from catalog.models import Sku
    from orders.models import Order, OrderItem

    hooks.clock(BASE_TIME)
    sku = catalog.sku(
        catalog.product("竹製トレー"), price=1000, stock=initial_stock, code="TRV-009-NA"
    )
    clients = [_buyer(base, f"p{n}.{initial_stock}@example.com") for n in range(10)]
    for trial in range(10):
        Sku.objects.filter(pk=sku.pk).update(stock_quantity=initial_stock)
        CartItem.objects.filter(cart__status="active").delete()
        for client in clients:
            assert add_to_cart(client, sku, 1).status == 200
        existing = set(Order.objects.values_list("pk", flat=True))
        results, spread = concurrently([lambda c=c: place_order(c) for c in clients])
        assert spread <= 0.010, f"trial {trial}: send spread {spread * 1000:.1f}ms"
        codes = statuses(results)
        assert codes.count(201) == initial_stock and codes.count(409) == 10 - initial_stock, (
            trial,
            codes,
        )
        assert all(r.code == "INSUFFICIENT_STOCK" for r in results if r.status == 409)
        assert stock_of(sku) == 0
        new_orders = Order.objects.exclude(pk__in=existing)
        assert new_orders.count() == initial_stock
        assert (
            sum(OrderItem.objects.filter(order__in=new_orders).values_list("quantity", flat=True))
            == initial_stock
        )
        assert (
            CartItem.objects.filter(cart__status="active", sku=sku).count() == 10 - initial_stock
        )


# trace: FR-030
def test_it_035_double_submission_of_same_cart(base, hooks, catalog):
    from catalog.models import Sku
    from orders.models import Order, OrderStatusHistory

    hooks.clock(BASE_TIME)
    sku = catalog.sku(price=1500, stock=10, code="MUG-001-BL")
    client = _buyer(base, "double@example.com")
    for trial in range(10):
        Sku.objects.filter(pk=sku.pk).update(stock_quantity=10)
        assert add_to_cart(client, sku, 1).status == 200
        orders, history = Order.objects.count(), OrderStatusHistory.objects.count()
        results, spread = concurrently([lambda: place_order(client)] * 2)
        assert spread <= 0.010, f"trial {trial}: send spread {spread * 1000:.1f}ms"
        third = place_order(client)
        assert statuses(results) == [201, 409], (trial, results)
        assert [r.code for r in results if r.status == 409] == ["CART_EMPTY"]
        assert third.status == 409 and third.code == "CART_EMPTY"
        assert (
            Order.objects.count() == orders + 1
            and OrderStatusHistory.objects.count() == history + 1
        )
        assert stock_of(sku) == 9


# trace: FR-031, IFR-001
def test_it_036_mock_payment_flow(base, hooks, catalog, caplog):
    from orders.models import Order, OrderStatusHistory, PaymentRecord

    caplog.set_level(logging.INFO, logger="minicommerce.payment")
    hooks.clock(BASE_TIME)
    sku = catalog.sku(price=1500, stock=10)
    client = _buyer(base, "payer@example.com")
    first = order_with(client, [(sku, 2)])
    oid, total = first["order_id"], first["amounts"]["total"]
    response = client.post(f"/api/orders/{oid}/payment", json={"instruction": "decline"})
    assert response.status == 409 and response.code == "PAYMENT_DECLINED", response
    assert Order.objects.get(pk=oid).status == "created"
    assert list(PaymentRecord.objects.filter(order_id=oid).values_list("result", "amount")) == [
        ("declined", total)
    ]
    hooks.clock(BASE_TIME + timedelta(minutes=5))
    response = client.post(f"/api/orders/{oid}/payment", json={})
    assert response.status == 200, response
    body = response.json()
    assert (
        body["status"] == "paid"
        and body["paid_at"] == "2027-04-10T10:05:00+09:00"
        and body["can_pay"] is False
    )
    approved = PaymentRecord.objects.get(order_id=oid, result="approved")
    assert approved.amount == total and re.fullmatch(
        r"MOCK-[A-Za-z0-9]{16}", approved.transaction_reference
    )
    assert iso(approved.processed_at) == "2027-04-10T10:05:00+09:00"
    assert list(
        OrderStatusHistory.objects.filter(order_id=oid)
        .order_by("id")
        .values_list("from_status", "to_status")
    ) == [(None, "created"), ("created", "paid")]
    second = order_with(client, [(sku, 1)])
    response = client.post(
        f"/api/orders/{second['order_id']}/payment", json={"instruction": "approve"}
    )
    assert response.status == 200 and response.json()["status"] == "paid"
    sent = [
        r.fields
        for r in caplog.records
        if getattr(r, "fields", {}).get("event") == "payment_request_sent"
    ]
    order_numbers = {
        first["order_number"]: total,
        second["order_number"]: second["amounts"]["total"],
    }
    assert len(sent) == 3
    for fields in sent:
        assert (
            order_numbers[fields["order_number"]] == fields["amount"]
            and fields["currency"] == "JPY"
        )


# trace: FR-031
def test_it_037_payment_errors_and_judgement_order(base, hooks, catalog):
    from orders.models import Order, PaymentRecord

    hooks.clock(BASE_TIME)
    sku = catalog.sku(stock=50)
    client = _buyer(base, "payerr@example.com")
    other = _buyer(base, "payerr.other@example.com")
    admin = _admin(base)
    paid = order_with(client, [(sku, 1)])["order_id"]
    shipped = order_with(client, [(sku, 1)])["order_id"]
    delivered = order_with(client, [(sku, 1)])["order_id"]
    cancelled = order_with(client, [(sku, 1)])["order_id"]
    for oid in (paid, shipped, delivered):
        assert client.post(f"/api/orders/{oid}/payment", json={}).status == 200
    for oid in (shipped, delivered):
        assert admin.post(f"/api/admin/orders/{oid}/shipment", json={}).status == 200
    assert admin.post(f"/api/admin/orders/{delivered}/delivery").status == 200
    assert client.post(f"/api/orders/{cancelled}/cancel").status == 200
    foreign = order_with(other, [(sku, 1)])["order_id"]
    records = PaymentRecord.objects.count()
    for oid, state in (
        (paid, "paid"),
        (shipped, "shipped"),
        (delivered, "delivered"),
        (cancelled, "cancelled"),
    ):
        response = client.post(f"/api/orders/{oid}/payment", json={"instruction": "approve"})
        assert response.status == 409 and response.code == "INVALID_ORDER_STATUS", (
            state,
            response,
        )
        assert response.json()["error"]["context"]["current_status"] == state
        assert Order.objects.get(pk=oid).status == state
    for oid in (foreign, paid):
        response = client.post(f"/api/orders/{oid}/payment", json={"instruction": "bogus"})
        assert response.status == 400 and response.code == "VALIDATION_ERROR", response
    for target in (foreign, 999999, "x"):
        response = client.post(f"/api/orders/{target}/payment", json={})
        assert response.status == 404 and response.code == "ORDER_NOT_FOUND", (target, response)
    assert admin.post(f"/api/orders/{foreign}/payment", json={}).status == 403
    assert Http(base).post(f"/api/orders/{foreign}/payment", json={}).status == 401
    assert (
        PaymentRecord.objects.count() == records
        and Order.objects.get(pk=foreign).status == "created"
    )


# trace: IFR-001, FR-031, NFR-OM-06
def test_it_038_payment_timeout_without_resend(base, hooks, catalog, caplog):
    from orders.models import Order, PaymentRecord

    caplog.set_level(logging.INFO, logger="minicommerce.payment")
    hooks.clock(BASE_TIME)
    client = _buyer(base, "timeout@example.com")
    client.timeout = 60
    oid = order_with(client, [(catalog.sku(stock=5), 1)])
    number, oid = oid["order_number"], oid["order_id"]
    hooks.payment("normal", 12)
    started = time.monotonic()
    response = client.post(f"/api/orders/{oid}/payment", json={"instruction": "approve"})
    elapsed = time.monotonic() - started
    assert response.status == 502 and response.code == "PAYMENT_SERVICE_ERROR", response
    assert 10.0 <= elapsed < 12.0, elapsed
    for marker in INTERNAL_MARKERS:
        assert marker not in response.text, marker
    time.sleep(3)  # the late answer of the mock (12 s) must not be applied nor trigger a resend
    assert Order.objects.get(pk=oid).status == "created"
    assert list(PaymentRecord.objects.filter(order_id=oid).values_list("result", flat=True)) == [
        "error"
    ]
    sent = [
        r
        for r in caplog.records
        if getattr(r, "fields", {}).get("event") == "payment_request_sent"
        and r.fields.get("order_number") == number
    ]
    assert len(sent) == 1
    hooks.payment("normal", 8)
    response = client.post(f"/api/orders/{oid}/payment", json={"instruction": "approve"})
    assert response.status == 200 and response.json()["status"] == "paid", response


# trace: IFR-001, FR-031
def test_it_039_payment_connection_failure_and_malformed_responses(base, hooks, catalog):
    from orders.models import Order, PaymentRecord

    hooks.clock(BASE_TIME)
    client = _buyer(base, "malformed@example.com")
    oid = order_with(client, [(catalog.sku(stock=5), 1)])["order_id"]
    modes = [
        ("unreachable", "approve"),
        ("invalid_result", "approve"),
        ("missing_result", "approve"),
        ("missing_reference", "approve"),
        ("malformed_reference", "approve"),
        ("missing_processed_at", "approve"),
        ("missing_decline_reason", "decline"),
    ]
    for count, (mode, instruction) in enumerate(modes, start=1):
        hooks.payment(mode)
        response = client.post(f"/api/orders/{oid}/payment", json={"instruction": instruction})
        assert response.status == 502 and response.code == "PAYMENT_SERVICE_ERROR", (
            mode,
            response,
        )
        for marker in INTERNAL_MARKERS:
            assert marker not in response.text, (mode, marker)
        assert Order.objects.get(pk=oid).status == "created"
        assert (
            list(PaymentRecord.objects.filter(order_id=oid).values_list("result", flat=True))
            == ["error"] * count
        )


# trace: FR-031
def test_it_040_concurrent_payments_single_approval(base, hooks, catalog):
    from orders.models import OrderStatusHistory, PaymentRecord

    hooks.clock(BASE_TIME)
    sku = catalog.sku(stock=100)
    client = _buyer(base, "paypar@example.com")
    for trial in range(10):
        oid = order_with(client, [(sku, 1)])["order_id"]
        results, spread = concurrently(
            [lambda oid=oid: client.post(f"/api/orders/{oid}/payment", json={})] * 2
        )
        assert spread <= 0.010, f"trial {trial}: send spread {spread * 1000:.1f}ms"
        assert statuses(results) == [200, 409], (trial, results)
        assert [r.code for r in results if r.status == 409] == ["INVALID_ORDER_STATUS"]
        assert PaymentRecord.objects.filter(order_id=oid, result="approved").count() == 1
        assert OrderStatusHistory.objects.filter(order_id=oid, to_status="paid").count() == 1


# trace: FR-031, FR-034
def test_it_041_payment_and_cancellation_ordering(base, hooks, catalog):
    from orders.models import Order, PaymentRecord

    hooks.clock(BASE_TIME)
    sku = catalog.sku(stock=10)
    client = _buyer(base, "paycancel@example.com")
    first = order_with(client, [(sku, 2)])["order_id"]
    assert client.post(f"/api/orders/{first}/cancel").status == 200
    response = client.post(f"/api/orders/{first}/payment", json={})
    assert response.status == 409 and response.code == "INVALID_ORDER_STATUS"
    second = order_with(client, [(sku, 2)])["order_id"]
    assert client.post(f"/api/orders/{second}/payment", json={}).status == 200
    approved = list(
        PaymentRecord.objects.filter(order_id=second).values_list(
            "result", "amount", "transaction_reference"
        )
    )
    response = client.post(f"/api/orders/{second}/cancel")
    assert response.status == 200 and response.json()["status"] == "cancelled"
    assert (
        list(
            PaymentRecord.objects.filter(order_id=second).values_list(
                "result", "amount", "transaction_reference"
            )
        )
        == approved
    )
    assert stock_of(sku) == 10
    for trial in range(10):
        oid = order_with(client, [(sku, 2)])["order_id"]
        assert stock_of(sku) == 8
        results, spread = concurrently(
            [
                lambda oid=oid: client.post(f"/api/orders/{oid}/payment", json={}),
                lambda oid=oid: client.post(f"/api/orders/{oid}/cancel"),
            ]
        )
        assert spread <= 0.010, f"trial {trial}: send spread {spread * 1000:.1f}ms"
        pay, cancel = results
        assert cancel.status == 200, (trial, cancel)
        approvals = PaymentRecord.objects.filter(order_id=oid, result="approved").count()
        if pay.status == 200:
            assert approvals == 1  # pay -> cancel
        else:
            assert (
                pay.status == 409 and pay.code == "INVALID_ORDER_STATUS" and approvals == 0
            )  # cancel -> pay
        assert Order.objects.get(pk=oid).status == "cancelled" and stock_of(sku) == 10


# trace: FR-032
def test_it_042_order_history_list(base, hooks, catalog):
    from orders.models import Order

    sku = catalog.sku(price=100, stock=100)
    hooks.clock(BASE_TIME)
    client = _buyer(base, "history@example.com")
    other = _buyer(base, "history.other@example.com")
    for n in range(21):
        hooks.clock(BASE_TIME + timedelta(minutes=min(n, 18)))
        order_with(client, [(sku, 1)])
    order_with(other, [(sku, 1)])
    expected = [
        o.pk
        for o in sorted(
            Order.objects.filter(buyer__email="history@example.com"),
            key=lambda o: (o.ordered_at, o.order_number),
            reverse=True,
        )
    ]
    page1 = client.get("/api/orders").json()
    page2 = client.get("/api/orders", query={"page": 2}).json()
    page3 = client.get("/api/orders", query={"page": 3}).json()
    assert (page1["page"], page1["page_size"], page1["total_count"], page1["total_pages"]) == (
        1,
        20,
        21,
        2,
    )
    assert [r["order_id"] for r in page1["results"] + page2["results"]] == expected
    assert page3["results"] == [] and page3["total_count"] == 21
    same_time = [r for r in page1["results"][:3]]
    assert same_time[0]["ordered_at"] == same_time[1]["ordered_at"] == same_time[2]["ordered_at"]
    assert (
        same_time[0]["order_number"] > same_time[1]["order_number"] > same_time[2]["order_number"]
    )
    empty = _buyer(base, "history.none@example.com").get("/api/orders").json()
    assert empty["results"] == [] and empty["total_count"] == 0 and empty["total_pages"] == 0
    for page in ("0", "abc"):
        response = client.get("/api/orders", query={"page": page})
        assert response.status == 400 and response.code == "VALIDATION_ERROR"


# trace: FR-033
def test_it_043_order_detail_content_and_ownership(base, hooks, catalog):
    hooks.clock(BASE_TIME)
    y = catalog.sku(catalog.product("後SKU"), price=300, stock=10, code="ZZZ-1")
    x = catalog.sku(catalog.product("先SKU"), price=200, stock=10, code="AAA-1")
    client = _buyer(base, "detail@example.com")
    admin = _admin(base)
    created = order_with(client, [(y, 1), (x, 2)])
    assert [i["sku"] for i in created["items"]] == [
        "ZZZ-1",
        "AAA-1",
    ]  # cart addition order, not SKU order
    paid = order_with(client, [(x, 1)])["order_id"]
    hooks.clock(BASE_TIME + timedelta(hours=1))
    client = api_login(base, "detail@example.com")
    assert client.post(f"/api/orders/{paid}/payment", json={}).status == 200
    shipped = order_with(client, [(x, 1)])["order_id"]
    assert client.post(f"/api/orders/{shipped}/payment", json={}).status == 200
    assert admin.post(f"/api/admin/orders/{shipped}/shipment", json={}).status == 200
    detail = client.get(f"/api/orders/{created['order_id']}").json()
    assert (detail["can_pay"], detail["can_cancel"]) == (True, True)
    assert (
        detail["paid_at"] is None
        and detail["shipped_at"] is None
        and detail["delivered_at"] is None
    )
    assert (
        detail["cancelled_at"] is None
        and detail["tracking_number"] is None
        and detail["coupon"] is None
    )
    assert [i["sku"] for i in detail["items"]] == ["ZZZ-1", "AAA-1"]
    detail = client.get(f"/api/orders/{paid}").json()
    assert (detail["can_pay"], detail["can_cancel"]) == (False, True)
    history = detail["status_history"]
    assert [(h["from_status"], h["to_status"]) for h in history] == [
        (None, "created"),
        ("created", "paid"),
    ]
    assert (
        history[0]["changed_at"] == "2027-04-10T10:00:00+09:00"
        and history[1]["changed_at"] == "2027-04-10T11:00:00+09:00"
    )
    detail = client.get(f"/api/orders/{shipped}").json()
    assert (detail["can_pay"], detail["can_cancel"]) == (False, False)
    other = _buyer(base, "detail.other@example.com")
    for target in (paid, 999999, "abc"):
        response = other.get(f"/api/orders/{target}")
        assert response.status == 404 and response.code == "ORDER_NOT_FOUND", (target, response)


# trace: FR-034
def test_it_044_buyer_cancellation(base, hooks, catalog):
    from orders.models import Order, OrderStatusHistory, PaymentRecord

    hooks.clock(BASE_TIME)
    sku = catalog.sku(stock=20)
    client = _buyer(base, "cancel@example.com")
    admin = _admin(base)
    created = order_with(client, [(sku, 3)])["order_id"]
    assert stock_of(sku) == 17
    response = client.post(f"/api/orders/{created}/cancel")
    assert (
        response.status == 200
        and response.json()["status"] == "cancelled"
        and response.json()["cancelled_at"]
    )
    assert stock_of(sku) == 20
    assert (
        OrderStatusHistory.objects.filter(
            order_id=created, from_status="created", to_status="cancelled"
        ).count()
        == 1
    )
    response = client.post(f"/api/orders/{created}/cancel")
    assert (
        response.status == 409 and response.code == "INVALID_ORDER_STATUS" and stock_of(sku) == 20
    )
    paid = order_with(client, [(sku, 2)])["order_id"]
    client.post(f"/api/orders/{paid}/payment", json={})
    records = list(PaymentRecord.objects.filter(order_id=paid).values())
    assert client.post(f"/api/orders/{paid}/cancel").status == 200 and stock_of(sku) == 20
    assert list(PaymentRecord.objects.filter(order_id=paid).values()) == records
    shipped = order_with(client, [(sku, 1)])["order_id"]
    delivered = order_with(client, [(sku, 1)])["order_id"]
    for oid in (shipped, delivered):
        client.post(f"/api/orders/{oid}/payment", json={})
        admin.post(f"/api/admin/orders/{oid}/shipment", json={})
    admin.post(f"/api/admin/orders/{delivered}/delivery")
    for oid, state in ((shipped, "shipped"), (delivered, "delivered")):
        response = client.post(f"/api/orders/{oid}/cancel")
        assert response.status == 409 and response.code == "INVALID_ORDER_STATUS", response
        assert Order.objects.get(pk=oid).status == state
    assert stock_of(sku) == 18
    other = _buyer(base, "cancel.other@example.com")
    foreign = order_with(other, [(sku, 1)])["order_id"]
    for target in (foreign, 999999):
        response = client.post(f"/api/orders/{target}/cancel")
        assert response.status == 404 and response.code == "ORDER_NOT_FOUND"
    assert Order.objects.get(pk=foreign).status == "created"


# trace: FR-034
def test_it_045_concurrent_cancellations(base, hooks, catalog):
    from orders.models import OrderStatusHistory

    hooks.clock(BASE_TIME)
    sku = catalog.sku(stock=30)
    client = _buyer(base, "cancelpar@example.com")
    for trial in range(10):
        oid = order_with(client, [(sku, 3)])["order_id"]
        assert stock_of(sku) == 27
        results, spread = concurrently(
            [lambda oid=oid: client.post(f"/api/orders/{oid}/cancel")] * 2
        )
        assert spread <= 0.010, f"trial {trial}: send spread {spread * 1000:.1f}ms"
        assert statuses(results) == [200, 409], (trial, results)
        assert stock_of(sku) == 30
        assert OrderStatusHistory.objects.filter(order_id=oid, to_status="cancelled").count() == 1
