# trace: NFR-PF-01, NFR-PF-02, NFR-PF-09, NFR-PF-05, NFR-PF-03
# trace: NFR-PF-04, NFR-PF-14, NFR-PF-15, NFR-PF-11
"""Load generator of the performance tests (5章). NCN-07: the tool is
chosen by the test plan; this is plain Python.

* Virtual users are threads. Every request opens its own TCP connection;
  the response time is measured on the client from sending the request
  to receiving the whole response (a superset of the server-side
  interval of NFR-PF-01/02/09, i.e. stricter). Think time 5〜15 s
  (uniform, mean 10 s).
* Buyers / visitors: reference : update = 8 : 2, authentication
  operations in addition (not part of the ratio). Update operations
  follow a script per order so that no request ends in a business error;
  carts hold 3 lines / 5 items at confirmation, half of the
  confirmations use the 10 % coupon, payments are approved.
* Administrators: order search / detail, SKU list, shipment (paid
  orders), delivery (shipped orders), cancellation (created or paid
  orders) on disjoint order sets.
* NFR-PF-04 injector: one order confirmation every 15 s by a different
  buyer (3 lines / 5 items).
* NFR-PF-03 timer: installed Chrome and Edge display every screen and
  read the Navigation Timing.
* NFR-PF-14 / 15 sampler: docker stats of app / db every 5 s.
"""

from __future__ import annotations

import json
import math
import random
import subprocess
import threading
import time
from collections import defaultdict
from pathlib import Path

from tests.integration._helpers import Http
from tests.integration._vdc import PERF_COUPON, admin_credentials, buyer_email, buyer_password

REFERENCE_APIS = [
    "FR-010",
    "FR-011",
    "FR-012",
    "FR-020",
    "FR-032",
    "FR-033",
    "FR-040",
    "FR-041",
    "FR-042",
]
UPDATE_APIS = [
    "FR-021",
    "FR-022",
    "FR-023",
    "FR-024",
    "FR-025",
    "FR-030",
    "FR-031",
    "FR-034",
    "FR-043",
    "FR-044",
    "FR-045",
]
AUTH_APIS = ["FR-001", "FR-002", "FR-003", "FR-004"]
P_AUTH = 0.06
SHIPPING = {
    "recipient_name": "負荷 太郎",
    "postal_code": "1000001",
    "prefecture_code": "13",
    "address1": "架空市1-1",
    "address2": "",
    "phone": "0312345678",
}


# trace: NFR-PF-01, NFR-PF-02, NFR-PF-09
def p95(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)]


# trace: NFR-PF-01, NFR-PF-02, NFR-PF-09
class Recorder:
    def __init__(self):
        self.lock = threading.Lock()
        self.samples: list[tuple] = []  # (t, api, status, seconds, phase, kind)
        self.t0 = time.monotonic()
        self.phase = "setup"

    def now(self) -> float:
        return time.monotonic() - self.t0

    def call(self, client: Http, api: str, kind: str, method: str, path: str, **kw):
        started = self.now()
        try:
            response = client.request(method, path, **kw)
            status, seconds = response.status, response.elapsed
        except Exception as exc:  # noqa: BLE001 - connection failure / timeout = system error
            response, status, seconds = None, f"EXC:{type(exc).__name__}", self.now() - started
        with self.lock:
            self.samples.append((started, api, status, seconds, self.phase, kind))
        return response

    def summary(
        self, t_from: float, t_to: float, phases: tuple[str, ...], apis: list[str] | None = None
    ) -> dict:
        groups: dict[str, list] = defaultdict(list)
        with self.lock:
            rows = [s for s in self.samples if t_from <= s[0] < t_to and s[4] in phases]
        for row in rows:
            if apis is None or row[1] in apis:
                groups[row[1]].append(row)
        result = {}
        for api, items in sorted(groups.items()):
            statuses = [i[2] for i in items]
            result[api] = {
                "count": len(items),
                "p95_s": round(p95([i[3] for i in items]), 4),
                "max_s": round(max(i[3] for i in items), 4),
                "mean_s": round(sum(i[3] for i in items) / len(items), 4),
                "system_errors": sum(1 for s in statuses if not isinstance(s, int) or s >= 500),
                "business_errors": sum(
                    1 for s in statuses if isinstance(s, int) and 400 <= s < 500
                ),
                "non_2xx_examples": sorted(
                    {str(s) for s in statuses if not isinstance(s, int) or s >= 400}
                )[:5],
            }
        return result


# trace: NFR-PF-01
class Catalogue:
    """Public products / SKUs / categories read before the measurement
    (setup requests are not measured)."""

    def __init__(self, base: str):
        client = Http(base, timeout=120)
        self.categories = [c["category_id"] for c in client.get("/api/categories").json()]
        self.products, self.skus = [], {}
        page = 1
        while True:
            listing = client.get("/api/products", query={"page": page}).json()
            for product in listing["results"]:
                self.products.append(product["product_id"])
            if page >= listing["total_pages"]:
                break
            page += 1
        for product_id in self.products:
            self.skus[product_id] = [
                s["sku_id"] for s in client.get(f"/api/products/{product_id}").json()["skus"]
            ]
        self.all_skus = [s for skus in self.skus.values() for s in skus]
        self.keywords = [
            "マグ",
            "タオル",
            "ボウル",
            "トレー",
            "ポーチ",
            "バッグ",
            "架空商品",
            "ペン",
        ]


# trace: NFR-PF-01, NFR-PF-02, NFR-PF-09, NFR-PF-05
class VirtualBuyer(threading.Thread):
    def __init__(self, ctx, number: int, start_at: float, seed: int):
        super().__init__(daemon=True)
        self.ctx, self.number, self.start_at = ctx, number, start_at
        self.rng = random.Random(seed)
        self.client = Http(ctx.base, timeout=60)
        self.items: list[dict] = []  # [{"cart_item_id", "sku_id", "quantity"}]
        self.coupon = False
        self.step = 0
        self.cycle = 0
        self.orders: list[int] = []
        self.order_total = 0
        self.last_order: int | None = None
        self.search = None
        self.counts = defaultdict(int)

    # -- setup (not measured)
    # ------------------------------------------------
    def setup(self):
        r = self.ctx.rec
        response = r.call(
            self.client,
            "setup",
            "setup",
            "POST",
            "/api/auth/login",
            json={"email": buyer_email(self.number), "password": buyer_password(self.number)},
        )
        assert response is not None and response.status == 200, (self.number, response)
        self.client.token = response.json()["token"]
        cart = self.client.get("/api/cart").json()
        for item in cart.get("items", []):
            self.client.delete(f"/api/cart/items/{item['cart_item_id']}")
        if cart.get("coupon"):
            self.client.delete("/api/cart/coupon")
        history = self.client.get("/api/orders").json()
        self.order_total = history["total_count"]
        self.orders = [o["order_id"] for o in history["results"]]

    # -- operations
    # ------------------------------------------------------------------
    def call(self, api, kind, method, path, **kw):
        self.counts[kind] += 1
        return self.ctx.rec.call(self.client, api, kind, method, path, **kw)

    def reference(self):
        c, rng = self.ctx.catalogue, self.rng
        choice = rng.random()
        if choice < 0.20:
            self.call("FR-010", "reference", "GET", "/api/categories")
        elif choice < 0.50:
            if self.search is None or self.search["page"] > self.search["pages"]:
                variant = rng.choice(
                    ["none", "category", "keyword", "newest", "price_asc", "price_desc", "name"]
                )
                query = {}
                if variant == "category":
                    query["category_id"] = rng.choice(c.categories)
                elif variant == "keyword":
                    query["keyword"] = rng.choice(c.keywords)
                elif variant != "none":
                    query["sort"] = variant
                self.search = {"query": query, "page": 1, "pages": 1}
            response = self.call(
                "FR-011",
                "reference",
                "GET",
                "/api/products",
                query={**self.search["query"], "page": self.search["page"]},
            )
            if response is not None and response.status == 200:
                self.search["pages"] = max(1, response.json()["total_pages"])
            self.search["page"] += 1
        elif choice < 0.75:
            self.call("FR-012", "reference", "GET", f"/api/products/{rng.choice(c.products)}")
        elif choice < 0.85:
            self.call("FR-020", "reference", "GET", "/api/cart")
        elif choice < 0.93 and self.order_total >= 21:
            self.call(
                "FR-032", "reference", "GET", "/api/orders", query={"page": rng.choice([1, 2])}
            )
        elif self.orders:
            self.call("FR-033", "reference", "GET", f"/api/orders/{rng.choice(self.orders)}")
        else:
            self.call("FR-010", "reference", "GET", "/api/categories")

    def auth(self):
        choice = self.rng.random()
        if choice < 0.3:
            self.call("FR-004", "auth", "GET", "/api/auth/me")
        elif choice < 0.7:
            self.call("FR-003", "auth", "POST", "/api/auth/logout")
            response = self.call(
                "FR-002",
                "auth",
                "POST",
                "/api/auth/login",
                json={"email": buyer_email(self.number), "password": buyer_password(self.number)},
            )
            if response is not None and response.status == 200:
                self.client.token = response.json()["token"]
        else:
            tag = f"{self.number}-{self.ctx.rec.now():.3f}-{self.rng.randrange(10**6)}".replace(
                ".", ""
            )
            visitor = Http(self.ctx.base, timeout=60)
            password = f"Rg{tag[-8:]}x9"
            self.counts["auth"] += 1
            self.ctx.rec.call(
                visitor,
                "FR-001",
                "auth",
                "POST",
                "/api/users",
                json={
                    "email": f"load.{tag}@example.com",
                    "password": password,
                    "password_confirmation": password,
                    "name": "負荷 登録",
                },
            )

    def _ok(self, response, expect=(200, 201)) -> bool:
        return response is not None and response.status in expect

    def _resync(self):
        cart = self.client.get("/api/cart").json()
        self.items = [
            {"cart_item_id": i["cart_item_id"], "sku_id": i["sku_id"], "quantity": i["quantity"]}
            for i in cart.get("items", [])
        ]
        self.coupon = bool(cart.get("coupon"))

    def update(self):
        rng, skus = self.rng, self.ctx.catalogue.all_skus
        with_coupon = self.cycle % 2 == 0
        script = [
            "add1",
            "add2",
            "add3",
            "change",
            "add4",
            "delete4",
            "coupon_apply",
            "coupon_remove",
        ]
        script += ["coupon_apply"] if with_coupon else []
        script += ["confirm", "pay"] + (["cancel"] if self.cycle % 3 == 0 else [])
        action = script[self.step]
        ok = True
        if action.startswith("add"):
            used = {i["sku_id"] for i in self.items}
            sku = rng.choice([s for s in rng.sample(skus, 8) if s not in used])
            quantity = {"add1": 1, "add2": 2, "add3": 1, "add4": 1}[action]
            response = self.call(
                "FR-021",
                "update",
                "POST",
                "/api/cart/items",
                json={"sku_id": sku, "quantity": quantity},
            )
            ok = self._ok(response)
            if ok:
                item = next(i for i in response.json()["items"] if i["sku_id"] == sku)
                self.items.append(
                    {"cart_item_id": item["cart_item_id"], "sku_id": sku, "quantity": quantity}
                )
        elif action == "change":
            target = self.items[0]
            response = self.call(
                "FR-022",
                "update",
                "PATCH",
                f"/api/cart/items/{target['cart_item_id']}",
                json={"quantity": 2},
            )
            ok = self._ok(response)
            target["quantity"] = 2
        elif action == "delete4":
            target = self.items[-1]
            response = self.call(
                "FR-023", "update", "DELETE", f"/api/cart/items/{target['cart_item_id']}"
            )
            ok = self._ok(response)
            self.items = self.items[:-1]
        elif action == "coupon_apply":
            ok = self._ok(
                self.call(
                    "FR-024",
                    "update",
                    "POST",
                    "/api/cart/coupon",
                    json={"coupon_code": PERF_COUPON},
                )
            )
            self.coupon = True
        elif action == "coupon_remove":
            ok = self._ok(self.call("FR-025", "update", "DELETE", "/api/cart/coupon"))
            self.coupon = False
        elif action == "confirm":
            response = self.call("FR-030", "update", "POST", "/api/orders", json=SHIPPING)
            ok = self._ok(response)
            if ok:
                self.last_order = response.json()["order_id"]
                self.orders.append(self.last_order)
                self.order_total += 1
                self.items, self.coupon = [], False
        elif action == "pay":
            ok = self._ok(
                self.call(
                    "FR-031",
                    "update",
                    "POST",
                    f"/api/orders/{self.last_order}/payment",
                    json={"instruction": "approve"},
                )
            )
        elif action == "cancel":
            ok = self._ok(
                self.call("FR-034", "update", "POST", f"/api/orders/{self.last_order}/cancel")
            )
        self.step += 1
        if not ok:
            # recover a consistent state (the failure itself stays
            # recorded as an error)
            self._reset_cart()
        if self.step >= len(script):
            self.step, self.cycle = 0, self.cycle + 1

    def _reset_cart(self):
        """Unmeasured clean-up after a failed step: empty cart, no
        coupon, restart the order script."""
        cart = self.client.get("/api/cart").json()
        for item in cart.get("items", []):
            self.client.delete(f"/api/cart/items/{item['cart_item_id']}")
        if cart.get("coupon"):
            self.client.delete("/api/cart/coupon")
        self.items, self.coupon, self.step = [], False, 0

    def run(self):
        stop = self.ctx.stop
        while self.ctx.rec.now() < self.start_at:
            if stop.wait(0.2):
                return
        self.ctx.active.add(self.number)
        while not stop.is_set():
            try:
                if self.rng.random() < P_AUTH:
                    self.auth()
                elif self.rng.random() < 0.8:
                    self.reference()
                else:
                    self.update()
            except Exception as exc:  # noqa: BLE001 - a broken script step must not end the virtual user
                self.ctx.note(f"buyer {self.number}: {type(exc).__name__}: {exc}")
                try:
                    self._reset_cart()
                except Exception:  # noqa: BLE001
                    pass
            if stop.wait(self.rng.uniform(5, 15)):
                break
        self.ctx.active.discard(self.number)


# trace: NFR-PF-02, NFR-PF-05
class VirtualAdmin(threading.Thread):
    def __init__(self, ctx, number: int, account: int, start_at: float, seed: int, targets: dict):
        super().__init__(daemon=True)
        self.ctx, self.number, self.account, self.start_at = ctx, number, account, start_at
        self.rng = random.Random(seed)
        self.client = Http(ctx.base, timeout=60)
        self.targets = (
            targets  # {"ship": [...paid], "deliver": [...shipped], "cancel": [...created/paid]}
        )
        self.known = list(targets["ship"][:50])
        self.sku_search = None

    def setup(self):
        email, password = admin_credentials(self.account)
        response = self.ctx.rec.call(
            self.client,
            "setup",
            "setup",
            "POST",
            "/api/auth/login",
            json={"email": email, "password": password},
        )
        assert response is not None and response.status == 200, response
        self.client.token = response.json()["token"]

    def call(self, api, kind, method, path, **kw):
        return self.ctx.rec.call(self.client, api, kind, method, path, **kw)

    def operate(self):
        rng = self.rng
        choice = rng.randrange(6)
        if choice == 0:
            variant = rng.choice(["none", "status", "email", "date"])
            query = {}
            if variant == "status":
                query["status"] = rng.choice(
                    ["created", "paid", "shipped", "delivered", "cancelled"]
                )
            elif variant == "email":
                query["buyer_email"] = f"perf.buyer0{rng.randrange(10)}"
            elif variant == "date":
                today = time.strftime("%Y-%m-%d")
                query.update({"ordered_from": today, "ordered_to": today})
            self.call("FR-041", "reference", "GET", "/api/admin/orders", query=query)
        elif choice == 1:
            self.call("FR-042", "reference", "GET", f"/api/admin/orders/{rng.choice(self.known)}")
        elif choice == 2:
            if self.sku_search is None or self.sku_search["page"] > self.sku_search["pages"]:
                variant = rng.choice(["none", "sku", "name", "low"])
                query = {
                    "none": {},
                    "sku": {"sku": "PF-S0"},
                    "name": {"product_name": "架空商品"},
                    "low": {"low_stock_only": "true"},
                }[variant]
                self.sku_search = {"query": query, "page": 1, "pages": 1}
            response = self.call(
                "FR-040",
                "reference",
                "GET",
                "/api/admin/skus",
                query={**self.sku_search["query"], "page": self.sku_search["page"]},
            )
            if response is not None and response.status == 200:
                self.sku_search["pages"] = max(1, response.json()["total_pages"])
            self.sku_search["page"] += 1
        elif choice == 3 and self.targets["ship"]:
            oid = self.targets["ship"].pop()
            if self._ok(
                self.call("FR-043", "update", "POST", f"/api/admin/orders/{oid}/shipment", json={})
            ):
                self.targets["deliver"].append(oid)
        elif choice == 4 and self.targets["deliver"]:
            self.call(
                "FR-044",
                "update",
                "POST",
                f"/api/admin/orders/{self.targets['deliver'].pop()}/delivery",
            )
        elif choice == 5 and self.targets["cancel"]:
            self.call(
                "FR-045",
                "update",
                "POST",
                f"/api/admin/orders/{self.targets['cancel'].pop()}/cancel",
            )
        else:
            self.call("FR-042", "reference", "GET", f"/api/admin/orders/{rng.choice(self.known)}")

    @staticmethod
    def _ok(response):
        return response is not None and response.status == 200

    def run(self):
        stop = self.ctx.stop
        while self.ctx.rec.now() < self.start_at:
            if stop.wait(0.2):
                return
        self.ctx.active.add(f"admin-{self.number}")
        while not stop.is_set():
            try:
                self.operate()
            except Exception as exc:  # noqa: BLE001
                self.ctx.note(f"admin {self.number}: {type(exc).__name__}: {exc}")
            if stop.wait(self.rng.uniform(5, 15)):
                break
        self.ctx.active.discard(f"admin-{self.number}")


# trace: NFR-PF-04
class OrderInjector(threading.Thread):
    """240 order confirmations by different buyers at a constant
    interval of 15 s (4 per minute) for 60 minutes."""

    def __init__(self, ctx, buyers: list[int], start_at: float, interval: float = 15.0):
        super().__init__(daemon=True)
        self.ctx, self.buyers, self.start_at, self.interval = ctx, buyers, start_at, interval
        self.clients: list[Http] = []

    def setup(self):
        rng = random.Random(4)
        for number in self.buyers:
            client = Http(self.ctx.base, timeout=60)
            response = client.post(
                "/api/auth/login",
                json={"email": buyer_email(number), "password": buyer_password(number)},
            )
            assert response.status == 200, response
            client.token = response.json()["token"]
            cart = client.get("/api/cart").json()
            for item in cart.get("items", []):
                client.delete(f"/api/cart/items/{item['cart_item_id']}")
            for sku, quantity in zip(
                rng.sample(self.ctx.catalogue.all_skus, 3), (2, 2, 1), strict=True
            ):
                assert (
                    client.post(
                        "/api/cart/items", json={"sku_id": sku, "quantity": quantity}
                    ).status
                    == 200
                )
            self.clients.append(client)

    def run(self):
        for index, client in enumerate(self.clients):
            due = self.start_at + index * self.interval
            while self.ctx.rec.now() < due:
                if self.ctx.stop.wait(min(0.2, max(0.0, due - self.ctx.rec.now()))):
                    return
            self.ctx.rec.call(client, "PF-04:FR-030", "pf04", "POST", "/api/orders", json=SHIPPING)


# trace: NFR-PF-14, NFR-PF-15
class ResourceSampler(threading.Thread):
    def __init__(self, ctx, containers: dict[str, str], cpus: int, interval: float = 5.0):
        super().__init__(daemon=True)
        self.ctx, self.containers, self.cpus, self.interval = ctx, containers, cpus, interval
        self.rows: list[dict] = []

    @staticmethod
    def _bytes(text: str) -> float:
        number, unit = (
            float("".join(ch for ch in text if ch.isdigit() or ch == ".")),
            text.strip().lstrip("0123456789."),
        )
        return number * {
            "B": 1,
            "KiB": 1024,
            "kB": 1000,
            "MiB": 1024**2,
            "MB": 1000**2,
            "GiB": 1024**3,
            "GB": 1000**3,
        }.get(unit, 1)

    def run(self):
        while not self.ctx.stop.is_set():
            started = self.ctx.rec.now()
            result = subprocess.run(
                [
                    "docker",
                    "stats",
                    "--no-stream",
                    "--format",
                    "{{json .}}",
                    *self.containers.values(),
                ],
                capture_output=True,
                text=True,
                timeout=60,
            )
            for line in result.stdout.splitlines():
                try:
                    data = json.loads(line)
                except ValueError:
                    continue
                name = next(
                    (
                        k
                        for k, v in self.containers.items()
                        if v in (data.get("Name"), data.get("ID"))
                    ),
                    data.get("Name"),
                )
                used = data.get("MemUsage", "0B / 0B").split("/")
                self.rows.append(
                    {
                        "t": round(started, 1),
                        "container": name,
                        "phase": self.ctx.rec.phase,
                        "cpu_percent_of_assigned": round(
                            float(data["CPUPerc"].rstrip("%")) / self.cpus, 2
                        ),
                        "mem_percent_of_limit": float(data["MemPerc"].rstrip("%")),
                        "mem_bytes": self._bytes(used[0].strip()),
                    }
                )
            self.ctx.stop.wait(max(0.0, self.interval - (self.ctx.rec.now() - started)))


# trace: NFR-PF-03
class BrowserTimer(threading.Thread):
    """Displays every screen with Chrome and Edge and records
    loadEventEnd - startTime (Navigation Timing)."""

    def __init__(self, ctx, start_at: float, rounds: int, screens_setup):
        super().__init__(daemon=True)
        self.ctx, self.start_at, self.rounds, self.screens_setup = (
            ctx,
            start_at,
            rounds,
            screens_setup,
        )
        self.error: str | None = None
        self.finished_at: float | None = None

    def run(self):
        while self.ctx.rec.now() < self.start_at:
            if self.ctx.stop.wait(0.5):
                return
        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as manager:
                for channel in ("chrome", "msedge"):
                    browser = manager.chromium.launch(channel=channel, headless=True)
                    try:
                        self._measure(browser, channel)
                    finally:
                        browser.close()
        except Exception as exc:  # noqa: BLE001
            self.error = f"{type(exc).__name__}: {exc}"
        self.finished_at = self.ctx.rec.now()

    def _measure(self, browser, channel):
        plan, logins = self.screens_setup()
        contexts = {}
        for role, credentials in logins.items():
            context = browser.new_context(
                base_url=self.ctx.base, viewport={"width": 1280, "height": 720}
            )
            page = context.new_page()
            page.set_default_timeout(60000)
            if credentials:
                page.goto("/login")
                page.fill("#email", credentials[0])
                page.fill("#password", credentials[1])
                with page.expect_navigation():
                    page.click('form[action="/login"] button[type=submit]')
            contexts[role] = (context, page)
        try:
            for _ in range(self.rounds):
                for scr, role, path in plan:
                    page = contexts[role][1]
                    started = self.ctx.rec.now()
                    response = page.goto(path, wait_until="load")
                    value = None
                    for _attempt in range(20):
                        value = page.evaluate("""() => {
                            const n = performance.getEntriesByType('navigation')[0];
                            return n && n.loadEventEnd > 0
                                ? n.loadEventEnd - n.startTime : null; }""")
                        if value is not None:
                            break
                        page.wait_for_timeout(50)
                    with self.ctx.rec.lock:
                        self.ctx.rec.samples.append(
                            (
                                started,
                                f"{scr}:{channel}",
                                response.status if response else "none",
                                (value or 1e9) / 1000.0,
                                "pf03",
                                "screen",
                            )
                        )
                    if self.ctx.stop.wait(1.0):
                        # the peak load has ended: stop measuring
                        # (missing samples fail PF-03)
                        return
        finally:
            for context, _page in contexts.values():
                context.close()


# trace: NFR-PF-05
class Context:
    def __init__(self, base: str, catalogue: Catalogue, recorder: Recorder, progress: Path):
        self.base, self.catalogue, self.rec = base, catalogue, recorder
        self.stop = threading.Event()
        self.active: set = set()
        self.notes: list[str] = []
        self.progress = progress
        self._lock = threading.Lock()

    def note(self, text: str):
        with self._lock:
            if len(self.notes) < 500:
                self.notes.append(f"{self.rec.now():.0f}s {text}")

    def report(self, label: str, extra: dict | None = None):
        with self.rec.lock:
            count = len(self.samples_phase())
        self.progress.write_text(
            json.dumps(
                {
                    "label": label,
                    "t": round(self.rec.now()),
                    "phase": self.rec.phase,
                    "active_users": len(self.active),
                    "samples": count,
                    "notes": self.notes[-5:],
                    **(extra or {}),
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    def samples_phase(self):
        return [s for s in self.rec.samples if s[4] == self.rec.phase]
