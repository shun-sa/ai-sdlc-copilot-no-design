# trace: DR-002, DR-003, DR-004, DR-005, DR-006, FR-010, FR-011, FR-012, FR-040
"""Catalog master data: suppliers, categories, products, category memberships and stock units.

Masters are registered only by the initial data load (FR-060, CMN-38); there is no maintenance screen/API (OOS-02).
"Registration order" (CMN-39) is the ascending primary key.
"""

from django.db import models
from django.db.models import Q


# trace: DR-002, FR-040
class Supplier(models.Model):
    """DR-002 仕入先 (never exposed to visitors / buyers, REF-05)."""

    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=100)

    class Meta:
        db_table = "mc_supplier"
        ordering = ["id"]


# trace: DR-003, FR-010
class Category(models.Model):
    """DR-003 商品分類 (tree of at most 3 levels; name unique among siblings, DQ-04)."""

    code = models.CharField(max_length=30, unique=True)
    name = models.CharField(max_length=50)
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="children")
    depth = models.PositiveSmallIntegerField()
    display_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "mc_category"
        ordering = ["id"]
        # DQ-04 (sibling name uniqueness) is enforced by the initial data load, the only writer of categories.
        constraints = [
            models.CheckConstraint(condition=Q(depth__gte=1) & Q(depth__lte=3), name="mc_category_depth_range"),
        ]


# trace: DR-004, FR-011, FR-012
class Product(models.Model):
    """DR-004 商品."""

    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True, default="")
    is_published = models.BooleanField(default=True)
    registered_at = models.DateTimeField()
    categories = models.ManyToManyField(Category, through="ProductCategory", related_name="products")

    class Meta:
        db_table = "mc_product"
        ordering = ["id"]


# trace: DR-005, FR-011, FR-012
class ProductCategory(models.Model):
    """DR-005 商品分類所属."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="memberships")
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="memberships")

    class Meta:
        db_table = "mc_product_category"
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["product", "category"], name="mc_product_category_unique"),
        ]


# trace: DR-006, FR-012, FR-040
class StockUnit(models.Model):
    """DR-006 在庫単位. The stock quantity never becomes negative (DQ-18)."""

    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="stock_units")
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="stock_units")
    sku = models.CharField(max_length=32, unique=True)
    spec_name = models.CharField(max_length=50)
    price = models.PositiveIntegerField()
    stock_quantity = models.PositiveIntegerField()
    updated_at = models.DateTimeField()

    class Meta:
        db_table = "mc_stock_unit"
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(condition=Q(stock_quantity__gte=0), name="mc_stock_unit_quantity_non_negative"),
            models.CheckConstraint(condition=Q(price__lte=9999999), name="mc_stock_unit_price_range"),
        ]
