# trace: NFR-PF-01, NFR-PF-02, NFR-PF-09, NFR-PF-05, NFR-PF-06
# trace: NFR-PF-03, NFR-PF-04, NFR-PF-14, NFR-PF-15, NFR-PF-11
"""IT-109〜IT-118: performance / load / endurance tests on ENV-01 with
the 3-year data volume (5章).

One measurement run (module fixture) serves all cases:
  restore VDC-01〜03 -> warm-up (each API once)
  -> peak load 155 users (ramp 5 min, 2 h)
    PF-01/02/05/06/09/14 : the 30 minutes after the ramp-up
    PF-04                : order confirmations every 15 s for 60
                           minutes after the ramp-up (different buyers)
    PF-03                : Chrome and Edge display every screen 30
                           times each after the PF-01 window
    PF-15                : first 10 minutes vs last 10 minutes of the
                           2 hours
  -> overload 310 users for 10 minutes (PF-11)
  -> stock / amount integrity in the database.
ENV-01 is pinned to the assumed terminal of 12.1 (4 logical CPUs, 8 GB)
and runs the unmodified image command.
"""

from __future__ import annotations

import csv
import gzip
import os
import time

import pytest

from tests.integration import _vdc, prepare_vdc
from tests.integration._env01 import URL, Env01, artifact_dir, base_compose_args, write_artifact
from tests.integration._helpers import Http
from tests.integration._load import (
    AUTH_APIS,
    REFERENCE_APIS,
    UPDATE_APIS,
    BrowserTimer,
    Catalogue,
    Context,
    OrderInjector,
    Recorder,
    ResourceSampler,
    VirtualAdmin,
    VirtualBuyer,
    p95,
)

PROFILES = {
    "full": {
        "ramp": 300,
        "steady": 7200,
        "window": 1800,
        "pf15": 600,
        "buyers": 150,
        "admins": 5,
        "pf04": 240,
        "pf04_interval": 15.0,
        "pf03_rounds": 30,
        "over_ramp": 60,
        "over_steady": 600,
        "over_buyers": 300,
        "over_admins": 10,
    },
    "dev": {
        "ramp": 20,
        "steady": 260,
        "window": 120,
        "pf15": 60,
        "buyers": 20,
        "admins": 2,
        "pf04": 8,
        "pf04_interval": 5.0,
        "pf03_rounds": 1,
        "over_ramp": 10,
        "over_steady": 60,
        "over_buyers": 40,
        "over_admins": 3,
    },
}
PROFILE_NAME = os.environ.get("MC_IT_PERF_PROFILE", "full")
P = PROFILES[PROFILE_NAME]
OVERRIDE = (
    'services:\n  app:\n    environment:\n      MC_TEST_HOOKS_ENABLED: "false"\n'
    '    cpuset: "0-3"\n'
    '    mem_limit: 4g\n  db:\n    cpuset: "0-3"\n    mem_limit: 4g\n'
)
PF01_MIN = {"FR-010": 1000, "FR-011": 1000, "FR-012": 1000, "FR-020": 200}
PF02_MIN = {
    "FR-021": 200,
    "FR-022": 200,
    "FR-023": 200,
    "FR-024": 200,
    "FR-025": 200,
    "FR-030": 200,
}
SCREENS = [
    "SCR-001",
    "SCR-002",
    "SCR-003",
    "SCR-004",
    "SCR-005",
    "SCR-006",
    "SCR-007",
    "SCR-008",
    "SCR-009",
    "SCR-010",
    "SCR-101",
    "SCR-102",
    "SCR-103",
    "SCR-901",
]


# trace: NFR-PF-06
def _restore(env: Env01, backup: dict) -> None:
    assert env("stop", "app", timeout=300).returncode == 0
    copied = env("cp", backup["dump_path"], "db:/tmp/vdc.dump", timeout=1800)
    assert copied.returncode == 0, copied.stderr
    restored = env(
        "exec",
        "-T",
        "db",
        "sh",
        "-c",
        'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists '
        "--no-owner --single-transaction "
        '/tmp/vdc.dump && psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "ANALYZE;"',
        timeout=3600,
    )
    assert restored.returncode == 0, restored.stderr[-2000:]
    assert env("start", "app", timeout=300).returncode == 0
    env.wait_ready()


# trace: NFR-PF-02, NFR-PF-11
def _admin_targets(env: Env01, admins: int, offset: int, per_admin: int) -> list[dict]:
    rows = env.psql("""select o.id, o.status from mc_order o join mc_user u on u.id = o.buyer_id
                       where u.email > 'perf.buyer01000@example.com'
                       and u.email < 'perf.buyer99999'
                       and o.status in ('created', 'paid', 'shipped') order by o.id;""")
    by_status = {"created": [], "paid": [], "shipped": []}
    for order_id, status in rows:
        by_status[status].append(int(order_id))
    paid = by_status["paid"]
    half = len(paid) // 2
    pools = {
        "ship": paid[:half],
        "deliver": by_status["shipped"],
        "cancel": by_status["created"] + paid[half:],
    }
    targets = []
    for index in range(admins):
        start = offset + index * per_admin
        targets.append(
            {key: list(reversed(pool[start : start + per_admin])) for key, pool in pools.items()}
        )
    assert all(
        len(t["ship"]) == per_admin
        and len(t["deliver"]) == per_admin
        and len(t["cancel"]) == per_admin
        for t in targets
    ), "not enough target orders in VDC-03"
    return targets


# trace: NFR-PF-01
def _warm_up(catalogue: Catalogue) -> None:
    buyer = Http(URL, timeout=120)
    buyer.token = buyer.post(
        "/api/auth/login",
        json={"email": _vdc.buyer_email(999), "password": _vdc.buyer_password(999)},
    ).json()["token"]
    admin = Http(URL, timeout=120)
    email, password = _vdc.admin_credentials(6)
    admin.token = admin.post(
        "/api/auth/login", json={"email": email, "password": password}
    ).json()["token"]
    order_id = buyer.get("/api/orders").json()["results"][0]["order_id"]
    for client, path in (
        (buyer, "/api/categories"),
        (buyer, "/api/products"),
        (buyer, f"/api/products/{catalogue.products[0]}"),
        (buyer, "/api/cart"),
        (buyer, "/api/orders"),
        (buyer, f"/api/orders/{order_id}"),
        (buyer, "/api/auth/me"),
        (admin, "/api/admin/skus"),
        (admin, "/api/admin/orders"),
        (admin, f"/api/admin/orders/{order_id}"),
        (buyer, "/"),
        (buyer, "/login"),
    ):
        assert client.get(path).status == 200, path


# trace: NFR-PF-03
def _screen_plan(catalogue: Catalogue):
    def build():
        number = 990
        client = Http(URL, timeout=120)
        client.token = client.post(
            "/api/auth/login",
            json={"email": _vdc.buyer_email(number), "password": _vdc.buyer_password(number)},
        ).json()["token"]
        cart = client.get("/api/cart").json()
        for item in cart.get("items", []):
            client.delete(f"/api/cart/items/{item['cart_item_id']}")
        client.post("/api/cart/items", json={"sku_id": catalogue.all_skus[0], "quantity": 1})
        order_id = client.post(
            "/api/orders",
            json={
                "recipient_name": "表示 計測",
                "postal_code": "1000001",
                "prefecture_code": "13",
                "address1": "架空市",
                "address2": "",
                "phone": "0312345678",
            },
        ).json()["order_id"]
        client.post("/api/cart/items", json={"sku_id": catalogue.all_skus[1], "quantity": 1})
        pid = catalogue.products[0]
        plan = [
            ("SCR-001", "visitor", "/"),
            ("SCR-002", "visitor", f"/products/{pid}"),
            ("SCR-003", "visitor", "/signup"),
            ("SCR-004", "visitor", "/login"),
            ("SCR-005", "buyer", "/cart"),
            ("SCR-006", "buyer", "/checkout"),
            ("SCR-007", "buyer", f"/orders/{order_id}/complete"),
            ("SCR-008", "buyer", f"/orders/{order_id}/payment"),
            ("SCR-009", "buyer", "/orders"),
            ("SCR-010", "buyer", f"/orders/{order_id}"),
            ("SCR-101", "admin", "/admin/skus"),
            ("SCR-102", "admin", "/admin/orders"),
            ("SCR-103", "admin", f"/admin/orders/{order_id}"),
            ("SCR-901", "buyer", "/admin/skus"),
        ]
        logins = {
            "visitor": None,
            "buyer": (_vdc.buyer_email(number), _vdc.buyer_password(number)),
            "admin": _vdc.admin_credentials(7),
        }
        return plan, logins

    return build


# trace: NFR-PF-05, NFR-PF-11
def _run_phase(ctx: Context, users: list, extra: list, duration: float, label: str) -> None:
    for thread in [*users, *extra]:
        thread.start()
    end = ctx.rec.now() + duration
    while ctx.rec.now() < end:
        time.sleep(min(30, max(0.1, end - ctx.rec.now())))
        ctx.report(label)
    ctx.stop.set()
    for thread in [*users, *extra]:
        if not isinstance(thread, BrowserTimer):
            thread.join(timeout=180)


# The one measurement run also serves NFR-PF-09, NFR-PF-11, NFR-PF-14
# and NFR-PF-15 (file header trace; the definition trace below is one
# line of at most 72 columns).
# trace: NFR-PF-01,NFR-PF-02,NFR-PF-03,NFR-PF-04,NFR-PF-05,NFR-PF-06
@pytest.fixture(scope="module")
def perf():
    art = artifact_dir("performance")
    progress = art / "progress.json"
    backup = prepare_vdc.current_backup()
    if backup is None:  # created through the system's own operations and backed up (12.2 VDC-03)
        backup = prepare_vdc.prepare(base_compose_args())
    env = Env01(base_compose_args(), "mc-it-perf", OVERRIDE)
    try:
        env.build_and_up()
        _restore(env, backup)
        counts = {row[0]: int(row[1]) for row in env.psql(_vdc.COUNT_SQL)}
        catalogue = Catalogue(URL)
        _warm_up(catalogue)
        containers = {"app": f"{env.project}-app-1", "db": f"{env.project}-db-1"}
        # --------------------------------------------------------------
        # main run (155 users, 2 hours)
        rec = Recorder()
        ctx = Context(URL, catalogue, rec, progress)
        total = P["buyers"] + P["admins"]
        buyers = [
            VirtualBuyer(ctx, n, n * P["ramp"] / total, 1000 + n)
            for n in range(1, P["buyers"] + 1)
        ]
        targets = _admin_targets(env, P["admins"], 0, 400)
        admins = [
            VirtualAdmin(
                ctx, n, n, (P["buyers"] + n) * P["ramp"] / total, 5000 + n, targets[n - 1]
            )
            for n in range(1, P["admins"] + 1)
        ]
        injector = OrderInjector(
            ctx, list(range(641, 641 + P["pf04"])), P["ramp"], P["pf04_interval"]
        )
        for user in [*buyers, *admins]:
            user.setup()
        injector.setup()
        sampler = ResourceSampler(ctx, containers, cpus=4)
        timer = BrowserTimer(
            ctx, P["ramp"] + P["window"], P["pf03_rounds"], _screen_plan(catalogue)
        )
        rec.t0, rec.phase = time.monotonic(), "main"
        ctx.report("main-start")
        main_started = time.time()
        _run_phase(
            ctx, [*buyers, *admins], [injector, sampler, timer], P["ramp"] + P["steady"], "main"
        )
        main_end = rec.now()
        timer.join(timeout=1800)
        # --------------------------------------------------------------
        # overload (310 users, 10 minutes)
        over = Context(URL, catalogue, rec, progress)
        total = P["over_buyers"] + P["over_admins"]
        o_targets = _admin_targets(env, P["over_admins"], 400 * P["admins"], 150)
        o_buyers = [VirtualBuyer(over, n, 0.0, 9000 + n) for n in range(1, P["over_buyers"] + 1)]
        o_admins = [
            VirtualAdmin(over, n, 1 + (n - 1) % _vdc.ADMINS, 0.0, 9500 + n, o_targets[n - 1])
            for n in range(1, P["over_admins"] + 1)
        ]
        rec.phase = "setup"
        for user in [*o_buyers, *o_admins]:
            user.setup()
        rec.phase = "overload"
        over_t0 = rec.now()
        for index, user in enumerate([*o_buyers, *o_admins], 1):
            user.start_at = over_t0 + index * P["over_ramp"] / total
        o_sampler = ResourceSampler(over, containers, cpus=4)
        _run_phase(
            over,
            [*o_buyers, *o_admins],
            [o_sampler],
            P["over_ramp"] + P["over_steady"],
            "overload",
        )
        over_end = rec.now()
        integrity = {
            "negative_stock_skus": int(
                env.scalar("select count(*) from mc_sku where stock_quantity < 0;")
            ),
            "amount_mismatch_orders": int(
                env.scalar(
                    "select count(*) from mc_order "
                    "where discounted_subtotal <> subtotal - discount_amount "
                    "or total <> discounted_subtotal + shipping_fee + tax;"
                )
            ),
            "orders_total": int(env.scalar("select count(*) from mc_order;")),
        }
        with gzip.open(art / "samples.csv.gz", "wt", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["t_s", "api", "status", "seconds", "phase", "kind"])
            writer.writerows(rec.samples)
        result = {
            "profile": PROFILE_NAME,
            "settings": P,
            "started_at_epoch": main_started,
            "counts": counts,
            "backup": {
                k: backup.get(k)
                for k in (
                    "created_at",
                    "dump_sha256",
                    "dump_bytes",
                    "source_sha256",
                    "load_initial_data_seconds",
                    "vdc03",
                    "creation_gunicorn_workers",
                )
            },
            "rec": rec,
            "ctx": ctx,
            "over": over,
            "main_end": main_end,
            "over_t0": over_t0,
            "over_end": over_end,
            "buyers": buyers,
            "admins": admins,
            "sampler": sampler,
            "o_sampler": o_sampler,
            "timer": timer,
            "integrity": integrity,
            "containers": containers,
        }
        write_artifact(
            "performance",
            "run.json",
            {
                k: v
                for k, v in result.items()
                if k
                not in ("rec", "ctx", "over", "buyers", "admins", "sampler", "o_sampler", "timer")
            }
            | {
                "notes": ctx.notes + over.notes,
                "timer_error": timer.error,
                "timer_finished_at": timer.finished_at,
                "resources": sampler.rows,
                "overload_resources": o_sampler.rows,
            },
        )
        yield result
    finally:
        env.down()


# trace: NFR-PF-01
def _pf01(perf) -> tuple[dict, list]:
    summary = perf["rec"].summary(P["ramp"], P["ramp"] + P["window"], ("main",), REFERENCE_APIS)
    problems = []
    for api in REFERENCE_APIS:
        row = summary.get(api)
        minimum = PF01_MIN.get(api, 100)
        if (
            row is None
            or row["count"] < minimum
            or row["p95_s"] > 1.0
            or row["system_errors"]
            or row["business_errors"]
        ):
            problems.append((api, minimum, row))
    return summary, problems


# trace: NFR-PF-02
def _pf02(perf) -> tuple[dict, list]:
    summary = perf["rec"].summary(P["ramp"], P["ramp"] + P["window"], ("main",), UPDATE_APIS)
    problems = []
    for api in UPDATE_APIS:
        row = summary.get(api)
        minimum = PF02_MIN.get(api, 100)
        if (
            row is None
            or row["count"] < minimum
            or row["p95_s"] > 2.0
            or row["system_errors"]
            or row["business_errors"]
        ):
            problems.append((api, minimum, row))
    return summary, problems


# trace: NFR-PF-09
def _pf09(perf) -> tuple[dict, list]:
    summary = perf["rec"].summary(P["ramp"], P["ramp"] + P["window"], ("main",), AUTH_APIS)
    problems = [
        (api, summary.get(api))
        for api in AUTH_APIS
        if summary.get(api) is None
        or summary[api]["count"] < 100
        or summary[api]["p95_s"] > 2.0
        or summary[api]["system_errors"]
        or summary[api]["business_errors"]
    ]
    return summary, problems


# trace: NFR-PF-03
def _pf03(perf) -> tuple[dict, list]:
    rows = [s for s in perf["rec"].samples if s[4] == "pf03"]
    summary, problems = {}, []
    for channel in ("chrome", "msedge"):
        for scr in SCREENS:
            values = [s[3] for s in rows if s[1] == f"{scr}:{channel}"]
            statuses = sorted({str(s[2]) for s in rows if s[1] == f"{scr}:{channel}"})
            summary[f"{scr}:{channel}"] = {
                "count": len(values),
                "p95_s": values and round(p95(values), 4),
                "max_s": values and round(max(values), 4),
                "statuses": statuses,
            }
            if len(values) < 30 or p95(values) > 2.0:
                problems.append((scr, channel, summary[f"{scr}:{channel}"]))
    if perf["timer"].error:
        problems.append(("timer", perf["timer"].error))
    return summary, problems


# trace: NFR-PF-01
def test_it_109_reference_api_p95_within_1s(perf):
    summary, problems = _pf01(perf)
    write_artifact("performance", "it-109-pf01.json", summary)
    assert problems == [], problems


# trace: NFR-PF-02
def test_it_110_update_api_p95_within_2s(perf):
    summary, problems = _pf02(perf)
    buyers = perf["buyers"]
    cycles = sum(b.cycle for b in buyers)
    write_artifact(
        "performance", "it-110-pf02.json", {"summary": summary, "completed_order_cycles": cycles}
    )
    assert problems == [], problems


# trace: NFR-PF-09
def test_it_111_auth_api_p95_within_2s(perf):
    summary, problems = _pf09(perf)
    write_artifact("performance", "it-111-pf09.json", summary)
    assert problems == [], problems


# trace: NFR-PF-05
def test_it_112_155_concurrent_users(perf):
    rec = perf["rec"]
    window = [
        s for s in rec.samples if s[4] == "main" and P["ramp"] <= s[0] < P["ramp"] + P["window"]
    ]
    admin_apis = {"FR-040", "FR-041", "FR-042", "FR-043", "FR-044", "FR-045"}
    reference = sum(1 for s in window if s[5] == "reference" and s[1] not in admin_apis)
    update = sum(1 for s in window if s[5] == "update" and s[1] not in admin_apis)
    share = reference / max(1, reference + update)
    started = sum(1 for u in perf["buyers"] if u.start_at <= P["ramp"]) + sum(
        1 for a in perf["admins"] if a.start_at <= P["ramp"]
    )
    checks = {
        "users_started_by_end_of_ramp": started,
        "buyers": len(perf["buyers"]),
        "admins": len(perf["admins"]),
        "reference_share": round(share, 4),
        "reference_requests": reference,
        "update_requests": update,
        "pf01_problems": _pf01(perf)[1],
        "pf02_problems": _pf02(perf)[1],
        "pf03_problems": _pf03(perf)[1],
        "pf09_problems": _pf09(perf)[1],
    }
    write_artifact("performance", "it-112-pf05.json", checks)
    assert (checks["buyers"], checks["admins"], started) == (150, 5, 155), checks
    assert 0.75 <= share <= 0.85, checks
    assert not (
        checks["pf01_problems"]
        or checks["pf02_problems"]
        or checks["pf03_problems"]
        or checks["pf09_problems"]
    ), checks


# trace: NFR-PF-06
def test_it_113_three_year_data_volume(perf):
    problems = _vdc.check_counts(perf["counts"])
    targets = {"pf01": _pf01(perf)[1], "pf02": _pf02(perf)[1], "pf03": _pf03(perf)[1]}
    write_artifact(
        "performance",
        "it-113-pf06.json",
        {"counts": perf["counts"], "count_problems": problems, "target_problems": targets},
    )
    assert problems == [] and not any(targets.values()), (problems, targets)


# trace: NFR-PF-03
def test_it_114_screen_display_p95_within_2s(perf):
    summary, problems = _pf03(perf)
    write_artifact("performance", "it-114-pf03.json", summary)
    assert problems == [], problems


# trace: NFR-PF-04
def test_it_115_order_confirmation_throughput(perf):
    rows = [
        s
        for s in perf["rec"].samples
        if s[1] == "PF-04:FR-030" and P["ramp"] <= s[0] < P["ramp"] + 3600
    ]
    succeeded = [s for s in rows if s[2] == 201]
    value = p95([s[3] for s in rows])
    result = {
        "requests": len(rows),
        "succeeded": len(succeeded),
        "p95_s": value and round(value, 4),
        "statuses": sorted({str(s[2]) for s in rows}),
    }
    write_artifact("performance", "it-115-pf04.json", result)
    assert len(succeeded) >= 240 and value is not None and value <= 2.0, result


# trace: NFR-PF-14
def test_it_116_resource_usage_recorded_as_reference(perf):
    rows = [r for r in perf["sampler"].rows if P["ramp"] <= r["t"] < P["ramp"] + P["window"]]
    expected = P["window"] / 5
    result = {}
    for name in ("app", "db"):
        mine = [r for r in rows if r["container"] == name]
        result[name] = {
            "samples": len(mine),
            "coverage": round(len(mine) / expected, 3),
            "cpu_avg_percent": mine
            and round(sum(r["cpu_percent_of_assigned"] for r in mine) / len(mine), 2),
            "mem_avg_percent": mine
            and round(sum(r["mem_percent_of_limit"] for r in mine) / len(mine), 2),
        }
        result[name]["reference_within_80_percent"] = (
            bool(mine)
            and result[name]["cpu_avg_percent"] <= 80
            and result[name]["mem_avg_percent"] <= 80
        )
    write_artifact(
        "performance",
        "it-116-pf14.json",
        {"note": "参考値（判定はENV-02の運用時測定：DIF-01）", **result},
    )
    assert all(result[n]["coverage"] >= 0.9 for n in ("app", "db")), result


# trace: NFR-PF-15
def test_it_117_two_hour_endurance(perf):
    """Degradation = (p95 of the last 10 minutes − p95 of the first 10
    minutes) / p95 of the first 10 minutes.

    Judged per request category of 5章 (照会系 NFR-PF-01 / 更新系
    NFR-PF-02 / 認証系 NFR-PF-09): the response time distribution is
    bimodal (password hashing ~140 ms in ~4 % of the requests), so one
    p95 over all requests sits on the gap between the modes and moves
    with the request mix of a window instead of measuring degradation.
    The p95 over all requests is kept in the artefact as reference.
    """
    rec = perf["rec"]
    groups = {"reference": REFERENCE_APIS, "update": UPDATE_APIS, "auth": AUTH_APIS}
    api = set(REFERENCE_APIS + UPDATE_APIS + AUTH_APIS)
    start, end = P["ramp"], P["ramp"] + P["steady"]
    main = [s for s in rec.samples if s[4] == "main" and s[1] in api and start <= s[0] < end]
    system = sum(1 for s in main if not isinstance(s[2], int) or s[2] >= 500)
    per_group = {}
    for name, members in groups.items():
        first = p95([s[3] for s in main if s[1] in members and s[0] < start + P["pf15"]])
        last = p95([s[3] for s in main if s[1] in members and s[0] >= end - P["pf15"]])
        per_group[name] = {
            "first_10min_p95_s": first,
            "last_10min_p95_s": last,
            "degradation": None if not first or last is None else round((last - first) / first, 4),
        }
    windows = []
    for k in range(int(P["steady"] // P["pf15"])):
        lo = start + k * P["pf15"]
        windows.append(
            {
                "from_s": lo,
                **{
                    name: p95(
                        [s[3] for s in main if s[1] in members and lo <= s[0] < lo + P["pf15"]]
                    )
                    for name, members in groups.items()
                },
                "all_requests": p95([s[3] for s in main if lo <= s[0] < lo + P["pf15"]]),
            }
        )
    overall_first = p95([s[3] for s in main if s[0] < start + P["pf15"]])
    overall_last = p95([s[3] for s in main if s[0] >= end - P["pf15"]])
    memory = [
        (r["t"], r["container"], r["mem_bytes"])
        for r in perf["sampler"].rows
        if start <= r["t"] < end
    ]
    result = {
        "per_category": per_group,
        "system_errors": system,
        "requests": len(main),
        "p95_by_10min_window": windows,
        "reference_all_requests": {
            "first_10min_p95_s": overall_first,
            "last_10min_p95_s": overall_last,
        },
        "memory_first_last": {
            n: [m for m in memory if m[1] == n][:1] + [m for m in memory if m[1] == n][-1:]
            for n in ("app", "db")
        },
    }
    write_artifact("performance", "it-117-pf15.json", result)
    degradations = [g["degradation"] for g in per_group.values()]
    assert None not in degradations and max(degradations) <= 0.20 and system == 0, result


# trace: NFR-PF-11
def test_it_118_overload_keeps_integrity(perf):
    rec = perf["rec"]
    rows = [s for s in rec.samples if s[4] == "overload"]
    system = sum(1 for s in rows if not isinstance(s[2], int) or s[2] >= 500)
    business = sum(1 for s in rows if isinstance(s[2], int) and 400 <= s[2] < 500)
    ratio = system / max(1, len(rows))
    result = {
        "requests": len(rows),
        "system_errors": system,
        "business_errors": business,
        "system_error_ratio": round(ratio, 5),
        "users": len([s for s in perf["over"].active]) or (P["over_buyers"] + P["over_admins"]),
        **perf["integrity"],
    }
    write_artifact("performance", "it-118-pf11.json", result)
    assert rows and ratio <= 0.01, result
    assert (
        perf["integrity"]["negative_stock_skus"] == 0
        and perf["integrity"]["amount_mismatch_orders"] == 0
    ), result
