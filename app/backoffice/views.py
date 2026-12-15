# trace: SCR-101, SCR-102, SCR-103, FR-040, FR-041, FR-042, FR-043, FR-044, FR-045
"""Administrator screens: SCR-101 在庫単位一覧（管理）, SCR-102 注文一覧（管理）, SCR-103 注文詳細（管理）."""

from django.contrib import messages
from django.http import HttpResponseRedirect
from django.shortcuts import render
from django.views.decorators.http import require_GET, require_POST

from backoffice import services
from catalog.views import _page_links, _range_text
from core import codes, jsonlog
from core.errors import BusinessError, ValidationFailed
from core.screens import field_errors, screen, screen_path
from orders import services as order_services

# UI-16 / CMN-10 / E-043-01..E-045-01: a login required by an order operation returns to SCR-103 (GET).
ADMIN_ORDER_SCREEN = screen_path("/backoffice/orders/{order_id}/")
ORDER_SEARCH_SESSION_KEY = "mc_admin_order_search"
STOCK_FIELD_LABELS = {"supplier_id": "仕入先", "page": "ページ", "low_stock_only": "低在庫のみ", "sku": "SKU",
                      "product_name": "商品名"}


# trace: SCR-101, FR-040
@require_GET
@screen(role=codes.ROLE_ADMIN)
def stock_units(request):
    """SCR-101 在庫単位一覧（管理）."""
    query = {
        "sku": request.GET.get("sku", ""),
        "product_name": request.GET.get("product_name", ""),
        "supplier_id": request.GET.get("supplier_id", ""),
        "low_stock_only": request.GET.get("low_stock_only", ""),
        "page": request.GET.get("page", ""),
    }
    context = {"query": query, "suppliers": services.supplier_choices(), "errors": {}}
    try:
        result = services.list_stock_units(
            query["sku"], query["product_name"], query["supplier_id"], query["low_stock_only"], query["page"]
        )
    except ValidationFailed as error:
        jsonlog.app_log("screen_error", "validation", error_code=error.code)
        errors = field_errors(error)
        context["errors"] = errors
        if {"supplier_id", "page"} & set(errors):
            context["search_error"] = "検索条件に誤りがあります。条件を指定し直してください。"
        context["error_items"] = [(STOCK_FIELD_LABELS.get(k, k), v) for k, v in errors.items()]
    else:
        context["result"] = result
        context["pager"] = _page_links(result, request)
        context["range_text"] = _range_text(result, len(result["results"]))
    return render(request, "screens/admin_stock_units.html", context)


# trace: SCR-102, FR-041
@require_GET
@screen(role=codes.ROLE_ADMIN)
def order_list(request):
    """SCR-102 注文一覧（管理） (top screen for administrators)."""
    if request.GET.get("back") == "1":
        saved = request.session.get(ORDER_SEARCH_SESSION_KEY)
        if saved:
            return HttpResponseRedirect(f"/backoffice/orders/?{saved}")
    query = {
        "order_number": request.GET.get("order_number", ""),
        "status": request.GET.getlist("status"),
        "ordered_from": request.GET.get("ordered_from", ""),
        "ordered_to": request.GET.get("ordered_to", ""),
        "buyer_email": request.GET.get("buyer_email", ""),
        "page": request.GET.get("page", ""),
    }
    context = {"query": query, "statuses": list(codes.ORDER_STATUS_LABELS.items()), "errors": {}}
    try:
        result = services.search_orders(
            query["order_number"],
            query["status"],
            query["ordered_from"],
            query["ordered_to"],
            query["buyer_email"],
            query["page"],
        )
    except ValidationFailed as error:
        jsonlog.app_log("screen_error", "validation", error_code=error.code)
        errors = field_errors(error)
        context["errors"] = errors
        if "page" in errors:
            context["search_error"] = "検索条件に誤りがあります。条件を指定し直してください。"
    else:
        request.session[ORDER_SEARCH_SESSION_KEY] = request.GET.urlencode()
        context["result"] = result
        context["pager"] = _page_links(result, request)
        context["range_text"] = _range_text(result, len(result["results"]))
    return render(request, "screens/admin_order_list.html", context)


# trace: SCR-103, FR-042
def _detail(request, order_id, extra=None):
    context = {"order": services.order_detail(order_id), "tracking_input": ""}
    context.update(extra or {})
    return render(request, "screens/admin_order_detail.html", context)


# trace: SCR-103, FR-042
@require_GET
@screen(role=codes.ROLE_ADMIN)
def order_detail(request, order_id):
    """SCR-103 注文詳細（管理）."""
    return _detail(request, order_id)


# trace: SCR-103, FR-043
@require_POST
@screen(role=codes.ROLE_ADMIN, next_path=ADMIN_ORDER_SCREEN)
def order_ship(request, order_id):
    """SCR-103-OP01 出荷登録 (FR-043)."""
    tracking = request.POST.get("tracking_number", "")
    try:
        order = order_services.ship_order(request.user, order_id, tracking)
    except ValidationFailed as error:
        jsonlog.app_log("screen_error", "validation", error_code=error.code)
        return _detail(
            request,
            order_id,
            {
                "tracking_error": "配送伝票番号は英数字とハイフンの30文字以内で入力してください。",
                "tracking_input": tracking,
            },
        )
    except BusinessError as error:
        return _state_error(request, order_id, error, "出荷登録")
    messages.success(request, "出荷登録しました。")
    return HttpResponseRedirect(f"/backoffice/orders/{order.pk}/")


# trace: SCR-103, FR-044
@require_POST
@screen(role=codes.ROLE_ADMIN, next_path=ADMIN_ORDER_SCREEN)
def order_deliver(request, order_id):
    """SCR-103-OP02 配達完了登録 (FR-044)."""
    try:
        order = order_services.deliver_order(request.user, order_id)
    except BusinessError as error:
        return _state_error(request, order_id, error, "配達完了登録")
    messages.success(request, "配達完了を登録しました。")
    return HttpResponseRedirect(f"/backoffice/orders/{order.pk}/")


# trace: SCR-103, FR-045
@require_POST
@screen(role=codes.ROLE_ADMIN, next_path=ADMIN_ORDER_SCREEN)
def order_cancel(request, order_id):
    """SCR-103-OP03 キャンセル (FR-045)."""
    try:
        order = order_services.cancel_by_admin(request.user, order_id)
    except BusinessError as error:
        return _state_error(request, order_id, error, "キャンセル")
    messages.success(request, "注文をキャンセルしました。在庫を戻しました。")
    return HttpResponseRedirect(f"/backoffice/orders/{order.pk}/")


# trace: SCR-103, FR-043, FR-044, FR-045
def _state_error(request, order_id, error: BusinessError, operation: str):
    jsonlog.app_log("screen_error", "business", error_code=error.code)
    label = codes.ORDER_STATUS_LABELS.get(error.context.get("current_status"), "")
    messages.error(request, f"この注文は{operation}できません（現在の状態：{label}）。")
    order = order_services.admin_order(order_id)
    return HttpResponseRedirect(f"/backoffice/orders/{order.pk}/")
