# trace: FR-040, FR-041, FR-042, FR-043, FR-044, FR-045, SCR-101
# trace: SCR-102, SCR-103
"""Administrator screens: SCR-101 在庫単位一覧（管理）, SCR-102 注文一覧
（管理）, SCR-103 注文詳細（管理）.
"""
from __future__ import annotations

from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from accounts.access import require_admin
from catalog import services as catalog_services
from core.errors import BusinessError, ValidationFailed
from orders import services as order_services
from orders.models import OrderStatus
from web.views.base import (
    INPUT_ERROR_SUMMARY,
    field_errors,
    first_submission,
    log_rejection,
    page_links,
    range_text,
    screen,
)

ORDER_QUERY_SESSION_KEY = "mc_admin_orders_query"
SKU_LABELS = {
    "sku": "SKU",
    "product_name": "商品名",
    "supplier_id": "仕入先",
    "low_stock_only": "低在庫のみ",
    "page": "ページ",
}
ORDER_FIELD_MESSAGES = {
    "ordered_from": "日付を正しく入力してください。",
    "ordered_to": "日付を正しく入力してください。",
    "order_number": "注文番号は「PO-」と数字8桁で入力してください。",
}


# trace: FR-040, SCR-101
@require_GET
@screen
def sku_list(request):
    require_admin(request.user)
    params = request.GET
    form = {k: params.get(k, "") for k in ("sku", "product_name", "supplier_id", "low_stock_only")}
    context = {"form": form, "suppliers": catalog_services.supplier_choices(), "result": None,
               "errors": {}, "error_summary": None, "error_items": []}
    try:
        result = catalog_services.admin_sku_list(request.user, params)
    except ValidationFailed as error:
        log_rejection(error)
        context["errors"] = field_errors(error.details)
        if {item["field"] for item in error.details} & {"supplier_id", "page", "low_stock_only"}:
            context["error_summary"] = INPUT_ERROR_SUMMARY
            context["error_items"] = [
                f"{SKU_LABELS.get(item['field'], item['field'])}：{item['reason']}"
                for item in error.details
            ]
        return render(request, "web/admin/skus.html", context)
    context["result"] = result
    context["range_text"] = range_text(result, len(result["results"]))
    context["pagination"] = page_links(result, {k: v for k, v in form.items()})
    return render(request, "web/admin/skus.html", context)


# trace: FR-041, SCR-102
@require_GET
@screen
def order_list(request):
    require_admin(request.user)
    params = request.GET
    statuses = params.getlist("status")
    form = {
        k: params.get(k, "") for k in ("order_number", "ordered_from", "ordered_to", "buyer_email")
    }
    form["status"] = statuses
    context = {"form": form, "status_options": OrderStatus.choices, "result": None, "errors": {},
               "error_summary": None, "error_items": []}
    try:
        result = order_services.admin_search_orders(request.user, params, statuses)
    except ValidationFailed as error:
        log_rejection(error)
        errors: dict[str, list[str]] = {}
        for item in error.details:
            if item["field"] == "page":
                context["error_summary"] = INPUT_ERROR_SUMMARY
                context["error_items"].append(f"ページ：{item['reason']}")
                continue
            if item["field"] == "ordered_from" and item["reason"].startswith("注文日（開始）には"):
                reason = item["reason"]
            else:
                reason = ORDER_FIELD_MESSAGES.get(item["field"], item["reason"])
            errors.setdefault(item["field"], []).append(reason)
        context["errors"] = errors
        return render(request, "web/admin/orders.html", context)
    request.session[ORDER_QUERY_SESSION_KEY] = params.urlencode()
    context["result"] = result
    context["range_text"] = range_text(result, len(result["results"]))
    query = {k: v for k, v in form.items() if k != "status"}
    query["status"] = statuses
    context["pagination"] = page_links(result, query)
    return render(request, "web/admin/orders.html", context)


# trace: FR-042, SCR-103
def _detail_page(request, order_id, **extra):
    query = request.session.get(ORDER_QUERY_SESSION_KEY)
    back = reverse("web:admin-orders") + (f"?{query}" if query else "")
    context = {"order": order_services.admin_get_order(request.user, order_id), "back_url": back,
               "tracking_number": "", "tracking_error": None}
    context.update(extra)
    return render(request, "web/admin/order_detail.html", context)


# trace: FR-042, SCR-103
@require_GET
@screen
def order_detail(request, order_id):
    return _detail_page(request, order_id)


# trace: FR-043, FR-044, FR-045
def _state_error(request, order_id, error: BusinessError, action: str):
    label = OrderStatus(error.context["current_status"]).label
    messages.error(request, f"この注文は{action}できません（現在の状態：{label}）。")
    return redirect("web:admin-order-detail", order_id=order_id)


# trace: FR-043, SCR-103
@require_POST
@screen
def ship(request, order_id):
    require_admin(request.user)
    if not first_submission(request):
        return redirect("web:admin-order-detail", order_id=order_id)
    tracking = request.POST.get("tracking_number", "")
    try:
        order_services.admin_ship(request.user, order_id, {"tracking_number": tracking})
    except ValidationFailed as error:
        log_rejection(error)
        return _detail_page(request, order_id, tracking_number=tracking,
                            tracking_error="配送伝票番号は英数字とハイフンの30文字以内で入力してください。")
    except BusinessError as error:
        log_rejection(error)
        return _state_error(request, order_id, error, "出荷登録")
    messages.success(request, "出荷登録しました。")
    return redirect("web:admin-order-detail", order_id=order_id)


# trace: FR-044, SCR-103
@require_POST
@screen
def deliver(request, order_id):
    require_admin(request.user)
    if not first_submission(request):
        return redirect("web:admin-order-detail", order_id=order_id)
    try:
        order_services.admin_deliver(request.user, order_id)
    except BusinessError as error:
        log_rejection(error)
        return _state_error(request, order_id, error, "配達完了登録")
    messages.success(request, "配達完了を登録しました。")
    return redirect("web:admin-order-detail", order_id=order_id)


# trace: FR-045, SCR-103
@require_POST
@screen
def cancel(request, order_id):
    require_admin(request.user)
    if not first_submission(request):
        return redirect("web:admin-order-detail", order_id=order_id)
    try:
        order_services.admin_cancel(request.user, order_id)
    except BusinessError as error:
        log_rejection(error)
        return _state_error(request, order_id, error, "キャンセル")
    messages.success(request, "注文をキャンセルしました。在庫を戻しました。")
    return redirect("web:admin-order-detail", order_id=order_id)
