# trace: FR-020, FR-021, FR-022, FR-023, FR-024, FR-025, FR-026
# trace: NFR-OM-06, SCR-005
"""Integration cases IT-018〜IT-027: cart, coupon and amount calculation
over real HTTP with PostgreSQL.

Expected values: FR-020〜FR-026 (6.8〜6.14), CMN-19/21/29〜31, 8.2
(ST-CART-01), UC-004 / UC-005 ACs.
"""

from __future__ import annotations

from datetime import datetime

import pytest

from tests.integration._helpers import (
    BASE_TIME,
    JST,
    Http,
    add_to_cart,
    api_login,
    concurrently,
    make_user,
    order_with,
    screen_login,
    statuses,
    stock_of,
    visible_text,
)

pytestmark = pytest.mark.django_db(transaction=True)


# trace: FR-020
def _buyer(base, email) -> Http:
    make_user(email)
    return api_login(base, email)


# trace: FR-021
def test_it_018_add_item_merge_limit_stock(base, hooks, catalog):
    from cart.models import CartItem

    hooks.clock(BASE_TIME)
    product = catalog.product("マグ")
    a = catalog.sku(product, stock=20, spec="青")
    b = catalog.sku(product, stock=20, spec="白")
    c = catalog.sku(stock=9)
    d = catalog.sku(stock=0)
    e = catalog.sku(stock=5)
    hidden = catalog.sku(catalog.product("非公開", published=False), stock=5)
    client = _buyer(base, "add@example.com")
    response = add_to_cart(client, a, 8)
    assert response.status == 200, response
    assert [(i["sku_id"], i["quantity"]) for i in response.json()["items"]] == [(a.pk, 8)]
    response = add_to_cart(client, a, 2)
    assert response.status == 200 and [
        (i["sku_id"], i["quantity"]) for i in response.json()["items"]
    ] == [(a.pk, 10)]
    response = add_to_cart(client, a, 1)
    assert response.status == 409 and response.code == "QUANTITY_LIMIT_EXCEEDED", response
    context = response.json()["error"]["context"]
    assert context["max_quantity"] == 10 and context["current_quantity"] == 10
    assert CartItem.objects.get(sku=a).quantity == 10
    assert (
        add_to_cart(client, b, 10).status == 200
    )  # another SKU of the same product is counted separately
    assert add_to_cart(client, c, 9).status == 200  # equal to the stock
    response = add_to_cart(client, c, 1)
    assert response.status == 409 and response.code == "INSUFFICIENT_STOCK", response
    item = response.json()["error"]["context"]["items"][0]
    assert item["sku"] == c.sku and item["stock_quantity"] == 9
    response = add_to_cart(client, d, 1)
    assert response.status == 409 and response.code == "INSUFFICIENT_STOCK"
    response = add_to_cart(client, e, 11)  # both over the limit and over the stock -> limit first
    assert response.status == 409 and response.code == "QUANTITY_LIMIT_EXCEEDED"
    other = _buyer(base, "add2@example.com")
    response = add_to_cart(other, a, 11)
    assert response.status == 409 and response.code == "QUANTITY_LIMIT_EXCEEDED"
    response = other.post("/api/cart/items", json={"sku_id": 999999, "quantity": "abc"})
    assert response.status == 400 and response.code == "VALIDATION_ERROR"
    assert add_to_cart(other, type("S", (), {"pk": 999999})(), 1).status == 404
    assert add_to_cart(other, hidden, 1).status == 404
    assert [stock_of(s) for s in (a, b, c, d, e)] == [20, 20, 9, 0, 5]
    assert sorted(
        CartItem.objects.filter(cart__buyer__email="add@example.com").values_list(
            "quantity", flat=True
        )
    ) == [9, 10, 10]


# trace: FR-022, FR-023, FR-026
def test_it_019_change_and_delete_with_recalculation(base, hooks, catalog):
    from catalog.models import Sku

    hooks.clock(BASE_TIME)
    s = catalog.sku(price=1000, stock=10)
    t = catalog.sku(price=400, stock=10)
    catalog.coupon("OFF300", discount_type="fixed", value=300)
    client = _buyer(base, "change@example.com")
    item_id = add_to_cart(client, s, 2).json()["items"][0]["cart_item_id"]
    assert client.post("/api/cart/coupon", json={"coupon_code": "OFF300"}).status == 200
    response = client.patch(f"/api/cart/items/{item_id}", json={"quantity": 10})
    assert response.status == 200, response
    amounts = response.json()["amounts"]
    assert (amounts["subtotal"], amounts["discount_amount"], amounts["discounted_subtotal"]) == (
        10000,
        300,
        9700,
    )
    response = client.patch(f"/api/cart/items/{item_id}", json={"quantity": 11})
    assert response.status == 409 and response.code == "QUANTITY_LIMIT_EXCEEDED"
    assert client.get("/api/cart").json()["items"][0]["quantity"] == 10
    Sku.objects.filter(pk=s.pk).update(stock_quantity=3)
    response = client.patch(f"/api/cart/items/{item_id}", json={"quantity": 5})
    assert response.status == 409 and response.code == "INSUFFICIENT_STOCK", response
    t_item = add_to_cart(client, t, 1).json()["items"][-1]["cart_item_id"]
    response = client.delete(f"/api/cart/items/{item_id}")
    assert response.status == 200
    body = response.json()
    assert [i["sku_id"] for i in body["items"]] == [t.pk] and body["amounts"]["subtotal"] == 400
    body = client.delete(f"/api/cart/items/{t_item}").json()
    assert body["items"] == [] and body["coupon"]["code"] == "OFF300"
    assert set(body["amounts"].values()) == {0}
    assert stock_of(s) == 3 and stock_of(t) == 10


# trace: FR-022, FR-023
def test_it_020_foreign_missing_and_ordered_items_are_not_found(base, hooks, catalog):
    from cart.models import CartItem

    hooks.clock(BASE_TIME)
    sku = catalog.sku(stock=10)
    owner = _buyer(base, "owner@example.com")
    order_with(owner, [(sku, 1)])
    ordered_item = CartItem.objects.get(
        cart__buyer__email="owner@example.com", cart__status="ordered"
    ).pk
    live_item = add_to_cart(owner, sku, 2).json()["items"][0]["cart_item_id"]
    intruder = _buyer(base, "intruder@example.com")
    add_to_cart(intruder, sku, 1)
    for client, target in (
        (intruder, live_item),
        (intruder, 999999),
        (intruder, "x1"),
        (owner, ordered_item),
    ):
        for response in (
            client.patch(f"/api/cart/items/{target}", json={"quantity": 1}),
            client.delete(f"/api/cart/items/{target}"),
        ):
            assert response.status == 404 and response.code == "CART_ITEM_NOT_FOUND", (
                target,
                response,
            )
    assert CartItem.objects.get(pk=live_item).quantity == 2
    assert CartItem.objects.get(pk=ordered_item).quantity == 1


# trace: FR-026, FR-020, FR-024
def test_it_021_amount_breakdown(base, hooks, catalog):
    hooks.clock(BASE_TIME)
    catalog.coupon("PCT10", "percent", 10)
    catalog.coupon("FIX1000", "fixed", 1000)
    catalog.coupon("PCT15", "percent", 15)
    scenarios = [
        ([4999], None, (4999, 0, 4999, 500, 549, 6048)),
        ([5000], None, (5000, 0, 5000, 0, 500, 5500)),
        ([5550], "PCT10", (5550, 555, 4995, 500, 549, 6044)),
        ([6000], "FIX1000", (6000, 1000, 5000, 0, 500, 5500)),
        ([800], "FIX1000", (800, 800, 0, 500, 50, 550)),
        ([1999], "PCT15", (1999, 299, 1700, 500, 220, 2420)),
    ]
    for index, (prices, coupon, expected) in enumerate(scenarios):
        client = _buyer(base, f"amount{index}@example.com")
        for price in prices:
            assert add_to_cart(client, catalog.sku(price=price, stock=5), 1).status == 200
        if coupon:
            assert client.post("/api/cart/coupon", json={"coupon_code": coupon}).status == 200
        amounts = client.get("/api/cart").json()["amounts"]
        actual = tuple(
            amounts[k]
            for k in (
                "subtotal",
                "discount_amount",
                "discounted_subtotal",
                "shipping_fee",
                "tax",
                "total",
            )
        )
        assert actual == expected, (prices, coupon, actual)


# trace: FR-024
def test_it_022_coupon_apply_errors_and_order(base, hooks, catalog):
    hooks.clock(BASE_TIME)
    catalog.coupon("VALID10")
    catalog.coupon("ABCDEFGHIJ-123456789")
    catalog.coupon(
        "FUTURE",
        valid_from=datetime(2027, 4, 11, tzinfo=JST),
        valid_to=datetime(2027, 4, 30, tzinfo=JST),
    )
    catalog.coupon(
        "PAST",
        valid_from=datetime(2027, 3, 1, tzinfo=JST),
        valid_to=datetime(2027, 4, 9, 23, 59, 59, tzinfo=JST),
    )
    catalog.coupon(
        "PASTMIN",
        min_purchase=99999,
        valid_from=datetime(2027, 3, 1, tzinfo=JST),
        valid_to=datetime(2027, 4, 9, tzinfo=JST),
    )
    catalog.coupon("MIN3000", "fixed", 500, min_purchase=3000)
    client = _buyer(base, "coupon@example.com")
    apply = lambda code: client.post("/api/cart/coupon", json={"coupon_code": code})  # noqa: E731
    assert client.get("/api/cart").status == 200
    response = apply("!!bad")
    assert response.status == 400 and response.code == "VALIDATION_ERROR"
    response = apply("VALID10")
    assert response.status == 409 and response.code == "CART_EMPTY"
    add_to_cart(client, catalog.sku(price=2999, stock=10), 1)
    response = apply("  abcdefghij-123456789 ")
    assert (
        response.status == 200 and response.json()["coupon"]["code"] == "ABCDEFGHIJ-123456789"
    ), response
    for code in ("VALID10", "ABCDEFGHIJ-123456789", "NOSUCH"):
        response = apply(code)
        assert response.status == 409 and response.code == "COUPON_ALREADY_APPLIED", (
            code,
            response,
        )
    assert client.get("/api/cart").json()["coupon"]["code"] == "ABCDEFGHIJ-123456789"
    assert client.delete("/api/cart/coupon").status == 200
    for code in ("ABCDEFGHIJ-1234567890", "AB@CD", "   "):
        response = apply(code)
        assert response.status == 400 and response.code == "VALIDATION_ERROR", (code, response)
    response = client.post("/api/cart/coupon", json={})
    assert response.status == 400 and response.code == "VALIDATION_ERROR"
    response = apply("NOSUCH")
    assert response.status == 409 and response.code == "COUPON_NOT_FOUND"
    response = apply("FUTURE")
    assert response.status == 409 and response.code == "COUPON_NOT_YET_VALID"
    assert response.json()["error"]["context"]["valid_from"] == "2027-04-11T00:00:00+09:00"
    response = apply("PAST")
    assert response.status == 409 and response.code == "COUPON_EXPIRED"
    assert response.json()["error"]["context"]["valid_to"] == "2027-04-09T23:59:59+09:00"
    response = apply("PASTMIN")
    assert response.status == 409 and response.code == "COUPON_EXPIRED"  # period before minimum
    response = apply("MIN3000")
    assert response.status == 409 and response.code == "COUPON_MINIMUM_NOT_MET"
    context = response.json()["error"]["context"]
    assert context["min_purchase_amount"] == 3000 and context["subtotal"] == 2999
    add_to_cart(client, catalog.sku(price=1, stock=10), 1)
    assert apply("MIN3000").status == 200
    assert client.get("/api/cart").json()["coupon"]["code"] == "MIN3000"


# trace: FR-024, NFR-OM-06
def test_it_023_coupon_period_second_boundaries(base, hooks, catalog):
    catalog.coupon(
        "APRIL",
        valid_from=datetime(2027, 4, 1, tzinfo=JST),
        valid_to=datetime(2027, 4, 30, 23, 59, 59, tzinfo=JST),
    )
    make_user("period@example.com")
    sku = catalog.sku(price=1000, stock=10)
    cases = [
        ("2027-03-31T23:59:59+09:00", 409, "COUPON_NOT_YET_VALID"),
        ("2027-04-01T00:00:00+09:00", 200, None),
        ("2027-04-30T23:59:59+09:00", 200, None),
        ("2027-04-30T23:59:59.900+09:00", 200, None),
        ("2027-05-01T00:00:00+09:00", 409, "COUPON_EXPIRED"),
    ]
    first = True
    for moment, status, code in cases:
        hooks.clock(moment)
        client = api_login(base, "period@example.com")
        if first:
            assert add_to_cart(client, sku, 1).status == 200
            first = False
        response = client.post("/api/cart/coupon", json={"coupon_code": "APRIL"})
        assert response.status == status and response.code == code, (moment, response)
        if status == 200:
            assert client.delete("/api/cart/coupon").status == 200


# trace: FR-025, FR-026
def test_it_024_coupon_remove_and_reevaluation(base, hooks, catalog):
    hooks.clock(BASE_TIME)
    catalog.coupon(
        "MIN3000",
        "fixed",
        500,
        min_purchase=3000,
        valid_to=datetime(2027, 4, 20, 23, 59, 59, tzinfo=JST),
    )
    client = _buyer(base, "reeval@example.com")
    item = add_to_cart(client, catalog.sku(price=1500, stock=10), 2).json()["items"][0][
        "cart_item_id"
    ]
    body = client.post("/api/cart/coupon", json={"coupon_code": "MIN3000"}).json()
    assert body["amounts"]["discount_amount"] == 500 and body["coupon"]["applicable"] is True
    body = client.patch(f"/api/cart/items/{item}", json={"quantity": 1}).json()
    assert body["coupon"]["code"] == "MIN3000" and body["coupon"]["applicable"] is False
    assert (
        body["coupon"]["unavailable_reason"] == "below_minimum"
        and body["amounts"]["discount_amount"] == 0
    )
    body = client.patch(f"/api/cart/items/{item}", json={"quantity": 2}).json()
    assert body["coupon"]["applicable"] is True and body["amounts"]["discount_amount"] == 500
    hooks.clock("2027-04-21T00:00:00+09:00")
    client = api_login(base, "reeval@example.com")
    body = client.get("/api/cart").json()
    assert (
        body["coupon"]["unavailable_reason"] == "expired"
        and body["amounts"]["discount_amount"] == 0
    )
    response = client.delete("/api/cart/coupon")
    assert response.status == 200 and response.json()["coupon"] is None
    assert (
        response.json()["amounts"]["discount_amount"] == 0
        and response.json()["amounts"]["subtotal"] == 3000
    )
    response = client.delete("/api/cart/coupon")
    assert response.status == 200 and response.json()["coupon"] is None


# trace: FR-020, FR-021, FR-025
def test_it_025_cart_created_only_by_fr020_021_025(base, hooks, catalog):
    from cart.models import Cart

    hooks.clock(BASE_TIME)
    catalog.coupon("VALID10")
    sku = catalog.sku(stock=5)
    empty_sku = catalog.sku(stock=0)
    x = _buyer(base, "nocart@example.com")
    assert x.patch("/api/cart/items/999999", json={"quantity": 1}).status == 404
    assert x.delete("/api/cart/items/999999").status == 404
    response = x.post("/api/cart/coupon", json={"coupon_code": "VALID10"})
    assert response.status == 409 and response.code == "CART_EMPTY", response
    assert Cart.objects.filter(buyer__email="nocart@example.com").count() == 0
    w = _buyer(base, "failedadd@example.com")
    assert add_to_cart(w, sku, 11).status == 409
    assert add_to_cart(w, empty_sku, 1).status == 409
    assert Cart.objects.filter(buyer__email="failedadd@example.com").count() == 0
    assert x.get("/api/cart").status == 200 and x.get("/api/cart").json()["items"] == []
    assert Cart.objects.filter(buyer__email="nocart@example.com", status="active").count() == 1
    y = _buyer(base, "addcart@example.com")
    assert add_to_cart(y, sku, 1).status == 200
    assert Cart.objects.filter(buyer__email="addcart@example.com", status="active").count() == 1
    z = _buyer(base, "removecoupon@example.com")
    assert z.delete("/api/cart/coupon").status == 200
    assert (
        Cart.objects.filter(buyer__email="removecoupon@example.com", status="active").count() == 1
    )


# trace: FR-021
def test_it_026_concurrent_add_same_sku(base, hooks, catalog):
    from cart.models import CartItem

    hooks.clock(BASE_TIME)
    sku = catalog.sku(stock=50)
    client = _buyer(base, "race.add@example.com")
    for trial in range(10):
        CartItem.objects.filter(cart__buyer__email="race.add@example.com").delete()
        assert add_to_cart(client, sku, 8).status == 200
        results, spread = concurrently([lambda: add_to_cart(client, sku, 2)] * 2)
        assert spread <= 0.010, f"trial {trial}: send spread {spread * 1000:.1f}ms"
        assert statuses(results) == [200, 409], (trial, results)
        assert [r.code for r in results if r.status == 409] == ["QUANTITY_LIMIT_EXCEEDED"]
        assert (
            CartItem.objects.get(cart__buyer__email="race.add@example.com", sku=sku).quantity == 10
        )


# trace: SCR-005, FR-020, FR-021, FR-024
def test_it_027_cart_screen(base, hooks, catalog):
    hooks.clock(BASE_TIME)
    catalog.coupon("SCREEN10")
    catalog.coupon("BIGMIN", "fixed", 100, min_purchase=99999)
    product = catalog.product("画面カート商品")
    sku = catalog.sku(product, price=1000, stock=10, spec="標準")
    make_user("cart.screen@example.com")
    client = screen_login(base, "cart.screen@example.com")
    detail = f"/products/{product.pk}"
    response = client.submit(
        detail, f"/products/{product.pk}/add-to-cart", {"sku_id": sku.pk, "quantity": "2"}
    )
    assert response.status == 302 and response.location == detail, response
    text = visible_text(client.follow(response).text)
    assert "カートに追加しました" in text and "カート（2点）" in text
    cart_text = visible_text(client.get("/cart").text)
    for expected in ("1,100", "小計", "割引", "送料", "消費税", "合計", "2,000"):
        assert expected in cart_text, expected
    response = client.follow(
        client.submit("/cart", "/cart/coupon/apply", {"coupon_code": "SCREEN10"})
    )
    text = visible_text(response.text)
    assert "クーポンを適用しました" in text and "SCREEN10" in text and "200" in text
    client.follow(client.submit("/cart", "/cart/coupon/remove", {}))
    response = client.follow(
        client.submit("/cart", "/cart/coupon/apply", {"coupon_code": "BIGMIN"})
    )
    text = visible_text(response.text)
    assert "99,999" in text and "2,000" in text
