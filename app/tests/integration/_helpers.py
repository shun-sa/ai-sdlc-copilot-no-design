# trace: NFR-OM-06, FR-060, FR-002, FR-021, FR-030, FR-031, NFR-SC-29, NFR-SC-10
"""Shared helpers for the MiniCommerce integration tests (test support code, not production behaviour).

- Master data is created through the real initial data load command (FR-060) from a fictional definition file
  (NFR-SC-25), so the catalogue / cart / order flows run on data that went through the operator entry point.
- Users log in through the real Web API (FR-002) or the screen login (SCR-004); no login state is forged.
"""

import io
import json
import logging
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from http.cookiejar import CookieJar

from django.core.management import call_command
from django.test import Client
from rest_framework.test import APIClient

from core import testhooks
from core.clock import JST
from core.jsonlog import LOGGER_NAME, JsonLinesFormatter

BASE_NOW = "2027-04-01T10:00:00+09:00"
PASSWORD = "ItTest2027pw"
ADMIN_EMAIL = "it-admin@example.com"
BUYER_A = "it-buyer-a@example.com"
BUYER_B = "it-buyer-b@example.com"

SHIPPING = {
    "recipient_name": "受取 結合",
    "postal_code": "100-0001",
    "prefecture_code": "13",
    "address1": "千代田区千代田1-1",
    "address2": "結合ビル201",
    "phone_number": "03-1234-5678",
}

# Fictional definition file content (NFR-SC-25: fictional values only).
DEFINITION = {
    "users": [
        {"email": ADMIN_EMAIL, "password": PASSWORD, "name": "管理 結合", "role": "admin"},
        {"email": BUYER_A, "password": PASSWORD, "name": "購入 一子", "role": "buyer"},
        {"email": BUYER_B, "password": PASSWORD, "name": "購入 二郎", "role": "buyer"},
    ],
    "suppliers": [
        {"code": "SUP-IT-B", "name": "結合仕入B"},
        {"code": "SUP-IT-A", "name": "結合仕入A"},
    ],
    "categories": [
        {"code": "it-kitchen", "name": "キッチン", "display_order": 1},
        {"code": "it-table", "name": "食器", "parent_code": "it-kitchen", "display_order": 2},
        {"code": "it-cook", "name": "調理器具", "parent_code": "it-kitchen", "display_order": 1},
        {"code": "it-pan", "name": "フライパン", "parent_code": "it-cook", "display_order": 1},
        {"code": "it-living", "name": "リビング", "display_order": 2},
    ],
    "products": [
        {"code": "P-MUG", "name": "結合マグ", "description": "保温マグ\n容量350ml", "category_codes": ["it-table"],
         "registered_at": "2027-03-01T10:00:00+09:00"},
        {"code": "P-PLATE", "name": "結合プレート", "description": "木製プレート",
         "category_codes": ["it-table", "it-living"], "registered_at": "2027-03-02T10:00:00+09:00"},
        {"code": "P-PAN", "name": "鉄フライパン", "description": "鉄製", "category_codes": ["it-pan"],
         "registered_at": "2027-03-03T10:00:00+09:00"},
        {"code": "P-CLOTH", "name": "Cotton ふきん", "description": "綿100%", "category_codes": ["it-kitchen"],
         "registered_at": "2027-03-04T10:00:00+09:00"},
        {"code": "P-SPOON", "name": "結合スプーン", "description": "ステンレス", "category_codes": ["it-table"],
         "registered_at": "2027-03-05T10:00:00+09:00"},
        {"code": "P-TRAY", "name": "結合トレー", "description": "トレー", "category_codes": ["it-living"],
         "registered_at": "2027-03-06T10:00:00+09:00"},
        {"code": "P-HIDDEN", "name": "非公開マグ", "description": "販売準備中", "is_published": False,
         "category_codes": ["it-table"], "registered_at": "2027-03-07T10:00:00+09:00"},
        {"code": "P-NOUNIT", "name": "在庫単位なし商品", "description": "規格未登録", "category_codes": ["it-living"],
         "registered_at": "2027-03-08T10:00:00+09:00"},
    ],
    "stock_units": [
        {"sku": "MUG-IT-RD", "product_code": "P-MUG", "supplier_code": "SUP-IT-A", "spec_name": "レッド",
         "price": 1200, "stock_quantity": 0},
        {"sku": "MUG-IT-BL", "product_code": "P-MUG", "supplier_code": "SUP-IT-A", "spec_name": "ブルー",
         "price": 1000, "stock_quantity": 20},
        {"sku": "PLATE-IT-24", "product_code": "P-PLATE", "supplier_code": "SUP-IT-B", "spec_name": "24cm",
         "price": 1850, "stock_quantity": 5},
        {"sku": "PAN-IT-24", "product_code": "P-PAN", "supplier_code": "SUP-IT-A", "spec_name": "24cm",
         "price": 2500, "stock_quantity": 10},
        {"sku": "CLOTH-IT-WH", "product_code": "P-CLOTH", "supplier_code": "SUP-IT-B", "spec_name": "ホワイト",
         "price": 4999, "stock_quantity": 3},
        {"sku": "SPOON-IT-01", "product_code": "P-SPOON", "supplier_code": "SUP-IT-B", "spec_name": "標準",
         "price": 800, "stock_quantity": 50},
        {"sku": "TRAY-IT-01", "product_code": "P-TRAY", "supplier_code": "SUP-IT-A", "spec_name": "標準",
         "price": 1999, "stock_quantity": 10},
        {"sku": "HID-IT-01", "product_code": "P-HIDDEN", "supplier_code": "SUP-IT-A", "spec_name": "標準",
         "price": 800, "stock_quantity": 30},
    ],
    "coupons": [
        {"code": "FIX1000", "name": "1,000円引き", "discount_type": "fixed", "discount_value": 1000,
         "min_purchase_amount": 3000, "valid_from": "2027-01-01T00:00:00+09:00",
         "valid_to": "2027-12-31T23:59:59+09:00"},
        {"code": "PCT10", "name": "10%オフ", "discount_type": "percentage", "discount_value": 10,
         "min_purchase_amount": 0, "valid_from": "2027-01-01T00:00:00+09:00",
         "valid_to": "2027-12-31T23:59:59+09:00"},
        {"code": "PCT15", "name": "15%オフ", "discount_type": "percentage", "discount_value": 15,
         "min_purchase_amount": 0, "valid_from": "2027-01-01T00:00:00+09:00",
         "valid_to": "2027-12-31T23:59:59+09:00"},
        {"code": "FIXZERO", "name": "1,000円引き（条件なし）", "discount_type": "fixed", "discount_value": 1000,
         "min_purchase_amount": 0, "valid_from": "2027-01-01T00:00:00+09:00",
         "valid_to": "2027-12-31T23:59:59+09:00"},
        {"code": "FUTURE-500", "name": "近日開始", "discount_type": "fixed", "discount_value": 500,
         "min_purchase_amount": 0, "valid_from": "2027-04-01T10:00:01+09:00",
         "valid_to": "2027-12-31T23:59:59+09:00"},
        {"code": "ENDING-500", "name": "4月末まで", "discount_type": "fixed", "discount_value": 500,
         "min_purchase_amount": 0, "valid_from": "2027-01-01T00:00:00+09:00",
         "valid_to": "2027-04-30T23:59:59+09:00"},
    ],
}

# Requirement-defined texts (ui_report_requirements.md).
NOTICE_UI44 = "稼働確認用：決済・出荷は模擬です。実際の支払・商品発送は行いません。"
LOGIN_REQUIRED_UI16 = "ログインが必要です。ログインしていないか、30分間操作がなかったためログインが切れています。"
SCR901_NOT_FOUND = "お探しのページ・データが見つかりません"
SCR901_FORBIDDEN = "この画面・操作を利用する権限がありません"
SCR901_SYSTEM = "システムエラーが発生しました"

# NFR-SC-10: internal information that must never appear in responses.
INTERNAL_MARKERS = (
    "Traceback", "File \"", "site-packages", "django.db", "psycopg", "SELECT ", "INSERT INTO", "UPDATE ",
    "DELETE FROM", "/app/", "C:\\", "Exception Value", "DEBUG = True", "Django Version", "Python Version",
    "OperationalError", "IntegrityError", "ProgrammingError",
)


# trace: NFR-OM-06
def set_clock(value: str):
    testhooks.set_state(fixed_now=value)
    return datetime.fromisoformat(value).astimezone(JST)


# trace: FR-060
class World:
    """Look-ups of the data registered by the initial data load (by business key)."""

    def __init__(self, output: str):
        from accounts.models import User
        from cart.models import Coupon
        from catalog.models import Category, Product, StockUnit, Supplier

        self.output = output
        self.users = {u.email: u for u in User.objects.all()}
        self.units = {u.sku: u for u in StockUnit.objects.all()}
        self.products = {p.code: p for p in Product.objects.all()}
        self.categories = {c.code: c for c in Category.objects.all()}
        self.suppliers = {s.code: s for s in Supplier.objects.all()}
        self.coupons = {c.code: c for c in Coupon.objects.all()}

    def unit(self, sku):
        from catalog.models import StockUnit

        return StockUnit.objects.get(pk=self.units[sku].pk)

    def stock(self, sku) -> int:
        return self.unit(sku).stock_quantity


# trace: FR-060
def load_definition(tmp_path, definition=None, reset=False, name="it-definition.json"):
    """Run ``load_initial_data <file> [--reset]`` (FR-060) and return the operator output."""
    path = tmp_path / name
    path.write_text(json.dumps(definition or DEFINITION, ensure_ascii=False), encoding="utf-8")
    out, err = io.StringIO(), io.StringIO()
    args = [str(path)] + (["--reset"] if reset else [])
    call_command("load_initial_data", *args, stdout=out, stderr=err)
    return out.getvalue() + err.getvalue()


# trace: FR-002
def api_login(email: str, password: str = PASSWORD) -> APIClient:
    """Log in through POST /api/auth/login and return a client that sends the issued Bearer value."""
    response = APIClient().post("/api/auth/login", {"email": email, "password": password}, format="json")
    assert response.status_code == 200, response.content
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Bearer " + response.json()["token"])
    client.token = response.json()["token"]
    return client


# trace: FR-002
def screen_login(email: str, password: str = PASSWORD, client: Client | None = None) -> Client:
    """Log in through SCR-004 (POST /login/)."""
    client = client or Client()
    response = client.post("/login/", {"email": email, "password": password})
    assert response.status_code == 302, response.content
    return client


# trace: FR-021
def add_items(client: APIClient, world: World, lines):
    response = None
    for sku, quantity in lines:
        response = client.post(
            "/api/cart/items", {"stock_unit_id": world.units[sku].pk, "quantity": quantity}, format="json"
        )
        assert response.status_code == 200, response.content
    return response.json() if response is not None else None


# trace: FR-030
def place_order(client: APIClient, world: World, lines, coupon=None, shipping=None) -> dict:
    add_items(client, world, lines)
    if coupon:
        assert client.post("/api/cart/coupon", {"coupon_code": coupon}, format="json").status_code == 200
    response = client.post("/api/orders", shipping or SHIPPING, format="json")
    assert response.status_code == 201, response.content
    return response.json()


# trace: FR-031
def pay(client: APIClient, order_id, instruction="approve"):
    return client.post(f"/api/orders/{order_id}/payment", {"mock_instruction": instruction}, format="json")


# trace: NFR-OM-06
class LogCapture:
    """Collects the JSON Lines written to the application logger (LOG-01/02/03/05/06)."""

    def __init__(self):
        self.stream = io.StringIO()
        self.handler = logging.StreamHandler(self.stream)
        self.handler.setFormatter(JsonLinesFormatter())

    def __enter__(self):
        logging.getLogger(LOGGER_NAME).addHandler(self.handler)
        return self

    def __exit__(self, *exc):
        logging.getLogger(LOGGER_NAME).removeHandler(self.handler)

    def lines(self) -> list[dict]:
        return [json.loads(line) for line in self.raw_lines()]

    def raw_lines(self) -> list[str]:
        return [line for line in self.stream.getvalue().splitlines() if line.strip()]

    def text(self) -> str:
        return self.stream.getvalue()


# trace: NFR-SC-29
class Http:
    """Black-box HTTP client used against a real server thread (live_server): cookies, CSRF and raw responses."""

    def __init__(self, base: str):
        # 127.0.0.1 instead of "localhost": on Windows the IPv6 (::1) attempt to the IPv4-only test server costs
        # about 2 seconds per connection, which distorts time-based probes.
        self.base = base.rstrip("/").replace("://localhost:", "://127.0.0.1:")
        self.jar = CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar), _NoRedirect())
        self.bearer = None

    def cookie(self, name):
        return next((c for c in self.jar if c.name == name), None)

    def request(self, method, path, data=None, json_body=None, headers=None, raw_body=None):
        headers = dict(headers or {})
        body = None
        if json_body is not None:
            body = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
            headers.setdefault("Content-Type", "application/json")
        elif data is not None:
            body = urllib.parse.urlencode(data, doseq=True).encode("utf-8")
            headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
        elif raw_body is not None:
            body = raw_body
        if self.bearer and "Authorization" not in headers:
            headers["Authorization"] = "Bearer " + self.bearer
        req = urllib.request.Request(self.base + path, data=body, method=method, headers=headers)
        try:
            response = self.opener.open(req, timeout=30)
            status, payload, header = response.status, response.read(), response.headers
        except urllib.error.HTTPError as error:
            status, payload, header = error.code, error.read(), error.headers
        return HttpResult(status, payload, header)

    def get(self, path, **kwargs):
        return self.request("GET", path, **kwargs)

    def post(self, path, **kwargs):
        return self.request("POST", path, **kwargs)

    def csrf_post(self, form_path, path, data):
        """Load the form page (sets the CSRF cookie and token) and submit it like the browser does."""
        page = self.get(form_path)
        match = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.text)
        token = match.group(1) if match else ""
        return self.post(path, data={**data, "csrfmiddlewaretoken": token}, headers={"Referer": self.base + form_path})

    def login_screen(self, email, password=PASSWORD):
        return self.csrf_post("/login/", "/login/", {"email": email, "password": password})

    def login_api(self, email, password=PASSWORD):
        result = self.post("/api/auth/login", json_body={"email": email, "password": password})
        assert result.status == 200, result.text
        self.bearer = result.json()["token"]
        return result


# trace: NFR-SC-29
class HttpResult:
    def __init__(self, status, payload: bytes, headers):
        self.status = status
        self.payload = payload
        self.headers = headers
        self.text = payload.decode("utf-8", errors="replace")

    def json(self):
        return json.loads(self.text)


# trace: NFR-SC-29
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

    def http_error_302(self, req, fp, code, msg, headers):
        return fp

    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


# trace: NFR-SC-10
def internal_markers(text: str, reflected: str = "") -> list[str]:
    """Internal-information markers in a response, ignoring the caller's own input echoed back (CMN-17 keeps
    entered values; links carry search conditions URL-encoded)."""
    return [marker for marker in INTERNAL_MARKERS if marker in without_reflection(text, reflected)]


# trace: NFR-SC-10
def without_reflection(text: str, reflected: str) -> str:
    if not reflected:
        return text
    import html

    variants = {reflected, html.escape(reflected), html.escape(reflected, quote=False),
                reflected.replace("'", "&#x27;").replace('"', "&quot;"), urllib.parse.quote_plus(reflected),
                urllib.parse.quote(reflected), urllib.parse.quote(reflected, safe=""),
                html.escape(urllib.parse.quote_plus(reflected)), json.dumps(reflected, ensure_ascii=False)[1:-1]}
    for variant in sorted(variants, key=len, reverse=True):
        if variant:
            text = text.replace(variant, "")
    return text
