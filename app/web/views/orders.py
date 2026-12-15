# trace: FR-031, FR-032, FR-033, FR-034, SCR-007, SCR-008, SCR-009
# trace: SCR-010
"""SCR-007 注文完了, SCR-008 支払（模擬決済）, SCR-009 注文履歴一覧,
SCR-010 注文詳細.
"""
from __future__ import annotations

from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from core.errors import BusinessError, PaymentServiceError, ValidationFailed
from orders import services as order_services
from orders.models import OrderStatus
from web.views.base import (
    INPUT_ERROR_SUMMARY,
    first_submission,
    log_rejection,
    page_links,
    range_text,
    screen,
)

DECLINED_MESSAGE = "決済が承認されませんでした。お支払いは完了していません。再度お支払いください。"
PAYMENT_ERROR_MESSAGE = (
    "決済サービスとの通信でエラーが発生しました。お支払いは完了していません。"
    "時間をおいて再度お支払いください。"
)


# trace: FR-033, SCR-007
@require_GET
@screen
def order_complete(request, order_id):
    return render(
        request,
        "web/order_complete.html",
        {"order": order_services.get_my_order(request.user, order_id)},
    )


# trace: FR-031, FR-033
def _not_payable(request, order):
    label = OrderStatus(order["status"]).label
    messages.error(request, f"この注文は支払できません（現在の状態：{label}）。")
    return redirect("web:order-detail", order_id=order["order_id"])


# trace: FR-031, FR-033, SCR-008
@require_http_methods(["GET", "POST"])
@screen
def payment(request, order_id):
    order = order_services.get_my_order(request.user, order_id)
    if request.method == "GET":
        if order["status"] != OrderStatus.CREATED:
            return _not_payable(request, order)
        return render(
            request,
            "web/payment.html",
            {"order": order, "instruction": "approve", "error_message": None},
        )
    if not first_submission(request):
        return redirect("web:order-detail", order_id=order["order_id"])
    instruction = request.POST.get("instruction")
    context = {
        "order": order,
        "instruction": instruction or "approve",
        "error_message": None,
        "instruction_error": None,
    }
    try:
        order_services.pay_order(request.user, order_id, {"instruction": instruction})
    except ValidationFailed as error:
        log_rejection(error)
        context["instruction_error"] = "模擬決済の結果を選択してください。"
        return render(request, "web/payment.html", context)
    except PaymentServiceError as error:
        log_rejection(error)
        context["error_message"] = PAYMENT_ERROR_MESSAGE
        return render(request, "web/payment.html", context)
    except BusinessError as error:
        log_rejection(error)
        if error.code == order_services.INVALID_ORDER_STATUS:
            return _not_payable(request, order_services.get_my_order(request.user, order_id))
        context["error_message"] = (
            DECLINED_MESSAGE if error.code == order_services.PAYMENT_DECLINED else error.message
        )
        return render(request, "web/payment.html", context)
    messages.success(request, "支払が完了しました。")
    return redirect("web:order-detail", order_id=order["order_id"])


# trace: FR-032, SCR-009
@require_GET
@screen
def order_history(request):
    try:
        result = order_services.list_my_orders(request.user, request.GET)
    except ValidationFailed as error:
        log_rejection(error)
        items = [f"ページ：{item['reason']}" for item in error.details]
        return render(
            request,
            "web/order_history.html",
            {"result": None, "error_summary": INPUT_ERROR_SUMMARY, "error_items": items},
        )
    return render(request, "web/order_history.html", {
        "result": result,
        "range_text": range_text(result, len(result["results"])),
        "pagination": page_links(result, {}),
    })


# trace: FR-033, SCR-010
@require_GET
@screen
def order_detail(request, order_id):
    return render(
        request,
        "web/order_detail.html",
        {"order": order_services.get_my_order(request.user, order_id)},
    )


# trace: FR-034, SCR-010
@require_POST
@screen
def cancel_order(request, order_id):
    if not first_submission(request):
        return redirect("web:order-detail", order_id=order_id)
    before = order_services.get_my_order(request.user, order_id)
    try:
        order_services.cancel_my_order(request.user, order_id)
    except BusinessError as error:
        log_rejection(error)
        if error.code == order_services.INVALID_ORDER_STATUS:
            label = OrderStatus(error.context["current_status"]).label
            messages.error(request, f"この注文はキャンセルできません（現在の状態：{label}）。")
            return redirect("web:order-detail", order_id=before["order_id"])
        raise
    message = "注文をキャンセルしました。"
    if before["status"] == OrderStatus.PAID:
        message += "返金は当社が5営業日以内に行います。"
    messages.success(request, message)
    return redirect("web:order-detail", order_id=before["order_id"])
