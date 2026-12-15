# trace: FR-010, FR-011, FR-012, DR-003, DR-004, DR-005, DR-006, NFR-PF-08, NFR-SC-24
"""Catalog browsing (FR-010 .. FR-012). Visitors, buyers and administrators get the same results.
Supplier information is never returned (MSG-04, NFR-SC-24)."""

from django.db.models import Count, Exists, Min, OuterRef, Q

from cart.pricing import price_including_tax
from catalog.models import Category, Product, ProductCategory, StockUnit
from core import jsonlog
from core.db import codepoint_order
from core.errors import NotFound
from core.pagination import paginate
from core.validation import Errors, in_db_range, is_blank, parse_identifier, parse_int, parse_page, strip_text

PRODUCT_PAGE_SIZE = 20
SORT_NEWEST = "newest"
SORT_PRICE_ASC = "price_asc"
SORT_PRICE_DESC = "price_desc"
SORT_NAME = "name"
SORT_LABELS = {
    SORT_NEWEST: "新着順",
    SORT_PRICE_ASC: "価格の安い順",
    SORT_PRICE_DESC: "価格の高い順",
    SORT_NAME: "商品名順",
}
MSG_PRODUCT_NOT_FOUND = "指定した商品が見つかりません。"


# trace: FR-010, DR-003
def _category_sort_key(category: Category):
    # display order -> name (Unicode code point, CMN-36) -> registration order (CMN-39)
    return (category.display_order, category.name, category.pk)


# trace: FR-010, DR-003, NFR-PF-08
@jsonlog.logged_operation("catalog.list_categories")
def list_categories() -> list[dict]:
    """FR-010: all categories in depth-first tree order."""
    categories = list(Category.objects.all())
    children: dict = {}
    for category in categories:
        children.setdefault(category.parent_id, []).append(category)
    ordered: list[Category] = []

    def visit(parent_id):
        for child in sorted(children.get(parent_id, []), key=_category_sort_key):
            ordered.append(child)
            visit(child.pk)

    visit(None)
    return [
        {
            "category_id": c.pk,
            "code": c.code,
            "name": c.name,
            "parent_id": c.parent_id,
            "depth": c.depth,
            "display_order": c.display_order,
        }
        for c in ordered
    ]


# trace: FR-011, DR-003
def _descendant_ids(category_id: int) -> set[int]:
    pairs = list(Category.objects.values_list("id", "parent_id"))
    result = {category_id}
    changed = True
    while changed:
        changed = False
        for cid, parent in pairs:
            if parent in result and cid not in result:
                result.add(cid)
                changed = True
    return result


# trace: FR-011, FR-012, DR-005
def _categories_of(product_ids: list[int]) -> dict[int, list[dict]]:
    memberships = (
        ProductCategory.objects.filter(product_id__in=product_ids).select_related("category").order_by("id")
    )
    result: dict[int, list[dict]] = {}
    for m in memberships:
        result.setdefault(m.product_id, []).append({"category_id": m.category_id, "name": m.category.name})
    return result


# trace: FR-011
def validate_product_search(category_id_raw, keyword_raw, sort_raw, page_raw) -> dict:
    errors = Errors()
    category_id = None
    if not is_blank(category_id_raw):
        category_id = parse_int(category_id_raw)
        if category_id is None or not in_db_range(category_id) or not Category.objects.filter(pk=category_id).exists():
            errors.add("category_id", "指定した商品分類は存在しません。")
            category_id = None
    keyword = strip_text(keyword_raw)
    if len(keyword) > 50:
        errors.add("keyword", "キーワードは50文字以内で入力してください。")
    sort = strip_text(sort_raw) or SORT_NEWEST
    if sort not in SORT_LABELS:
        errors.add("sort", "並び順は新着順・価格の安い順・価格の高い順・商品名順のいずれかを指定してください。")
    page = parse_page(page_raw, errors)
    errors.raise_if_any()  # E-011-01
    return {"category_id": category_id, "keyword": keyword, "sort": sort, "page": page}


# trace: FR-011, NFR-PF-08
@jsonlog.logged_operation("catalog.search_products")
def search_products(category_id_raw=None, keyword_raw=None, sort_raw=None, page_raw=None) -> dict:
    """FR-011 商品一覧検索: published products that have at least one stock unit, 20 per page."""
    params = validate_product_search(category_id_raw, keyword_raw, sort_raw, page_raw)
    queryset = Product.objects.filter(is_published=True).annotate(
        unit_count=Count("stock_units", distinct=True), min_price=Min("stock_units__price")
    ).filter(unit_count__gte=1)
    if params["category_id"] is not None:
        ids = _descendant_ids(params["category_id"])
        queryset = queryset.filter(
            Exists(ProductCategory.objects.filter(product_id=OuterRef("pk"), category_id__in=ids))
        )
    if params["keyword"]:
        keyword = params["keyword"]
        queryset = queryset.filter(Q(name__icontains=keyword) | Q(description__icontains=keyword))
    sort = params["sort"]
    if sort == SORT_NEWEST:
        queryset = queryset.order_by("-registered_at", "-id")
    elif sort == SORT_PRICE_ASC:
        queryset = queryset.order_by("min_price", "id")
    elif sort == SORT_PRICE_DESC:
        queryset = queryset.order_by("-min_price", "id")
    else:
        queryset = queryset.order_by(codepoint_order("name"), "id")
    products, meta = paginate(queryset, params["page"], PRODUCT_PAGE_SIZE)
    in_stock_ids = set(
        StockUnit.objects.filter(product_id__in=[p.pk for p in products], stock_quantity__gte=1).values_list(
            "product_id", flat=True
        )
    )
    categories = _categories_of([p.pk for p in products])
    results = [
        {
            "product_id": p.pk,
            "product_code": p.code,
            "name": p.name,
            "min_price": p.min_price,
            "min_price_incl_tax": price_including_tax(p.min_price),
            "in_stock": p.pk in in_stock_ids,
            "categories": categories.get(p.pk, []),
        }
        for p in products
    ]
    return {"results": results, **meta}


# trace: FR-012, NFR-SC-24
@jsonlog.logged_operation("catalog.product_detail")
def product_detail(product_id_raw) -> dict:
    """FR-012 商品詳細照会. Absent, unpublished and stock-unit-less products are all 'not found'."""
    product_id = parse_identifier(product_id_raw)
    product = Product.objects.filter(pk=product_id).first() if product_id is not None else None
    if product is None or not product.is_published:
        raise NotFound(MSG_PRODUCT_NOT_FOUND)
    units = list(StockUnit.objects.filter(product=product).order_by(codepoint_order("sku"), "id"))
    if not units:
        raise NotFound(MSG_PRODUCT_NOT_FOUND)
    return {
        "product_id": product.pk,
        "product_code": product.code,
        "name": product.name,
        "description": product.description,
        "categories": _categories_of([product.pk]).get(product.pk, []),
        "stock_units": [
            {
                "stock_unit_id": u.pk,
                "sku": u.sku,
                "spec_name": u.spec_name,
                "price": u.price,
                "price_incl_tax": price_including_tax(u.price),
                "stock_quantity": u.stock_quantity,
                "in_stock": u.stock_quantity >= 1,
            }
            for u in units
        ],
    }
