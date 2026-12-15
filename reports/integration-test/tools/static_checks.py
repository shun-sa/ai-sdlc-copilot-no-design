"""Static quality / static security checks of the integration test phase (configuration, code and document review
executed as real checks).

Each check id is a requirement ID of docs/requirements/test-execution-scope.json whose verification clause has the
STATIC_QUALITY or STATIC_SECURITY category. A check exits 0 only when no violation was found; every violation is
printed (never a secret value). Commands that need the ENV-01 containers use ``docker compose exec`` against the
running stack (read-only queries).

Usage (repository root):  python reports/integration-test/tools/static_checks.py <REQUIREMENT-ID>
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "app"
SKIP_DIRS = {".git", "__pycache__", ".ruff_cache", ".pytest_cache", "node_modules", ".venv"}


def source_files(base: Path = APP, suffixes=(".py", ".html"), include_tests=False):
    for path in sorted(base.rglob("*")):
        if not path.is_file() or path.suffix not in suffixes or SKIP_DIRS & set(path.parts):
            continue
        if not include_tests and "tests" in path.relative_to(base).parts:
            continue
        if "migrations" in path.parts:
            continue
        yield path


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def run(*command, env=None, timeout=180):
    result = subprocess.run(list(command), cwd=str(ROOT), capture_output=True, timeout=timeout,
                            env={**os.environ, **(env or {})})
    return result.returncode, result.stdout.decode("utf-8", "replace"), result.stderr.decode("utf-8", "replace")


def compose_exec(service: str, *command):
    return run("docker", "compose", "exec", "-T", service, *command)


def requirements_pins() -> dict:
    pins = {}
    for line in text(APP / "requirements.txt").splitlines():
        match = re.match(r"^([A-Za-z0-9_.\-]+)(?:\[[^\]]*\])?==([^\s\\]+)", line.strip())
        if match:
            pins[match.group(1).lower().replace("_", "-")] = match.group(2)
    return pins


def settings_value(expression: str, env: dict | None = None):
    """Evaluate a settings expression in a separate process (test environment kind, no database access)."""
    script = ("import json, django; django.setup(); from django.conf import settings as s; "
              f"print(json.dumps({expression}, default=str))")
    base = {"DJANGO_SETTINGS_MODULE": "config.settings", "MINICOMMERCE_ENV": "test",
            "DJANGO_SECRET_KEY": os.environ.get("DJANGO_SECRET_KEY") or "static-check-only"}
    result = subprocess.run([sys.executable, "-c", script], cwd=str(APP), capture_output=True, timeout=120,
                            env={**os.environ, **base, **(env or {})})
    if result.returncode != 0:
        raise RuntimeError("settings could not be loaded: " + result.stderr.decode("utf-8", "replace")[-400:])
    return json.loads(result.stdout.decode("utf-8").strip().splitlines()[-1])


# ---------------------------------------------------------------- STATIC_QUALITY


def nfr_av_01():
    """No periodic processing that needs a service stop besides planned outages (cron / schedulers / beat)."""
    problems = []
    pattern = re.compile(r"\b(cron|crontab|APScheduler|celery|beat_schedule|schedule\.every|BackgroundScheduler)\b")
    for path in [ROOT / "compose.yaml", APP / "Dockerfile", *source_files()]:
        for number, line in enumerate(text(path).splitlines(), 1):
            if pattern.search(line) and not line.lstrip().startswith("#"):
                problems.append(f"{rel(path)}:{number}: periodic job definition")
    code, out, err = run("docker", "compose", "config", "--services")
    services = {line.strip() for line in out.splitlines() if line.strip()}
    if code != 0 or services != {"app", "db"}:
        problems.append(f"compose services {sorted(services)} (expected app, db only) {err[-200:]}")
    return problems


def nfr_en_01():
    problems = []
    dockerfile = text(APP / "Dockerfile")
    if not re.search(r"^FROM python:3\.12\.\d+", dockerfile, re.M):
        problems.append("Dockerfile base image is not python:3.12.x")
    if 'target-version = "py312"' not in text(APP / "pyproject.toml"):
        problems.append("ruff target-version is not py312")
    code, out, err = compose_exec("app", "python", "-c", "import sys; print('%d.%d' % sys.version_info[:2])")
    if code != 0 or out.strip() != "3.12":
        problems.append(f"running app container Python {out.strip() or err[-200:]}")
    return problems


def nfr_en_02():
    problems = []
    if not re.search(r"image:\s*postgres:16\.\d+", text(ROOT / "compose.yaml")):
        problems.append("compose db image is not postgres:16.x")
    if settings_value("s.DATABASES['default']['ENGINE']") != "django.db.backends.postgresql":
        problems.append("default database engine is not PostgreSQL")
    code, out, err = compose_exec("db", "sh", "-c", 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "show server_version"')
    if code != 0 or not out.strip().startswith("16."):
        problems.append(f"running database version {out.strip() or err[-200:]}")
    return problems


def nfr_en_03():
    problems = []
    code, _, err = run("docker", "compose", "config", "--quiet")
    if code != 0:
        problems.append("docker compose config failed: " + err[-200:])
    compose = text(ROOT / "compose.yaml")
    for service in ("app", "db"):
        if not re.search(rf"^  {service}:\s*$", compose, re.M):
            problems.append(f"compose service {service} missing")
    pins = requirements_pins()
    for package in pins:
        if re.match(r"(boto3|botocore|google-cloud|azure|aws-)", package):
            problems.append(f"platform specific dependency {package}")
    for path in source_files():
        for number, line in enumerate(text(path).splitlines(), 1):
            if re.search(r"\b(AWS_|GOOGLE_CLOUD|AZURE_|ECS_|KUBERNETES_SERVICE)", line):
                problems.append(f"{rel(path)}:{number}: platform specific setting")
    return problems


def nfr_en_04():
    problems = []
    values = settings_value("[s.TIME_ZONE, s.USE_TZ, s.DEFAULT_CHARSET, s.DATABASES['default'].get('OPTIONS', {})]")
    if values[0] != "Asia/Tokyo" or values[1] is not True or values[2].lower() != "utf-8":
        problems.append(f"settings timezone / charset {values[:3]}")
    if values[3].get("client_encoding", "").upper() not in ("UTF8", "UTF-8"):
        problems.append("database client encoding is not UTF8")
    compose = text(ROOT / "compose.yaml")
    if "--encoding=UTF8" not in compose or "TZ: Asia/Tokyo" not in compose:
        problems.append("compose database encoding / timezone not set")
    dockerfile = text(APP / "Dockerfile")
    if "TZ=Asia/Tokyo" not in dockerfile or "LANG=C.UTF-8" not in dockerfile:
        problems.append("app image timezone / locale not set")
    code, out, err = compose_exec("db", "sh", "-c", 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "show server_encoding"')
    if code != 0 or out.strip() != "UTF8":
        problems.append(f"running database encoding {out.strip() or err[-200:]}")
    return problems


def nfr_en_05():
    problems = []
    external = re.compile(r"""(src|href|action)\s*=\s*["'](https?:)?//|url\(\s*["']?(https?:)?//|@import\s+["']?https?:""")
    for path in source_files(suffixes=(".html",)):
        for number, line in enumerate(text(path).splitlines(), 1):
            if external.search(line):
                problems.append(f"{rel(path)}:{number}: external resource reference")
    outbound = re.compile(r"^\s*(import|from)\s+(requests|httpx|urllib3|aiohttp|http\.client|urllib\.request|socket|ftplib|smtplib)\b")
    for path in source_files(suffixes=(".py",)):
        for number, line in enumerate(text(path).splitlines(), 1):
            if outbound.search(line):
                problems.append(f"{rel(path)}:{number}: outbound network client imported")
    return problems


def nfr_en_07():
    problems = []
    compose = text(ROOT / "compose.yaml")
    for marker in ("network_mode: host", "privileged:", "platform:", "C:\\", "/var/run/docker.sock"):
        if marker in compose:
            problems.append(f"compose uses OS specific setting {marker!r}")
    for path in source_files(suffixes=(".py",)):
        for number, line in enumerate(text(path).splitlines(), 1):
            if re.search(r"\b(winreg|msvcrt|_winapi|os\.startfile|ctypes\.windll|fcntl)\b|[A-Z]:\\\\", line):
                problems.append(f"{rel(path)}:{number}: OS specific function")
    return problems


def nfr_en_08():
    problems = []
    dockerfile, compose = text(APP / "Dockerfile"), text(ROOT / "compose.yaml")
    cmd = [line for line in dockerfile.splitlines() if line.startswith("CMD")]
    if not cmd or "gunicorn" not in cmd[-1] or "runserver" in cmd[-1]:
        problems.append("container command does not use gunicorn")
    if "runserver" in compose:
        problems.append("compose starts the Django development server")
    if "gunicorn" not in requirements_pins():
        problems.append("gunicorn is not in the locked dependencies")
    return problems


def nfr_en_09():
    problems = []
    pins = requirements_pins()
    if not pins.get("django", "").startswith("5.2."):
        problems.append(f"Django {pins.get('django')} is not 5.2 LTS")
    drf = pins.get("djangorestframework", "0")
    if tuple(int(x) for x in drf.split(".")[:2]) < (3, 15):
        problems.append(f"Django REST framework {drf} < 3.15")
    for name in ("package.json", "webpack.config.js", "vite.config.js", "vite.config.ts", "tsconfig.json"):
        if list(ROOT.glob(f"**/{name}")):
            hits = [p for p in ROOT.glob(f"**/{name}") if not SKIP_DIRS & set(p.parts)]
            if hits:
                problems.append(f"frontend build file {rel(hits[0])}")
    for path in source_files(suffixes=(".html",)):
        if re.search(r"\b(react|vue|angular|svelte)(\.min)?\.js\b|ng-app|v-bind:|data-reactroot", text(path), re.I):
            problems.append(f"{rel(path)}: SPA framework usage")
    return problems


def nfr_en_11():
    code, out, err = compose_exec("app", "ruff", "check", ".")
    print(out.strip()[-4000:])
    return [] if code == 0 else [f"ruff check exit {code}: {(out + err).strip()[-1500:]}"]


def nfr_en_12():
    script = ("import json, importlib.metadata as m\n"
              "rows = []\n"
              "for d in m.distributions():\n"
              "    meta = d.metadata\n"
              "    classes = [c for c in (meta.get_all('Classifier') or []) if c.startswith('License ::')]\n"
              "    rows.append([meta['Name'], meta.get('License-Expression') or '', meta.get('License') or '', classes])\n"
              "print(json.dumps(rows))\n")
    code, out, err = compose_exec("app", "python", "-c", script)
    if code != 0:
        return ["license listing failed: " + err[-300:]]
    rows = json.loads(out.strip().splitlines()[-1])
    pinned = set(requirements_pins())
    problems, listed = [], set()
    for name, expression, license_text, classifiers in rows:
        key = name.lower().replace("_", "-")
        if key not in pinned:
            continue
        listed.add(key)
        combined = " ".join([expression, license_text[:200], *classifiers])
        print(f"{name}: {expression or license_text[:60] or '; '.join(classifiers)}")
        if not combined.strip():
            problems.append(f"{name}: license unknown")
        if re.search(r"\bAGPL|Affero", combined, re.I):
            problems.append(f"{name}: AGPL license")
    for missing in sorted(pinned - listed):
        problems.append(f"{missing}: locked but not installed in the app image")
    return problems


def nfr_lg_01():
    problems = []
    jsonlog = text(APP / "core/jsonlog.py")
    for part in ("password", "token", "email", "name", "address", "postal", "phone"):
        if f'"{part}"' not in jsonlog:
            problems.append(f"log filter does not exclude {part}")
    if "request.path" not in text(APP / "core/middleware.py") or "get_full_path" in text(APP / "core/middleware.py"):
        problems.append("access log path may include the query string")
    gateway = text(APP / "orders/payment_gateway.py")
    fields = re.search(r"class PaymentRequest:\n((?:    .+\n)+)", gateway)
    names = re.findall(r"^    (\w+):", fields.group(1), re.M) if fields else []
    if names != ["order_number", "amount", "currency", "instruction"]:
        problems.append(f"payment request fields {names}")
    for path in source_files():
        body = text(path)
        if re.search(r"Content-Disposition|attachment;|csv\.writer|openpyxl|reportlab", body):
            problems.append(f"{rel(path)}: file export capability")
    secure = settings_value("[s.SESSION_COOKIE_SECURE, s.CSRF_COOKIE_SECURE, s.SESSION_COOKIE_HTTPONLY]",
                            {"MINICOMMERCE_ENV": "production", "MINICOMMERCE_TEST_HOOKS_ENABLED": "false",
                             "DJANGO_DEBUG": "false"})
    if secure != [True, True, True]:
        problems.append(f"production cookie protection {secure}")
    return problems


def nfr_lg_04():
    problems = []
    nfr = text(ROOT / "docs/requirements/non_functional_requirements.md")
    functional = text(ROOT / "docs/requirements/functional_requirements.md")
    if "特定商取引" not in nfr or "OOS-16" not in functional + nfr:
        problems.append("scope statement for the Specified Commercial Transactions Act display not found")
    urls = text(APP / "config/urls.py")
    if re.search(r"tokushoho|legal|law|特定商取引", urls, re.I):
        problems.append("a legal notice route exists although it is out of scope")
    return problems


def nfr_lg_05():
    problems = []
    card = re.compile(r"card_?number|credit_?card|\bcvv\b|\bcvc\b|security_?code|card_?expir|クレジットカード番号|セキュリティコード",
                      re.I)
    for path in source_files():
        for number, line in enumerate(text(path).splitlines(), 1):
            if card.search(line) and not line.lstrip().startswith("#"):
                problems.append(f"{rel(path)}:{number}: card data item")
    return problems


def nfr_mg_01():
    problems = []
    seed = json.loads(text(APP / "seed/initial_data.json"))
    allowed = {"users", "suppliers", "categories", "products", "stock_units", "coupons"}
    if set(seed) - allowed:
        problems.append(f"initial data contains {sorted(set(seed) - allowed)}")
    if 'SECTIONS = ("users", "suppliers", "categories", "products", "stock_units", "coupons")' not in text(
            APP / "seeding/loader.py"):
        problems.append("loader accepts data other than the six master data types")
    return problems


def nfr_om_06():
    problems = []
    settings_text = text(APP / "config/settings.py")
    if not re.search(r"if IS_PRODUCTION and TEST_HOOKS_ENABLED:\s*\n\s*raise ImproperlyConfigured", settings_text):
        problems.append("production does not refuse the test hooks")
    for module in ("core/clock.py", "orders/payment_gateway.py"):
        if "testhooks" not in text(APP / module):
            problems.append(f"{module} does not use the guarded test hooks")
    if "if not enabled():" not in text(APP / "core/testhooks.py"):
        problems.append("test hook state is not guarded by the enable flag")
    code, _, err = run(sys.executable, "-c", "import django; django.setup()",
                       env={"DJANGO_SETTINGS_MODULE": "config.settings", "MINICOMMERCE_ENV": "production",
                            "MINICOMMERCE_TEST_HOOKS_ENABLED": "true", "PYTHONPATH": str(APP),
                            "DJANGO_SECRET_KEY": "static-check-only", "DJANGO_DEBUG": "false"})
    if code == 0 or "Test hooks cannot be enabled in production" not in err:
        problems.append("application does not refuse to start in production with test hooks enabled")
    return problems


def nfr_om_17():
    problems = []
    example = text(ROOT / ".env.example")
    readme = text(ROOT / "README.md")
    keys = set(re.findall(r'os\.environ\.get\("([A-Z0-9_]+)"', text(APP / "config/settings.py")))
    documented = set(re.findall(r"^([A-Z0-9_]+)=", example, re.M)) | {key for key in keys if key in readme}
    for key in sorted(keys - documented):
        problems.append(f"environment-specific setting {key} is not in the setting list (.env.example / README)")
    for secret in ("DJANGO_SECRET_KEY", "DB_PASSWORD"):
        value = re.search(rf"^{secret}=(.*)$", example, re.M)
        if value is None or value.group(1).strip():
            problems.append(f".env.example must list {secret} without a value")
    return problems


def nfr_om_19():
    readme = text(ROOT / "README.md")
    section = readme[readme.find("ENV-01 開発・検証環境手順書"):]
    required = {".env.example": "設定の作成", "docker compose build": "構築", "docker compose up -d": "起動",
                "docker compose down": "停止", "migrate": "データベースの初期化", "load_initial_data": "初期データ一括投入",
                "run_scoped_tests.py": "自動テスト", "ruff check": "静的解析"}
    return [f"ENV-01 procedure lacks {label} ({marker})" for marker, label in required.items() if marker not in section]


def nfr_pf_16():
    problems = []
    engine = settings_value("[s.SESSION_ENGINE, s.CACHES['default']['BACKEND'] if s.CACHES else '']")
    if engine[0] not in ("django.contrib.sessions.backends.db", "django.contrib.sessions.backends.cached_db"):
        problems.append(f"session engine {engine[0]} keeps state in one process")
    if engine[0] == "django.contrib.sessions.backends.cached_db" and "locmem" in engine[1]:
        problems.append("session cache is process local")
    if "class ApiToken(models.Model)" not in text(APP / "accounts/models.py"):
        problems.append("API login state is not stored in the database")
    if "class Cart(models.Model)" not in text(APP / "cart/models.py"):
        problems.append("cart is not stored in the database")
    compose = text(ROOT / "compose.yaml")
    app_block = compose.split("\n  app:")[-1]
    if re.search(r"^\s+- [^\n]*:/app/(data|state|media)", app_block, re.M):
        problems.append("app service keeps user state on a local volume")
    if "GUNICORN_WORKERS" not in text(APP / "Dockerfile"):
        problems.append("the number of workers cannot be changed by configuration")
    return problems


def nfr_pf_17():
    problems = []
    if settings_value("s.PAYMENT_GATEWAY_CLASS") != "orders.payment_gateway.MockPaymentGateway":
        problems.append("payment gateway is not selected by configuration")
    gateway = text(APP / "orders/payment_gateway.py")
    if "settings.PAYMENT_GATEWAY_CLASS" not in gateway:
        problems.append("the payment link does not resolve the implementation from settings")
    for path in source_files(suffixes=(".py",)):
        if path.name in ("payment_gateway.py", "settings.py"):
            continue
        if "MockPaymentGateway" in text(path):
            problems.append(f"{rel(path)} depends on the mock payment implementation")
    for module in ("cart/pricing.py", "cart/services.py", "catalog/services.py", "backoffice/services.py"):
        if "payment_gateway" in text(APP / module):
            problems.append(f"{module} (amount / stock / catalogue) depends on the payment link")
    services = text(APP / "orders/services.py")
    if "request_payment(" not in services:
        problems.append("order service does not use the single payment link entry point")
    return problems


# ---------------------------------------------------------------- STATIC_SECURITY


def nfr_sc_01():
    problems = []
    hashers = settings_value("s.PASSWORD_HASHERS")
    if hashers != ["django.contrib.auth.hashers.PBKDF2PasswordHasher"]:
        problems.append(f"password hashers {hashers}")
    for path in source_files(suffixes=(".py",)):
        for number, line in enumerate(text(path).splitlines(), 1):
            if re.search(r"\.password\s*=\s*(?!make_password)", line) or re.search(r"password=\s*row\[", line):
                problems.append(f"{rel(path)}:{number}: password assigned without hashing")
    if "make_password(row[\"password\"])" not in text(APP / "seeding/loader.py"):
        problems.append("initial data load does not hash passwords")
    if "create_user(" not in text(APP / "accounts/services.py"):
        problems.append("registration does not use the hashing user manager")
    return problems


def nfr_sc_06():
    problems = []
    jsonlog = text(APP / "core/jsonlog.py")
    if "_safe_fields" not in jsonlog or "_PROHIBITED_KEY_PARTS" not in jsonlog:
        problems.append("log key filter missing")
    if re.search(r"str\(exc\)|exc\.args|getMessage\(\)\s*\+|traceback\.format", jsonlog):
        problems.append("error log may contain exception content")
    call = re.compile(r"(app_log|error_log|access_log|external_log|job_log)\([^)]*\b(email|name|password|token|address|"
                      r"phone|postal|recipient)\s*=", re.S)
    for path in source_files(suffixes=(".py",)):
        body = text(path)
        for match in call.finditer(body):
            problems.append(f"{rel(path)}:{body[:match.start()].count(chr(10)) + 1}: prohibited item passed to a log")
    for path in source_files(suffixes=(".py",)):
        for number, line in enumerate(text(path).splitlines(), 1):
            if re.search(r"\bprint\(", line):
                problems.append(f"{rel(path)}:{number}: print() output")
    loader_cmd = text(APP / "seeding/management/commands/load_initial_data.py")
    if re.search(r"stdout\.write\([^)]*(email|password|name)\b", loader_cmd):
        problems.append("initial data load output may contain item values")
    return problems


def nfr_sc_07():
    problems = []
    env_file = ROOT / ".env"
    secrets = []
    if env_file.is_file():
        for line in text(env_file).splitlines():
            match = re.match(r"^(DJANGO_SECRET_KEY|DB_PASSWORD)=(.+)$", line.strip())
            if match and len(match.group(2).strip()) >= 6:
                secrets.append((match.group(1), match.group(2).strip()))
    if not secrets:
        problems.append("no secret values available to search for (.env missing)")
    gitignore = text(ROOT / ".gitignore")
    if not re.search(r"^\.env$", gitignore, re.M):
        problems.append(".env is not ignored by git")
    tracked = run("git", "ls-files", "--", ".env")[1].strip()
    if tracked:
        problems.append(".env is tracked by git")
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or SKIP_DIRS & set(path.parts) or path == env_file or path.stat().st_size > 5_000_000:
            continue
        try:
            body = path.read_bytes()
        except OSError:
            continue
        for name, value in secrets:
            if value.encode("utf-8") in body:
                problems.append(f"{rel(path)} contains the value of {name}")
    history = subprocess.run(["git", "log", "--all", "-p", "--no-color"], cwd=str(ROOT), capture_output=True,
                             timeout=600).stdout
    for name, value in secrets:
        if value.encode("utf-8") in history:
            problems.append(f"git history contains the value of {name}")
    example = text(ROOT / ".env.example")
    for name, value in secrets:
        if value in example:
            problems.append(f".env.example contains the value of {name}")
    print(f"searched {len(secrets)} secret value(s) in the working tree and the git history")
    return problems


def nfr_sc_08():
    problems = []
    body = text(APP / "accounts/services.py")
    match = re.search(r"secrets\.token_urlsafe\((\d+)\)", body)
    if not match or int(match.group(1)) < 16:
        problems.append("login state value is not generated with >= 128 bits of randomness")
    digest_sources = text(APP / "accounts/services.py") + text(APP / "core/authentication.py")
    if "sha256" not in digest_sources:
        problems.append("login state value is not stored as a digest")
    if "key_digest" not in text(APP / "accounts/models.py"):
        problems.append("API token model keeps the raw value")
    if re.search(r"random\.(random|randint|choice)\(", digest_sources):
        problems.append("non-cryptographic random used for login state")
    return problems


def nfr_sc_15():
    problems = []
    urls = text(APP / "config/urls.py")
    if re.search(r"load_initial_data|initial[-_]data|seeding", urls):
        problems.append("a URL route reaches the initial data load")
    apps = settings_value("s.INSTALLED_APPS")
    if "django.contrib.admin" in apps:
        problems.append("Django admin site is installed")
    services = text(APP / "accounts/services.py")
    if "role=codes.ROLE_BUYER" not in services:
        problems.append("registration does not fix the role to buyer")
    for path in source_files(suffixes=(".py",)):
        if path.name in ("api_views.py", "views.py"):
            for number, line in enumerate(text(path).splitlines(), 1):
                # an assignment of the role (not a comparison) or a role taken from request data
                if re.search(r"\.role\s*=(?!=)|\brole\s*=\s*(request|data|form)\b[\.\[]", line):
                    problems.append(f"{rel(path)}:{number}: role can be changed through a request")
    return problems


def nfr_sc_23():
    problems = []
    accounts = text(APP / "accounts/models.py")
    orders = text(APP / "orders/models.py")
    for label, body in (("AuditLog", accounts), ("OrderStatusHistory", orders)):
        if "raise PermissionError" not in body:
            problems.append(f"{label} is not protected against change")
    if accounts.count("raise PermissionError") < 4:
        problems.append("audit log update / delete paths are not all refused")
    pattern = re.compile(r"(AuditLog|OrderStatusHistory)\.objects[^\n]*\.(update|delete)\(")
    for path in source_files(suffixes=(".py",)):
        for number, line in enumerate(text(path).splitlines(), 1):
            if pattern.search(line):
                allowed = path.name == "loader.py" and "OrderStatusHistory.objects.all().delete()" in line
                if not allowed:
                    problems.append(f"{rel(path)}:{number}: modifies {pattern.search(line).group(1)}")
    return problems


def nfr_sc_25():
    problems = []
    seed = json.loads(text(APP / "seed/initial_data.json"))
    for user in seed.get("users", []):
        if not user["email"].endswith("@example.com"):
            problems.append("initial data user is not a fictional example.com address")
    readme = text(APP / "seed/README.md") + text(ROOT / "README.md")
    if "ENV-01" not in readme or "本番" not in readme:
        problems.append("the fictional-data / ENV-01-only note is missing")
    return problems


def nfr_sc_26():
    problems = []
    apps = settings_value("s.INSTALLED_APPS")
    for module in ("django.contrib.admin", "debug_toolbar", "django_extensions"):
        if module in apps:
            problems.append(f"management interface {module} installed")
    urls = text(APP / "config/urls.py")
    if re.search(r"admin\.site|metrics|__debug__", urls):
        problems.append("management route exposed")
    db_host = settings_value("s.DATABASES['default']['HOST']", {"DB_HOST": "internal-db"})
    if db_host != "internal-db":
        problems.append("database host is not configurable")
    compose = text(ROOT / "compose.yaml")
    if re.search(r'"5432:5432"', compose):
        print("NOTE: ENV-01 compose publishes the database port 5432 on the host (development environment; the "
              "production network is not provided - FUTURE_OPERATIONS)")
    return problems


CHECKS = {
    "NFR-AV-01": nfr_av_01, "NFR-EN-01": nfr_en_01, "NFR-EN-02": nfr_en_02, "NFR-EN-03": nfr_en_03,
    "NFR-EN-04": nfr_en_04, "NFR-EN-05": nfr_en_05, "NFR-EN-07": nfr_en_07, "NFR-EN-08": nfr_en_08,
    "NFR-EN-09": nfr_en_09, "NFR-EN-11": nfr_en_11, "NFR-EN-12": nfr_en_12, "NFR-LG-01": nfr_lg_01,
    "NFR-LG-04": nfr_lg_04, "NFR-LG-05": nfr_lg_05, "NFR-MG-01": nfr_mg_01, "NFR-OM-06": nfr_om_06,
    "NFR-OM-17": nfr_om_17, "NFR-OM-19": nfr_om_19, "NFR-PF-16": nfr_pf_16, "NFR-PF-17": nfr_pf_17,
    "NFR-SC-01": nfr_sc_01, "NFR-SC-06": nfr_sc_06, "NFR-SC-07": nfr_sc_07, "NFR-SC-08": nfr_sc_08,
    "NFR-SC-15": nfr_sc_15, "NFR-SC-23": nfr_sc_23, "NFR-SC-25": nfr_sc_25, "NFR-SC-26": nfr_sc_26,
}


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in CHECKS:
        print("usage: static_checks.py <" + "|".join(CHECKS) + ">")
        return 2
    identifier = sys.argv[1]
    try:
        problems = CHECKS[identifier]()
    except Exception as error:  # noqa: BLE001 - a check that cannot run is a failure, never a pass
        print(f"[ERROR] {identifier}: {type(error).__name__}: {error}")
        return 1
    for problem in problems:
        print(f"[VIOLATION] {identifier}: {problem}")
    print(f"[{'FAIL' if problems else 'PASS'}] {identifier}: {len(problems)} violation(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
