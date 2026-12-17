"""Reusable test mechanics only: no business cases, expected outcomes or automatic re-login."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timedelta
from http.cookiejar import CookieJar
import random
import threading
import time
from urllib.request import HTTPCookieProcessor, build_opener


def wait_ready(probe, timeout=30.0, interval=0.1):
    """Wait for infrastructure readiness. Never use this to relax a product response deadline."""
    if timeout <= 0 or interval <= 0:
        raise ValueError('Positive readiness timeout/interval required')
    deadline = time.monotonic() + timeout
    last = None
    while True:
        try:
            value = probe()
            if value:
                return value
        except Exception as error:
            last = error
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError('Test infrastructure did not become ready') from last
        time.sleep(min(interval, remaining))


def parallel_start(operations, ready_timeout=30.0):
    """Release all workers from one barrier. The Agent supplies count, trials and assertions."""
    operations = list(operations)
    if not operations:
        raise ValueError('At least one parallel operation required')
    barrier = threading.Barrier(len(operations))
    def invoke(operation):
        barrier.wait(timeout=ready_timeout)
        start = time.monotonic()
        value = operation()
        return {'value': value, 'started': start, 'ended': time.monotonic()}
    with ThreadPoolExecutor(max_workers=len(operations)) as executor:
        futures = [executor.submit(invoke, operation) for operation in operations]
        return [future.result() for future in futures]


class ClockController:
    """An explicit adapter to the application's test clock. No global datetime monkeypatch."""
    __test__ = False
    def __init__(self, getter, setter):
        self.getter, self.setter, self.revision = getter, setter, 0

    def now(self):
        return self.getter()

    def set(self, value):
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            raise ValueError('Timezone-aware test time required')
        self.setter(value)
        self.revision += 1
        return value

    def advance(self, **delta):
        return self.set(self.now() + timedelta(**delta))

    @contextmanager
    def restored(self):
        previous = self.now()
        try:
            yield self
        finally:
            self.set(previous)


class LoginHandle:
    """Explicit refresh for normal-flow fixtures. Expiry/negative-auth tests retain old credentials."""
    def __init__(self, login, clock=None):
        self.login, self.clock = login, clock
        self.value, self.clock_revision = None, None

    def refresh(self):
        self.value = self.login()
        self.clock_revision = self.clock.revision if self.clock else None
        return self.value

    def require_current_clock(self):
        if self.value is None or self.clock and self.clock_revision != self.clock.revision:
            raise ValueError('Refresh explicitly for a normal flow; retain the old login when testing expiry')
        return self.value


def http_session():
    """One independent cookie jar per actor/test; never share authentication across roles."""
    return build_opener(HTTPCookieProcessor(CookieJar()))


@contextmanager
def isolated_state(prepare, cleanup):
    """Application adapter owns schema/data. Cleanup also runs on a failed assertion."""
    try:
        yield prepare()
    finally:
        cleanup()


@contextmanager
def browser_context(browser, **requirement_options):
    """Agent supplies required viewport/browser options. Do not suppress security or script errors."""
    context = browser.new_context(**requirement_options)
    try:
        yield context
    finally:
        context.close()


def fixture_rng(seed):
    """Local reproducible fixture RNG; does not seed product randomness or security tokens."""
    return random.Random(seed)


def pytest_plugin():
    import pytest
    import sys
    class SharedMechanics:
        @pytest.fixture
        def sdlc_test_support(self):
            return sys.modules[__name__]
    return SharedMechanics()
