# trace: NFR-OM-06, NFR-OM-17
"""Settings for the unit test run (`pytest --ds tests.settings`).

* MC_ENVIRONMENT is fixed to "test" through the environment-variable
  mechanism of config.settings (NFR-OM-17), so no secret or command-line
  value is needed.
* The database is always a disposable SQLite database; pytest-django
  creates an in-memory test database from the project migrations and
  discards it after the run. Any MC_DB_* connection given to the shell
  is ignored, so the unit tests can never reach a shared or production
  database.
* Test hooks (NFR-OM-06) are off by default; individual tests switch
  them on explicitly.
* A fast password hasher keeps the suite quick; the production hasher
  list is asserted separately (tests/unit/test_accounts.py) with
  Django's default PBKDF2 configuration.
"""

import os

os.environ["MC_ENVIRONMENT"] = "test"
for _name in (
    "MC_DB_ENGINE",
    "MC_DB_HOST",
    "MC_DB_PORT",
    "MC_DB_NAME",
    "MC_DB_USER",
    "MC_DB_PASSWORD",
    "MC_TEST_HOOKS_ENABLED",
    "DJANGO_DEBUG",
):
    os.environ.pop(_name, None)

from config.settings import *  # noqa: E402,F403

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
        "TEST": {"NAME": ":memory:"},
    }
}
MC_TEST_HOOKS_ENABLED = False
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
