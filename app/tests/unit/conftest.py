# trace: FR-001, FR-012, FR-021, FR-024, FR-030, FR-031, FR-060
"""Fixtures shared by the unit tests.

Every value used here is fictional verification data (Project AI Steering 11):
no production personal data, no production credential and no production
database is involved. The database used by the tests is the disposable
``test_<DB_NAME>`` created by pytest-django in the PostgreSQL container of the
verification environment (ENV-01).
"""

import logging
from datetime import datetime, timedelta

import pytest
from django.utils import timezone

from core import constants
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

# Fictional password that satisfies NFR-SC-16 (8..64 chars, letter + digit).
TEST_PASSWORD = "Verify2027pass"


# trace: FR-030
def jst(year, month, day, hour=0, minute=0, second=0, microsecond=0):
    """A JST moment (CMN-29: every judgement is made in Japanese time)."""
    return timezone.make_aware(
        datetime(year, month, day, hour, minute, second, microsecond)
    )


# trace: FR-001, FR-012, FR-021, FR-024, FR-030, FR-031, FR-060
class Factory:
    """Builders for the D-01..D-15 rows the tests need."""

    def __init__(self, at):
        self.at = at
        self._sequence = 0

    def next_number(self):
        self._sequence += 1
        return self._sequence

    def user(
        self,
        email=None,
        role=constants.UserRole.BUYER,
        name="検証 太郎",
        password=TEST_PASSWORD,
    ):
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
        depth = 1 if parent is None else parent.depth + 1
        return Category.objects.create(
            category_code=code or f"cat-{number:03d}",
            category_name=name or f"分類{number}",
            parent=parent,
            depth=depth,
            sort_order=sort_order,
        )

    def product(
        self,
        code=None,
        name=None,
        is_published=True,
        categories=(),
        description="",
        registered_at=None,
    ):
        number = self.next_number()
        product = Product.objects.create(
            product_code=code or f"PRD-{number:04d}",
            product_name=name or f"検証商品{number}",
            description=description,
            is_published=is_published,
            registered_at=registered_at or self.at,
        )
        for category in categories:
            ProductCategory.objects.create(product=product, category=category)
        return product

    def sku(
        self,
        product=None,
        code=None,
        price=1000,
        stock_quantity=10,
        variant_name="標準",
        supplier=None,
    ):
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
            valid_to=valid_to or (self.at + timedelta(days=1)),
        )

    def cart(self, buyer, coupon=None, status=constants.CartStatus.ACTIVE):
        return Cart.objects.create(
            buyer=buyer,
            coupon=coupon,
            status=status,
            created_at=self.at,
            updated_at=self.at,
        )

    def cart_item(self, cart, sku, quantity=1, added_at=None):
        return CartItem.objects.create(
            cart=cart, sku=sku, quantity=quantity, added_at=added_at or self.at
        )

    def order(
        self,
        buyer,
        lines=(),
        status=constants.OrderStatus.CREATED,
        ordered_at=None,
        paid_at=None,
        with_address=True,
    ):
        """An order with its items, address and the ST-PO-01 history row."""
        ordered_at = ordered_at or self.at
        subtotal = sum(sku.price * quantity for sku, quantity in lines)
        shipping_fee = (
            0 if subtotal >= constants.FREE_SHIPPING_THRESHOLD else constants.SHIPPING_FEE
        )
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
        if with_address:
            ShippingAddress.objects.create(
                order=order,
                recipient_name="検証 花子",
                postal_code="1234567",
                prefecture_code="13",
                address1="検証市検証町1-2-3",
                address2="検証ビル101",
                phone_number="09012345678",
            )
        OrderStatusHistory.objects.create(
            order=order,
            from_status="",
            to_status=constants.OrderStatus.CREATED,
            changed_at=ordered_at,
            actor=buyer,
            actor_role=buyer.role,
        )
        return order


# trace: FR-030
@pytest.fixture
def at():
    """Fixed processing time used instead of the real clock (deterministic)."""
    return jst(2027, 4, 15, 10, 0, 0)


# trace: FR-001, FR-021, FR-030, FR-060
@pytest.fixture
def factory(db, at):
    """Test data builder bound to the disposable test database."""
    return Factory(at)


# trace: FR-030
@pytest.fixture
def shipping_input():
    """A valid 配送先 (FR-030 6.15.3) usable as request data."""
    return {
        "recipient_name": "検証 花子",
        "postal_code": "1234567",
        "prefecture_code": "13",
        "address1": "検証市検証町1-2-3",
        "address2": "検証ビル101",
        "phone_number": "09012345678",
    }


# trace: FR-031, FR-060
class RecordingHandler(logging.Handler):
    """Keeps the emitted records so that a test can inspect LOG-01..LOG-06."""

    def __init__(self):
        super().__init__()
        self.records = []

    def emit(self, record):
        self.records.append(record)


# trace: FR-031, FR-060
@pytest.fixture
def capture_logs():
    """Collect the records of a named logger.

    The application loggers do not propagate to the root logger (settings
    LOGGING), so a handler is attached to the logger under test instead of
    relying on the root handler.
    """
    attached = []

    def capture(name, level=logging.INFO):
        logger = logging.getLogger(name)
        handler = RecordingHandler()
        handler.setLevel(level)
        logger.addHandler(handler)
        attached.append((logger, handler))
        return handler.records

    yield capture

    for logger, handler in attached:
        logger.removeHandler(handler)
