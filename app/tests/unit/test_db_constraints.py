# trace: DR-001, DR-003, DR-006, DR-008, DR-009, DR-010, DR-013, FR-030
# trace: FR-031
"""Database constraints that back the concurrency and integrity rules
(CMN-19/20/23, DQ rules), checked on the disposable test database built
from the production migrations."""

from __future__ import annotations

from io import StringIO

import pytest
from django.core.management import call_command
from django.db import IntegrityError, transaction

from accounts.models import User
from cart.models import Cart, CartItem, CartStatus
from catalog.models import Category, Sku
from orders.models import Order, PaymentRecord, PaymentResult
from tests.unit.conftest import BASE_TIME


# trace: DR-001, DR-003, DR-006, DR-008, DR-009, DR-010, DR-013
def _rejected(create) -> bool:
    try:
        with transaction.atomic():
            create()
    except IntegrityError:
        return True
    return False


# trace: DR-001,DR-003,DR-006,DR-008,DR-009,DR-010,DR-013,FR-030,FR-031
@pytest.mark.django_db
class TestConstraints:
    def test_schema_matches_the_models(self):
        call_command("makemigrations", "--check", "--dry-run", stdout=StringIO())

    def test_email_is_unique(self, buyer):
        assert _rejected(
            lambda: User.objects.create_user(
                buyer.email, "Passw0rd1", "x", registered_at=BASE_TIME
            )
        )

    def test_stock_never_below_zero(self, catalog):
        sku = catalog.sku(stock=1)
        assert _rejected(lambda: Sku.objects.filter(pk=sku.pk).update(stock_quantity=-1))
        sku.refresh_from_db()
        assert sku.stock_quantity == 1

    def test_category_depth_is_one_to_three(self, catalog):
        assert _rejected(lambda: Category.objects.create(code="x", name="x", depth=4))
        assert _rejected(lambda: Category.objects.create(code="y", name="y", depth=0))

    def test_category_name_unique_among_roots_and_siblings(self, catalog):
        root = catalog.category("r", "同名")
        assert _rejected(lambda: Category.objects.create(code="r2", name="同名", depth=1))
        catalog.category("c1", "子", parent=root)
        assert _rejected(
            lambda: Category.objects.create(code="c2", name="子", parent=root, depth=2)
        )

    def test_one_active_cart_per_buyer(self, buyer):
        Cart.objects.create(
            buyer=buyer, status=CartStatus.ACTIVE, created_at=BASE_TIME, updated_at=BASE_TIME
        )
        assert _rejected(
            lambda: Cart.objects.create(
                buyer=buyer, status=CartStatus.ACTIVE, created_at=BASE_TIME, updated_at=BASE_TIME
            )
        )
        Cart.objects.create(
            buyer=buyer, status=CartStatus.ORDERED, created_at=BASE_TIME, updated_at=BASE_TIME
        )

    def test_one_line_per_sku_in_a_cart(self, buyer, catalog):
        cart = Cart.objects.create(buyer=buyer, created_at=BASE_TIME, updated_at=BASE_TIME)
        sku = catalog.sku()
        CartItem.objects.create(cart=cart, sku=sku, quantity=1, added_at=BASE_TIME)
        assert _rejected(
            lambda: CartItem.objects.create(cart=cart, sku=sku, quantity=1, added_at=BASE_TIME)
        )

    def test_order_number_unique_and_one_approved_payment_per_order(
        self, buyer, catalog, place_order
    ):
        detail = place_order(buyer, [(catalog.sku(), 1)])
        order = Order.objects.get(pk=detail["order_id"])
        assert _rejected(
            lambda: Order.objects.create(
                order_number=order.order_number,
                buyer=buyer,
                subtotal=0,
                discounted_subtotal=0,
                shipping_fee=0,
                tax=0,
                total=0,
                ordered_at=BASE_TIME,
            )
        )
        for _ in range(2):
            PaymentRecord.objects.create(
                order=order, result=PaymentResult.DECLINED, amount=1, processed_at=BASE_TIME
            )
        PaymentRecord.objects.create(
            order=order,
            result=PaymentResult.APPROVED,
            amount=1,
            processed_at=BASE_TIME,
            transaction_reference="MOCK-AAAAAAAAAAAAAAAA",
        )
        assert _rejected(
            lambda: PaymentRecord.objects.create(
                order=order,
                result=PaymentResult.APPROVED,
                amount=1,
                processed_at=BASE_TIME,
                transaction_reference="MOCK-BBBBBBBBBBBBBBBB",
            )
        )
