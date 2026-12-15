# trace: NFR-LG-06, NFR-LG-09, NFR-US-03
"""IT-091〜IT-093: business-rule parity of screen and API, JIS X 0401
prefectures and JIS level 3/4 characters.

Expected values: NFR-LG-06 / VUL-07 (same rules from screens and API, no
bypass), NFR-LG-09 (47 prefectures of JIS X 0401, names written here
from the standard), NFR-US-03 (UTF-8 characters incl. JIS X 0213 level
3/4 kanji are stored and displayed unchanged; Japanese only).
"""

from __future__ import annotations

import re

import pytest

from tests.integration._helpers import (
    BASE_TIME,
    PASSWORD,
    SHIPPING,
    Http,
    add_to_cart,
    api_login,
    csrf_post,
    make_user,
    order_with,
    screen_login,
    visible_text,
)

pytestmark = pytest.mark.django_db(transaction=True)

# JIS X 0401 都道府県コード（01〜47）と名称
JIS_X_0401 = {
    "01": "北海道",
    "02": "青森県",
    "03": "岩手県",
    "04": "宮城県",
    "05": "秋田県",
    "06": "山形県",
    "07": "福島県",
    "08": "茨城県",
    "09": "栃木県",
    "10": "群馬県",
    "11": "埼玉県",
    "12": "千葉県",
    "13": "東京都",
    "14": "神奈川県",
    "15": "新潟県",
    "16": "富山県",
    "17": "石川県",
    "18": "福井県",
    "19": "山梨県",
    "20": "長野県",
    "21": "岐阜県",
    "22": "静岡県",
    "23": "愛知県",
    "24": "三重県",
    "25": "滋賀県",
    "26": "京都府",
    "27": "大阪府",
    "28": "兵庫県",
    "29": "奈良県",
    "30": "和歌山県",
    "31": "鳥取県",
    "32": "島根県",
    "33": "岡山県",
    "34": "広島県",
    "35": "山口県",
    "36": "徳島県",
    "37": "香川県",
    "38": "愛媛県",
    "39": "高知県",
    "40": "福岡県",
    "41": "佐賀県",
    "42": "長崎県",
    "43": "熊本県",
    "44": "大分県",
    "45": "宮崎県",
    "46": "鹿児島県",
    "47": "沖縄県",
}
# JIS X 0213: 第3水準 𠀋(1-14-2)・𠮟(1-47-52)・剝(1-15-94)、第4水準 𩸽
# (2-93-?)・𠂉(2-1-2)
LEVEL34 = "𠀋𠮟剝𩸽𠂉"


# trace: NFR-LG-06
def _cart_quantity(user_email: str, sku) -> int:
    from cart.models import CartItem

    item = CartItem.objects.filter(
        cart__buyer__email=user_email, cart__status="active", sku=sku
    ).first()
    return item.quantity if item else 0


# trace: NFR-LG-06
def _screen_add(client: Http, sku, quantity: int):
    page = f"/products/{sku.product_id}"
    return client.submit(
        page,
        f"/products/{sku.product_id}/add-to-cart",
        {"sku_id": str(sku.pk), "quantity": str(quantity)},
    )


# trace: NFR-LG-06
def test_it_091_business_rules_are_the_same_from_screen_and_api(base, hooks, catalog):
    from cart.models import Cart
    from orders.models import Order

    hooks.clock(BASE_TIME)
    for email in ("rule.api@example.com", "rule.screen@example.com"):
        make_user(email)
    make_user("rule.admin@example.com", role="admin", name="管理 一子")
    api = api_login(base, "rule.api@example.com")
    screen = screen_login(base, "rule.screen@example.com")
    results = {}
    # (1) quantity limit per SKU: 10 accepted, the 11th rejected
    #     (FR-021, CMN quantity rule).
    wide = catalog.sku(catalog.product("上限確認"), price=100, stock=50)
    api_10 = add_to_cart(api, wide, 10).status
    screen_10 = _screen_add(screen, wide, 10).status
    api_11 = add_to_cart(api, wide, 1)
    _screen_add(screen, wide, 1)
    results["limit"] = (
        api_10,
        screen_10,
        api_11.status,
        api_11.code,
        _cart_quantity("rule.api@example.com", wide),
        _cart_quantity("rule.screen@example.com", wide),
    )
    assert results["limit"] == (200, 302, 409, "QUANTITY_LIMIT_EXCEEDED", 10, 10), results
    # (2) stock: a quantity beyond the stock is rejected from both
    #     channels and nothing is added.
    small = catalog.sku(catalog.product("在庫確認"), price=100, stock=3)
    api_over = add_to_cart(api, small, 4)
    screen_over = _screen_add(screen, small, 4)
    assert api_over.status == 409 and api_over.code == "INSUFFICIENT_STOCK", api_over
    # the screen rejects with its error display (re-rendered page or
    # redirect with a message)
    shown = screen.follow(screen_over) if screen_over.status == 302 else screen_over
    assert shown.status == 200 and "在庫" in visible_text(shown.text), visible_text(shown.text)[
        :500
    ]
    assert (
        _cart_quantity("rule.api@example.com", small) == 0
        and _cart_quantity("rule.screen@example.com", small) == 0
    )
    # (3) coupon minimum purchase amount: below rejected, at the minimum
    #     accepted (both channels).
    catalog.coupon("MIN3000", discount_type="fixed", value=300, min_purchase=3000)
    for email in ("rule.api@example.com", "rule.screen@example.com"):
        Cart.objects.filter(buyer__email=email).delete()
    item = catalog.sku(catalog.product("最低額確認"), price=1000, stock=20)
    add_to_cart(api, item, 2)
    _screen_add(screen, item, 2)
    api_below = api.post("/api/cart/coupon", json={"coupon_code": "MIN3000"})
    screen.submit("/cart", "/cart/coupon/apply", {"coupon_code": "MIN3000"})
    coupon_of = {
        email: Cart.objects.get(buyer__email=email, status="active").coupon_id
        for email in ("rule.api@example.com", "rule.screen@example.com")
    }
    assert api_below.status == 409 and api_below.code == "COUPON_MINIMUM_NOT_MET", api_below
    assert coupon_of == {"rule.api@example.com": None, "rule.screen@example.com": None}, coupon_of
    add_to_cart(api, item, 1)
    _screen_add(screen, item, 1)  # subtotal 3,000 = minimum
    assert api.post("/api/cart/coupon", json={"coupon_code": "MIN3000"}).status == 200
    screen.submit("/cart", "/cart/coupon/apply", {"coupon_code": "MIN3000"})
    applied = {
        email: Cart.objects.get(buyer__email=email, status="active").coupon_id is not None
        for email in ("rule.api@example.com", "rule.screen@example.com")
    }
    assert applied == {"rule.api@example.com": True, "rule.screen@example.com": True}, applied
    # (4) state transition: a shipped order cannot be cancelled by the
    #     buyer from either channel; the screen request is sent directly
    #     (no displayed button) so the rule cannot be bypassed outside
    #     the screen flow.
    admin = api_login(base, "rule.admin@example.com")
    shipped = {}
    for email, client in (
        ("rule.api@example.com", api),
        ("rule.screen@example.com", api_login(base, "rule.screen@example.com")),
    ):
        for cart in Cart.objects.filter(buyer__email=email, status="active"):
            cart.items.all().delete()
            cart.coupon = None
            cart.save()
        oid = order_with(client, [(catalog.sku(price=500, stock=5), 1)])["order_id"]
        assert client.post(f"/api/orders/{oid}/payment", json={}).status == 200
        assert admin.post(f"/api/admin/orders/{oid}/shipment", json={}).status == 200
        shipped[email] = oid
    api_cancel = api.post(f"/api/orders/{shipped['rule.api@example.com']}/cancel")
    screen_cancel = csrf_post(screen, f"/orders/{shipped['rule.screen@example.com']}/cancel", {})
    assert api_cancel.status == 409 and api_cancel.code == "INVALID_ORDER_STATUS", api_cancel
    assert screen_cancel.status == 302
    page = visible_text(screen.follow(screen_cancel).text)
    assert "キャンセルできません" in page, page[:500]
    assert set(Order.objects.filter(pk__in=shipped.values()).values_list("status", flat=True)) == {
        "shipped"
    }


# trace: NFR-LG-09
def test_it_092_prefectures_follow_jis_x_0401(base, hooks, catalog):
    from orders.models import Order

    hooks.clock(BASE_TIME)
    make_user("pref.buyer@example.com")
    make_user("pref.admin@example.com", role="admin", name="管理 一子")
    sku = catalog.sku(price=100, stock=500)
    buyer = api_login(base, "pref.buyer@example.com")
    admin = api_login(base, "pref.admin@example.com")
    names = {}
    for code, expected in JIS_X_0401.items():
        assert add_to_cart(buyer, sku, 1).status == 200
        order = buyer.post("/api/orders", json={**SHIPPING, "prefecture_code": code})
        assert order.status == 201, (code, order)
        oid = order.json()["order_id"]
        mine = buyer.get(f"/api/orders/{oid}").json()["shipping_address"]
        theirs = admin.get(f"/api/admin/orders/{oid}").json()["shipping_address"]
        names[code] = (mine["prefecture_code"], mine["prefecture_name"], theirs["prefecture_name"])
        assert names[code] == (code, expected, expected), (code, names[code])
    assert len(names) == 47
    created = Order.objects.count()
    add_to_cart(buyer, sku, 1)
    for invalid in ("00", "48", "1", "AA", "130", "", "１３"):
        response = buyer.post("/api/orders", json={**SHIPPING, "prefecture_code": invalid})
        assert response.status == 400 and response.code == "VALIDATION_ERROR", (invalid, response)
        assert [d["field"] for d in response.json()["error"]["details"]] == ["prefecture_code"], (
            invalid,
            response,
        )
    assert Order.objects.count() == created


# trace: NFR-US-03
def test_it_093_jis_level3_and_level4_kanji_round_trip(base, hooks, catalog):
    from accounts.models import User
    from orders.models import Order

    hooks.clock(BASE_TIME)
    sku = catalog.sku(catalog.product("文字確認"), price=1000, stock=10)
    make_user("char.admin@example.com", role="admin", name="管理 一子")
    name = f"文字{LEVEL34}"
    address1 = f"架空市{LEVEL34}町1-2"
    visitor = Http(base)
    signup = visitor.submit(
        "/signup",
        "/signup",
        {
            "email": "char.buyer@example.com",
            "password": PASSWORD,
            "password_confirmation": PASSWORD,
            "name": name,
        },
    )
    assert signup.status == 302, signup
    assert User.objects.get(email="char.buyer@example.com").name == name
    buyer = screen_login(base, "char.buyer@example.com")
    assert _screen_add(buyer, sku, 1).status == 302
    form = {
        "recipient_name": name,
        "postal_code": "1000001",
        "prefecture_code": "13",
        "address1": address1,
        "address2": f"{LEVEL34}棟",
        "phone": "0312345678",
    }
    placed = buyer.submit("/checkout", "/checkout", form)
    assert placed.status == 302 and re.search(r"/orders/\d+/complete", placed.location or ""), (
        placed
    )
    order = Order.objects.get(buyer__email="char.buyer@example.com")
    address = order.shipping_address
    assert (address.recipient_name, address.address1, address.address2) == (
        name,
        address1,
        f"{LEVEL34}棟",
    )
    detail = buyer.get(f"/orders/{order.pk}")
    admin = screen_login(base, "char.admin@example.com")
    admin_detail = admin.get(f"/admin/orders/{order.pk}")
    for page in (detail, admin_detail):
        assert page.status == 200 and 'lang="ja"' in page.text
        text = visible_text(page.text)
        for value in (name, address1, f"{LEVEL34}棟"):
            assert value in text, value
    assert "\ufffd" not in detail.text + admin_detail.text
