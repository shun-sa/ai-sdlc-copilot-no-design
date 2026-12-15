# trace: NFR-OM-15
"""IT-080 (operation test on ENV-01, NFR-OM-15): program update with
a data structure change and start-up, then one rollback to the program
before the update and to the data state right before the update,
carried out with the procedure of app/README.md 9 and timed.

The procedure runs on a throw-away copy of the deployment (app/ and
compose.yaml copied to a temporary directory outside the repository and
put under a local git repository there), so that the `git checkout`
steps of the manual never touch the repository under test. The updated
version is the current version plus one rehearsal migration that adds a
column to an existing table and creates a table (data structure change
applied by the start-up `migrate`). ENV-01 holds the 3-year data volume
(VDC-01〜VDC-03 restored from the backup of 12.2), the measurement
condition of NFR-OM-15. Expected values come from NFR-OM-15: update and
rollback within 120 minutes, and the rollback restores the program and
the data state right before the update.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from tests.integration import _vdc, prepare_vdc
from tests.integration._env01 import URL, Env01, base_compose_args, write_artifact
from tests.integration._helpers import Http

REPO = Path(__file__).resolve().parents[3]
PROJECT = "mc-it-ops"
LIMIT_SECONDS = 120 * 60  # NFR-OM-15: 120 minutes including the rollback
COPY_IGNORE = shutil.ignore_patterns(
    "__pycache__", "*.pyc", ".pytest_cache", ".ruff_cache", "*.sqlite3", "staticfiles"
)
REHEARSAL_MIGRATION = '''from django.db import migrations


class Migration(migrations.Migration):
    """Rehearsal update of NFR-OM-15 (integration test only)."""

    dependencies = [("orders", "0002_order_number_counter")]

    operations = [
        migrations.RunSQL(
            sql=[
                "ALTER TABLE mc_order ADD COLUMN it_rehearsal_note varchar(20) NULL",
                "CREATE TABLE mc_it_rehearsal (id bigserial PRIMARY KEY,"
                " created_at timestamptz NOT NULL DEFAULT now())",
            ],
            reverse_sql=[
                "DROP TABLE mc_it_rehearsal",
                "ALTER TABLE mc_order DROP COLUMN it_rehearsal_note",
            ],
        )
    ]
'''
STATE_SQL = """
select 'orders', count(*)::text || ':' || coalesce(max(id), 0)::text || ':'
       || coalesce(md5(string_agg(id::text || status, ',' order by id)), '')
  from mc_order
union all select 'order_items', count(*)::text from mc_order_item
union all select 'payments', count(*)::text from mc_payment_record
union all select 'status_history', count(*)::text from mc_order_status_history
union all select 'carts', count(*)::text || ':'
       || coalesce(md5(string_agg(id::text || status, ',' order by id)), '')
  from mc_cart
union all select 'cart_items', count(*)::text || ':'
       || coalesce(md5(string_agg(id::text || ':' || quantity::text, ','
                                  order by id)), '')
  from mc_cart_item
union all select 'users', count(*)::text from mc_user
union all select 'api_tokens', count(*)::text from mc_api_token
union all select 'audit_log', count(*)::text from mc_audit_log
union all select 'stock', coalesce(sum(stock_quantity), 0)::text from mc_sku;
"""
STRUCTURE_SQL = """
select (select count(*) from information_schema.columns
         where table_name = 'mc_order' and column_name = 'it_rehearsal_note')::text,
       (select count(*) from information_schema.tables
         where table_name = 'mc_it_rehearsal')::text,
       (select count(*) from django_migrations
         where app = 'orders' and name = '0003_it_rehearsal')::text;
"""


# trace: NFR-OM-15
def _git(workdir: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(workdir), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
    )
    assert result.returncode == 0, (args, result.stderr)
    return result.stdout.strip()


# trace: NFR-OM-15
def _deployment(workdir: Path) -> tuple[str, str]:
    """Copies the deployment and commits the version before the update
    and the updated version (rehearsal migration)."""
    shutil.copytree(REPO / "app", workdir / "app", ignore=COPY_IGNORE)
    shutil.copy2(REPO / "compose.yaml", workdir / "compose.yaml")
    _git(workdir, "init", "-q")
    _git(workdir, "config", "core.autocrlf", "false")
    _git(workdir, "config", "user.name", "integration-test")
    _git(workdir, "config", "user.email", "integration-test@example.test")
    _git(workdir, "add", "-A")
    _git(workdir, "commit", "-q", "-m", "version before the update")
    before = _git(workdir, "rev-parse", "HEAD")
    migration = workdir / "app" / "orders" / "migrations" / "0003_it_rehearsal.py"
    migration.write_text(REHEARSAL_MIGRATION, encoding="utf-8", newline="\n")
    _git(workdir, "add", "-A")
    _git(workdir, "commit", "-q", "-m", "updated version (rehearsal migration)")
    after = _git(workdir, "rev-parse", "HEAD")
    _git(workdir, "checkout", "-q", before)
    return before, after


# trace: NFR-OM-15
def _compose_for(workdir: Path) -> list[str]:
    argv = list(base_compose_args())
    argv[argv.index("--project-directory") + 1] = str(workdir)
    compose_file = argv.index(str(REPO / "compose.yaml"))
    argv[compose_file] = str(workdir / "compose.yaml")
    return argv


# trace: NFR-OM-15
def _restore_vdc(env: Env01, backup: dict) -> None:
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
        "--no-owner --single-transaction /tmp/vdc.dump && rm -f /tmp/vdc.dump "
        '&& psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "ANALYZE;"',
        timeout=3600,
    )
    assert restored.returncode == 0, restored.stderr[-2000:]
    assert env("start", "app", timeout=300).returncode == 0
    env.wait_ready()


# trace: NFR-OM-15
def _state(env: Env01) -> dict:
    return {row[0]: row[1] for row in env.psql(STATE_SQL)}


# trace: NFR-OM-15
def _step(log: list, name: str, result: subprocess.CompletedProcess) -> None:
    log.append(
        {"step": name, "exit_code": result.returncode, "stderr_tail": (result.stderr or "")[-300:]}
    )
    assert result.returncode == 0, (name, result.stderr[-2000:])


# trace: NFR-OM-15
def _post_update_order(number: int) -> tuple[str, int]:
    """A buyer logs in and places an order on the updated version."""
    buyer = Http(URL, timeout=120)
    login = buyer.post(
        "/api/auth/login",
        json={"email": _vdc.buyer_email(number), "password": _vdc.buyer_password(number)},
    )
    assert login.status == 200, login
    buyer.token = login.json()["token"]
    for item in buyer.get("/api/cart").json().get("items", []):
        buyer.delete(f"/api/cart/items/{item['cart_item_id']}")
    product = Http(URL).get("/api/products").json()["results"][0]
    detail = Http(URL).get(f"/api/products/{product['product_id']}").json()
    sku = detail["skus"][0]
    added = buyer.post("/api/cart/items", json={"sku_id": sku["sku_id"], "quantity": 1})
    assert added.status == 200, added
    order = buyer.post(
        "/api/orders",
        json={
            "recipient_name": "更新 確認",
            "postal_code": "1000001",
            "prefecture_code": "13",
            "address1": "架空市",
            "address2": "",
            "phone": "0312345678",
        },
    )
    assert order.status == 201, order
    return buyer.token, order.json()["order_id"]


# trace: NFR-OM-15
def test_it_080_update_and_rollback_on_env01():
    backup = prepare_vdc.current_backup()
    assert backup is not None, "VDC-01〜03 backup (12.2) is not prepared"
    workdir = Path(tempfile.mkdtemp(prefix="mc-it-ops-deploy-"))
    save_dir = Path(tempfile.mkdtemp(prefix="mc-it-ops-save-"))
    save_file = save_dir / "mc-before-update.sql"
    env = Env01(_compose_for(workdir), PROJECT)
    record: dict = {
        "deployment_copy": "temporary directory outside the repository",
        "data": {
            k: backup["counts"][k] for k in ("orders", "order_items", "payments", "status_history")
        },
    }
    steps: list = []
    try:
        before, after = _deployment(workdir)
        record.update({"before_version": before, "updated_version": after})
        env.build_and_up()
        _restore_vdc(env, backup)
        state_before = _state(env)
        record["state_before_update"] = state_before
        # ------------------------------------------------ 9.1 update
        update_started = time.monotonic()
        record["update_started_at"] = datetime.now(UTC).isoformat()
        assert _git(workdir, "rev-parse", "HEAD") == before  # (2)
        _step(steps, "9.1(3) stop app", env("stop", "app", timeout=300))
        stopped = time.monotonic()
        _step(
            steps,
            "9.1(4) pg_dump",
            env(
                "exec",
                "-T",
                "db",
                "sh",
                "-c",
                'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f /tmp/mc-before-update.sql',
                timeout=3600,
            ),
        )
        _step(
            steps,
            "9.1(4) cp to save dir",
            env("cp", "db:/tmp/mc-before-update.sql", str(save_file), timeout=3600),
        )
        _git(workdir, "checkout", "-q", after)  # (5)
        _step(steps, "9.1(5) build app", env("build", "app", timeout=1800))
        _step(steps, "9.1(6) up -d", env("up", "-d", timeout=900))
        env.wait_ready(timeout=900)
        served_again = time.monotonic()
        _step(
            steps,
            "9.1(7) migrate --check",
            env.exec_app("python", "manage.py", "migrate", "--check", timeout=600),
        )
        assert Http(URL).get("/").status == 200
        update_seconds = time.monotonic() - update_started  # (8)
        structure_after_update = env.psql(STRUCTURE_SQL)[0]
        record.update(
            {
                "update_seconds": round(update_seconds, 1),
                "update_service_stop_seconds": round(served_again - stopped, 1),
                "structure_after_update": structure_after_update,
                "dump_bytes": save_file.stat().st_size,
            }
        )
        assert structure_after_update == ["1", "1", "1"], structure_after_update
        # data created on the updated version (must not survive the
        # rollback)
        token, new_order = _post_update_order(998)
        record["post_update_order_id"] = new_order
        # ------------------------------------------------ 9.2 rollback
        rollback_started = time.monotonic()
        record["rollback_started_at"] = datetime.now(UTC).isoformat()
        _step(steps, "9.2(2) stop app", env("stop", "app", timeout=300))
        stopped = time.monotonic()
        _step(
            steps,
            "9.2(3) cp save file to db",
            env("cp", str(save_file), "db:/tmp/mc-before-update.sql", timeout=3600),
        )
        _step(
            steps,
            "9.2(3) recreate db and load",
            env(
                "exec",
                "-T",
                "db",
                "sh",
                "-c",
                'dropdb -U "$POSTGRES_USER" --force "$POSTGRES_DB" && createdb -U '
                '"$POSTGRES_USER" -T template0 -E UTF8 "$POSTGRES_DB" && psql -U '
                '"$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 -q -o /dev/null '
                "-f /tmp/mc-before-update.sql",
                timeout=3600,
            ),
        )
        _git(workdir, "checkout", "-q", before)  # (4)
        _step(steps, "9.2(4) build app", env("build", "app", timeout=1800))
        _step(steps, "9.2(5) up -d", env("up", "-d", timeout=900))
        env.wait_ready(timeout=900)
        served_again = time.monotonic()
        _step(
            steps,
            "9.2(6) migrate --check",
            env.exec_app("python", "manage.py", "migrate", "--check", timeout=600),
        )
        assert Http(URL).get("/").status == 200
        rollback_seconds = time.monotonic() - rollback_started  # (7)
        state_after_rollback = _state(env)
        structure_after_rollback = env.psql(STRUCTURE_SQL)[0]
        order_left = env.scalar(f"select count(*) from mc_order where id = {int(new_order)};")
        me = Http(URL, token=token).get("/api/auth/me").status
        record.update(
            {
                "rollback_seconds": round(rollback_seconds, 1),
                "rollback_service_stop_seconds": round(served_again - stopped, 1),
                "total_seconds": round(update_seconds + rollback_seconds, 1),
                "limit_seconds": LIMIT_SECONDS,
                "state_after_rollback": state_after_rollback,
                "structure_after_rollback": structure_after_rollback,
                "post_update_order_left": order_left,
                "post_update_login_state_status": me,
            }
        )
        assert state_after_rollback == state_before, (state_before, state_after_rollback)
        assert structure_after_rollback == ["0", "0", "0"], structure_after_rollback
        assert order_left == "0" and me == 401, (order_left, me)
        assert update_seconds + rollback_seconds <= LIMIT_SECONDS, record
    finally:
        record["steps"] = steps
        # clean-up of README 9: the saved data inside and outside the db
        env("exec", "-T", "db", "rm", "-f", "/tmp/mc-before-update.sql", timeout=120)
        env.down()
        write_artifact("operation", "it-080-om15.json", record)
        _remove(save_dir)
        _remove(workdir)


# trace: NFR-OM-15
def _remove(path: Path) -> None:
    """Deletes a temporary directory (git objects are read-only on
    Windows)."""

    def writable(function, target, _error):
        os.chmod(target, 0o700)
        function(target)

    shutil.rmtree(path, onexc=writable)
