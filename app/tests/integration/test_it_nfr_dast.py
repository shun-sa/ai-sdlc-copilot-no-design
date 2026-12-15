# trace: NFR-SC-29, NFR-SC-21, NFR-LG-07
"""IT-119 / IT-120: dynamic vulnerability diagnosis of ENV-01 (8章
NFR-SC-29) and the 8.2 counter-measures.

The diagnosis tool (NCN-07: chosen by the test plan) is OWASP ZAP in a
local container (image pinned by digest, -silent: no unsolicited
outbound requests). Every screen and every Web API of ENV-01 (project
mc-it-dast, test states disabled = production-like configuration) is
requested through the ZAP proxy as visitor, buyer and administrator;
then the passive results are collected and an active scan is run on
everything recorded.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

from tests.integration._env01 import Env01, base_compose_args, run, write_artifact
from tests.integration._helpers import Http

REPO = Path(__file__).resolve().parents[3]
ZAP_IMAGE = (
    "zaproxy/zap-stable@sha256:d0fa70b1d435b883ed66ab97f8b50a5406dc75e9fbaeef80a8884293c8f9437c"
)
ZAP_NAME = "mc-it-zap"
ZAP_API = "http://127.0.0.1:8090"
TARGET = "http://app:8000"
OVERRIDE = 'services:\n  app:\n    environment:\n      MC_TEST_HOOKS_ENABLED: "false"\n'
SEED_BUYER = ("buyer02@example.test", "Kounyu2027Two")
SEED_ADMIN = ("admin01@example.test", "Kanri2027Alpha")


# trace: NFR-SC-29
def zap(path: str, **params) -> dict:
    url = f"{ZAP_API}{path}?{urllib.parse.urlencode(params)}"
    with urllib.request.urlopen(url, timeout=120) as response:  # noqa: S310 - local diagnosis tool only
        return json.loads(response.read().decode("utf-8"))


# trace: NFR-SC-29
class ProxiedHttp(Http):
    """Http client whose requests go through the ZAP proxy to
    http://app:8000 (absolute-form request target)."""

    def __init__(self):
        super().__init__("http://127.0.0.1:8090", timeout=120)
        self.base = TARGET

    def request(
        self,
        method,
        path,
        json=None,
        form=None,
        headers=None,
        query=None,
        raw_body=None,
        cookies=True,
    ):
        absolute = path if path.startswith("http") else TARGET + path
        absolute = urllib.parse.quote(
            absolute, safe=":/?&=%#+@,;"
        )  # non-ASCII query values (e.g. keyword=マグ)
        return super().request(
            method,
            absolute,
            json=json,
            form=form,
            headers={"Host": "app:8000", **(headers or {})},
            query=query,
            raw_body=raw_body,
            cookies=cookies,
        )


# trace: NFR-SC-29
def _login(email, password) -> ProxiedHttp:
    client = ProxiedHttp()
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status == 200, response
    client.token = response.json()["token"]
    return client


# trace: NFR-SC-29
def _screen(email, password) -> ProxiedHttp:
    client = ProxiedHttp()
    response = client.submit("/login", "/login", {"email": email, "password": password})
    assert response.status == 302, response
    return client


# trace: NFR-SC-29
def _drive_all_requests() -> dict:
    """Visitor / buyer / administrator requests to every screen and
    every Web API (recorded by ZAP)."""
    seen = []
    anon = ProxiedHttp()
    for path in (
        "/",
        "/?keyword=マグ&sort=price_asc",
        "/signup",
        "/login",
        "/api/categories",
        "/api/products",
        "/api/products?keyword=マグ&sort=name&page=1",
    ):
        seen.append((path, anon.get(path).status))
    product = anon.get("/api/products", query={"keyword": "マグ"}).json()["results"][0]
    detail = anon.get(f"/api/products/{product['product_id']}").json()
    sku = detail["skus"][0]["sku_id"]
    seen.append(
        (
            f"/products/{product['product_id']}",
            anon.get(f"/products/{product['product_id']}").status,
        )
    )
    email = f"dast.{int(time.time())}@example.test"
    seen.append(
        (
            "POST /api/users",
            anon.post(
                "/api/users",
                json={
                    "email": email,
                    "password": "Dast2027abc",
                    "password_confirmation": "Dast2027abc",
                    "name": "診断 太郎",
                },
            ).status,
        )
    )
    signup = ProxiedHttp().submit(
        "/signup",
        "/signup",
        {
            "email": "s" + email,
            "password": "Dast2027abc",
            "password_confirmation": "Dast2027abc",
            "name": "診断 花子",
        },
    )
    seen.append(("POST /signup", signup.status))
    buyer = _login(email, "Dast2027abc")
    for method, path, body in (
        ("GET", "/api/auth/me", None),
        ("GET", "/api/cart", None),
        ("POST", "/api/cart/items", {"sku_id": sku, "quantity": 2}),
    ):
        seen.append((f"{method} {path}", buyer.request(method, path, json=body).status))
    cart = buyer.get("/api/cart").json()
    item = cart["items"][0]["cart_item_id"]
    seen += [
        ("PATCH item", buyer.patch(f"/api/cart/items/{item}", json={"quantity": 3}).status),
        ("POST coupon", buyer.post("/api/cart/coupon", json={"coupon_code": "welcome10"}).status),
        ("DELETE coupon", buyer.delete("/api/cart/coupon").status),
    ]
    shipping = {
        "recipient_name": "診断 太郎",
        "postal_code": "1000001",
        "prefecture_code": "13",
        "address1": "千代田1-1",
        "address2": "",
        "phone": "0312345678",
    }
    order = buyer.post("/api/orders", json=shipping).json()["order_id"]
    seen += [
        ("POST order", 201),
        (
            "payment",
            buyer.post(f"/api/orders/{order}/payment", json={"instruction": "approve"}).status,
        ),
        ("GET orders", buyer.get("/api/orders").status),
        ("GET order", buyer.get(f"/api/orders/{order}").status),
    ]
    buyer.post("/api/cart/items", json={"sku_id": sku, "quantity": 1})
    other = buyer.post("/api/orders", json=shipping).json()["order_id"]
    seen.append(("cancel", buyer.post(f"/api/orders/{other}/cancel").status))
    buyer.post("/api/cart/items", json={"sku_id": sku, "quantity": 1})
    buyer.post("/api/cart/items", json={"sku_id": detail["skus"][-1]["sku_id"], "quantity": 1})
    item = buyer.get("/api/cart").json()["items"][-1]["cart_item_id"]
    seen.append(("DELETE item", buyer.delete(f"/api/cart/items/{item}").status))
    admin = _login(*SEED_ADMIN)
    buyer.post("/api/cart/items", json={"sku_id": sku, "quantity": 1})
    pending_response = buyer.post("/api/orders", json=shipping)
    assert pending_response.status == 201, pending_response
    pending = pending_response.json()["order_id"]
    for method, path, body in (
        ("GET", "/api/admin/skus", None),
        ("GET", "/api/admin/skus?sku=MUG&low_stock_only=true", None),
        ("GET", "/api/admin/orders", None),
        ("GET", "/api/admin/orders?buyer_email=dast&status=paid&ordered_from=2026-01-01", None),
        ("GET", f"/api/admin/orders/{order}", None),
        ("POST", f"/api/admin/orders/{order}/shipment", {"tracking_number": "DAST-1"}),
        ("POST", f"/api/admin/orders/{order}/delivery", None),
        ("POST", f"/api/admin/orders/{pending}/cancel", None),
    ):
        seen.append((f"{method} {path}", admin.request(method, path, json=body).status))
    # screens as a buyer (every form submitted once)
    screen = _screen(*SEED_BUYER)
    pid = product["product_id"]
    screen.submit(
        f"/products/{pid}", f"/products/{pid}/add-to-cart", {"sku_id": str(sku), "quantity": "1"}
    )
    cart_page = screen.get("/cart").text
    actions = re.findall(r'action="(/cart/items/\d+/quantity)"', cart_page)
    if actions:
        screen.submit("/cart", actions[0], {"quantity": "2"})
    screen.submit("/cart", "/cart/coupon/apply", {"coupon_code": "welcome10"})
    if (
        'action="/cart/coupon/remove"' in screen.get("/cart").text
    ):  # seed coupon is valid only in 2027 (real clock here)
        screen.submit("/cart", "/cart/coupon/remove", {})
    placed = screen.submit("/checkout", "/checkout", shipping)
    oid = re.search(r"/orders/(\d+)/complete", placed.location or "").group(1)
    for path in (
        f"/orders/{oid}/complete",
        f"/orders/{oid}/payment",
        "/orders",
        f"/orders/{oid}",
        "/admin/skus",
    ):
        seen.append((path, screen.get(path).status))
    screen.submit(f"/orders/{oid}/payment", f"/orders/{oid}/payment", {"instruction": "approve"})
    screen.submit(
        f"/products/{pid}", f"/products/{pid}/add-to-cart", {"sku_id": str(sku), "quantity": "1"}
    )
    deletes = re.findall(r'action="(/cart/items/\d+/delete)"', screen.get("/cart").text)
    if deletes:
        screen.submit("/cart", deletes[0], {})
    screen.submit(
        f"/products/{pid}", f"/products/{pid}/add-to-cart", {"sku_id": str(sku), "quantity": "1"}
    )
    second = re.search(
        r"/orders/(\d+)/complete", screen.submit("/checkout", "/checkout", shipping).location or ""
    ).group(1)
    screen.submit(f"/orders/{second}", f"/orders/{second}/cancel", {})
    admin_screen = _screen(*SEED_ADMIN)
    for path in (
        "/admin/skus",
        "/admin/skus?product_name=マグ&low_stock_only=false",
        "/admin/orders",
        "/admin/orders?status=paid&buyer_email=buyer",
        f"/admin/orders/{oid}",
        "/cart",
    ):
        seen.append((path, admin_screen.get(path).status))
    admin_screen.submit(
        f"/admin/orders/{oid}", f"/admin/orders/{oid}/ship", {"tracking_number": "DAST-2"}
    )
    admin_screen.submit(f"/admin/orders/{oid}", f"/admin/orders/{oid}/deliver", {})
    screen.submit(
        f"/products/{pid}", f"/products/{pid}/add-to-cart", {"sku_id": str(sku), "quantity": "1"}
    )
    third = re.search(
        r"/orders/(\d+)/complete", screen.submit("/checkout", "/checkout", shipping).location or ""
    ).group(1)
    admin_screen.submit(f"/admin/orders/{third}", f"/admin/orders/{third}/cancel", {})
    seen += [
        ("unknown api", anon.get("/api/unknown").status),
        ("unknown screen", anon.get("/unknown").status),
        ("other's order", ProxiedHttp().get("/orders/1").status),
    ]
    return {"requests": seen, "buyer_email": email}


# trace: NFR-SC-29
@pytest.fixture(scope="module")
def dast():
    env = Env01(base_compose_args(), "mc-it-dast", OVERRIDE)
    run(["docker", "rm", "-f", "-v", ZAP_NAME])
    try:
        env.build_and_up()
        seed = env.exec_app(
            "python", "manage.py", "load_initial_data", "seed/initial_data.json", "--reset"
        )
        assert seed.returncode == 0, seed.stderr
        network = f"{env.project}_default"
        started = run(
            [
                "docker",
                "run",
                "-d",
                "--name",
                ZAP_NAME,
                "--network",
                network,
                "-p",
                "127.0.0.1:8090:8090",
                ZAP_IMAGE,
                "zap.sh",
                "-daemon",
                "-silent",
                "-host",
                "0.0.0.0",
                "-port",
                "8090",
                "-config",
                "api.disablekey=true",
                "-config",
                "api.addrs.addr.name=.*",
                "-config",
                "api.addrs.addr.regex=true",
                "-config",
                "connection.timeoutInSecs=60",
            ]
        )
        assert started.returncode == 0, started.stderr
        deadline = time.monotonic() + 300
        version = None
        while time.monotonic() < deadline:
            try:
                version = zap("/JSON/core/view/version/")["version"]
                break
            except OSError:
                time.sleep(3)
        assert version, "ZAP did not start"
        zap("/JSON/acsrf/action/addOptionToken/", String="form_token")
        traffic = _drive_all_requests()
        while int(zap("/JSON/pscan/view/recordsToScan/")["recordsToScan"]) > 0:
            time.sleep(2)
        urls = zap("/JSON/core/view/urls/", baseurl=TARGET)["urls"]
        for pattern in (r".*logout.*",):
            zap("/JSON/ascan/action/excludeFromScan/", regex=pattern)
        zap("/JSON/ascan/action/setOptionThreadPerHost/", Integer="4")
        zap("/JSON/ascan/action/setOptionMaxScanDurationInMins/", Integer="120")
        scan_started = time.monotonic()
        scan_id = zap(
            "/JSON/ascan/action/scan/", url=TARGET + "/", recurse="true", inScopeOnly="false"
        )["scan"]
        while int(zap("/JSON/ascan/view/status/", scanId=scan_id)["status"]) < 100:
            time.sleep(15)
        scan_seconds = round(time.monotonic() - scan_started)
        while int(zap("/JSON/pscan/view/recordsToScan/")["recordsToScan"]) > 0:
            time.sleep(2)
        alerts = zap("/JSON/alert/view/alerts/", baseurl=TARGET, start="0", count="100000")[
            "alerts"
        ]
        scanned = zap("/JSON/ascan/view/messagesIds/", scanId=scan_id).get("messagesIds", [])
        with urllib.request.urlopen(
            f"{ZAP_API}/OTHER/core/other/htmlreport/", timeout=300
        ) as response:  # noqa: S310
            html = response.read()
        summary = {
            "zap_version": version,
            "image": ZAP_IMAGE,
            "target": TARGET,
            "urls_recorded": len(urls),
            "active_scan_requests": len(scanned),
            "active_scan_seconds": scan_seconds,
            "driven_requests": traffic["requests"],
        }
        path = write_artifact(
            "dast", "zap-alerts.json", {"summary": summary, "urls": urls, "alerts": alerts}
        )
        path.with_name("zap-report.html").write_bytes(html)
        yield {"summary": summary, "alerts": alerts, "urls": urls}
    finally:
        run(["docker", "rm", "-f", "-v", ZAP_NAME])
        env.down()


# trace: NFR-SC-29
def _grouped(alerts: list, risks: set[str]) -> dict:
    groups = {}
    for alert in alerts:
        if alert.get("risk") in risks and alert.get("confidence") != "False Positive":
            key = (alert["risk"], alert["alert"], alert.get("cweid"), alert.get("pluginId"))
            groups.setdefault(key, []).append(alert["url"])
    return {" | ".join(map(str, k)): sorted(set(v))[:10] for k, v in groups.items()}


# trace: NFR-SC-29
def _verify_path_traversal(alert: dict) -> dict:
    """Re-sends file-access payloads to the flagged parameter: no file
    content may appear in any response."""
    parsed = urllib.parse.urlparse(alert["url"])
    query = dict(urllib.parse.parse_qsl(parsed.query))
    admin = Http("http://127.0.0.1:8000")
    login = admin.post("/api/auth/login", json={"email": SEED_ADMIN[0], "password": SEED_ADMIN[1]})
    admin.token = login.json()["token"] if login.status == 200 else None
    markers = re.compile(
        r"root:x:0:0|\[fonts\]|\[extensions\]|<web-app|PATH=|HOSTNAME=|DJANGO_SECRET_KEY", re.I
    )
    checks = []
    for payload in (
        alert.get("attack") or "",
        "../../../../../../etc/passwd",
        "/etc/passwd",
        "..\\..\\..\\windows\\win.ini",
        "WEB-INF/web.xml",
        "/proc/self/environ",
        "file:///etc/passwd",
    ):
        response = admin.get(parsed.path, query={**query, alert["param"]: payload})
        checks.append(
            {
                "payload": payload,
                "status": response.status,
                "file_content": bool(markers.search(response.text)),
                "results": (response.json().get("results") if response.status == 200 else None)
                == [],
            }
        )
    return {
        "checks": checks,
        "confirmed_false_positive": all(not c["file_content"] for c in checks)
        and not alert.get("evidence")
        and alert.get("attack") == parsed.path.rsplit("/", 1)[-1],
    }


# trace: NFR-SC-29, NFR-SC-21
def _triage(alerts: list) -> tuple[list, list]:
    """Diagnosis review of the tool findings: only findings proven not
    to be vulnerabilities are set aside."""
    counted, reviewed = [], []
    for alert in alerts:
        if alert.get("alert") == "HTTP Only Site":
            reviewed.append(
                {
                    **{k: alert.get(k) for k in ("risk", "alert", "url", "pluginId")},
                    "reason": "ENV-01 は HTTP を許容（NFR-SC-02、DIF-08）。"
                    "本番設定の HTTPS 強制は IT-089 で確認、TLS 版は ENV-02（IT-142）",
                }
            )
            continue
        if (
            alert.get("pluginId") == "6"
            and alert.get("confidence") == "Low"
            and not alert.get("evidence")
        ):
            verification = _verify_path_traversal(alert)
            if verification["confirmed_false_positive"]:
                reviewed.append(
                    {
                        **{
                            k: alert.get(k)
                            for k in ("risk", "alert", "url", "param", "attack", "pluginId")
                        },
                        "reason": "ZAP の『URL のファイル名をパラメータへ代入』推定"
                        "（確度 Low・証跡なし）。パラメータは在庫単位の"
                        "SKU 前方一致検索（DB 照会）で、"
                        "ファイル参照の攻撃値でもファイル内容は返らない",
                        "verification": verification,
                    }
                )
                continue
        counted.append(alert)
    return counted, reviewed


# trace: NFR-SC-29
def test_it_119_dynamic_diagnosis_no_high_findings(dast):
    summary = dast["summary"]
    assert summary["urls_recorded"] >= 40 and summary["active_scan_requests"] > 1000, summary
    paths = {urllib.parse.urlparse(u).path for u in dast["urls"]}
    for needed in (
        "/",
        "/signup",
        "/login",
        "/cart",
        "/checkout",
        "/orders",
        "/admin/skus",
        "/admin/orders",
        "/api/categories",
        "/api/products",
        "/api/cart",
        "/api/cart/items",
        "/api/orders",
        "/api/admin/skus",
        "/api/admin/orders",
        "/api/auth/login",
        "/api/auth/me",
        "/api/users",
    ):
        assert needed in paths, needed
    counted, reviewed = _triage(dast["alerts"])
    write_artifact(
        "dast",
        "it-119-triage.json",
        {
            "reviewed_not_vulnerabilities": reviewed,
            "counted_by_risk": {
                r: sum(1 for a in counted if a["risk"] == r)
                for r in ("High", "Medium", "Low", "Informational")
            },
        },
    )
    high = _grouped(counted, {"High"})
    assert high == {}, high


# trace: NFR-SC-21, NFR-LG-07
def test_it_120_vulnerability_counter_measures(dast):
    findings = {"dast_medium_or_higher": _grouped(_triage(dast["alerts"])[0], {"High", "Medium"})}
    # VUL-08: production refuses debug output and the test states; the
    # production server is gunicorn.
    refused = {}
    for name, extra in (
        ("DJANGO_DEBUG=true", {"DJANGO_DEBUG": "true"}),
        ("MC_TEST_HOOKS_ENABLED=true", {"MC_TEST_HOOKS_ENABLED": "true"}),
        ("no secret key", {"DJANGO_SECRET_KEY": ""}),
    ):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("MC_", "DJANGO_"))}
        env.update(
            {
                "MC_ENVIRONMENT": "production",
                "DJANGO_SECRET_KEY": "x" * 50,
                "DJANGO_ALLOWED_HOSTS": "example.com",
                "DJANGO_SETTINGS_MODULE": "config.settings",
                **extra,
            }
        )
        result = subprocess.run(
            [sys.executable, "-c", "import django; django.setup()"],
            cwd=REPO / "app",
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        refused[name] = result.returncode != 0 and "ImproperlyConfigured" in result.stderr
    if not all(refused.values()):
        findings["VUL-08 production guards"] = refused
    dockerfile = (REPO / "app" / "Dockerfile").read_text(encoding="utf-8")
    compose = (REPO / "compose.yaml").read_text(encoding="utf-8")
    if "runserver" in dockerfile + compose or "gunicorn" not in dockerfile:
        findings["VUL-08 development server"] = "runserver used / gunicorn missing"
    # internal service (db) published on a non-loopback interface:
    # resolved compose configuration (same reading as IT-083).
    resolved = run([*base_compose_args(), "config", "--format", "json"], timeout=120)
    assert resolved.returncode == 0, resolved.stderr
    db_ports = [
        f"{p.get('host_ip') or '0.0.0.0'}:{p['published']}->{p['target']}"
        for p in json.loads(resolved.stdout)["services"]["db"].get("ports", []) or []
        if p.get("published") and (p.get("host_ip") or "0.0.0.0") != "127.0.0.1"
    ]
    if db_ports:
        findings["VUL-08 internal service reachable (NFR-SC-26)"] = db_ports
    from accounts.validators import password_error

    seed = json.loads((REPO / "app" / "seed" / "initial_data.json").read_text(encoding="utf-8"))
    admins = [u for u in seed["users"] if u["role"] == "admin"]
    if len({u["password"] for u in admins}) != len(admins) or any(
        password_error(u["password"], u["email"]) for u in admins
    ):
        findings["VUL-08 administrator initial passwords"] = "shared or not satisfying NFR-SC-16"
    # VUL-10: versions and sources fixed and reproducible; no external
    # CDN.
    unpinned = [
        line
        for line in (REPO / "app" / "requirements.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#") and "==" not in line
    ]
    if (
        unpinned
        or "@sha256:" not in dockerfile
        or "@sha256:" not in compose
        or "pip check" not in dockerfile
    ):
        findings["VUL-10 reproducibility"] = {"unpinned": unpinned}
    external = [
        f"{p.name}: {m}"
        for p in (REPO / "app" / "web").rglob("*.*")
        if p.suffix in (".html", ".css", ".js")
        for m in re.findall(
            r"(?:src|href|url)\s*[=(]\s*[\"']?(https?://[^\"' )]+)", p.read_text(encoding="utf-8")
        )
    ]
    if external:
        findings["VUL-10 external CDN"] = external
    # VUL-12: no request to user-supplied URLs / hosts (no outbound HTTP
    # client in the Production Code).
    outbound = re.compile(
        r"^\s*(import|from)\s+(urllib\.request|http\.client|requests|httpx|aiohttp|urllib3|socket)\b",
        re.M,
    )
    clients = [
        str(p.relative_to(REPO))
        for p in (REPO / "app").rglob("*.py")
        if "tests" not in p.parts
        and "migrations" not in p.parts
        and outbound.search(p.read_text(encoding="utf-8"))
    ]
    from django.conf import settings

    if clients or settings.MC_PAYMENT_GATEWAY != "payments.mock.MockPaymentGateway":
        findings["VUL-12 outbound requests"] = clients
    write_artifact("dast", "it-120-vul-review.json", findings)
    remaining = {k: v for k, v in findings.items() if v}
    assert remaining == {}, remaining
