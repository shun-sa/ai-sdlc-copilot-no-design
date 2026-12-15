# trace: NFR-EN-02, NFR-EN-04, NFR-EN-09, NFR-OM-01, NFR-OM-06
# trace: NFR-OM-17, NFR-SC-02, NFR-SC-07, NFR-SC-09, NFR-SC-10
# trace: NFR-SC-19, NFR-SC-21, NFR-EN-05, NFR-US-05
"""MiniCommerce settings.

Every environment-specific value (DB connection, secret key, debug
flag, test hooks) is read from environment variables so the same code
runs against a disposable test DB or PostgreSQL 16 without code changes
(NFR-OM-17, NFR-SC-07).  Nothing secret is hard-coded here.
"""
from __future__ import annotations

import os
import secrets
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


# trace: NFR-OM-17
def _env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    return value


# trace: NFR-OM-17
def _env_bool(name: str, default: bool = False) -> bool:
    value = _env(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


# trace: NFR-OM-17
def _env_list(name: str, default: str) -> list[str]:
    return [item.strip() for item in (_env(name, default) or "").split(",") if item.strip()]


# ----------------------------------------------------------------------
# Environment
# ----------------------------------------------------------------------
# No implicit default (fail-closed, VUL-08 / NFR-OM-17): the environment
# must be stated explicitly, so a production deployment can never
# silently run with the development settings (no Secure cookie, no SSL
# redirect, ephemeral secret key). ENV-01 sets it through .env (see
# .env.example / compose.yaml).
MC_ENVIRONMENT = (_env("MC_ENVIRONMENT") or "").strip().lower()
if not MC_ENVIRONMENT:
    raise ImproperlyConfigured(
        "MC_ENVIRONMENT is not set. Set it explicitly to development, test or "
        "production (see .env.example)."
    )
if MC_ENVIRONMENT not in ("development", "test", "production"):
    raise ImproperlyConfigured("MC_ENVIRONMENT must be development, test or production.")
IS_PRODUCTION = MC_ENVIRONMENT == "production"

DEBUG = _env_bool("DJANGO_DEBUG", False)
if IS_PRODUCTION and DEBUG:
    # NFR-SC-10 / VUL-08: debug information must never be shown in
    # production.
    raise ImproperlyConfigured("DJANGO_DEBUG must be false in production.")

SECRET_KEY = _env("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if IS_PRODUCTION:
        raise ImproperlyConfigured("DJANGO_SECRET_KEY is required in production.")
    # Non-production fallback: an ephemeral random key (never a
    # hard-coded value).
    SECRET_KEY = secrets.token_urlsafe(50)

ALLOWED_HOSTS = _env_list(
    "DJANGO_ALLOWED_HOSTS", "" if IS_PRODUCTION else "localhost,127.0.0.1,[::1],app"
)
CSRF_TRUSTED_ORIGINS = _env_list("DJANGO_CSRF_TRUSTED_ORIGINS", "")

# Test-only states for NFR-OM-06 (fixed clock, payment mock failures,
# order failure injection).
MC_TEST_HOOKS_ENABLED = _env_bool("MC_TEST_HOOKS_ENABLED", False)
if IS_PRODUCTION and MC_TEST_HOOKS_ENABLED:
    raise ImproperlyConfigured(
        "MC_TEST_HOOKS_ENABLED cannot be enabled in production (NFR-OM-06)."
    )

# Payment service (IFR-001): in-process mock only; no external endpoint
# is configurable (VUL-12).
MC_PAYMENT_GATEWAY = "payments.mock.MockPaymentGateway"
# FR-031 / IFR-001 / E-031-07: the wait for the payment result is fixed
# at 10 seconds (not configurable by environment variables). Delays are
# reproduced with the NFR-OM-06 test state (payment mock delay) instead.
MC_PAYMENT_TIMEOUT_SECONDS = 10

# ----------------------------------------------------------------------
# Applications
# ----------------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "core",
    "accounts",
    "catalog",
    "cart",
    "orders",
    "operations",
    "web",
]

MIDDLEWARE = [
    "core.middleware.RequestContextMiddleware",
    "core.middleware.SecurityHeadersMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "core.middleware.SessionInactivityMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "web.context_processors.common",
            ],
        },
    },
]

# ----------------------------------------------------------------------
# Database (NFR-EN-02). Connection values are external; SQLite is
# available for disposable local runs.
# ----------------------------------------------------------------------
_db_engine = (_env("MC_DB_ENGINE") or ("postgresql" if _env("MC_DB_HOST") else "sqlite")).lower()
if _db_engine == "postgresql":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": _env("MC_DB_NAME", "minicommerce"),
            "USER": _env("MC_DB_USER", ""),
            "PASSWORD": _env("MC_DB_PASSWORD", ""),
            "HOST": _env("MC_DB_HOST", "localhost"),
            "PORT": _env("MC_DB_PORT", "5432"),
            "CONN_MAX_AGE": int(_env("MC_DB_CONN_MAX_AGE", "0") or "0"),
            "TEST": {"NAME": _env("MC_DB_TEST_NAME")},
        }
    }
elif _db_engine == "sqlite":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": _env("MC_SQLITE_PATH", str(BASE_DIR / "db.sqlite3")),
            "OPTIONS": {"timeout": 20},
        }
    }
else:
    raise ImproperlyConfigured("MC_DB_ENGINE must be postgresql or sqlite.")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS: list[
    dict
] = []  # password rules are enforced by accounts.validators (FR-001, NFR-SC-16)

# ----------------------------------------------------------------------
# Locale / time (NFR-EN-04, CMN-29)
# ----------------------------------------------------------------------
LANGUAGE_CODE = "ja"
TIME_ZONE = "Asia/Tokyo"
USE_I18N = True
USE_TZ = True
DEFAULT_CHARSET = "utf-8"

# ----------------------------------------------------------------------
# Sessions / cookies (NFR-SC-09, NFR-SC-19, NFR-SC-02)
# ----------------------------------------------------------------------
MC_SESSION_INACTIVITY_SECONDS = 30 * 60
# Screens warn this many seconds before the inactivity limit and offer
# an explicit extension (NFR-US-05, JIS X 8341-3 2.2.1: >= 20 s).
MC_SESSION_WARNING_SECONDS = 2 * 60
SESSION_COOKIE_AGE = MC_SESSION_INACTIVITY_SECONDS
SESSION_SAVE_EVERY_REQUEST = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = IS_PRODUCTION
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SECURE = IS_PRODUCTION
CSRF_FAILURE_VIEW = "web.views.errors.csrf_failure"
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
# Content-Security-Policy of every response (NFR-SC-21, VUL-08):
# resources from this site only (no external CDN: NFR-EN-05), no
# inline scripts or styles, no framing and forms posted to this site.
MC_CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self'",
        "img-src 'self'",
        "font-src 'self'",
        "connect-src 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)
if IS_PRODUCTION:
    SECURE_SSL_REDIRECT = _env_bool("DJANGO_SECURE_SSL_REDIRECT", True)
    SECURE_HSTS_SECONDS = int(_env("DJANGO_SECURE_HSTS_SECONDS", "0") or "0")
    if _env_bool("DJANGO_BEHIND_TLS_PROXY", False):
        SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

LOGIN_URL = "web:login"

# Web API login state lifetime (CMN-09, NFR-SC-08).
MC_API_TOKEN_TTL_SECONDS = 24 * 60 * 60

# ----------------------------------------------------------------------
# Static files (no external CDN: NFR-EN-05)
# ----------------------------------------------------------------------
STATIC_URL = "/static/"
# Files are served from the app static directories (no collectstatic
# step required); set MC_STATIC_ROOT to collect.
STATIC_ROOT = _env("MC_STATIC_ROOT")
WHITENOISE_USE_FINDERS = True

# ----------------------------------------------------------------------
# Django REST Framework: JSON only, Bearer tokens only (no session auth
# => no CSRF surface on the API)
# ----------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["api.authentication.BearerTokenAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["api.parsers.BoundedIntJSONParser"],
    "EXCEPTION_HANDLER": "api.errors.exception_handler",
    "UNAUTHENTICATED_USER": None,
    "UNAUTHENTICATED_TOKEN": None,
    "DEFAULT_THROTTLE_CLASSES": [],
}

# ----------------------------------------------------------------------
# Logging: JSON Lines to stdout (NFR-OM-01, LOG-01..06). Personal data
# is never passed to loggers (NFR-SC-06).
# ----------------------------------------------------------------------
LOG_LEVEL = (_env("MC_LOG_LEVEL", "INFO") or "INFO").upper()
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"jsonl": {"()": "core.logging.JsonLinesFormatter"}},
    "handlers": {"stdout": {"class": "logging.StreamHandler", "formatter": "jsonl", "stream": "ext://sys.stdout"}},
    "root": {"handlers": ["stdout"], "level": LOG_LEVEL},
    "loggers": {
        # Django's own request/server loggers could print query strings
        # or exception values; we log ourselves.
        "django.request": {"handlers": [], "level": "CRITICAL", "propagate": False},
        "django.server": {"handlers": [], "level": "CRITICAL", "propagate": False},
        "django.security": {"handlers": ["stdout"], "level": "WARNING", "propagate": False},
        "django.db.backends": {"handlers": [], "level": "CRITICAL", "propagate": False},
    },
}
