# trace: NFR-EN-01, NFR-EN-02, NFR-OM-11, NFR-PF-10, NFR-MG-02
# trace: NFR-MG-08, NFR-MG-03, NFR-MG-04, NFR-MG-07, NFR-EN-12
# trace: NFR-OM-19
"""IT-094〜IT-103 on ENV-01 itself (docker compose project mc-it-nfr:
app = gunicorn, db = PostgreSQL 16.16).

Operation tests (6章 運用テスト), migration rehearsal (7章 移行リハーサ
ル with VDC-04) and the configuration checks that need the running
containers. Expected values come from
docs/requirements/non_functional_requirements.md.
"""

from __future__ import annotations

import json
import re
import secrets
import time
from importlib import metadata
from pathlib import Path

import pytest

from tests.integration import _vdc
from tests.integration._env01 import URL, Env01, base_compose_args, write_artifact
from tests.integration._helpers import Http

REPO = Path(__file__).resolve().parents[3]
SEED_BUYER = ("buyer02@example.test", "Kounyu2027Two")
SEED_ADMIN = ("admin01@example.test", "Kanri2027Alpha")


# trace: NFR-EN-01
@pytest.fixture(scope="module")
def nfr_env():
    env = Env01(base_compose_args(), "mc-it-nfr")
    try:
        env.build_and_up()
        yield env
    finally:
        env.down()


# trace: NFR-MG-04, NFR-OM-11
def _login(email, password) -> Http:
    client = Http(URL)
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status == 200, response
    client.token = response.json()["token"]
    return client


# trace: NFR-MG-04, NFR-PF-10
def _seed_and_order(env: Env01) -> int:
    seed = env.exec_app(
        "python", "manage.py", "load_initial_data", "seed/initial_data.json", "--reset"
    )
    assert seed.returncode == 0, seed.stderr
    buyer = _login(*SEED_BUYER)
    products = Http(URL).get("/api/products", query={"keyword": "ふきん"}).json()["results"]
    sku_id = (
        Http(URL).get(f"/api/products/{products[0]['product_id']}").json()["skus"][0]["sku_id"]
    )
    assert buyer.post("/api/cart/items", json={"sku_id": sku_id, "quantity": 1}).status == 200
    order = buyer.post(
        "/api/orders",
        json={
            "recipient_name": "移行 確認",
            "postal_code": "1000001",
            "prefecture_code": "13",
            "address1": "住所",
            "address2": "",
            "phone": "0300000000",
        },
    )
    assert order.status == 201, order
    assert (
        buyer.post("/api/cart/items", json={"sku_id": sku_id, "quantity": 1}).status == 200
    )  # an active cart remains
    return order.json()["order_id"]


# trace: NFR-MG-02, NFR-MG-04
def _counts(env: Env01) -> dict:
    sql = """select 'users', count(*) from mc_user
             union all select 'suppliers', count(*) from mc_supplier
             union all select 'categories', count(*) from mc_category
             union all select 'products', count(*) from mc_product
             union all select 'skus', count(*) from mc_sku
             union all select 'orders', count(*) from mc_order
             union all select 'order_items', count(*) from mc_order_item
             union all select 'carts', count(*) from mc_cart
             union all select 'cart_items', count(*) from mc_cart_item
             union all select 'audit', count(*) from mc_audit_log;"""
    return {row[0]: int(row[1]) for row in env.psql(sql)}


# trace: NFR-PF-10, NFR-MG-02
def _reported_counts(stdout: str) -> dict:
    labels = {
        "利用者": "users",
        "仕入先": "suppliers",
        "商品分類": "categories",
        "商品": "products",
        "在庫単位": "skus",
        "クーポン": "coupons",
    }
    found = {}
    for label, value in re.findall(r"^\s*(\S+)：(\d+)件", stdout, re.M):
        if label in labels:
            found[labels[label]] = int(value)
    return found


# trace: NFR-EN-01
def test_it_094_python_312(nfr_env):
    dockerfile = (REPO / "app" / "Dockerfile").read_text(encoding="utf-8")
    assert re.search(r"^FROM python:3\.12\.\d+", dockerfile, re.M)
    version = nfr_env.exec_app("python", "--version")
    assert version.returncode == 0 and re.match(r"Python 3\.12\.\d+$", version.stdout.strip()), (
        version.stdout
    )


# trace: NFR-EN-02
def test_it_095_postgresql_16(nfr_env):
    assert re.search(
        r"image: postgres:16\.\d+", (REPO / "compose.yaml").read_text(encoding="utf-8")
    )
    server = nfr_env.scalar("show server_version;")
    assert re.match(r"16\.\d+", server), server
    vendor = nfr_env.exec_app(
        "python",
        "manage.py",
        "shell",
        "-c",
        "from django.db import connection; print(connection.vendor)",
    )
    assert vendor.returncode == 0 and vendor.stdout.strip().splitlines()[-1] == "postgresql", (
        vendor.stdout
    )


# trace: NFR-OM-11
class Ops:
    """Requests with a known X-Request-ID per operation (LOG-01/02/03/06
    correlation)."""

    def __init__(self, tag):
        self.tag = tag
        self.ids: dict[str, str] = {}

    def __call__(self, name, client, method, path, expect, **kw):
        request_id = f"om11-{self.tag}-{name}"
        self.ids[name] = request_id
        headers = {**kw.pop("headers", {}), "X-Request-ID": request_id}
        response = client.request(method, path, headers=headers, **kw)
        assert response.status == expect, (name, response)
        return response


# trace: NFR-OM-11
def test_it_097_logs_01_to_07_after_all_functions(nfr_env):
    tag = secrets.token_hex(3)
    seed = nfr_env.exec_app(
        "python", "manage.py", "load_initial_data", "seed/initial_data.json", "--reset"
    )
    assert seed.returncode == 0, seed.stderr
    ops = Ops(tag)
    anon = Http(URL)
    # the seed coupon welcome10 is valid in 2027: fix the system time
    # (NFR-OM-06 (1)) as test_it_env01 does
    assert (
        anon.request(
            "PUT", "/api/test-support/clock", json={"now": "2027-04-10T10:00:00+09:00"}
        ).status
        == 200
    )
    email, password = f"om11.{tag}@example.test", f"Om11{tag}pw"
    register = {
        "email": email,
        "password": password,
        "password_confirmation": password,
        "name": f"運用{tag}",
    }
    ops("FR-001", anon, "POST", "/api/users", 201, json=register)
    ops("FR-001-input-error", anon, "POST", "/api/users", 400, json={**register, "email": "bad"})
    ops(
        "FR-002-failure",
        anon,
        "POST",
        "/api/auth/login",
        401,
        json={"email": email, "password": password + "x"},
    )
    login = ops(
        "FR-002", anon, "POST", "/api/auth/login", 200, json={"email": email, "password": password}
    )
    buyer = Http(URL, token=login.json()["token"])
    ops("FR-004", buyer, "GET", "/api/auth/me", 200)
    ops("FR-010", anon, "GET", "/api/categories", 200)
    found = ops("FR-011", anon, "GET", "/api/products", 200, query={"keyword": "ふきん"}).json()[
        "results"
    ]
    detail = ops("FR-012", anon, "GET", f"/api/products/{found[0]['product_id']}", 200).json()
    sku_id = detail["skus"][0]["sku_id"]
    ops("FR-020", buyer, "GET", "/api/cart", 200)
    cart = ops(
        "FR-021", buyer, "POST", "/api/cart/items", 200, json={"sku_id": sku_id, "quantity": 2}
    ).json()
    ops(
        "FR-021-business-error",
        buyer,
        "POST",
        "/api/cart/items",
        409,
        json={"sku_id": sku_id, "quantity": 9},
    )
    item_id = cart["items"][0]["cart_item_id"]
    ops("FR-022", buyer, "PATCH", f"/api/cart/items/{item_id}", 200, json={"quantity": 1})
    mug = Http(URL).get("/api/products", query={"keyword": "マグ"}).json()["results"][0]
    mug_sku = Http(URL).get(f"/api/products/{mug['product_id']}").json()["skus"][0]["sku_id"]
    extra = buyer.post("/api/cart/items", json={"sku_id": mug_sku, "quantity": 1}).json()
    extra_id = [i for i in extra["items"] if i["sku_id"] == mug_sku][0]["cart_item_id"]
    ops("FR-023", buyer, "DELETE", f"/api/cart/items/{extra_id}", 200)
    ops("FR-024", buyer, "POST", "/api/cart/coupon", 200, json={"coupon_code": "welcome10"})
    ops("FR-025", buyer, "DELETE", "/api/cart/coupon", 200)
    shipping = {
        "recipient_name": f"運用{tag}",
        "postal_code": "1000001",
        "prefecture_code": "13",
        "address1": "住所",
        "address2": "",
        "phone": "0300000000",
    }
    order = ops("FR-030", buyer, "POST", "/api/orders", 201, json=shipping).json()
    oid = order["order_id"]
    ops(
        "FR-031-declined",
        buyer,
        "POST",
        f"/api/orders/{oid}/payment",
        409,
        json={"instruction": "decline"},
    )
    assert (
        Http(URL)
        .request("PUT", "/api/test-support/payment-mock", json={"mode": "unreachable"})
        .status
        == 200
    )
    ops("FR-031-service-error", buyer, "POST", f"/api/orders/{oid}/payment", 502, json={})
    assert (
        Http(URL).request("PUT", "/api/test-support/payment-mock", json={"mode": "normal"}).status
        == 200
    )
    ops(
        "FR-031", buyer, "POST", f"/api/orders/{oid}/payment", 200, json={"instruction": "approve"}
    )
    ops("FR-032", buyer, "GET", "/api/orders", 200)
    ops("FR-033", buyer, "GET", f"/api/orders/{oid}", 200)
    admin = _login(*SEED_ADMIN)
    ops("auth-error", anon, "GET", "/api/cart", 401)
    ops("permission-error", buyer, "GET", "/api/admin/skus", 403)
    ops("not-found", buyer, "GET", "/api/orders/999999999", 404)
    ops("FR-040", admin, "GET", "/api/admin/skus", 200)
    ops("FR-041", admin, "GET", "/api/admin/orders", 200, query={"buyer_email": email})
    ops("FR-042", admin, "GET", f"/api/admin/orders/{oid}", 200)
    ops(
        "FR-043",
        admin,
        "POST",
        f"/api/admin/orders/{oid}/shipment",
        200,
        json={"tracking_number": "TRK-OM11"},
    )
    ops("FR-044", admin, "POST", f"/api/admin/orders/{oid}/delivery", 200)
    buyer.post("/api/cart/items", json={"sku_id": sku_id, "quantity": 1})
    second = buyer.post("/api/orders", json=shipping).json()["order_id"]
    ops("FR-034", buyer, "POST", f"/api/orders/{second}/cancel", 200)
    buyer.post("/api/cart/items", json={"sku_id": sku_id, "quantity": 1})
    third = buyer.post("/api/orders", json=shipping).json()["order_id"]
    ops("FR-045", admin, "POST", f"/api/admin/orders/{third}/cancel", 200)
    buyer.post("/api/cart/items", json={"sku_id": sku_id, "quantity": 1})
    assert (
        Http(URL)
        .request("PUT", "/api/test-support/failures", json={"order_placement": True})
        .status
        == 200
    )
    ops("system-error", buyer, "POST", "/api/orders", 500, json=shipping)
    assert (
        Http(URL)
        .request("PUT", "/api/test-support/failures", json={"order_placement": False})
        .status
        == 200
    )
    assert nfr_env("stop", "db", timeout=180).returncode == 0
    try:
        ops("db-connection-lost", anon, "GET", "/api/categories", 500)
    finally:
        assert nfr_env("start", "db", timeout=180).returncode == 0
        nfr_env.wait_ready()
    for _ in range(30):
        if Http(URL).get("/api/categories").status == 200:
            break
        time.sleep(2)
    ops("FR-003", buyer, "POST", "/api/auth/logout", 204)
    assert Http(URL).request("DELETE", "/api/test-support/state").status == 200
    good, good_seconds = nfr_env.load_definition(
        {"suppliers": [{"code": f"OM11-{tag}".upper(), "name": "運用仕入先"}]}, reset=False
    )
    bad, _ = nfr_env.load_definition(
        {
            "users": [
                {
                    "email": f"om11.bad.{tag}@example.test",
                    "password": "x",
                    "name": f"違反{tag}",
                    "role": "buyer",
                }
            ]
        },
        reset=False,
    )
    assert good.returncode == 0 and bad.returncode == 1
    time.sleep(1)
    entries = []
    for line in nfr_env.logs():
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict):
            entries.append(value)
    by_id = {
        name: [e for e in entries if e.get("request_id") == rid] for name, rid in ops.ids.items()
    }
    problems: dict[str, list] = {}

    def problem(log_id, text):
        problems.setdefault(log_id, []).append(text)

    for name, rows in by_id.items():
        access = [e for e in rows if e.get("event") == "access"]
        if len(access) != 1:
            problem("LOG-03", f"{name}: access entries {len(access)}")
            continue
        a = access[0]
        missing = [
            k
            for k in (
                "timestamp",
                "level",
                "request_id",
                "method",
                "path",
                "status",
                "duration_ms",
            )
            if k not in a
        ]
        if (
            missing
            or not str(a.get("timestamp", "")).endswith("+09:00")
            or "?" in a.get("path", "")
        ):
            problem("LOG-03", f"{name}: {missing or a}")
        if name not in (
            "FR-001",
            "FR-001-input-error",
            "FR-002-failure",
            "FR-002",
            "FR-010",
            "FR-011",
            "FR-012",
            "auth-error",
            "db-connection-lost",
        ) and not a.get("user_id"):
            problem("LOG-03", f"{name}: user_id missing for a logged-in request")
        app = [e for e in rows if e.get("logger") == "minicommerce.app"]
        success_op = (
            name.startswith("FR-")
            and "error" not in name
            and name not in ("FR-002-failure", "FR-031-declined")
        )
        if success_op:
            # LOG-01 出力契機: 処理の開始・終了時（処理名と結果）
            if len(app) < 2:
                problem("LOG-01", f"{name}: start/end entries {[e.get('event') for e in app]}")
        if name in (
            "FR-001-input-error",
            "FR-021-business-error",
            "FR-002-failure",
            "FR-031-declined",
            "auth-error",
            "permission-error",
            "not-found",
        ):
            if not [
                e
                for e in app
                if e.get("error_kind") or e.get("result") == "failure" or e.get("error_code")
            ]:
                problem("LOG-01", f"{name}: no entry with the error kind")
            error_op = True
        else:
            error_op = False
        if success_op or error_op:
            # LOG-01 内容: 日時・重要度・要求の識別子・
            # 利用者（ログイン時）・処理名と結果（業務エラー時は
            # エラーの種類）, at the start and at the end of the
            # process.
            starts = [e for e in app if e.get("event") == "process_start"]
            ends = [e for e in app if e.get("event") == "process_end"]
            if not starts or not ends:
                problem("LOG-01", f"{name}: process_start {len(starts)} / end {len(ends)}")
                continue
            for entry in (*starts, *ends):
                if (
                    not str(entry.get("timestamp", "")).endswith("+09:00")
                    or not entry.get("level")
                    or entry.get("request_id") != ops.ids[name]
                    or not entry.get("process")
                ):
                    problem("LOG-01", f"{name}: items missing {entry}")
            logged_in = name not in (
                "FR-001",
                "FR-001-input-error",
                "FR-002-failure",
                "FR-002",
                "FR-010",
                "FR-011",
                "FR-012",
                "auth-error",
            )
            if logged_in and not starts[0].get("user_id"):
                problem("LOG-01", f"{name}: user missing at the start {starts[0]}")
            if logged_in and name != "FR-003" and not ends[-1].get("user_id"):
                problem("LOG-01", f"{name}: user missing at the end {ends[-1]}")
            if success_op and any(e.get("result") != "success" for e in ends):
                problem("LOG-01", f"{name}: result {[e.get('result') for e in ends]}")
            if error_op and not [
                e for e in ends if e.get("result") == "failure" and e.get("error_kind")
            ]:
                problem("LOG-01", f"{name}: no failure result with the error kind {ends}")
    for name in ("system-error", "db-connection-lost", "FR-031-service-error"):
        errors = [e for e in by_id[name] if e.get("level") == "ERROR"]
        if not errors or not all(e.get("error_kind") and e.get("request_id") for e in errors):
            problem("LOG-02", f"{name}: {errors}")
        if name != "FR-031-service-error" and not all(
            e.get("exception_type") and e.get("location") for e in errors
        ):
            problem("LOG-02", f"{name}: exception type / location missing {errors}")
    for name in ("FR-031", "FR-031-service-error"):
        sent = [e for e in by_id[name] if e.get("event") == "payment_request_sent"]
        received = [e for e in by_id[name] if e.get("event") == "payment_response_received"]
        need = ("timestamp", "request_id", "order_number", "amount", "currency")
        if (
            len(sent) != 1
            or len(received) != 1
            or not all(k in sent[0] for k in need)
            or not all(k in received[0] for k in (*need, "result", "duration_ms"))
        ):
            problem("LOG-06", f"{name}: sent={sent} received={received}")
        elif name == "FR-031" and not received[0].get("transaction_reference"):
            problem("LOG-06", f"{name}: transaction_reference missing on approval")
    audit = nfr_env.psql("""select event_type, coalesce(user_id::text, ''), result,
                                   occurred_at::text, coalesce(detail, '')
                            from mc_audit_log order by id;""")
    events = [row[0] for row in audit]
    for needed in ("login_success", "login_failure", "logout", "initial_data_load"):
        if needed not in events:
            problem("LOG-04", f"{needed} not recorded")
    loads = [row for row in audit if row[0] == "initial_data_load"]
    if not ({"success", "failure"} <= {row[2] for row in loads}) or any(row[1] for row in loads):
        problem("LOG-04", f"initial_data_load rows {loads}")
    if not all(row[4] for row in loads):
        problem("LOG-04", "initial_data_load detail (counts) missing")
    job_lines = [
        json.loads(line)
        for line in (good.stdout + good.stderr + bad.stdout + bad.stderr).splitlines()
        if line.startswith("{") and '"minicommerce.job"' in line
    ]
    success = [
        e for e in job_lines if e.get("result") == "success" and isinstance(e.get("counts"), dict)
    ]
    failure = [e for e in job_lines if e.get("result") == "failure" and e.get("violations")]
    if not success or not failure:
        problem("LOG-05", f"job log entries {job_lines}")
    elif any(
        f"om11.bad.{tag}" in json.dumps(e, ensure_ascii=False)
        or f"違反{tag}" in json.dumps(e, ensure_ascii=False)
        for e in failure
    ):
        problem("LOG-05", "violation entry contains a value")
    history = nfr_env.psql(f"""select h.from_status, h.to_status, h.changed_at::text, h.actor_role
                               from mc_order_status_history h where h.order_id = {oid}
                               order by h.id;""")
    transitions = [(row[0], row[1]) for row in history]
    if transitions != [
        ("", "created"),
        ("created", "paid"),
        ("paid", "shipped"),
        ("shipped", "delivered"),
    ] or not all(row[2] and row[3] for row in history):
        problem("LOG-07", f"order {oid}: {history}")
    write_artifact(
        "om11",
        "it-097-log-check.json",
        {
            "request_ids": ops.ids,
            "problems": problems,
            "app_events_by_operation": {
                k: [e.get("event") for e in v if e.get("logger") == "minicommerce.app"]
                for k, v in by_id.items()
            },
        },
    )
    assert problems == {}, problems


# trace: NFR-PF-10
def test_it_098_vdc04_load_within_60_seconds(nfr_env):
    _seed_and_order(nfr_env)
    document = _vdc.vdc04()
    result, seconds = nfr_env.load_definition(document, reset=True)
    assert result.returncode == 0, result.stderr
    assert _reported_counts(result.stdout) == {
        "users": 7,
        "suppliers": 20,
        "categories": 30,
        "products": 300,
        "skus": 800,
        "coupons": 0,
    }, result.stdout
    write_artifact(
        "migration",
        "it-098-pf10.json",
        {"seconds": round(seconds, 2), "rows": 1157, "stdout": result.stdout},
    )
    assert seconds <= 60, seconds


# trace: NFR-MG-02, NFR-MG-08
def test_it_099_rehearsal_count_and_content_match(nfr_env):
    document = _vdc.vdc04()
    result, _ = nfr_env.load_definition(document, reset=True)
    assert result.returncode == 0, result.stderr
    expected = {
        key: len(document.get(key, []))
        for key in ("users", "suppliers", "categories", "products", "skus", "coupons")
    }
    assert _reported_counts(result.stdout) == expected, (result.stdout, expected)
    db_keys = {
        "users": {r[0] for r in nfr_env.psql("select email from mc_user;")},
        "suppliers": {r[0] for r in nfr_env.psql("select code from mc_supplier;")},
        "categories": {r[0] for r in nfr_env.psql("select code from mc_category;")},
        "products": {r[0] for r in nfr_env.psql("select code from mc_product;")},
        "skus": {r[0] for r in nfr_env.psql("select sku from mc_sku;")},
    }
    defined = {
        "users": {r["email"] for r in document["users"]},
        "suppliers": {r["code"] for r in document["suppliers"]},
        "categories": {r["code"] for r in document["categories"]},
        "products": {r["code"] for r in document["products"]},
        "skus": {r["sku"] for r in document["skus"]},
    }
    missing = {k: sorted(defined[k] - db_keys[k])[:5] for k in defined if defined[k] - db_keys[k]}
    assert missing == {} and all(len(db_keys[k]) == len(defined[k]) for k in defined), missing


# trace: NFR-MG-03
def test_it_100_all_seven_administrators_can_log_in(nfr_env):
    document = _vdc.vdc04()
    result, _ = nfr_env.load_definition(document, reset=True)
    assert result.returncode == 0, result.stderr
    admins = [u for u in document["users"] if u["role"] == "admin"]
    assert len(admins) == 7
    for user in admins:
        api = Http(URL).post(
            "/api/auth/login", json={"email": user["email"], "password": user["password"]}
        )
        assert api.status == 200 and api.json()["user"]["role"] == "admin", (user["email"], api)
        screen = Http(URL)
        response = screen.submit(
            "/login", "/login", {"email": user["email"], "password": user["password"]}
        )
        assert response.status == 302 and response.location.startswith("/admin/orders"), (
            user["email"],
            response,
        )


# trace: NFR-MG-04
def test_it_101_one_shot_load_with_reset(nfr_env):
    _seed_and_order(nfr_env)
    before_audit = {r[0] for r in nfr_env.psql("select id from mc_audit_log;")}
    before = _counts(nfr_env)
    assert before["orders"] >= 1 and before["cart_items"] >= 1
    document = _vdc.vdc04()
    result, _ = nfr_env.load_definition(document, reset=True)
    assert result.returncode == 0, result.stderr
    after = _counts(nfr_env)
    assert (after["orders"], after["order_items"], after["carts"], after["cart_items"]) == (
        0,
        0,
        0,
        0,
    ), after
    assert (
        after["users"],
        after["suppliers"],
        after["categories"],
        after["products"],
        after["skus"],
    ) == (7, 20, 30, 300, 800)
    after_audit = {r[0] for r in nfr_env.psql("select id from mc_audit_log;")}
    assert before_audit <= after_audit and len(after_audit) == len(before_audit) + 1, (
        len(before_audit),
        len(after_audit),
    )


# trace: NFR-MG-07
def test_it_102_failed_load_changes_nothing_and_fixed_rerun_succeeds(nfr_env):
    _seed_and_order(nfr_env)
    before = _counts(nfr_env)
    document = _vdc.vdc04()
    broken = json.loads(json.dumps(document))
    broken["skus"][10]["product_code"] = (
        "MG-P9999"  # violation: reference to a product that does not exist
    )
    started = time.monotonic()
    failed, _ = nfr_env.load_definition(broken, reset=True)
    assert failed.returncode == 1, failed.stdout
    assert "在庫単位 11行目" in failed.stderr and "何も" in failed.stderr, failed.stderr
    assert "MG-P9999" not in failed.stderr
    after_failure = _counts(nfr_env)
    assert {k: v for k, v in after_failure.items() if k != "audit"} == {
        k: v for k, v in before.items() if k != "audit"
    }
    fixed, _ = nfr_env.load_definition(document, reset=True)
    elapsed = time.monotonic() - started
    assert fixed.returncode == 0, fixed.stderr
    final = _counts(nfr_env)
    assert (
        final["users"],
        final["suppliers"],
        final["categories"],
        final["products"],
        final["skus"],
        final["orders"],
    ) == (7, 20, 30, 300, 800, 0), final
    write_artifact(
        "migration", "it-102-mg07.json", {"failure_to_rerun_seconds": round(elapsed, 2)}
    )
    assert elapsed <= 3600, elapsed


# trace: NFR-EN-12
def test_it_103_dependency_licenses(nfr_env):
    script = r"""
import json, re
from importlib import metadata
names = []
for line in open("requirements.txt", encoding="utf-8"):
    line = line.split("#", 1)[0].strip()
    if "==" in line:
        names.append((line.split("==", 1)[0].split("[", 1)[0].strip(), ";" in line))
out = {}
for name, conditional in names:
    try:
        meta = metadata.metadata(name)
    except metadata.PackageNotFoundError:
        out[name] = {"installed": False, "conditional": conditional}
        continue
    out[name] = {"installed": True, "license_expression": meta.get("License-Expression"),
                 "license": (meta.get("License") or "")[:200],
                 "classifiers": [c for c in meta.get_all("Classifier") or []
                                 if c.startswith("License ::")]}
print(json.dumps(out))
"""
    result = nfr_env.exec_app("python", "-c", script)
    assert result.returncode == 0, result.stderr
    found = json.loads(result.stdout.strip().splitlines()[-1])
    for name, info in list(found.items()):
        if not info["installed"] and info["conditional"]:
            # Windows-only pins: the test environment has them installed
            meta = metadata.metadata(name)
            found[name] = {
                "installed": "host",
                "license_expression": meta.get("License-Expression"),
                "license": (meta.get("License") or "")[:200],
                "classifiers": [
                    c for c in meta.get_all("Classifier") or [] if c.startswith("License ::")
                ],
            }
    identified, problems = {}, []
    for name, info in found.items():
        text = " ".join(
            [
                info.get("license_expression") or "",
                info.get("license") or "",
                *info.get("classifiers", []),
            ]
        )
        if not info.get("installed"):
            problems.append(f"{name}: not installed")
        elif re.search(r"AGPL|Affero", text, re.I):
            problems.append(f"{name}: AGPL ({text[:80]})")
        elif not re.search(r"[A-Za-z]", text) or re.fullmatch(
            r"\s*(UNKNOWN|License ::\s*Other/Proprietary License)?\s*", text
        ):
            problems.append(f"{name}: license unknown")
        else:
            identified[name] = text[:120]
    write_artifact(
        "licenses", "it-103-licenses.json", {"packages": found, "identified": identified}
    )
    assert len(found) >= 20 and problems == [], problems


# trace: NFR-OM-19
def test_it_096_dev_runbook_items_and_procedure(nfr_env):
    readme = (REPO / "app" / "README.md").read_text(encoding="utf-8")
    items = {
        "環境ごとの設定（秘密情報を含む）の作成": r"\.env\.example.*\.env|DJANGO_SECRET_KEY",
        "環境の構築": r"docker compose build",
        "起動": r"docker compose up -d",
        "停止": r"docker compose down",
        "データベースの初期化": r"migrate|down -v|--reset",
        "初期データ一括投入": r"load_initial_data",
        "自動テスト": r"pytest",
        "静的解析": r"ruff check",
    }
    missing = [name for name, pattern in items.items() if not re.search(pattern, readme, re.S)]
    assert missing == [], missing
    example = (REPO / ".env.example").read_text(encoding="utf-8")
    values = dict(re.findall(r"^([A-Z_]+)=(.*)$", example, re.M))
    assert {"MC_ENVIRONMENT", "DJANGO_SECRET_KEY", "MC_DB_USER", "MC_DB_PASSWORD"} <= set(
        values
    ), values
    assert (
        values["DJANGO_SECRET_KEY"] == "" and values["MC_DB_PASSWORD"] == ""
    )  # no secret value in the example
    steps = {}
    for name, command in (
        ("migrate", ["python", "manage.py", "migrate"]),
        (
            "load_initial_data",
            ["python", "manage.py", "load_initial_data", "seed/initial_data.json", "--reset"],
        ),
        ("ruff", ["ruff", "check", "."]),
    ):
        result = nfr_env.exec_app(*command, timeout=900)
        steps[name] = result.returncode
    assert steps == {"migrate": 0, "load_initial_data": 0, "ruff": 0}, steps
    assert Http(URL).get("/").status == 200
    down = nfr_env("down", timeout=300)  # README: 停止
    assert down.returncode == 0, down.stderr
    up = nfr_env("up", "-d", timeout=900)  # README: 起動（1回の操作）
    assert up.returncode == 0, up.stderr
    nfr_env.wait_ready()
    page = Http(URL).get("/")
    assert page.status == 200 and "商品一覧" in page.text
