# trace: FR-040, FR-041, FR-042, FR-043, FR-044, FR-045, FR-033, FR-034
# trace: FR-031, NFR-SC-03, SCR-901, SCR-004
"""Integration cases IT-046〜IT-053: administrator features and screen
authorization over real HTTP / PostgreSQL.

Expected values: FR-040〜FR-045 (6.20〜6.25), CMN-02〜
CMN-04/19/26/35/36, 8.1, UC-010〜UC-012 ACs, NFR-SC-03.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from tests.integration._helpers import (
    BASE_TIME,
    JST,
    Http,
    api_login,
    concurrently,
    csrf_post,
    make_user,
    order_with,
    screen_login,
    statuses,
    stock_of,
    visible_text,
)

pytestmark = pytest.mark.django_db(transaction=True)


# trace: FR-040
def _admin(base, email="admin.it@example.com") -> Http:
    make_user(email, role="admin", name="管理 一子")
    return api_login(base, email)


# trace: FR-041
def _buyer(base, email) -> Http:
    make_user(email)
    return api_login(base, email)


# trace: FR-043
def _paid_order(buyer: Http, sku, quantity=1) -> int:
    oid = order_with(buyer, [(sku, quantity)])["order_id"]
    assert buyer.post(f"/api/orders/{oid}/payment", json={}).status == 200
    return oid


# trace: FR-040
def test_it_046_sku_list_for_administrators(base, hooks, catalog):
    from catalog.models import Supplier

    hooks.clock(BASE_TIME)
    s2 = Supplier.objects.create(code="SUP-TWO", name="第二仕入先")
    blue = catalog.product("Blue Mug")
    secret = catalog.product("Secret Plate", published=False)
    for n in range(1, 53):
        catalog.sku(blue, stock=10, code=f"ITM-{n:03d}")
    catalog.sku(secret, stock=5, code="LOW-005", supplier=s2)
    catalog.sku(blue, stock=6, code="LOW-006", supplier=s2)
    catalog.sku(secret, stock=0, code="AAA-000")
    admin = _admin(base)

    def codes(**query):
        response = admin.get("/api/admin/skus", query=query)
        assert response.status == 200, response
        return [row["sku"] for row in response.json()["results"]]

    page1 = admin.get("/api/admin/skus").json()
    assert (page1["page"], page1["page_size"], page1["total_count"], page1["total_pages"]) == (
        1,
        50,
        55,
        2,
    )
    expected = sorted(["AAA-000", "LOW-005", "LOW-006"] + [f"ITM-{n:03d}" for n in range(1, 53)])
    assert [r["sku"] for r in page1["results"]] + codes(page=2) == expected
    assert codes(page=3) == []
    rows = {r["sku"]: r for r in page1["results"]}
    assert rows["AAA-000"]["is_published"] is False and rows["AAA-000"]["low_stock"] is True
    assert codes(sku="itm-00") == [f"ITM-00{n}" for n in range(1, 10)]
    assert codes(product_name="secret") == ["AAA-000", "LOW-005"]
    assert codes(supplier_id=s2.pk) == ["LOW-005", "LOW-006"]
    assert codes(low_stock_only="true") == ["AAA-000", "LOW-005"]
    assert codes(low_stock_only="true", supplier_id=s2.pk) == ["LOW-005"]
    response = admin.get(
        "/api/admin/skus", query={"page": "0", "low_stock_only": "yes", "supplier_id": "abc"}
    )
    assert response.status == 400 and response.code == "VALIDATION_ERROR"
    assert {d["field"] for d in response.json()["error"]["details"]} == {
        "page",
        "low_stock_only",
        "supplier_id",
    }
    from catalog.models import Sku

    target = Sku.objects.get(sku="ITM-001")
    buyer = _buyer(base, "sku.buyer@example.com")
    oid = order_with(buyer, [(target, 3)])["order_id"]
    assert (
        admin.get("/api/admin/skus", query={"sku": "ITM-001"}).json()["results"][0][
            "stock_quantity"
        ]
        == 7
    )
    assert buyer.post(f"/api/orders/{oid}/cancel").status == 200
    assert (
        admin.get("/api/admin/skus", query={"sku": "ITM-001"}).json()["results"][0][
            "stock_quantity"
        ]
        == 10
    )


# trace: FR-041
def test_it_047_admin_order_search(base, hooks, catalog):
    from orders.models import Order

    hooks.clock(BASE_TIME - timedelta(days=2))
    sku = catalog.sku(stock=100)
    make_user("alice@shop.example.com")
    make_user("bob@shop.example.com")
    make_user("admin.it@example.com", role="admin", name="管理 一子")

    def at(text, email):
        hooks.clock(text)
        client = api_login(base, email)
        return client, order_with(client, [(sku, 1)])

    _, o1 = at("2027-04-09T23:59:59+09:00", "alice@shop.example.com")
    bob, o2 = at("2027-04-10T00:00:00+09:00", "bob@shop.example.com")
    assert bob.post(f"/api/orders/{o2['order_id']}/payment", json={}).status == 200
    alice, o3 = at("2027-04-10T23:59:59+09:00", "alice@shop.example.com")
    assert alice.post(f"/api/orders/{o3['order_id']}/cancel").status == 200
    _, o4 = at("2027-04-11T00:00:00+09:00", "bob@shop.example.com")
    for n in range(18):
        at(iso_minutes(n), "bob@shop.example.com")
    admin = api_login(base, "admin.it@example.com")

    def ids(**query):
        response = admin.get("/api/admin/orders", query=query)
        assert response.status == 200, response
        return [row["order_id"] for row in response.json()["results"]]

    everything = admin.get("/api/admin/orders").json()
    assert (everything["total_count"], everything["total_pages"], len(everything["results"])) == (
        22,
        2,
        20,
    )
    expected = [
        o.pk
        for o in sorted(
            Order.objects.all(), key=lambda o: (o.ordered_at, o.order_number), reverse=True
        )
    ]
    assert ids() + ids(page=2) == expected
    assert {"buyer_email", "status", "total", "order_number"} <= set(everything["results"][0])
    assert ids(order_number=o3["order_number"]) == [o3["order_id"]]
    # complete match: a well-formed order number that no order has
    # matches nothing.
    existing = set(Order.objects.values_list("order_number", flat=True))
    unused = next(f"PO-{n:08d}" for n in range(99999999, 0, -1) if f"PO-{n:08d}" not in existing)
    assert ids(order_number=unused) == []
    selected = set(ids(status=["created", "cancelled"])) | set(
        ids(status=["created", "cancelled"], page=2)
    )
    assert selected == set(
        Order.objects.filter(status__in=["created", "cancelled"]).values_list("pk", flat=True)
    )
    assert o2["order_id"] not in selected
    assert set(ids(ordered_from="2027-04-10", ordered_to="2027-04-10")) == {
        o2["order_id"],
        o3["order_id"],
    }
    assert set(ids(buyer_email="ALICE@SHOP")) == {o1["order_id"], o3["order_id"]}
    assert ids(buyer_email="alice", status="created") == [o1["order_id"]]
    assert o4["order_id"] in ids(ordered_from="2027-04-11", ordered_to="2027-04-11")
    for query in (
        {"ordered_from": "2027-04-11", "ordered_to": "2027-04-10"},
        {"ordered_from": "2027/04/10"},
        {"ordered_to": "2027-02-30"},
        {"status": "unknown"},
        {"page": "0"},
        {"order_number": o3["order_number"][:-1]},
        {"order_number": "PO-1234567X"},
    ):
        response = admin.get("/api/admin/orders", query=query)
        assert response.status == 400 and response.code == "VALIDATION_ERROR", (query, response)


# trace: FR-041
def iso_minutes(n: int) -> str:
    return (datetime(2027, 4, 12, 10, 0, tzinfo=JST) + timedelta(minutes=n)).isoformat()


# trace: FR-042
def test_it_048_admin_order_detail(base, hooks, catalog):
    hooks.clock(BASE_TIME)
    buyer_user = make_user("detail.buyer@example.com", name="詳細 購入者")
    buyer = api_login(base, buyer_user.email)
    admin = _admin(base)
    oid = order_with(buyer, [(catalog.sku(price=1000, stock=5), 1)])["order_id"]
    assert buyer.post(f"/api/orders/{oid}/payment", json={"instruction": "decline"}).status == 409
    assert buyer.post(f"/api/orders/{oid}/payment", json={"instruction": "approve"}).status == 200
    response = admin.get(f"/api/admin/orders/{oid}")
    assert response.status == 200, response
    body = response.json()
    assert body["buyer"] == {
        "user_id": buyer_user.pk,
        "email": "detail.buyer@example.com",
        "name": "詳細 購入者",
    }
    assert [p["result"] for p in body["payments"]] == ["declined", "approved"]
    assert all(p["amount"] == body["amounts"]["total"] for p in body["payments"])
    assert body["payments"][0]["transaction_reference"] is None and body["payments"][1][
        "transaction_reference"
    ].startswith("MOCK-")
    assert [(h["from_status"], h["to_status"]) for h in body["status_history"]] == [
        (None, "created"),
        ("created", "paid"),
    ]
    assert (body["can_ship"], body["can_deliver"], body["can_cancel"]) == (True, False, True)
    assert admin.get("/api/admin/orders/999999").status == 404


# trace: FR-043, FR-044
def test_it_049_shipment_and_delivery(base, hooks, catalog):
    from orders.models import Order, OrderStatusHistory

    hooks.clock(BASE_TIME)
    sku = catalog.sku(stock=50)
    buyer = _buyer(base, "ship.buyer@example.com")
    admin = _admin(base)
    p1, p2, p3 = (_paid_order(buyer, sku) for _ in range(3))
    created = order_with(buyer, [(sku, 1)])["order_id"]
    tracking = "AbC-" + "1" * 26
    hooks.clock(BASE_TIME + timedelta(hours=2))
    admin = api_login(base, "admin.it@example.com")
    response = admin.post(
        f"/api/admin/orders/{p1}/shipment", json={"tracking_number": f"  {tracking} "}
    )
    assert response.status == 200, response
    body = response.json()
    assert body["status"] == "shipped" and body["tracking_number"] == tracking
    assert body["shipped_at"] == "2027-04-10T12:00:00+09:00"
    response = admin.post(f"/api/admin/orders/{p2}/shipment", json={"tracking_number": "   "})
    assert response.status == 200 and response.json()["tracking_number"] is None
    for bad in ("A" * 31, "ABC_123", "ＡＢＣ"):
        response = admin.post(f"/api/admin/orders/{p3}/shipment", json={"tracking_number": bad})
        assert response.status == 400 and response.code == "VALIDATION_ERROR", (bad, response)
    assert Order.objects.get(pk=p3).status == "paid"
    response = admin.post(f"/api/admin/orders/{created}/shipment", json={})
    assert response.status == 409 and response.code == "INVALID_ORDER_STATUS"
    assert response.json()["error"]["context"]["current_status"] == "created"
    response = admin.post(f"/api/admin/orders/{p1}/delivery")
    assert response.status == 200 and response.json()["status"] == "delivered"
    assert response.json()["delivered_at"] == "2027-04-10T12:00:00+09:00"
    for oid in (created, p1, p3):
        response = admin.post(f"/api/admin/orders/{oid}/delivery")
        assert response.status == 409 and response.code == "INVALID_ORDER_STATUS", (oid, response)
    for target in (999999, "abc"):
        for method, path in (("GET", ""), ("POST", "/shipment"), ("POST", "/delivery")):
            response = admin.request(
                method, f"/api/admin/orders/{target}{path}", json={} if method == "POST" else None
            )
            assert response.status == 404 and response.code == "ORDER_NOT_FOUND", (
                target,
                path,
                response,
            )
    history = list(
        OrderStatusHistory.objects.filter(order_id=p1)
        .order_by("id")
        .values_list("to_status", "actor_role")
    )
    assert history == [
        ("created", "buyer"),
        ("paid", "buyer"),
        ("shipped", "admin"),
        ("delivered", "admin"),
    ]
    assert OrderStatusHistory.objects.filter(order_id=p3).count() == 2


# trace: FR-043
def test_it_050_concurrent_shipments(base, hooks, catalog):
    from orders.models import OrderStatusHistory

    hooks.clock(BASE_TIME)
    sku = catalog.sku(stock=100)
    buyer = _buyer(base, "shippar@example.com")
    admins = [_admin(base, "admin.a@example.com"), _admin(base, "admin.b@example.com")]
    for trial in range(10):
        oid = _paid_order(buyer, sku)
        results, spread = concurrently(
            [
                lambda a=a, oid=oid: a.post(f"/api/admin/orders/{oid}/shipment", json={})
                for a in admins
            ]
        )
        assert spread <= 0.010, f"trial {trial}: send spread {spread * 1000:.1f}ms"
        assert statuses(results) == [200, 409], (trial, results)
        assert OrderStatusHistory.objects.filter(order_id=oid, to_status="shipped").count() == 1


# trace: FR-045, FR-033
def test_it_051_admin_cancellation(base, hooks, catalog):
    from orders.models import Order, PaymentRecord

    hooks.clock(BASE_TIME)
    sku = catalog.sku(stock=20)
    buyer = _buyer(base, "admincancel@example.com")
    admin = _admin(base)
    created = order_with(buyer, [(sku, 2)])["order_id"]
    assert stock_of(sku) == 18
    response = admin.post(f"/api/admin/orders/{created}/cancel")
    assert (
        response.status == 200 and response.json()["status"] == "cancelled" and stock_of(sku) == 20
    )
    seen = buyer.get(f"/api/orders/{created}").json()
    assert seen["status"] == "cancelled" and seen["status_history"][-1]["to_status"] == "cancelled"
    assert seen["status_history"][-1]["actor_role"] == "admin"
    paid = _paid_order(buyer, sku, 1)
    records = list(PaymentRecord.objects.filter(order_id=paid).values())
    assert admin.post(f"/api/admin/orders/{paid}/cancel").status == 200 and stock_of(sku) == 20
    assert list(PaymentRecord.objects.filter(order_id=paid).values()) == records
    shipped, delivered = _paid_order(buyer, sku), _paid_order(buyer, sku)
    admin.post(f"/api/admin/orders/{shipped}/shipment", json={})
    admin.post(f"/api/admin/orders/{delivered}/shipment", json={})
    admin.post(f"/api/admin/orders/{delivered}/delivery")
    for oid, state in ((shipped, "shipped"), (delivered, "delivered"), (created, "cancelled")):
        response = admin.post(f"/api/admin/orders/{oid}/cancel")
        assert response.status == 409 and response.code == "INVALID_ORDER_STATUS", (
            state,
            response,
        )
        assert Order.objects.get(pk=oid).status == state
    assert stock_of(sku) == 18
    assert admin.post("/api/admin/orders/999999/cancel").status == 404


# trace: FR-045, FR-034, FR-043, FR-031
def test_it_052_admin_cancellation_races(base, hooks, catalog):
    from orders.models import Order, OrderStatusHistory, PaymentRecord

    hooks.clock(BASE_TIME)
    sku = catalog.sku(stock=10)
    buyer = _buyer(base, "race.buyer@example.com")
    admin, admin2 = (
        _admin(base, "race.admin1@example.com"),
        _admin(base, "race.admin2@example.com"),
    )
    for trial in range(10):  # (1) administrator cancel vs buyer cancel
        oid = order_with(buyer, [(sku, 2)])["order_id"]
        results, spread = concurrently(
            [
                lambda oid=oid: admin.post(f"/api/admin/orders/{oid}/cancel"),
                lambda oid=oid: buyer.post(f"/api/orders/{oid}/cancel"),
            ]
        )
        assert spread <= 0.010, f"trial {trial}: send spread {spread * 1000:.1f}ms"
        assert statuses(results) == [200, 409], (trial, results)
        assert stock_of(sku) == 10
        assert OrderStatusHistory.objects.filter(order_id=oid, to_status="cancelled").count() == 1
    for trial in range(10):  # (2) administrator cancel vs shipment
        oid = _paid_order(buyer, sku, 2)
        results, spread = concurrently(
            [
                lambda oid=oid: admin.post(f"/api/admin/orders/{oid}/cancel"),
                lambda oid=oid: admin2.post(f"/api/admin/orders/{oid}/shipment", json={}),
            ]
        )
        assert spread <= 0.010, f"trial {trial}: send spread {spread * 1000:.1f}ms"
        assert statuses(results) == [200, 409], (trial, results)
        state = Order.objects.get(pk=oid).status
        if results[0].status == 200:
            assert state == "cancelled" and stock_of(sku) == 10
        else:
            assert state == "shipped" and stock_of(sku) == 8
            from catalog.models import Sku

            Sku.objects.filter(pk=sku.pk).update(stock_quantity=10)
    for trial in range(10):  # (3) administrator cancel vs buyer payment
        oid = order_with(buyer, [(sku, 2)])["order_id"]
        results, spread = concurrently(
            [
                lambda oid=oid: admin.post(f"/api/admin/orders/{oid}/cancel"),
                lambda oid=oid: buyer.post(f"/api/orders/{oid}/payment", json={}),
            ]
        )
        assert spread <= 0.010, f"trial {trial}: send spread {spread * 1000:.1f}ms"
        cancel, pay = results
        assert cancel.status == 200, (trial, cancel)
        approvals = PaymentRecord.objects.filter(order_id=oid, result="approved").count()
        assert approvals == (1 if pay.status == 200 else 0), (trial, pay)
        if pay.status != 200:
            assert pay.status == 409 and pay.code == "INVALID_ORDER_STATUS"
        assert Order.objects.get(pk=oid).status == "cancelled" and stock_of(sku) == 10


# trace: NFR-SC-03, SCR-901, SCR-004
def test_it_053_screen_authorization(base, hooks, catalog):
    from orders.models import Order

    hooks.clock(BASE_TIME)
    sku = catalog.sku(stock=20)
    make_user("screen.a@example.com")
    make_user("screen.b@example.com")
    make_user("screen.admin@example.com", role="admin", name="管理 一子")
    api_a = api_login(base, "screen.a@example.com")
    oid = order_with(api_a, [(sku, 1)])["order_id"]
    paid = _paid_order(api_a, sku)
    visitor = Http(base)
    for path in (
        "/cart",
        "/checkout",
        "/orders",
        f"/orders/{oid}",
        "/admin/orders",
        "/admin/skus",
        f"/admin/orders/{oid}",
    ):
        response = visitor.get(path)
        assert response.status == 302 and response.location.startswith("/login"), (path, response)
    buyer_b = screen_login(base, "screen.b@example.com")
    admin = screen_login(base, "screen.admin@example.com")
    for client, paths in (
        (buyer_b, ("/admin/orders", "/admin/skus", f"/admin/orders/{oid}")),
        (admin, ("/cart", "/checkout", "/orders", f"/orders/{oid}")),
    ):
        for path in paths:
            response = client.get(path)
            assert response.status == 403 and "権限" in visible_text(response.text), (
                path,
                response.status,
            )
    response = buyer_b.get(f"/orders/{oid}")
    assert response.status == 404 and "見つかりません" in visible_text(response.text)
    response = csrf_post(buyer_b, f"/admin/orders/{paid}/ship", {"tracking_number": ""})
    assert response.status == 403
    response = csrf_post(admin, f"/orders/{oid}/cancel", {})
    assert response.status == 403
    assert (
        Order.objects.get(pk=oid).status == "created"
        and Order.objects.get(pk=paid).status == "paid"
    )
