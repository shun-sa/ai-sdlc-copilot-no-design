# trace: FR-010, FR-011, FR-012, FR-040, NFR-PF-08, NFR-SC-03, NFR-SC-04
"""Catalogue queries.

FR-010 商品分類一覧照会 / FR-011 商品一覧検索 / FR-012 商品詳細照会 /
FR-040 在庫単位一覧照会（管理者）.
Visitors and buyers only see published products; the administrator stock list
also contains SKUs of unpublished products (REF-07, REF-11).
"""

from dataclasses import dataclass
from typing import Any

from django.db.models import Exists, Min, OuterRef, Q

from core import constants
from core.errors import AppError
from core.models import Category, Product, ProductCategory, Sku, Supplier, User
from core.pricing import tax_included_price
from core.services.authorization import ensure_admin
from core.services.common import Page, codepoint, paginate, parse_int, parse_page, trim


# trace: FR-010
@dataclass(frozen=True)
class CategoryNode:
    """One row of FR-010 (tree order, depth 1..3)."""

    category: Category
    depth: int


# trace: FR-011, FR-012
@dataclass(frozen=True)
class ProductSummary:
    """One row of FR-011 (prices are derived from the SKUs, BR-17)."""

    product: Product
    min_price: int
    min_price_incl_tax: int
    in_stock: bool
    categories: list[Category]


# trace: FR-012
@dataclass(frozen=True)
class SkuView:
    """One SKU shown on the product detail screen (FR-012)."""

    sku: Sku
    price_incl_tax: int
    in_stock: bool


# trace: FR-012
@dataclass(frozen=True)
class ProductDetail:
    """FR-012 商品詳細照会 result."""

    product: Product
    categories: list[Category]
    skus: list[SkuView]


# trace: FR-010
def list_categories() -> list[CategoryNode]:
    """FR-010: every category in depth-first order (sort order, name, id)."""
    categories = list(Category.objects.all())
    by_parent: dict[int | None, list[Category]] = {}
    for category in categories:
        by_parent.setdefault(category.parent_id, []).append(category)
    for siblings in by_parent.values():
        siblings.sort(key=lambda item: (item.sort_order, item.category_name, item.id))

    ordered: list[CategoryNode] = []

    def walk(parent_id: int | None, depth: int) -> None:
        for category in by_parent.get(parent_id, []):
            ordered.append(CategoryNode(category=category, depth=depth))
            walk(category.id, depth + 1)

    walk(None, 1)
    return ordered


# trace: FR-011
def descendant_category_ids(category_id: int) -> list[int]:
    """The category itself plus every category below it (max three levels)."""
    ids = [category_id]
    frontier = [category_id]
    while frontier:
        children = list(
            Category.objects.filter(parent_id__in=frontier).values_list("id", flat=True)
        )
        if not children:
            break
        ids.extend(children)
        frontier = children
    return ids


# trace: FR-011
def visible_products():
    """Published products that own at least one SKU (REF-07)."""
    has_sku = Exists(Sku.objects.filter(product=OuterRef("pk")))
    return Product.objects.filter(is_published=True).filter(has_sku)


# trace: FR-011, NFR-SC-04, NFR-PF-08
def search_products(
    *,
    category_id: Any = None,
    keyword: Any = None,
    sort: Any = None,
    page: Any = None,
) -> Page:
    """FR-011 商品一覧検索 (20 rows per page)."""
    details: list[dict[str, str]] = []

    category: Category | None = None
    if category_id not in (None, ""):
        parsed = parse_int(category_id)
        category = Category.objects.filter(id=parsed).first() if parsed is not None else None
        if category is None:
            details.append(AppError.field("category_id", "登録済みの商品分類を指定してください。"))

    keyword_text = trim(keyword)
    if len(keyword_text) > 50:
        details.append(AppError.field("keyword", "キーワードは50文字以下で入力してください。"))

    sort_value = trim(sort) or constants.ProductSort.NEWEST
    if sort_value not in constants.ProductSort.values:
        details.append(AppError.field("sort", "並び順の指定が正しくありません。"))

    page_number = parse_page(page)
    if page_number is None:
        details.append(AppError.field("page", "ページ番号は1以上の整数で指定してください。"))

    if details:
        raise AppError.validation(details)

    in_stock = Exists(Sku.objects.filter(product=OuterRef("pk"), stock_quantity__gte=1))
    queryset = visible_products().annotate(min_price=Min("skus__price"), in_stock=in_stock)

    if category is not None:
        product_ids = ProductCategory.objects.filter(
            category_id__in=descendant_category_ids(category.id)
        ).values_list("product_id", flat=True)
        queryset = queryset.filter(id__in=product_ids)

    if keyword_text:
        queryset = queryset.filter(
            Q(product_name__icontains=keyword_text) | Q(description__icontains=keyword_text)
        )

    if sort_value == constants.ProductSort.PRICE_ASC:
        queryset = queryset.order_by("min_price", "id")
    elif sort_value == constants.ProductSort.PRICE_DESC:
        queryset = queryset.order_by("-min_price", "id")
    elif sort_value == constants.ProductSort.NAME:
        queryset = queryset.order_by(codepoint("product_name"), "id")
    else:
        queryset = queryset.order_by("-registered_at", "-id")

    queryset = queryset.prefetch_related("category_links__category")
    result = paginate(queryset, page_number, constants.PAGE_SIZE_DEFAULT)

    summaries = [
        ProductSummary(
            product=product,
            min_price=product.min_price or 0,
            min_price_incl_tax=tax_included_price(product.min_price or 0),
            in_stock=bool(product.in_stock),
            categories=[link.category for link in product.category_links.all()],
        )
        for product in result.results
    ]
    return Page(
        results=summaries,
        page=result.page,
        page_size=result.page_size,
        total_count=result.total_count,
        total_pages=result.total_pages,
    )


# trace: FR-012
def get_product_detail(product_id: Any) -> ProductDetail:
    """FR-012 商品詳細照会 (not found, unpublished and "no SKU" are not told apart)."""
    parsed = parse_int(product_id)
    product = None
    if parsed is not None:
        product = (
            visible_products()
            .filter(id=parsed)
            .prefetch_related("category_links__category")
            .first()
        )
    if product is None:
        raise AppError.not_found("指定した商品が見つかりません。")

    skus = list(product.skus.all().order_by(codepoint("sku")))
    return ProductDetail(
        product=product,
        categories=[link.category for link in product.category_links.all()],
        skus=[
            SkuView(
                sku=sku,
                price_incl_tax=tax_included_price(sku.price),
                in_stock=sku.stock_quantity >= 1,
            )
            for sku in skus
        ],
    )


# trace: FR-040
def parse_flag(value: Any) -> bool | None:
    """Parse an optional on/off search condition (FR-040 低在庫のみ)."""
    if value is None or value == "":
        return False
    if isinstance(value, bool):
        return value
    text = trim(value).lower()
    if text in {"true", "1", "yes", "on", "指定する"}:
        return True
    if text in {"false", "0", "no", "off", "指定しない"}:
        return False
    return None


# trace: FR-040, NFR-PF-08, NFR-SC-03
def search_skus(
    user: User | None,
    *,
    sku: Any = None,
    product_name: Any = None,
    supplier_id: Any = None,
    low_stock_only: Any = None,
    page: Any = None,
) -> Page:
    """FR-040 在庫単位一覧照会 (50 rows per page, unpublished products included).

    The administrator check is made here, like the order administration
    services, so that no caller can reach 社外秘 data (仕入先・非公開商品) by
    forgetting it (NFR-SC-03, REF-04/REF-11).
    """
    ensure_admin(user)
    details: list[dict[str, str]] = []

    sku_text = trim(sku)
    if len(sku_text) > 32:
        details.append(AppError.field("sku", "SKUは32文字以下で入力してください。"))

    product_name_text = trim(product_name)
    if len(product_name_text) > 100:
        details.append(AppError.field("product_name", "商品名は100文字以下で入力してください。"))

    supplier: Supplier | None = None
    if supplier_id not in (None, ""):
        parsed = parse_int(supplier_id)
        supplier = Supplier.objects.filter(id=parsed).first() if parsed is not None else None
        if supplier is None:
            details.append(AppError.field("supplier_id", "登録済みの仕入先を指定してください。"))

    low_stock = parse_flag(low_stock_only)
    if low_stock is None:
        details.append(AppError.field("low_stock_only", "低在庫のみの指定が正しくありません。"))

    page_number = parse_page(page)
    if page_number is None:
        details.append(AppError.field("page", "ページ番号は1以上の整数で指定してください。"))

    if details:
        raise AppError.validation(details)

    queryset = Sku.objects.select_related("product", "supplier")
    if sku_text:
        queryset = queryset.filter(sku__istartswith=sku_text)
    if product_name_text:
        queryset = queryset.filter(product__product_name__icontains=product_name_text)
    if supplier is not None:
        queryset = queryset.filter(supplier=supplier)
    if low_stock:
        queryset = queryset.filter(stock_quantity__lte=constants.LOW_STOCK_THRESHOLD)

    queryset = queryset.order_by(codepoint("sku"))
    return paginate(queryset, page_number, constants.PAGE_SIZE_SKU)


# trace: FR-040, NFR-SC-03
def list_suppliers(user: User | None) -> list[Supplier]:
    """Suppliers offered as a search condition on SCR-101 (administrator only)."""
    ensure_admin(user)
    return list(Supplier.objects.all().order_by(codepoint("supplier_code")))
