# trace: NFR-EN-01, NFR-EN-02, NFR-EN-04, NFR-EN-05, NFR-EN-09, NFR-OM-01, NFR-OM-06, NFR-OM-17, NFR-SC-02
# trace: NFR-SC-05, NFR-SC-07, NFR-SC-09, NFR-SC-10, NFR-SC-19
"""Django settings for MiniCommerce.

All environment-dependent values (connection targets, secrets, development-only features) are taken from
environment variables so that the same program runs in ENV-01 and production without code changes (NFR-OM-17).
No secret value is embedded in this file (NFR-SC-07).
"""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

_TRUE_VALUES = {"1", "true", "yes", "on"}
_ENV_KINDS = {"development", "test", "production"}

# NFR-OM-17 / VUL-08: the production protections (Secure cookies, HTTPS redirect, DEBUG / test hooks / SQLite
# rejection) are the safe default. When MINICOMMERCE_ENV is not given the application runs as "production";
# ENV-01 (development / automated tests) must say so explicitly. Unknown values are rejected at start-up.
MINICOMMERCE_ENV = os.environ.get("MINICOMMERCE_ENV", "").strip().lower() or "production"
if MINICOMMERCE_ENV not in _ENV_KINDS:
    raise ImproperlyConfigured("MINICOMMERCE_ENV must be one of: development, test, production.")
IS_PRODUCTION = MINICOMMERCE_ENV == "production"

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY must be supplied through the environment (see .env.example).")

DEBUG = os.environ.get("DJANGO_DEBUG", "false").strip().lower() in _TRUE_VALUES
if IS_PRODUCTION and DEBUG:
    raise ImproperlyConfigured("DJANGO_DEBUG must be false in production (NFR-SC-10).")

_hosts = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
ALLOWED_HOSTS = [h.strip() for h in _hosts.split(",") if h.strip()]

# NFR-OM-06: ENV-01 only test hooks (clock override, mock payment faults, order confirmation fault injection).
TEST_HOOKS_ENABLED = os.environ.get("MINICOMMERCE_TEST_HOOKS_ENABLED", "false").strip().lower() in _TRUE_VALUES
if IS_PRODUCTION and TEST_HOOKS_ENABLED:
    raise ImproperlyConfigured("Test hooks cannot be enabled in production (NFR-OM-06).")
TEST_HOOKS_FILE = os.environ.get("MINICOMMERCE_TEST_HOOKS_FILE", "").strip() or str(BASE_DIR / ".test-hooks.json")

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "rest_framework",
    "core",
    "accounts",
    "catalog",
    "cart",
    "orders",
    "backoffice",
    "seeding",
]

MIDDLEWARE = [
    "core.middleware.RequestContextMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "core.middleware.ScreenInactivityMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": False,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.template.context_processors.csrf",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.common_header",
            ],
            "builtins": ["core.templatetags.mc_format"],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# NFR-EN-02: PostgreSQL 16 is the primary data store. Connection values are externalised so that a disposable
# test database (e.g. a throw-away container) can be used. DB_ENGINE=sqlite is accepted for local unit tests only.
DB_ENGINE = os.environ.get("DB_ENGINE", "postgresql").strip().lower()
if DB_ENGINE == "sqlite":
    if IS_PRODUCTION:
        raise ImproperlyConfigured("SQLite is not allowed in production (NFR-EN-02).")
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": os.environ.get("DB_NAME", "") or str(BASE_DIR / "minicommerce-test.sqlite3"),
        }
    }
elif DB_ENGINE == "postgresql":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "HOST": os.environ.get("DB_HOST", "localhost"),
            "PORT": os.environ.get("DB_PORT", "5432"),
            "NAME": os.environ.get("DB_NAME", "minicommerce"),
            "USER": os.environ.get("DB_USER", "minicommerce"),
            "PASSWORD": os.environ.get("DB_PASSWORD", ""),
            "OPTIONS": {"client_encoding": "UTF8"},
            "TEST": {"NAME": os.environ.get("DB_TEST_NAME", "") or None},
        }
    }
else:
    raise ImproperlyConfigured("DB_ENGINE must be 'postgresql' or 'sqlite'.")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "accounts.User"

# NFR-SC-01: salted one-way password hashing (PBKDF2-SHA256, Django default).
PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher"]
AUTH_PASSWORD_VALIDATORS: list = []

# NFR-EN-04: Japanese Standard Time and UTF-8.
LANGUAGE_CODE = "ja"
TIME_ZONE = "Asia/Tokyo"
USE_I18N = False
USE_TZ = True
DEFAULT_CHARSET = "utf-8"

# Screens use inline CSS/JS only; no external CDN (NFR-EN-05).
STATIC_URL = "static/"

# Screen login state (NFR-SC-09, NFR-SC-19). The 30-minute inactivity limit is enforced by
# core.middleware.ScreenInactivityMiddleware with the system clock; the cookie age is only an upper bound.
SESSION_ENGINE = "django.contrib.sessions.backends.db"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 24
SESSION_COOKIE_SECURE = IS_PRODUCTION
CSRF_COOKIE_SECURE = IS_PRODUCTION
CSRF_COOKIE_HTTPONLY = True
CSRF_FAILURE_VIEW = "core.screens.csrf_failure"
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
if IS_PRODUCTION:
    # NFR-SC-02: production is HTTPS only (TLS termination is provided by the production platform).
    # An empty value keeps the safe default (redirect on), so copying .env.example never disables it.
    SECURE_SSL_REDIRECT = (
        os.environ.get("DJANGO_SECURE_SSL_REDIRECT", "").strip().lower() or "true"
    ) in _TRUE_VALUES
    try:
        SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_SECURE_HSTS_SECONDS", "").strip() or 0)
    except ValueError as exc:
        raise ImproperlyConfigured("DJANGO_SECURE_HSTS_SECONDS must be an integer (seconds).") from exc
    if os.environ.get("DJANGO_SECURE_PROXY_SSL_HEADER", "").strip():
        SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

MESSAGE_STORAGE = "django.contrib.messages.storage.session.SessionStorage"
LOGIN_URL = "/login/"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["core.authentication.BearerTokenAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": [],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "EXCEPTION_HANDLER": "core.api.api_exception_handler",
    # NFR-SC-10: OPTIONS does not describe the endpoints (no view names / docstrings are disclosed).
    "DEFAULT_METADATA_CLASS": None,
    "UNAUTHENTICATED_USER": "django.contrib.auth.models.AnonymousUser",
    "DEFAULT_THROTTLE_CLASSES": [],
}

# Payment service (IFR-001). The mock runs inside this system (no external network, NFR-EN-05).
PAYMENT_GATEWAY_CLASS = "orders.payment_gateway.MockPaymentGateway"
PAYMENT_RESPONSE_TIMEOUT_SECONDS = 10

# NFR-OM-01 / NFR-SC-06: JSON Lines application logs to stdout (and optionally a file). Django's own request
# loggers are silenced because they may print exception messages that contain input values.
LOG_FILE = os.environ.get("LOG_FILE", "").strip()
_handlers = {"stdout": {"class": "logging.StreamHandler", "formatter": "jsonl", "stream": "ext://sys.stdout"}}
if LOG_FILE:
    _handlers["file"] = {
        "class": "logging.FileHandler",
        "formatter": "jsonl",
        "filename": LOG_FILE,
        "encoding": "utf-8",
    }
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"jsonl": {"()": "core.jsonlog.JsonLinesFormatter"}},
    "handlers": {**_handlers, "null": {"class": "logging.NullHandler"}},
    "loggers": {
        "minicommerce": {"handlers": list(_handlers), "level": "INFO", "propagate": False},
        "django.request": {"handlers": ["null"], "propagate": False},
        "django.server": {"handlers": ["null"], "propagate": False},
        "django.security": {"handlers": ["null"], "propagate": False},
        "django.db.backends": {"handlers": ["null"], "propagate": False},
    },
    "root": {"handlers": ["null"], "level": "WARNING"},
}
