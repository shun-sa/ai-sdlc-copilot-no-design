# trace: NFR-OM-11, NFR-OM-01, NFR-OM-18, NFR-SC-06, NFR-SC-10
# trace: NFR-SC-21, NFR-EN-05, NFR-SC-08, FR-002, FR-003, FR-010
# trace: FR-021, FR-030, FR-041, NFR-SC-09, NFR-US-05
"""Behaviour common to every request.

* LOG-01 (6.3, NFR-OM-11): the application log is written at the start
  and at the end of every process with the date and time (Japan time,
  NFR-OM-01), the level, the request identifier (NFR-OM-18), the user
  when logged in and the process name and result; error answers
  (business, input, authentication, permission, not found) report the
  kind of error.  No password, login state value, e-mail address, name,
  address or phone number is written (NFR-SC-06).
* Content-Security-Policy (NFR-SC-21 / 8.2 VUL-05, VUL-08, VUL-10):
  every response allows resources from this site only, so the screens
  cannot load scripts from an external CDN (NFR-EN-05); the screens
  therefore carry no inline script, style or event attribute and no
  external URL.
* The check order of CMN-14 (authentication first) holds for login
  states that are no longer valid (CMN-02, CMN-09), while features
  that need no login keep working (ACT-001).
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta

import pytest
from django.db import DatabaseError

from cart import services as cart_services
from catalog import services as catalog_services
from core.logging import JsonLinesFormatter
from tests.unit.conftest import PASSWORD, SHIPPING

PROCESS_EVENTS = ("process_start", "process_end")
JST_OFFSET = timedelta(hours=9)


# trace: NFR-OM-11, NFR-OM-18, NFR-SC-06
class _WrittenLines(logging.Handler):
    """The lines the production JSON Lines formatter writes, taken while
    the request is processed (so the request identifier is present).
    """

    def __init__(self):
        super().__init__(logging.DEBUG)
        self.setFormatter(JsonLinesFormatter())
        self.lines: list[str] = []

    def emit(self, record):
        self.lines.append(self.format(record))

    def entries(self, request_id: str) -> list[dict]:
        parsed = [json.loads(line) for line in self.lines]
        return [entry for entry in parsed if entry.get("request_id") == request_id]

    def process(self, request_id: str) -> tuple[dict, dict]:
        """The single start and end entry of one request, in order."""
        entries = self.entries(request_id)
        events = [e for e in entries if e.get("event") in PROCESS_EVENTS]
        assert [e["event"] for e in events] == list(PROCESS_EVENTS), entries
        assert entries[0] is events[0], "the start entry is the first one"
        return events[0], events[1]


# trace: NFR-OM-11, NFR-OM-18, NFR-SC-06
@pytest.fixture
def written():
    handler = _WrittenLines()
    logger = logging.getLogger("minicommerce")
    previous = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG)
    yield handler
    logger.removeHandler(handler)
    logger.setLevel(previous)


# trace: NFR-OM-11, NFR-OM-01, NFR-OM-18
def _assert_entry_basics(entry: dict, request_id: str) -> None:
    """LOG-01 contents shared by every entry (NFR-OM-01)."""
    stamp = datetime.fromisoformat(entry["timestamp"])
    assert stamp.utcoffset() == JST_OFFSET
    assert entry["level"] in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
    assert entry["request_id"] == request_id
    assert isinstance(entry["process"], str) and entry["process"]


# trace: NFR-OM-11
def _error(response) -> dict:
    return response.json()["error"]


# trace: NFR-OM-11, NFR-OM-01, NFR-OM-18, FR-002, FR-010, FR-021, FR-030
@pytest.mark.django_db
class TestProcessLog:
    def test_reference_process_by_a_visitor_logs_start_and_end(self, written, api):
        response = api.get("/api/categories", HTTP_X_REQUEST_ID="rid-ref")
        assert response.status_code == 200
        start, end = written.process("rid-ref")
        for entry in (start, end):
            _assert_entry_basics(entry, "rid-ref")
            assert entry["user_id"] is None
        assert start["process"] == end["process"]
        assert end["result"] == "success"
        assert "error_kind" not in end

    def test_update_process_of_a_logged_in_buyer_carries_the_user(
        self, written, login_api, buyer, catalog
    ):
        sku = catalog.sku(stock=5)
        response = login_api(buyer).post(
            "/api/cart/items",
            {"sku_id": sku.pk, "quantity": 1},
            format="json",
            HTTP_X_REQUEST_ID="rid-upd",
        )
        assert response.status_code == 200
        start, end = written.process("rid-upd")
        for entry in (start, end):
            _assert_entry_basics(entry, "rid-upd")
            assert entry["user_id"] == buyer.pk
        assert start["process"] == end["process"]
        assert end["result"] == "success"

    def test_each_kind_of_error_answer_ends_the_process_with_its_kind(
        self, written, api, login_api, buyer, admin_user
    ):
        buyer_api, admin_api = login_api(buyer), login_api(admin_user)
        bad_item = {"sku_id": "x", "quantity": 1}
        cases = {
            "input": (
                lambda rid: buyer_api.post(
                    "/api/cart/items", bad_item, format="json", HTTP_X_REQUEST_ID=rid
                ),
                400,
                "VALIDATION_ERROR",
                buyer.pk,
            ),
            "authentication": (
                lambda rid: api.get("/api/cart", HTTP_X_REQUEST_ID=rid),
                401,
                "AUTHENTICATION_REQUIRED",
                None,
            ),
            "permission": (
                lambda rid: admin_api.get("/api/cart", HTTP_X_REQUEST_ID=rid),
                403,
                "PERMISSION_DENIED",
                admin_user.pk,
            ),
            "not_found": (
                lambda rid: api.get("/api/products/999999", HTTP_X_REQUEST_ID=rid),
                404,
                "PRODUCT_NOT_FOUND",
                None,
            ),
            "business": (
                lambda rid: buyer_api.post(
                    "/api/orders", SHIPPING, format="json", HTTP_X_REQUEST_ID=rid
                ),
                409,
                "CART_EMPTY",
                buyer.pk,
            ),
        }
        kinds = {}
        for name, (send, status, code, user_id) in cases.items():
            rid = f"rid-{name}"
            response = send(rid)
            assert (response.status_code, _error(response)["code"]) == (status, code), name
            start, end = written.process(rid)
            for entry in (start, end):
                _assert_entry_basics(entry, rid)
                assert entry["user_id"] == user_id, name
            assert end["result"] != "success", name
            assert end["error_code"] == code, name
            kinds[name] = end["error_kind"]
        assert all(kinds.values())
        assert len(set(kinds.values())) == len(cases), kinds

    def test_login_failure_ends_the_process_as_a_failure(self, written, api, buyer):
        response = api.post(
            "/api/auth/login",
            {"email": buyer.email, "password": "Wrong1234"},
            format="json",
            HTTP_X_REQUEST_ID="rid-ng",
        )
        assert response.status_code == 401
        start, end = written.process("rid-ng")
        assert start["user_id"] is None and end["user_id"] is None
        assert end["result"] != "success"
        assert end["error_code"] == _error(response)["code"] == "INVALID_CREDENTIALS"

    def test_screen_processes_report_the_same_kinds_as_the_web_api(
        self, written, api, client, web_login, buyer
    ):
        page = web_login(buyer).get("/orders", HTTP_X_REQUEST_ID="rid-s-ok")
        assert page.status_code == 200
        start, end = written.process("rid-s-ok")
        for entry in (start, end):
            _assert_entry_basics(entry, "rid-s-ok")
            assert entry["user_id"] == buyer.pk
        assert end["result"] == "success"

        redirect = client.get("/cart", HTTP_X_REQUEST_ID="rid-s-auth")
        assert redirect.status_code == 302 and redirect.url == "/login?next=%2Fcart"
        missing = client.get("/products/999999", HTTP_X_REQUEST_ID="rid-s-404")
        assert missing.status_code == 404
        api.get("/api/cart", HTTP_X_REQUEST_ID="rid-a-auth")
        api.get("/api/products/999999", HTTP_X_REQUEST_ID="rid-a-404")
        for screen_rid, api_rid in (("rid-s-auth", "rid-a-auth"), ("rid-s-404", "rid-a-404")):
            start, end = written.process(screen_rid)
            _assert_entry_basics(end, screen_rid)
            assert start["user_id"] is None and end["user_id"] is None
            assert end["result"] != "success"
            assert end["error_kind"] == written.process(api_rid)[1]["error_kind"]

    def test_system_error_still_ends_the_process(self, written, api, monkeypatch):
        def broken():
            raise RuntimeError("SELECT secret FROM mc_user")

        monkeypatch.setattr(catalog_services, "category_tree", broken)
        response = api.get("/api/categories", HTTP_X_REQUEST_ID="rid-500")
        assert response.status_code == 500
        start, end = written.process("rid-500")
        _assert_entry_basics(end, "rid-500")
        assert end["result"] != "success"
        assert end["error_code"] == _error(response)["code"] == "INTERNAL_ERROR"
        assert "SELECT" not in "\n".join(written.lines)


# trace: NFR-OM-11, NFR-SC-10, NFR-SC-08
@pytest.mark.django_db
class TestStorageFailureWhileIdentifyingTheCaller:
    def test_answered_as_system_error_with_start_and_end_entries(self, written, api, monkeypatch):
        def unavailable(value):
            raise DatabaseError("could not connect to server 10.0.0.5")

        monkeypatch.setattr("api.authentication.resolve_token", unavailable)
        api.credentials(HTTP_AUTHORIZATION="Bearer value-of-the-login-state")
        response = api.get("/api/cart", HTTP_X_REQUEST_ID="rid-db")
        assert response.status_code == 500
        assert _error(response)["code"] == "INTERNAL_ERROR"
        text = response.content.decode()
        for leaked in ("10.0.0.5", "DatabaseError", "Traceback"):
            assert leaked not in text
        start, end = written.process("rid-db")
        assert start["user_id"] is None
        assert end["result"] != "success" and end["error_code"] == "INTERNAL_ERROR"
        system = [
            e for e in written.entries("rid-db") if e.get("exception_type") == "DatabaseError"
        ]
        assert system, "LOG-02 records the exception type"
        lines = "\n".join(written.lines)
        assert "10.0.0.5" not in lines and "value-of-the-login-state" not in lines


# trace: NFR-SC-06, NFR-OM-11, FR-002, FR-003, FR-030, FR-041
@pytest.mark.django_db
class TestNoConfidentialValuesInProcessLog:
    def test_values_of_logins_orders_and_searches_are_never_written(
        self, written, api, client, login_api, make_user, admin_user
    ):
        email, password, name = "taro.secret@example.com", "Secr3tPass", "秘密 太郎"
        make_user(email=email, password=password, name=name)
        login = api.post("/api/auth/login", {"email": email, "password": password}, format="json")
        token = login.json()["token"]
        api.post("/api/auth/login", {"email": email, "password": "Wrong9876"}, format="json")
        api.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        assert api.get("/api/auth/me").status_code == 200
        assert api.post("/api/orders", SHIPPING, format="json").status_code == 409
        admin = login_api(admin_user)
        assert admin.get("/api/admin/orders", {"buyer_email": email}).status_code == 200
        assert api.post("/api/auth/logout").status_code == 204
        assert client.post("/login", {"email": email, "password": password}).status_code == 302
        session_value = client.cookies["sessionid"].value
        assert client.get("/orders").status_code == 200

        parsed = [json.loads(line) for line in written.lines]
        starts = [e for e in parsed if e.get("event") == "process_start"]
        ends = [e for e in parsed if e.get("event") == "process_end"]
        # 7 Web API requests (incl. the administrator login), 2 screens
        assert len(starts) == len(ends) == 9
        lines = "\n".join(written.lines)
        for value in (
            email,
            password,
            "Wrong9876",
            name,
            token,
            session_value,
            admin_user.email,
            PASSWORD,
            SHIPPING["recipient_name"],
            SHIPPING["postal_code"],
            SHIPPING["address1"],
            SHIPPING["phone"],
        ):
            assert value not in lines


# trace: NFR-OM-11, NFR-SC-06, NFR-SC-09, NFR-US-05
@pytest.mark.django_db
class TestSessionExtensionProcessLog:
    """LOG-01 for 「ログインを延長する」 (POST /session/extend)."""

    def test_extension_logs_start_and_end_without_confidential_values(
        self, written, client, make_user, frozen
    ):
        email, password, name = "ext.secret@example.com", "Ext3ndPass", "延長 花子"
        user = make_user(email=email, password=password, name=name)
        client.post("/login", {"email": email, "password": password})
        session_value = client.cookies["sessionid"].value
        response = client.post(
            "/session/extend", HTTP_X_REQUEST_ID="rid-ext", HTTP_X_MC_SESSION_EXTEND="1"
        )
        assert response.status_code == 204
        start, end = written.process("rid-ext")
        for entry in (start, end):
            _assert_entry_basics(entry, "rid-ext")
            assert entry["process"] == "web:session-extend"
            assert entry["user_id"] == user.pk
        assert end["result"] == "success" and "error_kind" not in end

        frozen.advance(minutes=30)
        expired = client.post(
            "/session/extend", HTTP_X_REQUEST_ID="rid-ext-end", HTTP_X_MC_SESSION_EXTEND="1"
        )
        assert expired.status_code == 401
        client.get("/cart", HTTP_X_REQUEST_ID="rid-s-auth")
        start, end = written.process("rid-ext-end")
        assert start["process"] == end["process"] == "web:session-extend"
        assert end["result"] != "success"
        assert end["error_kind"] == written.process("rid-s-auth")[1]["error_kind"]
        lines = "\n".join(written.lines)
        for value in (email, password, name, session_value):
            assert value not in lines


# trace: NFR-SC-21, NFR-EN-05
def _directives(header: str) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for part in header.split(";"):
        tokens = part.split()
        if tokens:
            result[tokens[0].lower()] = tokens[1:]
    return result


# trace: NFR-SC-21, NFR-EN-05
@pytest.mark.django_db
class TestContentSecurityPolicy:
    @pytest.mark.parametrize(
        "path, status",
        [
            ("/", 200),
            ("/login", 200),
            ("/cart", 302),
            ("/no-such-screen", 404),
            ("/api/categories", 200),
            ("/api/cart", 401),
            ("/api/no/such/resource", 404),
        ],
    )
    def test_every_response_allows_resources_from_this_site_only(self, client, path, status):
        response = client.get(path)
        assert response.status_code == status
        assert "Content-Security-Policy" in response
        directives = _directives(response["Content-Security-Policy"])
        fallback = directives.get("default-src")
        for fetch in ("script-src", "style-src", "img-src", "font-src", "connect-src"):
            sources = directives.get(fetch, fallback)
            assert sources, f"{fetch} is restricted"
            assert set(sources) <= {"'self'", "'none'"}, (fetch, sources)
        for name, sources in directives.items():
            if name.endswith("-src"):
                assert set(sources) <= {"'self'", "'none'"}, (name, sources)

    def test_screen_error_and_system_error_responses_also_carry_it(self, client, monkeypatch):
        def broken(*args, **kwargs):
            raise RuntimeError("unexpected")

        monkeypatch.setattr(catalog_services, "search_products", broken)
        response = client.get("/")
        assert response.status_code == 500
        sources = _directives(response["Content-Security-Policy"])["script-src"]
        assert set(sources) <= {"'self'", "'none'"}


_INLINE_SCRIPT = re.compile(r"<script(?![^>]*\ssrc=)[^>]*>\s*[^<\s]", re.I)
_STYLE_ELEMENT = re.compile(r"<style[\s>]", re.I)
_STYLE_ATTRIBUTE = re.compile(r"<[^>]+\sstyle\s*=", re.I)
_EVENT_ATTRIBUTE = re.compile(r"<[^>]+\son[a-z]+\s*=", re.I)
_URL_ATTRIBUTE = re.compile(r"""\s(?:src|href|action|formaction)\s*=\s*["']([^"']*)["']""", re.I)
_EXTERNAL = re.compile(r"^\s*(//|[a-z][a-z0-9+.-]*:)", re.I)


# trace: NFR-EN-05, NFR-SC-21
def _blocked_or_external(html: str) -> list[str]:
    """Parts a site-only policy would block, and external URLs."""
    found = []
    for label, pattern in (
        ("inline script", _INLINE_SCRIPT),
        ("style element", _STYLE_ELEMENT),
        ("style attribute", _STYLE_ATTRIBUTE),
        ("event attribute", _EVENT_ATTRIBUTE),
    ):
        found += [f"{label}: {m.group(0)[:60]}" for m in pattern.finditer(html)]
    for url in _URL_ATTRIBUTE.findall(html):
        if _EXTERNAL.match(url):
            found.append(f"external URL: {url}")
    return found


# trace: NFR-EN-05, NFR-SC-21
@pytest.mark.django_db
class TestScreensUseOnlySiteResources:
    def test_buyer_and_visitor_screens(self, client, web_login, buyer, catalog, place_order):
        sku = catalog.sku(catalog.product("表示確認"), stock=5)
        order = place_order(buyer, [(sku, 1)])
        cart_services.add_item(buyer, {"sku_id": sku.pk, "quantity": 1})
        visitor_paths = ["/", f"/products/{sku.product_id}", "/login", "/signup", "/no-such"]
        buyer_paths = [
            "/",
            "/cart",
            "/checkout",
            "/orders",
            f"/orders/{order['order_id']}",
            f"/orders/{order['order_id']}/payment",
        ]
        logged_in = web_login(buyer)
        checked = 0
        for who, paths in ((client, visitor_paths), (logged_in, buyer_paths)):
            for path in paths:
                response = who.get(path)
                assert response.status_code in (200, 404), path
                assert _blocked_or_external(response.content.decode()) == [], path
                checked += 1
        assert checked == len(visitor_paths) + len(buyer_paths)

    def test_admin_screens(self, web_login, admin_user, buyer, catalog, place_order):
        order = place_order(buyer, [(catalog.sku(stock=5), 1)])
        client = web_login(admin_user)
        for path in ("/admin/skus", "/admin/orders", f"/admin/orders/{order['order_id']}"):
            response = client.get(path)
            assert response.status_code == 200, path
            assert _blocked_or_external(response.content.decode()) == [], path


# trace: NFR-SC-08, FR-002, FR-003, FR-010, FR-021, FR-041
@pytest.mark.django_db
class TestCheckOrderForLoginStatesNoLongerValid:
    def test_ended_login_state_is_authentication_error_before_input_check(self, login_api, buyer):
        client = login_api(buyer)
        assert client.post("/api/auth/logout").status_code == 204
        response = client.post("/api/cart/items", {"sku_id": "x", "quantity": 0}, format="json")
        assert response.status_code == 401
        assert _error(response)["code"] == "AUTHENTICATION_REQUIRED"

    def test_expired_buyer_state_is_authentication_not_permission_error(
        self, login_api, buyer, frozen
    ):
        client = login_api(buyer)
        frozen.advance(hours=24)
        response = client.get("/api/admin/orders", {"page": "x"})
        assert response.status_code == 401
        assert _error(response)["code"] == "AUTHENTICATION_REQUIRED"

    def test_features_without_login_keep_working_and_log_no_user(
        self, written, login_api, buyer, catalog
    ):
        catalog.sku(catalog.product("公開商品"))
        client = login_api(buyer)
        assert client.post("/api/auth/logout").status_code == 204
        categories = client.get("/api/categories", HTTP_X_REQUEST_ID="rid-pub-1")
        products = client.get("/api/products", HTTP_X_REQUEST_ID="rid-pub-2")
        assert categories.status_code == 200
        assert products.status_code == 200 and products.json()["total_count"] == 1
        for rid in ("rid-pub-1", "rid-pub-2"):
            start, end = written.process(rid)
            assert start["user_id"] is None and end["user_id"] is None
            assert end["result"] == "success"

    def test_login_works_while_an_ended_login_state_is_sent(self, login_api, buyer):
        client = login_api(buyer)
        assert client.post("/api/auth/logout").status_code == 204
        response = client.post(
            "/api/auth/login", {"email": buyer.email, "password": PASSWORD}, format="json"
        )
        assert response.status_code == 200 and response.json()["token"] != client.token
