# trace: DR-001, DR-003, DR-004, DR-006, DR-007, FR-002, FR-030
# trace: NFR-EN-04
"""Shared fixtures of the unit tests.

Test data are always created by the tests themselves in the disposable
test database (no production data, no fixed records). Times are fixed
through the single business clock (core.clock) so that boundary tests
are deterministic.
"""

from __future__ import annotations

import itertools
from datetime import datetime, timedelta

import pytest
from django.test import Client
from rest_framework.test import APIClient

from accounts.models import Role, User
from catalog.models import Category, Coupon, DiscountType, Product, ProductCategory, Sku, Supplier
from core import clock

JST = clock.JST
BASE_TIME = datetime(2027, 4, 10, 10, 0, 0, tzinfo=JST)
PASSWORD = "Passw0rd1"
SHIPPING = {
    "recipient_name": "山田 太郎",
    "postal_code": "1234567",
    "prefecture_code": "13",
    "address1": "千代田区千代田1-1",
    "address2": "",
    "phone": "0312345678",
}


# trace: NFR-EN-04
@pytest.fixture(autouse=True)
def _hooks_off(settings):
    """Test hooks (NFR-OM-06) stay off unless a test enables them."""
    settings.MC_TEST_HOOKS_ENABLED = False


# trace: NFR-EN-04
class FrozenClock:
    """Replaces the business clock; `set` / `advance` move the
    processing time.
    """

    def __init__(self, at: datetime):
        self.at = at

    def __call__(self) -> datetime:
        return self.at

    def set(self, at: datetime) -> None:
        self.at = at

    def advance(self, **delta) -> None:
        self.at = self.at + timedelta(**delta)


# trace: NFR-EN-04
@pytest.fixture
def frozen(monkeypatch) -> FrozenClock:
    fixed = FrozenClock(BASE_TIME)
    monkeypatch.setattr("core.clock.now_precise", fixed)
    return fixed


# trace: DR-001
@pytest.fixture
def make_user(db):
    counter = itertools.count(1)

    def make(
        role: str = Role.BUYER,
        email: str | None = None,
        password: str = PASSWORD,
        name: str = "山田 太郎",
    ):
        number = next(counter)
        return User.objects.create_user(
            email or f"user{number}@example.com", password, name, role, registered_at=BASE_TIME
        )

    return make


# trace: DR-001
@pytest.fixture
def buyer(make_user):
    return make_user(email="buyer1@example.com", name="購入者 一郎")


# trace: DR-001
@pytest.fixture
def buyer2(make_user):
    return make_user(email="buyer2@example.com", name="購入者 二郎")


# trace: DR-001
@pytest.fixture
def admin_user(make_user):
    return make_user(role=Role.ADMIN, email="admin1@example.com", name="管理者 一子")


# trace: DR-003, DR-004, DR-006, DR-007
class CatalogFactory:
    """Creates master data the same way the initial data load would
    (registration order = primary key).
    """

    def __init__(self):
        self.numbers = itertools.count(1)
        self.supplier = Supplier.objects.create(code="SUP-01", name="仕入先A")

    def supplier_row(self, code: str, name: str) -> Supplier:
        return Supplier.objects.create(code=code, name=name)

    def category(
        self, code: str, name: str, parent: Category | None = None, display_order: int = 0
    ) -> Category:
        depth = 1 if parent is None else parent.depth + 1
        return Category.objects.create(
            code=code, name=name, parent=parent, depth=depth, display_order=display_order
        )

    def product(
        self,
        name: str = "商品",
        description: str = "",
        published: bool = True,
        registered_at: datetime | None = None,
        categories=(),
    ) -> Product:
        number = next(self.numbers)
        product = Product.objects.create(
            code=f"P-{number:04d}",
            name=name,
            description=description,
            is_published=published,
            registered_at=registered_at or BASE_TIME,
        )
        for category in categories:
            ProductCategory.objects.create(product=product, category=category)
        return product

    def sku(
        self,
        product: Product | None = None,
        price: int = 1000,
        stock: int = 10,
        spec: str = "標準",
        code: str | None = None,
        supplier: Supplier | None = None,
    ) -> Sku:
        number = next(self.numbers)
        product = product or self.product()
        return Sku.objects.create(
            sku=code or f"SKU-{number:04d}",
            product=product,
            supplier=supplier or self.supplier,
            spec_name=spec,
            price=price,
            stock_quantity=stock,
            updated_at=BASE_TIME,
        )

    def coupon(
        self,
        code: str = "SAVE10",
        discount_type: str = DiscountType.PERCENT,
        value: int = 10,
        min_purchase: int = 0,
        valid_from: datetime | None = None,
        valid_to: datetime | None = None,
        name: str = "テストクーポン",
    ) -> Coupon:
        return Coupon.objects.create(
            code=code,
            name=name,
            discount_type=discount_type,
            discount_value=value,
            min_purchase_amount=min_purchase,
            valid_from=valid_from or BASE_TIME - timedelta(days=10),
            valid_to=valid_to or BASE_TIME + timedelta(days=10),
        )


# trace: DR-003, DR-004, DR-006, DR-007
@pytest.fixture
def catalog(db) -> CatalogFactory:
    return CatalogFactory()


# trace: FR-002
@pytest.fixture
def api() -> APIClient:
    return APIClient()


# trace: FR-002
@pytest.fixture
def login_api(db):
    """Web API client logged in through FR-002 (Authorization: Bearer
    <token>).
    """

    def make(user: User, password: str = PASSWORD) -> APIClient:
        client = APIClient()
        response = client.post(
            "/api/auth/login", {"email": user.email, "password": password}, format="json"
        )
        assert response.status_code == 200, response.content
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.json()['token']}")
        client.token = response.json()["token"]
        return client

    return make


# trace: FR-002
@pytest.fixture
def web_login(db):
    """Screen client with a session login for the given user."""

    def make(user: User) -> Client:
        client = Client()
        client.force_login(user)
        return client

    return make


# trace: FR-030
@pytest.fixture
def place_order(db):
    """Puts the given (sku, quantity) lines into the buyer's cart and
    confirms the order (FR-021, FR-030).
    """
    from cart import services as cart_services
    from orders import services as order_services

    def make(
        user: User, lines, coupon_code: str | None = None, shipping: dict | None = None
    ) -> dict:
        for sku, quantity in lines:
            cart_services.add_item(user, {"sku_id": sku.pk, "quantity": quantity})
        if coupon_code:
            cart_services.apply_coupon(user, {"coupon_code": coupon_code})
        return order_services.place_order(user, dict(shipping or SHIPPING))

    return make
