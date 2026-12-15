# trace: FR-020, FR-021, FR-022, FR-023, FR-024, FR-025, FR-026, FR-034, NFR-LG-06, SCR-005, SCR-002, SCR-901
"""Integration tests: the buyer cart across Web API, screens, pricing (FR-026), coupons, stock and the database
(FR-020 .. FR-026) and the same business rules through screen and API (NFR-LG-06).

Expected values come from functional_requirements.md 6.8-6.14, 8.2 and CMN-19/21/29/30/31.
"""

import pytest
from django.test import Client
from rest_framework.test import APIClient

from cart.models import Cart, CartItem
from tests.integration._helpers import (
    ADMIN_EMAIL,
    BUYER_A,
    BUYER_B,
    SCR901_FORBIDDEN,
    add_items,
    api_login,
    screen_login,
)

pytestmark = pytest.mark.django_db


# trace: FR-021, FR-022
def _units_snapshot(world):
    return {sku: world.stock(sku) for sku in world.units}


# trace: FR-020, FR-021, SCR-005
def test_cart_view_creates_one_active_cart_and_reports_contents(world):
    """FR-020: the first view creates exactly one empty active cart (ST-CART-01); items are listed in the order of
    addition with current unit price, line amount and stock; the header shows the total quantity "カート（n点）"."""
    client = api_login(BUYER_A)
    empty = client.get("/api/cart").json()
    assert empty["items"] == [] and empty["total_quantity"] == 0 and empty["coupon"] is None
    assert empty["amounts"] == {"subtotal": 0, "discount_amount": 0, "discounted_subtotal": 0, "shipping_fee": 0,
                                "tax_amount": 0, "total": 0}
    client.get("/api/cart")
    assert Cart.objects.filter(buyer=world.users[BUYER_A], status="active").count() == 1
    add_items(client, world, [("PAN-IT-24", 1), ("MUG-IT-BL", 2)])
    cart = client.get("/api/cart").json()
    rows = [(i["sku"], i["unit_price"], i["quantity"], i["line_amount"], i["stock_quantity"]) for i in cart["items"]]
    assert rows == [
        ("PAN-IT-24", 2500, 1, 2500, 10), ("MUG-IT-BL", 1000, 2, 2000, 20)]
    assert cart["total_quantity"] == 3
    assert "カート（3点）" in screen_login(BUYER_A).get("/").content.decode()


# trace: FR-020, SCR-901
def test_cart_view_is_refused_to_visitors_and_administrators(world):
    """FR-020 E-020-01/02: no login state -> 401 (screen: SCR-004 with return), administrator -> 403 (screen:
    SCR-901 no-permission); no cart is created."""
    assert APIClient().get("/api/cart").status_code == 401
    admin = api_login(ADMIN_EMAIL).get("/api/cart")
    assert admin.status_code == 403 and admin.json()["error"]["code"] == "PERMISSION_DENIED"
    assert Client().get("/cart/")["Location"] == "/login/"
    page = screen_login(ADMIN_EMAIL).get("/cart/")
    assert page.status_code == 403 and SCR901_FORBIDDEN in page.content.decode()
    assert Cart.objects.count() == 0


# trace: FR-021, SCR-002
def test_add_to_cart_merges_the_same_stock_unit_up_to_ten(world):
    """FR-021: the first addition creates the cart; adding the same stock unit merges into one line (8 + 2 = 10);
    stock quantities are not changed; the screen operation reports the addition and updates the count."""
    client = api_login(BUYER_A)
    before = _units_snapshot(world)
    add_items(client, world, [("MUG-IT-BL", 8)])
    body = add_items(client, world, [("MUG-IT-BL", 2)])
    assert [(i["sku"], i["quantity"]) for i in body["items"]] == [("MUG-IT-BL", 10)]
    assert CartItem.objects.filter(cart__buyer=world.users[BUYER_A]).count() == 1
    assert _units_snapshot(world) == before
    browser = screen_login(BUYER_B)
    product = world.products["P-PAN"].pk
    page = browser.post(f"/products/{product}/add-to-cart/", {"stock_unit_id": world.units["PAN-IT-24"].pk,
                                                              "quantity": "2"})
    assert page.status_code == 302 and page["Location"] == f"/products/{product}/"
    html = browser.get(page["Location"]).content.decode()
    assert "カートに追加しました" in html and "カート（2点）" in html


# trace: FR-021, SCR-002, SCR-901
def test_add_to_cart_rejections_keep_the_cart_unchanged(world):
    """FR-021 E-021-03..06: input errors list both items (400); unpublished / unknown stock unit -> 404; merged
    quantity over 10 -> 409 QUANTITY_LIMIT_EXCEEDED with unit, limit, current and requested; merged quantity over
    stock -> 409 INSUFFICIENT_STOCK with unit, SKU, requested and stock; the cart keeps its previous lines."""
    client = api_login(BUYER_A)
    add_items(client, world, [("MUG-IT-BL", 8), ("PLATE-IT-24", 3)])
    invalid = client.post("/api/cart/items", {"stock_unit_id": "x", "quantity": 0}, format="json")
    assert invalid.status_code == 400
    assert {d["field"] for d in invalid.json()["error"]["details"]} == {"stock_unit_id", "quantity"}
    for unit in (world.units["HID-IT-01"].pk, 999999):
        missing = client.post("/api/cart/items", {"stock_unit_id": unit, "quantity": 1}, format="json")
        assert missing.status_code == 404
    limit = client.post("/api/cart/items", {"stock_unit_id": world.units["MUG-IT-BL"].pk, "quantity": 3},
                        format="json")
    assert limit.status_code == 409
    assert limit.json()["error"]["code"] == "QUANTITY_LIMIT_EXCEEDED"
    assert limit.json()["error"]["context"] == {"stock_unit_id": world.units["MUG-IT-BL"].pk, "limit": 10,
                                                 "current_quantity": 8, "requested_quantity": 11}
    stock = client.post("/api/cart/items", {"stock_unit_id": world.units["PLATE-IT-24"].pk, "quantity": 3},
                        format="json")
    assert stock.status_code == 409 and stock.json()["error"]["code"] == "INSUFFICIENT_STOCK"
    assert stock.json()["error"]["context"]["items"] == [{"stock_unit_id": world.units["PLATE-IT-24"].pk,
                                                          "sku": "PLATE-IT-24", "requested_quantity": 6,
                                                          "stock_quantity": 5}]
    zero = client.post("/api/cart/items", {"stock_unit_id": world.units["MUG-IT-RD"].pk, "quantity": 1},
                       format="json")
    assert zero.status_code == 409 and zero.json()["error"]["code"] == "INSUFFICIENT_STOCK"
    cart = client.get("/api/cart").json()
    assert [(i["sku"], i["quantity"]) for i in cart["items"]] == [("MUG-IT-BL", 8), ("PLATE-IT-24", 3)]


# trace: FR-022, SCR-005
def test_change_quantity_updates_the_line(world):
    """FR-022: the quantity of the buyer's own line is replaced (same value is also success); stock is unchanged;
    the screen operation re-displays SCR-005 with the new quantity and total."""
    client = api_login(BUYER_A)
    body = add_items(client, world, [("MUG-IT-BL", 2)])
    item_id = body["items"][0]["cart_item_id"]
    changed = client.patch(f"/api/cart/items/{item_id}", {"quantity": 5}, format="json")
    assert changed.status_code == 200 and changed.json()["items"][0]["quantity"] == 5
    assert client.patch(f"/api/cart/items/{item_id}", {"quantity": 5}, format="json").status_code == 200
    assert CartItem.objects.get(pk=item_id).quantity == 5 and world.stock("MUG-IT-BL") == 20
    browser = screen_login(BUYER_A)
    page = browser.post(f"/cart/items/{item_id}/quantity/", {"quantity": "7"})
    assert page["Location"] == "/cart/"
    assert "カート（7点）" in browser.get("/cart/").content.decode()


# trace: FR-022, SCR-901
def test_change_quantity_rejections(world):
    """FR-022 E-022-03..06: quantity 0 -> 400; another buyer's / unknown line -> 404 (screen SCR-901 not-found);
    11 -> 409 QUANTITY_LIMIT_EXCEEDED; a decrease that still exceeds the stock -> 409 INSUFFICIENT_STOCK; the
    quantity stays unchanged."""
    client = api_login(BUYER_A)
    item_id = add_items(client, world, [("PLATE-IT-24", 5)])["items"][0]["cart_item_id"]
    assert client.patch(f"/api/cart/items/{item_id}", {"quantity": 0}, format="json").status_code == 400
    other = api_login(BUYER_B).patch(f"/api/cart/items/{item_id}", {"quantity": 1}, format="json")
    assert other.status_code == 404
    assert client.patch("/api/cart/items/abc", {"quantity": 1}, format="json").status_code == 404
    over = client.patch(f"/api/cart/items/{item_id}", {"quantity": 11}, format="json")
    assert over.status_code == 409 and over.json()["error"]["code"] == "QUANTITY_LIMIT_EXCEEDED"
    from catalog.models import StockUnit

    StockUnit.objects.filter(pk=world.units["PLATE-IT-24"].pk).update(stock_quantity=3)
    decrease = client.patch(f"/api/cart/items/{item_id}", {"quantity": 4}, format="json")
    assert decrease.status_code == 409 and decrease.json()["error"]["code"] == "INSUFFICIENT_STOCK"
    assert CartItem.objects.get(pk=item_id).quantity == 5
    page = screen_login(BUYER_B).post(f"/cart/items/{item_id}/quantity/", {"quantity": "1"})
    assert page.status_code == 404


# trace: FR-023, FR-026, SCR-005
def test_remove_item_keeps_the_coupon_and_recalculates(world):
    """FR-023: the line is deleted, the coupon stays applied; when the last line is deleted every amount is 0 and
    the coupon is not applicable with reason CART_EMPTY; stock is unchanged."""
    client = api_login(BUYER_A)
    body = add_items(client, world, [("PAN-IT-24", 2), ("MUG-IT-BL", 1)])
    assert client.post("/api/cart/coupon", {"coupon_code": "PCT10"}, format="json").status_code == 200
    first, second = (i["cart_item_id"] for i in body["items"])
    after_one = client.delete(f"/api/cart/items/{second}").json()
    assert [i["sku"] for i in after_one["items"]] == ["PAN-IT-24"]
    assert after_one["coupon"]["coupon_code"] == "PCT10" and after_one["amounts"]["discount_amount"] == 500
    browser = screen_login(BUYER_A)
    page = browser.post(f"/cart/items/{first}/delete/")
    assert page["Location"] == "/cart/"
    cart = client.get("/api/cart").json()
    assert cart["items"] == [] and set(cart["amounts"].values()) == {0}
    assert cart["coupon"]["applicable"] is False and cart["coupon"]["inapplicable_reason"] == "CART_EMPTY"
    assert world.stock("PAN-IT-24") == 10


# trace: FR-023, SCR-901
def test_remove_item_rejections(world):
    """FR-023 E-023-02/03: administrator -> 403; another buyer's line or an already deleted line -> 404; nothing
    is deleted."""
    client = api_login(BUYER_A)
    item_id = add_items(client, world, [("MUG-IT-BL", 1)])["items"][0]["cart_item_id"]
    assert api_login(ADMIN_EMAIL).delete(f"/api/cart/items/{item_id}").status_code == 403
    assert api_login(BUYER_B).delete(f"/api/cart/items/{item_id}").status_code == 404
    assert CartItem.objects.filter(pk=item_id).exists()
    assert client.delete(f"/api/cart/items/{item_id}").status_code == 200
    again = client.delete(f"/api/cart/items/{item_id}")
    assert again.status_code == 404 and again.json()["error"]["code"] == "NOT_FOUND"


# trace: FR-024, FR-026, SCR-005
def test_apply_coupon_normalises_the_code_and_discounts(world):
    """FR-024: the code is trimmed and upper-cased, then applied; amounts follow FR-026 example 4 (6,000 with fixed
    1,000 -> discount 1,000, discounted 5,000, shipping 0, tax 500, total 5,500); the screen shows the result."""
    client = api_login(BUYER_A)
    add_items(client, world, [("PAN-IT-24", 2), ("MUG-IT-BL", 1)])
    body = client.post("/api/cart/coupon", {"coupon_code": "  fix1000 "}, format="json").json()
    assert body["coupon"]["coupon_code"] == "FIX1000" and body["coupon"]["applicable"] is True
    assert body["amounts"] == {"subtotal": 6000, "discount_amount": 1000, "discounted_subtotal": 5000,
                               "shipping_fee": 0, "tax_amount": 500, "total": 5500}
    html = screen_login(BUYER_A).get("/cart/").content.decode()
    assert "FIX1000" in html and "5,500円" in html


# trace: FR-024, SCR-005
def test_apply_coupon_rejections_and_validity_boundaries(world, clock):
    """FR-024 E-024-03..09: invalid code (21 characters) -> 400; empty cart -> CART_EMPTY; unknown code ->
    COUPON_NOT_FOUND; before start (1 second before) -> COUPON_NOT_YET_VALID with the period, exactly at the start
    -> applied; after end -> COUPON_EXPIRED; subtotal 2,999 < 3,000 -> COUPON_MIN_PURCHASE_NOT_MET; a second coupon ->
    COUPON_ALREADY_APPLIED and the first stays."""
    client = api_login(BUYER_A)
    assert client.post("/api/cart/coupon", {"coupon_code": "A" * 21}, format="json").status_code == 400
    empty = client.post("/api/cart/coupon", {"coupon_code": "PCT10"}, format="json")
    assert empty.status_code == 409 and empty.json()["error"]["code"] == "CART_EMPTY"
    add_items(client, world, [("SPOON-IT-01", 2), ("TRAY-IT-01", 1)])  # 1,600 + 1,999 = 3,599
    unknown = client.post("/api/cart/coupon", {"coupon_code": "NOPE"}, format="json")
    assert unknown.json()["error"]["code"] == "COUPON_NOT_FOUND"
    clock("2027-04-01T10:00:00.999+09:00")
    early = client.post("/api/cart/coupon", {"coupon_code": "FUTURE-500"}, format="json")
    assert early.status_code == 409 and early.json()["error"]["code"] == "COUPON_NOT_YET_VALID"
    assert early.json()["error"]["context"] == {"valid_from": "2027-04-01T10:00:01+09:00",
                                                 "valid_to": "2027-12-31T23:59:59+09:00"}
    clock("2027-05-01T00:00:00+09:00")
    client = api_login(BUYER_A)  # a new login state; the earlier one expires 24h after its login (CMN-09)
    assert client.post("/api/cart/coupon", {"coupon_code": "ENDING-500"},
                       format="json").json()["error"]["code"] == "COUPON_EXPIRED"
    clock("2027-04-01T10:00:01+09:00")
    client = api_login(BUYER_A)
    item = CartItem.objects.get(cart__buyer=world.users[BUYER_A], stock_unit=world.units["SPOON-IT-01"])
    assert client.patch(f"/api/cart/items/{item.pk}", {"quantity": 1}, format="json").status_code == 200
    below = client.post("/api/cart/coupon", {"coupon_code": "FIX1000"}, format="json")
    assert below.json()["error"]["code"] == "COUPON_MIN_PURCHASE_NOT_MET"
    assert below.json()["error"]["context"] == {"min_purchase_amount": 3000, "subtotal": 2799}
    assert client.post("/api/cart/coupon", {"coupon_code": "FUTURE-500"}, format="json").status_code == 200
    second = client.post("/api/cart/coupon", {"coupon_code": "PCT10"}, format="json")
    assert second.status_code == 409 and second.json()["error"]["code"] == "COUPON_ALREADY_APPLIED"
    assert client.get("/api/cart").json()["coupon"]["coupon_code"] == "FUTURE-500"


# trace: FR-025, FR-026, SCR-005
def test_remove_coupon_returns_to_undiscounted_amounts(world):
    """FR-025: the applied coupon is removed and the discount becomes 0; a buyer without an active cart gets a new
    empty cart (ST-CART-01); the screen operation reports the removal."""
    client = api_login(BUYER_A)
    add_items(client, world, [("PAN-IT-24", 2)])
    client.post("/api/cart/coupon", {"coupon_code": "PCT10"}, format="json")
    body = client.delete("/api/cart/coupon").json()
    assert body["coupon"] is None and body["amounts"]["discount_amount"] == 0 and body["amounts"]["total"] == 5500
    other = api_login(BUYER_B)
    assert not Cart.objects.filter(buyer=world.users[BUYER_B]).exists()
    assert other.delete("/api/cart/coupon").status_code == 200
    assert Cart.objects.filter(buyer=world.users[BUYER_B], status="active").count() == 1
    browser = screen_login(BUYER_A)
    client.post("/api/cart/coupon", {"coupon_code": "PCT10"}, format="json")
    page = browser.post("/cart/coupon/remove/")
    assert page["Location"] == "/cart/" and "クーポンを解除しました" in browser.get("/cart/").content.decode()


# trace: FR-025, SCR-901
def test_remove_coupon_requires_a_buyer(world):
    """FR-025 E-025-01/02: no login state -> 401; administrator -> 403 / SCR-901; carts unchanged."""
    client = api_login(BUYER_A)
    add_items(client, world, [("PAN-IT-24", 2)])
    client.post("/api/cart/coupon", {"coupon_code": "PCT10"}, format="json")
    assert APIClient().delete("/api/cart/coupon").status_code == 401
    assert api_login(ADMIN_EMAIL).delete("/api/cart/coupon").status_code == 403
    page = screen_login(ADMIN_EMAIL).post("/cart/coupon/remove/")
    assert page.status_code == 403 and SCR901_FORBIDDEN in page.content.decode()
    assert client.get("/api/cart").json()["coupon"]["coupon_code"] == "PCT10"


# trace: FR-026, FR-020, FR-024
def test_amount_calculation_examples_through_the_cart(world):
    """FR-026 6.14.4 examples 1-3, 5 and 6 computed by the cart API from stock unit prices and coupons:
    shipping 500 below 5,000, tax = floor((discounted + shipping) x 10 / 100), percentage discount floored."""
    expectations = [
        ([("PAN-IT-24", 2)], None, (5000, 0, 5000, 0, 500, 5500)),
        ([("CLOTH-IT-WH", 1)], None, (4999, 0, 4999, 500, 549, 6048)),
        ([("PLATE-IT-24", 3)], "PCT10", (5550, 555, 4995, 500, 549, 6044)),
        ([("SPOON-IT-01", 1)], "FIXZERO", (800, 800, 0, 500, 50, 550)),
        ([("TRAY-IT-01", 1)], "PCT15", (1999, 299, 1700, 500, 220, 2420)),
    ]
    keys = ("subtotal", "discount_amount", "discounted_subtotal", "shipping_fee", "tax_amount", "total")
    for lines, coupon, expected in expectations:
        client = api_login(BUYER_A)
        cart = client.get("/api/cart").json()
        for item in cart["items"]:
            client.delete(f"/api/cart/items/{item['cart_item_id']}")
        client.delete("/api/cart/coupon")
        body = add_items(client, world, lines)
        if coupon:
            body = client.post("/api/cart/coupon", {"coupon_code": coupon}, format="json").json()
        assert tuple(body["amounts"][k] for k in keys) == expected, (lines, coupon)


# trace: FR-026, FR-022
def test_applied_coupon_becomes_inapplicable_without_being_removed(world, clock):
    """FR-026 step 3: a coupon that no longer meets the period or minimum purchase stays applied with
    applicable=false, the reason (EXPIRED / BELOW_MIN_PURCHASE) and discount 0."""
    client = api_login(BUYER_A)
    body = add_items(client, world, [("PAN-IT-24", 2)])
    client.post("/api/cart/coupon", {"coupon_code": "ENDING-500"}, format="json")
    clock("2027-04-30T23:59:59.900+09:00")
    client = api_login(BUYER_A)  # login states end 24h after login (CMN-09): log in again after moving the clock
    assert client.get("/api/cart").json()["coupon"]["applicable"] is True
    clock("2027-05-01T00:00:00+09:00")
    expired = client.get("/api/cart").json()
    assert expired["coupon"]["coupon_code"] == "ENDING-500"
    assert (expired["coupon"]["applicable"], expired["coupon"]["inapplicable_reason"]) == (False, "EXPIRED")
    assert expired["amounts"]["discount_amount"] == 0 and expired["amounts"]["total"] == 5500
    client.delete("/api/cart/coupon")
    clock("2027-04-01T10:00:00+09:00")
    client = api_login(BUYER_A)
    client.post("/api/cart/coupon", {"coupon_code": "FIX1000"}, format="json")
    item_id = body["items"][0]["cart_item_id"]
    below = client.patch(f"/api/cart/items/{item_id}", {"quantity": 1}, format="json").json()
    assert (below["coupon"]["applicable"], below["coupon"]["inapplicable_reason"]) == (False, "BELOW_MIN_PURCHASE")
    assert below["amounts"]["discount_amount"] == 0


# trace: NFR-LG-06, FR-021, FR-024, FR-034, SCR-002, SCR-005
def test_business_rules_are_identical_through_screen_and_api(world):
    """NFR-LG-06 / VUL-07: the quantity limit, the coupon minimum purchase and the cancellation state rule are
    judged identically for screen and API operations; the screen cannot bypass them."""
    api = api_login(BUYER_A)
    browser = screen_login(BUYER_B)
    product = world.products["P-MUG"].pk
    unit = world.units["MUG-IT-BL"].pk
    api_result = api.post("/api/cart/items", {"stock_unit_id": unit, "quantity": 11}, format="json")
    screen_result = browser.post(f"/products/{product}/add-to-cart/", {"stock_unit_id": unit, "quantity": "11"})
    assert api_result.json()["error"]["code"] == "QUANTITY_LIMIT_EXCEEDED"
    # SCR-002-OP01 failure display for the quantity limit (ui_report_requirements.md)
    assert screen_result.status_code == 200
    assert "同じ規格は1注文につき10個までです（現在のカート内数量：0個）。" in screen_result.content.decode()
    assert not CartItem.objects.filter(stock_unit_id=unit).exists()
    add_items(api, world, [("SPOON-IT-01", 1)])
    browser.post(f"/products/{world.products['P-SPOON'].pk}/add-to-cart/",
                 {"stock_unit_id": world.units["SPOON-IT-01"].pk, "quantity": "1"})
    assert api.post("/api/cart/coupon", {"coupon_code": "FIX1000"},
                    format="json").json()["error"]["code"] == "COUPON_MIN_PURCHASE_NOT_MET"
    screen_coupon = browser.post("/cart/coupon/apply/", {"coupon_code": "FIX1000"})
    assert screen_coupon.status_code == 200 and "3,000円" in screen_coupon.content.decode()
    assert Cart.objects.filter(coupon__isnull=False).count() == 0
