# trace: DR-010, DR-011, DR-012, DR-013, DR-014, FR-030, FR-031, FR-033, FR-034, FR-042, FR-043, FR-044
# trace: FR-045, NFR-SC-23
"""Orders (DR-010), order items (DR-011), shipping addresses (DR-012), payment records (DR-013) and order status
history (DR-014). Order items / addresses / payment records / history are never updated after registration."""

from django.conf import settings
from django.db import models
from django.db.models import Q

from core import codes


# trace: DR-010, FR-030, FR-031, FR-034, FR-043, FR-044, FR-045
class Order(models.Model):
    """DR-010 注文. Amounts are integers in yen fixed at confirmation time."""

    order_number = models.CharField(max_length=11, unique=True)
    buyer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="orders")
    status = models.CharField(max_length=10, choices=list(codes.ORDER_STATUS_LABELS.items()))
    coupon = models.ForeignKey("cart.Coupon", null=True, blank=True, on_delete=models.PROTECT, related_name="orders")
    coupon_code = models.CharField(max_length=20, null=True, blank=True)
    discount_type = models.CharField(max_length=12, null=True, blank=True)
    discount_value = models.PositiveIntegerField(null=True, blank=True)
    subtotal = models.BigIntegerField()
    discount_amount = models.BigIntegerField()
    discounted_subtotal = models.BigIntegerField()
    shipping_fee = models.PositiveIntegerField()
    tax_amount = models.BigIntegerField()
    total = models.BigIntegerField()
    ordered_at = models.DateTimeField()
    paid_at = models.DateTimeField(null=True, blank=True)
    shipped_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    tracking_number = models.CharField(max_length=30, null=True, blank=True)

    class Meta:
        db_table = "mc_order"
        ordering = ["id"]


# trace: DR-011, FR-030, FR-033, FR-042
class OrderItem(models.Model):
    """DR-011 注文明細 (copy of the stock unit / product values at confirmation time)."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    stock_unit = models.ForeignKey("catalog.StockUnit", on_delete=models.PROTECT, related_name="order_items")
    position = models.PositiveIntegerField()
    sku = models.CharField(max_length=32)
    product_name = models.CharField(max_length=100)
    spec_name = models.CharField(max_length=50)
    unit_price = models.PositiveIntegerField()
    quantity = models.PositiveIntegerField()
    line_amount = models.BigIntegerField()

    class Meta:
        db_table = "mc_order_item"
        ordering = ["position", "id"]
        constraints = [
            models.UniqueConstraint(fields=["order", "stock_unit"], name="mc_order_item_unique_stock_unit"),
        ]


# trace: DR-012, FR-030, FR-033, FR-042
class ShippingAddress(models.Model):
    """DR-012 配送先 (personal information, CLS-03)."""

    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name="shipping_address")
    recipient_name = models.CharField(max_length=50)
    postal_code = models.CharField(max_length=7)
    prefecture_code = models.CharField(max_length=2)
    address1 = models.CharField(max_length=100)
    address2 = models.CharField(max_length=100, null=True, blank=True)
    phone_number = models.CharField(max_length=11)

    class Meta:
        db_table = "mc_shipping_address"


# trace: DR-013, FR-031, FR-042
class PaymentRecord(models.Model):
    """DR-013 決済記録. At most one approved record per order (DQ-14)."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="payments")
    result = models.CharField(max_length=10, choices=list(codes.PAYMENT_RESULT_LABELS.items()))
    amount = models.BigIntegerField()
    transaction_ref = models.CharField(max_length=21, null=True, blank=True)
    processed_at = models.DateTimeField()

    class Meta:
        db_table = "mc_payment_record"
        ordering = ["processed_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["order"], condition=Q(result=codes.PAYMENT_APPROVED), name="mc_payment_one_approved"
            ),
        ]


# trace: DR-014, NFR-SC-23
class HistoryQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise PermissionError("Order status history is append-only.")


# trace: DR-014, FR-030, FR-031, FR-034, FR-043, FR-044, FR-045, NFR-SC-23
class OrderStatusHistory(models.Model):
    """DR-014 注文状態履歴 (append only, NFR-SC-23)."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="status_history")
    from_status = models.CharField(max_length=10, null=True, blank=True)
    to_status = models.CharField(max_length=10)
    changed_at = models.DateTimeField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="status_changes")
    actor_role = models.CharField(max_length=10, choices=list(codes.ROLE_LABELS.items()))

    objects = HistoryQuerySet.as_manager()

    class Meta:
        db_table = "mc_order_status_history"
        ordering = ["changed_at", "id"]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise PermissionError("Order status history is append-only.")
        super().save(*args, **kwargs)


# trace: DR-010, FR-030
class OrderNumberCounter(models.Model):
    """Internal numbering for order numbers (PO- + 8 digits, increasing in confirmation order, DQ-11).
    A single row is locked during confirmation, so numbers follow the commit order."""

    last_value = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "mc_order_number_counter"
