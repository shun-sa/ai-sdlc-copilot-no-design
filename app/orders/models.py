# trace: DR-010, DR-011, DR-012, DR-013, DR-014, FR-030
"""Orders and their related records (DR-010〜DR-014).

Payment records and status history records are identified by an internal
auto-increment key; they have no user-facing identifier. Recording order
(CMN-39 / "記録した順") follows that key.
"""
from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import Q

from catalog.models import Coupon, DiscountType, Sku


# trace: DR-010
class OrderStatus(models.TextChoices):
    """CD-02 注文状態."""

    CREATED = "created", "注文受付"
    PAID = "paid", "支払済"
    SHIPPED = "shipped", "出荷済"
    DELIVERED = "delivered", "配達完了"
    CANCELLED = "cancelled", "キャンセル済"


# trace: DR-013
class PaymentResult(models.TextChoices):
    """CD-05 決済結果."""

    APPROVED = "approved", "承認"
    DECLINED = "declined", "否認"
    ERROR = "error", "連携エラー"


# trace: DR-010, FR-030
class OrderNumberCounter(models.Model):
    """Issues order numbers in confirmation order (PO- + 8 digits). Gaps
    are allowed.
    """

    name = models.CharField(max_length=20, unique=True)
    last_value = models.BigIntegerField(default=0)

    class Meta:
        db_table = "mc_order_number_counter"


# trace: DR-010
class Order(models.Model):
    order_number = models.CharField(max_length=11, unique=True)
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="orders"
    )
    status = models.CharField(
        max_length=10, choices=OrderStatus.choices, default=OrderStatus.CREATED
    )
    coupon = models.ForeignKey(
        Coupon, null=True, blank=True, on_delete=models.PROTECT, related_name="orders"
    )
    coupon_code = models.CharField(max_length=20, null=True, blank=True)
    discount_type = models.CharField(
        max_length=10, choices=DiscountType.choices, null=True, blank=True
    )
    discount_value = models.PositiveIntegerField(null=True, blank=True)
    subtotal = models.BigIntegerField()
    discount_amount = models.BigIntegerField(default=0)
    discounted_subtotal = models.BigIntegerField()
    shipping_fee = models.IntegerField()
    tax = models.BigIntegerField()
    total = models.BigIntegerField()
    ordered_at = models.DateTimeField()
    paid_at = models.DateTimeField(null=True, blank=True)
    shipped_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    tracking_number = models.CharField(max_length=30, null=True, blank=True)

    class Meta:
        db_table = "mc_order"
        indexes = [
            models.Index(fields=["buyer", "ordered_at"]),
            models.Index(fields=["ordered_at"]),
        ]


# trace: DR-011
class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    sku = models.ForeignKey(Sku, on_delete=models.PROTECT, related_name="order_items")
    sku_code = models.CharField(max_length=32)
    product_name = models.CharField(max_length=100)
    spec_name = models.CharField(max_length=50)
    unit_price = models.PositiveIntegerField()
    quantity = models.PositiveSmallIntegerField()
    line_total = models.BigIntegerField()
    position = models.PositiveIntegerField()

    class Meta:
        db_table = "mc_order_item"
        constraints = [models.UniqueConstraint(fields=["order", "sku"], name="uq_order_item_sku")]


# trace: DR-012
class ShippingAddress(models.Model):
    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name="shipping_address")
    recipient_name = models.CharField(max_length=50)
    postal_code = models.CharField(max_length=7)
    prefecture_code = models.CharField(max_length=2)
    address1 = models.CharField(max_length=100)
    address2 = models.CharField(max_length=100, null=True, blank=True)
    phone = models.CharField(max_length=11)

    class Meta:
        db_table = "mc_shipping_address"


# trace: DR-013
class PaymentRecord(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="payments")
    result = models.CharField(max_length=10, choices=PaymentResult.choices)
    amount = models.BigIntegerField()
    transaction_reference = models.CharField(max_length=21, null=True, blank=True)
    processed_at = models.DateTimeField()

    class Meta:
        db_table = "mc_payment_record"
        constraints = [
            models.UniqueConstraint(
                fields=["order"],
                condition=Q(result="approved"),
                name="uq_payment_approved_per_order",
            ),
        ]


# trace: DR-014
class OrderStatusHistory(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="status_history")
    from_status = models.CharField(
        max_length=10, choices=OrderStatus.choices, null=True, blank=True
    )
    to_status = models.CharField(max_length=10, choices=OrderStatus.choices)
    changed_at = models.DateTimeField()
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="order_status_changes"
    )
    actor_role = models.CharField(max_length=10)

    class Meta:
        db_table = "mc_order_status_history"
