# trace: SCR-005, SCR-006, FR-020, FR-022, FR-023, FR-024, FR-025, FR-026, FR-030
"""Screens: SCR-005 カート and SCR-006 注文手続き（配送先入力・確認）."""

from django.contrib import messages
from django.http import HttpResponseRedirect
from django.shortcuts import render
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from cart import services
from core import codes, jsonlog
from core.errors import BusinessError, ValidationFailed
from core.screens import field_errors, screen, screen_path
from orders import services as order_services

# UI-16 / CMN-10 / E-022-01..E-025-01: a login required by a cart operation returns to SCR-005 (GET).
CART_SCREEN = screen_path("/cart/")

COUPON_REASON_TEXT = {
    codes.COUPON_REASON_NOT_YET_VALID: "有効期間の開始前です",
    codes.COUPON_REASON_EXPIRED: "有効期間が終了しています",
    codes.COUPON_REASON_BELOW_MINIMUM: "小計が最低購入金額に達していません",
    codes.COUPON_REASON_CART_EMPTY: "カートに商品がありません",
}


# trace: SCR-005, FR-020, FR-026
def _cart_context(request, extra=None):
    cart = services.view_cart(request.user)
    for item in cart["items"]:
        item["stock_short"] = item["quantity"] > item["stock_quantity"]
    coupon = cart["coupon"]
    if coupon is not None and not coupon["applicable"]:
        coupon["reason_text"] = COUPON_REASON_TEXT.get(coupon["inapplicable_reason"], "")
    context = {"cart": cart, "errors": {}, "coupon_input": ""}
    context.update(extra or {})
    return context


# trace: SCR-005, FR-020
@require_GET
@screen(role=codes.ROLE_BUYER)
def cart_view(request):
    """SCR-005 カート."""
    return render(request, "screens/cart.html", _cart_context(request))


# trace: SCR-005, FR-022
@require_POST
@screen(role=codes.ROLE_BUYER, next_path=CART_SCREEN)
def change_quantity(request, item_id):
    """SCR-005-OP01 数量を変更 (FR-022)."""
    quantity = request.POST.get("quantity", "")
    try:
        services.change_quantity(request.user, item_id, quantity)
    except ValidationFailed as error:
        jsonlog.app_log("screen_error", "validation", error_code=error.code)
        return _cart_error(request, item_id, quantity, "数量は1以上の整数で入力してください。")
    except BusinessError as error:
        jsonlog.app_log("screen_error", "business", error_code=error.code)
        if error.code == "QUANTITY_LIMIT_EXCEEDED":
            text = f"同じ規格は1注文につき10個までです（現在のカート内数量：{error.context['current_quantity']}個）。"
        else:
            text = f"在庫が不足しています（現在の在庫数量：{error.context['items'][0]['stock_quantity']}個）。"
        return _cart_error(request, item_id, quantity, text)
    messages.success(request, "数量を変更しました。")
    return HttpResponseRedirect("/cart/")


# trace: SCR-005, FR-022
def _cart_error(request, item_id, quantity, text):
    context = _cart_context(request, {"item_error_id": str(item_id), "item_error": text, "item_input": quantity})
    return render(request, "screens/cart.html", context)


# trace: SCR-005, FR-023
@require_POST
@screen(role=codes.ROLE_BUYER, next_path=CART_SCREEN)
def remove_item(request, item_id):
    """SCR-005-OP02 削除 (FR-023; confirmation is asked on the screen before sending, MSG-01)."""
    services.remove_item(request.user, item_id)
    messages.success(request, "カートから削除しました。")
    return HttpResponseRedirect("/cart/")


# trace: SCR-005, FR-024
@require_POST
@screen(role=codes.ROLE_BUYER, next_path=CART_SCREEN)
def apply_coupon(request):
    """SCR-005-OP03 クーポンを適用する (FR-024)."""
    code = request.POST.get("coupon_code", "")
    try:
        services.apply_coupon(request.user, code)
    except ValidationFailed as error:
        jsonlog.app_log("screen_error", "validation", error_code=error.code)
        text = "クーポンコードは英字・数字・ハイフンの20文字以内で入力してください。"
        context = _cart_context(request, {"coupon_error": text, "coupon_input": code})
        return render(request, "screens/cart.html", context)
    except BusinessError as error:
        jsonlog.app_log("screen_error", "business", error_code=error.code)
        return render(
            request,
            "screens/cart.html",
            _cart_context(request, {"page_error": _coupon_message(error), "coupon_input": code}),
        )
    messages.success(request, "クーポンを適用しました。")
    return HttpResponseRedirect("/cart/")


# trace: SCR-005, FR-024
def _coupon_message(error: BusinessError) -> str:
    from core.templatetags.mc_format import jst, yen

    ctx = error.context
    if error.code == "CART_EMPTY":
        return "カートに商品がないため、クーポンを適用できません。"
    if error.code == "COUPON_ALREADY_APPLIED":
        return (
            f"クーポンは1注文につき1枚までです（適用中のクーポン：{ctx.get('coupon_code')}）。"
            "別のクーポンを使う場合は、適用中のクーポンを解除してください。"
        )
    if error.code == "COUPON_NOT_FOUND":
        return "入力したクーポンコードは存在しません。"
    if error.code == "COUPON_NOT_YET_VALID":
        return f"このクーポンは有効期間の開始前です（有効期間：{jst(ctx['valid_from'])}〜{jst(ctx['valid_to'])}）。"
    if error.code == "COUPON_EXPIRED":
        return f"このクーポンは有効期間が終了しています（有効期間：{jst(ctx['valid_from'])}〜{jst(ctx['valid_to'])}）。"
    return (
        f"小計が最低購入金額に達していません（最低購入金額：{yen(ctx['min_purchase_amount'])}、"
        f"現在の小計：{yen(ctx['subtotal'])}）。"
    )


# trace: SCR-005, FR-025
@require_POST
@screen(role=codes.ROLE_BUYER, next_path=CART_SCREEN)
def remove_coupon(request):
    """SCR-005-OP04 クーポンを解除する (FR-025)."""
    services.remove_coupon(request.user)
    messages.success(request, "クーポンを解除しました。")
    return HttpResponseRedirect("/cart/")


# trace: SCR-006, FR-030
def _checkout_message(error: BusinessError, cart: dict) -> tuple[str, list]:
    from core.templatetags.mc_format import jst, yen

    ctx = error.context
    names = {i["stock_unit_id"]: f"{i['product_name']}（{i['spec_name']}）" for i in cart["items"]}
    if error.code == "PRODUCT_NOT_AVAILABLE":
        return (
            "販売を終了した商品がカートに含まれています。カートから削除してください。",
            [names.get(uid, str(uid)) for uid in ctx.get("stock_unit_ids", [])],
        )
    if error.code == "QUANTITY_LIMIT_EXCEEDED":
        target = names.get(ctx.get("stock_unit_id"), "")
        return (
            f"同じ規格は1注文につき10個までです（対象：{target}、カート内数量：{ctx.get('current_quantity')}個）。"
            "カートで数量を変更してください。",
            [],
        )
    if error.code in ("COUPON_NOT_YET_VALID", "COUPON_EXPIRED"):
        reason = "有効期間の開始前" if error.code == "COUPON_NOT_YET_VALID" else "有効期間の終了"
        return (
            f"適用中のクーポンは利用できません（{reason}。有効期間：{jst(ctx['valid_from'])}〜{jst(ctx['valid_to'])}）。"
            "カートでクーポンを解除するか、条件を満たしてから注文してください。",
            [],
        )
    if error.code == "COUPON_MIN_PURCHASE_NOT_MET":
        return (
            f"適用中のクーポンは利用できません（最低購入金額未満。最低購入金額：{yen(ctx['min_purchase_amount'])}、"
            f"現在の小計：{yen(ctx['subtotal'])}）。カートでクーポンを解除するか、条件を満たしてから注文してください。",
            [],
        )
    if error.code == "INSUFFICIENT_STOCK":
        return (
            "在庫が不足している商品があります。カートで数量を変更してください。",
            [f"{i['sku']}（現在の在庫数量：{i['stock_quantity']}個）" for i in ctx.get("items", [])],
        )
    return ("注文を確定できませんでした。", [])


# trace: SCR-006, FR-020, FR-026, FR-030
@require_http_methods(["GET", "POST"])
@screen(role=codes.ROLE_BUYER)
def checkout(request):
    """SCR-006 注文手続き. Shows only when the cart has items; 「注文を確定する」 runs FR-030."""
    form = {
        "recipient_name": request.user.name,
        "postal_code": "",
        "prefecture_code": "",
        "address1": "",
        "address2": "",
        "phone_number": "",
    }
    context = {"errors": {}, "prefectures": list(codes.PREFECTURES.items())}
    if request.method == "POST":
        form = {key: request.POST.get(key, "") for key in form}
        try:
            order = order_services.confirm_order(request.user, form)
        except ValidationFailed as error:
            jsonlog.app_log("screen_error", "validation", error_code=error.code)
            context["errors"] = field_errors(error)
        except BusinessError as error:
            jsonlog.app_log("screen_error", "business", error_code=error.code)
            if error.code == "CART_EMPTY":
                messages.error(request, "カートに商品がありません。")
                return HttpResponseRedirect("/cart/")
            cart = services.view_cart(request.user)
            context["page_error"], context["error_list"] = _checkout_message(error, cart)
        else:
            return HttpResponseRedirect(f"/orders/{order.pk}/complete/")
    cart_context = _cart_context(request)
    if not cart_context["cart"]["items"]:
        messages.error(request, "カートに商品がありません。")
        return HttpResponseRedirect("/cart/")
    context = {**cart_context, **context}
    context["form"] = form
    return render(request, "screens/checkout.html", context)
