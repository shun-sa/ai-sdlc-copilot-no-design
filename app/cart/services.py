# trace: FR-020, FR-021, FR-022, FR-023, FR-024, FR-025, FR-026, FR-030
# trace: DR-008, DR-009
"""Cart operations (FR-020〜FR-025) using the amount calculation of
FR-026.

Every operation runs in one transaction and first locks the buyer's row,
so operations on the same cart are serialised (CMN-19) and nothing is
left behind when an error occurs (CMN-21). A new active cart is created
only when FR-020 / FR-021 / FR-025 finishes normally (ST-CART-01,
UPD-11).
"""
from __future__ import annotations

import re

from django.contrib.auth import get_user_model
from django.db import transaction

from accounts.access import require_buyer
from cart import pricing
from cart.models import Cart, CartItem, CartStatus
from catalog.models import Coupon, DiscountType, Sku
from core import clock
from core.errors import BusinessError, FieldErrors, NotFound
from core.logging import APP_LOGGER, log_event
from core.money import incl_tax
from core.text import parse_id, parse_int, strip_ws

MAX_QUANTITY_PER_SKU = 10
COUPON_CODE_RE = re.compile(r"[A-Z0-9-]{1,20}")
_BIGINT_MAX = 9_223_372_036_854_775_807

QUANTITY_LIMIT_EXCEEDED = "QUANTITY_LIMIT_EXCEEDED"
INSUFFICIENT_STOCK = "INSUFFICIENT_STOCK"
SKU_NOT_FOUND = "SKU_NOT_FOUND"
CART_ITEM_NOT_FOUND = "CART_ITEM_NOT_FOUND"
CART_EMPTY = "CART_EMPTY"
COUPON_ALREADY_APPLIED = "COUPON_ALREADY_APPLIED"
COUPON_NOT_FOUND = "COUPON_NOT_FOUND"
COUPON_NOT_YET_VALID = "COUPON_NOT_YET_VALID"
COUPON_EXPIRED = "COUPON_EXPIRED"
COUPON_MINIMUM_NOT_MET = "COUPON_MINIMUM_NOT_MET"

QUANTITY_REASON = "数量は1以上の整数で入力してください。"
COUPON_CODE_REASON = "クーポンコードは英字・数字・ハイフンの20文字以内で入力してください。"


# trace: FR-021, FR-022
def quantity_limit_error(sku_id: int, current: int, requested: int) -> BusinessError:
    return BusinessError(
        f"同じ規格は1注文につき{MAX_QUANTITY_PER_SKU}個までです（現在のカート内数量：{current}個）。",
        code=QUANTITY_LIMIT_EXCEEDED,
        context={"sku_id": sku_id, "max_quantity": MAX_QUANTITY_PER_SKU,
                 "current_quantity": current, "requested_quantity": requested},
    )


# trace: FR-021, FR-022
def insufficient_stock_error(sku: Sku, requested: int) -> BusinessError:
    return BusinessError(
        f"在庫が不足しています（現在の在庫数量：{sku.stock_quantity}個）。",
        code=INSUFFICIENT_STOCK,
        context={"items": [{"sku_id": sku.pk, "sku": sku.sku, "requested_quantity": requested,
                            "stock_quantity": sku.stock_quantity}]},
    )


# trace: FR-024, FR-030
def coupon_period_error(coupon: Coupon, reason: str) -> BusinessError:
    valid_from = clock.to_jst(coupon.valid_from)
    valid_to = clock.to_jst(coupon.valid_to)
    span = f"{valid_from:%Y/%m/%d %H:%M}〜{valid_to:%Y/%m/%d %H:%M}"
    context = {"valid_from": clock.iso(coupon.valid_from), "valid_to": clock.iso(coupon.valid_to)}
    if reason == pricing.REASON_NOT_YET_VALID:
        return BusinessError(f"このクーポンは有効期間の開始前です（有効期間：{span}）。",
                             code=COUPON_NOT_YET_VALID, context=context)
    return BusinessError(f"このクーポンは有効期間が終了しています（有効期間：{span}）。",
                         code=COUPON_EXPIRED, context=context)


# trace: FR-024, FR-030
def coupon_minimum_error(coupon: Coupon, subtotal: int) -> BusinessError:
    return BusinessError(
        f"小計が最低購入金額に達していません（最低購入金額：{coupon.min_purchase_amount:,}円、現在の小計：{subtotal:,}円）。",
        code=COUPON_MINIMUM_NOT_MET,
        context={"min_purchase_amount": coupon.min_purchase_amount, "subtotal": subtotal},
    )


# trace: FR-020, FR-021, FR-022, FR-023, FR-024, FR-025
def _lock_buyer(user) -> None:
    get_user_model().objects.select_for_update().filter(pk=user.pk).first()


# trace: FR-020, FR-021, FR-022, FR-023, FR-024, FR-025
def active_cart(user) -> Cart | None:
    return (
        Cart.objects.select_related("coupon").filter(buyer=user, status=CartStatus.ACTIVE).first()
    )


# trace: FR-020, FR-021, FR-025
def _create_cart(user, now) -> Cart:
    return Cart.objects.create(
        buyer=user, status=CartStatus.ACTIVE, created_at=now, updated_at=now
    )


# trace: FR-020, FR-026
def cart_items(cart: Cart | None) -> list[CartItem]:
    if cart is None:
        return []
    return list(cart.items.select_related("sku__product").order_by("added_at", "pk"))


# trace: FR-020, FR-021, FR-022, FR-023, FR-024, FR-025, FR-026
def cart_content(cart: Cart | None, at) -> dict:
    """Cart representation of FR-020 6.8.5 (also returned by FR-021〜
    FR-025).
    """
    items = cart_items(cart)
    coupon = cart.coupon if cart is not None else None
    amounts = pricing.calculate([(item.sku.price, item.quantity) for item in items], coupon, at)
    coupon_data = None
    if coupon is not None:
        coupon_data = {
            "code": coupon.code,
            "name": coupon.name,
            "discount_type": coupon.discount_type,
            "discount_value": coupon.discount_value,
            "min_purchase_amount": coupon.min_purchase_amount,
            "valid_from": clock.iso(coupon.valid_from),
            "valid_to": clock.iso(coupon.valid_to),
            "applicable": bool(amounts.coupon_applicable),
            "unavailable_reason": amounts.coupon_reason,
        }
    return {
        "items": [{
            "cart_item_id": item.pk,
            "sku_id": item.sku_id,
            "sku": item.sku.sku,
            "product_id": item.sku.product_id,
            "product_name": item.sku.product.name,
            "spec_name": item.sku.spec_name,
            "unit_price": item.sku.price,
            "unit_price_incl_tax": incl_tax(item.sku.price),
            "quantity": item.quantity,
            "line_total": item.sku.price * item.quantity,
            "stock_quantity": item.sku.stock_quantity,
        } for item in items],
        "total_quantity": sum(item.quantity for item in items),
        "coupon": coupon_data,
        "amounts": amounts.as_dict(),
    }


# trace: FR-020
def get_cart(user) -> dict:
    """FR-020: returns the active cart, creating an empty one when the
    buyer has none.
    """
    require_buyer(user)
    now = clock.now()
    with transaction.atomic():
        _lock_buyer(user)
        cart = active_cart(user) or _create_cart(user, now)
        return cart_content(cart, now)


# trace: FR-021
def add_item(user, data: dict) -> dict:
    """FR-021: add a SKU (combined quantity <= 10 and <= current stock).
    Stock is not reserved.
    """
    require_buyer(user)
    errors = FieldErrors()
    raw_sku_id = data.get("sku_id")
    raw_quantity = data.get("quantity")
    sku_id = parse_int(raw_sku_id)
    if raw_sku_id is None or (isinstance(raw_sku_id, str) and strip_ws(raw_sku_id) == ""):
        errors.add("sku_id", "在庫単位を指定してください。")
    elif sku_id is None:
        errors.add("sku_id", "在庫単位IDは整数で指定してください。")
    quantity = parse_int(raw_quantity)
    if quantity is None or quantity < 1:
        errors.add("quantity", QUANTITY_REASON)
    errors.raise_if_any()

    now = clock.now()
    with transaction.atomic():
        _lock_buyer(user)
        sku = None
        if 1 <= sku_id <= _BIGINT_MAX:
            sku = (
                Sku.objects.select_for_update().select_related("product").filter(pk=sku_id).first()
            )
        if sku is None or not sku.product.is_published:
            raise NotFound("指定した商品の規格が見つかりません。", code=SKU_NOT_FOUND)
        cart = active_cart(user)
        existing = cart.items.filter(sku=sku).first() if cart is not None else None
        current = existing.quantity if existing is not None else 0
        combined = current + quantity
        if combined > MAX_QUANTITY_PER_SKU:
            raise quantity_limit_error(sku.pk, current, combined)
        if combined > sku.stock_quantity:
            raise insufficient_stock_error(sku, combined)
        if cart is None:
            cart = _create_cart(user, now)
        if existing is not None:
            existing.quantity = combined
            existing.save(update_fields=["quantity"])
        else:
            CartItem.objects.create(cart=cart, sku=sku, quantity=quantity, added_at=now)
        cart.updated_at = now
        cart.save(update_fields=["updated_at"])
        content = cart_content(cart, now)
    log_event(APP_LOGGER, "cart_item_add", result="success", sku_id=sku.pk)
    return content


# trace: FR-022, FR-023
def _own_item(user, raw_item_id) -> tuple[Cart, CartItem]:
    """Item of the buyer's active cart; anything else is "not found" (no
    disclosure of other carts).
    """
    item_id = parse_id(raw_item_id)
    cart = active_cart(user)
    item = None
    if item_id is not None and cart is not None:
        item = (
            CartItem.objects.select_related("sku__product").filter(pk=item_id, cart=cart).first()
        )
    if item is None:
        raise NotFound("指定したカート明細が見つかりません。", code=CART_ITEM_NOT_FOUND)
    return cart, item


# trace: FR-022
def change_quantity(user, raw_item_id, data: dict) -> dict:
    """FR-022: set a new quantity (1..10 and <= current stock). Does not
    create a cart.
    """
    require_buyer(user)
    errors = FieldErrors()
    quantity = parse_int(data.get("quantity"))
    if quantity is None or quantity < 1:
        errors.add("quantity", QUANTITY_REASON)
    errors.raise_if_any()

    now = clock.now()
    with transaction.atomic():
        _lock_buyer(user)
        cart, item = _own_item(user, raw_item_id)
        if quantity > MAX_QUANTITY_PER_SKU:
            raise quantity_limit_error(item.sku_id, item.quantity, quantity)
        sku = Sku.objects.select_for_update().get(pk=item.sku_id)
        if quantity > sku.stock_quantity:
            raise insufficient_stock_error(sku, quantity)
        item.quantity = quantity
        item.save(update_fields=["quantity"])
        cart.updated_at = now
        cart.save(update_fields=["updated_at"])
        content = cart_content(cart, now)
    log_event(APP_LOGGER, "cart_item_quantity_change", result="success", cart_item_id=item.pk)
    return content


# trace: FR-023
def remove_item(user, raw_item_id) -> dict:
    """FR-023: delete one item; an applied coupon stays applied even if
    the cart becomes empty.
    """
    require_buyer(user)
    now = clock.now()
    with transaction.atomic():
        _lock_buyer(user)
        cart, item = _own_item(user, raw_item_id)
        item_id = item.pk
        item.delete()
        cart.updated_at = now
        cart.save(update_fields=["updated_at"])
        content = cart_content(cart, now)
    log_event(APP_LOGGER, "cart_item_remove", result="success", cart_item_id=item_id)
    return content


# trace: FR-024
def normalize_coupon_code(raw) -> str | None:
    if not isinstance(raw, str):
        return None
    code = strip_ws(raw).upper()
    return code if COUPON_CODE_RE.fullmatch(code) else None


# trace: FR-024
def apply_coupon(user, data: dict) -> dict:
    """FR-024: one coupon per cart; existence -> start -> end -> minimum
    purchase (checked in this order).
    """
    require_buyer(user)
    code = normalize_coupon_code(data.get("coupon_code"))
    if code is None:
        errors = FieldErrors()
        errors.add("coupon_code", COUPON_CODE_REASON)
        errors.raise_if_any()

    now = clock.now()
    with transaction.atomic():
        _lock_buyer(user)
        cart = active_cart(user)
        items = cart_items(cart)
        if not items:
            raise BusinessError(
                "カートに商品がないため、クーポンを適用できません。", code=CART_EMPTY
            )
        if cart.coupon_id is not None:
            raise BusinessError(
                f"クーポンは1注文につき1枚までです（適用中のクーポン：{cart.coupon.code}）。"
                "別のクーポンを使う場合は、適用中のクーポンを解除してください。",
                code=COUPON_ALREADY_APPLIED, context={"coupon_code": cart.coupon.code},
            )
        coupon = Coupon.objects.filter(code=code).first()
        if coupon is None:
            raise BusinessError("入力したクーポンコードは存在しません。", code=COUPON_NOT_FOUND)
        reason = pricing.period_reason(coupon, now)
        if reason is not None:
            raise coupon_period_error(coupon, reason)
        subtotal = sum(item.sku.price * item.quantity for item in items)
        if subtotal < coupon.min_purchase_amount:
            raise coupon_minimum_error(coupon, subtotal)
        cart.coupon = coupon
        cart.updated_at = now
        cart.save(update_fields=["coupon", "updated_at"])
        content = cart_content(cart, now)
    log_event(APP_LOGGER, "coupon_apply", result="success")
    return content


# trace: FR-025
def remove_coupon(user) -> dict:
    """FR-025: no error when nothing is applied; creates an empty cart
    when none exists.
    """
    require_buyer(user)
    now = clock.now()
    with transaction.atomic():
        _lock_buyer(user)
        cart = active_cart(user) or _create_cart(user, now)
        if cart.coupon_id is not None:
            cart.coupon = None
            cart.updated_at = now
            cart.save(update_fields=["coupon", "updated_at"])
        content = cart_content(cart, now)
    log_event(APP_LOGGER, "coupon_remove", result="success")
    return content


# trace: FR-024, FR-026
def discount_label(discount_type: str, value: int) -> str:
    if discount_type == DiscountType.FIXED:
        return f"{value:,}円引き"
    return f"{value}%引き"
