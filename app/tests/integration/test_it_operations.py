# trace: NFR-OM-05, NFR-OM-06, NFR-OM-17, FR-011, FR-024, FR-030, FR-031, SCR-001
"""Integration tests: ENV-01 operation functions - one-operation start of all components (separate compose
project from a stopped state), the test-state hooks (1)-(3) through the operator command, and environment-specific
settings changed without program changes (NFR-OM-05, NFR-OM-06, NFR-OM-17 functional aspects).

Only the functional checks are executed; the operation time measurements of these requirements are excluded
from this experiment (OPERATIONS_MEASUREMENT case designs).
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
from pathlib import Path

import pytest
from django.conf import settings
from django.db import connection
from rest_framework.test import APIClient

from orders.models import Order, PaymentRecord
from tests.integration._helpers import BUYER_A, SHIPPING, add_items, api_login, pay

pytestmark = pytest.mark.django_db

REPO = Path(settings.BASE_DIR).parent


# trace: NFR-OM-05
def _compose(project, override, *args, timeout=600):
    command = ["docker", "compose", "-p", project, "-f", str(REPO / "compose.yaml"), "-f", str(override), *args]
    return subprocess.run(command, cwd=str(REPO), capture_output=True, timeout=timeout)


# trace: NFR-OM-05, SCR-001
def test_one_start_operation_brings_up_all_components_and_the_product_list():
    """NFR-OM-05 (functional aspect): starting from a state where no component of a separate compose project runs,
    a single ``docker compose up -d`` starts the application and the database (healthy) and SCR-001 (商品一覧) is
    served; the project is removed afterwards (the ENV-01 stack in use is not touched)."""
    project = "mc-it-om05-" + uuid.uuid4().hex[:8]
    with tempfile.TemporaryDirectory() as folder:
        override = Path(folder) / "override.yaml"
        override.write_text(
            "services:\n  db:\n    ports: !override\n      - \"127.0.0.1:15432:5432\"\n"
            "  app:\n    ports: !override\n      - \"127.0.0.1:18000:8000\"\n",
            encoding="utf-8",
        )
        try:
            assert _compose(project, override, "ps", "-q").stdout.strip() == b""
            started = _compose(project, override, "up", "-d")
            assert started.returncode == 0, started.stderr.decode("utf-8", "replace")[-2000:]
            html, deadline = "", time.monotonic() + 180
            while time.monotonic() < deadline:
                try:
                    with urllib.request.urlopen("http://127.0.0.1:18000/", timeout=5) as response:
                        if response.status == 200:
                            html = response.read().decode("utf-8")
                            break
                except OSError:
                    time.sleep(2)
            assert "商品一覧｜MiniCommerce" in html
            states = _compose(project, override, "ps", "--format", "json").stdout.decode("utf-8")
            rows = [json.loads(line) for line in states.splitlines() if line.strip()]
            assert {row["Service"]: row["State"] for row in rows} == {"app": "running", "db": "running"}
            assert next(row for row in rows if row["Service"] == "db")["Health"] == "healthy"
        finally:
            _compose(project, override, "down", "-v", "--rmi", "local", timeout=300)


# trace: NFR-OM-06
def _hooks_command(*args):
    env = {**os.environ, "MINICOMMERCE_ENV": "test", "MINICOMMERCE_TEST_HOOKS_ENABLED": "true",
           "MINICOMMERCE_TEST_HOOKS_FILE": settings.TEST_HOOKS_FILE, "PYTHONIOENCODING": "utf-8"}
    result = subprocess.run([sys.executable, "manage.py", "test_hooks", *args], cwd=str(settings.BASE_DIR), env=env,
                            capture_output=True, timeout=120)
    return result.returncode, result.stdout.decode("utf-8"), result.stderr.decode("utf-8")


# trace: NFR-OM-06, FR-024, FR-030, FR-031
def test_test_states_can_be_set_and_reproduced_only_outside_production(world):
    """NFR-OM-06 (functional aspect): through the operator command the states (1) current time (sub-second) for a
    coupon boundary, (2) delayed / unreachable / malformed mock payment answers and (3) a fault in the middle of
    order confirmation are set and observed through the Web API; clearing restores normal behaviour; in
    production the same states cannot be set (start-up refused)."""
    client = api_login(BUYER_A)
    add_items(client, world, [("PAN-IT-24", 1)])
    code, _, err = _hooks_command("--now", "2027-04-01T10:00:00.999+09:00")
    assert code == 0, err
    assert client.post("/api/cart/coupon", {"coupon_code": "FUTURE-500"},
                       format="json").json()["error"]["code"] == "COUPON_NOT_YET_VALID"
    assert _hooks_command("--now", "2027-04-01T10:00:01+09:00")[0] == 0
    assert client.post("/api/cart/coupon", {"coupon_code": "FUTURE-500"}, format="json").status_code == 200
    assert _hooks_command("--fail-order-confirmation")[0] == 0
    assert client.post("/api/orders", SHIPPING, format="json").status_code == 500
    assert Order.objects.count() == 0 and world.stock("PAN-IT-24") == 10
    assert _hooks_command("--no-fail-order-confirmation")[0] == 0
    order = client.post("/api/orders", SHIPPING, format="json").json()
    for fault in ("connection_error", "approved_invalid_reference"):
        assert _hooks_command("--payment-fault", fault)[0] == 0
        assert pay(client, order["order_id"]).status_code == 502
    assert _hooks_command("--clear", "--now", "2027-04-01T10:05:00+09:00", "--payment-delay", "2")[0] == 0
    started = time.monotonic()
    assert pay(client, order["order_id"]).status_code == 200
    assert 2 <= time.monotonic() - started < 10
    assert list(PaymentRecord.objects.order_by("id").values_list("result", flat=True)) == ["error", "error",
                                                                                          "approved"]
    env = {**os.environ, "MINICOMMERCE_ENV": "production", "MINICOMMERCE_TEST_HOOKS_ENABLED": "true",
           "DJANGO_DEBUG": "false"}
    refused = subprocess.run([sys.executable, "manage.py", "test_hooks", "--now", "2030-01-01T00:00:00+09:00"],
                             cwd=str(settings.BASE_DIR), env=env, capture_output=True, timeout=120)
    assert refused.returncode != 0
    disabled = subprocess.run([sys.executable, "manage.py", "test_hooks", "--now", "2030-01-01T00:00:00+09:00"],
                              cwd=str(settings.BASE_DIR), env={**env, "MINICOMMERCE_TEST_HOOKS_ENABLED": "false"},
                              capture_output=True, timeout=120)
    assert disabled.returncode != 0


# trace: NFR-OM-17
def _django(code: str, **overrides):
    env = {**os.environ, "MINICOMMERCE_ENV": "test", **overrides, "PYTHONIOENCODING": "utf-8"}
    result = subprocess.run([sys.executable, "-c", "import django, json; django.setup(); from django.conf import "
                             "settings as s; " + code], cwd=str(settings.BASE_DIR), env={
                                 **env, "DJANGO_SETTINGS_MODULE": "config.settings"}, capture_output=True, timeout=120)
    return result.returncode, result.stdout.decode("utf-8").strip(), result.stderr.decode("utf-8", "replace")


# trace: NFR-OM-17, FR-011
def test_environment_specific_settings_change_without_program_changes(world, tmp_path):
    """NFR-OM-17 (functional aspect): connection target, secret, allowed hosts, log file, test-hook enablement and the
    production protections are switched only by environment values (same program): each value is reflected by
    the started application, and a log file given by LOG_FILE receives the JSON Lines of a request."""
    code, out, err = _django("print(json.dumps([s.ALLOWED_HOSTS, s.DATABASES['default']['NAME'], "
                             "s.TEST_HOOKS_ENABLED, s.SESSION_COOKIE_SECURE, s.LOG_FILE]))",
                             DJANGO_ALLOWED_HOSTS="shop.example.test,localhost", DB_NAME="other_db",
                             MINICOMMERCE_TEST_HOOKS_ENABLED="false", LOG_FILE=str(tmp_path / "app.log"))
    assert code == 0, err
    assert json.loads(out) == [["shop.example.test", "localhost"], "other_db", False, False, str(tmp_path / "app.log")]
    code, out, err = _django("print(json.dumps([s.SESSION_COOKIE_SECURE, s.CSRF_COOKIE_SECURE, s.DEBUG]))",
                             MINICOMMERCE_ENV="production", MINICOMMERCE_TEST_HOOKS_ENABLED="false",
                             DJANGO_DEBUG="false")
    assert code == 0, err
    assert json.loads(out) == [True, True, False]
    assert _django("print(1)", DJANGO_SECRET_KEY="")[0] != 0
    log_file = tmp_path / "request.log"
    env = {**os.environ, "MINICOMMERCE_ENV": "test", "LOG_FILE": str(log_file), "PYTHONIOENCODING": "utf-8",
           "DJANGO_SETTINGS_MODULE": "config.settings", "DB_NAME": connection.settings_dict["NAME"]}
    script = ("import django; django.setup(); from django.test import Client; "
              "print(Client(HTTP_HOST='localhost').get('/api/categories').status_code)")
    result = subprocess.run([sys.executable, "-c", script], cwd=str(settings.BASE_DIR), env=env, capture_output=True,
                            timeout=120)
    assert result.stdout.decode().strip().endswith("200"), result.stderr.decode("utf-8", "replace")[-2000:]
    lines = [json.loads(line) for line in log_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert any(line.get("log_type") == "access" and line.get("path") == "/api/categories" for line in lines)
    assert APIClient().get("/api/categories").status_code == 200
