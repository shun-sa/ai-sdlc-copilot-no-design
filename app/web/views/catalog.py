# trace: FR-010, FR-011, FR-012, FR-021, SCR-001, SCR-002, NFR-US-05
"""SCR-001 商品一覧 / SCR-002 商品詳細 (and its 「カートに入れる」)."""
from __future__ import annotations

from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from cart import services as cart_services
from catalog import services as catalog_services
from core.errors import BusinessError, ValidationFailed
from web.views.base import (
    INPUT_ERROR_SUMMARY,
    first_submission,
    log_rejection,
    page_links,
    range_text,
    screen,
)

FIELD_LABELS = {
    "category_id": "商品分類",
    "sort": "並び順",
    "page": "ページ",
    "keyword": "キーワード",
}
SORT_OPTIONS = [
    (catalog_services.SORT_NEWEST, "新着順"),
    (catalog_services.SORT_PRICE_ASC, "価格の安い順"),
    (catalog_services.SORT_PRICE_DESC, "価格の高い順"),
    (catalog_services.SORT_NAME, "商品名順"),
]


# trace: FR-010, SCR-001, NFR-US-05
def _category_nodes(categories: list[dict]) -> list[dict]:
    """SCR-001-V01: the depth-first list of FR-010 as a tree, so that
    the screen shows the parent-child relation as nested lists (JIS X
    8341-3 1.3.1).  The order of the list is kept as it is.
    """
    roots: list[dict] = []
    nodes: dict = {}
    for category in categories:
        node = {**category, "children": []}
        nodes[category["category_id"]] = node
        parent = nodes.get(category["parent_id"])
        (parent["children"] if parent is not None else roots).append(node)
    return roots


# trace: FR-010, FR-011, SCR-001
@require_GET
@screen
def product_list(request):
    params = request.GET
    query = {k: params.get(k, "") for k in ("keyword", "category_id", "sort")}
    context = {
        "categories": _category_nodes(catalog_services.category_tree()),
        "query": query,
        "sort_options": SORT_OPTIONS,
        "keep_search": True,
        "result": None,
        "error_summary": None,
        "error_items": [],
    }
    try:
        result = catalog_services.search_products(params)
    except ValidationFailed as error:
        log_rejection(error)
        fields = {item["field"] for item in error.details}
        if fields == {"keyword"}:
            context["error_summary"] = "キーワードは50文字以内で入力してください。"
        else:
            context["error_summary"] = INPUT_ERROR_SUMMARY
            context["error_items"] = [
                f"{FIELD_LABELS.get(item['field'], item['field'])}：{item['reason']}"
                for item in error.details
            ]
        return render(request, "web/products.html", context)
    context["result"] = result
    context["selected_category_id"] = result["category_id"]
    context["range_text"] = range_text(result, len(result["results"]))
    context["pagination"] = page_links(result, {"keyword": result["keyword"],
                                                "category_id": result["category_id"] or "",
                                                "sort": result["sort"]})
    return render(request, "web/products.html", context)


# trace: FR-012, FR-021, SCR-002
def _detail_context(request, product_id, **extra) -> dict:
    product = catalog_services.product_detail(product_id)
    available = [sku for sku in product["skus"] if sku["in_stock"]]
    context = {
        "product": product,
        "all_out_of_stock": not available,
        "selected_sku_id": str(available[0]["sku_id"]) if available else "",
        "quantity": "1",
        "error_message": None,
        "quantity_error": None,
        "sku_error": None,
    }
    context.update(extra)
    return context


# trace: FR-012, SCR-002
@require_GET
@screen
def product_detail(request, product_id):
    return render(request, "web/product_detail.html", _detail_context(request, product_id))


# trace: FR-021, SCR-002
@require_POST
@screen
def add_to_cart(request, product_id):
    page = reverse("web:product-detail", args=[product_id])
    if not request.user.is_authenticated:
        from web.views.base import login_redirect

        return login_redirect(request, page)
    if not first_submission(request):
        return redirect(page)
    sku_id = request.POST.get("sku_id", "")
    quantity = request.POST.get("quantity", "")
    keep = {"selected_sku_id": sku_id, "quantity": quantity}
    try:
        content = cart_services.add_item(
            request.user, {"sku_id": sku_id or None, "quantity": quantity}
        )
    except ValidationFailed as error:
        log_rejection(error)
        errors = {item["field"] for item in error.details}
        return render(
            request,
            "web/product_detail.html",
            _detail_context(
                request,
                product_id,
                **keep,
                quantity_error="数量は1以上の整数で入力してください。"
                if "quantity" in errors
                else None,
                sku_error="規格を選択してください。" if "sku_id" in errors else None,
            ),
        )
    except BusinessError as error:
        log_rejection(error)
        if error.code == cart_services.QUANTITY_LIMIT_EXCEEDED:
            current = error.context["current_quantity"]
            message = (
                f"同じ規格は1注文につき10個までです（現在のカート内数量：{current}個）。"
            )
        elif error.code == cart_services.INSUFFICIENT_STOCK:
            stock = error.context["items"][0]["stock_quantity"]
            message = f"在庫が不足しています（現在の在庫数量：{stock}個）。"
        else:
            message = error.message
        return render(request, "web/product_detail.html",
                      _detail_context(request, product_id, error_message=message, **keep))
    added = next(
        (item for item in content["items"] if str(item["sku_id"]) == str(sku_id).strip()), None
    )
    if added is not None:
        messages.success(
            request, f"カートに追加しました（{added['spec_name']}、{int(quantity)}個）。"
        )
    return redirect(page)
