# trace: NFR-OM-17, NFR-SC-10, NFR-SC-09, NFR-SC-07, NFR-OM-06
# trace: NFR-EN-08, NFR-EN-09, IFR-001
"""Environment-specific settings (NFR-OM-17): every environment value
comes from environment variables, production refuses unsafe combinations
(NFR-SC-10, NFR-OM-06) and the session/cookie rules (NFR-SC-09). The
settings module is executed in isolation for each environment so the
running test configuration is never changed."""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

import pytest
from django.core.exceptions import ImproperlyConfigured

APP_DIR = Path(__file__).resolve().parents[2]
SETTINGS_FILE = APP_DIR / "config" / "settings.py"
ENV_NAMES = (
    "MC_ENVIRONMENT",
    "DJANGO_DEBUG",
    "DJANGO_SECRET_KEY",
    "DJANGO_ALLOWED_HOSTS",
    "DJANGO_CSRF_TRUSTED_ORIGINS",
    "MC_TEST_HOOKS_ENABLED",
    "MC_DB_ENGINE",
    "MC_DB_HOST",
    "MC_DB_PORT",
    "MC_DB_NAME",
    "MC_DB_USER",
    "MC_DB_PASSWORD",
    "MC_DB_CONN_MAX_AGE",
    "MC_DB_TEST_NAME",
    "MC_SQLITE_PATH",
    "DJANGO_SECURE_SSL_REDIRECT",
    "DJANGO_SECURE_HSTS_SECONDS",
    "DJANGO_BEHIND_TLS_PROXY",
    "MC_LOG_LEVEL",
    "MC_STATIC_ROOT",
    "MC_PAYMENT_TIMEOUT_SECONDS",
)


# trace: NFR-OM-17
@pytest.fixture
def load(monkeypatch):
    def run(**env) -> dict:
        for name in ENV_NAMES:
            monkeypatch.delenv(name, raising=False)
        for name, value in env.items():
            monkeypatch.setenv(name, value)
        return runpy.run_path(str(SETTINGS_FILE))

    return run


# trace: NFR-OM-17, NFR-SC-10, NFR-OM-06, NFR-SC-07
class TestEnvironmentGuards:
    def test_environment_must_be_stated(self, load):
        with pytest.raises(ImproperlyConfigured):
            load()

    def test_unknown_environment_is_refused(self, load):
        with pytest.raises(ImproperlyConfigured):
            load(MC_ENVIRONMENT="staging")

    @pytest.mark.parametrize(
        "env",
        [
            {"DJANGO_DEBUG": "true", "DJANGO_SECRET_KEY": "k" * 50},
            {"MC_TEST_HOOKS_ENABLED": "true", "DJANGO_SECRET_KEY": "k" * 50},
            {},
        ],
    )
    def test_production_refuses_debug_test_hooks_and_missing_secret(self, load, env):
        with pytest.raises(ImproperlyConfigured):
            load(MC_ENVIRONMENT="production", **env)

    def test_non_production_generates_an_ephemeral_secret(self, load):
        first = load(MC_ENVIRONMENT="development")["SECRET_KEY"]
        second = load(MC_ENVIRONMENT="development")["SECRET_KEY"]
        assert len(first) >= 50 and first != second


# trace: NFR-OM-17, NFR-SC-09, NFR-SC-10, IFR-001
class TestEnvironmentValues:
    def test_production_security_settings(self, load):
        values = load(
            MC_ENVIRONMENT=" Production ",
            DJANGO_SECRET_KEY="k" * 50,
            DJANGO_ALLOWED_HOSTS="shop.example,",
            DJANGO_BEHIND_TLS_PROXY="yes",
            DJANGO_SECURE_HSTS_SECONDS="31536000",
        )
        assert values["IS_PRODUCTION"] is True and values["DEBUG"] is False
        assert values["SESSION_COOKIE_SECURE"] is True and values["CSRF_COOKIE_SECURE"] is True
        assert values["SECURE_SSL_REDIRECT"] is True
        assert values["SECURE_HSTS_SECONDS"] == 31536000
        assert values["SECURE_PROXY_SSL_HEADER"] == ("HTTP_X_FORWARDED_PROTO", "https")
        assert values["ALLOWED_HOSTS"] == ["shop.example"]
        assert values["MC_TEST_HOOKS_ENABLED"] is False

    def test_production_without_allowed_hosts_is_closed(self, load):
        values = load(MC_ENVIRONMENT="production", DJANGO_SECRET_KEY="k" * 50)
        assert values["ALLOWED_HOSTS"] == []
        assert "SECURE_PROXY_SSL_HEADER" not in values

    def test_development_defaults(self, load):
        values = load(MC_ENVIRONMENT="development", MC_TEST_HOOKS_ENABLED="on", DJANGO_DEBUG="0")
        assert values["SESSION_COOKIE_SECURE"] is False
        assert values["MC_TEST_HOOKS_ENABLED"] is True and values["DEBUG"] is False
        assert "localhost" in values["ALLOWED_HOSTS"]
        assert "SECURE_SSL_REDIRECT" not in values

    def test_session_and_cookie_rules(self, load):
        values = load(MC_ENVIRONMENT="test")
        assert values["SESSION_COOKIE_AGE"] == 30 * 60 == values["MC_SESSION_INACTIVITY_SECONDS"]
        assert values["SESSION_SAVE_EVERY_REQUEST"] is True
        assert values["SESSION_COOKIE_HTTPONLY"] is True
        assert values["MC_API_TOKEN_TTL_SECONDS"] == 24 * 60 * 60
        assert "MD5PasswordHasher" not in str(values.get("PASSWORD_HASHERS", ""))

    def test_postgresql_connection_comes_from_environment(self, load):
        values = load(
            MC_ENVIRONMENT="test",
            MC_DB_HOST="db.internal",
            MC_DB_NAME="mc",
            MC_DB_USER="u",
            MC_DB_PASSWORD="p",
            MC_DB_PORT="6543",
            MC_DB_CONN_MAX_AGE="60",
        )
        database = values["DATABASES"]["default"]
        assert database["ENGINE"] == "django.db.backends.postgresql"
        assert (
            database["HOST"],
            database["PORT"],
            database["NAME"],
            database["USER"],
            database["PASSWORD"],
            database["CONN_MAX_AGE"],
        ) == ("db.internal", "6543", "mc", "u", "p", 60)

    def test_sqlite_path_and_invalid_engine(self, load, tmp_path):
        values = load(MC_ENVIRONMENT="test", MC_SQLITE_PATH=str(tmp_path / "x.sqlite3"))
        assert values["DATABASES"]["default"]["NAME"] == str(tmp_path / "x.sqlite3")
        with pytest.raises(ImproperlyConfigured):
            load(MC_ENVIRONMENT="test", MC_DB_ENGINE="mysql")

    def test_payment_wait_limit_cannot_be_changed_by_environment(self, load):
        values = load(MC_ENVIRONMENT="test", MC_PAYMENT_TIMEOUT_SECONDS="1")
        assert values["MC_PAYMENT_TIMEOUT_SECONDS"] == 10
        assert values["MC_PAYMENT_GATEWAY"] == "payments.mock.MockPaymentGateway"

    def test_log_level_and_static_root(self, load):
        values = load(MC_ENVIRONMENT="test", MC_LOG_LEVEL="warning", MC_STATIC_ROOT="/tmp/static")
        assert values["LOG_LEVEL"] == "WARNING" and values["STATIC_ROOT"] == "/tmp/static"


# trace: NFR-EN-08, NFR-EN-09
@pytest.mark.django_db
class TestEntryPoints:
    def test_wsgi_application_is_available(self):
        from config import wsgi

        assert callable(wsgi.application)

    def test_manage_py_runs_django_commands(self, monkeypatch, capsys):
        monkeypatch.setattr(sys, "argv", ["manage.py", "check"])
        runpy.run_path(str(APP_DIR / "manage.py"), run_name="__main__")
        assert "no issues" in capsys.readouterr().out
