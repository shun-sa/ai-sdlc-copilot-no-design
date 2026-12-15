# trace: NFR-OM-06, FR-001, FR-002, FR-010, FR-011, FR-021, FR-024, FR-030, FR-031
"""Shared fixtures for the MiniCommerce unit tests (test support code, not production behaviour).

- Every test uses its own test-hook state file (NFR-OM-06) so the running ENV-01 server is never affected.
- Test data is created by each test through the factory below (no fixed records, no production data).
- The database is the disposable pytest-django test database (created and destroyed per session).
"""

import io
import json
import logging
from datetime import datetime

import pytest
from django.test import Client
from rest_framework.test import APIClient

from core import testhooks
from core.clock import JST
from core.jsonlog import LOGGER_NAME, JsonLinesFormatter

DEFAULT_PASSWORD = "Passw0rdTest"
VALID_SHIPPING = {
    "recipient_name": "受取 太郎",
    "postal_code": "123-4567",
    "prefecture_code": "13",
    "address1": "千代田区千代田1-1",
    "address2": "テストビル101",
    "phone_number": "03-1234-5678",
}


# trace: NFR-OM-06
@pytest.fixture(autouse=True)
def isolated_test_hooks(settings, tmp_path):
    """Each test gets an empty, private test-hook state file (NFR-OM-06)."""
    settings.TEST_HOOKS_ENABLED = True
    settings.TEST_HOOKS_FILE = str(tmp_path / "test-hooks.json")
    testhooks._cache.update({"mtime": None, "path": None, "state": {}})
    yield
    testhooks._cache.update({"mtime": None, "path": None, "state": {}})


# trace: NFR-OM-06
@pytest.fixture
def clock_at():
    """Fix the system clock through the NFR-OM-06 (1) test hook."""

    def setter(value: str):
        testhooks.set_state(fixed_now=value)
        return datetime.fromisoformat(value).astimezone(JST)

    return setter


# trace: NFR-OM-06
class LogCapture:
    """Collects the JSON Lines written to the application logger."""

    def __init__(self):
        self.stream = io.StringIO()

    def lines(self) -> list[dict]:
        return [json.loads(line) for line in self.stream.getvalue().splitlines() if line.strip()]

    def text(self) -> str:
        return self.stream.getvalue()


# trace: NFR-OM-06
@pytest.fixture
def app_logs():
    capture = LogCapture()
    handler = logging.StreamHandler(capture.stream)
    handler.setFormatter(JsonLinesFormatter())
    logger = logging.getLogger(LOGGER_NAME)
    logger.addHandler(handler)
    try:
        yield capture
    finally:
        logger.removeHandler(handler)


# trace: FR-001, FR-002, FR-010, FR-011, FR-021, FR-024, FR-030, FR-031
class Factory:
    """Creates independent test data for one test (Database criterion: Test Data)."""

    def __init__(self):
        self.counter = 0

    def _next(self) -> int:
        self.counter += 1
        return self.counter

    def user(self, role="buyer", email=None, password=DEFAULT_PASSWORD, name="試験 太郎"):
        from accounts.models import User

        number = self._next()
        user = User.objects.create_user(
            email=email or f"user{number}@example.com",
            password=password,
            name=name,
            role=role,
            registered_at=datetime(2027, 1, 1, 9, 0, tzinfo=JST),
        )
        user.raw_password = password
        return user

    def buyer(self, **kwargs):
        return self.user(role="buyer", **kwargs)

    def admin(self, **kwargs):
        return self.user(role="admin", name=kwargs.pop("name", "管理 花子"), **kwargs)

    def supplier(self, code=None, name="試験仕入先"):
        from catalog.models import Supplier

        return Supplier.objects.create(code=code or f"SUP-{self._next()}", name=name)

    def category(self, code=None, name=None, parent=None, display_order=0):
        from catalog.models import Category

        number = self._next()
        return Category.objects.create(
            code=code or f"cat-{number}",
            name=name or f"分類{number}",
            parent=parent,
            depth=(parent.depth + 1) if parent else 1,
            display_order=display_order,
        )

    def product(self, name="試験商品", code=None, published=True, registered_at=None, categories=(), description=""):
        from catalog.models import Product, ProductCategory

        product = Product.objects.create(
            code=code or f"ITEM-{self._next()}",
            name=name,
            description=description,
            is_published=published,
            registered_at=registered_at or datetime(2027, 3, 1, 10, 0, tzinfo=JST),
        )
        for category in categories:
            ProductCategory.objects.create(product=product, category=category)
        return product

    def unit(self, product=None, sku=None, price=1000, stock=10, supplier=None, spec_name="標準"):
        from catalog.models import StockUnit

        return StockUnit.objects.create(
            product=product or self.product(),
            supplier=supplier or self.supplier(),
            sku=sku or f"SKU-{self._next()}",
            spec_name=spec_name,
            price=price,
            stock_quantity=stock,
            updated_at=datetime(2027, 3, 1, 10, 0, tzinfo=JST),
        )

    def coupon(
        self,
        code=None,
        discount_type="fixed",
        value=500,
        minimum=0,
        valid_from="2027-01-01T00:00:00+09:00",
        valid_to="2027-12-31T23:59:59+09:00",
        name="試験クーポン",
    ):
        from cart.models import Coupon

        return Coupon.objects.create(
            code=code or f"CPN-{self._next()}",
            name=name,
            discount_type=discount_type,
            discount_value=value,
            min_purchase_amount=minimum,
            valid_from=datetime.fromisoformat(valid_from),
            valid_to=datetime.fromisoformat(valid_to),
        )

    def cart(self, buyer, lines=(), coupon=None):
        """Active cart rows written directly (used to prepare states such as later price / publication changes)."""
        from cart.models import Cart, CartItem

        now = datetime(2027, 4, 1, 9, 0, tzinfo=JST)
        cart = Cart.objects.create(buyer=buyer, coupon=coupon, status="active", created_at=now, updated_at=now)
        for index, (unit, quantity) in enumerate(lines):
            CartItem.objects.create(cart=cart, stock_unit=unit, quantity=quantity, added_at=now.replace(second=index))
        return cart

    def order(self, buyer, lines, coupon=None, shipping=None):
        """Order confirmed through FR-030 (status created)."""
        from orders.services import confirm_order

        self.cart(buyer, lines, coupon)
        return confirm_order(buyer, dict(shipping or VALID_SHIPPING))

    def paid_order(self, buyer, lines):
        from orders.services import pay_order

        order = self.order(buyer, lines)
        return pay_order(buyer, order.pk, "approve")


# trace: FR-001, FR-010, FR-021, FR-030
@pytest.fixture
def make(db):
    return Factory()


# trace: FR-002
def bearer_client(user) -> APIClient:
    from accounts.services import login_api

    result = login_api(user.email, user.raw_password)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {result.token}")
    client.raw_token = result.token
    return client


# trace: FR-002
@pytest.fixture
def api_as():
    """Web API client logged in as the given user (Bearer login state issued by FR-002)."""
    return bearer_client


# trace: FR-002
@pytest.fixture
def anon_api():
    return APIClient()


# trace: FR-002
@pytest.fixture
def screen_as(clock_at):
    """Screen client with a session login (UI screens); the clock is fixed so inactivity is deterministic."""

    def build(user, now="2027-04-01T10:00:00+09:00"):
        clock_at(now)
        client = Client()
        client.force_login(user)
        return client

    return build
