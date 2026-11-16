# trace: FR-001, FR-002, FR-021, FR-030, FR-031, FR-060
"""Shared fixtures for the MiniCommerce integration tests (RUN-C0-20261113-01).

Scope: the integration between the screens / Web API, the shared business
services, the database and the mock payment service (IF-01). Expected results
are taken from the requirement documents and the use case acceptance criteria,
never from the current behaviour of the production code.

Every value used here is fictional verification data: no production personal
data, no production credential, no production database. The database is the
disposable ``test_<DB_NAME>`` created by pytest-django in the PostgreSQL
container of the verification environment (ENV-01, NFR-SC-25).
"""

import io
import json
import logging
import threading
from datetime import datetime, timedelta

import pytest
from django.db import connection, connections
from django.test import Client
from django.utils import timezone

from core import constants
from core.logging import JsonLinesFormatter
from core.models import (
    Cart,
    CartItem,
    Category,
    Coupon,
    Order,
    OrderItem,
    OrderStatusHistory,
    Product,
    ProductCategory,
    ShippingAddress,
    Sku,
    Supplier,
    User,
)

# Fictional password satisfying NFR-SC-16 (8..64 chars, letter + digit).
PASSWORD = "Integra2027pass"

SHIPPING = {
    "recipient_name": "検証 花子",
    "postal_code": "1234567",
    "prefecture_code": "13",
    "address1": "検証市検証町1-2-3",
    "address2": "検証ビル101",
    "phone_number": "09012345678",
}


def jst(year, month, day, hour=0, minute=0, second=0):
    return timezone.make_aware(datetime(year, month, day, hour, minute, second))


class Api:
    """Thin Web API client (Authorization: Bearer <token>)."""

    def __init__(self, token=None, user=None):
        self.client = Client()
        self.token = token
        self.user = user

    def _headers(self, extra=None):
        headers = {}
        if self.token:
            headers["authorization"] = f"Bearer {self.token}"
        if extra:
            headers.update(extra)
        return headers

    def get(self, path, data=None, headers=None):
        return self.client.get(path, data=data, headers=self._headers(headers))

    def post(self, path, payload=None, headers=None):
        return self.client.post(
            path,
            data=json.dumps(payload if payload is not None else {}),
            content_type="application/json",
            headers=self._headers(headers),
        )

    def patch(self, path, payload=None, headers=None):
        return self.client.patch(
            path,
            data=json.dumps(payload if payload is not None else {}),
            content_type="application/json",
            headers=self._headers(headers),
        )

    def delete(self, path, headers=None):
        return self.client.delete(path, headers=self._headers(headers))


def api_login(email, password=PASSWORD):
    """FR-002 login through the Web API; returns an authenticated client."""
    response = Api().post("/api/auth/login", {"email": email, "password": password})
    assert response.status_code == 200, response.content
    body = response.json()
    return Api(token=body["token"])


def screen_login(email, password=PASSWORD, client=None):
    """FR-002 login through SCR-004; returns the screen client."""
    client = client or Client()
    response = client.post("/login", {"email": email, "password": password})
    assert response.status_code == 302, response.content
    return client


class Factory:
    """Builders for the D-01..D-15 rows the integration tests need."""

    def __init__(self, at):
        self.at = at
        self._sequence = 0

    def next_number(self):
        self._sequence += 1
        return self._sequence

    def user(self, email=None, role=constants.UserRole.BUYER, name="検証 太郎", password=PASSWORD):
        user = User(
            email=email or f"buyer{self.next_number()}@example.test",
            name=name,
            role=role,
            created_at=self.at,
        )
        user.set_password(password)
        user.save()
        return user

    def buyer(self, **kwargs):
        return self.user(role=constants.UserRole.BUYER, **kwargs)

    def admin(self, **kwargs):
        kwargs.setdefault("email", f"admin{self.next_number()}@example.test")
        kwargs.setdefault("name", "検証 管理者")
        return self.user(role=constants.UserRole.ADMIN, **kwargs)

    def supplier(self, code=None, name="検証仕入先"):
        return Supplier.objects.create(
            supplier_code=code or f"SUP-{self.next_number():03d}", supplier_name=name
        )

    def category(self, code=None, name=None, parent=None, sort_order=0):
        number = self.next_number()
        return Category.objects.create(
            category_code=code or f"cat-{number:03d}",
            category_name=name or f"分類{number}",
            parent=parent,
            depth=1 if parent is None else parent.depth + 1,
            sort_order=sort_order,
        )

    def product(self, code=None, name=None, is_published=True, categories=(), registered_at=None):
        number = self.next_number()
        product = Product.objects.create(
            product_code=code or f"PRD-{number:04d}",
            product_name=name or f"検証商品{number}",
            description="結合試験用の架空商品です。",
            is_published=is_published,
            registered_at=registered_at or self.at,
        )
        for category in categories:
            ProductCategory.objects.create(product=product, category=category)
        return product

    def sku(self, product=None, code=None, price=1000, stock_quantity=10, variant_name="標準", supplier=None):
        number = self.next_number()
        return Sku.objects.create(
            sku=code or f"SKU-{number:04d}",
            product=product or self.product(),
            supplier=supplier or self.supplier(),
            variant_name=variant_name,
            price=price,
            stock_quantity=stock_quantity,
            updated_at=self.at,
        )

    def coupon(
        self,
        code=None,
        discount_type=constants.DiscountType.RATE,
        discount_value=10,
        min_purchase_amount=0,
        valid_from=None,
        valid_to=None,
    ):
        return Coupon.objects.create(
            coupon_code=code or f"CPN-{self.next_number():03d}",
            coupon_name="検証クーポン",
            discount_type=discount_type,
            discount_value=discount_value,
            min_purchase_amount=min_purchase_amount,
            valid_from=valid_from or (self.at - timedelta(days=1)),
            valid_to=valid_to or (self.at + timedelta(days=30)),
        )

    def cart(self, buyer, coupon=None, status=constants.CartStatus.ACTIVE):
        return Cart.objects.create(
            buyer=buyer, coupon=coupon, status=status, created_at=self.at, updated_at=self.at
        )

    def cart_item(self, cart, sku, quantity=1):
        return CartItem.objects.create(cart=cart, sku=sku, quantity=quantity, added_at=self.at)

    def order(self, buyer, lines=(), status=constants.OrderStatus.CREATED, ordered_at=None, paid_at=None):
        """An order with its items, address and the ST-PO-01 history row."""
        ordered_at = ordered_at or self.at
        subtotal = sum(sku.price * quantity for sku, quantity in lines)
        shipping_fee = 0 if subtotal >= constants.FREE_SHIPPING_THRESHOLD else constants.SHIPPING_FEE
        tax_amount = (subtotal + shipping_fee) * constants.CONSUMPTION_TAX_PERCENT // 100
        order = Order.objects.create(
            order_number=f"PO-{self.next_number():08d}",
            buyer=buyer,
            status=status,
            subtotal=subtotal,
            discount_amount=0,
            discounted_subtotal=subtotal,
            shipping_fee=shipping_fee,
            tax_amount=tax_amount,
            total_amount=subtotal + shipping_fee + tax_amount,
            ordered_at=ordered_at,
            paid_at=paid_at,
        )
        for position, (sku, quantity) in enumerate(lines, start=1):
            OrderItem.objects.create(
                order=order,
                sku=sku,
                position=position,
                sku_code=sku.sku,
                product_name=sku.product.product_name,
                variant_name=sku.variant_name,
                unit_price=sku.price,
                quantity=quantity,
                line_amount=sku.price * quantity,
            )
        ShippingAddress.objects.create(order=order, **SHIPPING)
        OrderStatusHistory.objects.create(
            order=order,
            from_status="",
            to_status=constants.OrderStatus.CREATED,
            changed_at=ordered_at,
            actor=buyer,
            actor_role=buyer.role,
        )
        return order


class LogCapture:
    """Collects the JSON Lines output of **every** logger of the running system.

    NFR-SC-06 applies to all logs (LOG-01..LOG-06), so the handler is attached
    to the root logger and additionally to every logger configured with
    ``propagate = False`` (the settings isolate ``minicommerce``,
    ``django.request``, ``django.db.backends`` and ``django.server``). Watching
    one logger tree only would leave output paths unobserved, which is exactly
    how a forbidden field could reach a log unnoticed.
    """

    def __init__(self):
        self.stream = io.StringIO()
        self.handler = logging.StreamHandler(self.stream)
        self.handler.setFormatter(JsonLinesFormatter())
        self.handler.setLevel(logging.NOTSET)
        root = logging.getLogger()
        self.loggers = [root]
        for name in sorted(root.manager.loggerDict):
            logger = logging.getLogger(name)
            # A record of a non propagating logger never reaches the root
            # handler, so each of them is observed directly. Records are still
            # captured once: propagation stops at the first such ancestor.
            if isinstance(logger, logging.Logger) and not logger.propagate:
                self.loggers.append(logger)
        for logger in self.loggers:
            logger.addHandler(self.handler)

    def close(self):
        for logger in self.loggers:
            logger.removeHandler(self.handler)

    def raw(self):
        self.handler.flush()
        return self.stream.getvalue()

    def records(self):
        return [json.loads(line) for line in self.raw().splitlines() if line.strip()]

    def of(self, log_id):
        return [record for record in self.records() if record.get("log") == log_id]

    def loggers_seen(self):
        return {record.get("logger", "") for record in self.records()}


def _bound_worker_connection(seconds=30):
    """Bound how long a worker may wait for a row lock.

    Without this, a worker blocked on a lock can outlive ``join`` and keep a
    transaction open, which leaves the disposable test database unusable for
    the following tests. A pathological wait must surface as a test error, not
    as a silent hang (the bound is far above the intentional waits used by the
    concurrency cases).
    """
    with connection.cursor() as cursor:
        cursor.execute(f"SET lock_timeout = '{seconds}s'")
        cursor.execute(f"SET idle_in_transaction_session_timeout = '{seconds}s'")


def run_parallel(tasks, timeout=60):
    """Run ``tasks`` simultaneously; returns the value or the exception of each."""
    barrier = threading.Barrier(len(tasks))
    results = [None] * len(tasks)

    def runner(index, task):
        try:
            _bound_worker_connection()
            barrier.wait(timeout=timeout)
            results[index] = task()
        except BaseException as exc:  # recorded, re-checked by the test
            results[index] = exc
        finally:
            connections.close_all()

    threads = [
        threading.Thread(target=runner, args=(index, task), daemon=True)
        for index, task in enumerate(tasks)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=timeout)
    alive = [thread.name for thread in threads if thread.is_alive()]
    assert not alive, f"並行実行の worker が終了しませんでした: {alive}"
    return results


@pytest.fixture
def at():
    """Processing time used for prepared rows (CMN-29: Japanese time)."""
    return timezone.localtime(timezone.now()).replace(microsecond=0)


@pytest.fixture
def factory(db, at):
    return Factory(at)


@pytest.fixture
def tfactory(transactional_db, at):
    """Factory bound to a committing database (used by the concurrency cases)."""
    return Factory(at)


@pytest.fixture
def shipping():
    return dict(SHIPPING)


@pytest.fixture
def logs():
    capture = LogCapture()
    yield capture
    capture.close()
