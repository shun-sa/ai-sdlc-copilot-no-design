# trace: NFR-OM-06
"""Shared helpers of the integration tests (HTTP client over real
sockets, data builders, concurrency).

Expected values are written in the test modules from the requirements;
this module only drives the system.
"""

from __future__ import annotations

import gc
import http.client
import itertools
import json as jsonlib
import re
import sys
import threading
import time
from datetime import datetime, timedelta
from html import unescape
from urllib.parse import urlencode, urlsplit
from zoneinfo import ZoneInfo

JST = ZoneInfo("Asia/Tokyo")
BASE_TIME = datetime(2027, 4, 10, 10, 0, 0, tzinfo=JST)
PASSWORD = "Passw0rd1"
SHIPPING = {
    "recipient_name": "山田 太郎",
    "postal_code": "1234567",
    "prefecture_code": "13",
    "address1": "千代田区千代田1-1",
    "address2": "",
    "phone": "0312345678",
}
UI44 = "稼働確認用：決済・出荷は模擬です。実際の支払・商品発送は行いません。"


def iso(value: datetime) -> str:
    return value.astimezone(JST).isoformat()


# ------------------------------------------------------------------
# HTTP
# ----------------------------------------------------------------------
class Response:
    def __init__(
        self,
        status: int,
        headers: list[tuple[str, str]],
        body: bytes,
        started: float,
        elapsed: float,
    ):
        self.status = status
        self.header_list = headers
        self.body = body
        self.started = started
        self.elapsed = elapsed

    def header(self, name: str) -> str | None:
        for key, value in self.header_list:
            if key.lower() == name.lower():
                return value
        return None

    def headers_named(self, name: str) -> list[str]:
        return [value for key, value in self.header_list if key.lower() == name.lower()]

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")

    def json(self):
        return jsonlib.loads(self.body.decode("utf-8"))

    @property
    def location(self) -> str | None:
        value = self.header("Location")
        if value is None:
            return None
        parts = urlsplit(value)
        return parts.path + (("?" + parts.query) if parts.query else "")

    @property
    def code(self) -> str | None:
        try:
            return self.json()["error"]["code"]
        except (ValueError, KeyError, TypeError):
            return None

    def __repr__(self) -> str:
        return f"<Response {self.status} {self.text[:300]!r}>"


class Http:
    """Minimal HTTP/1.1 client: one TCP connection per request, cookie
    jar, optional Bearer token."""

    def __init__(self, base_url: str, token: str | None = None, timeout: float = 30):
        parts = urlsplit(base_url)
        # Windows resolves "localhost" to ::1 first; the live server
        # listens on IPv4 only (2 s fallback delay).
        self.host = "127.0.0.1" if parts.hostname == "localhost" else parts.hostname
        self.port = parts.port or 80
        self.base = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self.cookies: dict[str, str] = {}
        self.set_cookie_headers: list[str] = []

    def request(
        self,
        method: str,
        path: str,
        json=None,
        form=None,
        headers=None,
        query=None,
        raw_body: bytes | None = None,
        cookies: bool = True,
    ) -> Response:
        if query:
            path = path + ("&" if "?" in path else "?") + urlencode(query, doseq=True)
        send_headers = {"Accept": "application/json, text/html"}
        body = None
        if json is not None:
            body = jsonlib.dumps(json, ensure_ascii=False).encode("utf-8")
            send_headers["Content-Type"] = "application/json; charset=utf-8"
        elif form is not None:
            body = urlencode(form, doseq=True).encode("utf-8")
            send_headers["Content-Type"] = "application/x-www-form-urlencoded"
        elif raw_body is not None:
            body = raw_body
            send_headers["Content-Type"] = "application/json"
        if self.token:
            send_headers["Authorization"] = f"Bearer {self.token}"
        if cookies and self.cookies:
            send_headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        send_headers.update(headers or {})
        started = time.perf_counter()
        connection = http.client.HTTPConnection(self.host, self.port, timeout=self.timeout)
        try:
            connection.request(method, path, body=body, headers=send_headers)
            raw = connection.getresponse()
            data = raw.read()
            header_list = raw.getheaders()
            status = raw.status
        finally:
            connection.close()
        elapsed = time.perf_counter() - started
        response = Response(status, header_list, data, started, elapsed)
        if cookies:
            for value in response.headers_named("Set-Cookie"):
                self.set_cookie_headers.append(value)
                name, _, rest = value.partition("=")
                cookie_value = rest.split(";", 1)[0]
                lowered = value.lower()
                if (
                    "max-age=0" in lowered
                    or "expires=thu, 01 jan 1970" in lowered
                    or cookie_value in ("", '""')
                ):
                    self.cookies.pop(name.strip(), None)
                else:
                    self.cookies[name.strip()] = cookie_value
        return response

    def get(self, path, **kw):
        return self.request("GET", path, **kw)

    def post(self, path, **kw):
        return self.request("POST", path, **kw)

    def patch(self, path, **kw):
        return self.request("PATCH", path, **kw)

    def delete(self, path, **kw):
        return self.request("DELETE", path, **kw)

    def follow(self, response: Response, limit: int = 5) -> Response:
        while response.status in (301, 302, 303) and limit:
            response = self.get(response.location)
            limit -= 1
        return response

    # -- screens
    # ------------------------------------------------------------------
    def form_fields(self, html: str, action: str | None = None) -> dict:
        """Hidden inputs of the form whose action matches (or the first
        POST form)."""
        for match in re.finditer(r"<form\b([^>]*)>(.*?)</form>", html, re.S | re.I):
            attrs, inner = match.group(1), match.group(2)
            form_action = re.search(r'action="([^"]*)"', attrs)
            if action is not None and (
                not form_action or unescape(form_action.group(1)) != action
            ):
                continue
            fields = {}
            for hidden in re.finditer(r'<input[^>]*type="hidden"[^>]*>', inner, re.I):
                name = re.search(r'name="([^"]+)"', hidden.group(0))
                value = re.search(r'value="([^"]*)"', hidden.group(0))
                if name:
                    fields[name.group(1)] = unescape(value.group(1)) if value else ""
            return fields
        raise AssertionError(f"form with action {action!r} not found")

    def submit(
        self, page_path: str, action: str, data: dict | None = None, follow: bool = False
    ) -> Response:
        page = self.get(page_path)
        assert page.status == 200, page
        fields = self.form_fields(page.text, action)
        fields.update(data or {})
        response = self.post(action, form=fields, headers={"Referer": self.base + page_path})
        return self.follow(response) if follow else response


def csrf_post(client: Http, path: str, data: dict) -> Response:
    """POST with the CSRF cookie / token obtained from any page of the
    site (the login page)."""
    if "csrftoken" not in client.cookies:
        client.get("/login")
    form = {"csrfmiddlewaretoken": client.cookies.get("csrftoken", ""), **data}
    return client.post(path, form=form, headers={"Referer": client.base + "/"})


def screen_login(base: str, email: str, password: str = PASSWORD) -> Http:
    client = Http(base)
    response = client.submit("/login", "/login", {"email": email, "password": password})
    assert response.status == 302, response
    return client


def api_login(base: str, email: str, password: str = PASSWORD) -> Http:
    client = Http(base)
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status == 200, response
    client.token = response.json()["token"]
    return client


def visible_text(html: str) -> str:
    html = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.S | re.I)
    return unescape(re.sub(r"<[^>]+>", " ", html))


# ------------------------------------------------------------------
# NFR-OM-06 test states over HTTP
# ----------------------------------------------------------------------
class Hooks:
    def __init__(self, base: str):
        self.http = Http(base)

    def clock(self, value: datetime | str) -> None:
        text = value if isinstance(value, str) else iso(value)
        response = self.http.request("PUT", "/api/test-support/clock", json={"now": text})
        assert response.status == 200, response

    def payment(self, mode: str = "normal", delay: float = 0) -> None:
        response = self.http.request(
            "PUT", "/api/test-support/payment-mock", json={"mode": mode, "delay_seconds": delay}
        )
        assert response.status == 200, response

    def order_failure(self, enabled: bool = True) -> None:
        response = self.http.request(
            "PUT", "/api/test-support/failures", json={"order_placement": enabled}
        )
        assert response.status == 200, response

    def clear(self) -> None:
        response = self.http.request("DELETE", "/api/test-support/state")
        assert response.status == 200, response


# ------------------------------------------------------------------
# Data builders (ORM in the test thread; transactional DB so the live
# server sees committed rows)
# ----------------------------------------------------------------------
_numbers = itertools.count(1)


def make_user(
    email: str, role: str = "buyer", name: str = "購入者 一郎", password: str = PASSWORD
):
    from accounts.models import User

    return User.objects.create_user(email, password, name, role, registered_at=BASE_TIME)


class Catalog:
    def __init__(self):
        from catalog.models import Supplier

        self.supplier = Supplier.objects.create(code=f"SUP-{next(_numbers):04d}", name="仕入先A")

    def category(self, code, name, parent=None, display_order=0):
        from catalog.models import Category

        depth = 1 if parent is None else parent.depth + 1
        return Category.objects.create(
            code=code, name=name, parent=parent, depth=depth, display_order=display_order
        )

    def product(
        self,
        name="商品",
        description="",
        published=True,
        registered_at=None,
        categories=(),
        code=None,
    ):
        from catalog.models import Product, ProductCategory

        product = Product.objects.create(
            code=code or f"P-{next(_numbers):05d}",
            name=name,
            description=description,
            is_published=published,
            registered_at=registered_at or BASE_TIME,
        )
        for category in categories:
            ProductCategory.objects.create(product=product, category=category)
        return product

    def sku(self, product=None, price=1000, stock=10, spec="標準", code=None, supplier=None):
        from catalog.models import Sku

        product = product or self.product()
        return Sku.objects.create(
            sku=code or f"SKU-{next(_numbers):05d}",
            product=product,
            supplier=supplier or self.supplier,
            spec_name=spec,
            price=price,
            stock_quantity=stock,
            updated_at=BASE_TIME,
        )

    def coupon(
        self,
        code="SAVE10",
        discount_type="percent",
        value=10,
        min_purchase=0,
        valid_from=None,
        valid_to=None,
        name="テストクーポン",
    ):
        from catalog.models import Coupon

        return Coupon.objects.create(
            code=code,
            name=name,
            discount_type=discount_type,
            discount_value=value,
            min_purchase_amount=min_purchase,
            valid_from=valid_from or BASE_TIME - timedelta(days=10),
            valid_to=valid_to or BASE_TIME + timedelta(days=10),
        )


def stock_of(sku) -> int:
    from catalog.models import Sku

    return Sku.objects.get(pk=sku.pk).stock_quantity


def add_to_cart(client: Http, sku, quantity: int) -> Response:
    return client.post("/api/cart/items", json={"sku_id": sku.pk, "quantity": quantity})


def place_order(client: Http, shipping: dict | None = None) -> Response:
    return client.post("/api/orders", json=dict(shipping or SHIPPING))


def order_with(client: Http, lines, shipping=None) -> dict:
    for sku, quantity in lines:
        response = add_to_cart(client, sku, quantity)
        assert response.status == 200, response
    response = place_order(client, shipping)
    assert response.status == 201, response
    return response.json()


# ------------------------------------------------------------------
# Concurrency
# ----------------------------------------------------------------------
def concurrently(calls) -> tuple[list, float]:
    """Runs the callables in threads released together by a barrier.

    All threads wait for one common start instant fixed when the last
    thread reaches the barrier (5 ms later), yielding the GIL while
    waiting, and the interpreter switch interval is shortened for the
    duration so that the threads start within the execution condition
    (send start spread <= 10 ms) even on a busy host. The garbage
    collector, whose pauses stop every thread of the process (including
    the in-process live server), runs before the window and is disabled
    during it. Returns the results (Response or exception) and the
    spread of the send start times in seconds.
    """
    count = len(calls)
    go: list = [0.0]

    def fix_start_instant():
        go[0] = time.perf_counter() + 0.005

    barrier = threading.Barrier(count, action=fix_start_instant)
    results: list = [None] * count
    starts: list = [0.0] * count

    def worker(index):
        barrier.wait()
        while time.perf_counter() < go[0]:
            time.sleep(0)
        starts[index] = time.perf_counter()
        try:
            results[index] = calls[index]()
        except Exception as exc:  # noqa: BLE001 - reported by the test
            results[index] = exc

    gc.collect()
    collector = gc.isenabled()
    gc.disable()
    previous = sys.getswitchinterval()
    sys.setswitchinterval(0.0001)
    try:
        threads = [threading.Thread(target=worker, args=(i,)) for i in range(count)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(120)
    finally:
        sys.setswitchinterval(previous)
        if collector:
            gc.enable()
    return results, max(starts) - min(starts)


def statuses(results) -> list:
    return sorted(r.status if isinstance(r, Response) else repr(r) for r in results)
