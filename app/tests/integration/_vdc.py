# trace: NFR-PF-06, NFR-PF-10, NFR-MG-02, NFR-SC-25
"""Verification data of 12.2 (VDC-01〜VDC-04), fictitious values only
(NFR-SC-25: e-mail domain example.com).

* VDC-01 + VDC-02 (one FR-060 definition): buyers 10,000 +
  administrators 7, products 600, SKUs 1,600, categories 45, suppliers
  35, coupons 150, every stock quantity 99,999.
* VDC-03: orders created through the buyer / administrator Web API
  operations (cart -> order -> payment -> shipment -> delivery, part
  declined / re-paid / cancelled), about 110,000 orders.
* VDC-04: the production-like initial data (administrators 7, suppliers
  20, categories 30, products 300, SKUs 800).
"""

from __future__ import annotations

import json
import random
import threading
import time
from collections import Counter
from pathlib import Path

from tests.integration._helpers import Http

WORDS = [
    "マグ",
    "タオル",
    "ボウル",
    "トレー",
    "ポーチ",
    "バッグ",
    "ノート",
    "ペン",
    "グラス",
    "プレート",
    "クッション",
    "ランプ",
]
PERF_COUPON = "PERF10"
BUYERS = 10_000
# buyers 1..400 have 25 orders each (order history page 2 exists: PF-01
# measurement condition)
HEAVY_BUYERS = 400
ADMINS = 7


# trace: NFR-PF-06
def buyer_email(number: int) -> str:
    return f"perf.buyer{number:05d}@example.com"


# trace: NFR-PF-06
def buyer_password(number: int) -> str:
    return f"Pb{number:05d}Load"


# trace: NFR-PF-06
def admin_credentials(number: int) -> tuple[str, str]:
    return f"perf.admin{number}@example.com", f"PfAdm{number}Kanri27"


# trace: NFR-PF-06, NFR-PF-10
def _categories(count_top: int, children: int, grand: int, prefix: str) -> list[dict]:
    rows, leaves = [], []
    for top in range(1, count_top + 1):
        code = f"{prefix}-{top:02d}"
        rows.append({"code": code, "name": f"大分類{top:02d}", "display_order": top})
        for child in range(1, children + 1):
            child_code = f"{code}-{child:02d}"
            rows.append(
                {
                    "code": child_code,
                    "name": f"中分類{top:02d}-{child:02d}",
                    "parent_code": code,
                    "display_order": child,
                }
            )
            leaves.append(child_code)
    for index in range(grand):
        parent = leaves[index % len(leaves)]
        code = f"{parent}-{index:02d}"
        rows.append(
            {
                "code": code,
                "name": f"小分類{index:02d}",
                "parent_code": parent,
                "display_order": index,
            }
        )
    return rows


# trace: NFR-PF-06, NFR-PF-10
def _catalogue(
    products: int,
    skus: int,
    suppliers: int,
    categories: list[dict],
    prefix: str,
    stock: int,
    private_every: int | None,
) -> tuple[list, list, list]:
    supplier_rows = [
        {"code": f"{prefix}-SUP-{n:03d}", "name": f"仕入先{n:03d}"}
        for n in range(1, suppliers + 1)
    ]
    leaf_codes = [row["code"] for row in categories if "parent_code" in row]
    product_rows, sku_rows = [], []
    per_product = [3 if n <= skus - 2 * products else 2 for n in range(1, products + 1)]
    # skus = 3a + 2b with a + b = products -> a = skus - 2 * products
    sku_no = 0
    for n in range(1, products + 1):
        word = WORDS[n % len(WORDS)]
        code = f"{prefix}-P{n:04d}"
        product_rows.append(
            {
                "code": code,
                "name": f"架空商品{n:04d} {word}",
                "description": f"性能・移行検証用の架空の商品（{word}）",
                "visibility": "private" if private_every and n % private_every == 0 else "public",
                "category_codes": [leaf_codes[n % len(leaf_codes)]],
                "registered_at": f"2026-{1 + n % 12:02d}-{1 + n % 28:02d}"
                f"T10:{n % 60:02d}:00+09:00",
            }
        )
        for spec in range(per_product[n - 1]):
            sku_no += 1
            sku_rows.append(
                {
                    "sku": f"{prefix}-S{sku_no:05d}",
                    "product_code": code,
                    "supplier_code": supplier_rows[sku_no % suppliers]["code"],
                    "spec_name": ["S", "M", "L"][spec],
                    "price": 500 + (sku_no * 37) % 4500,
                    "stock_quantity": stock,
                }
            )
    assert len(sku_rows) == skus
    return supplier_rows, product_rows, sku_rows


# trace: NFR-PF-06
def vdc01_02() -> dict:
    users = [
        {
            "email": admin_credentials(n)[0],
            "password": admin_credentials(n)[1],
            "name": f"性能 管理者{n}",
            "role": "admin",
        }
        for n in range(1, ADMINS + 1)
    ]
    users += [
        {
            "email": buyer_email(n),
            "password": buyer_password(n),
            "name": f"性能 購入者{n:05d}",
            "role": "buyer",
        }
        for n in range(1, BUYERS + 1)
    ]
    categories = _categories(5, 4, 20, "perf")  # 5 + 20 + 20 = 45
    suppliers, products, skus = _catalogue(
        600, 1600, 35, categories, "PF", 99_999, private_every=20
    )
    coupons = [
        {
            "code": PERF_COUPON,
            "name": "性能試験10%",
            "discount_type": "percent",
            "discount_value": 10,
            "min_purchase_amount": 0,
            "valid_from": "2026-01-01T00:00:00+09:00",
            "valid_to": "2030-12-31T23:59:59+09:00",
        }
    ]
    for n in range(2, 151):
        coupons.append(
            {
                "code": f"PFC{n:03d}",
                "name": f"架空クーポン{n:03d}",
                "discount_type": "fixed" if n % 2 else "percent",
                "discount_value": 100 if n % 2 else 5,
                "min_purchase_amount": 1000 * (n % 4),
                "valid_from": "2026-01-01T00:00:00+09:00",
                "valid_to": "2030-12-31T23:59:59+09:00",
            }
        )
    return {
        "users": users,
        "suppliers": suppliers,
        "categories": categories,
        "products": products,
        "skus": skus,
        "coupons": coupons,
    }


# trace: NFR-PF-10, NFR-MG-02
def vdc04(tag: str = "MG") -> dict:
    """Production-like composition (1,157 rows) with fictitious
    administrators (distinct passwords, NFR-SC-16)."""
    users = [
        {
            "email": f"mg.admin{n}@example.com",
            "password": f"Mg{n}Ikou2027x",
            "name": f"移行 管理者{n}",
            "role": "admin",
        }
        for n in range(1, 8)
    ]
    categories = _categories(5, 3, 10, tag.lower())  # 5 + 15 + 10 = 30
    suppliers, products, skus = _catalogue(300, 800, 20, categories, tag, 100, private_every=None)
    return {
        "users": users,
        "suppliers": suppliers,
        "categories": categories,
        "products": products,
        "skus": skus,
    }


# trace: NFR-PF-06
def _shipping(rng: random.Random, number: int) -> dict:
    return {
        "recipient_name": f"配送 太郎{number % 1000:03d}",
        "postal_code": f"{rng.randint(100, 999)}{rng.randint(0, 9999):04d}",
        "prefecture_code": f"{rng.randint(1, 47):02d}",
        "address1": f"架空市架空町{number % 100}-{number % 7}",
        "address2": "",
        "phone": f"03{rng.randint(10000000, 99999999)}",
    }


# trace: NFR-PF-06
TARGETS = (
    ("delivered", 0.40),
    ("shipped", 0.15),
    ("paid", 0.15),
    ("created", 0.10),
    ("cancel_created", 0.10),
    ("cancel_paid", 0.10),
)


# trace: NFR-PF-06
def _target(rng: random.Random) -> str:
    value, acc = rng.random(), 0.0
    for name, weight in TARGETS:
        acc += weight
        if value < acc:
            return name
    return TARGETS[0][0]


# trace: NFR-PF-06
def public_skus(base: str) -> list[int]:
    client, ids, page = Http(base), [], 1
    while True:
        listing = client.get("/api/products", query={"page": page}).json()
        for product in listing["results"]:
            detail = client.get(f"/api/products/{product['product_id']}").json()
            ids.extend(s["sku_id"] for s in detail["skus"])
        if page >= listing["total_pages"]:
            return ids
        page += 1


# trace: NFR-PF-06
def build_vdc03(base: str, progress: Path, threads: int = 64, seed: int = 20261214) -> dict:
    """Creates the VDC-03 orders through the Web API (buyer and
    administrator operations)."""
    rng = random.Random(seed)
    skus = public_skus(base)
    admins = []
    for n in range(1, ADMINS + 1):
        client = Http(base, timeout=120)
        response = client.post(
            "/api/auth/login",
            json={"email": admin_credentials(n)[0], "password": admin_credentials(n)[1]},
        )
        assert response.status == 200, response
        client.token = response.json()["token"]
        admins.append(client)
    jobs = [(n, 25) for n in range(1, HEAVY_BUYERS + 1)] + [
        (n, rng.randint(8, 13)) for n in range(HEAVY_BUYERS + 1, BUYERS + 1)
    ]
    lock = threading.Lock()
    stats = Counter()
    failures: list[str] = []
    queue = list(reversed(jobs))
    started = time.monotonic()

    def unexpected(label, response):
        with lock:
            stats["unexpected"] += 1
            if len(failures) < 200:
                failures.append(f"{label}: {response.status} {response.text[:200]}")

    def worker(worker_no: int):
        local = random.Random(seed + worker_no)
        while True:
            with lock:
                if not queue:
                    return
                buyer, count = queue.pop()
            client = Http(base, timeout=120)
            login = client.post(
                "/api/auth/login",
                json={"email": buyer_email(buyer), "password": buyer_password(buyer)},
            )
            if login.status != 200:
                unexpected("login", login)
                continue
            client.token = login.json()["token"]
            for order_no in range(count):
                quantities = [2, 2, 1]
                local.shuffle(quantities)
                for sku_id, quantity in zip(local.sample(skus, 3), quantities, strict=True):
                    response = client.post(
                        "/api/cart/items", json={"sku_id": sku_id, "quantity": quantity}
                    )
                    if response.status != 200:
                        unexpected("cart", response)
                if local.random() < 0.3:
                    response = client.post("/api/cart/coupon", json={"coupon_code": PERF_COUPON})
                    if response.status != 200:
                        unexpected("coupon", response)
                order = client.post("/api/orders", json=_shipping(local, buyer * 100 + order_no))
                if order.status != 201:
                    unexpected("order", order)
                    continue
                oid = order.json()["order_id"]
                target = _target(local)
                admin = admins[local.randrange(len(admins))]
                steps = 4
                if local.random() < 0.29:
                    response = client.post(
                        f"/api/orders/{oid}/payment", json={"instruction": "decline"}
                    )
                    steps += 1
                    if response.status != 409:
                        unexpected("decline", response)
                if target in ("paid", "shipped", "delivered", "cancel_paid"):
                    response = client.post(
                        f"/api/orders/{oid}/payment", json={"instruction": "approve"}
                    )
                    steps += 1
                    if response.status != 200:
                        unexpected("approve", response)
                if target in ("shipped", "delivered"):
                    response = admin.post(
                        f"/api/admin/orders/{oid}/shipment", json={"tracking_number": f"TRK{oid}"}
                    )
                    steps += 1
                    if response.status != 200:
                        unexpected("ship", response)
                if target == "delivered":
                    response = admin.post(f"/api/admin/orders/{oid}/delivery")
                    steps += 1
                    if response.status != 200:
                        unexpected("deliver", response)
                if target.startswith("cancel"):
                    canceller = client if local.random() < 0.5 else admin
                    path = (
                        f"/api/orders/{oid}/cancel"
                        if canceller is client
                        else f"/api/admin/orders/{oid}/cancel"
                    )
                    response = canceller.post(path)
                    steps += 1
                    if response.status != 200:
                        unexpected("cancel", response)
                with lock:
                    stats["orders"] += 1
                    stats[target] += 1
                    stats["requests"] += steps
            with lock:
                stats["buyers"] += 1

    def reporter(stop: threading.Event):
        while not stop.wait(30):
            with lock:
                snapshot = dict(stats)
            progress.write_text(
                json.dumps(
                    {
                        "phase": "VDC-03",
                        "elapsed_s": round(time.monotonic() - started),
                        "stats": snapshot,
                        "failures": failures[:20],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

    stop = threading.Event()
    watcher = threading.Thread(target=reporter, args=(stop,), daemon=True)
    watcher.start()
    workers = [threading.Thread(target=worker, args=(i,)) for i in range(threads)]
    for thread in workers:
        thread.start()
    for thread in workers:
        thread.join()
    stop.set()
    return {
        "stats": dict(stats),
        "failures": failures,
        "seconds": round(time.monotonic() - started, 1),
        "public_skus": len(skus),
    }


# trace: NFR-PF-06
COUNT_SQL = """
select 'users_buyer', count(*) from mc_user where role = 'buyer'
union all select 'users_admin', count(*) from mc_user where role = 'admin'
union all select 'products', count(*) from mc_product
union all select 'skus', count(*) from mc_sku
union all select 'categories', count(*) from mc_category
union all select 'suppliers', count(*) from mc_supplier
union all select 'coupons', count(*) from mc_coupon
union all select 'orders', count(*) from mc_order
union all select 'order_items', count(*) from mc_order_item
union all select 'shipping_addresses', count(*) from mc_shipping_address
union all select 'payments', count(*) from mc_payment_record
union all select 'status_history', count(*) from mc_order_status_history
union all select 'min_stock', coalesce(min(stock_quantity), 0) from mc_sku;
"""

# 12.2 (VDC-01: exact, VDC-02: exact, VDC-03: ±10 % of the stated
# numbers)
VDC_EXPECTED = {
    "users_buyer": (10_000, 10_000),
    "users_admin": (7, 7),
    "products": (600, 600),
    "skus": (1_600, 1_600),
    "categories": (45, 45),
    "suppliers": (35, 35),
    "coupons": (150, 150),
    "orders": (99_000, 121_000),
    "order_items": (297_000, 363_000),
    "shipping_addresses": (99_000, 121_000),
    "payments": (108_000, 132_000),
    "status_history": (297_000, 363_000),
}


# trace: NFR-PF-06
def check_counts(counts: dict) -> list[str]:
    problems = []
    for key, (low, high) in VDC_EXPECTED.items():
        value = int(counts.get(key, -1))
        if not low <= value <= high:
            problems.append(f"{key}={value} not in [{low}, {high}]")
    return problems
