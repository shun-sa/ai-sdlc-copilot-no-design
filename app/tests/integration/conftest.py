# trace: NFR-OM-06, FR-060
"""Fixtures for the MiniCommerce integration tests (test support code, not production behaviour).

- Every test owns a private ENV-01 test-hook state file and starts at a fixed clock (NFR-OM-06 (1)); the running
  ENV-01 server and its state file are never touched.
- ``world`` / ``live_world`` load the fictional master data through the real initial data load (FR-060).
- The database is the disposable pytest-django test database (test_* on the compose PostgreSQL 16 service).
"""

import os

import pytest

from core import testhooks
from tests.integration._helpers import BASE_NOW, LogCapture, World, load_definition, set_clock

# Playwright's sync API keeps an event loop in the test thread; the test's own ORM calls remain synchronous.
os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")


# trace: NFR-OM-06
@pytest.fixture(autouse=True)
def isolated_test_hooks(settings, tmp_path):
    settings.TEST_HOOKS_ENABLED = True
    settings.TEST_HOOKS_FILE = str(tmp_path / "it-test-hooks.json")
    testhooks._cache.update({"mtime": None, "path": None, "state": {}})
    testhooks.set_state(fixed_now=BASE_NOW)
    yield
    testhooks._cache.update({"mtime": None, "path": None, "state": {}})


# trace: NFR-OM-06
@pytest.fixture
def clock():
    return set_clock


# trace: FR-060
@pytest.fixture
def world(db, tmp_path):
    return World(load_definition(tmp_path))


# trace: FR-060
@pytest.fixture
def live_world(live_server, tmp_path):
    return World(load_definition(tmp_path))


# trace: NFR-OM-06
@pytest.fixture
def logs():
    with LogCapture() as capture:
        yield capture
