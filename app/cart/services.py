# trace: FR-020, FR-021, FR-022, FR-023, FR-024, FR-025, FR-026, DR-007, DR-008, DR-009, FR-030
"""Cart business rules (FR-020 .. FR-025) with the amount calculation of FR-026.

Concurrency (CMN-19): operations on one cart lock the cart row (SELECT ... FOR UPDATE) so that concurrent
requests give the same result as sequential execution; at most one active cart exists per buyer (DQ-09).
Every operation runs in one transaction, so a failed operation leaves no change (CMN-21).
"""

import re

from django.db import IntegrityError, transaction

from cart import pricing
from cart.models import Cart, CartItem, Coupon
from catalog.models import StockUnit
from core import clock, codes, jsonlog
from core.errors import BusinessError, NotFound
from core.validation import Errors, in_db_range, parse_identifier, parse_int, strip_text

MAX_QUANTITY_PER_STOCK_UNIT = 10
COUPON_CODE_PATTERN = re.compile(r"[A-Z0-9-]{1,20}")
MSG_ITEM_NOT_FOUND = "指定したカート明細が見つかりません。"
MSG_STOCK_UNIT_NOT_FOUND = "指定した商品の規格が見つかりません。"


# trace: FR-020, FR-021, FR-025, DR-008
def _lock_active_cart(buyer, create: bool, now):
    """Return the buyer's active cart locked FOR UPDATE; optionally create it (ST-CART-01)."""
    cart = Cart.objects.select_for_update().filter(buyer=buyer, status=codes.CART_ACTIVE).first()
    if cart is not None or not create:
        return cart
    try:
        with transaction.atomic():
            Cart.objects.create(buyer=buyer, status=codes.CART_ACTIVE, created_at=now, updated_at=now)
    except IntegrityError:
        pass  # created concurrently by another request (DQ-09); use that cart
    return Cart.objects.select_for_update().get(buyer=buyer, status=codes.CART_ACTIVE)


# trace: FR-020, FR-026, DR-009
def cart_content(cart: Cart | None, at) -> dict:
    """Cart content of FR-020 6.8.5 (items, total quantity, coupon, amounts) using current prices."""
    items = []
    lines = []
    coupon = None
    if cart is not None:
        rows = (
            CartItem.objects.filter(cart=cart)
            .select_related("stock_unit", "stock_unit__product")
            .order_by("added_at", "id")
        )
        for item in rows:
            unit = item.stock_unit
            items.append(
                {
                    "cart_item_id": item.pk,
                    "stock_unit_id": unit.pk,
                    "sku": unit.sku,
                    "product_id": unit.product_id,
                    "product_name": unit.product.name,
                    "spec_name": unit.spec_name,
                    "unit_price": unit.price,
                    "quantity": item.quantity,
                    "line_amount": unit.price * item.quantity,
                    "stock_quantity": unit.stock_quantity,
                }
            )
            lines.append((unit.price, item.quantity))
        coupon = cart.coupon
    breakdown = pricing.calculate(lines, pricing.terms_of(coupon), at)
    coupon_payload = None
    if coupon is not None:
        coupon_payload = {
            "coupon_code": coupon.code,
            "name": coupon.name,
            "discount_type": coupon.discount_type,
            "discount_value": coupon.discount_value,
            "min_purchase_amount": coupon.min_purchase_amount,
            "valid_from": clock.iso(coupon.valid_from),
            "valid_to": clock.iso(coupon.valid_to),
            "applicable": bool(breakdown.coupon_applicable),
            "inapplicable_reason": breakdown.coupon_reason,
        }
    return {
        "items": items,
        "total_quantity": sum(item["quantity"] for item in items),
        "coupon": coupon_payload,
        "amounts": breakdown.amounts(),
    }


# trace: FR-020
@jsonlog.logged_operation("cart.view")
def view_cart(buyer) -> dict:
    """FR-020 カート照会 (creates an empty active cart when none exists)."""
    now = clock.now_seconds()
    with transaction.atomic():
        cart = _lock_active_cart(buyer, create=True, now=now)
        return cart_content(cart, now)


# trace: FR-020
def cart_total_quantity(buyer) -> int:
    """Total quantity shown in the common header (read only; no cart is created)."""
    cart = Cart.objects.filter(buyer=buyer, status=codes.CART_ACTIVE).first()
    if cart is None:
        return 0
    return sum(CartItem.objects.filter(cart=cart).values_list("quantity", flat=True))


# trace: FR-021, FR-022
def quantity_limit_error(stock_unit_id: int, current: int, requested: int) -> BusinessError:
    return BusinessError(
        "QUANTITY_LIMIT_EXCEEDED",
        f"同一在庫単位の数量の上限（{MAX_QUANTITY_PER_STOCK_UNIT}個）を超えています。",
        {
            "stock_unit_id": stock_unit_id,
            "limit": MAX_QUANTITY_PER_STOCK_UNIT,
            "current_quantity": current,
            "requested_quantity": requested,
        },
    )


# trace: FR-021, FR-022, FR-030
def insufficient_stock_error(shortages: list[dict]) -> BusinessError:
    return BusinessError("INSUFFICIENT_STOCK", "在庫が不足しています。", {"items": shortages})


# trace: FR-021, FR-022, FR-030
def shortage(unit: StockUnit, requested: int) -> dict:
    return {
        "stock_unit_id": unit.pk,
        "sku": unit.sku,
        "requested_quantity": requested,
        "stock_quantity": unit.stock_quantity,
    }


# trace: FR-021, FR-022
def _quantity_value(raw, errors: Errors, field_name: str = "quantity"):
    if raw is None or (isinstance(raw, str) and raw.strip() == ""):
        errors.add(field_name, "数量を入力してください。")
        return None
    number = parse_int(raw)
    if number is None:
        errors.add(field_name, "数量は1以上の整数で入力してください。")
        return None
    if number < 1:
        errors.add(field_name, "数量は1以上の整数で入力してください。")
        return None
    return number


# trace: FR-021
@jsonlog.logged_operation("cart.add_item")
def add_item(buyer, stock_unit_id_raw, quantity_raw) -> dict:
    """FR-021 カート明細追加 (stock is not allocated)."""
    errors = Errors()
    stock_unit_id = None
    if stock_unit_id_raw is None or (isinstance(stock_unit_id_raw, str) and stock_unit_id_raw.strip() == ""):
        errors.add("stock_unit_id", "在庫単位を指定してください。")
    else:
        stock_unit_id = parse_int(stock_unit_id_raw)
        if stock_unit_id is None:
            errors.add("stock_unit_id", "在庫単位IDは整数で指定してください。")
    quantity = _quantity_value(quantity_raw, errors)
    errors.raise_if_any()  # E-021-03

    now = clock.now_seconds()
    with transaction.atomic():
        unit = None
        if in_db_range(stock_unit_id):
            unit = StockUnit.objects.select_related("product").filter(pk=stock_unit_id).first()
        if unit is None or not unit.product.is_published:
            raise NotFound(MSG_STOCK_UNIT_NOT_FOUND)  # E-021-04
        cart = _lock_active_cart(buyer, create=True, now=now)
        item = CartItem.objects.filter(cart=cart, stock_unit=unit).first()
        current = item.quantity if item is not None else 0
        combined = current + quantity
        if combined > MAX_QUANTITY_PER_STOCK_UNIT:
            raise quantity_limit_error(unit.pk, current, combined)  # E-021-05
        unit.refresh_from_db(fields=["stock_quantity"])
        if combined > unit.stock_quantity:
            raise insufficient_stock_error([shortage(unit, combined)])  # E-021-06
        if item is None:
            CartItem.objects.create(cart=cart, stock_unit=unit, quantity=combined, added_at=now)
        else:
            item.quantity = combined
            item.save(update_fields=["quantity"])
        cart.updated_at = now
        cart.save(update_fields=["updated_at"])
        return cart_content(cart, now)


# trace: FR-022, FR-023
def _locked_item(buyer, item_id_raw, now):
    item_id = parse_identifier(item_id_raw)
    cart = _lock_active_cart(buyer, create=False, now=now)
    if item_id is None or cart is None:
        raise NotFound(MSG_ITEM_NOT_FOUND)
    item = CartItem.objects.select_related("stock_unit").filter(pk=item_id, cart=cart).first()
    if item is None:
        raise NotFound(MSG_ITEM_NOT_FOUND)
    return cart, item


# trace: FR-022
@jsonlog.logged_operation("cart.change_quantity")
def change_quantity(buyer, item_id_raw, quantity_raw) -> dict:
    """FR-022 カート明細数量変更."""
    errors = Errors()
    quantity = _quantity_value(quantity_raw, errors)
    errors.raise_if_any()  # E-022-03

    now = clock.now_seconds()
    with transaction.atomic():
        cart, item = _locked_item(buyer, item_id_raw, now)  # E-022-04
        unit = item.stock_unit
        if quantity > MAX_QUANTITY_PER_STOCK_UNIT:
            raise quantity_limit_error(unit.pk, item.quantity, quantity)  # E-022-05
        if quantity > unit.stock_quantity:
            raise insufficient_stock_error([shortage(unit, quantity)])  # E-022-06
        item.quantity = quantity
        item.save(update_fields=["quantity"])
        cart.updated_at = now
        cart.save(update_fields=["updated_at"])
        return cart_content(cart, now)


# trace: FR-023
@jsonlog.logged_operation("cart.remove_item")
def remove_item(buyer, item_id_raw) -> dict:
    """FR-023 カート明細削除 (the applied coupon is kept even when the cart becomes empty)."""
    now = clock.now_seconds()
    with transaction.atomic():
        cart, item = _locked_item(buyer, item_id_raw, now)  # E-023-03
        item.delete()
        cart.updated_at = now
        cart.save(update_fields=["updated_at"])
        return cart_content(cart, now)


# trace: FR-024
def normalize_coupon_code(raw) -> str:
    return strip_text(raw).upper()


# trace: FR-024, FR-026
@jsonlog.logged_operation("cart.apply_coupon")
def apply_coupon(buyer, coupon_code_raw) -> dict:
    """FR-024 クーポン適用. Judgement order: format, empty cart, already applied, existence, period, minimum."""
    code = normalize_coupon_code(coupon_code_raw)
    if not COUPON_CODE_PATTERN.fullmatch(code):
        errors = Errors()
        errors.add("coupon_code", "クーポンコードは英字・数字・ハイフンの20文字以内で入力してください。")
        errors.raise_if_any()  # E-024-03

    now = clock.now_seconds()
    with transaction.atomic():
        cart = _lock_active_cart(buyer, create=False, now=now)
        lines = []
        if cart is not None:
            lines = [
                (item.stock_unit.price, item.quantity)
                for item in CartItem.objects.filter(cart=cart).select_related("stock_unit")
            ]
        if not lines:
            raise BusinessError("CART_EMPTY", "カートに商品がないため、クーポンを適用できません。")  # E-024-04
        if cart.coupon_id is not None:
            raise BusinessError(
                "COUPON_ALREADY_APPLIED",
                "クーポンは1枚まで適用できます。別のクーポンを適用するには、適用中のクーポンを解除してください。",
                {"coupon_code": cart.coupon.code},
            )  # E-024-05
        coupon = Coupon.objects.filter(code=code).first()
        if coupon is None:
            raise BusinessError("COUPON_NOT_FOUND", "入力したクーポンコードのクーポンが見つかりません。")  # E-024-06
        terms = pricing.terms_of(coupon)
        period = {"valid_from": clock.iso(coupon.valid_from), "valid_to": clock.iso(coupon.valid_to)}
        reason = pricing.coupon_period_reason(terms, now)
        if reason == codes.COUPON_REASON_NOT_YET_VALID:
            raise BusinessError("COUPON_NOT_YET_VALID", "クーポンの有効期間前です。", period)  # E-024-07
        if reason == codes.COUPON_REASON_EXPIRED:
            raise BusinessError("COUPON_EXPIRED", "クーポンの有効期間が終了しています。", period)  # E-024-08
        subtotal = sum(price * quantity for price, quantity in lines)
        if subtotal < coupon.min_purchase_amount:
            raise BusinessError(
                "COUPON_MIN_PURCHASE_NOT_MET",
                "カートの小計がクーポンの最低購入金額に達していません。",
                {"min_purchase_amount": coupon.min_purchase_amount, "subtotal": subtotal},
            )  # E-024-09
        cart.coupon = coupon
        cart.updated_at = now
        cart.save(update_fields=["coupon", "updated_at"])
        return cart_content(cart, now)


# trace: FR-025
@jsonlog.logged_operation("cart.remove_coupon")
def remove_coupon(buyer) -> dict:
    """FR-025 クーポン解除 (no error when no coupon is applied)."""
    now = clock.now_seconds()
    with transaction.atomic():
        cart = _lock_active_cart(buyer, create=True, now=now)
        if cart.coupon_id is not None:
            cart.coupon = None
            cart.updated_at = now
            cart.save(update_fields=["coupon", "updated_at"])
        return cart_content(cart, now)
