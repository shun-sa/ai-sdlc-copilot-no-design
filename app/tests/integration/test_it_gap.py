# trace: NFR-SC-10, NFR-OM-06, NFR-EN-05, IFR-001, NFR-SC-04, FR-031
# trace: FR-032, FR-033, SCR-009, SCR-010
"""GAP_FILL integration cases found by comparing the AI INITIAL cases
with the Required Coverage:

IT-071 internal information on malformed requests (the database-stopped
part is in test_it_env01.py), IT-073 test states only where allowed,
IT-074 no external communication / CDN, IT-075 injection strings, IT-076
order history / detail screens (formats, display names, available
operations).
"""

from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import time
from datetime import datetime

import pytest
from django.conf import settings

from tests.integration._helpers import (
    BASE_TIME,
    JST,
    Http,
    add_to_cart,
    api_login,
    make_user,
    order_with,
    screen_login,
    visible_text,
)

pytestmark = pytest.mark.django_db(transaction=True)
INTERNAL_MARKERS = (
    "Traceback",
    'File "',
    ".py",
    "SELECT ",
    "psycopg",
    "django",
    "rest_framework",
    "/app/",
    "Exception",
    "line ",
)


# trace: NFR-SC-10
def test_it_071_internal_info_on_malformed_requests(base, hooks, catalog):
    make_user("malformed.buyer@example.com")
    buyer = api_login(base, "malformed.buyer@example.com")
    sku = catalog.sku(price=1000, stock=10)
    missing_sku_id = sku.pk + 100000
    checks = [
        (Http(base).get("/api/no-such-endpoint"), (404,)),
        (Http(base).get("/no-such-page"), (404,)),
        (Http(base).post("/api/users", raw_body=b'{"email": '), (400,)),
        (Http(base).post("/api/auth/login", json=["not", "an", "object"]), (400,)),
        (
            Http(base).request(
                "POST", "/api/users", raw_body=b"email=a", headers={"Content-Type": "text/plain"}
            ),
            (400, 415),
        ),
        (buyer.request("PUT", "/api/cart", json={}), (405,)),
        # FR-021: the quantity condition is "an integer of 1 or more"
        # only, so a huge integer is not an input error; an existing SKU
        # gives E-021-05 (over the limit of 10, 409) and a missing SKU
        # gives E-021-04 (404).
        (buyer.post("/api/cart/items", json={"sku_id": sku.pk, "quantity": 10**30}), (409,)),
        (
            buyer.post("/api/cart/items", json={"sku_id": missing_sku_id, "quantity": 10**30}),
            (404,),
        ),
        (buyer.post("/api/cart/items", json={"sku_id": sku.pk, "quantity": "1e30"}), (400,)),
        (buyer.get("/api/orders/%00"), (404,)),
    ]
    for response, expected in checks:
        assert response.status in expected, response
        for marker in INTERNAL_MARKERS:
            assert marker not in response.text, (marker, response)
        if response.header(
            "Content-Type",
        ) and "json" in response.header("Content-Type"):
            assert "error" in response.json() and response.json()["error"]["code"]


# trace: NFR-OM-06
def test_it_073_test_states_only_where_allowed(base, settings):
    from core.models import TestHookState

    settings.MC_TEST_HOOKS_ENABLED = False
    for method, path, body in (
        ("PUT", "/api/test-support/clock", {"now": "2027-04-10T10:00:00+09:00"}),
        ("PUT", "/api/test-support/payment-mock", {"mode": "unreachable"}),
        ("PUT", "/api/test-support/failures", {"order_placement": True}),
        ("DELETE", "/api/test-support/state", None),
    ):
        response = Http(base).request(method, path, json=body)
        assert response.status == 404, (path, response)
    assert TestHookState.objects.count() == 0
    env = {k: v for k, v in os.environ.items() if not k.startswith(("MC_", "DJANGO_"))}
    env.update(
        {
            "MC_ENVIRONMENT": "production",
            "DJANGO_SECRET_KEY": "p" * 60,
            "DJANGO_ALLOWED_HOSTS": "example.com",
            "DJANGO_SETTINGS_MODULE": "config.settings",
            "MC_TEST_HOOKS_ENABLED": "true",
        }
    )
    code = "import django; django.setup(); from core import testhooks; print(testhooks.enabled())"
    refused = subprocess.run(
        [sys.executable, "-c", code],
        cwd=settings.BASE_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    assert refused.returncode != 0 and "MC_TEST_HOOKS_ENABLED" in refused.stderr
    env["MC_TEST_HOOKS_ENABLED"] = "false"
    allowed = subprocess.run(
        [sys.executable, "-c", code],
        cwd=settings.BASE_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    assert allowed.returncode == 0 and allowed.stdout.strip() == "False", allowed.stderr


# trace: NFR-EN-05, IFR-001
def test_it_074_no_external_connections_or_cdn(base, hooks, catalog, monkeypatch):
    hooks.clock(BASE_TIME)
    product = catalog.product("通信確認")
    sku = catalog.sku(product, stock=20)
    make_user("offline.buyer@example.com")
    make_user("offline.admin@example.com", role="admin", name="管理 一子")
    destinations = []
    original_connect = socket.socket.connect
    original_connect_ex = socket.socket.connect_ex

    def record(self, address):
        destinations.append(address)
        return original_connect(self, address)

    def record_ex(self, address):
        destinations.append(address)
        return original_connect_ex(self, address)

    monkeypatch.setattr(socket.socket, "connect", record)
    monkeypatch.setattr(socket.socket, "connect_ex", record_ex)
    api = api_login(base, "offline.buyer@example.com")
    approved = order_with(api, [(sku, 1)])["order_id"]
    declined = order_with(api, [(sku, 1)])["order_id"]
    assert (
        api.post(f"/api/orders/{approved}/payment", json={"instruction": "approve"}).status == 200
    )
    assert (
        api.post(f"/api/orders/{declined}/payment", json={"instruction": "decline"}).status == 409
    )
    add_to_cart(api, sku, 1)
    buyer = screen_login(base, "offline.buyer@example.com")
    admin = screen_login(base, "offline.admin@example.com")
    pages = [
        (buyer, p)
        for p in (
            "/",
            f"/products/{product.pk}",
            "/cart",
            "/checkout",
            f"/orders/{declined}/payment",
            "/orders",
            f"/orders/{approved}",
            f"/orders/{declined}/complete",
        )
    ]
    pages += [(admin, p) for p in ("/admin/skus", "/admin/orders", f"/admin/orders/{approved}")]
    pages += [(Http(base), p) for p in ("/login", "/signup")]
    for client, path in pages:
        response = client.get(path)
        assert response.status == 200, path
        external = re.findall(
            r'(?:src|href|action)\s*=\s*"((?:https?:)?//[^"]*)"', response.text, re.I
        )
        assert external == [], (path, external)
    for asset in ("/static/web/style.css", "/static/web/app.js"):
        response = Http(base).get(asset)
        assert response.status == 200 and not re.search(
            r"https?://|url\(\s*['\"]?//", response.text
        ), asset
    monkeypatch.undo()
    hosts = {address[0] for address in destinations if isinstance(address, tuple)}
    db_host = settings.DATABASES["default"]["HOST"]
    assert hosts <= {"127.0.0.1", "::1", "localhost", db_host}, hosts


# trace: NFR-SC-04
def test_it_075_injection_strings_are_plain_input(base, hooks, catalog):
    from accounts.models import AuditLog, User
    from catalog.models import Product
    from orders.models import Order, ShippingAddress

    hooks.clock(BASE_TIME)
    sku = catalog.sku(catalog.product("通常商品"), stock=50)
    make_user("inject.buyer@example.com")
    make_user("inject.admin@example.com", role="admin", name="管理 一子")
    buyer = api_login(base, "inject.buyer@example.com")
    admin = api_login(base, "inject.admin@example.com")
    payloads = [
        "' OR '1'='1",
        "1; DROP TABLE mc_order; --",
        '" OR ""="',
        "%' --",
        "'; SELECT pg_sleep(5); --",
        "$(rm -rf /)",
        "`id`",
        "| cat /etc/passwd",
    ]
    products = Product.objects.count()
    for payload in payloads:
        started = time.monotonic()
        response = Http(base).get("/api/products", query={"keyword": payload})
        assert response.status == 200 and response.json()["results"] == [], (payload, response)
        for key in ("category_id", "sort", "page"):
            assert Http(base).get("/api/products", query={key: payload}).status == 400, (
                key,
                payload,
            )
        login = Http(base).post("/api/auth/login", json={"email": payload, "password": payload})
        assert login.status in (400, 401), (payload, login)
        for query in ({"buyer_email": payload}, {"order_number": payload}):
            response = admin.get("/api/admin/orders", query=query)
            assert response.status in (200, 400) and (
                response.status == 400 or response.json()["results"] == []
            ), (query, response)
        response = admin.get("/api/admin/skus", query={"sku": payload, "product_name": payload})
        assert response.status in (200, 400) and (
            response.status == 400 or response.json()["results"] == []
        )
        assert buyer.post("/api/cart/coupon", json={"coupon_code": payload}).status in (400, 409)
        assert time.monotonic() - started < 4.0, payload
    named = Http(base).post(
        "/api/users",
        json={
            "email": "inject.new@example.com",
            "password": "Inject2027x",
            "password_confirmation": "Inject2027x",
            "name": payloads[1],
        },
    )
    assert (
        named.status == 201
        and User.objects.get(email="inject.new@example.com").name == payloads[1]
    )
    add_to_cart(buyer, sku, 1)
    response = buyer.post(
        "/api/orders",
        json={
            "recipient_name": payloads[0],
            "postal_code": "1234567",
            "prefecture_code": "13",
            "address1": payloads[1],
            "address2": payloads[5],
            "phone": "0312345678",
        },
    )
    assert response.status == 201, response
    stored = ShippingAddress.objects.get(order_id=response.json()["order_id"])
    assert (stored.recipient_name, stored.address1, stored.address2) == (
        payloads[0],
        payloads[1],
        payloads[5],
    )
    assert Product.objects.count() == products and Order.objects.count() == 1
    assert not AuditLog.objects.filter(event_type="login_success", user_id=None).exists()


# trace: FR-032, FR-033, SCR-009, SCR-010
def test_it_076_order_history_and_detail_screens(base, hooks, catalog):
    catalog.coupon(
        "PCT10",
        valid_from=datetime(2027, 3, 1, tzinfo=JST),
        valid_to=datetime(2027, 4, 30, tzinfo=JST),
    )
    make_user("screen.history@example.com")
    make_user("screen.history.admin@example.com", role="admin", name="管理 一子")
    big = catalog.sku(price=5000, stock=10)
    mid = catalog.sku(price=5550, stock=10)
    small = catalog.sku(price=1000, stock=10)

    def as_of(text):
        hooks.clock(text)
        return api_login(base, "screen.history@example.com"), api_login(
            base, "screen.history.admin@example.com"
        )

    buyer, _ = as_of("2027-04-01T10:00:00+09:00")
    first = order_with(buyer, [(big, 1)])
    buyer, _ = as_of("2027-04-02T10:00:00+09:00")
    add_to_cart(buyer, mid, 1)
    assert buyer.post("/api/cart/coupon", json={"coupon_code": "PCT10"}).status == 200
    second = buyer.post(
        "/api/orders",
        json={
            "recipient_name": "履歴 太郎",
            "postal_code": "1234567",
            "prefecture_code": "13",
            "address1": "住所",
            "address2": "",
            "phone": "0312345678",
        },
    ).json()
    buyer, _ = as_of("2027-04-02T11:00:00+09:00")
    assert buyer.post(f"/api/orders/{second['order_id']}/payment", json={}).status == 200
    third = order_with(buyer, [(small, 1)])
    assert buyer.post(f"/api/orders/{third['order_id']}/payment", json={}).status == 200
    buyer, admin = as_of("2027-04-02T12:00:00+09:00")
    assert (
        admin.post(
            f"/api/admin/orders/{second['order_id']}/shipment",
            json={"tracking_number": "1234-5678-9012"},
        ).status
        == 200
    )
    screen = screen_login(base, "screen.history@example.com")
    history = visible_text(screen.get("/orders").text)
    row = re.search(re.escape(first["order_number"]) + r"(.{0,120})", history, re.S).group(0)
    assert "2027/04/01 10:00" in row and "注文受付" in row and "5,500円" in row, row
    row = re.search(re.escape(second["order_number"]) + r"(.{0,120})", history, re.S).group(0)
    assert "出荷済" in row and "6,044円" in row, row
    detail_html = screen.get(f"/orders/{second['order_id']}").text
    detail = visible_text(detail_html)
    for expected in (
        "出荷済",
        "5,550円",
        "555円",
        "4,995円",
        "500円",
        "549円",
        "6,044円",
        "1234-5678-9012",
    ):
        assert expected in detail, expected
    positions = [
        detail.rfind(stamp)
        for stamp in ("2027/04/02 10:00", "2027/04/02 11:00", "2027/04/02 12:00")
    ]
    assert all(p >= 0 for p in positions) and positions == sorted(positions), positions
    for label in ("注文受付", "支払済", "出荷済"):
        assert label in detail, label
    assert "支払う" not in detail and "キャンセルする" not in detail
    created = visible_text(screen.get(f"/orders/{first['order_id']}").text)
    assert "支払う" in created and "キャンセルする" in created and "注文受付" in created
    paid = visible_text(screen.get(f"/orders/{third['order_id']}").text)
    assert "キャンセルする" in paid and "支払う" not in paid and "支払済" in paid
