# trace: FR-030, FR-031, FR-032, FR-033, FR-034, FR-026, FR-012, FR-021, FR-043, FR-044, NFR-PF-07, NFR-LG-09
# trace: NFR-SC-24, IFR-001, SCR-005, SCR-006, SCR-007, SCR-008, SCR-009, SCR-010, SCR-901
"""Integration tests: ordering, the mock payment service link (IFR-001), order history/detail and buyer
cancellation across Web API, screens, stock, cart state, order state history and the database.

Expected values come from functional_requirements.md 6.15-6.19, 8.1-8.2, CMN-19..23/26, IFR-001 and
non_functional_requirements.md (NFR-PF-07 functional consistency, NFR-LG-09, NFR-SC-24).
"""

import re
import threading
import time

import pytest
from django.test import Client
from rest_framework.test import APIClient

from accounts.models import User
from cart.models import Cart
from catalog.models import Product, StockUnit
from core import testhooks
from orders.models import Order, OrderItem, OrderStatusHistory, PaymentRecord
from orders.payment_gateway import MockPaymentGateway
from tests.integration._helpers import (
    ADMIN_EMAIL,
    BUYER_A,
    BUYER_B,
    PASSWORD,
    SCR901_FORBIDDEN,
    SCR901_NOT_FOUND,
    SHIPPING,
    Http,
    add_items,
    api_login,
    load_definition,
    pay,
    place_order,
    screen_login,
)

pytestmark = pytest.mark.django_db


# trace: FR-031, FR-034
def _order_state(order_id):
    order = Order.objects.get(pk=order_id)
    return (order.status, PaymentRecord.objects.filter(order=order).count(),
            OrderStatusHistory.objects.filter(order=order).count())


# trace: FR-030, FR-026, SCR-006, SCR-007
def test_confirm_order_allocates_stock_and_closes_the_cart(world):
    """FR-030: the order (status created, ordered_at = confirmation time, unique increasing order number), items in
    the order of addition with confirmation-time values, normalised shipping address, history none->created and
    the amounts of FR-026 are registered; stock is reduced; the cart becomes ordered and the next cart is new."""
    client = api_login(BUYER_A)
    first = place_order(client, world, [("PAN-IT-24", 2), ("MUG-IT-BL", 3)], coupon="FIX1000")
    assert re.fullmatch(r"PO-\d{8}", first["order_number"])
    assert first["status"] == "created" and first["ordered_at"] == "2027-04-01T10:00:00+09:00"
    assert first["paid_at"] is None and first["tracking_number"] is None
    assert [(i["sku"], i["unit_price"], i["quantity"], i["line_amount"]) for i in first["items"]] == [
        ("PAN-IT-24", 2500, 2, 5000), ("MUG-IT-BL", 1000, 3, 3000)]
    assert first["coupon"] == {"coupon_code": "FIX1000", "discount_type": "fixed", "discount_value": 1000}
    assert first["amounts"] == {"subtotal": 8000, "discount_amount": 1000, "discounted_subtotal": 7000,
                                "shipping_fee": 0, "tax_amount": 700, "total": 7700}
    address = first["shipping_address"]
    assert (address["postal_code"], address["phone_number"], address["prefecture_code"]) == ("1000001",
                                                                                              "0312345678", "13")
    assert [(h["from_status"], h["to_status"], h["actor_role"]) for h in first["status_history"]] == [
        (None, "created", "buyer")]
    assert (world.stock("PAN-IT-24"), world.stock("MUG-IT-BL")) == (8, 17)
    assert Cart.objects.filter(buyer=world.users[BUYER_A], status="ordered").count() == 1
    assert client.get("/api/cart").json()["items"] == []
    assert Cart.objects.filter(buyer=world.users[BUYER_A], status="active").count() == 1
    second = place_order(client, world, [("SPOON-IT-01", 1)])
    assert int(second["order_number"][3:]) > int(first["order_number"][3:])

    browser = screen_login(BUYER_B)
    browser.post(f"/products/{world.products['P-PAN'].pk}/add-to-cart/",
                 {"stock_unit_id": world.units["PAN-IT-24"].pk, "quantity": "1"})
    page = browser.post("/checkout/", SHIPPING)
    assert page.status_code == 302 and re.fullmatch(r"/orders/\d+/complete/", page["Location"])
    html = browser.get(page["Location"]).content.decode()
    order = Order.objects.filter(buyer=world.users[BUYER_B]).get()
    assert order.order_number in html and "3,300円" in html and "カート（0点）" in html


# trace: FR-030, SCR-006, SCR-005
def test_confirm_order_rejections_change_nothing(world, clock):
    """FR-030 E-030-03/04/05/08/10/11: all invalid shipping items in one 400; empty cart -> CART_EMPTY without
    creating a cart; unpublished item -> PRODUCT_NOT_AVAILABLE; expired coupon -> COUPON_EXPIRED (coupon kept);
    every short stock unit listed -> INSUFFICIENT_STOCK; a fault in the middle (NFR-OM-06 (3)) -> 500; in every case
    stock, orders, items, histories and the cart stay as they were."""
    client = api_login(BUYER_A)
    empty = client.post("/api/orders", SHIPPING, format="json")
    assert empty.status_code == 409 and empty.json()["error"]["code"] == "CART_EMPTY"
    assert not Cart.objects.filter(buyer=world.users[BUYER_A]).exists()
    add_items(client, world, [("PAN-IT-24", 2), ("PLATE-IT-24", 3), ("MUG-IT-BL", 1)])
    bad = {"recipient_name": " ", "postal_code": "12-345", "prefecture_code": "48", "address1": "",
           "address2": "あ" * 101, "phone_number": "03-12a4"}
    invalid = client.post("/api/orders", bad, format="json")
    assert invalid.status_code == 400
    assert {d["field"] for d in invalid.json()["error"]["details"]} == set(bad)
    stocks = {sku: world.stock(sku) for sku in ("PAN-IT-24", "PLATE-IT-24", "MUG-IT-BL")}

    StockUnit.objects.filter(pk=world.units["PAN-IT-24"].pk).update(stock_quantity=1)
    StockUnit.objects.filter(pk=world.units["PLATE-IT-24"].pk).update(stock_quantity=0)
    short = client.post("/api/orders", SHIPPING, format="json")
    assert short.status_code == 409 and short.json()["error"]["code"] == "INSUFFICIENT_STOCK"
    shortage = short.json()["error"]["context"]["items"]
    assert [(i["sku"], i["requested_quantity"], i["stock_quantity"]) for i in shortage] == [
        ("PAN-IT-24", 2, 1), ("PLATE-IT-24", 3, 0)]
    assert (world.stock("PAN-IT-24"), world.stock("PLATE-IT-24"), world.stock("MUG-IT-BL")) == (1, 0, 20)
    StockUnit.objects.filter(pk=world.units["PAN-IT-24"].pk).update(stock_quantity=stocks["PAN-IT-24"])
    StockUnit.objects.filter(pk=world.units["PLATE-IT-24"].pk).update(stock_quantity=stocks["PLATE-IT-24"])

    Product.objects.filter(pk=world.products["P-PLATE"].pk).update(is_published=False)
    hidden = client.post("/api/orders", SHIPPING, format="json")
    assert hidden.status_code == 409 and hidden.json()["error"]["code"] == "PRODUCT_NOT_AVAILABLE"
    assert hidden.json()["error"]["context"] == {"stock_unit_ids": [world.units["PLATE-IT-24"].pk]}
    Product.objects.filter(pk=world.products["P-PLATE"].pk).update(is_published=True)

    client.post("/api/cart/coupon", {"coupon_code": "ENDING-500"}, format="json")
    clock("2027-05-01T00:00:00+09:00")
    client = api_login(BUYER_A)  # the earlier login state expired 24h after its login (CMN-09)
    expired = client.post("/api/orders", SHIPPING, format="json")
    assert expired.status_code == 409 and expired.json()["error"]["code"] == "COUPON_EXPIRED"
    assert client.get("/api/cart").json()["coupon"]["coupon_code"] == "ENDING-500"
    client.delete("/api/cart/coupon")

    testhooks.set_state(fail_order_confirmation=True)
    fault = client.post("/api/orders", SHIPPING, format="json")
    assert fault.status_code == 500 and fault.json()["error"]["code"] == "SYSTEM_ERROR"
    testhooks.set_state(fail_order_confirmation=None)
    assert {sku: world.stock(sku) for sku in stocks} == stocks
    assert Order.objects.count() == OrderItem.objects.count() == OrderStatusHistory.objects.count() == 0
    assert Cart.objects.get(buyer=world.users[BUYER_A]).status == "active"
    assert len(client.get("/api/cart").json()["items"]) == 3
    page = screen_login(BUYER_A).post("/checkout/", bad)
    assert page.status_code == 200 and 'value="あ' in page.content.decode()


# trace: FR-031, IFR-001, SCR-008, SCR-010
def test_payment_approval_marks_the_order_paid(world):
    """FR-031 / IFR-001: one payment request (order number, total, JPY, approve) is sent; the approval is recorded
    (MOCK- + 16 alphanumerics, amount = order total), the order becomes paid with paid_at and history
    created->paid; stock does not change; the screen flow SCR-008 -> SCR-010 shows completion."""
    client = api_login(BUYER_A)
    order = place_order(client, world, [("PAN-IT-24", 1)])
    sent_before = len(MockPaymentGateway.received_requests)
    response = pay(client, order["order_id"])
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "paid" and body["paid_at"] == "2027-04-01T10:00:00+09:00"
    assert body["can_pay"] is False and body["can_cancel"] is True
    assert [(h["from_status"], h["to_status"]) for h in body["status_history"]] == [(None, "created"),
                                                                                    ("created", "paid")]
    sent = list(MockPaymentGateway.received_requests)[sent_before:]
    assert len(sent) == 1
    assert (sent[0].order_number, sent[0].amount, sent[0].currency, sent[0].instruction) == (
        order["order_number"], order["amounts"]["total"], "JPY", "approve")
    record = PaymentRecord.objects.get(order_id=order["order_id"])
    assert record.result == "approved" and record.amount == 3300
    assert re.fullmatch(r"MOCK-[A-Za-z0-9]{16}", record.transaction_ref)
    assert world.stock("PAN-IT-24") == 9

    second = place_order(client, world, [("SPOON-IT-01", 1)])
    browser = screen_login(BUYER_A)
    form = browser.get(f"/orders/{second['order_id']}/payment/").content.decode()
    assert second["order_number"] in form and "1,430円" in form
    page = browser.post(f"/orders/{second['order_id']}/payment/", {"mock_instruction": "approve"})
    assert page["Location"] == f"/orders/{second['order_id']}/"
    assert "支払が完了しました" in browser.get(page["Location"]).content.decode()


# trace: FR-031, IFR-001, SCR-008, SCR-901
def test_payment_failures_keep_the_order_payable(world):
    """FR-031 E-031-03..07: invalid instruction -> 400 without request; decline -> 409 PAYMENT_DECLINED with a
    declined record; connection failure, malformed approval and no answer within 10 s -> 502
    PAYMENT_SERVICE_ERROR with an error record, no automatic resend; the order stays created and can be paid
    again; a paid order -> 409 INVALID_ORDER_STATUS and another buyer's order -> 404, both without a request."""
    client = api_login(BUYER_A)
    order = place_order(client, world, [("MUG-IT-BL", 1)])
    oid = order["order_id"]
    sent = len(MockPaymentGateway.received_requests)
    invalid = pay(client, oid, "maybe")
    assert invalid.status_code == 400 and len(MockPaymentGateway.received_requests) == sent
    declined = pay(client, oid, "decline")
    assert declined.status_code == 409 and declined.json()["error"]["code"] == "PAYMENT_DECLINED"
    for fault in ("connection_error", "approved_missing_reference", "invalid_result"):
        testhooks.set_state(payment_fault=fault)
        failed = pay(client, oid)
        assert failed.status_code == 502 and failed.json()["error"]["code"] == "PAYMENT_SERVICE_ERROR", fault
    testhooks.set_state(payment_fault=None, payment_delay_seconds=11)
    started = time.monotonic()
    timeout = pay(client, oid)
    elapsed = time.monotonic() - started
    testhooks.set_state(payment_delay_seconds=None)
    assert timeout.status_code == 502 and 9.5 <= elapsed < 11
    results = list(PaymentRecord.objects.filter(order_id=oid).order_by("id").values_list("result", "transaction_ref"))
    assert results == [("declined", None), ("error", None), ("error", None), ("error", None), ("error", None)]
    assert len(MockPaymentGateway.received_requests) == sent + 5
    assert _order_state(oid) == ("created", 5, 1)
    assert pay(client, oid).status_code == 200
    sent = len(MockPaymentGateway.received_requests)
    again = pay(client, oid)
    assert again.status_code == 409 and again.json()["error"]["context"] == {"current_status": "paid"}
    other = place_order(api_login(BUYER_B), world, [("SPOON-IT-01", 1)])
    foreign = pay(client, other["order_id"])
    assert foreign.status_code == 404 and len(MockPaymentGateway.received_requests) == sent
    page = screen_login(BUYER_A).post(f"/orders/{other['order_id']}/payment/", {"mock_instruction": "approve"})
    assert page.status_code == 404 and SCR901_NOT_FOUND in page.content.decode()


# trace: FR-032, SCR-009
def test_order_history_lists_own_orders_newest_first_in_pages(world, clock):
    """FR-032: only the buyer's orders (all states), ordered by ordered_at desc then order number desc, with total
    quantity, 20 per page with page / page_size / total_count / total_pages; SCR-009 shows status names."""
    client = api_login(BUYER_A)
    for index in range(21):
        clock("2027-04-01T10:00:00+09:00" if index % 2 else f"2027-04-0{1 + index % 3}T09:00:00+09:00")
        client = api_login(BUYER_A)  # log in at the moved clock (a login state is valid for 24h, CMN-09)
        place_order(client, world, [("SPOON-IT-01", 1 + index % 2)])
    place_order(api_login(BUYER_B), world, [("SPOON-IT-01", 1)])
    first = client.get("/api/orders").json()
    assert (first["page"], first["page_size"], first["total_count"], first["total_pages"]) == (1, 20, 21, 2)
    rows = first["results"] + client.get("/api/orders", {"page": 2}).json()["results"]
    keys = [(r["ordered_at"], r["order_number"]) for r in rows]
    assert keys == sorted(keys, reverse=True) and len(rows) == 21
    own = set(Order.objects.filter(buyer=world.users[BUYER_A]).values_list("pk", flat=True))
    assert {r["order_id"] for r in rows} == own
    assert {r["total_quantity"] for r in rows} == {1, 2} and rows[0]["status"] == "created"
    html = screen_login(BUYER_A).get("/orders/").content.decode()
    assert "注文受付" in html and rows[0]["order_number"] in html


# trace: FR-032, SCR-009, SCR-901
def test_order_history_rejections(world):
    """FR-032 E-032-02/03: page 0 or non-integer -> 400; administrator -> 403 (screen SCR-901); a page past the end
    -> empty results."""
    client = api_login(BUYER_A)
    for page in ("0", "x"):
        response = client.get("/api/orders", {"page": page})
        assert response.status_code == 400 and response.json()["error"]["details"][0]["field"] == "page"
    assert client.get("/api/orders", {"page": 3}).json()["results"] == []
    assert api_login(ADMIN_EMAIL).get("/api/orders").status_code == 403
    page = screen_login(ADMIN_EMAIL).get("/orders/")
    assert page.status_code == 403 and SCR901_FORBIDDEN in page.content.decode()


# trace: FR-033, SCR-010
def test_order_detail_for_the_buyer(world):
    """FR-033: the buyer's detail has items, coupon, amounts, shipping, history (actor role only), can_pay /
    can_cancel and no payment records; SCR-010 shows status names, postal code with hyphen and '－' for unset
    values."""
    client = api_login(BUYER_A)
    order = place_order(client, world, [("PAN-IT-24", 1)], coupon="PCT10",
                        shipping={**SHIPPING, "address2": ""})
    pay(client, order["order_id"], "decline")
    body = client.get(f"/api/orders/{order['order_id']}").json()
    assert body["coupon"] == {"coupon_code": "PCT10", "discount_type": "percentage", "discount_value": 10}
    assert body["can_pay"] is True and body["can_cancel"] is True
    assert "payments" not in body and all("actor_user_id" not in h for h in body["status_history"])
    assert body["shipping_address"]["address2"] in (None, "")
    html = screen_login(BUYER_A).get(f"/orders/{order['order_id']}/").content.decode()
    assert "注文受付" in html and "100-0001" in html and "－" in html and "支払う" in html
    assert "否認" not in html and "declined" not in html


# trace: FR-033, SCR-901
def test_order_detail_hides_existence_of_other_orders(world):
    """FR-033 E-033-02/03 / PRM-01: another buyer's order, an unknown id and a non-integer id give the same 404;
    administrators get 403; the screen shows SCR-901 not-found."""
    other = place_order(api_login(BUYER_B), world, [("SPOON-IT-01", 1)])
    client = api_login(BUYER_A)
    bodies = [client.get(f"/api/orders/{target}") for target in (other["order_id"], 999999, "abc")]
    assert {r.status_code for r in bodies} == {404} and len({r.content for r in bodies}) == 1
    assert api_login(ADMIN_EMAIL).get(f"/api/orders/{other['order_id']}").status_code == 403
    page = screen_login(BUYER_A).get(f"/orders/{other['order_id']}/")
    assert page.status_code == 404 and SCR901_NOT_FOUND in page.content.decode()
    assert BUYER_B not in page.content.decode() and SHIPPING["recipient_name"] not in page.content.decode()


# trace: FR-034, SCR-010
def test_buyer_cancellation_returns_stock_once(world):
    """FR-034: a created order (ST-PO-03) and a paid order (ST-PO-04) are cancelled, stock is returned (example:
    A 3 items with stock 2 -> 5), history created/paid->cancelled is added, the approved payment record stays;
    SCR-010 hides the pay / cancel operations afterwards."""
    client = api_login(BUYER_A)
    created = place_order(client, world, [("PLATE-IT-24", 3)])
    assert world.stock("PLATE-IT-24") == 2
    body = client.post(f"/api/orders/{created['order_id']}/cancel").json()
    assert body["status"] == "cancelled" and body["cancelled_at"] == "2027-04-01T10:00:00+09:00"
    assert (body["can_pay"], body["can_cancel"]) == (False, False)
    assert body["status_history"][-1]["from_status"] == "created" and world.stock("PLATE-IT-24") == 5
    paid = place_order(client, world, [("PAN-IT-24", 2)])
    pay(client, paid["order_id"])
    browser = screen_login(BUYER_A)
    page = browser.post(f"/orders/{paid['order_id']}/cancel/")
    assert page["Location"] == f"/orders/{paid['order_id']}/"
    html = browser.get(page["Location"]).content.decode()
    assert "キャンセル" in html and "キャンセルする</button>" not in html and "支払う" not in html
    assert world.stock("PAN-IT-24") == 10
    assert list(PaymentRecord.objects.filter(order_id=paid["order_id"]).values_list("result", flat=True)) == [
        "approved"]
    assert [h.to_status for h in OrderStatusHistory.objects.filter(order_id=paid["order_id"]).order_by("id")] == [
        "created", "paid", "cancelled"]


# trace: FR-034, FR-043, FR-044, SCR-010
def test_buyer_cancellation_rejected_for_shipped_delivered_and_cancelled(world):
    """FR-034 E-034-03/04: shipped, delivered and already cancelled orders -> 409 INVALID_ORDER_STATUS with the
    current status; stock is not returned (twice); another buyer -> 404."""
    client = api_login(BUYER_A)
    admin = api_login(ADMIN_EMAIL)
    shipped = place_order(client, world, [("PAN-IT-24", 1)])
    pay(client, shipped["order_id"])
    admin.post(f"/api/admin/orders/{shipped['order_id']}/ship", {}, format="json")
    delivered = place_order(client, world, [("PAN-IT-24", 1)])
    pay(client, delivered["order_id"])
    admin.post(f"/api/admin/orders/{delivered['order_id']}/ship", {}, format="json")
    admin.post(f"/api/admin/orders/{delivered['order_id']}/deliver")
    cancelled = place_order(client, world, [("PAN-IT-24", 1)])
    assert client.post(f"/api/orders/{cancelled['order_id']}/cancel").status_code == 200
    stock = world.stock("PAN-IT-24")
    for order, status in ((shipped, "shipped"), (delivered, "delivered"), (cancelled, "cancelled")):
        response = client.post(f"/api/orders/{order['order_id']}/cancel")
        assert response.status_code == 409 and response.json()["error"]["context"] == {"current_status": status}
    assert world.stock("PAN-IT-24") == stock == 8
    assert api_login(BUYER_B).post(f"/api/orders/{shipped['order_id']}/cancel").status_code == 404


# trace: NFR-PF-07, FR-030, FR-021
def test_ten_simultaneous_confirmations_never_oversell(live_world, live_server, tmp_path):
    """NFR-PF-07 (functional consistency aspect): ten buyers each holding 1 unit of a stock unit with stock 5 send
    the order confirmation at the same time over HTTP: exactly 5 succeed (201) and 5 get INSUFFICIENT_STOCK (409);
    stock ends at 0 (never negative) and the allocated quantity equals the initial stock."""
    buyers = [{"email": f"race{n:02d}@example.com", "password": PASSWORD, "name": f"同時 {n}", "role": "buyer"}
              for n in range(10)]
    load_definition(tmp_path, {
        "users": buyers,
        "products": [{"code": "P-RACE", "name": "同時商品", "category_codes": ["it-living"],
                      "registered_at": "2027-03-10T10:00:00+09:00"}],
        "stock_units": [{"sku": "RACE-01", "product_code": "P-RACE", "supplier_code": "SUP-IT-A",
                         "spec_name": "標準", "price": 1000, "stock_quantity": 5}],
    }, name="race.json")
    unit = StockUnit.objects.get(sku="RACE-01")
    clients = []
    for buyer in buyers:
        http = Http(live_server.url)
        http.login_api(buyer["email"])
        assert http.post("/api/cart/items", json_body={"stock_unit_id": unit.pk, "quantity": 1}).status == 200
        clients.append(http)
    barrier = threading.Barrier(len(clients))
    results = []

    def confirm(http):
        barrier.wait()
        response = http.post("/api/orders", json_body=SHIPPING)
        results.append((response.status, response.json().get("error", {}).get("code")))

    threads = [threading.Thread(target=confirm, args=(http,)) for http in clients]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    assert sorted(results) == [(201, None)] * 5 + [(409, "INSUFFICIENT_STOCK")] * 5
    unit.refresh_from_db()
    assert unit.stock_quantity == 0
    assert Order.objects.filter(items__stock_unit=unit).count() == 5
    assert sum(OrderItem.objects.filter(stock_unit=unit).values_list("quantity", flat=True)) == 5
    assert User.objects.filter(email__startswith="race").count() == 10


# trace: NFR-LG-09, FR-030, SCR-006, SCR-010
def test_prefecture_is_one_of_the_47_jis_x_0401_codes(world):
    """NFR-LG-09: the shipping prefecture accepts exactly the JIS X 0401 codes 01-47 (SCR-006 offers 47 choices);
    00, 48, non-numeric and padded values are input errors; the registered code is displayed with its name."""
    browser = screen_login(BUYER_A)
    client = api_login(BUYER_A)
    add_items(client, world, [("SPOON-IT-01", 1)])
    html = browser.get("/checkout/").content.decode()
    options = re.findall(r'<option value="(\d{2})"', html)
    assert options == [f"{n:02d}" for n in range(1, 48)]
    for code in ("00", "48", "1", "ab", "130"):
        response = client.post("/api/orders", {**SHIPPING, "prefecture_code": code}, format="json")
        assert response.status_code == 400
        assert [d["field"] for d in response.json()["error"]["details"]] == ["prefecture_code"], code
    for code, name in (("01", "北海道"), ("47", "沖縄県")):
        order = place_order(client, world, [("SPOON-IT-01", 1)], shipping={**SHIPPING, "prefecture_code": code}) \
            if code == "47" else client.post("/api/orders", {**SHIPPING, "prefecture_code": code},
                                             format="json").json()
        assert order["shipping_address"]["prefecture_code"] == code
        assert name in browser.get(f"/orders/{order['order_id']}/").content.decode()


# trace: NFR-SC-24, FR-012, FR-031, FR-033, IFR-001
def test_personal_and_confidential_data_are_not_disclosed(world):
    """NFR-SC-24: visitors and other buyers never receive personal data; buyers never receive supplier data or
    payment records; the payment request carries only order number, amount, currency and instruction."""
    client = api_login(BUYER_A)
    order = place_order(client, world, [("PAN-IT-24", 1)])
    pay(client, order["order_id"])
    request = list(MockPaymentGateway.received_requests)[-1]
    assert set(vars(request)) == {"order_number", "amount", "currency", "instruction"}
    personal = [BUYER_A, "購入 一子", SHIPPING["recipient_name"], "0312345678", SHIPPING["address1"]]
    other = api_login(BUYER_B)
    responses = [other.get(f"/api/orders/{order['order_id']}"), other.get("/api/orders"),
                 APIClient().get(f"/api/orders/{order['order_id']}"),
                 APIClient().get(f"/api/products/{world.products['P-PAN'].pk}"),
                 Client().get(f"/orders/{order['order_id']}/"),
                 screen_login(BUYER_B).get(f"/orders/{order['order_id']}/")]
    for response in responses:
        text = response.content.decode()
        assert not [value for value in personal if value in text]
    own = client.get(f"/api/orders/{order['order_id']}").content.decode()
    assert "transaction_ref" not in own and "MOCK-" not in own and "結合仕入" not in own
    detail = client.get(f"/api/products/{world.products['P-PAN'].pk}").content.decode()
    assert "結合仕入" not in detail and "SUP-IT" not in detail
    assert ADMIN_EMAIL not in own
