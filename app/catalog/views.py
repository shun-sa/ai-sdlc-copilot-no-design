# trace: SCR-001, SCR-002, FR-010, FR-011, FR-012, FR-021
"""Screens: SCR-001 商品一覧, SCR-002 商品詳細 and the 「カートに入れる」 operation (FR-021)."""

from django.contrib import messages
from django.http import HttpResponseRedirect
from django.shortcuts import render
from django.views.decorators.http import require_GET, require_POST

from cart import services as cart_services
from catalog import services
from core import codes, jsonlog
from core.errors import BusinessError, ValidationFailed
from core.screens import error_page, field_errors, login_redirect, screen

FIELD_LABELS = {"category_id": "商品分類", "sort": "並び順", "page": "ページ", "keyword": "キーワード"}


# trace: SCR-001, FR-010, FR-011
def _page_links(meta: dict, request=None) -> dict:
    """UI-13: previous / next, pages within 2 of the current page, first / last; search conditions are kept."""
    page, total = meta["page"], meta["total_pages"]
    base = ""
    if request is not None:
        params = request.GET.copy()
        params.pop("page", None)
        encoded = params.urlencode()
        base = f"&{encoded}" if encoded else ""
    return {
        "page": page,
        "total_pages": total,
        "pages": list(range(max(1, page - 2), min(total, page + 2) + 1)),
        "has_prev": page > 1,
        "has_next": page < total,
        "prev": min(page - 1, total) if total else 1,
        "next": page + 1,
        "first": 1,
        "last": total,
        "show": total >= 2,
        "base": base,
    }


# trace: SCR-001, FR-010, FR-011
def _range_text(meta: dict, shown: int) -> str:
    if not shown:
        return ""
    start = (meta["page"] - 1) * meta["page_size"] + 1
    return f"全{meta['total_count']}件（{start}〜{start + shown - 1}件目を表示）"


# trace: SCR-001, FR-010, FR-011
@require_GET
@screen()
def product_list(request):
    """SCR-001 商品一覧 (top screen for visitors and buyers)."""
    query = {
        "category": request.GET.get("category", ""),
        "keyword": request.GET.get("keyword", ""),
        "sort": request.GET.get("sort", "") or services.SORT_NEWEST,
        "page": request.GET.get("page", ""),
    }
    context = {
        "categories": services.list_categories(),
        "query": query,
        "sort_options": list(services.SORT_LABELS.items()),
        "result": None,
        "errors": {},
    }
    try:
        result = services.search_products(query["category"], query["keyword"], query["sort"], query["page"])
    except ValidationFailed as error:
        jsonlog.app_log("screen_error", "validation", error_code=error.code)
        errors = field_errors(error)
        if set(errors) == {"keyword"}:
            context["keyword_error"] = "キーワードは50文字以内で入力してください。"
        else:
            context["search_error"] = "検索条件に誤りがあります。条件を指定し直してください。"
            context["error_items"] = [
                (FIELD_LABELS.get(name, name), reasons) for name, reasons in errors.items() if name != "keyword"
            ]
            if "keyword" in errors:
                context["keyword_error"] = "キーワードは50文字以内で入力してください。"
    else:
        context["result"] = result
        context["range_text"] = _range_text(result, len(result["results"]))
        context["pager"] = _page_links(result, request)
        selected = next((c for c in context["categories"] if str(c["category_id"]) == str(query["category"])), None)
        context["selected_category"] = selected
    return render(request, "screens/product_list.html", context)


# trace: SCR-002, FR-012
def _detail_context(request, product_id, form=None):
    detail = services.product_detail(product_id)
    units = detail["stock_units"]
    available = [u for u in units if u["in_stock"]]
    default_unit = str(available[0]["stock_unit_id"]) if available else ""
    return {
        "product": detail,
        "all_out_of_stock": not available,
        "form": form or {"stock_unit_id": default_unit, "quantity": "1"},
        "can_add": not (request.user.is_authenticated and request.user.role == codes.ROLE_ADMIN),
    }


# trace: SCR-002, FR-012
@require_GET
@screen()
def product_detail(request, product_id):
    """SCR-002 商品詳細. Administrators see no cart operation (FR-012 6.7.5)."""
    return render(request, "screens/product_detail.html", _detail_context(request, product_id))


# trace: SCR-002, FR-021
@require_POST
@screen()
def add_to_cart(request, product_id):
    """SCR-002-OP01 カートに入れる (FR-021). Visitors go to SCR-004 and come back to this product (UI-17)."""
    if not request.user.is_authenticated:
        return login_redirect(request, f"/products/{product_id}/")
    if request.user.role != codes.ROLE_BUYER:
        return error_page(request, "forbidden")
    form = {"stock_unit_id": request.POST.get("stock_unit_id", ""), "quantity": request.POST.get("quantity", "")}
    try:
        cart_services.add_item(request.user, form["stock_unit_id"], form["quantity"])
    except ValidationFailed as error:
        jsonlog.app_log("screen_error", "validation", error_code=error.code)
        context = _detail_context(request, product_id, form)
        context["quantity_error"] = "数量は1以上の整数で入力してください。"
        if "stock_unit_id" in field_errors(error):
            context["unit_error"] = "規格を選択してください。"
        return render(request, "screens/product_detail.html", context)
    except BusinessError as error:
        jsonlog.app_log("screen_error", "business", error_code=error.code)
        context = _detail_context(request, product_id, form)
        if error.code == "QUANTITY_LIMIT_EXCEEDED":
            current = error.context.get("current_quantity", 0)
            context["page_error"] = f"同じ規格は1注文につき10個までです（現在のカート内数量：{current}個）。"
        else:
            stock = error.context.get("items", [{}])[0].get("stock_quantity", 0)
            context["page_error"] = f"在庫が不足しています（現在の在庫数量：{stock}個）。"
        return render(request, "screens/product_detail.html", context)
    detail = services.product_detail(product_id)
    unit = next((u for u in detail["stock_units"] if str(u["stock_unit_id"]) == str(form["stock_unit_id"])), None)
    spec = unit["spec_name"] if unit else ""
    messages.success(request, f"カートに追加しました（{spec}、{int(str(form['quantity']).strip())}個）。")
    return HttpResponseRedirect(f"/products/{product_id}/")
