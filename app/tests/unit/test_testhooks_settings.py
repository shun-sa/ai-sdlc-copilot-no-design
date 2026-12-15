# trace: NFR-OM-06, NFR-OM-17, NFR-SC-02, NFR-SC-10
"""Unit tests of the ENV-01 test states (NFR-OM-06) and environment-dependent settings (NFR-OM-17, VUL-08).

Settings are evaluated in a separate Python process per case so that the environment variables of each case are
read exactly as at start-up (no production database or credential is used: the cases fail or pass during import)."""

import json
import os
import subprocess
import sys
from io import StringIO
from pathlib import Path

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from core import testhooks

APP_DIR = Path(__file__).resolve().parents[2]


# trace: NFR-OM-06
def test_test_hook_state_is_shared_through_the_state_file(settings):
    """[NFR-OM-06] normal-case:
    (1)時刻固定(2)模擬決済の遅延・障害(3)注文確定途中の障害を設定・解除でき、状態ファイル経由で共有される
    """
    assert testhooks.get_state() == {}
    state = testhooks.set_state(
        fixed_now="2027-04-01T10:00:00+09:00",
        payment_delay_seconds=11,
        payment_fault="connection_error",
        fail_order_confirmation=True,
    )
    assert state["payment_fault"] == "connection_error"
    with open(settings.TEST_HOOKS_FILE, encoding="utf-8") as handle:
        assert json.load(handle)["payment_delay_seconds"] == 11
    assert testhooks.get("fail_order_confirmation") is True
    testhooks.set_state(payment_fault=None)
    assert "payment_fault" not in testhooks.get_state()
    testhooks.clear()
    assert testhooks.get_state() == {}


# trace: NFR-OM-06
@pytest.mark.parametrize(
    "values",
    [{"unknown_key": 1}, {"payment_fault": "explode"}, {"fixed_now": "2027/04/01 10:00"}],
)
def test_test_hook_rejects_undefined_states(values):
    """[NFR-OM-06] invalid-input: 定義外の状態・障害種別・ISO 8601でない時刻は設定できない"""
    with pytest.raises(ValueError):
        testhooks.set_state(**values)
    assert testhooks.get_state() == {}


# trace: NFR-OM-06
def test_test_hooks_cannot_be_used_when_disabled(settings):
    """[NFR-OM-06] security: 試験用状態が無効（本番相当）の場合は設定・解除できず、参照しても状態は空"""
    testhooks.set_state(fail_order_confirmation=True)
    settings.TEST_HOOKS_ENABLED = False
    assert testhooks.get_state() == {}
    with pytest.raises(RuntimeError):
        testhooks.set_state(fail_order_confirmation=True)
    with pytest.raises(RuntimeError):
        testhooks.clear()


# trace: NFR-OM-06
@pytest.mark.parametrize("content", ["{broken", "[1, 2]"])
def test_unreadable_test_hook_file_means_no_state(settings, content):
    """[NFR-OM-06] exception: 状態ファイルが壊れている・オブジェクトでない場合は状態なしとして扱う"""
    Path(settings.TEST_HOOKS_FILE).write_text(content, encoding="utf-8")
    assert testhooks.get_state() == {}


# trace: NFR-OM-06
def test_test_hooks_command_sets_and_clears_states():
    """[NFR-OM-06] normal-case: manage.py test_hooks で(1)〜(3)の状態を1回の操作で設定・解除できる"""
    out = StringIO()
    call_command(
        "test_hooks",
        "--now",
        "2027-04-30T23:59:59.900+09:00",
        "--payment-delay",
        "11",
        "--payment-fault",
        "invalid_result",
        "--fail-order-confirmation",
        stdout=out,
    )
    shown = json.loads(out.getvalue())
    assert shown == {
        "fixed_now": "2027-04-30T23:59:59.900+09:00",
        "payment_delay_seconds": 11.0,
        "payment_fault": "invalid_result",
        "fail_order_confirmation": True,
    }
    out = StringIO()
    call_command(
        "test_hooks",
        "--real-time",
        "--payment-delay",
        "0",
        "--no-payment-fault",
        "--no-fail-order-confirmation",
        stdout=out,
    )
    assert json.loads(out.getvalue()) == {}
    call_command("test_hooks", "--fail-order-confirmation", stdout=StringIO())
    out = StringIO()
    call_command("test_hooks", "--clear", "--show", stdout=out)
    assert json.loads(out.getvalue()) == {}


# trace: NFR-OM-06
def test_test_hooks_command_refuses_invalid_or_disabled_use(settings):
    """[NFR-OM-06] invalid-input: 不正な時刻指定はエラー、試験用状態が無効な環境ではコマンドを拒否する"""
    with pytest.raises(CommandError):
        call_command("test_hooks", "--now", "yesterday", stdout=StringIO())
    settings.TEST_HOOKS_ENABLED = False
    with pytest.raises(CommandError):
        call_command("test_hooks", "--clear", stdout=StringIO())


# trace: NFR-OM-17
def _settings_probe(overrides: dict, remove=()):
    env = {key: value for key, value in os.environ.items() if not key.startswith(("PYTEST", "COV_", "COVERAGE"))}
    env.update(
        {
            "DJANGO_SECRET_KEY": "probe-only-not-a-secret",
            "DB_ENGINE": "postgresql",
            "DJANGO_DEBUG": "false",
            "MINICOMMERCE_TEST_HOOKS_ENABLED": "false",
            "MINICOMMERCE_ENV": "test",
        }
    )
    env.update(overrides)
    for key in remove:
        env.pop(key, None)
    code = (
        "import json\n"
        "from django.core.exceptions import ImproperlyConfigured\n"
        "try:\n"
        "    import config.settings as s\n"
        "    print(json.dumps({'ok': True, 'production': s.IS_PRODUCTION, 'secure': s.SESSION_COOKIE_SECURE,"
        " 'ssl': getattr(s, 'SECURE_SSL_REDIRECT', False), 'hooks': s.TEST_HOOKS_ENABLED,"
        " 'engine': s.DATABASES['default']['ENGINE'], 'host': s.DATABASES['default'].get('HOST'),"
        " 'hosts': s.ALLOWED_HOSTS, 'log_file': s.LOG_FILE}))\n"
        "except ImproperlyConfigured:\n"
        "    print(json.dumps({'ok': False}))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=APP_DIR, env=env, capture_output=True, text=True, timeout=60, check=True
    )
    return json.loads(result.stdout.strip().splitlines()[-1])


# trace: NFR-OM-17, NFR-SC-02
def test_missing_environment_kind_runs_with_production_protections():
    """[NFR-OM-17, NFR-SC-02] security:
    環境種別未設定は本番相当（Secure Cookie・HTTPSリダイレクト）として起動し、試験用・開発用の扱いにしない
    """
    result = _settings_probe({}, remove=("MINICOMMERCE_ENV",))
    assert result["ok"] and result["production"] and result["secure"] and result["ssl"]
    assert result["hooks"] is False


# trace: NFR-OM-17, NFR-SC-02
@pytest.mark.parametrize("value", ["", "   "])
def test_empty_https_setting_in_production_keeps_https_only(value):
    """[NFR-OM-17, NFR-SC-02] security:
    本番環境は HTTPS のみ（NFR-SC-02）。環境ごとの設定値（NFR-OM-17）で HTTPS の指定を空のまま設定しても、未設定と同じく
    HTTPS への誘導と Secure Cookie を無効にしない（空の値を無効の指定として扱わない）
    """
    result = _settings_probe(
        {
            "MINICOMMERCE_ENV": "production",
            "DJANGO_SECURE_SSL_REDIRECT": value,
            "DJANGO_SECURE_HSTS_SECONDS": "",
            "DJANGO_SECURE_PROXY_SSL_HEADER": "",
        }
    )
    assert result["ok"] and result["production"] is True
    assert result["ssl"] is True and result["secure"] is True and result["hooks"] is False


# trace: NFR-OM-17, NFR-OM-06, NFR-SC-10
@pytest.mark.parametrize(
    ("overrides", "remove"),
    [
        ({"DB_ENGINE": "sqlite"}, ("MINICOMMERCE_ENV",)),
        ({"MINICOMMERCE_ENV": "production", "MINICOMMERCE_TEST_HOOKS_ENABLED": "true"}, ()),
        ({"MINICOMMERCE_ENV": "production", "DJANGO_DEBUG": "true"}, ()),
        ({"MINICOMMERCE_ENV": "prod"}, ()),
        ({"DJANGO_SECRET_KEY": ""}, ()),
        ({"DB_ENGINE": "mysql"}, ()),
    ],
)
def test_unsafe_or_undefined_settings_are_rejected_at_start_up(overrides, remove):
    """[NFR-OM-17, NFR-OM-06, NFR-SC-10] security:
    本番での試験用状態・DEBUG・SQLite、定義外の環境種別・DB種別、秘密鍵未設定は起動時に拒否する
    """
    assert _settings_probe(overrides, remove)["ok"] is False


# trace: NFR-OM-17
def test_environment_values_are_reflected_without_code_change():
    """[NFR-OM-17] normal-case:
    環境ごとに異なる設定値（接続先・許可ホスト・ログ出力先・試験用状態）を環境変数だけで変更できる
    """
    result = _settings_probe(
        {
            "MINICOMMERCE_ENV": "test",
            "DB_HOST": "db-test.example",
            "DJANGO_ALLOWED_HOSTS": "a.example, b.example",
            "LOG_FILE": "",
            "MINICOMMERCE_TEST_HOOKS_ENABLED": "true",
        }
    )
    assert result["ok"] and result["production"] is False and result["secure"] is False
    assert result["host"] == "db-test.example" and result["hosts"] == ["a.example", "b.example"]
    assert result["hooks"] is True and result["engine"] == "django.db.backends.postgresql"
    sqlite = _settings_probe({"MINICOMMERCE_ENV": "development", "DB_ENGINE": "sqlite", "LOG_FILE": "app.log"})
    assert sqlite["ok"] and sqlite["engine"] == "django.db.backends.sqlite3" and sqlite["log_file"] == "app.log"
