# trace: NFR-OM-06
"""Fixtures of the integration tests.

* live server: Django's threaded WSGI server on a real socket (requests
  go through every middleware).
* database: the disposable PostgreSQL given by run_integration.py
  (pytest-django creates/drops test_mc_it).
* MC_IT_REQUIRE_ALL=1 (set by run_integration.py) turns a missing
  prerequisite (PostgreSQL, Docker, Edge) into a failure, so the
  recorded run never silently skips a planned case.
"""

from __future__ import annotations

import json
import os
import shutil

import pytest
from django.db import connection

from tests.integration._helpers import Catalog, Hooks

REQUIRE_ALL = os.environ.get("MC_IT_REQUIRE_ALL") == "1"


def _missing(reason: str):
    if REQUIRE_ALL:
        pytest.fail(f"integration prerequisite missing: {reason}")
    pytest.skip(reason)


@pytest.fixture(autouse=True)
def _postgresql_and_hooks(request, settings):
    """Every integration case runs on PostgreSQL with the NFR-OM-06 test
    states available."""
    if connection.vendor != "postgresql":
        _missing("integration tests require the disposable PostgreSQL (run_integration.py)")
    settings.MC_TEST_HOOKS_ENABLED = True


@pytest.fixture
def base(live_server) -> str:
    return live_server.url


@pytest.fixture
def hooks(base) -> Hooks:
    hooks = Hooks(base)
    yield hooks
    hooks.clear()


@pytest.fixture
def catalog(transactional_db) -> Catalog:
    return Catalog()


@pytest.fixture(scope="session")
def compose_args() -> list[str]:
    value = os.environ.get("MC_IT_COMPOSE_ARGS")
    if not value or not shutil.which("docker"):
        _missing("ENV-01 (docker compose) is not available to this run")
    return json.loads(value)


@pytest.fixture(scope="session")
def playwright_manager():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        _missing(
            "playwright is not installed (app/tests/integration/requirements-integration.txt)"
        )
    manager = sync_playwright().start()
    yield manager
    manager.stop()


@pytest.fixture(scope="session")
def edge_browser(playwright_manager):
    try:
        browser = playwright_manager.chromium.launch(channel="msedge", headless=True)
    except Exception as exc:  # noqa: BLE001
        _missing(f"Microsoft Edge could not be started: {exc}")
    yield browser
    browser.close()


@pytest.fixture(scope="session")
def chrome_browser(playwright_manager):
    """Installed Google Chrome (NFR-US-01: Chrome and Edge, latest PC
    versions)."""
    try:
        browser = playwright_manager.chromium.launch(channel="chrome", headless=True)
    except Exception as exc:  # noqa: BLE001
        _missing(f"Google Chrome could not be started: {exc}")
    yield browser
    browser.close()
