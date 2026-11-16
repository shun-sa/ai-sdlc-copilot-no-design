# trace: FR-026, FR-030, FR-031, FR-032, FR-033, FR-034, FR-042, FR-045, NFR-PF-07, NFR-PF-08, NFR-SC-04
# trace: NFR-US-10
"""Buyer order services.

FR-030 注文確定 / FR-031 支払（模擬決済） / FR-032 注文履歴一覧照会 /
FR-033 注文詳細照会 / FR-034 注文キャンセル.

Stock is allocated for every order line at once at confirmation time and never
drops below zero (BR-10, BR-11); amounts are fixed with the prices valid at
confirmation time (BR-19); the quantity limit, the coupon conditions and the
stock are re-evaluated at confirmation time (BR-18).
"""

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from django.db import transaction
from django.db.models import Sum

from core import constants, errors, pricing
from core.errors import AppError
from core.models import (
    Cart,
    CartItem,
    Order,
    OrderItem,
    OrderNumberSequence,
    OrderStatusHistory,
    PaymentRecord,
    ShippingAddress,
    Sku,
    User,
)
from core.services import payment_gateway
from core.services.authorization import ensure_buyer
from core.services.common import Page, paginate, parse_int, parse_page, to_iso, trim

# Half width ASCII digits only (CMN-15, D-12-03: 郵便番号は半角数字7桁).
_POSTAL_CODE = re.compile(r"^([0-9]{7}|[0-9]{3}-[0-9]{4})$")
_PHONE_NUMBER = re.compile(r"^[0-9-]+$")


# trace: FR-030
@dataclass(frozen=True)
class ShippingInput:
    """Validated 配送先 (D-12) ready to be stored."""

    recipient_name: str
    postal_code: str
    prefecture_code: str
    address1: str
    address2: str
    phone_number: str


# trace: FR-030
def validate_shipping(data: dict[str, Any]) -> ShippingInput:
    """FR-030 step 3: validate every shipping field and report all problems."""
    details: list[dict[str, str]] = []

    recipient_name = trim(data.get("recipient_name"))
    if not recipient_name:
        details.append(AppError.field("recipient_name", "受取人氏名を入力してください。"))
    elif len(recipient_name) > 50:
        details.append(AppError.field("recipient_name", "受取人氏名は50文字以下で入力してください。"))

    postal_raw = trim(data.get("postal_code"))
    postal_code = ""
    if not postal_raw:
        details.append(AppError.field("postal_code", "郵便番号を入力してください。"))
    elif not _POSTAL_CODE.match(postal_raw):
        details.append(
            AppError.field("postal_code", "郵便番号は半角数字7桁（123-4567 も可）で入力してください。")
        )
    else:
        postal_code = postal_raw.replace("-", "")

    prefecture_code = trim(data.get("prefecture_code"))
    if not prefecture_code:
        details.append(AppError.field("prefecture_code", "都道府県を選択してください。"))
    elif prefecture_code not in constants.PREFECTURES:
        details.append(AppError.field("prefecture_code", "都道府県の指定が正しくありません。"))

    address1 = trim(data.get("address1"))
    if not address1:
        details.append(AppError.field("address1", "市区町村・番地を入力してください。"))
    elif len(address1) > 100:
        details.append(AppError.field("address1", "市区町村・番地は100文字以下で入力してください。"))

    address2 = trim(data.get("address2"))
    if len(address2) > 100:
        details.append(AppError.field("address2", "建物名・部屋番号は100文字以下で入力してください。"))

    phone_raw = trim(data.get("phone_number"))
    phone_number = ""
    if not phone_raw:
        details.append(AppError.field("phone_number", "電話番号を入力してください。"))
    elif not _PHONE_NUMBER.match(phone_raw):
        details.append(AppError.field("phone_number", "電話番号は半角数字とハイフンで入力してください。"))
    else:
        digits = phone_raw.replace("-", "")
        if len(digits) not in (10, 11):
            details.append(AppError.field("phone_number", "電話番号は半角数字10桁または11桁で入力してください。"))
        else:
            phone_number = digits

    if details:
        raise AppError.validation(details)

    return ShippingInput(
        recipient_name=recipient_name,
        postal_code=postal_code,
        prefecture_code=prefecture_code,
        address1=address1,
        address2=address2,
        phone_number=phone_number,
    )


# trace: FR-030
def allocate_order_number() -> str:
    """D-10-02 注文番号: PO- + 8 digits, increasing, gaps allowed."""
    OrderNumberSequence.objects.get_or_create(pk=1, defaults={"next_value": 1})
    sequence = OrderNumberSequence.objects.select_for_update().get(pk=1)
    value = sequence.next_value
    sequence.next_value = value + 1
    sequence.save(update_fields=["next_value"])
    return f"{constants.ORDER_NUMBER_PREFIX}{value:0{constants.ORDER_NUMBER_DIGITS}d}"


# trace: FR-030, FR-031, FR-034
def record_status_change(
    order: Order, from_status: str, to_status: str, actor: User, at: datetime
) -> OrderStatusHistory:
    """CMN-26: one 注文状態履歴 row for every transition."""
    return OrderStatusHistory.objects.create(
        order=order,
        from_status=from_status,
        to_status=to_status,
        changed_at=at,
        actor=actor,
        actor_role=actor.role,
    )


# trace: FR-030, NFR-PF-07
def place_order(user: User, shipping_data: dict[str, Any], at: datetime) -> Order:
    """FR-030 注文確定."""
    buyer = ensure_buyer(user)
    shipping = validate_shipping(shipping_data)

    with transaction.atomic():
        cart = (
            Cart.objects.select_for_update()
            .filter(buyer=buyer, status=constants.CartStatus.ACTIVE)
            .first()
        )
        if cart is None:
            raise AppError.business(
                errors.CART_EMPTY, message="カートに商品がないため注文を確定できません。"
            )

        items = list(
            CartItem.objects.filter(cart=cart)
            .select_related("sku", "sku__product")
            .order_by("added_at", "id")
        )
        if not items:
            raise AppError.business(
                errors.CART_EMPTY, message="カートに商品がないため注文を確定できません。"
            )

        unavailable = [item.sku_id for item in items if not item.sku.product.is_published]
        if unavailable:
            raise AppError.business(
                errors.PRODUCT_UNAVAILABLE, context={"sku_ids": unavailable}
            )

        for item in items:
            if item.quantity > constants.MAX_QUANTITY_PER_SKU:
                raise AppError.business(
                    errors.QUANTITY_LIMIT_EXCEEDED,
                    context={
                        "sku_id": item.sku_id,
                        "max_quantity": constants.MAX_QUANTITY_PER_SKU,
                        "current_quantity": item.quantity,
                        "requested_quantity": item.quantity,
                    },
                )

        # Lock every SKU in a stable order to keep concurrent confirmations serial.
        locked_skus = {
            sku.id: sku
            for sku in Sku.objects.select_for_update()
            .filter(id__in=[item.sku_id for item in items])
            .order_by("id")
        }

        subtotal = sum(locked_skus[item.sku_id].price * item.quantity for item in items)
        coupon = cart.coupon
        if coupon is not None:
            period = {
                "valid_from": to_iso(coupon.valid_from),
                "valid_to": to_iso(coupon.valid_to),
            }
            if at < coupon.valid_from:
                raise AppError.business(errors.COUPON_NOT_STARTED, context=period)
            if at > coupon.valid_to:
                raise AppError.business(errors.COUPON_EXPIRED, context=period)
            if subtotal < coupon.min_purchase_amount:
                raise AppError.business(
                    errors.COUPON_MIN_PURCHASE_NOT_MET,
                    context={
                        "min_purchase_amount": coupon.min_purchase_amount,
                        "subtotal": subtotal,
                    },
                )

        shortages = [
            {
                "sku_id": item.sku_id,
                "sku": locked_skus[item.sku_id].sku,
                "requested_quantity": item.quantity,
                "stock_quantity": locked_skus[item.sku_id].stock_quantity,
            }
            for item in items
            if item.quantity > locked_skus[item.sku_id].stock_quantity
        ]
        if shortages:
            raise AppError.business(errors.OUT_OF_STOCK, context={"shortages": shortages})

        for item in items:
            sku = locked_skus[item.sku_id]
            sku.stock_quantity -= item.quantity
            sku.updated_at = at
            sku.save(update_fields=["stock_quantity", "updated_at"])

        terms = pricing.terms_from_coupon(coupon) if coupon is not None else None
        amounts = pricing.calculate(
            [(locked_skus[item.sku_id].price, item.quantity) for item in items], terms, at
        )

        order = Order.objects.create(
            order_number=allocate_order_number(),
            buyer=buyer,
            status=constants.OrderStatus.CREATED,
            coupon=coupon,
            coupon_code=coupon.coupon_code if coupon else "",
            discount_type=coupon.discount_type if coupon else "",
            discount_value=coupon.discount_value if coupon else None,
            subtotal=amounts.subtotal,
            discount_amount=amounts.discount_amount,
            discounted_subtotal=amounts.discounted_subtotal,
            shipping_fee=amounts.shipping_fee,
            tax_amount=amounts.tax_amount,
            total_amount=amounts.total_amount,
            ordered_at=at,
        )

        OrderItem.objects.bulk_create(
            [
                OrderItem(
                    order=order,
                    sku=locked_skus[item.sku_id],
                    position=position,
                    sku_code=locked_skus[item.sku_id].sku,
                    product_name=item.sku.product.product_name,
                    variant_name=locked_skus[item.sku_id].variant_name,
                    unit_price=locked_skus[item.sku_id].price,
                    quantity=item.quantity,
                    line_amount=locked_skus[item.sku_id].price * item.quantity,
                )
                for position, item in enumerate(items, start=1)
            ]
        )

        ShippingAddress.objects.create(
            order=order,
            recipient_name=shipping.recipient_name,
            postal_code=shipping.postal_code,
            prefecture_code=shipping.prefecture_code,
            address1=shipping.address1,
            address2=shipping.address2,
            phone_number=shipping.phone_number,
        )

        record_status_change(order, "", constants.OrderStatus.CREATED, buyer, at)

        cart.status = constants.CartStatus.ORDERED
        cart.ordered_at = at
        cart.updated_at = at
        cart.save(update_fields=["status", "ordered_at", "updated_at"])

    return load_order(order.id)


# trace: FR-033, FR-042
def load_order(order_id: int) -> Order:
    """Load an order with everything needed for the detail representation."""
    return annotate_display_prices(
        Order.objects.select_related("buyer", "shipping_address", "coupon")
        .prefetch_related("items", "status_history", "payments")
        .get(id=order_id)
    )


# trace: FR-026, FR-033, FR-042
def annotate_display_prices(order: Order) -> Order:
    """Attach the tax-included unit price of each line to the order.

    SCR-010-V09 / SCR-103-V06 show the unit price in the UI-25 form (tax
    included first, tax excluded next). The tax is calculated by
    ``core.pricing`` (BR-08, NFR-LG-02); no screen or template computes it
    (FR-026, FCN-09).
    """
    for item in order.items.all():
        item.unit_price_incl_tax = pricing.tax_included_price(item.unit_price)
    return order


# trace: FR-031
def pay_order(user: User, *, order_id: Any, instruction: Any = None, at: datetime) -> Order:
    """FR-031 支払（模擬決済）: approve -> paid, decline/error -> stays created."""
    buyer = ensure_buyer(user)

    raw_instruction = trim(instruction) or constants.PaymentInstruction.APPROVE
    if raw_instruction not in constants.PaymentInstruction.values:
        raise AppError.validation(
            [AppError.field("instruction", "模擬決済指示は approve または decline で指定してください。")]
        )

    parsed_order_id = parse_int(order_id)
    outcome: str | None = None

    with transaction.atomic():
        order = (
            Order.objects.select_for_update().filter(id=parsed_order_id, buyer=buyer).first()
            if parsed_order_id is not None
            else None
        )
        if order is None:
            raise AppError.not_found("指定した注文が見つかりません。")
        if order.status != constants.OrderStatus.CREATED:
            raise AppError.business(
                errors.ORDER_STATE_INVALID,
                message="現在の注文状態では支払えません。",
                context={"order_status": order.status},
            )

        request = payment_gateway.PaymentRequest(
            order_number=order.order_number,
            amount=order.total_amount,
            currency=constants.PAYMENT_CURRENCY,
            instruction=raw_instruction,
        )
        try:
            response = payment_gateway.request_payment(request)
        except payment_gateway.PaymentUnavailableError:
            PaymentRecord.objects.create(
                order=order,
                result=constants.PaymentResult.ERROR,
                amount=order.total_amount,
                transaction_reference="",
                processed_at=at,
            )
            outcome = constants.PaymentResult.ERROR
        else:
            if response.result == constants.PaymentResult.APPROVED:
                PaymentRecord.objects.create(
                    order=order,
                    result=constants.PaymentResult.APPROVED,
                    amount=order.total_amount,
                    transaction_reference=response.transaction_reference or "",
                    processed_at=response.processed_at,
                )
                order.status = constants.OrderStatus.PAID
                order.paid_at = at
                order.save(update_fields=["status", "paid_at"])
                record_status_change(
                    order, constants.OrderStatus.CREATED, constants.OrderStatus.PAID, buyer, at
                )
                outcome = constants.PaymentResult.APPROVED
            else:
                PaymentRecord.objects.create(
                    order=order,
                    result=constants.PaymentResult.DECLINED,
                    amount=order.total_amount,
                    transaction_reference="",
                    processed_at=response.processed_at,
                )
                outcome = constants.PaymentResult.DECLINED

    # The declined / error payment record stays (CMN-21) and is committed above.
    if outcome == constants.PaymentResult.DECLINED:
        raise AppError.business(errors.PAYMENT_DECLINED)
    if outcome == constants.PaymentResult.ERROR:
        raise AppError.business(errors.PAYMENT_SERVICE_ERROR)
    return load_order(order.id)


# trace: FR-032, NFR-PF-08
def list_orders(user: User, *, page: Any = None) -> Page:
    """FR-032 注文履歴一覧照会 (own orders, newest first, 20 per page)."""
    buyer = ensure_buyer(user)
    page_number = parse_page(page)
    if page_number is None:
        raise AppError.validation(
            [AppError.field("page", "ページ番号は1以上の整数で指定してください。")]
        )
    queryset = (
        Order.objects.filter(buyer=buyer)
        .annotate(item_quantity=Sum("items__quantity"))
        .order_by("-ordered_at", "-order_number")
    )
    return paginate(queryset, page_number, constants.PAGE_SIZE_DEFAULT)


# trace: FR-033
def get_order(user: User, *, order_id: Any) -> Order:
    """FR-033 注文詳細照会（購入者）: other buyers' orders look non-existent."""
    buyer = ensure_buyer(user)
    parsed_order_id = parse_int(order_id)
    order = (
        Order.objects.select_related("buyer", "shipping_address", "coupon")
        .prefetch_related("items", "status_history")
        .filter(id=parsed_order_id, buyer=buyer)
        .first()
        if parsed_order_id is not None
        else None
    )
    if order is None:
        raise AppError.not_found("指定した注文が見つかりません。")
    return annotate_display_prices(order)


# trace: FR-034, FR-045
def cancel_order_internal(order: Order, actor: User, at: datetime) -> None:
    """Shared cancellation: state check, stock restore, history (BR-13, BR-14)."""
    if order.status not in (constants.OrderStatus.CREATED, constants.OrderStatus.PAID):
        raise AppError.business(
            errors.ORDER_STATE_INVALID,
            message="現在の注文状態ではキャンセルできません。",
            context={"order_status": order.status},
        )

    previous_status = order.status
    items = list(OrderItem.objects.filter(order=order).order_by("position", "id"))
    locked_skus = {
        sku.id: sku
        for sku in Sku.objects.select_for_update()
        .filter(id__in=[item.sku_id for item in items])
        .order_by("id")
    }
    for item in items:
        sku = locked_skus[item.sku_id]
        sku.stock_quantity += item.quantity
        sku.updated_at = at
        sku.save(update_fields=["stock_quantity", "updated_at"])

    order.status = constants.OrderStatus.CANCELLED
    order.cancelled_at = at
    order.save(update_fields=["status", "cancelled_at"])
    record_status_change(order, previous_status, constants.OrderStatus.CANCELLED, actor, at)


# trace: FR-034
def cancel_order(user: User, *, order_id: Any, at: datetime) -> Order:
    """FR-034 注文キャンセル（購入者）."""
    buyer = ensure_buyer(user)
    parsed_order_id = parse_int(order_id)

    with transaction.atomic():
        order = (
            Order.objects.select_for_update().filter(id=parsed_order_id, buyer=buyer).first()
            if parsed_order_id is not None
            else None
        )
        if order is None:
            raise AppError.not_found("指定した注文が見つかりません。")
        cancel_order_internal(order, buyer, at)

    return load_order(order.id)
