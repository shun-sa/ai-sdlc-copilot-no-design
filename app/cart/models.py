# trace: DR-008, DR-009
"""Cart (DR-008) and cart items (DR-009). At most one active cart per
buyer (DQ-09).
"""
from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import Q

from catalog.models import Coupon, Sku


# trace: DR-008
class CartStatus(models.TextChoices):
    """CD-04 カート状態."""

    ACTIVE = "active", "利用中"
    ORDERED = "ordered", "注文済"


# trace: DR-008
class Cart(models.Model):
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="carts"
    )
    coupon = models.ForeignKey(
        Coupon, null=True, blank=True, on_delete=models.PROTECT, related_name="carts"
    )
    status = models.CharField(max_length=10, choices=CartStatus.choices, default=CartStatus.ACTIVE)
    created_at = models.DateTimeField()
    updated_at = models.DateTimeField()
    ordered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mc_cart"
        constraints = [
            models.UniqueConstraint(
                fields=["buyer"], condition=Q(status="active"), name="uq_cart_active_per_buyer"
            ),
        ]


# trace: DR-009
class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    sku = models.ForeignKey(Sku, on_delete=models.PROTECT, related_name="cart_items")
    quantity = models.PositiveSmallIntegerField()
    added_at = models.DateTimeField()

    class Meta:
        db_table = "mc_cart_item"
        constraints = [models.UniqueConstraint(fields=["cart", "sku"], name="uq_cart_item_sku")]
