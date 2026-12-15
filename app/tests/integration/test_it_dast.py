# trace: NFR-SC-29, NFR-SC-04, NFR-SC-05, NFR-SC-10, NFR-SC-19, NFR-SC-21, NFR-LG-07, NFR-SC-03, FR-001, FR-002
# trace: FR-003, FR-011, FR-021, FR-022, FR-030, FR-033, FR-040, FR-041, SCR-001, SCR-002, SCR-003
# trace: SCR-004, SCR-005, SCR-006, SCR-007, SCR-008, SCR-009, SCR-010, SCR-101, SCR-102, SCR-103, SCR-901
"""Dynamic security diagnosis (DAST) of all screens and APIs: black-box HTTP probes against a real server thread
(pytest-django live_server on the disposable test database) - injection, reflected / stored script, CSRF,
session handling, access control, error disclosure and security headers.

This is the dynamic diagnosis executed in this experiment (NFR-SC-29 and the "脆弱性診断" clauses of NFR-SC-04/05/10/
19/21, NFR-LG-07). It is an AI-generated scanner, not a third-party product, run on ENV-01-equivalent code; it does
not replace the pre-production diagnosis on the production platform. Findings are graded HIGH / MEDIUM / LOW;
the requirement threshold is "重大度 高以上 0件".
"""

import re
import time
from urllib.parse import quote

import pytest

from accounts.models import User
from cart.models import Cart, CartItem
from catalog.models import StockUnit
from orders.models import Order, PaymentRecord
from tests.integration._helpers import (
    ADMIN_EMAIL,
    BUYER_A,
    BUYER_B,
    PASSWORD,
    SHIPPING,
    Http,
    internal_markers,
    without_reflection,
)

pytestmark = pytest.mark.django_db(transaction=True)

SQLI = ["'", "\"", "' OR '1'='1", "1) OR (1=1", "1; SELECT pg_sleep(3)--", "'; SELECT pg_sleep(3)--"]
OSCMD = ["; sleep 3", "$(sleep 3)", "`sleep 3`", "| ping -n 4 127.0.0.1"]
DB_ERRORS = ("syntax error", "psycopg", "pg_sleep", "unterminated quoted", "ProgrammingError", "DataError",
             "OperationalError", "SQL")
XSS = "<script>alert('mcX9')</script>"
CSRF_TOKEN_VALUE = re.compile(r'(name="csrfmiddlewaretoken" value=")[A-Za-z0-9]{64}(")')


# trace: NFR-SC-29
class Finding:
    def __init__(self, severity, category, location, detail):
        self.severity, self.category, self.location, self.detail = severity, category, location, detail

    def __repr__(self):
        return f"{self.severity} {self.category} {self.location}: {self.detail}"


# trace: NFR-SC-29
class Scanner:
    """Collects findings while probing a running server."""

    def __init__(self, base):
        self.base = base
        self.findings = []

    def add(self, severity, category, location, detail):
        self.findings.append(Finding(severity, category, location, detail))

    def high(self):
        return [f for f in self.findings if f.severity == "HIGH"]

    def check_response(self, location, result, html=False, reflected=""):
        if result.status >= 500:
            self.add("HIGH", "A05-error", location, f"status {result.status}")
        markers = internal_markers(result.text, reflected)
        if markers:
            self.add("HIGH", "A05-disclosure", location, ",".join(markers))
        if "X-Powered-By" in result.headers:
            self.add("LOW", "A05-header", location, "X-Powered-By")
        if result.headers.get("Access-Control-Allow-Origin") == "*":
            self.add("MEDIUM", "A05-cors", location, "wildcard CORS")
        if html and result.status == 200:
            if result.headers.get("X-Frame-Options") not in ("DENY", "SAMEORIGIN"):
                self.add("MEDIUM", "A05-clickjacking", location, "X-Frame-Options missing")
            if result.headers.get("X-Content-Type-Options") != "nosniff":
                self.add("LOW", "A05-nosniff", location, "nosniff missing")
            if re.search(r'(src|href)="(https?:)?//', result.text):
                self.add("MEDIUM", "A08-external-resource", location, "external resource reference")


# trace: NFR-SC-29
def _targets(world, order_id, item_id):
    product = world.products["P-MUG"].pk
    screens = {
        "anon": ["/", f"/products/{product}/", "/signup/", "/login/", "/products/999999/"],
        "buyer": ["/", "/cart/", "/checkout/", "/orders/", f"/orders/{order_id}/", f"/orders/{order_id}/complete/",
                  f"/orders/{order_id}/payment/"],
        "admin": ["/backoffice/stock-units/", "/backoffice/orders/", f"/backoffice/orders/{order_id}/"],
    }
    apis = {
        "anon": [("GET", "/api/categories"), ("GET", "/api/products"), ("GET", f"/api/products/{product}")],
        "buyer": [("GET", "/api/auth/me"), ("GET", "/api/cart"), ("GET", "/api/orders"),
                  ("GET", f"/api/orders/{order_id}")],
        "admin": [("GET", "/api/admin/stock-units"), ("GET", "/api/admin/orders"),
                  ("GET", f"/api/admin/orders/{order_id}")],
    }
    return screens, apis


# trace: NFR-SC-29
def _prepare(live_server, world):
    buyer = Http(live_server.url)
    buyer.login_api(BUYER_A)
    buyer.post("/api/cart/items", json_body={"stock_unit_id": world.units["PAN-IT-24"].pk, "quantity": 1})
    order = buyer.post("/api/orders", json_body=SHIPPING).json()
    item = buyer.post("/api/cart/items", json_body={"stock_unit_id": world.units["MUG-IT-BL"].pk,
                                                    "quantity": 1}).json()["items"][0]["cart_item_id"]
    return order, item


# trace: NFR-SC-29
def _state():
    return (User.objects.count(), Cart.objects.count(), CartItem.objects.count(), Order.objects.count(),
            PaymentRecord.objects.count(), tuple(StockUnit.objects.order_by("id").values_list("stock_quantity",
                                                                                              flat=True)),
            tuple(Order.objects.order_by("id").values_list("status", flat=True)))


# trace: NFR-SC-29
def _sessions(live_server):
    anon = Http(live_server.url)
    buyer_screen = Http(live_server.url)
    assert buyer_screen.login_screen(BUYER_A).status == 302
    admin_screen = Http(live_server.url)
    assert admin_screen.login_screen(ADMIN_EMAIL).status == 302
    buyer_api, admin_api = Http(live_server.url), Http(live_server.url)
    buyer_api.login_api(BUYER_A)
    admin_api.login_api(ADMIN_EMAIL)
    return {"anon": (anon, anon), "buyer": (buyer_screen, buyer_api), "admin": (admin_screen, admin_api)}


# trace: NFR-SC-04, FR-011, FR-021, FR-030, FR-040, FR-041
def test_dast_injection_probes_on_all_inputs(live_world, live_server):
    """NFR-SC-04 (dynamic): SQL and OS command payloads (error-based and time-based) in every query parameter, JSON
    field and screen form field never produce a server error, a database error signature, a time delay or a data
    change."""
    scanner = Scanner(live_server.url)
    order, item = _prepare(live_server, live_world)
    sessions = _sessions(live_server)
    buyer_api, admin_api = sessions["buyer"][1], sessions["admin"][1]
    before = _state()
    baselines = {}
    for payload in ["benign"] + SQLI + OSCMD:
        probes = [
            (sessions["anon"][1], "GET", "/api/products?" + _q(category_id=payload, keyword=payload, sort=payload,
                                                               page=payload), None),
            (sessions["anon"][1], "POST", "/api/auth/login", {"email": payload, "password": payload}),
            (sessions["anon"][1], "POST", "/api/auth/register", {"email": payload, "password": payload,
                                                                 "password_confirmation": payload, "name": payload}),
            (buyer_api, "POST", "/api/cart/items", {"stock_unit_id": payload, "quantity": payload}),
            (buyer_api, "PATCH", f"/api/cart/items/{item}", {"quantity": payload}),
            (buyer_api, "POST", "/api/cart/coupon", {"coupon_code": payload}),
            (buyer_api, "POST", "/api/orders", {key: payload for key in SHIPPING}),
            (buyer_api, "POST", f"/api/orders/{order['order_id']}/payment", {"mock_instruction": payload}),
            (buyer_api, "GET", "/api/orders?" + _q(page=payload), None),
            (admin_api, "GET", "/api/admin/stock-units?" + _q(sku=payload, product_name=payload, supplier_id=payload,
                                                              low_stock_only=payload), None),
            (admin_api, "GET", "/api/admin/orders?" + _q(order_number=payload, status=payload, ordered_from=payload,
                                                         ordered_to=payload, buyer_email=payload), None),
            (admin_api, "POST", f"/api/admin/orders/{order['order_id']}/ship", {"tracking_number": payload}),
        ]
        for index, (client, method, path, body) in enumerate(probes):
            started = time.monotonic()
            result = client.request(method, path, json_body=body) if body is not None else client.request(method, path)
            elapsed = time.monotonic() - started
            if payload == "benign":  # time-based detection compares with the same request carrying a plain value
                baselines[index] = elapsed
                continue
            _judge_injection(scanner, f"{method} {path}", result, elapsed, payload, baselines.get(index, 0.0))
        if payload == "benign":
            continue
        started = time.monotonic()
        screen = sessions["anon"][0].get("/?" + _q(keyword=payload, category=payload, sort=payload))
        _judge_injection(scanner, "GET /", screen, time.monotonic() - started, payload)
        form = sessions["anon"][0].login_screen(payload, payload)
        _judge_injection(scanner, "POST /login/", form, 0, payload)
    assert _state() == before
    assert scanner.high() == [], scanner.findings


# trace: NFR-SC-04
def _judge_injection(scanner, location, result, elapsed, payload="", baseline=0.0):
    scanner.check_response(location, result, reflected=payload)
    # The CSRF token is a fresh random 64-character alphanumeric value in every rendered form; it is not an error
    # message, so its value is blanked before the (case-insensitive) signature search (e.g. a random "sQl" inside it).
    text = CSRF_TOKEN_VALUE.sub(r"\1\2", result.text)
    lowered = without_reflection(text, payload).lower()
    matched = [signature for signature in DB_ERRORS if signature.lower() in lowered]
    if matched:
        scanner.add("HIGH", "A03-sql-error", location, f"database error signature {matched}")
    if elapsed - baseline >= 2.5:
        scanner.add("HIGH", "A03-time-based", location, f"{elapsed:.1f}s (baseline {baseline:.1f}s)")


# trace: NFR-SC-29
def _q(**params):
    from urllib.parse import urlencode

    return urlencode(params)


# trace: NFR-SC-05, FR-001, FR-030, SCR-003, SCR-010, SCR-103
def test_dast_script_injection_and_cross_site_requests(live_world, live_server):
    """NFR-SC-05 (dynamic): a script payload reflected through query parameters and form re-display, and stored in
    a name and shipping items, never appears unescaped on any screen; every screen form carries a CSRF token; a
    cross-site form post (no token, foreign Origin) is refused for every update screen and changes nothing."""
    scanner = Scanner(live_server.url)
    anon = Http(live_server.url)
    for path in ("/?" + _q(keyword=XSS), "/?" + _q(category=XSS, sort=XSS), "/products/" + quote(XSS, safe="") + "/"):
        if XSS in anon.get(path).text:
            scanner.add("HIGH", "A03-xss-reflected", path, "payload reflected")
    reflected = anon.csrf_post("/signup/", "/signup/", {"email": XSS, "password": "x", "password_confirmation": "y",
                                                        "name": XSS})
    if XSS in reflected.text:
        scanner.add("HIGH", "A03-xss-reflected", "/signup/", "payload reflected")
    api = Http(live_server.url)
    api.post("/api/auth/register", json_body={"email": "dast@example.com", "password": "Dast2027pw",
                                              "password_confirmation": "Dast2027pw", "name": XSS})
    api.login_api("dast@example.com", "Dast2027pw")
    api.post("/api/cart/items", json_body={"stock_unit_id": live_world.units["PAN-IT-24"].pk, "quantity": 1})
    order = api.post("/api/orders", json_body={**SHIPPING, "recipient_name": XSS, "address2": XSS}).json()
    owner, admin = Http(live_server.url), Http(live_server.url)
    owner.login_screen("dast@example.com", "Dast2027pw")
    admin.login_screen(ADMIN_EMAIL)
    for client, path in ((owner, "/"), (owner, "/orders/"), (owner, f"/orders/{order['order_id']}/"),
                         (owner, f"/orders/{order['order_id']}/payment/"), (admin, "/backoffice/orders/"),
                         (admin, f"/backoffice/orders/{order['order_id']}/")):
        page = client.get(path)
        if XSS in page.text:
            scanner.add("HIGH", "A03-xss-stored", path, "payload stored and rendered")
        if "<form method=\"post\"" in page.text and "csrfmiddlewaretoken" not in page.text:
            scanner.add("HIGH", "A01-csrf-token", path, "post form without token")
    before = _state()
    updates = ["/cart/coupon/remove/", f"/orders/{order['order_id']}/cancel/", f"/orders/{order['order_id']}/payment/",
               f"/products/{live_world.products['P-MUG'].pk}/add-to-cart/", "/checkout/"]
    for path in updates:
        forged = owner.post(path, data={"mock_instruction": "approve", "quantity": "1",
                                        "stock_unit_id": str(live_world.units["MUG-IT-BL"].pk), **SHIPPING},
                            headers={"Origin": "https://evil.example", "Referer": "https://evil.example/"})
        if forged.status != 403:
            scanner.add("HIGH", "A01-csrf", path, f"cross-site post status {forged.status}")
    for path in (f"/backoffice/orders/{order['order_id']}/ship/", f"/backoffice/orders/{order['order_id']}/cancel/"):
        if admin.post(path, data={}, headers={"Origin": "https://evil.example"}).status != 403:
            scanner.add("HIGH", "A01-csrf", path, "cross-site admin post accepted")
    assert _state() == before
    assert scanner.high() == [], scanner.findings


# trace: NFR-SC-10, SCR-901
def test_dast_error_responses_disclose_nothing(live_world, live_server):
    """NFR-SC-10 (dynamic): unknown paths, undefined / unusual methods, malformed bodies, wrong content types,
    oversized identifiers and a forged Host header return only user-facing error content - no stack trace, SQL,
    file path, library name or version - for API and screens."""
    scanner = Scanner(live_server.url)
    sessions = _sessions(live_server)
    buyer_api = sessions["buyer"][1]
    probes = [
        (sessions["anon"][1], "GET", "/api/does-not-exist", {}), (sessions["anon"][0], "GET", "/no-such-page/", {}),
        (sessions["anon"][1], "TRACE", "/api/products", {}), (sessions["anon"][1], "OPTIONS", "/api/products", {}),
        (buyer_api, "PUT", "/api/cart", {}), (buyer_api, "DELETE", "/api/orders", {}),
        (sessions["anon"][1], "GET", "/api/products/" + "9" * 30, {}),
        (sessions["anon"][1], "GET", "/api/products?page=" + "9" * 30, {}),
        (sessions["anon"][1], "GET", "/api/products", {"Host": "evil.example"}),
        (sessions["anon"][0], "GET", "/", {"Host": "evil.example"}),
        (sessions["anon"][1], "GET", "/api/products", {"Accept": "application/xml"}),
    ]
    for client, method, path, headers in probes:
        result = client.request(method, path, headers=headers)
        scanner.check_response(f"{method} {path}", result)
        if result.status >= 500:
            scanner.add("HIGH", "A05-error", path, "5xx")
        if "Django" in result.text or "Python" in result.text:
            scanner.add("HIGH", "A05-disclosure", path, "framework name")
    malformed = ((b"{broken", "application/json"), (b"a=b", "text/plain"), (b"\xff\xfe", "application/json"))
    for raw, content_type in malformed:
        result = buyer_api.request("POST", "/api/cart/items", raw_body=raw, headers={"Content-Type": content_type})
        scanner.check_response("POST /api/cart/items raw", result)
        if result.status != 400:
            scanner.add("MEDIUM", "A05-error", "/api/cart/items", f"malformed body -> {result.status}")
    assert scanner.high() == [], scanner.findings


# trace: NFR-SC-19, FR-002, FR-003
def test_dast_session_cookie_fixation_and_replay(live_world, live_server):
    """NFR-SC-19 (dynamic): the screen session cookie is HttpOnly and SameSite; the identifier used before login is
    replaced at login and is not accepted as logged in afterwards; after logout the old identifier is not
    accepted either."""
    client = Http(live_server.url)
    client.get("/login/")
    page = client.get("/login/")
    token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.text).group(1)
    response = client.post("/login/", data={"email": BUYER_A, "password": PASSWORD, "csrfmiddlewaretoken": token},
                           headers={"Referer": client.base + "/login/"})
    assert response.status == 302
    set_cookie = response.headers.get_all("Set-Cookie") or []
    session_cookie = next(value for value in set_cookie if value.startswith("sessionid="))
    assert "HttpOnly" in session_cookie and "SameSite=Lax" in session_cookie
    session = client.cookie("sessionid").value
    fixed = Http(live_server.url)
    fixed.jar.set_cookie(_cookie("sessionid", "attackerchosenvalue0000000000000"))
    fixed.login_screen(BUYER_A)
    assert fixed.cookie("sessionid").value != "attackerchosenvalue0000000000000"
    assert client.get("/cart/").status == 200
    replay = Http(live_server.url)
    replay.jar.set_cookie(_cookie("sessionid", session))
    assert replay.get("/cart/").status == 200
    page = client.get("/cart/")
    token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.text).group(1)
    client.post("/logout/", data={"csrfmiddlewaretoken": token}, headers={"Referer": client.base + "/cart/"})
    after = Http(live_server.url)
    after.jar.set_cookie(_cookie("sessionid", session))
    result = after.get("/cart/")
    assert result.status == 302 and result.headers["Location"] == "/login/"


# trace: NFR-SC-19
def _cookie(name, value):
    from http.cookiejar import Cookie

    return Cookie(0, name, value, None, False, "127.0.0.1", False, False, "/", True, False, None, False,
                  None, None, {})


# trace: NFR-SC-21, NFR-SC-03, FR-022, FR-033, FR-040
def test_dast_vul_battery_over_http(live_world, live_server):
    """NFR-SC-21 (dynamic): VUL-01 forced browsing / IDOR by direct HTTP for all roles, VUL-02 brute force does not
    reveal which item is wrong, VUL-06 GET on update URLs and method-override headers change nothing, VUL-08/13
    security headers present and no debug output, VUL-12 the login return path cannot leave the site."""
    scanner = Scanner(live_server.url)
    order, item = _prepare(live_server, live_world)
    sessions = _sessions(live_server)
    other = Http(live_server.url)
    other.login_api(BUYER_B)
    other_screen = Http(live_server.url)
    other_screen.login_screen(BUYER_B)
    before = _state()
    for method, path in (("GET", f"/api/orders/{order['order_id']}"), ("PATCH", f"/api/cart/items/{item}"),
                         ("POST", f"/api/orders/{order['order_id']}/cancel")):
        result = other.request(method, path, json_body={"quantity": 1})
        if result.status != 404:
            scanner.add("HIGH", "A01-idor", path, f"other buyer -> {result.status}")
    if other_screen.get(f"/orders/{order['order_id']}/").status != 404:
        scanner.add("HIGH", "A01-idor", "/orders/", "other buyer screen")
    for path in ("/backoffice/orders/", f"/backoffice/orders/{order['order_id']}/"):
        if other_screen.get(path).status != 403:
            scanner.add("HIGH", "A01-forced-browsing", path, "buyer reached admin screen")
    for path in (f"/orders/{order['order_id']}/cancel/", "/cart/coupon/remove/",
                 f"/backoffice/orders/{order['order_id']}/cancel/"):
        sessions["buyer"][0].get(path)
        sessions["admin"][0].get(path)
    result = sessions["buyer"][1].request("POST", f"/api/orders/{order['order_id']}",
                                          headers={"X-HTTP-Method-Override": "DELETE"})
    if result.status < 400:
        scanner.add("HIGH", "A01-method-override", "/api/orders/", "override accepted")
    wrong_mail = Http(live_server.url).post("/api/auth/login", json_body={"email": "x" + BUYER_A, "password": PASSWORD})
    wrong_pass = Http(live_server.url).post("/api/auth/login", json_body={"email": BUYER_A, "password": "Bad2027xx"})
    if wrong_mail.text != wrong_pass.text:
        scanner.add("MEDIUM", "A07-enumeration", "/api/auth/login", "responses differ")
    redirect = Http(live_server.url)
    redirect.get("/login/?next=https://evil.example/")
    landed = redirect.login_screen(BUYER_A)
    if "evil.example" in landed.headers.get("Location", ""):
        scanner.add("HIGH", "A01-open-redirect", "/login/", landed.headers["Location"])
    for path in ("/", "/login/", "/cart/"):
        scanner.check_response(path, sessions["buyer"][0].get(path), html=True)
    assert _state() == before
    assert scanner.high() == [] and [f for f in scanner.findings if f.severity == "MEDIUM"] == [], scanner.findings


#trace:NFR-SC-29,SCR-001,SCR-002,SCR-003,SCR-004,SCR-005,SCR-006,SCR-007,SCR-008,SCR-009,SCR-010,SCR-101,SCR-102,SCR-103,SCR-901
def test_dast_full_scan_of_all_screens_and_apis_has_no_high_findings(live_world, live_server):
    """NFR-SC-29: a scan of all screens (SCR-001..010, SCR-101..103, SCR-901) and the APIs for visitor, buyer and
    administrator with passive checks (status, disclosure, headers, external resources, cookies) and active
    probes (script reflection, quote injection) reports 0 findings of severity high or above."""
    scanner = Scanner(live_server.url)
    order, item = _prepare(live_server, live_world)
    sessions = _sessions(live_server)
    screens, apis = _targets(live_world, order["order_id"], item)
    visited = 0
    for role, paths in screens.items():
        screen_client = sessions[role][0]
        for path in paths:
            result = screen_client.get(path)
            visited += 1
            scanner.check_response(path, result, html=result.headers.get("Content-Type", "").startswith("text/html"))
            for probe in (XSS, "'\""):
                joined = path + ("&" if "?" in path else "?") + _q(keyword=probe, page=probe)
                probed = screen_client.get(joined)
                scanner.check_response(joined, probed)
                if XSS in probed.text:
                    scanner.add("HIGH", "A03-xss-reflected", path, "payload reflected")
    for role, endpoints in apis.items():
        api_client = sessions[role][1]
        for method, path in endpoints:
            result = api_client.request(method, path)
            visited += 1
            scanner.check_response(path, result)
            if not result.headers.get("Content-Type", "").startswith("application/json"):
                scanner.add("MEDIUM", "A05-content-type", path, result.headers.get("Content-Type"))
            probed = api_client.request(method, path + "?" + _q(page="'", keyword=XSS))
            scanner.check_response(path + " probe", probed)
    login = Http(live_server.url)
    page = login.get("/login/")
    response = login.login_screen(BUYER_A)
    cookies = response.headers.get_all("Set-Cookie") or []
    if not any(c.startswith("sessionid=") and "HttpOnly" in c for c in cookies):
        scanner.add("HIGH", "A07-cookie", "/login/", "session cookie not HttpOnly")
    assert page.status == 200 and visited == 15 + 10
    assert scanner.high() == [], scanner.findings


# trace: NFR-LG-07, NFR-SC-21, FR-002, FR-021
def test_dast_owasp_top_10_dynamic_checks(live_world, live_server):
    """NFR-LG-07 (dynamic): one dynamic probe per OWASP Top 10 (2021) category over HTTP - A01 forced browsing, A02 no
    credentials in URLs / cookies, A03 injection, A04 business-rule bypass by direct request, A05 headers, A06/A08
    no external resources, A07 session cookie flags, A09 failed login audited without the credential, A10 no
    server-side fetch of supplied URLs - all without findings of severity high."""
    scanner = Scanner(live_server.url)
    sessions = _sessions(live_server)
    buyer_screen, buyer_api = sessions["buyer"]
    if buyer_screen.get("/backoffice/orders/").status != 403:
        scanner.add("HIGH", "A01", "/backoffice/orders/", "forced browsing")
    if any(BUYER_A in str(c.value) or PASSWORD in str(c.value) for c in buyer_screen.jar):
        scanner.add("HIGH", "A02", "cookies", "credential in cookie")
    result = Http(live_server.url).get("/api/products?" + _q(keyword="' OR 1=1--"))
    if result.status != 200 or result.json()["total_count"] != 0:
        scanner.add("HIGH", "A03", "/api/products", "injection changed the result")
    over = buyer_api.post("/api/cart/items", json_body={"stock_unit_id": live_world.units["PLATE-IT-24"].pk,
                                                        "quantity": 6})
    if over.status != 409:
        scanner.add("HIGH", "A04", "/api/cart/items", f"stock rule bypass -> {over.status}")
    home = buyer_screen.get("/")
    scanner.check_response("/", home, html=True)
    if home.headers.get("Referrer-Policy") is None:
        scanner.add("LOW", "A05", "/", "Referrer-Policy missing")
    from accounts.models import AuditLog

    before = AuditLog.objects.filter(event_type="login_failure").count()
    Http(live_server.url).post("/api/auth/login", json_body={"email": BUYER_A, "password": "Guess2027xx"})
    failures = list(AuditLog.objects.filter(event_type="login_failure").values_list("detail", "request_id"))
    if len(failures) != before + 1 or any("Guess2027xx" in str(row) for row in failures):
        scanner.add("HIGH", "A09", "audit", "failed login not audited / credential stored")
    fetched = buyer_api.post("/api/orders/0/payment", json_body={"mock_instruction": "approve",
                                                                 "callback": "http://127.0.0.1:1/"})
    if fetched.status not in (400, 404):
        scanner.add("HIGH", "A10", "/api/orders/0/payment", f"status {fetched.status}")
    assert scanner.high() == [], scanner.findings
