# trace: FR-010, FR-011, FR-012, FR-040, DR-003, DR-004, DR-006
"""Catalog queries: category tree (FR-010), product search (FR-011),
product detail (FR-012) and the administrator SKU list (FR-040). Names
and codes are ordered by Unicode code point (CMN-36).
"""
from __future__ import annotations

from django.db import connection
from django.db.models import Exists, F, Min, OuterRef, Q
from django.db.models.functions import Collate

from accounts.access import require_admin
from catalog.models import Category, Product, ProductCategory, Sku, Supplier
from core.errors import FieldErrors, NotFound
from core.money import incl_tax
from core.pagination import paginate, parse_page
from core.text import parse_id, strip_ws

PRODUCT_PAGE_SIZE = 20
SKU_PAGE_SIZE = 50
KEYWORD_MAX = 50
SKU_FILTER_MAX = 32
PRODUCT_NAME_FILTER_MAX = 100
LOW_STOCK_THRESHOLD = 5
SORT_NEWEST = "newest"
SORT_PRICE_ASC = "price_asc"
SORT_PRICE_DESC = "price_desc"
SORT_NAME = "name"
SORT_CHOICES = (SORT_NEWEST, SORT_PRICE_ASC, SORT_PRICE_DESC, SORT_NAME)
PRODUCT_NOT_FOUND = "PRODUCT_NOT_FOUND"


# trace: FR-011, FR-040
def _codepoint(field: str):
    """Code point ordering: PostgreSQL "C" collation; SQLite already
    compares by code point.
    """
    if connection.vendor == "postgresql":
        return Collate(F(field), "C")
    return F(field)


# trace: FR-011, FR-040
def _optional_text(raw, field: str, max_length: int, label: str, errors: FieldErrors) -> str:
    if raw is None:
        return ""
    if not isinstance(raw, str):
        errors.add(field, f"{label}は文字列で指定してください。")
        return ""
    value = strip_ws(raw)
    if len(value) > max_length:
        errors.add(field, f"{label}は{max_length}文字以内で入力してください。")
    return value


# trace: FR-010
def category_tree() -> list[dict]:
    """FR-010: depth-first order; siblings by display order -> name ->
    registration order.
    """
    categories = list(Category.objects.all())
    children: dict[int | None, list[Category]] = {}
    for category in categories:
        children.setdefault(category.parent_id, []).append(category)
    for siblings in children.values():
        siblings.sort(key=lambda c: (c.display_order, c.name, c.pk))
    ordered: list[dict] = []

    def walk(parent_id):
        for category in children.get(parent_id, []):
            ordered.append({
                "category_id": category.pk,
                "code": category.code,
                "name": category.name,
                "parent_id": category.parent_id,
                "depth": category.depth,
                "display_order": category.display_order,
            })
            walk(category.pk)

    walk(None)
    return ordered


# trace: FR-011
def descendant_ids(category_id: int) -> set[int]:
    parents = dict(Category.objects.values_list("pk", "parent_id"))
    result = {category_id}
    changed = True
    while changed:
        changed = False
        for pk, parent_id in parents.items():
            if parent_id in result and pk not in result:
                result.add(pk)
                changed = True
    return result


# trace: FR-011, FR-012
def _categories_by_product(product_ids: list[int]) -> dict[int, list[dict]]:
    links = (ProductCategory.objects.filter(product_id__in=product_ids)
             .select_related("category").order_by("pk"))
    result: dict[int, list[dict]] = {pid: [] for pid in product_ids}
    for link in links:
        result[link.product_id].append(
            {"category_id": link.category_id, "name": link.category.name}
        )
    return result


# trace: FR-011
def search_products(params) -> dict:
    """FR-011: published products having at least one SKU, filtered by
    category subtree and keyword.
    """
    errors = FieldErrors()
    category_id = None
    raw_category = params.get("category_id")
    if raw_category is not None and not (
        isinstance(raw_category, str) and strip_ws(raw_category) == ""
    ):
        category_id = parse_id(raw_category)
        if category_id is None or not Category.objects.filter(pk=category_id).exists():
            errors.add("category_id", "登録されている商品分類を指定してください。")
            category_id = None
    keyword = _optional_text(params.get("keyword"), "keyword", KEYWORD_MAX, "キーワード", errors)
    raw_sort = params.get("sort")
    sort = strip_ws(raw_sort) if isinstance(raw_sort, str) else raw_sort
    if sort is None or sort == "":
        sort = SORT_NEWEST
    if sort not in SORT_CHOICES:
        errors.add(
            "sort",
            "並び順は新着順・価格の安い順・価格の高い順・商品名順のいずれかを指定してください。",
        )
    page = parse_page(params.get("page"), errors)
    errors.raise_if_any()

    queryset = (
        Product.objects.filter(is_published=True)
        .annotate(min_price=Min("skus__price"))
        .filter(min_price__isnull=False)
        .annotate(
            in_stock=Exists(Sku.objects.filter(product=OuterRef("pk"), stock_quantity__gte=1))
        )
    )
    if category_id is not None:
        member_ids = ProductCategory.objects.filter(
            category_id__in=descendant_ids(category_id)
        ).values("product_id")
        queryset = queryset.filter(pk__in=member_ids)
    if keyword:
        queryset = queryset.filter(Q(name__icontains=keyword) | Q(description__icontains=keyword))
    if sort == SORT_NEWEST:
        queryset = queryset.order_by("-registered_at", "-pk")
    elif sort == SORT_PRICE_ASC:
        queryset = queryset.order_by("min_price", "pk")
    elif sort == SORT_PRICE_DESC:
        queryset = queryset.order_by("-min_price", "pk")
    else:
        queryset = queryset.order_by(_codepoint("name").asc(), "pk")

    products, meta = paginate(queryset, page, PRODUCT_PAGE_SIZE)
    categories = _categories_by_product([p.pk for p in products])
    results = [{
        "product_id": p.pk,
        "product_code": p.code,
        "name": p.name,
        "min_price": p.min_price,
        "min_price_incl_tax": incl_tax(p.min_price),
        "in_stock": bool(p.in_stock),
        "categories": categories.get(p.pk, []),
    } for p in products]
    return {
        "results": results,
        **meta,
        "category_id": category_id,
        "keyword": keyword,
        "sort": sort,
    }


# trace: FR-012
def product_detail(raw_product_id) -> dict:
    """FR-012: not found when missing, unpublished or without SKUs
    (indistinguishable to the caller).
    """
    not_found = NotFound("指定した商品が見つかりません。", code=PRODUCT_NOT_FOUND)
    product_id = parse_id(raw_product_id)
    if product_id is None:
        raise not_found
    product = Product.objects.filter(pk=product_id, is_published=True).first()
    if product is None:
        raise not_found
    skus = sorted(Sku.objects.filter(product=product), key=lambda s: s.sku)
    if not skus:
        raise not_found
    return {
        "product_id": product.pk,
        "product_code": product.code,
        "name": product.name,
        "description": product.description,
        "categories": _categories_by_product([product.pk])[product.pk],
        "skus": [{
            "sku_id": s.pk,
            "sku": s.sku,
            "spec_name": s.spec_name,
            "price": s.price,
            "price_incl_tax": incl_tax(s.price),
            "stock_quantity": s.stock_quantity,
            "in_stock": s.stock_quantity >= 1,
        } for s in skus],
    }


# trace: FR-040
def supplier_choices() -> list[dict]:
    return [{"supplier_id": s.pk, "code": s.code, "name": s.name}
            for s in Supplier.objects.order_by(_codepoint("code").asc(), "pk")]


# trace: FR-040
def parse_low_stock_only(raw, errors: FieldErrors) -> bool:
    if raw is None:
        return False
    if isinstance(raw, bool):
        return raw
    value = strip_ws(raw).lower() if isinstance(raw, str) else None
    if value in ("", "false"):
        return False
    if value == "true":
        return True
    errors.add(
        "low_stock_only",
        "低在庫のみは true（指定する）または false（指定しない）で指定してください。",
    )
    return False


# trace: FR-040
def admin_sku_list(user, params) -> dict:
    """FR-040: every SKU (including unpublished products) ordered by
    SKU, 50 per page.
    """
    require_admin(user)
    errors = FieldErrors()
    sku_prefix = _optional_text(params.get("sku"), "sku", SKU_FILTER_MAX, "SKU", errors)
    product_name = _optional_text(
        params.get("product_name"), "product_name", PRODUCT_NAME_FILTER_MAX, "商品名", errors
    )
    supplier_id = None
    raw_supplier = params.get("supplier_id")
    if raw_supplier is not None and not (
        isinstance(raw_supplier, str) and strip_ws(raw_supplier) == ""
    ):
        supplier_id = parse_id(raw_supplier)
        if supplier_id is None or not Supplier.objects.filter(pk=supplier_id).exists():
            errors.add("supplier_id", "登録されている仕入先を指定してください。")
            supplier_id = None
    low_stock_only = parse_low_stock_only(params.get("low_stock_only"), errors)
    page = parse_page(params.get("page"), errors)
    errors.raise_if_any()

    queryset = Sku.objects.select_related("product", "supplier")
    if sku_prefix:
        queryset = queryset.filter(sku__istartswith=sku_prefix)
    if product_name:
        queryset = queryset.filter(product__name__icontains=product_name)
    if supplier_id is not None:
        queryset = queryset.filter(supplier_id=supplier_id)
    if low_stock_only:
        queryset = queryset.filter(stock_quantity__lte=LOW_STOCK_THRESHOLD)
    queryset = queryset.order_by(_codepoint("sku").asc(), "pk")

    skus, meta = paginate(queryset, page, SKU_PAGE_SIZE)
    results = [{
        "sku_id": s.pk,
        "sku": s.sku,
        "product_id": s.product_id,
        "product_code": s.product.code,
        "product_name": s.product.name,
        "spec_name": s.spec_name,
        "is_published": s.product.is_published,
        "supplier_name": s.supplier.name,
        "price": s.price,
        "stock_quantity": s.stock_quantity,
        "low_stock": s.stock_quantity <= LOW_STOCK_THRESHOLD,
    } for s in skus]
    return {
        "results": results,
        **meta,
        "filters": {
            "sku": sku_prefix,
            "product_name": product_name,
            "supplier_id": supplier_id,
            "low_stock_only": low_stock_only,
        },
    }
