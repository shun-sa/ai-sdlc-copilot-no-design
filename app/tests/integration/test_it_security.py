# trace: NFR-SC-05, NFR-SC-03, FR-022, FR-023, FR-031, FR-034, SCR-001
# trace: SCR-002, SCR-003, SCR-004, SCR-005, SCR-006, SCR-007, SCR-008
# trace: SCR-009, SCR-010, SCR-101, SCR-102, SCR-103, SCR-901
"""Integration cases IT-064, IT-065 and IT-070: screen security (CSRF,
other buyers' resources) and the UI-44 notice.

Requests are sent over real HTTP to the screens, bypassing the screen
controls (NFR-SC-03 / NFR-SC-05 test methods).
"""

from __future__ import annotations

import pytest

from tests.integration._helpers import (
    BASE_TIME,
    PASSWORD,
    UI44,
    Http,
    add_to_cart,
    api_login,
    csrf_post,
    make_user,
    order_with,
    screen_login,
    stock_of,
    visible_text,
)

pytestmark = pytest.mark.django_db(transaction=True)
EVIL = {"Origin": "http://evil.example", "Referer": "http://evil.example/attack.html"}


# trace: NFR-SC-05
def _state(sku):
    from accounts.models import User
    from cart.models import Cart, CartItem
    from orders.models import Order, PaymentRecord

    return (
        User.objects.count(),
        list(CartItem.objects.order_by("id").values_list("id", "quantity")),
        list(Cart.objects.order_by("id").values_list("id", "status", "coupon_id")),
        list(Order.objects.order_by("id").values_list("id", "status")),
        PaymentRecord.objects.count(),
        stock_of(sku),
    )


# trace: NFR-SC-05
def test_it_064_csrf_rejected_for_every_screen_update(base, hooks, catalog):
    from cart.models import CartItem

    hooks.clock(BASE_TIME)
    catalog.coupon("CSRF10")
    product = catalog.product("CSRF商品")
    sku = catalog.sku(product, stock=20)
    make_user("csrf.buyer@example.com")
    make_user("csrf.admin@example.com", role="admin", name="管理 一子")
    api = api_login(base, "csrf.buyer@example.com")
    created = order_with(api, [(sku, 1)])["order_id"]
    paid = order_with(api, [(sku, 1)])["order_id"]
    api.post(f"/api/orders/{paid}/payment", json={})
    add_to_cart(api, sku, 2)
    item = CartItem.objects.get(cart__status="active").pk
    buyer = screen_login(base, "csrf.buyer@example.com")
    admin = screen_login(base, "csrf.admin@example.com")
    before = _state(sku)
    buyer_posts = [
        (f"/products/{product.pk}/add-to-cart", {"sku_id": sku.pk, "quantity": 1}),
        (f"/cart/items/{item}/quantity", {"quantity": 5}),
        (f"/cart/items/{item}/delete", {}),
        ("/cart/coupon/apply", {"coupon_code": "CSRF10"}),
        ("/cart/coupon/remove", {}),
        (
            "/checkout",
            {
                "recipient_name": "攻撃",
                "postal_code": "1234567",
                "prefecture_code": "13",
                "address1": "住所",
                "address2": "",
                "phone": "0312345678",
            },
        ),
        (f"/orders/{created}/payment", {"instruction": "approve"}),
        (f"/orders/{created}/cancel", {}),
        ("/logout", {}),
    ]
    admin_posts = [
        (f"/admin/orders/{paid}/ship", {"tracking_number": "X1"}),
        (f"/admin/orders/{paid}/deliver", {}),
        (f"/admin/orders/{paid}/cancel", {}),
        ("/logout", {}),
    ]
    for client, posts in ((buyer, buyer_posts), (admin, admin_posts)):
        for path, data in posts:
            response = client.post(path, form=data, headers=EVIL)
            assert response.status == 403, (path, response.status)
    # a valid token sent from another origin is rejected as well
    form = {"csrfmiddlewaretoken": buyer.cookies["csrftoken"], "sku_id": sku.pk, "quantity": 1}
    assert buyer.post(f"/products/{product.pk}/add-to-cart", form=form, headers=EVIL).status == 403
    visitor = Http(base)
    visitor.get("/signup")
    assert (
        visitor.post(
            "/signup",
            form={
                "email": "csrf.new@example.com",
                "password": PASSWORD,
                "password_confirmation": PASSWORD,
                "name": "攻撃",
            },
            headers=EVIL,
        ).status
        == 403
    )
    assert (
        visitor.post(
            "/login", form={"email": "csrf.buyer@example.com", "password": PASSWORD}, headers=EVIL
        ).status
        == 403
    )
    assert _state(sku) == before
    assert buyer.get("/cart").status == 200 and admin.get("/admin/orders").status == 200


# trace: NFR-SC-03, FR-022, FR-023, FR-031, FR-034
def test_it_065_screen_posts_on_other_buyers_resources(base, hooks, catalog):
    from cart.models import CartItem
    from orders.models import Order, PaymentRecord

    hooks.clock(BASE_TIME)
    sku = catalog.sku(stock=20)
    make_user("victim@example.com")
    make_user("attacker@example.com")
    victim = api_login(base, "victim@example.com")
    oid = order_with(victim, [(sku, 2)])["order_id"]
    add_to_cart(victim, sku, 3)
    item = CartItem.objects.get(cart__buyer__email="victim@example.com", cart__status="active").pk
    attacker = screen_login(base, "attacker@example.com")
    stock = stock_of(sku)
    for path, data in (
        (f"/orders/{oid}/payment", {"instruction": "approve"}),
        (f"/orders/{oid}/cancel", {}),
        (f"/cart/items/{item}/quantity", {"quantity": 1}),
        (f"/cart/items/{item}/delete", {}),
    ):
        response = csrf_post(attacker, path, data)
        assert response.status == 404 and "見つかりません" in visible_text(response.text), (
            path,
            response.status,
        )
    assert Order.objects.get(pk=oid).status == "created" and PaymentRecord.objects.count() == 0
    assert CartItem.objects.get(pk=item).quantity == 3 and stock_of(sku) == stock


# UI-44 is also asserted on SCR-009, SCR-010, SCR-101, SCR-102, SCR-103
# and SCR-901 (file header trace; the definition trace below is one
# line of at most 72 columns).
# trace: SCR-001,SCR-002,SCR-003,SCR-004,SCR-005,SCR-006,SCR-007,SCR-008
def test_it_070_ui44_notice_on_every_screen(base, hooks, catalog):
    hooks.clock(BASE_TIME)
    product = catalog.product("表示確認")
    sku = catalog.sku(product, stock=20)
    make_user("ui44.buyer@example.com")
    make_user("ui44.admin@example.com", role="admin", name="管理 一子")
    api = api_login(base, "ui44.buyer@example.com")
    oid = order_with(api, [(sku, 1)])["order_id"]
    add_to_cart(api, sku, 1)
    visitor, buyer, admin = (
        Http(base),
        screen_login(base, "ui44.buyer@example.com"),
        screen_login(base, "ui44.admin@example.com"),
    )
    pages = [
        (visitor, "/", 200),
        (visitor, f"/products/{product.pk}", 200),
        (visitor, "/signup", 200),
        (visitor, "/login", 200),
        (visitor, "/products/999999", 404),
        (buyer, "/cart", 200),
        (buyer, "/checkout", 200),
        (buyer, f"/orders/{oid}/complete", 200),
        (buyer, f"/orders/{oid}/payment", 200),
        (buyer, "/orders", 200),
        (buyer, f"/orders/{oid}", 200),
        (buyer, "/admin/orders", 403),
        (admin, "/admin/skus", 200),
        (admin, "/admin/orders", 200),
        (admin, f"/admin/orders/{oid}", 200),
    ]
    for client, path, status in pages:
        response = client.get(path)
        assert response.status == status, (path, response.status)
        assert UI44 in visible_text(response.text), path
    response = buyer.post("/cart/coupon/apply", form={"coupon_code": "X"}, headers=EVIL)
    assert response.status == 403 and UI44 in visible_text(response.text)
    hooks.order_failure(True)
    response = buyer.submit(
        "/checkout",
        "/checkout",
        {
            "recipient_name": "表示 確認",
            "postal_code": "1234567",
            "prefecture_code": "13",
            "address1": "住所",
            "address2": "",
            "phone": "0312345678",
        },
    )
    assert response.status == 500 and UI44 in visible_text(response.text), response.status
