# trace: NFR-OM-05, NFR-OM-04, NFR-OM-06, NFR-OM-01, NFR-OM-18
# trace: NFR-SC-06, NFR-SC-10, FR-060, FR-001, FR-002, FR-003, FR-011
# trace: FR-012, FR-020, FR-021, FR-024, FR-026, FR-030, FR-031, FR-032
# trace: FR-033, FR-041, FR-042, FR-043, FR-044
"""Integration cases on ENV-01 itself (docker compose: gunicorn app +
PostgreSQL 16.16).

IT-066 start-up and seed command, IT-067 business flow on gunicorn,
IT-068 / IT-069 / IT-072 logs, IT-071 (database stopped) internal
information. The stack uses a dedicated compose project and a throw-away
environment file (run_integration.py) and is removed with `docker
compose down -v` afterwards.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
import tempfile
import time
from pathlib import Path

import pytest

from tests.integration._helpers import UI44, Http, csrf_post, visible_text

URL = os.environ.get("MC_IT_ENV01_URL", "http://127.0.0.1:8000")
CLOCK = "2027-04-10T10:00:00+09:00"
SEED_ADMIN = ("admin01@example.test", "Kanri2027Alpha")
SEED_BUYER = ("buyer02@example.test", "Kounyu2027Two")
INTERNAL_MARKERS = (
    "Traceback",
    'File "',
    ".py",
    "SELECT ",
    "psycopg",
    "OperationalError",
    "django",
    "/app/",
    "gunicorn",
    "Python",
)


# trace: NFR-OM-05
def _run(args, timeout=600, stdin=None) -> subprocess.CompletedProcess:
    return subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        input=stdin,
    )


# trace: NFR-OM-05
def _wait_ready(timeout=240) -> float:
    started = time.monotonic()
    while time.monotonic() - started < timeout:
        try:
            if Http(URL, timeout=5).get("/").status == 200:
                return time.monotonic() - started
        except OSError:
            pass
        time.sleep(2)
    raise AssertionError("ENV-01 did not answer within the start-up limit")


# trace: NFR-OM-05
@pytest.fixture(scope="module")
def env01(compose_args):
    _run([*compose_args, "down", "-v", "--remove-orphans"], timeout=300)
    build = _run([*compose_args, "build"], timeout=1800)
    assert build.returncode == 0, build.stderr[-3000:]
    up = _run([*compose_args, "up", "-d"], timeout=900)
    state = {"compose": compose_args, "up": up, "ready_after": None}
    try:
        yield state
    finally:
        logs = _run(
            [*compose_args, "logs", "--no-color", "--no-log-prefix", "--timestamps", "app"],
            timeout=120,
        )
        target = (
            Path(os.environ.get("MC_IT_ENV01_LOG_DIR", tempfile.gettempdir()))
            / "mc-it-env01-app.log"
        )
        target.write_text(logs.stdout + logs.stderr, encoding="utf-8")
        _run([*compose_args, "down", "-v", "--remove-orphans"], timeout=300)


# trace: NFR-SC-06
def _logs(env01) -> list[str]:
    result = _run([*env01["compose"], "logs", "--no-color", "--no-log-prefix", "app"], timeout=120)
    assert result.returncode == 0, result.stderr
    return (result.stdout + result.stderr).splitlines()


# trace: NFR-OM-01
def _json_lines(lines):
    parsed = []
    for line in lines:
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict):
            parsed.append(value)
    return parsed


# trace: FR-002
def _login(email, password) -> Http:
    client = Http(URL)
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status == 200, response
    client.token = response.json()["token"]
    return client


# trace: NFR-OM-06
def _clock(value=CLOCK):
    response = Http(URL).request("PUT", "/api/test-support/clock", json={"now": value})
    assert response.status == 200, response


# trace: NFR-OM-05, FR-060, NFR-OM-04
def test_it_066_env01_single_start_and_seed(env01):
    assert env01["up"].returncode == 0, env01["up"].stderr
    env01["ready_after"] = _wait_ready()
    page = Http(URL).get("/")
    assert page.status == 200 and UI44 in visible_text(page.text)
    seed = _run(
        [
            *env01["compose"],
            "exec",
            "-T",
            "app",
            "python",
            "manage.py",
            "load_initial_data",
            "seed/initial_data.json",
            "--reset",
        ],
        timeout=300,
    )
    assert seed.returncode == 0, seed.stderr
    assert "利用者：4件" in seed.stdout and "在庫単位：7件" in seed.stdout
    products = Http(URL).get("/api/products").json()
    assert products["total_count"] == 5
    assert "ステンレスマグ" in visible_text(Http(URL).get("/").text)


# The flow also asserts FR-031, FR-032, FR-033, FR-041, FR-042, FR-043
# and FR-044 (file header trace; the definition trace below is one line
# of at most 72 columns).
# trace: FR-001,FR-002,FR-011,FR-012,FR-020,FR-021,FR-024,FR-026,FR-030
def test_it_067_env01_business_flow_on_gunicorn(env01):
    _clock()
    email = f"e2e.{secrets.token_hex(3)}@example.test"
    register = Http(URL).post(
        "/api/users",
        json={
            "email": email,
            "password": "Flow2027abc",
            "password_confirmation": "Flow2027abc",
            "name": "通し 太郎",
        },
    )
    assert register.status == 201, register
    buyer = _login(email, "Flow2027abc")
    assert len(Http(URL).get("/api/categories").json()) == 7
    found = Http(URL).get("/api/products", query={"keyword": "マグ"}).json()["results"]
    mug = [p for p in found if p["product_code"] == "HM-0101"][0]
    detail = Http(URL).get(f"/api/products/{mug['product_id']}").json()
    blue = [s for s in detail["skus"] if s["sku"] == "MUG-001-BL"][0]
    pan_product = [
        p
        for p in Http(URL).get("/api/products", query={"keyword": "フライパン"}).json()["results"]
    ][0]
    pan = Http(URL).get(f"/api/products/{pan_product['product_id']}").json()["skus"][0]
    assert (
        buyer.post("/api/cart/items", json={"sku_id": blue["sku_id"], "quantity": 2}).status == 200
    )
    assert (
        buyer.post("/api/cart/items", json={"sku_id": pan["sku_id"], "quantity": 1}).status == 200
    )
    cart = buyer.post("/api/cart/coupon", json={"coupon_code": "welcome10"})
    assert cart.status == 200, cart
    amounts = cart.json()["amounts"]
    assert (
        amounts["subtotal"],
        amounts["discount_amount"],
        amounts["discounted_subtotal"],
        amounts["shipping_fee"],
        amounts["tax"],
        amounts["total"],
    ) == (7999, 799, 7200, 0, 720, 7920)
    order = buyer.post(
        "/api/orders",
        json={
            "recipient_name": "通し 太郎",
            "postal_code": "100-0001",
            "prefecture_code": "13",
            "address1": "千代田区千代田1-1",
            "address2": "",
            "phone": "03-0000-0000",
        },
    )
    assert order.status == 201 and order.json()["amounts"]["total"] == 7920, order
    oid = order.json()["order_id"]
    paid = buyer.post(f"/api/orders/{oid}/payment", json={"instruction": "approve"})
    assert paid.status == 200 and paid.json()["status"] == "paid"
    admin = _login(*SEED_ADMIN)
    listed = admin.get("/api/admin/orders", query={"buyer_email": email}).json()["results"]
    assert [row["order_id"] for row in listed] == [oid]
    shipped = admin.post(f"/api/admin/orders/{oid}/shipment", json={"tracking_number": "TRK-0001"})
    assert shipped.status == 200 and shipped.json()["status"] == "shipped"
    delivered = admin.post(f"/api/admin/orders/{oid}/delivery")
    assert delivered.status == 200 and delivered.json()["status"] == "delivered"
    history = buyer.get("/api/orders").json()
    assert [row["order_id"] for row in history["results"]] == [oid]
    final = buyer.get(f"/api/orders/{oid}").json()
    assert [h["to_status"] for h in final["status_history"]] == [
        "created",
        "paid",
        "shipped",
        "delivered",
    ]
    stock = {
        row["sku"]: row["stock_quantity"] for row in admin.get("/api/admin/skus").json()["results"]
    }
    assert stock["MUG-001-BL"] == 18 and stock["PAN-001-26"] == 4
    assert admin.get(f"/api/admin/orders/{oid}").json()["payments"][0]["result"] == "approved"


# trace: NFR-SC-06, FR-001, FR-002, FR-003, FR-030, FR-041, FR-060
def test_it_068_env01_logs_contain_no_secrets(env01):
    _clock()
    tag = secrets.token_hex(4)
    email, password, name = f"log.{tag}@example.test", f"Pw{tag}Zz9", f"ログ{tag}"
    address1, address2, phone, postal = (
        f"住所{tag}",
        f"建物{tag}",
        "090" + str(secrets.randbelow(10**8)).zfill(8),
        "7" + str(secrets.randbelow(10**6)).zfill(6),
    )
    keyword = f"kw{tag}"
    assert (
        Http(URL)
        .post(
            "/api/users",
            json={
                "email": email,
                "password": password,
                "password_confirmation": password,
                "name": name,
            },
        )
        .status
        == 201
    )
    assert (
        Http(URL).post("/api/auth/login", json={"email": email, "password": password + "x"}).status
        == 401
    )
    buyer = _login(email, password)
    token = buyer.token
    assert buyer.get("/api/auth/me").status == 200
    assert Http(URL).get("/api/products", query={"keyword": keyword}).status == 200
    assert Http(URL).get("/", query={"keyword": keyword}).status == 200
    products = Http(URL).get("/api/products", query={"keyword": "ふきん"}).json()["results"]
    # CLO-002-WH (綿ふきん) has stock in the seed; BOX-001-M (the newest
    # product) is defined with stock 0.
    sku_id = (
        Http(URL).get(f"/api/products/{products[0]['product_id']}").json()["skus"][0]["sku_id"]
    )
    assert buyer.post("/api/cart/items", json={"sku_id": sku_id, "quantity": 1}).status == 200
    order = buyer.post(
        "/api/orders",
        json={
            "recipient_name": name,
            "postal_code": postal,
            "prefecture_code": "13",
            "address1": address1,
            "address2": address2,
            "phone": phone,
        },
    )
    assert order.status == 201, order
    assert buyer.post(f"/api/orders/{order.json()['order_id']}/payment", json={}).status == 200
    admin = _login(*SEED_ADMIN)
    assert admin.get("/api/admin/orders", query={"buyer_email": email}).status == 200
    screen = Http(URL)
    assert screen.submit("/login", "/login", {"email": email, "password": password}).status == 302
    assert screen.get("/orders").status == 200
    attack = screen.post(
        "/cart/coupon/apply", form={"coupon_code": "X"}, headers={"Origin": "http://evil.example"}
    )
    assert attack.status == 403
    assert csrf_post(screen, "/logout", {}).status == 302
    admin_screen = Http(URL)
    assert (
        admin_screen.submit(
            "/login", "/login", {"email": SEED_ADMIN[0], "password": SEED_ADMIN[1]}
        ).status
        == 302
    )
    assert admin_screen.get("/admin/orders", query={"buyer_email": email}).status == 200
    assert buyer.post("/api/auth/logout").status == 204
    # Step "不正Host": a request whose Host header is not allowed is
    # rejected (django.security.DisallowedHost). The response code of
    # the rejection is not defined by the requirements / case definition
    # (the screen path answers with SCR-901); only "rejected, not
    # processed" and the security log output are judged.
    bad_host = Http(URL).get("/", headers={"Host": f"evil-{tag}.example"})
    assert bad_host.status >= 400, bad_host
    definition = {
        "users": [
            {
                "email": f"load.{tag}@example.test",
                "password": f"Ld{tag}Pw9",
                "name": f"投入{tag}",
                "role": "buyer",
            }
        ]
    }
    bad = {
        "users": [
            {
                "email": f"fail.{tag}@example.test",
                "password": "x",
                "name": f"失敗{tag}",
                "role": "buyer",
            }
        ]
    }
    outputs = []
    for document in (definition, bad):
        with tempfile.NamedTemporaryFile(
            "w", suffix=".json", delete=False, encoding="utf-8"
        ) as handle:
            json.dump(document, handle, ensure_ascii=False)
        assert (
            _run([*env01["compose"], "cp", handle.name, "app:/tmp/definition.json"]).returncode
            == 0
        )
        os.unlink(handle.name)
        result = _run(
            [
                *env01["compose"],
                "exec",
                "-T",
                "app",
                "python",
                "manage.py",
                "load_initial_data",
                "/tmp/definition.json",
            ]
        )
        outputs.append(result.stdout + result.stderr)
    lines = _logs(env01)
    joined = "\n".join(lines)
    assert any('"logger": "django.security.csrf"' in line for line in lines), (
        "django.security output not captured"
    )
    assert any('"logger": "django.security.DisallowedHost"' in line for line in lines), (
        "DisallowedHost not captured"
    )
    # NFR-SC-06 検証方法: every value used in this test is searched in
    # all log lines -- including the screen login states (sessionid of
    # the buyer and the administrator), the administrator's Web API
    # login state and the seed administrator's e-mail address /
    # password.
    screen_sessions = sorted(
        {
            header.split(";", 1)[0].split("=", 1)[1]
            for client in (screen, admin_screen)
            for header in client.set_cookie_headers
            if header.startswith("sessionid=")
            and header.split(";", 1)[0] not in ("sessionid=", 'sessionid=""')
        }
    )
    assert len(screen_sessions) >= 2, screen_sessions
    secrets_used = [
        email,
        password,
        name,
        address1,
        address2,
        phone,
        postal,
        keyword,
        token,
        admin.token,
        *screen_sessions,
        SEED_ADMIN[0],
        SEED_ADMIN[1],
        f"load.{tag}@example.test",
        f"Ld{tag}Pw9",
        f"投入{tag}",
        f"fail.{tag}@example.test",
        f"失敗{tag}",
        email.split("@")[0],
    ]
    leaked = [value for value in secrets_used if value in joined]
    assert leaked == [], leaked
    for output in outputs:
        for value in (
            f"load.{tag}@example.test",
            f"Ld{tag}Pw9",
            f"投入{tag}",
            f"fail.{tag}@example.test",
            f"失敗{tag}",
        ):
            assert value not in output, value


# trace: NFR-OM-01, NFR-OM-18
def test_it_069_env01_log_format_and_request_id(env01):
    _clock()
    buyer = _login(*SEED_BUYER)
    products = Http(URL).get("/api/products", query={"keyword": "ふきん"}).json()["results"]
    sku_id = (
        Http(URL).get(f"/api/products/{products[0]['product_id']}").json()["skus"][0]["sku_id"]
    )
    assert buyer.post("/api/cart/items", json={"sku_id": sku_id, "quantity": 1}).status == 200
    oid = buyer.post(
        "/api/orders",
        json={
            "recipient_name": "形式 確認",
            "postal_code": "1000001",
            "prefecture_code": "13",
            "address1": "住所",
            "address2": "",
            "phone": "0300000000",
        },
    ).json()["order_id"]
    request_id = f"it-trace-{secrets.token_hex(6)}"
    paid = buyer.post(f"/api/orders/{oid}/payment", json={}, headers={"X-Request-ID": request_id})
    assert paid.status == 200 and paid.header("X-Request-ID") == request_id
    generated = Http(URL).get("/api/categories", query={"x": "secret-query"})
    generated_id = generated.header("X-Request-ID")
    assert generated_id and generated_id != request_id
    time.sleep(1)
    lines = _logs(env01)
    parsed = _json_lines(lines)
    non_json = [line for line in lines if line.strip() and not line.lstrip().startswith("{")]
    allowed = re.compile(
        r"^(\[\d{4}-\d{2}-\d{2} [^\]]+\] \[\d+\] \[(INFO|WARNING)\] |"
        r"Operations to perform:|  Apply all migrations|"
        r"Running migrations:|  Applying |  No migrations to apply)"
    )
    assert [line for line in non_json if not allowed.match(line)] == []
    access = [p for p in parsed if p.get("event") == "access"]
    assert access
    for entry in access:
        for key in ("timestamp", "level", "request_id", "method", "path", "status", "duration_ms"):
            assert key in entry, (key, entry)
        assert entry["timestamp"].endswith("+09:00") and "?" not in entry["path"]
    traced = [p for p in parsed if p.get("request_id") == request_id]
    events = {p.get("event") for p in traced}
    assert {"access", "payment_request_sent", "payment_response_received"} <= events, events
    assert all(p.get("user_id") for p in traced if p.get("event") == "access")
    assert any(p.get("request_id") == generated_id and p.get("event") == "access" for p in parsed)
    assert "secret-query" not in "\n".join(lines)


# trace: NFR-OM-18
def test_it_072_env01_trace_error_logs_by_request_id(env01):
    _clock()
    buyer = _login(*SEED_BUYER)
    products = Http(URL).get("/api/products", query={"keyword": "ふきん"}).json()["results"]
    sku_id = (
        Http(URL).get(f"/api/products/{products[0]['product_id']}").json()["skus"][0]["sku_id"]
    )
    assert buyer.post("/api/cart/items", json={"sku_id": sku_id, "quantity": 1}).status == 200
    failure = Http(URL).request(
        "PUT", "/api/test-support/failures", json={"order_placement": True}
    )
    assert failure.status == 200
    system_id = f"it-syserr-{secrets.token_hex(6)}"
    response = buyer.post(
        "/api/orders",
        json={
            "recipient_name": "障害 確認",
            "postal_code": "1000001",
            "prefecture_code": "13",
            "address1": "住所",
            "address2": "",
            "phone": "0300000000",
        },
        headers={"X-Request-ID": system_id},
    )
    assert response.status == 500
    Http(URL).request("PUT", "/api/test-support/failures", json={"order_placement": False})
    oid = buyer.post(
        "/api/orders",
        json={
            "recipient_name": "障害 確認",
            "postal_code": "1000001",
            "prefecture_code": "13",
            "address1": "住所",
            "address2": "",
            "phone": "0300000000",
        },
    ).json()["order_id"]
    assert (
        Http(URL)
        .request("PUT", "/api/test-support/payment-mock", json={"mode": "unreachable"})
        .status
        == 200
    )
    payment_id = f"it-payerr-{secrets.token_hex(6)}"
    response = buyer.post(
        f"/api/orders/{oid}/payment", json={}, headers={"X-Request-ID": payment_id}
    )
    assert response.status == 502
    assert Http(URL).request("DELETE", "/api/test-support/state").status == 200
    time.sleep(1)
    parsed = _json_lines(_logs(env01))
    system = [p for p in parsed if p.get("request_id") == system_id]
    assert {"access"} <= {p.get("event") for p in system}
    errors = [p for p in system if p.get("level") == "ERROR"]
    assert errors and all(p.get("exception_type") and p.get("location") for p in errors), system
    assert all("障害 確認" not in json.dumps(p, ensure_ascii=False) for p in system)
    payment = [p for p in parsed if p.get("request_id") == payment_id]
    assert {
        "access",
        "payment_request_sent",
        "payment_response_received",
        "payment_service_error",
    } <= {p.get("event") for p in payment}, payment
    assert any(
        p.get("result") == "error"
        for p in payment
        if p.get("event") == "payment_response_received"
    )


# trace: NFR-SC-10
def test_it_071_internal_info_when_database_stopped(env01):
    stop = _run([*env01["compose"], "stop", "db"], timeout=180)
    assert stop.returncode == 0, stop.stderr
    try:
        # requests that need the database: system error only (API:
        # INTERNAL_ERROR, screen: SCR-901 system error).
        for path, kind in (
            ("/api/products", "api"),
            ("/api/categories", "api"),
            ("/", "screen"),
            ("/products/1", "screen"),
        ):
            response = Http(URL, timeout=60).get(path)
            assert response.status == 500, (path, response)
            for marker in INTERNAL_MARKERS:
                assert marker not in response.text, (path, marker)
            if kind == "api":
                assert response.code == "INTERNAL_ERROR"
            else:
                assert "システムエラー" in visible_text(response.text)
        # the login screen does not read the database: whatever it
        # answers, no internal information (NFR-SC-10).
        response = Http(URL, timeout=60).get("/login")
        assert response.status in (200, 500), response
        for marker in INTERNAL_MARKERS:
            assert marker not in response.text, ("/login", marker)
    finally:
        start = _run([*env01["compose"], "start", "db"], timeout=180)
        assert start.returncode == 0, start.stderr
