# trace: SCR-007, SCR-008, SCR-009, SCR-010, FR-031, FR-032, FR-033, FR-034
"""Screens: SCR-007 注文完了, SCR-008 支払（模擬決済）, SCR-009 注文履歴一覧, SCR-010 注文詳細."""

from urllib.parse import quote

from django.contrib import messages
from django.http import HttpResponseRedirect
from django.shortcuts import render
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from catalog.views import _page_links, _range_text
from core import codes, jsonlog
from core.errors import BusinessError, NotFound, PaymentServiceError, ValidationFailed
from core.screens import screen, screen_path
from orders import presenters, services

PAYMENT_INPUT_ERROR = "模擬決済の結果を選択してください。"


# trace: SCR-007, FR-033
@require_GET
@screen(role=codes.ROLE_BUYER)
def order_complete(request, order_id):
    """SCR-007 注文完了 (reloading does not confirm again)."""
    detail = services.buyer_order_detail(request.user, order_id)
    return render(request, "screens/order_complete.html", {"order": detail})


# trace: SCR-008, FR-031, FR-033
@require_http_methods(["GET", "POST"])
@screen(role=codes.ROLE_BUYER)
def payment(request, order_id):
    """SCR-008 支払（模擬決済）. Only orders in 注文受付 are shown; others go back to SCR-010.

    POST follows the same judgement order as the Web API (CMN-14, CMN-34): login and role (decorator), the mock
    payment instruction (E-031-03), then existence / ownership (E-031-04) and state (E-031-05) inside pay_order.
    """
    if request.method == "GET":
        order = services.buyer_order(request.user, order_id)
        if order.status != codes.ORDER_CREATED:
            label = codes.ORDER_STATUS_LABELS[order.status]
            messages.error(request, f"この注文は支払できません（現在の状態：{label}）。")
            return HttpResponseRedirect(f"/orders/{order.pk}/")
        context = {"order": presenters.buyer_order_detail(order), "selected": codes.INSTRUCTION_APPROVE}
        return render(request, "screens/payment.html", context)

    instruction = request.POST.get("mock_instruction")
    context = {"selected": instruction or ""}
    if instruction not in (codes.INSTRUCTION_APPROVE, codes.INSTRUCTION_DECLINE):
        # E-031-03 (③ input) is notified before ④ existence / ownership; the screen keeps the input.
        jsonlog.app_log("screen_error", "validation", error_code="VALIDATION_ERROR")
        context["field_error"] = PAYMENT_INPUT_ERROR
        context["order"] = _payment_order_view(request, order_id)
        return render(request, "screens/payment.html", context)
    try:
        paid = services.pay_order(request.user, order_id, instruction)  # E-031-04 -> SCR-901 via @screen
    except ValidationFailed as error:
        jsonlog.app_log("screen_error", "validation", error_code=error.code)
        context["field_error"] = PAYMENT_INPUT_ERROR
    except PaymentServiceError as error:
        # E-031-07 / ERR-07: application log (LOG-01) and error log LOG-02 (payment link error), as in the Web API.
        jsonlog.app_log("screen_error", "external", error_code=error.code)
        jsonlog.error_log("payment_service_error")
        context["page_error"] = (
            "決済サービスとの通信でエラーが発生しました。お支払いは完了していません。時間をおいて再度お支払いください。"
        )
    except BusinessError as error:
        jsonlog.app_log("screen_error", "business", error_code=error.code)
        if error.code == "PAYMENT_DECLINED":
            context["page_error"] = "決済が承認されませんでした。お支払いは完了していません。再度お支払いください。"
        else:
            label = codes.ORDER_STATUS_LABELS.get(error.context.get("current_status"), "")
            messages.error(request, f"この注文は支払できません（現在の状態：{label}）。")
            return HttpResponseRedirect(f"/orders/{services.buyer_order(request.user, order_id).pk}/")
    else:
        messages.success(request, "支払が完了しました。")
        return HttpResponseRedirect(f"/orders/{paid.pk}/")
    context["order"] = presenters.buyer_order_detail(services.buyer_order(request.user, order_id))
    return render(request, "screens/payment.html", context)


# trace: SCR-008, FR-031
def _payment_order_view(request, order_id) -> dict:
    """Order shown with an input error. When the order is absent / another buyer's, only the input error is shown
    (no order data is disclosed, PRM-01), because the input error is judged first (CMN-14)."""
    try:
        return presenters.buyer_order_detail(services.buyer_order(request.user, order_id))
    except NotFound:
        return {"order_id": quote(str(order_id), safe="")}


# trace: SCR-009, FR-032
@require_GET
@screen(role=codes.ROLE_BUYER)
def order_history(request):
    """SCR-009 注文履歴一覧."""
    try:
        result = services.list_buyer_orders(request.user, request.GET.get("page"))
    except ValidationFailed as error:
        jsonlog.app_log("screen_error", "validation", error_code=error.code)
        return render(
            request,
            "screens/order_history.html",
            {"search_error": "検索条件に誤りがあります。条件を指定し直してください。", "page_reason": error.details},
        )
    return render(
        request,
        "screens/order_history.html",
        {
            "result": result,
            "pager": _page_links(result, request),
            "range_text": _range_text(result, len(result["results"])),
        },
    )


# trace: SCR-010, FR-033
@require_GET
@screen(role=codes.ROLE_BUYER)
def order_detail(request, order_id):
    """SCR-010 注文詳細 (payment records are never shown to buyers)."""
    detail = services.buyer_order_detail(request.user, order_id)
    return render(request, "screens/order_detail.html", {"order": detail})


# trace: SCR-010, FR-034
@require_POST
@screen(role=codes.ROLE_BUYER, next_path=screen_path("/orders/{order_id}/"))  # E-034-01: back to SCR-010
def order_cancel(request, order_id):
    """SCR-010-OP02 キャンセルする (FR-034; confirmation is asked on the screen first, MSG-01)."""
    order = services.buyer_order(request.user, order_id)
    was_paid = order.status == codes.ORDER_PAID
    try:
        services.cancel_by_buyer(request.user, order_id)
    except BusinessError as error:
        jsonlog.app_log("screen_error", "business", error_code=error.code)
        label = codes.ORDER_STATUS_LABELS.get(error.context.get("current_status"), "")
        messages.error(request, f"この注文はキャンセルできません（現在の状態：{label}）。")
    else:
        text = "注文をキャンセルしました。"
        if was_paid:
            text += "返金は当社が5営業日以内に行います。"
        messages.success(request, text)
    return HttpResponseRedirect(f"/orders/{order.pk}/")
