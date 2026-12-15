# trace: NFR-AV-01, NFR-MG-01, NFR-PF-16, NFR-OM-15, NFR-SC-23
# trace: NFR-SC-25, NFR-SC-26, NFR-EN-03, NFR-EN-07, NFR-EN-11
# trace: NFR-LG-05, NFR-EN-10, NFR-SC-02, NFR-LG-01
"""IT-077〜IT-090: configuration / code reviews of the non-functional
requirements (C10 return, round 3).

The checks implement the "検証方法" of
docs/requirements/non_functional_requirements.md that consist of a 構成
・設定レビュー or 静的解析・コードレビュー (including the alternative
checks of 運用時に測定 items). They read the repository (compose.yaml
resolved by `docker compose config`, Dockerfile, requirements.txt,
Production Code, templates, manuals) and never change ENV-01. Expected
values come from the requirements.
"""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from tests.integration._env01 import base_compose_args

REPO = Path(__file__).resolve().parents[3]
APP = REPO / "app"
EXAMPLE_DOMAIN = re.compile(r"@(example\.(com|net|org)|[a-z0-9.-]+\.(example|test))$")


# trace: NFR-EN-07, NFR-SC-23
def _production_sources() -> list[Path]:
    return sorted(
        p
        for p in APP.rglob("*.py")
        if not (
            {"tests", "migrations", "__pycache__", ".ruff_cache", ".pytest_cache"}
            & set(p.relative_to(APP).parts)
        )
    )


# trace: NFR-AV-01, NFR-SC-26, NFR-EN-03
def _compose_config(variables: dict[str, str] | None = None) -> dict:
    result = subprocess.run(
        [*base_compose_args(), "config", "--format", "json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        env={**os.environ, **(variables or {})},
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


# trace: NFR-AV-01, NFR-EN-03, NFR-EN-10
def _requirements() -> dict[str, str]:
    pins = {}
    for line in (APP / "requirements.txt").read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].split(";", 1)[0].strip()
        if "==" in line:
            name, version = line.split("==", 1)
            pins[name.split("[", 1)[0].strip().lower()] = version.strip()
    return pins


# trace: NFR-OM-15, NFR-PF-16
def _manuals() -> dict[str, str]:
    """Procedure documents of the system (README files and docs outside
    the requirement / framework folders)."""
    paths = [REPO / "README.md", APP / "README.md"]
    paths += [
        p
        for p in (REPO / "docs").rglob("*.md")
        if not {"requirements", "ai-sdlc"} & set(p.relative_to(REPO / "docs").parts)
    ]
    return {
        str(p.relative_to(REPO)): p.read_text(encoding="utf-8", errors="replace")
        for p in paths
        if p.exists()
    }


# trace: NFR-AV-01
def test_it_077_no_periodic_processing_that_stops_the_service():
    config = _compose_config()
    services = config["services"]
    assert set(services) == {"app", "db"}, set(services)
    scheduler_words = re.compile(
        r"cron|celery|beat|schedul|apscheduler|huey|\brq\b|supercronic|systemd|timer", re.I
    )
    for name, service in services.items():
        text = json.dumps(
            {k: service.get(k) for k in ("image", "command", "entrypoint", "build")},
            ensure_ascii=False,
        )
        assert not scheduler_words.search(text), (name, text)
    dockerfile = (APP / "Dockerfile").read_text(encoding="utf-8")
    cmd = [line for line in dockerfile.splitlines() if line.startswith(("CMD", "ENTRYPOINT"))]
    assert (
        len(cmd) == 1
        and "migrate" in cmd[0]
        and "gunicorn" in cmd[0]
        and not scheduler_words.search(cmd[0])
    ), cmd
    packages = set(_requirements())
    assert not {
        p
        for p in packages
        if scheduler_words.search(p) or p in {"django-crontab", "django-q", "rq", "schedule"}
    }
    from django.conf import settings

    assert not [app for app in settings.INSTALLED_APPS if scheduler_words.search(app)], (
        settings.INSTALLED_APPS
    )
    commands = sorted(
        p.stem for p in APP.glob("*/management/commands/*.py") if p.stem != "__init__"
    )
    assert commands == ["load_initial_data"], commands


# trace: NFR-MG-01
def test_it_078_initial_data_contains_no_transaction_data(base, catalog):
    from django.core.management import call_command
    from django.core.management.base import CommandError

    from cart.models import Cart, CartItem
    from operations.loader import DATASETS
    from orders.models import Order, OrderItem, OrderStatusHistory, PaymentRecord, ShippingAddress
    from tests.integration._helpers import api_login, make_user, order_with

    assert [key for key, _label in DATASETS] == [
        "users",
        "suppliers",
        "categories",
        "products",
        "skus",
        "coupons",
    ]
    seed = json.loads((APP / "seed" / "initial_data.json").read_text(encoding="utf-8"))
    assert set(seed) <= {"users", "suppliers", "categories", "products", "skus", "coupons"}, set(
        seed
    )
    make_user("mg01.buyer@example.com")
    sku = catalog.sku(stock=10)
    buyer = api_login(base, "mg01.buyer@example.com")
    order_with(buyer, [(sku, 1)])
    assert buyer.post("/api/cart/items", json={"sku_id": sku.pk, "quantity": 1}).status == 200
    transaction_models = (
        Order,
        OrderItem,
        ShippingAddress,
        PaymentRecord,
        OrderStatusHistory,
        Cart,
        CartItem,
    )
    before = {m.__name__: m.objects.count() for m in transaction_models}
    with tempfile.TemporaryDirectory() as tmp:
        bad = Path(tmp) / "orders.json"
        bad.write_text(
            json.dumps({**seed, "orders": [{"order_number": "PO-00000001"}]}, ensure_ascii=False),
            encoding="utf-8",
        )
        with pytest.raises(CommandError):
            call_command("load_initial_data", str(bad))
        assert {m.__name__: m.objects.count() for m in transaction_models} == before
        call_command("load_initial_data", str(APP / "seed" / "initial_data.json"), "--reset")
    assert {m.__name__: m.objects.count() for m in transaction_models} == {
        m.__name__: 0 for m in transaction_models
    }


# trace: NFR-PF-16
def test_it_079_capacity_increase_without_program_change_and_shared_state():
    from django.conf import settings

    # (2) user state lives in the shared database, not in a process.
    assert settings.SESSION_ENGINE == "django.contrib.sessions.backends.db", (
        settings.SESSION_ENGINE
    )
    from accounts.models import ApiToken
    from cart.models import Cart, CartItem

    assert all(model._meta.db_table for model in (ApiToken, Cart, CartItem))
    # (1) a documented procedure that increases the processing capacity
    #     by configuration only.
    words = re.compile(
        r"ワーカー数|worker 数|workers? count|WEB_CONCURRENCY|GUNICORN_CMD_ARGS|"
        r"--scale|スケール|台数|処理能力|増強",
        re.I,
    )
    documented = {
        name: [m.group(0) for m in words.finditer(text)] for name, text in _manuals().items()
    }
    documented = {k: v for k, v in documented.items() if v}
    dockerfile = (APP / "Dockerfile").read_text(encoding="utf-8")
    cmd = next(line for line in dockerfile.splitlines() if line.startswith("CMD"))
    fixed_workers = re.search(r"--workers\s+\d+", cmd)
    config = _compose_config()
    fixed_host_port = [p for p in config["services"]["app"].get("ports", []) if p.get("published")]
    # configuration only: the values of .env / the environment reach the
    # app service unchanged (gunicorn reads WEB_CONCURRENCY and
    # GUNICORN_CMD_ARGS), without changing the image definition.
    scaled = _compose_config({"WEB_CONCURRENCY": "6", "GUNICORN_CMD_ARGS": "--threads 2"})
    scaled_env = scaled["services"]["app"].get("environment", {})
    configurable = (
        scaled_env.get("WEB_CONCURRENCY") == "6"
        and scaled_env.get("GUNICORN_CMD_ARGS") == "--threads 2"
        and "gunicorn" in cmd
    )
    findings = {
        "documented_procedure": documented or "none (README・docs に処理能力の増強の手順が無い)",
        "gunicorn_workers": fixed_workers.group(0)
        + "（Dockerfile CMDに固定。環境変数では変更できず、変更にはイメージ定義の変更が必要）"
        if fixed_workers
        else "configurable",
        "app_published_ports": fixed_host_port,
        "scaled_app_environment": {
            k: scaled_env.get(k) for k in ("WEB_CONCURRENCY", "GUNICORN_CMD_ARGS")
        },
    }
    assert documented and not fixed_workers and configurable, findings


# trace: NFR-OM-15
def test_it_080_update_and_rollback_procedure_exists():
    manuals = _manuals()
    update = re.compile(
        r"(プログラム|アプリケーション|リリース).{0,20}(更新|アップデート)|"
        r"update procedure|upgrade",
        re.I,
    )
    rollback = re.compile(
        r"切戻し|切り戻し|ロールバック|rollback|更新前の(状態|版|プログラム)", re.I
    )
    restore = re.compile(r"pg_dump|pg_restore|バックアップ|リストア|backup|restore", re.I)
    found = {
        name: {
            "update": bool(update.search(text)),
            "rollback": bool(rollback.search(text)),
            "data_restore": bool(restore.search(text)),
        }
        for name, text in manuals.items()
    }
    complete = [name for name, flags in found.items() if all(flags.values())]
    assert complete, {
        "manuals": found,
        "expected": "更新（データ構造の変更の適用を含む）と、更新前のプログラム・更新直前の"
        "データ状態への切戻しの手順（NFR-OM-15）",
    }


# trace: NFR-SC-23
def test_it_081_audit_log_and_status_history_are_append_only():
    protected = re.compile(r"AuditLog|audit_log|OrderStatusHistory|status_history|\bOrder\b")
    mutators = {"delete", "update", "bulk_update", "save", "update_or_create", "raw"}
    findings = []
    delete_all_models = None
    for path in _production_sources():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "_delete_all":
                for loop in (
                    n
                    for n in ast.walk(node)
                    if isinstance(n, ast.For) and isinstance(n.iter, ast.Tuple)
                ):
                    names = [ast.unparse(e) for e in loop.iter.elts]
                    if "OrderStatusHistory" in names:
                        delete_all_models = names
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in mutators
            ):
                receiver = ast.unparse(node.func.value)
                if protected.search(receiver):
                    findings.append(
                        f"{path.relative_to(REPO)}:{node.lineno} {ast.unparse(node)[:120]}"
                    )
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and re.search(
                    r"(update|delete|truncate)\s+.*mc_(audit_log|order_status_history|order)\b",
                    node.value,
                    re.I | re.S,
                )
            ):
                findings.append(f"{path.relative_to(REPO)}:{node.lineno} SQL {node.value[:80]}")
    assert findings == [], findings
    # the only deletion path: FR-060 --reset deletes every table except
    # the audit log.
    assert delete_all_models and "AuditLog" not in delete_all_models, delete_all_models
    from django.conf import settings
    from django.urls import get_resolver

    assert "django.contrib.admin" not in settings.INSTALLED_APPS
    patterns = []

    def walk(resolver, prefix=""):
        for entry in resolver.url_patterns:
            if hasattr(entry, "url_patterns"):
                walk(entry, prefix + str(entry.pattern))
            else:
                patterns.append(prefix + str(entry.pattern))

    walk(get_resolver())
    assert not [p for p in patterns if re.search(r"audit|histor", p, re.I)], patterns


# trace: NFR-SC-25
def test_it_082_verification_data_is_fictitious():
    from tests.integration import _vdc

    seed = json.loads((APP / "seed" / "initial_data.json").read_text(encoding="utf-8"))
    emails = [row["email"] for row in seed.get("users", [])]
    emails += [row["email"] for row in _vdc.vdc01_02()["users"]] + [
        row["email"] for row in _vdc.vdc04()["users"]
    ]
    assert emails and [e for e in emails if not EXAMPLE_DOMAIN.search(e.lower())] == []
    skip = {".git", ".venv", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache"}
    dumps = [
        str(p.relative_to(REPO))
        for p in REPO.rglob("*")
        if p.is_file()
        and not skip & set(p.relative_to(REPO).parts)
        and p.suffix.lower() in {".dump", ".backup", ".bak", ".sql", ".pgdump", ".pgsql"}
    ]
    assert dumps == [], dumps
    readme = (APP / "README.md").read_text(encoding="utf-8")
    assert not re.search(r"pg_restore|本番.{0,20}(リストア|復元)", readme), (
        "本番バックアップのリストア手順がある"
    )


# trace: NFR-SC-26
def test_it_083_database_is_not_published_to_external_interfaces():
    config = _compose_config()
    exposures = {}
    for name, service in config["services"].items():
        for port in service.get("ports", []) or []:
            if port.get("published"):
                exposures.setdefault(name, []).append(
                    f"{port.get('host_ip') or '0.0.0.0'}:{port['published']}->{port['target']}"
                )
    db_external = [p for p in exposures.get("db", []) if not p.startswith("127.0.0.1:")]
    assert db_external == [], {
        "db": db_external,
        "all_published_ports": exposures,
        "expected": "内部サービス（db）はループバック以外へ公開しない（NFR-SC-26、DIF-07）",
    }


# trace: NFR-EN-03
def test_it_084_runs_on_docker_compose_without_platform_specific_features():
    config = _compose_config()
    assert set(config["services"]) == {"app", "db"}
    assert config["services"]["app"]["build"]["context"].replace("\\", "/").endswith("/app")
    assert config["services"]["db"]["image"].startswith("postgres:16.")
    for service in config["services"].values():
        assert (
            "platform" not in service and "logging" not in service and "deploy" not in service
        ), service
    cloud = re.compile(
        r"^(boto3|botocore|aws|google-cloud|google-api|azure|kubernetes|oci|ibm-)", re.I
    )
    assert [p for p in _requirements() if cloud.search(p)] == []
    metadata = re.compile(
        r"169\.254\.169\.254|metadata\.google|metadata\.azure|AWS_|GOOGLE_CLOUD|AZURE_|ECS_|K_SERVICE"
    )
    hits = [
        f"{p.relative_to(REPO)}:{n}"
        for p in _production_sources()
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if metadata.search(line)
    ]
    assert hits == [], hits


# trace: NFR-EN-07
def test_it_085_no_os_specific_dependency():
    os_modules = {
        "winreg",
        "_winreg",
        "msvcrt",
        "_winapi",
        "winsound",
        "fcntl",
        "pwd",
        "grp",
        "resource",
        "termios",
        "tty",
        "pty",
        "posix",
        "nt",
        "win32api",
        "win32con",
        "pywintypes",
    }
    hits = []
    for path in _production_sources():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module.split(".")[0]]
            hits += [
                f"{path.relative_to(REPO)}:{node.lineno} import {n}"
                for n in names
                if n in os_modules
            ]
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and re.search(r"^[A-Za-z]:\\|^/(proc|etc|var|usr|opt)/", node.value)
            ):
                hits.append(f"{path.relative_to(REPO)}:{node.lineno} path {node.value[:60]}")
    assert hits == [], hits
    compose_text = (REPO / "compose.yaml").read_text(encoding="utf-8")
    assert "platform:" not in compose_text and not re.search(r"[A-Za-z]:\\", compose_text)
    assert re.search(
        r"^FROM python:3\.12[\w.-]*-slim", (APP / "Dockerfile").read_text(encoding="utf-8"), re.M
    )


# trace: NFR-EN-11
def test_it_086_all_source_code_follows_pep8():
    """NFR-EN-11 検証方法「全ソースコードを解析し、規約違反が0件」.

    Every Python source of the system under app/ (Production Code,
    migrations and the test code) is analysed with the pycodestyle rules
    (E, W, preview) at the PEP 8 limits (99 / comments and docstrings
    72), independent of the project settings. The project settings
    (app/pyproject.toml) must not exclude any file or E/W rule either.
    """
    import tomllib

    command = [
        sys.executable,
        "-m",
        "ruff",
        "check",
        str(APP),
        "--isolated",
        "--preview",
        "--select",
        "E,W",
        "--line-length",
        "99",
        "--config",
        "lint.pycodestyle.max-doc-length=72",
        "--output-format",
        "json",
        "--no-cache",
    ]
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=REPO,
        timeout=300,
    )
    assert result.returncode in (0, 1), result.stderr
    violations = json.loads(result.stdout or "[]")
    by_rule: dict[str, int] = {}
    for item in violations:
        by_rule[item["code"]] = by_rule.get(item["code"], 0) + 1
    files = sorted({Path(v["filename"]).relative_to(REPO).as_posix() for v in violations})
    analysed = sorted(
        p.relative_to(REPO).as_posix()
        for p in APP.rglob("*.py")
        if not {"__pycache__", ".ruff_cache", ".pytest_cache"} & set(p.parts)
    )
    shown = subprocess.run(
        [sys.executable, "-m", "ruff", "check", str(APP), "--isolated", "--show-files"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=REPO,
        timeout=300,
    )
    checked = sorted(
        Path(line.strip()).resolve().relative_to(REPO).as_posix()
        for line in shown.stdout.splitlines()
        if line.strip().endswith(".py")
    )
    ruff = tomllib.loads((APP / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["ruff"]
    lint = ruff.get("lint", {})
    excluded = [
        p.relative_to(REPO).as_posix()
        for name in [*ruff.get("exclude", []), *ruff.get("extend-exclude", [])]
        for p in (APP / name).rglob("*.py")
    ]
    project = {
        "line_length": ruff.get("line-length"),
        "max_doc_length": lint.get("pycodestyle", {}).get("max-doc-length"),
        "ignored_e_w": [r for r in lint.get("ignore", []) if r[:1] in ("E", "W")],
        "per_file_ignores": lint.get("per-file-ignores", {}),
        "excluded_python_files": excluded,
    }
    assert violations == [], {
        "violations": len(violations),
        "by_rule": by_rule,
        "files": len(files),
        "examples": [
            f"{Path(v['filename']).relative_to(REPO).as_posix()}:"
            f"{v['location']['row']} {v['code']} {v['message']}"
            for v in violations[:5]
        ],
    }
    assert any("/tests/" in p for p in analysed) and any("/migrations/" in p for p in analysed)
    assert checked == analysed, sorted(set(analysed) ^ set(checked))
    assert project == {
        "line_length": 99,
        "max_doc_length": 72,
        "ignored_e_w": [],
        "per_file_ignores": {},
        "excluded_python_files": [],
    }, project


# trace: NFR-LG-05
def test_it_087_no_card_data_items():
    from django.apps import apps

    from payments.gateway import PaymentRequest

    card = re.compile(
        r"card|cvv|cvc|credit|security_code|exp_(month|year)|expiry_(month|year)|^pan$", re.I
    )
    fields = [
        f"{m._meta.db_table}.{f.name}"
        for m in apps.get_models()
        for f in m._meta.get_fields()
        if hasattr(f, "column") and card.search(f.name)
    ]
    assert fields == [], fields
    inputs = []
    for template in (APP / "web" / "templates").rglob("*.html"):
        text = template.read_text(encoding="utf-8")
        inputs += [
            f"{template.name}:{n}" for n in re.findall(r'name="([^"]+)"', text) if card.search(n)
        ]
        assert not re.search(r"カード番号|セキュリティコード|クレジットカード", text), (
            template.name
        )
    assert inputs == [], inputs
    assert list(PaymentRequest.__dataclass_fields__) == [
        "order_number",
        "amount",
        "currency",
        "instruction",
    ]
    api_source = (APP / "orders" / "services.py").read_text(encoding="utf-8")
    payment_keys = set(re.findall(r'data\.get\("([a-z_]+)"', api_source))
    assert not [k for k in payment_keys if card.search(k)], payment_keys


# trace: NFR-EN-10
def test_it_088_adopted_versions_are_supported_until_2028_04_or_later():
    support_end = {
        "Django 5.2": "2028-04",
        "Python 3.12": "2028-10",
        "PostgreSQL 16": "2028-11",
    }  # NFR-EN-10 目標値
    django = _requirements()["django"]
    python = re.search(
        r"^FROM python:(\d+\.\d+)\.\d+", (APP / "Dockerfile").read_text(encoding="utf-8"), re.M
    )
    postgres = re.search(
        r"postgres:(\d+)\.\d+", (REPO / "compose.yaml").read_text(encoding="utf-8")
    )
    adopted = {
        "Django": ".".join(django.split(".")[:2]),
        "Python": python and python.group(1),
        "PostgreSQL": postgres and postgres.group(1),
    }
    assert adopted == {"Django": "5.2", "Python": "3.12", "PostgreSQL": "16"}, adopted
    assert all(support_end[f"{k} {v}"] >= "2028-04" for k, v in adopted.items())


# trace: NFR-SC-02
def test_it_089_production_settings_force_https_and_secure_cookies(tmp_path):
    script = r"""
import json, django, re
from django.core.management import call_command
django.setup()
call_command("migrate", verbosity=0)
from accounts.models import User
from django.utils import timezone
User.objects.create_user("https.buyer@example.com", "Https2027ab", "暗号 太郎", "buyer",
                         registered_at=timezone.now())
from django.test import Client
c = Client()
out = {}
for path in ("/", "/api/products", "/login"):
    r = c.get(path)
    out["GET " + path] = [r.status_code, r.get("Location"), len(r.content)]
r = c.post("/api/auth/login", data={"email": "https.buyer@example.com", "password": "Https2027ab"},
           content_type="application/json")
out["POST /api/auth/login"] = [r.status_code, r.get("Location"), r.content.decode()[:100]]
page = c.get("/login", secure=True)
hidden = dict(re.findall(r'name="([^"]+)" value="([^"]*)"', page.content.decode()))
form = {k: v for k, v in hidden.items() if k not in ("email", "password")}
form.update({"email": "https.buyer@example.com", "password": "Https2027ab"})
r = c.post("/login", form, secure=True, HTTP_REFERER="https://testserver/login")
out["secure_login_status"] = r.status_code
out["cookies"] = {k: {"secure": bool(v["secure"]), "httponly": bool(v["httponly"])}
                  for k, v in c.cookies.items()}
print(json.dumps(out, ensure_ascii=False))
"""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("MC_", "DJANGO_"))}
    env.update(
        {
            "MC_ENVIRONMENT": "production",
            "DJANGO_DEBUG": "false",
            "DJANGO_SECRET_KEY": os.urandom(32).hex(),
            "DJANGO_ALLOWED_HOSTS": "testserver,localhost",
            "MC_SQLITE_PATH": str(tmp_path / "prod.sqlite3"),
            "DJANGO_SETTINGS_MODULE": "config.settings",
            "PYTHONIOENCODING": "utf-8",
        }
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=APP,
        env=env,
        timeout=300,
    )
    assert result.returncode == 0, result.stderr[-3000:]
    out = json.loads(result.stdout.strip().splitlines()[-1])
    for key in ("GET /", "GET /api/products", "GET /login", "POST /api/auth/login"):
        status, location, *_ = out[key]
        assert status == 301 and location and location.startswith("https://"), (key, out[key])
    assert "token" not in out["POST /api/auth/login"][2]
    assert out["secure_login_status"] == 302, out
    for name in ("sessionid", "csrftoken"):
        assert out["cookies"].get(name, {}).get("secure") is True, out["cookies"]


# trace: NFR-LG-01
def test_it_090_no_file_output_and_payment_request_without_personal_data():
    pattern = re.compile(
        r"Content-Disposition|text/csv|application/pdf|FileResponse|attachment;|csv\.writer|reportlab|"
        r"openpyxl|xlsxwriter",
        re.I,
    )
    sources = _production_sources() + sorted((APP / "web" / "templates").rglob("*.html"))
    hits = [
        f"{p.relative_to(REPO)}:{n}"
        for p in sources
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if pattern.search(line)
    ]
    assert hits == [], hits
    from payments.gateway import PaymentRequest

    assert list(PaymentRequest.__dataclass_fields__) == [
        "order_number",
        "amount",
        "currency",
        "instruction",
    ]
    tree = ast.parse((APP / "orders" / "services.py").read_text(encoding="utf-8"))
    calls = [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and getattr(n.func, "attr", getattr(n.func, "id", None)) == "PaymentRequest"
    ]
    assert calls, "PaymentRequest construction not found"
    for call in calls:
        assert sorted(k.arg for k in call.keywords) == [
            "amount",
            "currency",
            "instruction",
            "order_number",
        ], ast.unparse(call)
        values = ast.unparse(call)
        assert not re.search(r"email|name|address|phone|postal|recipient", values, re.I), values
