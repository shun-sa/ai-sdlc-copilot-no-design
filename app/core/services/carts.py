# trace: FR-020, FR-021, FR-022, FR-023, FR-024, FR-025, FR-026, NFR-SC-04, NFR-US-10
"""Cart services.

FR-020 カート照会 / FR-021 明細追加 / FR-022 数量変更 / FR-023 明細削除 /
FR-024 クーポン適用 / FR-025 クーポン解除. Every one of them returns the same
cart representation, whose amounts come from FR-026 (core.pricing).
Adding to the cart never allocates stock; allocation happens at order
confirmation only (BR-10).
"""

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from django.db import IntegrityError, transaction

from core import constants, errors, pricing
from core.errors import AppError
from core.models import Cart, CartItem, Coupon, Sku, User
from core.pricing import PriceBreakdown, tax_included_price
from core.services.authorization import ensure_buyer
from core.services.common import parse_int, to_iso, trim

_COUPON_CODE = re.compile(r"^[A-Z0-9-]{1,20}$")


# trace: FR-020
@dataclass(frozen=True)
class CartLine:
    """One cart line with the values derived from the current SKU (D-09)."""

    item: CartItem
    sku: Sku
    unit_price: int
    unit_price_incl_tax: int
    line_amount: int
    stock_quantity: int


# trace: FR-020, FR-026
@dataclass(frozen=True)
class CartView:
    """Cart representation returned by FR-020..FR-025."""

    cart: Cart
    lines: list[CartLine]
    total_quantity: int
    coupon: Coupon | None
    coupon_applicable: bool | None
    coupon_unavailable_reason: str | None
    amounts: PriceBreakdown


# trace: FR-020
def get_active_cart(buyer: User) -> Cart | None:
    """The buyer's cart in state 利用中 (at most one, DQ-09)."""
    return (
        Cart.objects.filter(buyer=buyer, status=constants.CartStatus.ACTIVE)
        .select_related("coupon")
        .first()
    )


# trace: FR-020, FR-021, FR-025
def get_or_create_active_cart(buyer: User, at: datetime) -> Cart:
    """ST-CART-01: create an empty active cart when none exists."""
    cart = get_active_cart(buyer)
    if cart is not None:
        return cart
    try:
        with transaction.atomic():
            return Cart.objects.create(
                buyer=buyer,
                status=constants.CartStatus.ACTIVE,
                created_at=at,
                updated_at=at,
            )
    except IntegrityError:
        # A concurrent request created it first; use that one (DQ-09).
        cart = get_active_cart(buyer)
        if cart is None:  # pragma: no cover - defensive
            raise
        return cart


# trace: FR-020, FR-026
def build_cart_view(cart: Cart | None, at: datetime) -> CartView:
    """Compute lines and amounts with the current prices and ``at`` (FR-026)."""
    lines: list[CartLine] = []
    if cart is not None:
        items = (
            CartItem.objects.filter(cart=cart)
            .select_related("sku", "sku__product")
            .order_by("added_at", "id")
        )
        for item in items:
            sku = item.sku
            lines.append(
                CartLine(
                    item=item,
                    sku=sku,
                    unit_price=sku.price,
                    unit_price_incl_tax=tax_included_price(sku.price),
                    line_amount=sku.price * item.quantity,
                    stock_quantity=sku.stock_quantity,
                )
            )

    coupon = cart.coupon if cart is not None else None
    terms = pricing.terms_from_coupon(coupon) if coupon is not None else None
    amounts = pricing.calculate([(line.unit_price, line.item.quantity) for line in lines], terms, at)

    return CartView(
        cart=cart,
        lines=lines,
        total_quantity=sum(line.item.quantity for line in lines),
        coupon=coupon,
        coupon_applicable=amounts.coupon_applicable,
        coupon_unavailable_reason=amounts.coupon_unavailable_reason,
        amounts=amounts,
    )


# trace: FR-020
def view_cart(user: User, at: datetime) -> CartView:
    """FR-020 カート照会."""
    buyer = ensure_buyer(user)
    cart = get_or_create_active_cart(buyer, at)
    return build_cart_view(cart, at)


# trace: FR-021
def add_item(user: User, *, sku_id: Any, quantity: Any, at: datetime) -> CartView:
    """FR-021 カート明細追加 (BR-01 quantity limit, stock checked but not held)."""
    buyer = ensure_buyer(user)

    details: list[dict[str, str]] = []
    parsed_sku_id = parse_int(sku_id)
    if parsed_sku_id is None:
        details.append(AppError.field("sku_id", "在庫単位IDは整数で指定してください。"))
    parsed_quantity = parse_int(quantity)
    if parsed_quantity is None:
        details.append(AppError.field("quantity", "数量は整数で指定してください。"))
    elif parsed_quantity < 1:
        details.append(AppError.field("quantity", "数量は1以上で指定してください。"))
    if details:
        raise AppError.validation(details)

    sku = Sku.objects.select_related("product").filter(id=parsed_sku_id).first()
    if sku is None or not sku.product.is_published:
        raise AppError.not_found("指定した商品の規格が見つかりません。")

    with transaction.atomic():
        cart = get_or_create_active_cart(buyer, at)
        locked_cart = Cart.objects.select_for_update().get(pk=cart.pk)
        locked_sku = Sku.objects.select_for_update().get(pk=sku.pk)
        item = CartItem.objects.filter(cart=locked_cart, sku=locked_sku).first()
        current_quantity = item.quantity if item else 0
        combined = current_quantity + parsed_quantity

        if combined > constants.MAX_QUANTITY_PER_SKU:
            raise AppError.business(
                errors.QUANTITY_LIMIT_EXCEEDED,
                context={
                    "sku_id": locked_sku.id,
                    "max_quantity": constants.MAX_QUANTITY_PER_SKU,
                    "current_quantity": current_quantity,
                    "requested_quantity": combined,
                },
            )
        if combined > locked_sku.stock_quantity:
            raise AppError.business(
                errors.OUT_OF_STOCK,
                context={
                    "shortages": [
                        {
                            "sku_id": locked_sku.id,
                            "sku": locked_sku.sku,
                            "requested_quantity": combined,
                            "stock_quantity": locked_sku.stock_quantity,
                        }
                    ]
                },
            )

        if item is None:
            CartItem.objects.create(
                cart=locked_cart, sku=locked_sku, quantity=combined, added_at=at
            )
        else:
            item.quantity = combined
            item.save(update_fields=["quantity"])
        locked_cart.updated_at = at
        locked_cart.save(update_fields=["updated_at"])

    return build_cart_view(get_active_cart(buyer), at)


# trace: FR-022
def change_quantity(user: User, *, cart_item_id: Any, quantity: Any, at: datetime) -> CartView:
    """FR-022 カート明細数量変更."""
    buyer = ensure_buyer(user)

    parsed_quantity = parse_int(quantity)
    if parsed_quantity is None:
        raise AppError.validation([AppError.field("quantity", "数量は整数で指定してください。")])
    if parsed_quantity < 1:
        raise AppError.validation([AppError.field("quantity", "数量は1以上で指定してください。")])

    parsed_item_id = parse_int(cart_item_id)
    with transaction.atomic():
        item = (
            CartItem.objects.select_for_update()
            .select_related("sku", "cart")
            .filter(
                id=parsed_item_id,
                cart__buyer=buyer,
                cart__status=constants.CartStatus.ACTIVE,
            )
            .first()
            if parsed_item_id is not None
            else None
        )
        if item is None:
            raise AppError.not_found("指定したカート明細が見つかりません。")

        locked_sku = Sku.objects.select_for_update().get(pk=item.sku_id)
        if parsed_quantity > constants.MAX_QUANTITY_PER_SKU:
            raise AppError.business(
                errors.QUANTITY_LIMIT_EXCEEDED,
                context={
                    "sku_id": locked_sku.id,
                    "max_quantity": constants.MAX_QUANTITY_PER_SKU,
                    "current_quantity": item.quantity,
                    "requested_quantity": parsed_quantity,
                },
            )
        if parsed_quantity > locked_sku.stock_quantity:
            raise AppError.business(
                errors.OUT_OF_STOCK,
                context={
                    "shortages": [
                        {
                            "sku_id": locked_sku.id,
                            "sku": locked_sku.sku,
                            "requested_quantity": parsed_quantity,
                            "stock_quantity": locked_sku.stock_quantity,
                        }
                    ]
                },
            )

        item.quantity = parsed_quantity
        item.save(update_fields=["quantity"])
        cart = item.cart
        cart.updated_at = at
        cart.save(update_fields=["updated_at"])

    return build_cart_view(get_active_cart(buyer), at)


# trace: FR-023
def remove_item(user: User, *, cart_item_id: Any, at: datetime) -> CartView:
    """FR-023 カート明細削除 (the applied coupon stays applied)."""
    buyer = ensure_buyer(user)
    parsed_item_id = parse_int(cart_item_id)

    with transaction.atomic():
        item = (
            CartItem.objects.select_for_update()
            .select_related("cart")
            .filter(
                id=parsed_item_id,
                cart__buyer=buyer,
                cart__status=constants.CartStatus.ACTIVE,
            )
            .first()
            if parsed_item_id is not None
            else None
        )
        if item is None:
            raise AppError.not_found("指定したカート明細が見つかりません。")
        cart = item.cart
        item.delete()
        cart.updated_at = at
        cart.save(update_fields=["updated_at"])

    return build_cart_view(get_active_cart(buyer), at)


# trace: FR-024
def normalize_coupon_code(value: Any) -> str:
    """D-07-02: trim and upper-case the coupon code before judging."""
    return trim(value).upper()


# trace: FR-024
def apply_coupon(user: User, *, coupon_code: Any, at: datetime) -> CartView:
    """FR-024 クーポン適用 (BR-02 one coupon, BR-03 minimum, BR-04 period)."""
    buyer = ensure_buyer(user)

    code = normalize_coupon_code(coupon_code)
    if not _COUPON_CODE.match(code):
        raise AppError.validation(
            [
                AppError.field(
                    "coupon_code",
                    "クーポンコードは半角英大文字・数字・ハイフンで20文字以下で入力してください。",
                )
            ]
        )

    with transaction.atomic():
        cart = get_active_cart(buyer)
        if cart is None:
            raise AppError.business(
                errors.CART_EMPTY, message="カートに商品がないためクーポンを適用できません。"
            )
        # select_related() is not combined with select_for_update() here: the
        # coupon foreign key is nullable and PostgreSQL rejects FOR UPDATE on
        # the nullable side of an outer join.
        locked_cart = Cart.objects.select_for_update().get(pk=cart.pk)
        items = list(
            CartItem.objects.filter(cart=locked_cart).select_related("sku").order_by("added_at", "id")
        )
        if not items:
            raise AppError.business(
                errors.CART_EMPTY, message="カートに商品がないためクーポンを適用できません。"
            )
        if locked_cart.coupon_id is not None:
            raise AppError.business(
                errors.COUPON_ALREADY_APPLIED,
                context={"coupon_code": locked_cart.coupon.coupon_code},
            )

        coupon = Coupon.objects.filter(coupon_code=code).first()
        if coupon is None:
            raise AppError.business(errors.COUPON_NOT_FOUND)

        period = {
            "valid_from": to_iso(coupon.valid_from),
            "valid_to": to_iso(coupon.valid_to),
        }
        if at < coupon.valid_from:
            raise AppError.business(errors.COUPON_NOT_STARTED, context=period)
        if at > coupon.valid_to:
            raise AppError.business(errors.COUPON_EXPIRED, context=period)

        subtotal = sum(item.sku.price * item.quantity for item in items)
        if subtotal < coupon.min_purchase_amount:
            raise AppError.business(
                errors.COUPON_MIN_PURCHASE_NOT_MET,
                context={
                    "min_purchase_amount": coupon.min_purchase_amount,
                    "subtotal": subtotal,
                },
            )

        locked_cart.coupon = coupon
        locked_cart.updated_at = at
        locked_cart.save(update_fields=["coupon", "updated_at"])

    return build_cart_view(get_active_cart(buyer), at)


# trace: FR-025
def clear_coupon(user: User, at: datetime) -> CartView:
    """FR-025 クーポン解除 (succeeds even when no coupon is applied)."""
    buyer = ensure_buyer(user)
    with transaction.atomic():
        cart = get_or_create_active_cart(buyer, at)
        locked_cart = Cart.objects.select_for_update().get(pk=cart.pk)
        if locked_cart.coupon_id is not None:
            locked_cart.coupon = None
            locked_cart.updated_at = at
            locked_cart.save(update_fields=["coupon", "updated_at"])
    return build_cart_view(get_active_cart(buyer), at)
