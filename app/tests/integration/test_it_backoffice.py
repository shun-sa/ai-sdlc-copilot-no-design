# trace: FR-040, FR-041, FR-042, FR-043, FR-044, FR-045, FR-060, SCR-101, SCR-102, SCR-103, SCR-901
"""Integration tests: administrator back office across Web API, screens, order state transitions, stock and
the database (FR-040 .. FR-045).

Expected values come from functional_requirements.md 6.20-6.25, 8.1 and CMN-20/21/26/35/36.
"""

import pytest
from django.test import Client
from rest_framework.test import APIClient

from catalog.models import Product
from orders.models import Order, OrderStatusHistory, PaymentRecord
from tests.integration._helpers import (
    ADMIN_EMAIL,
    BUYER_A,
    BUYER_B,
    SCR901_FORBIDDEN,
    SCR901_NOT_FOUND,
    api_login,
    load_definition,
    pay,
    place_order,
    screen_login,
)

pytestmark = pytest.mark.django_db


# trace: FR-043, FR-044, FR-045
def _snapshot(order_id):
    order = Order.objects.get(pk=order_id)
    return (order.status, order.paid_at, order.shipped_at, order.delivered_at, order.cancelled_at,
            order.tracking_number, PaymentRecord.objects.filter(order=order).count(),
            OrderStatusHistory.objects.filter(order=order).count())


# trace: FR-043, FR-044, FR-045
def _paid_order(world, email=BUYER_A, lines=(("PAN-IT-24", 2),)):
    client = api_login(email)
    order = place_order(client, world, list(lines))
    assert pay(client, order["order_id"]).status_code == 200
    return order


# trace: FR-040, FR-060, SCR-101
def test_stock_unit_list_covers_all_units_with_filters(world, tmp_path):
    """FR-040: all stock units including unpublished products and zero stock, SKU ascending; SKU prefix
    (case-insensitive), product name part, supplier and low stock (<= 5) filters; 50 per page; the screen lists
    suppliers ordered by supplier code and marks low stock / publication state with text."""
    admin = api_login(ADMIN_EMAIL)
    body = admin.get("/api/admin/stock-units").json()
    skus = [r["sku"] for r in body["results"]]
    assert skus == sorted(skus) and "HID-IT-01" in skus and "MUG-IT-RD" in skus and body["total_count"] == 8
    hidden = next(r for r in body["results"] if r["sku"] == "HID-IT-01")
    assert (hidden["is_published"], hidden["supplier_name"], hidden["price"]) == (False, "結合仕入A", 800)
    assert [r["sku"] for r in admin.get("/api/admin/stock-units", {"sku": "mug-it"}).json()["results"]] == [
        "MUG-IT-BL", "MUG-IT-RD"]
    assert [r["sku"] for r in admin.get("/api/admin/stock-units", {"product_name": "cotton"}).json()["results"]] == [
        "CLOTH-IT-WH"]
    supplier_b = world.suppliers["SUP-IT-B"].pk
    assert {r["sku"] for r in admin.get("/api/admin/stock-units", {"supplier_id": supplier_b}).json()["results"]} == {
        "PLATE-IT-24", "CLOTH-IT-WH", "SPOON-IT-01"}
    low = admin.get("/api/admin/stock-units", {"low_stock_only": "true"}).json()["results"]
    assert {r["sku"] for r in low} == {"MUG-IT-RD", "PLATE-IT-24", "CLOTH-IT-WH"}
    assert all(r["is_low_stock"] for r in low)
    many = [{"sku": f"BULK-{n:03d}", "product_code": "P-TRAY", "supplier_code": "SUP-IT-A", "spec_name": f"型{n}",
             "price": 100, "stock_quantity": 9} for n in range(50)]
    load_definition(tmp_path, {"stock_units": many}, name="bulk.json")
    paged = admin.get("/api/admin/stock-units").json()
    assert (paged["page_size"], paged["total_count"], paged["total_pages"], len(paged["results"])) == (50, 58, 2, 50)
    assert len(admin.get("/api/admin/stock-units", {"page": 2}).json()["results"]) == 8
    html = screen_login(ADMIN_EMAIL).get("/backoffice/stock-units/", {"low_stock_only": "true"}).content.decode()
    assert html.index("結合仕入A") < html.index("結合仕入B")  # supplier choices ordered by code SUP-IT-A < SUP-IT-B
    assert "低在庫" in html
    assert "非公開" in screen_login(ADMIN_EMAIL).get("/backoffice/stock-units/", {"sku": "HID"}).content.decode()


# trace: FR-040, SCR-101, SCR-901
def test_stock_unit_list_rejections(world):
    """FR-040 E-040-01..03: SKU of 33 characters, product name of 101 characters, unknown supplier, invalid low
    stock flag and page 0 are reported together (400); buyers get 403 (screen SCR-901), visitors 401."""
    admin = api_login(ADMIN_EMAIL)
    response = admin.get("/api/admin/stock-units", {"sku": "S" * 33, "product_name": "名" * 101,
                                                     "supplier_id": 999999, "low_stock_only": "maybe", "page": 0})
    assert response.status_code == 400
    assert {d["field"] for d in response.json()["error"]["details"]} == {"sku", "product_name", "supplier_id",
                                                                         "low_stock_only", "page"}
    assert admin.get("/api/admin/stock-units", {"sku": "S" * 32}).status_code == 200
    assert api_login(BUYER_A).get("/api/admin/stock-units").status_code == 403
    assert APIClient().get("/api/admin/stock-units").status_code == 401
    page = screen_login(BUYER_A).get("/backoffice/stock-units/")
    assert page.status_code == 403 and SCR901_FORBIDDEN in page.content.decode()


# trace: FR-041, SCR-102
def test_order_search_by_number_status_dates_and_email(world, clock):
    """FR-041: all buyers' orders; order number exact match; several statuses (OR); date range in JST including
    both end dates (23:59:59 included, next day 00:00:00 excluded); buyer e-mail part (case-insensitive);
    ordered_at desc; SCR-102 shows status names."""
    clock("2027-04-30T23:59:59+09:00")
    a = api_login(BUYER_A)  # log in at the moved clock (a login state is valid for 24h, CMN-09)
    late_april = place_order(a, world, [("SPOON-IT-01", 1)])
    clock("2027-05-01T00:00:00+09:00")
    b = api_login(BUYER_B)
    may = place_order(b, world, [("SPOON-IT-01", 2)])
    pay(b, may["order_id"])
    admin = api_login(ADMIN_EMAIL)
    everything = admin.get("/api/admin/orders").json()["results"]
    assert [r["order_id"] for r in everything] == [may["order_id"], late_april["order_id"]]
    assert everything[0]["buyer_email"] == BUYER_B and everything[0]["total_quantity"] == 2
    assert [r["order_id"] for r in admin.get("/api/admin/orders", {"ordered_to": "2027-04-30"}).json()["results"]] == [
        late_april["order_id"]]
    assert [r["order_id"] for r in admin.get("/api/admin/orders", {"ordered_from": "2027-05-01",
                                                                   "ordered_to": "2027-05-01"}).json()["results"]] == [
        may["order_id"]]
    assert [r["order_id"] for r in admin.get("/api/admin/orders", {"order_number": late_april["order_number"]}
                                             ).json()["results"]] == [late_april["order_id"]]
    both = admin.get("/api/admin/orders", {"status": ["created", "paid", "paid"]}).json()
    assert both["total_count"] == 2
    assert [r["order_id"] for r in admin.get("/api/admin/orders", {"buyer_email": "BUYER-A"}).json()["results"]] == [
        late_april["order_id"]]
    html = screen_login(ADMIN_EMAIL).get("/backoffice/orders/").content.decode()
    assert "支払済" in html and "注文受付" in html and late_april["order_number"] in html


# trace: FR-041, SCR-102, SCR-901
def test_order_search_rejections(world):
    """FR-041 E-041-02/03: malformed order number, unknown status, impossible date, from > to, e-mail of 255
    characters and page 0 are reported together (400); buyers get 403."""
    admin = api_login(ADMIN_EMAIL)
    response = admin.get("/api/admin/orders", {"order_number": "PO-123", "status": ["created", "lost"],
                                                "ordered_from": "2027-02-30", "buyer_email": "a" * 255, "page": 0})
    assert response.status_code == 400
    assert {d["field"] for d in response.json()["error"]["details"]} == {"order_number", "status", "ordered_from",
                                                                         "buyer_email", "page"}
    reversed_range = admin.get("/api/admin/orders", {"ordered_from": "2027-04-10", "ordered_to": "2027-04-09"})
    assert reversed_range.status_code == 400
    assert admin.get("/api/admin/orders", {"ordered_from": "2027-04-10", "ordered_to": "2027-04-10"}).status_code == 200
    assert api_login(BUYER_A).get("/api/admin/orders").status_code == 403
    page = screen_login(BUYER_A).get("/backoffice/orders/")
    assert page.status_code == 403 and SCR901_FORBIDDEN in page.content.decode()


# trace: FR-042, SCR-103
def test_admin_order_detail_includes_buyer_payments_and_actors(world):
    """FR-042: any buyer's order with buyer (id, e-mail, name), payment records in processing order (declined then
    approved; reference only when approved), history with actor role and id, and can_pay / can_cancel / can_ship /
    can_deliver; SCR-103 shows payment results by name and no pay operation."""
    client = api_login(BUYER_B)
    order = place_order(client, world, [("MUG-IT-BL", 2)])
    pay(client, order["order_id"], "decline")
    pay(client, order["order_id"])
    body = api_login(ADMIN_EMAIL).get(f"/api/admin/orders/{order['order_id']}").json()
    assert body["buyer"] == {"user_id": world.users[BUYER_B].pk, "email": BUYER_B, "name": "購入 二郎"}
    assert [(p["result"], p["transaction_ref"] is not None) for p in body["payments"]] == [("declined", False),
                                                                                         ("approved", True)]
    assert [h["actor_user_id"] for h in body["status_history"]] == [world.users[BUYER_B].pk] * 2
    assert (body["can_pay"], body["can_cancel"], body["can_ship"], body["can_deliver"]) == (False, True, True, False)
    html = screen_login(ADMIN_EMAIL).get(f"/backoffice/orders/{order['order_id']}/").content.decode()
    assert "否認" in html and "承認" in html and "出荷登録" in html and "支払う" not in html


# trace: FR-042, SCR-901
def test_admin_order_detail_rejections(world):
    """FR-042 E-042-02/03: unknown or non-integer order id -> 404 (screen SCR-901 not-found); buyers -> 403."""
    order = place_order(api_login(BUYER_A), world, [("SPOON-IT-01", 1)])
    admin = api_login(ADMIN_EMAIL)
    assert admin.get("/api/admin/orders/999999").status_code == 404
    assert admin.get("/api/admin/orders/x1").status_code == 404
    assert api_login(BUYER_A).get(f"/api/admin/orders/{order['order_id']}").status_code == 403
    page = screen_login(ADMIN_EMAIL).get("/backoffice/orders/999999/")
    assert page.status_code == 404 and SCR901_NOT_FOUND in page.content.decode()


# trace: FR-043, SCR-103
def test_ship_registers_shipment_with_optional_tracking_number(world, clock):
    """FR-043: a paid order becomes shipped with shipped_at = processing time and the trimmed tracking number
    (optional); history paid->shipped by the administrator; stock and payment records unchanged; the screen
    reports the registration."""
    first, second = _paid_order(world), _paid_order(world, BUYER_B, (("MUG-IT-BL", 1),))
    stock = world.stock("PAN-IT-24")
    clock("2027-04-02T09:30:00+09:00")
    admin = api_login(ADMIN_EMAIL)
    body = admin.post(f"/api/admin/orders/{first['order_id']}/ship", {"tracking_number": " TRK-0001 "},
                      format="json").json()
    assert (body["status"], body["shipped_at"], body["tracking_number"]) == ("shipped", "2027-04-02T09:30:00+09:00",
                                                                             "TRK-0001")
    last = body["status_history"][-1]
    assert (last["from_status"], last["to_status"], last["actor_role"], last["actor_user_id"]) == (
        "paid", "shipped", "admin", world.users[ADMIN_EMAIL].pk)
    assert world.stock("PAN-IT-24") == stock and PaymentRecord.objects.filter(order_id=first["order_id"]).count() == 1
    browser = screen_login(ADMIN_EMAIL)
    page = browser.post(f"/backoffice/orders/{second['order_id']}/ship/", {"tracking_number": ""})
    assert page["Location"] == f"/backoffice/orders/{second['order_id']}/"
    assert "出荷登録しました" in browser.get(page["Location"]).content.decode()
    assert Order.objects.get(pk=second["order_id"]).tracking_number in (None, "")


# trace: FR-043, SCR-103, SCR-901
def test_ship_rejections_change_nothing(world):
    """FR-043 E-043-02..05: invalid tracking number (31 characters / other characters) -> 400; unknown order ->
    404; created order -> 409 INVALID_ORDER_STATUS with the current status; buyer -> 403; nothing changes."""
    created = place_order(api_login(BUYER_A), world, [("SPOON-IT-01", 1)])
    paid = _paid_order(world)
    admin = api_login(ADMIN_EMAIL)
    before = (_snapshot(created["order_id"]), _snapshot(paid["order_id"]))
    for tracking in ("A" * 31, "追跡123"):
        assert admin.post(f"/api/admin/orders/{paid['order_id']}/ship", {"tracking_number": tracking},
                          format="json").status_code == 400
    assert admin.post("/api/admin/orders/999999/ship", {}, format="json").status_code == 404
    state = admin.post(f"/api/admin/orders/{created['order_id']}/ship", {}, format="json")
    assert state.status_code == 409 and state.json()["error"]["context"] == {"current_status": "created"}
    assert api_login(BUYER_A).post(f"/api/admin/orders/{paid['order_id']}/ship", {}, format="json").status_code == 403
    assert (_snapshot(created["order_id"]), _snapshot(paid["order_id"])) == before


# trace: FR-044, SCR-103
def test_deliver_registers_delivery_of_a_shipped_order(world, clock):
    """FR-044: a shipped order becomes delivered with delivered_at; history shipped->delivered by the
    administrator; earlier timestamps, tracking number, stock and payments unchanged; screen operation too."""
    order = _paid_order(world)
    other = _paid_order(world, BUYER_B, (("MUG-IT-BL", 1),))
    admin = api_login(ADMIN_EMAIL)
    shipped = admin.post(f"/api/admin/orders/{order['order_id']}/ship", {"tracking_number": "TRK-9"},
                         format="json").json()
    admin.post(f"/api/admin/orders/{other['order_id']}/ship", {}, format="json")
    clock("2027-04-03T15:00:00+09:00")
    admin = api_login(ADMIN_EMAIL)  # the earlier login state expired 24h after its login (CMN-09)
    body = admin.post(f"/api/admin/orders/{order['order_id']}/deliver").json()
    assert (body["status"], body["delivered_at"]) == ("delivered", "2027-04-03T15:00:00+09:00")
    assert (body["shipped_at"], body["tracking_number"]) == (shipped["shipped_at"], "TRK-9")
    assert [(h["from_status"], h["to_status"]) for h in body["status_history"]][-1] == ("shipped", "delivered")
    assert (body["can_cancel"], body["can_ship"], body["can_deliver"]) == (False, False, False)
    browser = screen_login(ADMIN_EMAIL)
    page = browser.post(f"/backoffice/orders/{other['order_id']}/deliver/")
    assert "配達完了を登録しました" in browser.get(page["Location"]).content.decode()
    assert Order.objects.get(pk=other["order_id"]).status == "delivered"


# trace: FR-044, SCR-901
def test_deliver_rejections_change_nothing(world):
    """FR-044 E-044-02..04: a paid (not shipped) order and an already delivered order -> 409 with the current
    status; unknown order -> 404; buyer -> 403; nothing changes."""
    paid = _paid_order(world)
    admin = api_login(ADMIN_EMAIL)
    before = _snapshot(paid["order_id"])
    response = admin.post(f"/api/admin/orders/{paid['order_id']}/deliver")
    assert response.status_code == 409 and response.json()["error"]["context"] == {"current_status": "paid"}
    assert _snapshot(paid["order_id"]) == before
    admin.post(f"/api/admin/orders/{paid['order_id']}/ship", {}, format="json")
    admin.post(f"/api/admin/orders/{paid['order_id']}/deliver")
    delivered = _snapshot(paid["order_id"])
    again = admin.post(f"/api/admin/orders/{paid['order_id']}/deliver")
    assert again.status_code == 409 and again.json()["error"]["context"] == {"current_status": "delivered"}
    assert admin.post("/api/admin/orders/abc/deliver").status_code == 404
    assert api_login(BUYER_A).post(f"/api/admin/orders/{paid['order_id']}/deliver").status_code == 403
    assert _snapshot(paid["order_id"]) == delivered


# trace: FR-045, SCR-103
def test_admin_cancellation_returns_stock_even_for_unpublished_products(world):
    """FR-045: created and paid orders of any buyer are cancelled by the administrator, stock is returned for every
    item even when the product became unpublished (example A 3 + B 2 with stock 5 / 0 -> 8 / 2), history
    ->cancelled with the administrator as actor, the approved payment record is kept."""
    client = api_login(BUYER_A)
    order = place_order(client, world, [("PAN-IT-24", 3), ("PLATE-IT-24", 2)])
    pay(client, order["order_id"])
    from catalog.models import StockUnit

    StockUnit.objects.filter(pk=world.units["PAN-IT-24"].pk).update(stock_quantity=5)
    StockUnit.objects.filter(pk=world.units["PLATE-IT-24"].pk).update(stock_quantity=0)
    Product.objects.filter(pk=world.products["P-PLATE"].pk).update(is_published=False)
    admin = api_login(ADMIN_EMAIL)
    body = admin.post(f"/api/admin/orders/{order['order_id']}/cancel").json()
    assert body["status"] == "cancelled" and body["status_history"][-1]["actor_role"] == "admin"
    assert body["status_history"][-1]["from_status"] == "paid"
    assert (world.stock("PAN-IT-24"), world.stock("PLATE-IT-24")) == (8, 2)
    assert [p["result"] for p in body["payments"]] == ["approved"]
    created = place_order(api_login(BUYER_B), world, [("MUG-IT-BL", 4)])
    browser = screen_login(ADMIN_EMAIL)
    page = browser.post(f"/backoffice/orders/{created['order_id']}/cancel/")
    assert "注文をキャンセルしました" in browser.get(page["Location"]).content.decode()
    assert world.stock("MUG-IT-BL") == 20


# trace: FR-045, SCR-901
def test_admin_cancellation_rejected_after_shipment(world):
    """FR-045 E-045-02..04: shipped, delivered and cancelled orders -> 409 with the current status and no stock
    return; unknown order -> 404; buyer -> 403 (screen SCR-901)."""
    shipped = _paid_order(world)
    admin = api_login(ADMIN_EMAIL)
    admin.post(f"/api/admin/orders/{shipped['order_id']}/ship", {}, format="json")
    stock = world.stock("PAN-IT-24")
    before = _snapshot(shipped["order_id"])
    response = admin.post(f"/api/admin/orders/{shipped['order_id']}/cancel")
    assert response.status_code == 409 and response.json()["error"]["context"] == {"current_status": "shipped"}
    assert world.stock("PAN-IT-24") == stock and _snapshot(shipped["order_id"]) == before
    cancelled = place_order(api_login(BUYER_B), world, [("MUG-IT-BL", 1)])
    assert admin.post(f"/api/admin/orders/{cancelled['order_id']}/cancel").status_code == 200
    again = admin.post(f"/api/admin/orders/{cancelled['order_id']}/cancel")
    assert again.status_code == 409 and world.stock("MUG-IT-BL") == 20
    assert admin.post("/api/admin/orders/999999/cancel").status_code == 404
    assert api_login(BUYER_A).post(f"/api/admin/orders/{shipped['order_id']}/cancel").status_code == 403
    page = screen_login(BUYER_A).post(f"/backoffice/orders/{shipped['order_id']}/cancel/")
    assert page.status_code == 403 and SCR901_FORBIDDEN in page.content.decode()
    assert Client().post(f"/backoffice/orders/{shipped['order_id']}/cancel/")["Location"] == "/login/"
