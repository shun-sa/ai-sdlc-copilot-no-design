# trace: DR-002, DR-003, DR-004, DR-005, DR-006, DR-007, NFR-PF-07
"""Master data maintained only by the initial data load (FR-060,
CMN-38).

Registration order (CMN-39) is represented by the auto-increment primary
key.
"""
from __future__ import annotations

from django.db import models
from django.db.models import Q


# trace: DR-002
class Supplier(models.Model):
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=100)

    class Meta:
        db_table = "mc_supplier"


# trace: DR-003
class Category(models.Model):
    code = models.CharField(max_length=30, unique=True)
    name = models.CharField(max_length=50)
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="children"
    )
    depth = models.PositiveSmallIntegerField()
    display_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "mc_category"
        constraints = [
            models.UniqueConstraint(fields=["parent", "name"], name="uq_category_parent_name"),
            models.UniqueConstraint(
                fields=["name"], condition=Q(parent__isnull=True), name="uq_category_root_name"
            ),
            models.CheckConstraint(
                condition=Q(depth__gte=1, depth__lte=3), name="ck_category_depth"
            ),
        ]


# trace: DR-004
class Product(models.Model):
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True, default="")
    is_published = models.BooleanField(default=True)
    registered_at = models.DateTimeField()
    categories = models.ManyToManyField(
        Category, through="ProductCategory", related_name="products"
    )

    class Meta:
        db_table = "mc_product"


# trace: DR-005
class ProductCategory(models.Model):
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="category_links")
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="product_links")

    class Meta:
        db_table = "mc_product_category"
        constraints = [
            models.UniqueConstraint(fields=["product", "category"], name="uq_product_category")
        ]


# trace: DR-006, NFR-PF-07
class Sku(models.Model):
    sku = models.CharField(max_length=32, unique=True)
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="skus")
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="skus")
    spec_name = models.CharField(max_length=50)
    price = models.PositiveIntegerField()
    stock_quantity = models.IntegerField()
    updated_at = models.DateTimeField()

    class Meta:
        db_table = "mc_sku"
        constraints = [
            models.CheckConstraint(
                condition=Q(stock_quantity__gte=0), name="ck_sku_stock_non_negative"
            )
        ]


# trace: DR-007
class DiscountType(models.TextChoices):
    """CD-03 割引方式."""

    FIXED = "fixed", "定額"
    PERCENT = "percent", "定率"


# trace: DR-007
class Coupon(models.Model):
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=50)
    discount_type = models.CharField(max_length=10, choices=DiscountType.choices)
    discount_value = models.PositiveIntegerField()
    min_purchase_amount = models.PositiveIntegerField(default=0)
    valid_from = models.DateTimeField()
    valid_to = models.DateTimeField()

    class Meta:
        db_table = "mc_coupon"
