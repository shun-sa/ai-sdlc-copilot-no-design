# trace: FR-020, FR-022, FR-023, FR-024, FR-025, FR-026, FR-030, SCR-005
# trace: SCR-006, NFR-US-04
"""SCR-005 カート and SCR-006 注文手続き（配送先入力・確認）."""
from __future__ import annotations

from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from cart import services as cart_services
from core.errors import BusinessError, ValidationFailed
from orders import services as order_services
from orders.prefectures import PREFECTURES
from web.views.base import field_errors, first_submission, log_rejection, screen

CART_EMPTY_MESSAGE = "カートに商品がありません。"


# trace: FR-020, FR-026, SCR-005
def _cart_page(request, item_errors=None, quantities=None, **extra):
    cart = cart_services.get_cart(request.user)
    for item in cart["items"]:
        key = str(item["cart_item_id"])
        item["input_quantity"] = (quantities or {}).get(key, item["quantity"])
        item["error"] = (item_errors or {}).get(key)
    context = {"cart": cart, "coupon_input": "", "coupon_error": None, "error_message": None}
    context.update(extra)
    return render(request, "web/cart.html", context)


# trace: FR-020, SCR-005
@require_GET
@screen
def cart_view(request):
    return _cart_page(request)


# trace: FR-022, FR-023
def _business_message(error: BusinessError) -> str:
    if error.code == cart_services.QUANTITY_LIMIT_EXCEEDED:
        current = error.context["current_quantity"]
        return f"同じ規格は1注文につき10個までです（現在のカート内数量：{current}個）。"
    if error.code == cart_services.INSUFFICIENT_STOCK:
        stock = error.context["items"][0]["stock_quantity"]
        return f"在庫が不足しています（現在の在庫数量：{stock}個）。"
    return error.message


# trace: FR-022, SCR-005
@require_POST
@screen
def change_quantity(request, cart_item_id):
    if not first_submission(request):
        return redirect("web:cart")
    quantity = request.POST.get("quantity", "")
    try:
        cart_services.change_quantity(request.user, cart_item_id, {"quantity": quantity})
    except ValidationFailed as error:
        log_rejection(error)
        return _cart_page(
            request,
            item_errors={str(cart_item_id): "数量は1以上の整数で入力してください。"},
            quantities={str(cart_item_id): quantity},
        )
    except BusinessError as error:
        # UI-08 / UI-29: business errors (quantity limit, insufficient
        # stock) go to the message area; the entered quantity is kept in
        # the row (SCR-005-OP01).
        log_rejection(error)
        return _cart_page(
            request,
            quantities={str(cart_item_id): quantity},
            error_message=_business_message(error),
        )
    messages.success(request, "数量を変更しました。")
    return redirect("web:cart")


# trace: FR-023, SCR-005
@require_POST
@screen
def remove_item(request, cart_item_id):
    if not first_submission(request):
        return redirect("web:cart")
    cart_services.remove_item(request.user, cart_item_id)
    messages.success(request, "カートから削除しました。")
    return redirect("web:cart")


# trace: FR-024, SCR-005
@require_POST
@screen
def apply_coupon(request):
    if not first_submission(request):
        return redirect("web:cart")
    code = request.POST.get("coupon_code", "")
    try:
        cart_services.apply_coupon(request.user, {"coupon_code": code})
    except ValidationFailed as error:
        log_rejection(error)
        return _cart_page(
            request, coupon_input=code, coupon_error=cart_services.COUPON_CODE_REASON
        )
    except BusinessError as error:
        log_rejection(error)
        return _cart_page(request, coupon_input=code, error_message=error.message)
    messages.success(request, "クーポンを適用しました。")
    return redirect("web:cart")


# trace: FR-025, SCR-005
@require_POST
@screen
def remove_coupon(request):
    if not first_submission(request):
        return redirect("web:cart")
    cart_services.remove_coupon(request.user)
    messages.success(request, "クーポンを解除しました。")
    return redirect("web:cart")


# trace: FR-020, FR-030, SCR-006
def _checkout_page(request, cart, form, errors=None, error_message=None, error_items=None):
    return render(request, "web/checkout.html", {
        "cart": cart, "form": form, "errors": errors or {}, "error_message": error_message,
        "error_items": error_items or [], "prefectures": PREFECTURES,
    })


# trace: FR-030
def _checkout_error(error: BusinessError, cart: dict) -> tuple[str, list[str]]:
    if error.code == order_services.PRODUCT_NOT_AVAILABLE:
        return error.message, [
            f"{item['product_name']}（{item['spec_name']}）"
            for item in error.context.get("items", [])
        ]
    if error.code == cart_services.INSUFFICIENT_STOCK:
        return error.message, [f"SKU {item['sku']}：現在の在庫数量 {item['stock_quantity']}個"
                               for item in error.context.get("items", [])]
    return error.message, []


# trace: FR-020, FR-026, FR-030, SCR-006, NFR-US-04
@require_http_methods(["GET", "POST"])
@screen
def checkout(request):
    cart = cart_services.get_cart(request.user)
    fields = ("recipient_name", "postal_code", "prefecture_code", "address1", "address2", "phone")
    if request.method == "GET":
        if not cart["items"]:
            messages.error(request, CART_EMPTY_MESSAGE)
            return redirect("web:cart")
        form = {key: "" for key in fields}
        form["recipient_name"] = request.user.name
        return _checkout_page(request, cart, form)
    if not first_submission(request):
        return redirect("web:checkout")
    form = {key: request.POST.get(key, "") for key in fields}
    try:
        detail = order_services.place_order(request.user, form)
    except ValidationFailed as error:
        log_rejection(error)
        return _checkout_page(request, cart, form, errors=field_errors(error.details))
    except BusinessError as error:
        log_rejection(error)
        if error.code == cart_services.CART_EMPTY:
            messages.error(request, CART_EMPTY_MESSAGE)
            return redirect("web:cart")
        message, items = _checkout_error(error, cart)
        return _checkout_page(request, cart, form, error_message=message, error_items=items)
    return redirect(reverse("web:order-complete", args=[detail["order_id"]]))
