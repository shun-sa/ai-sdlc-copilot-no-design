# trace: DR-007, DR-008, DR-009, FR-020, FR-021, FR-024, FR-025
"""Coupons (DR-007), carts (DR-008) and cart items (DR-009)."""

from django.conf import settings
from django.db import models
from django.db.models import Q

from core import codes


# trace: DR-007, FR-024
class Coupon(models.Model):
    """DR-007 クーポン (no usage count limit)."""

    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=50)
    discount_type = models.CharField(max_length=12, choices=list(codes.DISCOUNT_LABELS.items()))
    discount_value = models.PositiveIntegerField()
    min_purchase_amount = models.PositiveIntegerField(default=0)
    valid_from = models.DateTimeField()
    valid_to = models.DateTimeField()

    class Meta:
        db_table = "mc_coupon"
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(condition=Q(valid_from__lte=models.F("valid_to")), name="mc_coupon_period"),
        ]


# trace: DR-008, FR-020, FR-021, FR-025
class Cart(models.Model):
    """DR-008 カート. At most one active cart per buyer (DQ-09)."""

    buyer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="carts")
    coupon = models.ForeignKey(Coupon, null=True, blank=True, on_delete=models.PROTECT, related_name="carts")
    status = models.CharField(max_length=10, choices=list(codes.CART_STATUS_LABELS.items()), default=codes.CART_ACTIVE)
    created_at = models.DateTimeField()
    updated_at = models.DateTimeField()
    ordered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mc_cart"
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["buyer"], condition=Q(status=codes.CART_ACTIVE), name="mc_cart_one_active_per_buyer"
            ),
        ]


# trace: DR-009, FR-021
class CartItem(models.Model):
    """DR-009 カート明細. One row per stock unit in a cart (DQ-10); ordered by the time it was added."""

    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    stock_unit = models.ForeignKey("catalog.StockUnit", on_delete=models.PROTECT, related_name="cart_items")
    quantity = models.PositiveIntegerField()
    added_at = models.DateTimeField()

    class Meta:
        db_table = "mc_cart_item"
        ordering = ["added_at", "id"]
        constraints = [
            models.UniqueConstraint(fields=["cart", "stock_unit"], name="mc_cart_item_unique_stock_unit"),
        ]
