# trace: NFR-SC-11, NFR-PF-12, NFR-SC-13, NFR-SC-17, NFR-SC-27
# trace: NFR-SC-28, NFR-LG-04, NFR-LG-10, NFR-AV-08, NFR-MG-05
# trace: NFR-OM-03, NFR-LG-03
"""IT-143, IT-131, IT-144, IT-145, IT-147, IT-148, IT-153, IT-154 and
IT-157〜IT-159 on ENV-01 (round 8 of the AUTOMATION_BLOCKED repair).

* IT-143 (NFR-SC-11): the pinned dependencies (app/requirements.txt)
  and every package installed in the application image (including pip)
  are compared with the public vulnerability database OSV. Only package
  names and versions are sent. This case needs the internet and runs
  only when run_integration.py is given --online-checks (NFR-OM-06:
  the automated tests themselves run without the internet).
* IT-131 / IT-144 / IT-145 / IT-147 / IT-148 / IT-153 / IT-154: the
  rows whose 目標値・検証方法 are 該当なし but whose text states an
  observable behaviour or constraint (定期バッチを持たない, 多要素認証を
  設けない, パスワードの変更・再設定の機能が無い, 送信元単位の要求数
  の制限を行わない, アップロード機能が無い, 法定事項の表示機能を持た
  ない, 実在の決済サービス・外部サービスと接続しない).
* IT-157 / IT-158 / IT-159: the parts of NFR-AV-08, NFR-MG-05 and
  NFR-OM-03 / NFR-LG-03 that can be observed on ENV-01 (the ENV-02
  parts stay in IT-126 / IT-140 / IT-134 / IT-152).

Expected values come from
docs/requirements/non_functional_requirements.md.
"""

from __future__ import annotations

import json
import math
import os
import re
import secrets
import threading
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tests.integration import _vdc
from tests.integration._env01 import URL, Env01, base_compose_args, run, write_artifact
from tests.integration._helpers import JST, Http, visible_text

REPO = Path(__file__).resolve().parents[3]
SEED_BUYER = ("buyer02@example.test", "Kounyu2027Two")
SEED_ADMIN = ("admin01@example.test", "Kanri2027Alpha")
CLOCK = "2027-04-10T10:00:00+09:00"
SHIPPING = {
    "recipient_name": "範囲 確認",
    "postal_code": "1000001",
    "prefecture_code": "13",
    "address1": "千代田1-1",
    "address2": "",
    "phone": "0300000000",
}
OSV = "https://api.osv.dev/v1"
ROUTES_SCRIPT = """
import json, os
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django
django.setup()
from django.apps import apps
from django.conf import settings
from django.db import models
from django.urls import URLResolver, get_resolver


def walk(patterns, prefix=""):
    for pattern in patterns:
        if isinstance(pattern, URLResolver):
            yield from walk(pattern.url_patterns, prefix + str(pattern.pattern))
        else:
            yield prefix + str(pattern.pattern)


print(json.dumps({
    "routes": list(walk(get_resolver().url_patterns)),
    "file_fields": [f"{m._meta.label}.{f.name}" for m in apps.get_models()
                    for f in m._meta.get_fields() if isinstance(f, models.FileField)],
    "parsers": settings.REST_FRAMEWORK.get("DEFAULT_PARSER_CLASSES"),
    "throttles": settings.REST_FRAMEWORK.get("DEFAULT_THROTTLE_CLASSES"),
    "payment_gateway": settings.MC_PAYMENT_GATEWAY,
}))
"""


# trace: NFR-SC-11, NFR-PF-12
@pytest.fixture(scope="module")
def scope_env():
    env = Env01(base_compose_args(), "mc-it-scope")
    try:
        env.build_and_up()
        yield env
    finally:
        env.down()


# trace: NFR-PF-12, NFR-SC-13
def _seed(env: Env01) -> None:
    seed = env.exec_app(
        "python", "manage.py", "load_initial_data", "seed/initial_data.json", "--reset"
    )
    assert seed.returncode == 0, seed.stderr


# trace: NFR-PF-12, NFR-SC-17
def _clock(value: str) -> None:
    response = Http(URL).request("PUT", "/api/test-support/clock", json={"now": value})
    assert response.status == 200, response


# trace: NFR-PF-12, NFR-SC-13
def _login(email: str, password: str) -> Http:
    client = Http(URL)
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status == 200, (email, response)
    client.token = response.json()["token"]
    return client


# trace: NFR-SC-13, NFR-SC-17
def _screen_login(email: str, password: str) -> tuple[Http, object]:
    client = Http(URL)
    response = client.submit("/login", "/login", {"email": email, "password": password})
    return client, response


# trace: NFR-PF-12, NFR-AV-08
def _sku_id(env: Env01, code: str) -> int:
    return int(env.scalar(f"select id from mc_sku where sku = '{code}';"))


# trace: NFR-PF-12, NFR-AV-08
def _order(client: Http, sku_id: int, quantity: int = 1) -> int:
    added = client.post("/api/cart/items", json={"sku_id": sku_id, "quantity": quantity})
    assert added.status == 200, added
    placed = client.post("/api/orders", json=SHIPPING)
    assert placed.status == 201, placed
    return placed.json()["order_id"]


# trace: NFR-SC-13, NFR-SC-17
def _django_facts(env: Env01) -> dict:
    result = env.exec_app("python", "-", stdin=ROUTES_SCRIPT)
    assert result.returncode == 0, result.stderr[-2000:]
    return json.loads(result.stdout.strip().splitlines()[-1])


# trace: NFR-SC-28, NFR-LG-04
def _all_screens(env: Env01) -> dict[str, tuple[int, str]]:
    """HTML of every screen SCR-001〜SCR-010, SCR-101〜SCR-103 and
    SCR-901 on ENV-01 (visitor, buyer and administrator)."""
    _seed(env)
    _clock(CLOCK)
    buyer_api = _login(*SEED_BUYER)
    order_id = _order(buyer_api, _sku_id(env, "MUG-001-BL"))
    assert (
        buyer_api.post(
            "/api/cart/items", json={"sku_id": _sku_id(env, "CLO-002-WH"), "quantity": 1}
        ).status
        == 200
    )
    product_id = env.scalar("select id from mc_product where code = 'HM-0101';")
    visitor = Http(URL)
    buyer, response = _screen_login(*SEED_BUYER)
    assert response.status == 302, response
    admin, response = _screen_login(*SEED_ADMIN)
    assert response.status == 302, response
    plan = [
        ("SCR-001", visitor, "/", 200),
        ("SCR-002", visitor, f"/products/{product_id}", 200),
        ("SCR-003", visitor, "/signup", 200),
        ("SCR-004", visitor, "/login", 200),
        ("SCR-005", buyer, "/cart", 200),
        ("SCR-006", buyer, "/checkout", 200),
        ("SCR-007", buyer, f"/orders/{order_id}/complete", 200),
        ("SCR-008", buyer, f"/orders/{order_id}/payment", 200),
        ("SCR-009", buyer, "/orders", 200),
        ("SCR-010", buyer, f"/orders/{order_id}", 200),
        ("SCR-101", admin, "/admin/skus", 200),
        ("SCR-102", admin, "/admin/orders", 200),
        ("SCR-103", admin, f"/admin/orders/{order_id}", 200),
        ("SCR-901", buyer, "/admin/skus", 403),
    ]
    pages = {}
    for scr, client, path, expected in plan:
        page = client.get(path)
        assert page.status == expected, (scr, path, page)
        pages[scr] = (page.status, page.text)
    return pages


# ------------------------------------------------------------------
# IT-143 NFR-SC-11
# ------------------------------------------------------------------
# trace: NFR-SC-11
def _requirement_pins() -> list[tuple[str, str]]:
    pins = []
    text = (REPO / "app" / "requirements.txt").read_text(encoding="utf-8")
    for line in text.splitlines():
        line = line.split("#", 1)[0].split(";", 1)[0].strip()
        if "==" in line:
            name, version = line.split("==", 1)
            pins.append((name.split("[", 1)[0].strip(), version.strip()))
    return pins


# trace: NFR-SC-11
def _normal(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


# trace: NFR-SC-11
def _osv(path: str, body: dict | None = None) -> dict:
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        f"{OSV}{path}",
        data=data,
        method="POST" if data else "GET",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
        return json.loads(response.read().decode("utf-8"))


# trace: NFR-SC-11
def _roundup(value: float) -> float:
    scaled = round(value * 100000)
    if scaled % 10000 == 0:
        return scaled / 100000.0
    return (math.floor(scaled / 10000) + 1) / 10.0


# trace: NFR-SC-11
def cvss3_base_score(vector: str) -> float:
    """CVSS v3.0 / v3.1 base score (FIRST specification, section 7)."""
    metrics = dict(part.split(":", 1) for part in vector.split("/")[1:])
    changed = metrics["S"] == "C"
    av = {"N": 0.85, "A": 0.62, "L": 0.55, "P": 0.2}[metrics["AV"]]
    ac = {"L": 0.77, "H": 0.44}[metrics["AC"]]
    pr = {
        "N": 0.85,
        "L": 0.68 if changed else 0.62,
        "H": 0.5 if changed else 0.27,
    }[metrics["PR"]]
    ui = {"N": 0.85, "R": 0.62}[metrics["UI"]]
    cia = {"H": 0.56, "L": 0.22, "N": 0.0}
    iss = 1 - ((1 - cia[metrics["C"]]) * (1 - cia[metrics["I"]]) * (1 - cia[metrics["A"]]))
    if changed:
        impact = 7.52 * (iss - 0.029) - 3.25 * (iss - 0.02) ** 15
    else:
        impact = 6.42 * iss
    exploitability = 8.22 * av * ac * pr * ui
    if impact <= 0:
        return 0.0
    if changed:
        return _roundup(min(1.08 * (impact + exploitability), 10))
    return _roundup(min(impact + exploitability, 10))


# trace: NFR-SC-11
def _severity(record: dict) -> dict:
    """Highest CVSS v3 base score of an OSV record, or the GitHub
    advisory severity class when only a CVSS v4 vector is given."""
    scores = [
        cvss3_base_score(item["score"])
        for item in record.get("severity", [])
        if item.get("type") == "CVSS_V3" and item.get("score", "").startswith("CVSS:3")
    ]
    if scores:
        return {"cvss": max(scores), "source": "CVSS_V3", "high": max(scores) >= 7.0}
    label = (record.get("database_specific") or {}).get("severity")
    if label:
        # GitHub advisory classes: HIGH = 7.0〜8.9, CRITICAL = 9.0〜10.0
        return {
            "cvss": None,
            "source": f"GHSA severity {label}",
            "high": label.upper() in ("HIGH", "CRITICAL"),
        }
    return {"cvss": None, "source": None, "high": None}


# trace: NFR-SC-11
def test_it_143_dependencies_have_no_known_cvss7_vulnerabilities(scope_env):
    if os.environ.get("MC_IT_ONLINE_CHECKS") != "1":
        pytest.skip("IT-143 needs the internet (OSV); run with run_integration.py --online-checks")
    pins = _requirement_pins()
    listed = scope_env.exec_app("python", "-m", "pip", "list", "--format=json")
    assert listed.returncode == 0, listed.stderr
    image = [(p["name"], p["version"]) for p in json.loads(listed.stdout)]
    assert any(_normal(name) == "pip" for name, _ in image), image
    packages = sorted({(_normal(n), v) for n, v in [*pins, *image]})
    assert len(pins) >= 20 and {(_normal(n), v) for n, v in pins} <= set(packages)
    # only the package names and versions leave the host
    queries = [
        {"package": {"name": name, "ecosystem": "PyPI"}, "version": version}
        for name, version in packages
    ]
    queried_at = datetime.now(UTC)
    batch = _osv("/querybatch", {"queries": queries})
    results = batch["results"]
    assert len(results) == len(packages), batch
    found, high, unknown = [], [], []
    for (name, version), result in zip(packages, results, strict=True):
        assert "next_page_token" not in result, (name, result)
        for vuln in result.get("vulns", []):
            record = _osv(f"/vulns/{vuln['id']}")
            severity = _severity(record)
            alias_checked = []
            if severity["high"] is None:
                for alias in record.get("aliases", []):
                    if alias.startswith("GHSA-"):
                        alias_checked.append(alias)
                        severity = _severity(_osv(f"/vulns/{alias}"))
                        if severity["high"] is not None:
                            break
            entry = {
                "package": name,
                "version": version,
                "id": vuln["id"],
                "aliases": record.get("aliases", []),
                "summary": record.get("summary"),
                "alias_checked": alias_checked,
                **severity,
            }
            found.append(entry)
            if severity["high"]:
                high.append(entry)
            elif severity["high"] is None:
                unknown.append(entry)
    write_artifact(
        "vulnerability",
        "it-143-osv.json",
        {
            "queried_at_utc": queried_at.isoformat(),
            "queried_at_jst": queried_at.astimezone(JST).isoformat(),
            "endpoint": f"{OSV}/querybatch (details: {OSV}/vulns/<id>)",
            "sent": "package name, version and ecosystem (PyPI) only",
            "package_count": len(packages),
            "packages": [f"{n}=={v}" for n, v in packages],
            "requirements_pins": len(pins),
            "image_packages": len(image),
            "vulnerabilities_found": found,
            "cvss_7_or_higher": high,
            "severity_unknown": unknown,
        },
    )
    assert high == [] and unknown == [], {"cvss>=7.0": high, "unknown": unknown}


# ------------------------------------------------------------------
# IT-131 NFR-PF-12
# ------------------------------------------------------------------
# trace: NFR-PF-12
def _processes(env: Env01, service: str) -> list[str]:
    result = run(["docker", "top", env.container_id(service), "-eo", "pid,args"])
    assert result.returncode == 0, result.stderr
    return [line.split(None, 1)[1] for line in result.stdout.splitlines()[1:] if line.strip()]


# trace: NFR-PF-12
def _row_snapshot(env: Env01) -> dict:
    sql = """select 'order', id::text || '|' || status || '|' || ordered_at::text
               from mc_order
             union all select 'item', id::text || '|' || order_id::text
               from mc_order_item
             union all select 'ship', id::text || '|' || order_id::text
               from mc_shipping_address
             union all select 'payment', id::text || '|' || result
               from mc_payment_record
             union all select 'history', id::text || '|' || to_status
               from mc_order_status_history
             union all select 'audit', id::text || '|' || event_type || '|'
                              || occurred_at::text
               from mc_audit_log;"""
    snapshot: dict[str, set] = {}
    # psql separates the columns with "|": rejoin the parts of a row
    for kind, *value in env.psql(sql):
        snapshot.setdefault(kind, set()).add("|".join(value))
    return snapshot


# trace: NFR-PF-12
def test_it_131_no_periodic_batch_processing(scope_env):
    _seed(scope_env)
    _clock(CLOCK)
    buyer = _login(*SEED_BUYER)
    # an unpaid order (未払い注文の自動キャンセルは対象外) and a paid
    # order with login / logout records
    unpaid = _order(buyer, _sku_id(scope_env, "MUG-001-BL"))
    paid = _order(buyer, _sku_id(scope_env, "CLO-002-WH"))
    assert buyer.post(f"/api/orders/{paid}/payment", json={"instruction": "approve"}).status == 200
    assert buyer.post("/api/auth/logout").status == 204
    # the system time eight years later: the unpaid order is overdue and
    # every record is past its retention period (保存期間経過データの
    # 自動削除は対象外); the application is restarted so that anything
    # started with the process would run within the window
    _clock("2035-04-11T10:00:00+09:00")
    assert scope_env("restart", "app", timeout=300).returncode == 0
    scope_env.wait_ready()
    before = _row_snapshot(scope_env)
    extensions = {row[0] for row in scope_env.psql("select extname from pg_extension;")}
    samples: dict[str, set] = {"app": set(), "db": set()}
    started = time.monotonic()
    while time.monotonic() - started < 130:  # spans two minute boundaries
        for service in samples:
            samples[service] |= set(_processes(scope_env, service))
        time.sleep(10)
    window = time.monotonic() - started
    after = _row_snapshot(scope_env)
    statuses = dict(
        scope_env.psql(f"select id::text, status from mc_order where id in ({unpaid}, {paid});")
    )
    scheduler = re.compile(r"cron|celery|beat|schedul|rq |huey|supercronic|timer", re.I)
    app_other = sorted(p for p in samples["app"] if "gunicorn" not in p)
    db_other = sorted(p for p in samples["db"] if not p.startswith("postgres"))
    write_artifact(
        "scope",
        "it-131-processes.json",
        {
            "window_seconds": round(window, 1),
            "app_processes": sorted(samples["app"]),
            "db_processes": sorted(samples["db"]),
            "extensions": sorted(extensions),
            "orders": statuses,
            "rows": {k: len(v) for k, v in before.items()},
        },
    )
    assert app_other == [] and db_other == [], (app_other, db_other)
    assert not [p for p in samples["app"] | samples["db"] if scheduler.search(p)]
    assert "pg_cron" not in extensions, extensions
    assert statuses == {str(unpaid): "created", str(paid): "paid"}, statuses
    assert after == before, {
        k: sorted(before.get(k, set()) ^ after.get(k, set())) for k in before | after
    }


# ------------------------------------------------------------------
# IT-144 NFR-SC-13 / IT-145 NFR-SC-17
# ------------------------------------------------------------------
# trace: NFR-SC-13
def test_it_144_no_multi_factor_authentication(scope_env):
    _seed(scope_env)
    _clock(CLOCK)
    second_factor = re.compile(
        r"otp|mfa|2fa|two[-_ ]?factor|totp|verification[-_ ]?code|ワンタイム|認証コード|"
        r"多要素|二要素|2段階|二段階",
        re.I,
    )
    for email, password, protected in (
        (*SEED_BUYER, "/api/auth/me"),
        (*SEED_ADMIN, "/api/admin/orders"),
    ):
        response = Http(URL).post("/api/auth/login", json={"email": email, "password": password})
        assert response.status == 200 and response.json().get("token"), response
        assert not second_factor.search(json.dumps(response.json(), ensure_ascii=False))
        api = Http(URL, token=response.json()["token"])
        assert api.get(protected).status == 200, (email, protected)
        screen, login = _screen_login(email, password)
        assert login.status == 302, login
        landed = screen.follow(login)
        assert landed.status == 200 and "ログアウト" in visible_text(landed.text), (
            email,
            login.location,
            landed,
        )
        assert not second_factor.search(visible_text(landed.text))
    login_page = Http(URL).get("/login")
    fields = set(re.findall(r'<input[^>]*name="([^"]+)"', login_page.text))
    assert {"email", "password"} <= fields, fields
    assert not [f for f in fields if second_factor.search(f)], fields
    routes = _django_facts(scope_env)["routes"]
    assert not [r for r in routes if second_factor.search(r)], routes


# trace: NFR-SC-17
def test_it_145_no_password_change_reset_or_expiry(scope_env):
    change = re.compile(
        r"password|passwd|パスワード(の)?(変更|再設定|更新)|パスワードを忘れ|reset", re.I
    )
    facts = _django_facts(scope_env)
    assert not [r for r in facts["routes"] if change.search(r)], facts["routes"]
    pages = {}
    for scr, (_, html) in _all_screens(scope_env).items():
        text = visible_text(html)
        pages[scr] = bool(re.search(r"パスワード(の)?(変更|再設定|更新)|パスワードを忘れ", text))
    assert not any(pages.values()), pages
    # 有効期限・初期パスワードの変更強制を設けない: the seeded
    # administrator's initial password and a member's password are
    # accepted at the end of the operation period (2032-03) and the
    # login leads to the usual screen.
    _seed(scope_env)
    _clock(CLOCK)
    tag = secrets.token_hex(3)
    email, password = f"pw.{tag}@example.test", f"Pw{tag}2027x"
    registered = Http(URL).post(
        "/api/users",
        json={
            "email": email,
            "password": password,
            "password_confirmation": password,
            "name": f"期限{tag}",
        },
    )
    assert registered.status == 201, registered
    results = {}
    for moment in (CLOCK, "2032-03-31T23:00:00+09:00"):
        _clock(moment)
        for user, pw, destination in (
            (SEED_ADMIN[0], SEED_ADMIN[1], "/admin/orders"),
            (email, password, "/"),
        ):
            api = Http(URL).post("/api/auth/login", json={"email": user, "password": pw})
            screen, login = _screen_login(user, pw)
            landed = screen.follow(login)
            results[f"{moment} {user}"] = (api.status, login.status, login.location)
            assert api.status == 200, (moment, user, api)
            assert login.status == 302 and login.location.startswith(destination), (
                moment,
                user,
                login.location,
            )
            assert landed.status == 200 and "ログアウト" in visible_text(landed.text), landed
    write_artifact("scope", "it-145-logins.json", {"logins": results, "screens": pages})


# ------------------------------------------------------------------
# IT-147 NFR-SC-27
# ------------------------------------------------------------------
# trace: NFR-SC-27
def test_it_147_no_request_rate_limit_per_source(scope_env):
    _seed(scope_env)
    _clock(CLOCK)
    statuses: list[tuple[str, int, str | None]] = []
    lock = threading.Lock()

    def burst(path: str, count: int) -> None:
        for _ in range(count):
            response = Http(URL).get(path)
            with lock:
                statuses.append((path, response.status, response.header("Retry-After")))

    threads = [
        threading.Thread(target=burst, args=(path, 30))
        for path in ["/api/products"] * 10 + ["/"] * 4
    ]
    started = time.monotonic()
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(300)
    seconds = time.monotonic() - started
    rejected = [s for s in statuses if s[1] != 200 or s[2]]
    failures = [
        Http(URL)
        .post(
            "/api/auth/login",
            json={"email": SEED_BUYER[0], "password": SEED_BUYER[1] + "x"},
        )
        .status
        for _ in range(30)
    ]
    accepted = Http(URL).post(
        "/api/auth/login", json={"email": SEED_BUYER[0], "password": SEED_BUYER[1]}
    )
    screen_failures = [
        _screen_login(SEED_ADMIN[0], SEED_ADMIN[1] + "x")[1].status for _ in range(10)
    ]
    screen_ok = _screen_login(*SEED_ADMIN)[1]
    write_artifact(
        "scope",
        "it-147-requests.json",
        {
            "requests": len(statuses),
            "seconds": round(seconds, 2),
            "per_second": round(len(statuses) / seconds, 1),
            "rejected": rejected,
            "login_failures": failures,
            "login_after_failures": accepted.status,
            "screen_login_failures": screen_failures,
            "screen_login_after_failures": screen_ok.status,
        },
    )
    assert len(statuses) == 420 and rejected == [], rejected[:5]
    assert failures == [401] * 30 and accepted.status == 200, (failures, accepted)
    # the screen answers a failed login with the login screen and its
    # error message; it is never refused as too many requests
    assert not {429, 503} & set(screen_failures) and screen_ok.status == 302, (
        screen_failures,
        screen_ok,
    )


# ------------------------------------------------------------------
# IT-148 NFR-SC-28 / IT-153 NFR-LG-04
# ------------------------------------------------------------------
# trace: NFR-SC-28
def test_it_148_no_file_upload_function(scope_env):
    pages = _all_screens(scope_env)
    upload = re.compile(r'type\s*=\s*"?file|multipart/form-data', re.I)
    with_upload = {scr: upload.findall(html) for scr, (_, html) in pages.items()}
    assert len(pages) == 14 and not any(with_upload.values()), with_upload
    facts = _django_facts(scope_env)
    assert facts["file_fields"] == [], facts["file_fields"]
    # every Web API that accepts a request body, sent as
    # multipart/form-data with a file part whose content is a random
    # marker: no API may keep it (database or file system)
    buyer = _login(*SEED_BUYER)
    admin = _login(*SEED_ADMIN)
    order_id = scope_env.scalar("select max(id) from mc_order;")
    item_id = scope_env.scalar("select max(id) from mc_cart_item;")
    marker = "mcitupload" + secrets.token_hex(12)
    boundary = "mcit" + secrets.token_hex(8)
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{marker}.txt"\r\n'
        f"Content-Type: text/plain\r\n\r\n{marker}\r\n"
        f"--{boundary}--\r\n"
    ).encode()
    headers = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
    targets = [
        (Http(URL), "POST", "/api/users"),
        (Http(URL), "POST", "/api/auth/login"),
        (buyer, "POST", "/api/cart/items"),
        (buyer, "PATCH", f"/api/cart/items/{item_id}"),
        (buyer, "POST", "/api/cart/coupon"),
        (buyer, "POST", "/api/orders"),
        (buyer, "POST", f"/api/orders/{order_id}/payment"),
        (admin, "POST", f"/api/admin/orders/{order_id}/shipment"),
        (admin, "POST", f"/api/admin/orders/{order_id}/delivery"),
        (admin, "POST", f"/api/admin/orders/{order_id}/cancel"),
        (buyer, "POST", f"/api/orders/{order_id}/cancel"),
    ]
    answers = {}
    for client, method, path in targets:
        response = client.request(method, path, raw_body=body, headers=headers)
        answers[f"{method} {path}"] = response.status
    dump = scope_env(
        "exec",
        "-T",
        "db",
        "sh",
        "-c",
        'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --data-only',
        timeout=300,
    )
    assert dump.returncode == 0, dump.stderr[-2000:]
    stored = scope_env.exec_app(
        "sh",
        "-c",
        f"grep -rl --exclude-dir=.git '{marker}' /app /tmp /home 2>/dev/null; true",
    )
    write_artifact(
        "scope",
        "it-148-upload.json",
        {
            "screens": sorted(pages),
            "file_fields": facts["file_fields"],
            "api": answers,
            "marker_in_database": marker in dump.stdout,
            "marker_in_files": stored.stdout.split(),
        },
    )
    assert marker not in dump.stdout and stored.stdout.split() == [], stored.stdout


# trace: NFR-LG-04
def test_it_153_no_legal_notice_function(scope_env):
    scope = (REPO / "docs/requirements/non_functional_requirements.md").read_text(encoding="utf-8")
    out_of_scope = next(
        line for line in scope.splitlines() if line.startswith("| 本リリースの対象外 |")
    )
    assert "「特定商取引法に基づく表記」の静的ページ（OOS-16）" in out_of_scope
    pages = _all_screens(scope_env)
    notice = re.compile(r"特定商取引|特商法|tokusho|legal|law", re.I)
    shown = {scr: notice.findall(visible_text(html)) for scr, (_, html) in pages.items()}
    links = {
        scr: [h for h in re.findall(r'href="([^"]+)"', html) if notice.search(h)]
        for scr, (_, html) in pages.items()
    }
    routes = [r for r in _django_facts(scope_env)["routes"] if notice.search(r)]
    write_artifact(
        "scope", "it-153-legal-notice.json", {"text": shown, "links": links, "routes": routes}
    )
    assert len(pages) == 14 and not any(shown.values()) and not any(links.values()), (
        shown,
        links,
    )
    assert routes == [], routes


# ------------------------------------------------------------------
# IT-154 NFR-LG-10
# ------------------------------------------------------------------
OFFLINE_FLOW = """
import json, urllib.error, urllib.request
BASE = "http://127.0.0.1:8000"


def call(method, path, body=None, token=None):
    request = urllib.request.Request(
        BASE + path, method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Accept": "application/json",
                 **({"Authorization": "Bearer " + token} if token else {})})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            text = response.read().decode()
            return response.status, json.loads(text) if text else None
    except urllib.error.HTTPError as error:
        text = error.read().decode()
        return error.code, json.loads(text) if text.startswith("{") else text


out = {}
out["clock"] = call("PUT", "/api/test-support/clock",
                    {"now": "2027-04-10T10:00:00+09:00"})[0]
status, login = call("POST", "/api/auth/login",
                     {"email": "buyer02@example.test", "password": "Kounyu2027Two"})
token = login["token"]
_, found = call("GET", "/api/products?keyword=%E3%81%B5%E3%81%8D%E3%82%93")
_, detail = call("GET", "/api/products/%s" % found["results"][0]["product_id"])
sku = detail["skus"][0]["sku_id"]
call("POST", "/api/cart/items", {"sku_id": sku, "quantity": 1}, token)
status, order = call("POST", "/api/orders", {
    "recipient_name": "遮断 確認", "postal_code": "1000001", "prefecture_code": "13",
    "address1": "住所", "address2": "", "phone": "0300000000"}, token)
oid = order["order_id"]
out["order"] = status
out["decline"] = call("POST", "/api/orders/%s/payment" % oid,
                      {"instruction": "decline"}, token)
out["approve"] = call("POST", "/api/orders/%s/payment" % oid,
                      {"instruction": "approve"}, token)
out["detail"] = call("GET", "/api/orders/%s" % oid, None, token)
out["order_id"] = oid
print(json.dumps(out, ensure_ascii=False))
"""

OFFLINE_OVERRIDE = """services:
  app:
    ports: !reset []
networks:
  default:
    internal: true
"""


# trace: NFR-LG-10
def test_it_154_payment_without_any_external_service():
    env = Env01(base_compose_args(), "mc-it-offline", override=OFFLINE_OVERRIDE)
    try:
        env.down()
        build = env("build", timeout=1800)
        assert build.returncode == 0, build.stderr[-3000:]
        up = env("up", "-d", timeout=900)
        assert up.returncode == 0, up.stderr[-3000:]
        ready = None
        for _ in range(90):
            probe = env.exec_app(
                "python",
                "-c",
                "import urllib.request;print(urllib.request.urlopen("
                "'http://127.0.0.1:8000/', timeout=5).status)",
                timeout=60,
            )
            if probe.returncode == 0 and probe.stdout.strip() == "200":
                ready = True
                break
            time.sleep(2)
        assert ready, "ENV-01 (internal network) did not answer"
        routes = env.exec_app("cat", "/proc/net/route").stdout.splitlines()[1:]
        default_routes = [r for r in routes if r.split() and r.split()[1] == "00000000"]
        network = run(
            [
                "docker",
                "network",
                "inspect",
                "mc-it-offline_default",
                "--format",
                "{{.Internal}}",
            ]
        )
        seed = env.exec_app(
            "python", "manage.py", "load_initial_data", "seed/initial_data.json", "--reset"
        )
        assert seed.returncode == 0, seed.stderr
        flow = env.exec_app("python", "-", stdin=OFFLINE_FLOW, timeout=300)
        assert flow.returncode == 0, flow.stderr[-2000:]
        result = json.loads(flow.stdout.strip().splitlines()[-1])
        logs = []
        for line in env.logs():
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if isinstance(entry, dict) and str(entry.get("event") or "").startswith("payment_"):
                logs.append(entry)
        gateway = _django_facts(env)["payment_gateway"]
        payments = env.psql(
            "select result, coalesce(transaction_reference, '') from mc_payment_record"
            f" where order_id = {result['order_id']} order by id;"
        )
    finally:
        env.down()
    write_artifact(
        "scope",
        "it-154-offline-payment.json",
        {
            "network_internal": network.stdout.strip(),
            "default_routes": default_routes,
            "flow": result,
            "payment_records": payments,
            "payment_log": logs,
            "gateway": gateway,
        },
    )
    assert network.stdout.strip() == "true" and default_routes == [], (network, routes)
    assert gateway == "payments.mock.MockPaymentGateway", gateway
    assert result["order"] == 201 and result["decline"][0] == 409, result
    assert result["approve"][0] == 200, result
    assert result["detail"][0] == 200 and result["detail"][1]["status"] == "paid", result
    assert [row[0] for row in payments] == ["declined", "approved"] and payments[1][1], payments
    received = [e for e in logs if e.get("event") == "payment_response_received"]
    assert [e.get("result") for e in received] == ["declined", "approved"], logs


# ------------------------------------------------------------------
# IT-157 NFR-AV-08
# ------------------------------------------------------------------
# trace: NFR-AV-08
def _before_failure(env: Env01) -> dict:
    _seed(env)
    _clock(CLOCK)
    buyer = _login(*SEED_BUYER)
    unpaid = _order(buyer, _sku_id(env, "MUG-001-BL"))
    paid = _order(buyer, _sku_id(env, "CLO-002-WH"))
    assert buyer.post(f"/api/orders/{paid}/payment", json={"instruction": "approve"}).status == 200
    return {"unpaid": unpaid, "paid": paid}


# trace: NFR-AV-08
def _all_functions(env: Env01, before: dict, tag: str) -> dict:
    """Every business of the 目標値 of NFR-AV-08 after the recovery."""
    checks: dict[str, int | bool] = {}
    anon = Http(URL)
    product_id = env.scalar("select id from mc_product where code = 'HM-0101';")
    checks["商品閲覧 分類"] = anon.get("/api/categories").status
    checks["商品閲覧 一覧"] = anon.get("/api/products").status
    checks["商品閲覧 詳細"] = anon.get(f"/api/products/{product_id}").status
    top = anon.get("/")
    checks["商品閲覧 画面"] = top.status
    email, password = f"av08.{tag}@example.test", f"Av08{tag}x"
    checks["会員登録"] = anon.post(
        "/api/users",
        json={
            "email": email,
            "password": password,
            "password_confirmation": password,
            "name": f"復旧{tag}",
        },
    ).status
    login = Http(URL).post("/api/auth/login", json={"email": email, "password": password})
    checks["ログイン"] = login.status
    member = Http(URL, token=login.json().get("token") if login.status == 200 else None)
    mug, cloth = _sku_id(env, "MUG-001-BL"), _sku_id(env, "CLO-002-WH")
    added = member.post("/api/cart/items", json={"sku_id": mug, "quantity": 1})
    checks["カート 追加"] = added.status
    item = added.json()["items"][0]["cart_item_id"] if added.status == 200 else 0
    checks["カート 照会"] = member.get("/api/cart").status
    checks["カート 数量変更"] = member.patch(
        f"/api/cart/items/{item}", json={"quantity": 2}
    ).status
    checks["カート クーポン適用"] = member.post(
        "/api/cart/coupon", json={"coupon_code": "welcome10"}
    ).status
    checks["カート クーポン解除"] = member.delete("/api/cart/coupon").status
    checks["カート 削除"] = member.delete(f"/api/cart/items/{item}").status
    member.post("/api/cart/items", json={"sku_id": cloth, "quantity": 1})
    placed = member.post("/api/orders", json=SHIPPING)
    checks["注文確定"] = placed.status
    new_order = placed.json().get("order_id") if placed.status == 201 else 0
    checks["キャンセル（購入者）"] = member.post(f"/api/orders/{new_order}/cancel").status
    buyer = _login(*SEED_BUYER)
    checks["支払（障害前の注文）"] = buyer.post(
        f"/api/orders/{before['unpaid']}/payment", json={"instruction": "approve"}
    ).status
    history = buyer.get("/api/orders")
    checks["注文照会 一覧"] = history.status
    checks["注文照会 障害前の注文を含む"] = history.status == 200 and {
        before["unpaid"],
        before["paid"],
    } <= {o["order_id"] for o in history.json()["results"]}
    checks["注文照会 詳細"] = buyer.get(f"/api/orders/{before['paid']}").status
    admin = _login(*SEED_ADMIN)
    checks["在庫確認"] = admin.get("/api/admin/skus").status
    checks["注文照会（管理者）一覧"] = admin.get("/api/admin/orders").status
    checks["注文照会（管理者）詳細"] = admin.get(f"/api/admin/orders/{before['paid']}").status
    checks["出荷登録"] = admin.post(
        f"/api/admin/orders/{before['paid']}/shipment", json={"tracking_number": f"AV08{tag}"}
    ).status
    checks["配達完了登録"] = admin.post(f"/api/admin/orders/{before['paid']}/delivery").status
    checks["キャンセル（管理者）"] = admin.post(
        f"/api/admin/orders/{before['unpaid']}/cancel"
    ).status
    screen, response = _screen_login(*SEED_BUYER)
    checks["画面 ログイン（購入者）"] = response.status
    checks["画面 注文履歴"] = screen.get("/orders").status
    screen, response = _screen_login(*SEED_ADMIN)
    checks["画面 ログイン（管理者）"] = response.status
    checks["画面 注文一覧（管理者）"] = screen.get("/admin/orders").status
    loaded, _ = env.load_definition(
        {"suppliers": [{"code": f"AV08-{tag}".upper(), "name": "復旧確認仕入先"}]}, reset=False
    )
    checks["初期データ一括投入"] = loaded.returncode
    return checks


AV08_EXPECTED = {
    "商品閲覧 分類": 200,
    "商品閲覧 一覧": 200,
    "商品閲覧 詳細": 200,
    "商品閲覧 画面": 200,
    "会員登録": 201,
    "ログイン": 200,
    "カート 追加": 200,
    "カート 照会": 200,
    "カート 数量変更": 200,
    "カート クーポン適用": 200,
    "カート クーポン解除": 200,
    "カート 削除": 200,
    "注文確定": 201,
    "キャンセル（購入者）": 200,
    "支払（障害前の注文）": 200,
    "注文照会 一覧": 200,
    "注文照会 障害前の注文を含む": True,
    "注文照会 詳細": 200,
    "在庫確認": 200,
    "注文照会（管理者）一覧": 200,
    "注文照会（管理者）詳細": 200,
    "出荷登録": 200,
    "配達完了登録": 200,
    "キャンセル（管理者）": 200,
    "画面 ログイン（購入者）": 302,
    "画面 注文履歴": 200,
    "画面 ログイン（管理者）": 302,
    "画面 注文一覧（管理者）": 200,
    "初期データ一括投入": 0,
}


# trace: NFR-AV-08
def test_it_157_all_functions_resume_after_recovery_on_env01(scope_env):
    report = {}
    # (1) データベースの停止 → データベースの起動
    before = _before_failure(scope_env)
    assert scope_env("stop", "db", timeout=180).returncode == 0
    during = Http(URL).get("/api/categories").status
    started = time.monotonic()
    assert scope_env("start", "db", timeout=180).returncode == 0
    recovered = scope_env.wait_ready()
    report["database_stop"] = {
        "status_during_failure": during,
        "seconds_to_first_answer": round(time.monotonic() - started, 1),
        "wait_ready_seconds": round(recovered, 1),
        "functions": _all_functions(scope_env, before, "db" + secrets.token_hex(2)),
    }
    # (2) アプリケーション・データベースの停止（サーバー1台の停止に
    # 相当）→ 1回の起動操作（NFR-OM-05）
    before = _before_failure(scope_env)
    assert scope_env("stop", timeout=300).returncode == 0
    try:
        stopped = Http(URL, timeout=5).get("/").status
    except OSError as exc:
        stopped = type(exc).__name__
    started = time.monotonic()
    assert scope_env("up", "-d", timeout=900).returncode == 0
    recovered = scope_env.wait_ready()
    report["application_and_database_stop"] = {
        "status_during_failure": stopped,
        "seconds_to_first_answer": round(time.monotonic() - started, 1),
        "functions": _all_functions(scope_env, before, "all" + secrets.token_hex(2)),
    }
    write_artifact("scope", "it-157-recovery.json", report)
    assert report["database_stop"]["status_during_failure"] >= 500, report
    assert not isinstance(stopped, int) or stopped >= 500, report
    for scenario in ("database_stop", "application_and_database_stop"):
        functions = report[scenario]["functions"]
        mismatched = {
            name: (functions.get(name), expected)
            for name, expected in AV08_EXPECTED.items()
            if functions.get(name) != expected
        }
        assert mismatched == {}, (scenario, mismatched)


# ------------------------------------------------------------------
# IT-158 NFR-MG-05
# ------------------------------------------------------------------
# trace: NFR-MG-05
def test_it_158_stock_quantities_reflect_the_definition_at_load_time(scope_env):
    loads = {}
    for label, offset in (("12:00", 0), ("17:00", 7)):
        document = _vdc.vdc04()
        for number, row in enumerate(document["skus"]):
            row["stock_quantity"] = (number * 37 + offset) % 1000
        result, seconds = scope_env.load_definition(document, reset=True)
        assert result.returncode == 0, result.stderr
        registered = dict(scope_env.psql("select sku, stock_quantity::text from mc_sku;"))
        defined = {row["sku"]: str(row["stock_quantity"]) for row in document["skus"]}
        mismatched = {
            sku: (registered.get(sku), value)
            for sku, value in defined.items()
            if registered.get(sku) != value
        }
        loads[label] = {
            "skus": len(defined),
            "registered": len(registered),
            "zero_stock_rows": sum(1 for v in defined.values() if v == "0"),
            "mismatched": mismatched,
            "seconds": round(seconds, 2),
        }
    write_artifact("scope", "it-158-stock.json", loads)
    for value in loads.values():
        assert value["skus"] == value["registered"] == 800 and value["mismatched"] == {}, loads


# ------------------------------------------------------------------
# IT-159 NFR-OM-03 / NFR-LG-03
# ------------------------------------------------------------------
# trace: NFR-OM-03, NFR-LG-03
def _retained(env: Env01, order_id: int) -> dict:
    return {
        "audit": {
            "|".join(r)
            for r in env.psql(
                "select id::text || '|' || event_type || '|' || occurred_at::text"
                " from mc_audit_log;"
            )
        },
        "order": {
            "|".join(r)
            for r in env.psql(
                "select 'order|' || o.order_number || '|' || o.status || '|'"
                " || o.ordered_at::text || '|' || o.total::text from mc_order o"
                f" where o.id = {order_id}"
                " union all select 'item|' || i.id::text || '|' || i.quantity::text"
                f" from mc_order_item i where i.order_id = {order_id}"
                " union all select 'ship|' || s.id::text || '|' || s.postal_code"
                f" from mc_shipping_address s where s.order_id = {order_id}"
                " union all select 'payment|' || p.id::text || '|' || p.result"
                f" from mc_payment_record p where p.order_id = {order_id}"
                " union all select 'history|' || h.id::text || '|' || h.to_status"
                f" || '|' || h.changed_at::text from mc_order_status_history h"
                f" where h.order_id = {order_id};"
            )
        },
    }


# trace: NFR-OM-03, NFR-LG-03
def test_it_159_records_are_kept_for_the_retention_period(scope_env):
    _seed(scope_env)
    _clock(CLOCK)
    buyer = _login(*SEED_BUYER)
    order_id = _order(buyer, _sku_id(scope_env, "MUG-001-BL"))
    assert (
        buyer.post(f"/api/orders/{order_id}/payment", json={"instruction": "approve"}).status
        == 200
    )
    admin = _login(*SEED_ADMIN)
    assert (
        admin.post(
            f"/api/admin/orders/{order_id}/shipment", json={"tracking_number": "OM03-1"}
        ).status
        == 200
    )
    assert admin.post(f"/api/admin/orders/{order_id}/delivery").status == 200
    assert (
        Http(URL)
        .post("/api/auth/login", json={"email": SEED_BUYER[0], "password": "wrong-pass1"})
        .status
        == 401
    )
    assert buyer.post("/api/auth/logout").status == 204
    first = _retained(scope_env, order_id)
    assert len(first["order"]) >= 1 + 1 + 1 + 1 + 4, first["order"]
    checkpoints = {}
    # 監査ログ：1年 / 注文関連データ：注文日から7年 — just before the
    # end of each period, after an application restart, a login and an
    # initial data load (without the reset option)
    for label, moment in (
        ("1年経過の直前", "2028-04-10T09:59:00+09:00"),
        ("7年経過の直前", "2034-04-10T09:59:00+09:00"),
    ):
        _clock(moment)
        assert scope_env("restart", "app", timeout=300).returncode == 0
        scope_env.wait_ready()
        loaded, _ = scope_env.load_definition(
            {"suppliers": [{"code": f"OM03-{label[0]}", "name": "保管確認仕入先"}]},
            reset=False,
        )
        assert loaded.returncode == 0, loaded.stderr
        buyer = _login(*SEED_BUYER)
        detail = buyer.get(f"/api/orders/{order_id}")
        admin_detail = _login(*SEED_ADMIN).get(f"/api/admin/orders/{order_id}")
        now = _retained(scope_env, order_id)
        checkpoints[label] = {
            "audit_kept": first["audit"] <= now["audit"],
            "order_unchanged": now["order"] == first["order"],
            "buyer_detail": detail.status,
            "admin_detail": admin_detail.status,
            "status": detail.json().get("status") if detail.status == 200 else None,
        }
    write_artifact(
        "scope",
        "it-159-retention.json",
        {"audit_rows": len(first["audit"]), "order_rows": sorted(first["order"]), **checkpoints},
    )
    for label, value in checkpoints.items():
        assert value == {
            "audit_kept": True,
            "order_unchanged": True,
            "buyer_detail": 200,
            "admin_detail": 200,
            "status": "delivered",
        }, (label, value)
    assert Http(URL).request("DELETE", "/api/test-support/state").status == 200
