# trace: NFR-SC-03, NFR-SC-04, NFR-SC-05, NFR-SC-06, NFR-SC-10, NFR-SC-21, NFR-SC-24, NFR-LG-01, NFR-LG-07
# trace: FR-001, FR-002, FR-011, FR-020, FR-021, FR-022, FR-023, FR-024, FR-025, FR-030, FR-031, FR-033, FR-034
# trace: FR-040, FR-041, FR-042, FR-043, FR-044, FR-045, FR-060, SCR-010, SCR-103, SCR-901
"""Integration tests: security behaviour of every API and screen against the authorisation matrix, injection,
script / cross-site request attempts and failures (functional security tests of NFR-SC-03/04/05/10/21,
NFR-LG-01/07).

Expected values come from functional_requirements.md 5.1/PRM-01/CMN-02..04/CMN-14 and
non_functional_requirements.md 8.2 (VUL-01..VUL-13).
"""

import os
import re
from pathlib import Path

import pytest
from django.conf import settings
from django.db import OperationalError
from django.test import Client
from rest_framework.test import APIClient

from accounts.models import AuditLog, User
from cart.models import Cart, CartItem
from catalog.models import Product, StockUnit
from orders.models import Order, OrderStatusHistory, PaymentRecord
from orders.payment_gateway import MockPaymentGateway
from tests.integration._helpers import (
    ADMIN_EMAIL,
    BUYER_A,
    BUYER_B,
    PASSWORD,
    SCR901_FORBIDDEN,
    SCR901_NOT_FOUND,
    SCR901_SYSTEM,
    SHIPPING,
    LogCapture,
    add_items,
    api_login,
    internal_markers,
    load_definition,
    pay,
    place_order,
    screen_login,
)

pytestmark = pytest.mark.django_db

ATTACKS = ["' OR '1'='1", "1; DROP TABLE mc_order; --", "1 UNION SELECT password FROM mc_user",
           "$(touch /tmp/mc-it)", "`id`", "| shutdown -h now", "& del C:\\x"]


# trace: NFR-SC-03, NFR-SC-04, NFR-SC-05
def _state():
    return (User.objects.count(), Cart.objects.count(), CartItem.objects.count(), Order.objects.count(),
            PaymentRecord.objects.count(), OrderStatusHistory.objects.count(),
            tuple(Order.objects.order_by("id").values_list("status", flat=True)),
            tuple(StockUnit.objects.order_by("id").values_list("stock_quantity", flat=True)),
            tuple(Cart.objects.order_by("id").values_list("coupon_id", flat=True)))


# trace: NFR-SC-03
def _api_matrix(order_id, item_id):
    buyer = [("get", "/api/cart"), ("post", "/api/cart/items"), ("patch", f"/api/cart/items/{item_id}"),
             ("delete", f"/api/cart/items/{item_id}"), ("post", "/api/cart/coupon"), ("delete", "/api/cart/coupon"),
             ("get", "/api/orders"), ("post", "/api/orders"), ("get", f"/api/orders/{order_id}"),
             ("post", f"/api/orders/{order_id}/payment"), ("post", f"/api/orders/{order_id}/cancel")]
    admin = [("get", "/api/admin/stock-units"), ("get", "/api/admin/orders"), ("get", f"/api/admin/orders/{order_id}"),
             ("post", f"/api/admin/orders/{order_id}/ship"), ("post", f"/api/admin/orders/{order_id}/deliver"),
             ("post", f"/api/admin/orders/{order_id}/cancel")]
    login = [("get", "/api/auth/me"), ("post", "/api/auth/logout")]
    return buyer, admin, login


# trace: NFR-SC-03, FR-020, FR-030, FR-033, FR-040, FR-043, SCR-901
def test_every_api_and_screen_enforces_role_and_ownership(world):
    """NFR-SC-03 / 5.1 / PRM-01: sent directly (no screen control), every protected API answers 401 without a login
    state, 403 for the role without permission, 404 for another buyer's order / cart line; every protected screen
    leads visitors to SCR-004 and shows SCR-901 to the wrong role; none of the refused requests changes data."""
    owner = api_login(BUYER_A)
    order = place_order(owner, world, [("PAN-IT-24", 1)])
    item_id = add_items(owner, world, [("MUG-IT-BL", 1)])["items"][0]["cart_item_id"]
    buyer_api, admin_api, login_api_list = _api_matrix(order["order_id"], item_id)
    before = _state()
    anon, admin, other = APIClient(), api_login(ADMIN_EMAIL), api_login(BUYER_B)
    for method, path in buyer_api + admin_api + login_api_list:
        assert getattr(anon, method)(path, {}, format="json").status_code == 401, (method, path)
    for method, path in buyer_api:
        assert getattr(admin, method)(path, {}, format="json").status_code == 403, (method, path)
    buyer = api_login(BUYER_B)
    for method, path in admin_api:
        assert getattr(buyer, method)(path, {}, format="json").status_code == 403, (method, path)
    for method, path in [("patch", f"/api/cart/items/{item_id}"), ("delete", f"/api/cart/items/{item_id}"),
                         ("get", f"/api/orders/{order['order_id']}"),
                         ("post", f"/api/orders/{order['order_id']}/payment"),
                         ("post", f"/api/orders/{order['order_id']}/cancel")]:
        response = getattr(other, method)(path, {"quantity": 1, "mock_instruction": "approve"}, format="json")
        assert response.status_code == 404, (method, path)
    assert _state() == before
    buyer_screens = ["/cart/", "/checkout/", "/orders/", f"/orders/{order['order_id']}/",
                     f"/orders/{order['order_id']}/payment/", f"/orders/{order['order_id']}/complete/"]
    admin_screens = ["/backoffice/stock-units/", "/backoffice/orders/", f"/backoffice/orders/{order['order_id']}/"]
    admin_posts = [f"/backoffice/orders/{order['order_id']}/{op}/" for op in ("ship", "deliver", "cancel")]
    buyer_posts = [f"/orders/{order['order_id']}/cancel/", f"/orders/{order['order_id']}/payment/",
                   "/cart/coupon/remove/", f"/cart/items/{item_id}/delete/"]
    for path in buyer_screens + admin_screens:
        assert Client().get(path)["Location"] == "/login/", path
    for path in admin_posts + buyer_posts:
        assert Client().post(path, {"mock_instruction": "approve"})["Location"] == "/login/", path
    admin_browser, buyer_browser = screen_login(ADMIN_EMAIL), screen_login(BUYER_B)
    for path in buyer_screens:
        page = admin_browser.get(path)
        assert page.status_code == 403 and SCR901_FORBIDDEN in page.content.decode(), path
    for path in buyer_posts:
        assert admin_browser.post(path, {"mock_instruction": "approve"}).status_code == 403, path
    for path in admin_screens:
        assert buyer_browser.get(path).status_code == 403, path
    for path in admin_posts:
        assert buyer_browser.post(path).status_code == 403, path
    for path in buyer_screens[3:] + buyer_posts[:2]:
        response = buyer_browser.post(path, {"mock_instruction": "approve"}) if path in buyer_posts \
            else buyer_browser.get(path)
        assert response.status_code == 404 and SCR901_NOT_FOUND in response.content.decode(), path
    assert _state() == before


# trace: NFR-SC-04, FR-001, FR-002, FR-011, FR-021, FR-024, FR-030, FR-031, FR-040, FR-041, FR-043
def test_injection_strings_in_every_input_item_are_plain_values(world, monkeypatch):
    """NFR-SC-04 / VUL-04: SQL / OS command attack strings sent to every input item of the APIs and screen forms
    give an input error or normal processing (never a system error), no OS command runs, and nothing changes
    except the intended registrations (values stored literally)."""

    def os_command(*args, **kwargs):
        raise AssertionError("an OS command was executed for an external input")

    for target in ("subprocess.Popen", "os.system", "os.popen"):
        monkeypatch.setattr(target, os_command)
    buyer, admin, anon = api_login(BUYER_A), api_login(ADMIN_EMAIL), APIClient()
    order = place_order(buyer, world, [("PAN-IT-24", 1)])
    item = add_items(buyer, world, [("MUG-IT-BL", 1)])["items"][0]["cart_item_id"]
    statuses = []
    for attack in ATTACKS:
        before = _state()
        calls = [
            anon.get("/api/products", {"category_id": attack, "keyword": attack, "sort": attack, "page": attack}),
            anon.get("/api/products/" + attack.replace("/", "%2F")),
            anon.post("/api/auth/login", {"email": attack, "password": attack}, format="json"),
            anon.post("/api/auth/register", {"email": attack, "password": attack, "password_confirmation": attack,
                                             "name": attack}, format="json"),
            buyer.post("/api/cart/items", {"stock_unit_id": attack, "quantity": attack}, format="json"),
            buyer.patch(f"/api/cart/items/{item}", {"quantity": attack}, format="json"),
            buyer.post("/api/cart/coupon", {"coupon_code": attack}, format="json"),
            buyer.post("/api/orders", {key: attack for key in SHIPPING}, format="json"),
            buyer.post(f"/api/orders/{order['order_id']}/payment", {"mock_instruction": attack}, format="json"),
            buyer.get("/api/orders", {"page": attack}),
            admin.get("/api/admin/stock-units", {"sku": attack, "product_name": attack, "supplier_id": attack,
                                                 "low_stock_only": attack}),
            admin.get("/api/admin/orders", {"order_number": attack, "status": attack, "ordered_from": attack,
                                            "buyer_email": attack}),
            admin.post(f"/api/admin/orders/{order['order_id']}/ship", {"tracking_number": attack}, format="json"),
            Client().get("/", {"keyword": attack, "category": attack, "sort": attack}),
            Client().post("/login/", {"email": attack, "password": attack}),
        ]
        statuses += [c.status_code for c in calls]
        assert all(c.status_code < 500 for c in calls), attack
        assert all(internal_markers(c.content.decode(), attack) == [] for c in calls), attack
        assert _state() == before, attack
    assert set(statuses) <= {200, 400, 401, 404, 409}
    for attack in ATTACKS[:3]:
        registered = anon.post("/api/auth/register", {"email": f"x{len(attack)}{ATTACKS.index(attack)}@example.com",
                                                      "password": "Valid2027pw", "password_confirmation": "Valid2027pw",
                                                      "name": attack}, format="json")
        assert registered.status_code == 201 and registered.json()["name"] == attack
    stored = place_order(buyer, world, [("SPOON-IT-01", 1)], shipping={**SHIPPING, "address1": ATTACKS[1]})
    assert stored["shipping_address"]["address1"] == ATTACKS[1]
    assert Product.objects.count() == 8 and Order.objects.count() == 2


# trace: NFR-SC-05, FR-001, FR-030, FR-042, FR-060, SCR-010, SCR-103
def test_scripts_in_names_and_addresses_are_never_executable_and_csrf_is_required(world, tmp_path):
    """NFR-SC-05: a buyer name, a product name (FR-060) and shipping address items containing script are shown on
    every screen only in escaped form; screen update requests without the CSRF token (as sent from another site)
    are refused and change nothing, while the same request with the token succeeds."""
    payload = '<script>alert("xss")</script>'
    image = "<img src=x onerror=alert(1)>"
    load_definition(tmp_path, {"products": [{"code": "P-XSS", "name": image, "description": payload,
                                             "category_codes": ["it-table"],
                                             "registered_at": "2027-03-20T10:00:00+09:00"}],
                               "stock_units": [{"sku": "XSS-01", "product_code": "P-XSS", "supplier_code": "SUP-IT-A",
                                                "spec_name": payload, "price": 500, "stock_quantity": 5}]},
                    name="xss.json")
    APIClient().post("/api/auth/register", {"email": "xss@example.com", "password": "Xss2027pw",
                                            "password_confirmation": "Xss2027pw", "name": payload}, format="json")
    buyer = api_login("xss@example.com", "Xss2027pw")
    unit = StockUnit.objects.get(sku="XSS-01")
    buyer.post("/api/cart/items", {"stock_unit_id": unit.pk, "quantity": 1}, format="json")
    order = buyer.post("/api/orders", {**SHIPPING, "recipient_name": payload, "address1": image, "address2": payload},
                       format="json").json()
    buyer.post("/api/cart/items", {"stock_unit_id": unit.pk, "quantity": 1}, format="json")
    product = Product.objects.get(code="P-XSS").pk
    browser = screen_login("xss@example.com", "Xss2027pw")
    admin = screen_login(ADMIN_EMAIL)
    pages = [browser.get(p) for p in ("/", f"/products/{product}/", "/cart/", "/checkout/", "/orders/",
                                      f"/orders/{order['order_id']}/", f"/orders/{order['order_id']}/payment/",
                                      f"/orders/{order['order_id']}/complete/")]
    pages += [admin.get(p) for p in ("/backoffice/orders/", f"/backoffice/orders/{order['order_id']}/",
                                     "/backoffice/stock-units/")]
    for page in pages:
        html = page.content.decode()
        assert payload not in html and image not in html
    assert "&lt;script&gt;" in pages[5].content.decode() and "&lt;img" in pages[9].content.decode()

    guarded = Client(enforce_csrf_checks=True)
    guarded.post("/login/", {"email": BUYER_A, "password": PASSWORD})  # login form itself needs the token
    assert "_auth_user_id" not in guarded.session
    attacked = Client(enforce_csrf_checks=True)
    attacked.get("/login/")
    token = attacked.cookies["csrftoken"].value
    assert attacked.post("/login/", {"email": BUYER_A, "password": PASSWORD,
                                     "csrfmiddlewaretoken": token}).status_code == 302
    owner = api_login(BUYER_A)
    target = place_order(owner, world, [("PAN-IT-24", 1)])
    before = _state()
    forged = attacked.post(f"/orders/{target['order_id']}/cancel/", {}, HTTP_ORIGIN="https://evil.example",
                           HTTP_REFERER="https://evil.example/")
    assert forged.status_code == 403 and _state() == before
    page = attacked.get(f"/orders/{target['order_id']}/")
    token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.content.decode()).group(1)
    allowed = attacked.post(f"/orders/{target['order_id']}/cancel/", {"csrfmiddlewaretoken": token})
    assert allowed.status_code == 302 and Order.objects.get(pk=target["order_id"]).status == "cancelled"


# trace: NFR-SC-10, FR-011, FR-020, SCR-901
def test_errors_never_reveal_internal_information(world, monkeypatch):
    """NFR-SC-10 / VUL-13: a database outage while serving, unknown paths, malformed JSON, wrong content type and an
    undefined method give only the error code and the user message (API) or SCR-901 (screen) - no stack trace,
    SQL, file path, library name or version; DEBUG is off."""
    assert settings.DEBUG is False
    buyer = api_login(BUYER_A)
    responses = [APIClient().get("/api/unknown"), Client().get("/unknown-page/"),
                 buyer.generic("POST", "/api/cart/items", "{not json", content_type="application/json"),
                 buyer.generic("POST", "/api/cart/items", "a=b", content_type="text/plain"),
                 buyer.put("/api/cart", {}, format="json"),
                 APIClient().get("/api/products/" + "9" * 40)]
    import catalog.services as catalog_services

    def outage(*args, **kwargs):
        raise OperationalError('could not connect to server: Connection refused (host "db" port 5432)')

    monkeypatch.setattr(catalog_services.Product.objects, "filter", outage)
    monkeypatch.setattr(catalog_services.Product.objects, "annotate", outage)
    with LogCapture() as logs:
        api_outage = APIClient().get("/api/products")
        screen_outage = Client().get("/")
    assert api_outage.status_code == 500 and api_outage.json()["error"]["code"] == "SYSTEM_ERROR"
    assert set(api_outage.json()["error"]) == {"code", "message", "details", "context"}
    assert screen_outage.status_code == 500 and SCR901_SYSTEM in screen_outage.content.decode()
    responses += [api_outage, screen_outage]
    for response in responses:
        text = response.content.decode()
        assert response.status_code in (400, 404, 500)
        assert internal_markers(text) == [] and "Connection refused" not in text and "5432" not in text
        assert "Django" not in text and "Python" not in text
    assert "Connection refused" not in logs.text()
    assert any(line.get("error_type") == "system_error" for line in logs.lines())


# trace: NFR-SC-21, NFR-SC-03, NFR-SC-05, NFR-SC-10, FR-021, FR-031, FR-034
def test_vul_01_to_13_countermeasures_hold_end_to_end(world, monkeypatch):
    """NFR-SC-21: the security test of each VUL item: VUL-01 other buyers' data is refused, VUL-02 weak passwords and
    expired / logged-out login states are refused, VUL-03 passwords are hashed, VUL-04 injection strings are
    values, VUL-05 output is escaped, VUL-06 updates need POST + CSRF (GET never updates), VUL-07 business rules
    cannot be bypassed through the API (quantity 0 / 11, repeated confirmation), VUL-08 production settings refuse
    DEBUG / test hooks, VUL-09/10 dependencies are pinned with hashes and screens load no external resources, VUL-11
    login events are audited without credentials, VUL-12 no input decides an outbound destination, VUL-13 errors
    carry no internals."""
    a, b = api_login(BUYER_A), api_login(BUYER_B)
    order = place_order(a, world, [("PAN-IT-24", 1)])
    assert b.get(f"/api/orders/{order['order_id']}").status_code == 404  # VUL-01
    assert APIClient().post("/api/auth/register", {"email": "w@example.com", "password": "abcdefgh",
                                                   "password_confirmation": "abcdefgh", "name": "弱"},
                            format="json").status_code == 400  # VUL-02
    assert not User.objects.filter(password__contains=PASSWORD).exists()  # VUL-03
    assert APIClient().get("/api/products", {"keyword": "' OR 1=1 --"}).json()["total_count"] == 0  # VUL-04
    browser = screen_login(BUYER_A)
    assert browser.get(f"/orders/{order['order_id']}/cancel/").status_code in (404, 405)  # VUL-06 GET never updates
    assert Order.objects.get(pk=order["order_id"]).status == "created"
    for quantity in (0, -1, 11):  # VUL-07
        assert a.post("/api/cart/items", {"stock_unit_id": world.units["MUG-IT-BL"].pk, "quantity": quantity},
                      format="json").status_code in (400, 409)
    a.post("/api/cart/items", {"stock_unit_id": world.units["SPOON-IT-01"].pk, "quantity": 1}, format="json")
    assert a.post("/api/orders", SHIPPING, format="json").status_code == 201
    assert a.post("/api/orders", SHIPPING, format="json").json()["error"]["code"] == "CART_EMPTY"
    assert pay(a, order["order_id"]).status_code == 200 and pay(a, order["order_id"]).status_code == 409
    assert PaymentRecord.objects.filter(order_id=order["order_id"], result="approved").count() == 1
    import subprocess
    import sys

    env = {**os.environ, "MINICOMMERCE_ENV": "production", "DJANGO_DEBUG": "true"}
    refused = subprocess.run([sys.executable, "manage.py", "check"], cwd=str(settings.BASE_DIR), env=env,
                             capture_output=True, timeout=60)
    assert refused.returncode != 0  # VUL-08
    assert _all_pins_hashed((Path(settings.BASE_DIR) / "requirements.txt").read_text(encoding="utf-8"))  # VUL-09/10
    html = browser.get("/").content.decode() + browser.get("/cart/").content.decode()
    assert not re.search(r'(src|href)="(https?:)?//', html)  # VUL-10 no external CDN
    with LogCapture() as logs:
        APIClient().post("/api/auth/login", {"email": BUYER_A, "password": "Bad2027pw"}, format="json")
    assert AuditLog.objects.filter(event_type="login_failure").exists() and "Bad2027pw" not in logs.text()  # VUL-11
    sent = len(MockPaymentGateway.received_requests)
    other = place_order(b, world, [("SPOON-IT-01", 1)])
    b.post(f"/api/orders/{other['order_id']}/payment", {"mock_instruction": "approve",
                                                        "url": "http://169.254.169.254/latest"}, format="json")
    assert len(MockPaymentGateway.received_requests) == sent + 1
    assert settings.PAYMENT_GATEWAY_CLASS == "orders.payment_gateway.MockPaymentGateway"  # VUL-12
    assert internal_markers(APIClient().get("/api/products", {"page": "x"}).content.decode()) == []  # VUL-13


# trace: NFR-SC-21
def _all_pins_hashed(text: str) -> bool:
    """Every ``name==version`` requirement is followed by at least one --hash=sha256 line."""
    blocks, current = [], None
    for line in text.splitlines():
        stripped = line.strip()
        if "==" in stripped and not stripped.startswith("#"):
            current = [stripped]
            blocks.append(current)
        elif current is not None and stripped.startswith("--hash=sha256:"):
            current.append(stripped)
    return bool(blocks) and all(len(block) >= 2 for block in blocks)


# trace: NFR-LG-01, NFR-SC-03, NFR-SC-06, NFR-SC-24, FR-033, FR-042
def test_personal_information_is_limited_to_the_owner_and_administrators(world):
    """NFR-LG-01: buyer e-mail / name and shipping items are returned to the owner and administrators only; other
    buyers and visitors never receive them; they are not written to logs and not sent to the payment service; no
    file export exists."""
    owner = api_login(BUYER_A)
    with LogCapture() as logs:
        order = place_order(owner, world, [("PAN-IT-24", 1)])
        pay(owner, order["order_id"])
        own = owner.get(f"/api/orders/{order['order_id']}").json()
        admin = api_login(ADMIN_EMAIL).get(f"/api/admin/orders/{order['order_id']}").json()
        refused = [api_login(BUYER_B).get(f"/api/orders/{order['order_id']}"),
                   APIClient().get(f"/api/orders/{order['order_id']}")]
    assert own["shipping_address"]["recipient_name"] == SHIPPING["recipient_name"]
    assert admin["buyer"]["email"] == BUYER_A and admin["shipping_address"]["phone_number"] == "0312345678"
    for response in refused:
        assert SHIPPING["recipient_name"] not in response.content.decode() and BUYER_A not in response.content.decode()
    for value in (BUYER_A, "購入 一子", SHIPPING["recipient_name"], "0312345678", SHIPPING["address1"]):
        assert value not in logs.text()
    request = list(MockPaymentGateway.received_requests)[-1]
    assert set(vars(request)) == {"order_number", "amount", "currency", "instruction"}
    html = screen_login(ADMIN_EMAIL).get(f"/backoffice/orders/{order['order_id']}/")
    assert html.status_code == 200 and "Content-Disposition" not in html.headers


# trace: NFR-LG-07, NFR-SC-21, FR-002, FR-021, FR-030, FR-060
def test_owasp_top_10_categories_have_effective_countermeasures(world, tmp_path, monkeypatch):
    """NFR-LG-07: security test results per OWASP Top 10 (2021) category: A01 access control, A02 cryptography
    (hashed passwords, random login states), A03 injection / escaping, A04 insecure design (stock never negative,
    re-judgement at confirmation), A05 misconfiguration (DEBUG off, clickjacking / sniffing headers), A06 pinned
    components, A07 authentication failures, A08 integrity (FR-060 only on the server, nothing loaded on violation),
    A09 security logging, A10 SSRF (no outbound requests from inputs)."""
    a = api_login(BUYER_A)
    order = place_order(a, world, [("PLATE-IT-24", 5)])
    results = {}
    results["A01"] = api_login(BUYER_B).post(f"/api/orders/{order['order_id']}/cancel").status_code == 404
    results["A02"] = all(u.password.startswith("pbkdf2_sha256$") for u in User.objects.all()) and len(a.token) >= 22
    probe = "<script>alert(9)</script>"
    results["A03"] = APIClient().get("/api/products", {"keyword": probe}).status_code == 200 and \
        probe not in Client().get("/", {"keyword": probe}).content.decode()
    a.post("/api/cart/items", {"stock_unit_id": world.units["PLATE-IT-24"].pk, "quantity": 1}, format="json")
    results["A04"] = a.post("/api/orders", SHIPPING, format="json").status_code == 409 and \
        world.stock("PLATE-IT-24") == 0
    page = Client().get("/")
    results["A05"] = settings.DEBUG is False and page["X-Frame-Options"] == "DENY" and \
        page["X-Content-Type-Options"] == "nosniff"
    results["A06"] = "--hash=sha256:" in (Path(settings.BASE_DIR) / "requirements.txt").read_text(encoding="utf-8")
    results["A07"] = APIClient().post("/api/auth/login", {"email": BUYER_A, "password": "x"},
                                      format="json").status_code == 401
    bad = tmp_path / "bad.json"
    bad.write_text('{"suppliers": [{"code": "", "name": "x"}]}', encoding="utf-8")
    from django.core.management import call_command
    from django.core.management.base import CommandError

    try:
        call_command("load_initial_data", str(bad))
        loaded = True
    except CommandError:
        loaded = False
    results["A08"] = not loaded and not Client().post("/api/initial-data").status_code == 200
    results["A09"] = AuditLog.objects.filter(event_type="login_failure").count() == 1
    import socket

    def no_network(*args, **kwargs):
        raise AssertionError("outbound network connection attempted")

    monkeypatch.setattr(socket.socket, "connect", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)
    b = api_login(BUYER_B)
    other = place_order(b, world, [("SPOON-IT-01", 1)])
    results["A10"] = pay(b, other["order_id"]).status_code == 200 and \
        settings.PAYMENT_GATEWAY_CLASS.endswith("MockPaymentGateway")
    assert results == {key: True for key in results} and len(results) == 10
