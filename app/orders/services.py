# trace: FR-030, FR-031, FR-032, FR-033, FR-034, FR-041, FR-042, FR-043
# trace: FR-044, FR-045, FR-026, DR-010, DR-011, DR-012, DR-013, DR-014
# trace: IFR-001, NFR-SC-22, NFR-SC-24, NFR-PF-07
"""Order confirmation, payment, history / detail, cancellation and the
administrator order operations.

Concurrency (CMN-19, CMN-20, CMN-23): order confirmation locks the buyer
row and then the SKU rows in ascending id order; every state change
locks the order row first. So simultaneous requests give the same result
as sequential execution, stock never goes below zero and at most one
approved payment exists per order. Every update is one transaction;
nothing partial remains on failure (CMN-21) except the payment record of
a declined / failed payment, which is kept on purpose (FR-031).
"""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.db import DatabaseError, IntegrityError, transaction
from django.db.models import F, Sum

from accounts.access import require_admin, require_buyer
from cart import pricing
from cart.models import CartStatus
from cart.services import (
    CART_EMPTY,
    INSUFFICIENT_STOCK,
    QUANTITY_LIMIT_EXCEEDED,
    active_cart,
    cart_items,
    coupon_minimum_error,
    coupon_period_error,
)
from catalog.models import Sku
from core import clock, testhooks
from core.errors import BusinessError, FieldErrors, NotFound, PaymentServiceError
from core.logging import APP_LOGGER, log_event
from core.money import incl_tax
from core.pagination import paginate, parse_page
from core.text import parse_id, strip_ws
from orders.models import (
    Order,
    OrderItem,
    OrderNumberCounter,
    OrderStatus,
    OrderStatusHistory,
    PaymentRecord,
    PaymentResult,
    ShippingAddress,
)
from orders.prefectures import PREFECTURE_NAMES
from payments import gateway

ORDER_PAGE_SIZE = 20
ORDER_NOT_FOUND = "ORDER_NOT_FOUND"
INVALID_ORDER_STATUS = "INVALID_ORDER_STATUS"
PRODUCT_NOT_AVAILABLE = "PRODUCT_NOT_AVAILABLE"
PAYMENT_DECLINED = "PAYMENT_DECLINED"
MAX_QUANTITY_PER_SKU = 10
CANCELLABLE = (OrderStatus.CREATED, OrderStatus.PAID)
_POSTAL_RE = re.compile(r"[0-9]{7}|[0-9]{3}-[0-9]{4}")
_PHONE_RE = re.compile(r"[0-9-]+")
_ORDER_NUMBER_RE = re.compile(r"PO-[0-9]{8}")
_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_TRACKING_RE = re.compile(r"[A-Za-z0-9-]{1,30}")


# trace: FR-030
class SimulatedStorageFailure(DatabaseError):
    """Raised only by the NFR-OM-06 (3) test hook in the middle of order
    confirmation.
    """


# ----------------------------------------------------------------------
# Representations
# ----------------------------------------------------------------------

# trace: FR-033, FR-042
def status_label(status: str | None) -> str | None:
    return OrderStatus(status).label if status else None


# trace: FR-031, FR-034, FR-043, FR-044, FR-045
def invalid_status_error(order: Order, message_template: str) -> BusinessError:
    label = status_label(order.status)
    return BusinessError(message_template.format(status=label), code=INVALID_ORDER_STATUS,
                         context={"current_status": order.status})


# trace: FR-033, FR-042, NFR-SC-24
def order_detail(order: Order, for_admin: bool = False) -> dict:
    """Order detail of FR-033 6.18.5; with for_admin the FR-042 6.22.5
    items are added.
    """
    items = list(order.items.order_by("position", "pk"))
    history = list(order.status_history.order_by("changed_at", "pk"))
    address = order.shipping_address
    status = order.status
    data = {
        "order_id": order.pk,
        "order_number": order.order_number,
        "status": status,
        "ordered_at": clock.iso(order.ordered_at),
        "paid_at": clock.iso(order.paid_at),
        "shipped_at": clock.iso(order.shipped_at),
        "delivered_at": clock.iso(order.delivered_at),
        "cancelled_at": clock.iso(order.cancelled_at),
        "tracking_number": order.tracking_number,
        "items": [{
            "sku_id": item.sku_id,
            "sku": item.sku_code,
            "product_name": item.product_name,
            "spec_name": item.spec_name,
            "unit_price": item.unit_price,
            "unit_price_incl_tax": incl_tax(item.unit_price),
            "quantity": item.quantity,
            "line_total": item.line_total,
        } for item in items],
        "coupon": ({"code": order.coupon_code, "discount_type": order.discount_type,
                    "discount_value": order.discount_value} if order.coupon_code else None),
        "amounts": {
            "subtotal": order.subtotal,
            "discount_amount": order.discount_amount,
            "discounted_subtotal": order.discounted_subtotal,
            "shipping_fee": order.shipping_fee,
            "tax": order.tax,
            "total": order.total,
        },
        "shipping_address": {
            "recipient_name": address.recipient_name,
            "postal_code": address.postal_code,
            "prefecture_code": address.prefecture_code,
            "prefecture_name": PREFECTURE_NAMES.get(address.prefecture_code),
            "address1": address.address1,
            "address2": address.address2,
            "phone": address.phone,
        },
        "status_history": [],
        "can_pay": status == OrderStatus.CREATED,
        "can_cancel": status in CANCELLABLE,
    }
    for entry in history:
        row = {
            "from_status": entry.from_status,
            "to_status": entry.to_status,
            "changed_at": clock.iso(entry.changed_at),
            "actor_role": entry.actor_role,
        }
        if for_admin:
            row["actor_user_id"] = entry.actor_id
        data["status_history"].append(row)
    if for_admin:
        buyer = order.buyer
        data["buyer"] = {"user_id": buyer.pk, "email": buyer.email, "name": buyer.name}
        data["payments"] = [{
            "result": payment.result,
            "amount": payment.amount,
            "transaction_reference": payment.transaction_reference,
            "processed_at": clock.iso(payment.processed_at),
        } for payment in order.payments.order_by("processed_at", "pk")]
        data["can_ship"] = status == OrderStatus.PAID
        data["can_deliver"] = status == OrderStatus.SHIPPED
    return data


# trace: FR-030, FR-031, FR-034, FR-043, FR-044, FR-045, NFR-SC-22
def _record_history(order: Order, from_status: str | None, to_status: str, at, actor) -> None:
    OrderStatusHistory.objects.create(order=order, from_status=from_status, to_status=to_status,
                                      changed_at=at, actor=actor, actor_role=actor.role)


# trace: FR-033, FR-034, FR-031, NFR-SC-24
def _own_order(user, raw_order_id, lock: bool = False) -> Order:
    """Order of the logged-in buyer; others' orders are
    indistinguishable from missing ones (PRM-01).
    """
    order_id = parse_id(raw_order_id)
    order = None
    if order_id is not None:
        queryset = Order.objects.select_for_update() if lock else Order.objects
        order = queryset.filter(pk=order_id, buyer=user).first()
    if order is None:
        raise NotFound("指定した注文が見つかりません。", code=ORDER_NOT_FOUND)
    return order


# trace: FR-042, FR-043, FR-044, FR-045
def _any_order(raw_order_id, lock: bool = False) -> Order:
    order_id = parse_id(raw_order_id)
    order = None
    if order_id is not None:
        queryset = Order.objects.select_for_update() if lock else Order.objects
        order = queryset.filter(pk=order_id).first()
    if order is None:
        raise NotFound("指定した注文が見つかりません。", code=ORDER_NOT_FOUND)
    return order


# ----------------------------------------------------------------------
# FR-030 注文確定
# ----------------------------------------------------------------------

# trace: FR-030
def validate_shipping(data: dict) -> dict:
    """FR-030 input rules for the delivery address. All invalid fields
    are reported together.
    """
    errors = FieldErrors()

    def text(field):
        raw = data.get(field)
        return strip_ws(raw) if isinstance(raw, str) else ("" if raw is None else None)

    recipient = text("recipient_name")
    if not recipient:
        errors.add("recipient_name", "受取人氏名を入力してください。")
    elif len(recipient) > 50:
        errors.add("recipient_name", "受取人氏名は50文字以内で入力してください。")

    postal = text("postal_code")
    if not postal:
        errors.add("postal_code", "郵便番号を入力してください。")
    elif not _POSTAL_RE.fullmatch(postal):
        errors.add(
            "postal_code", "郵便番号は「1234567」または「123-4567」の形式で入力してください。"
        )

    prefecture = text("prefecture_code")
    if not prefecture:
        errors.add("prefecture_code", "都道府県を選択してください。")
    elif prefecture not in PREFECTURE_NAMES:
        errors.add("prefecture_code", "都道府県は47都道府県のいずれかを指定してください。")

    address1 = text("address1")
    if not address1:
        errors.add("address1", "住所1（市区町村・番地）を入力してください。")
    elif len(address1) > 100:
        errors.add("address1", "住所1（市区町村・番地）は100文字以内で入力してください。")

    address2 = text("address2")
    if address2 is None:
        errors.add("address2", "住所2（建物名・部屋番号）は文字列で入力してください。")
    elif len(address2) > 100:
        errors.add("address2", "住所2（建物名・部屋番号）は100文字以内で入力してください。")

    phone = text("phone")
    if not phone:
        errors.add("phone", "電話番号を入力してください。")
    elif not _PHONE_RE.fullmatch(phone) or len(phone.replace("-", "")) not in (10, 11):
        errors.add(
            "phone", "電話番号は半角数字（ハイフン可）で、数字10桁または11桁で入力してください。"
        )

    errors.raise_if_any()
    return {
        "recipient_name": recipient,
        "postal_code": postal.replace("-", ""),
        "prefecture_code": prefecture,
        "address1": address1,
        "address2": address2 or None,
        "phone": phone.replace("-", ""),
    }


# trace: FR-030
def _next_order_number() -> str:
    try:
        counter = OrderNumberCounter.objects.select_for_update().get(name="order")
    except OrderNumberCounter.DoesNotExist:
        try:
            with transaction.atomic():
                OrderNumberCounter.objects.create(name="order", last_value=0)
        except IntegrityError:
            pass
        counter = OrderNumberCounter.objects.select_for_update().get(name="order")
    counter.last_value += 1
    counter.save(update_fields=["last_value"])
    return f"PO-{counter.last_value:08d}"


# trace: FR-030
def _coupon_unusable_message(coupon, reason: str, subtotal: int) -> str:
    if reason == pricing.REASON_BELOW_MINIMUM:
        detail = (f"最低購入金額に達していません。最低購入金額：{coupon.min_purchase_amount:,}円、"
                  f"現在の小計：{subtotal:,}円")
    else:
        valid_from = clock.to_jst(coupon.valid_from)
        valid_to = clock.to_jst(coupon.valid_to)
        span = f"{valid_from:%Y/%m/%d %H:%M}〜{valid_to:%Y/%m/%d %H:%M}"
        head = (
            "有効期間の開始前です"
            if reason == pricing.REASON_NOT_YET_VALID
            else "有効期間が終了しています"
        )
        detail = f"{head}。有効期間：{span}"
    return (
        f"適用中のクーポンは利用できません（{detail}）。"
        "カートでクーポンを解除するか、条件を満たしてから注文してください。"
    )


# trace: FR-030, FR-026, NFR-PF-07
def place_order(user, data: dict) -> dict:
    """FR-030: re-check everything at confirmation time and reserve
    stock for all items at once.
    """
    require_buyer(user)
    shipping = validate_shipping(data)
    confirmed_at = clock.now()
    with transaction.atomic():
        get_user_model().objects.select_for_update().filter(pk=user.pk).first()
        cart = active_cart(user)
        items = cart_items(cart)
        if not items:
            raise BusinessError("カートに商品がないため注文を確定できません。", code=CART_EMPTY)

        unpublished = [item for item in items if not item.sku.product.is_published]
        if unpublished:
            raise BusinessError(
                "販売を終了した商品がカートに含まれています。カートから削除してください。",
                code=PRODUCT_NOT_AVAILABLE,
                context={
                    "sku_ids": [item.sku_id for item in unpublished],
                    "items": [
                        {
                            "sku_id": item.sku_id,
                            "sku": item.sku.sku,
                            "product_name": item.sku.product.name,
                            "spec_name": item.sku.spec_name,
                        }
                        for item in unpublished
                    ],
                },
            )

        over = next((item for item in items if item.quantity > MAX_QUANTITY_PER_SKU), None)
        if over is not None:
            raise BusinessError(
                f"同じ規格は1注文につき{MAX_QUANTITY_PER_SKU}個までです（対象：{over.sku.product.name}（{over.sku.spec_name}）、"
                f"カート内数量：{over.quantity}個）。カートで数量を変更してください。",
                code=QUANTITY_LIMIT_EXCEEDED,
                context={"sku_id": over.sku_id, "max_quantity": MAX_QUANTITY_PER_SKU,
                         "current_quantity": over.quantity, "requested_quantity": over.quantity},
            )

        locked = {sku.pk: sku for sku in Sku.objects.select_for_update()
                  .filter(pk__in=[item.sku_id for item in items]).order_by("pk")}
        lines = [(locked[item.sku_id].price, item.quantity) for item in items]
        subtotal = sum(price * quantity for price, quantity in lines)
        coupon = cart.coupon
        if coupon is not None:
            reason = pricing.period_reason(coupon, confirmed_at)
            if reason is not None:
                error = coupon_period_error(coupon, reason)
                error.message = _coupon_unusable_message(coupon, reason, subtotal)
                raise error
            if subtotal < coupon.min_purchase_amount:
                error = coupon_minimum_error(coupon, subtotal)
                error.message = _coupon_unusable_message(
                    coupon, pricing.REASON_BELOW_MINIMUM, subtotal
                )
                raise error

        shortages = [item for item in items if item.quantity > locked[item.sku_id].stock_quantity]
        if shortages:
            raise BusinessError(
                "在庫が不足している商品があります。カートで数量を変更してください。",
                code=INSUFFICIENT_STOCK,
                context={
                    "items": [
                        {
                            "sku_id": item.sku_id,
                            "sku": locked[item.sku_id].sku,
                            "requested_quantity": item.quantity,
                            "stock_quantity": locked[item.sku_id].stock_quantity,
                        }
                        for item in shortages
                    ]
                },
            )

        for item in items:
            Sku.objects.filter(pk=item.sku_id).update(
                stock_quantity=F("stock_quantity") - item.quantity, updated_at=confirmed_at)

        amounts = pricing.calculate(lines, coupon, confirmed_at)
        order = Order.objects.create(
            order_number=_next_order_number(),
            buyer=user,
            status=OrderStatus.CREATED,
            coupon=coupon,
            coupon_code=coupon.code if coupon else None,
            discount_type=coupon.discount_type if coupon else None,
            discount_value=coupon.discount_value if coupon else None,
            subtotal=amounts.subtotal,
            discount_amount=amounts.discount_amount,
            discounted_subtotal=amounts.discounted_subtotal,
            shipping_fee=amounts.shipping_fee,
            tax=amounts.tax,
            total=amounts.total,
            ordered_at=confirmed_at,
        )
        if testhooks.order_placement_failure():
            raise SimulatedStorageFailure("injected failure during order confirmation")
        for position, item in enumerate(items, start=1):
            sku = locked[item.sku_id]
            OrderItem.objects.create(
                order=order,
                sku=sku,
                sku_code=sku.sku,
                product_name=sku.product.name,
                spec_name=sku.spec_name,
                unit_price=sku.price,
                quantity=item.quantity,
                line_total=sku.price * item.quantity,
                position=position,
            )
        ShippingAddress.objects.create(order=order, **shipping)
        _record_history(order, None, OrderStatus.CREATED, confirmed_at, user)
        cart.status = CartStatus.ORDERED
        cart.ordered_at = confirmed_at
        cart.updated_at = confirmed_at
        cart.save(update_fields=["status", "ordered_at", "updated_at"])
        detail = order_detail(order)
    log_event(APP_LOGGER, "order_confirm", result="success", order_number=order.order_number)
    return detail


# ----------------------------------------------------------------------
# FR-031 支払（模擬決済）
# ----------------------------------------------------------------------

# trace: FR-031
def parse_instruction(raw, errors: FieldErrors) -> str:
    if raw is None:
        return gateway.INSTRUCTION_APPROVE
    value = strip_ws(raw) if isinstance(raw, str) else None
    if value == "":
        return gateway.INSTRUCTION_APPROVE
    if value not in (gateway.INSTRUCTION_APPROVE, gateway.INSTRUCTION_DECLINE):
        errors.add(
            "instruction",
            "模擬決済の結果は approve（承認）または decline（否認）を指定してください。",
        )
        return gateway.INSTRUCTION_APPROVE
    return value


# trace: FR-031, IFR-001
def pay_order(user, raw_order_id, data: dict) -> dict:
    """FR-031: one request to the payment mock; approval marks the order
    paid.
    """
    require_buyer(user)
    errors = FieldErrors()
    instruction = parse_instruction(data.get("instruction"), errors)
    errors.raise_if_any()

    failure = None
    with transaction.atomic():
        order = _own_order(user, raw_order_id, lock=True)
        if order.status != OrderStatus.CREATED:
            raise invalid_status_error(order, "この注文は支払できません（現在の状態：{status}）。")
        outcome = gateway.request_payment(gateway.PaymentRequest(
            order_number=order.order_number, amount=order.total, currency=gateway.CURRENCY_JPY,
            instruction=instruction))
        if outcome.result == gateway.APPROVED:
            paid_at = clock.now()
            PaymentRecord.objects.create(
                order=order,
                result=PaymentResult.APPROVED,
                amount=order.total,
                transaction_reference=outcome.transaction_reference,
                processed_at=outcome.processed_at,
            )
            order.status = OrderStatus.PAID
            order.paid_at = paid_at
            order.save(update_fields=["status", "paid_at"])
            _record_history(order, OrderStatus.CREATED, OrderStatus.PAID, paid_at, user)
            detail = order_detail(order)
        else:
            result = (
                PaymentResult.DECLINED
                if outcome.result == gateway.DECLINED
                else PaymentResult.ERROR
            )
            processed_at = (
                outcome.processed_at if result == PaymentResult.DECLINED else clock.now()
            )
            PaymentRecord.objects.create(order=order, result=result, amount=order.total,
                                         transaction_reference=None, processed_at=processed_at)
            failure = result
    log_event(APP_LOGGER, "payment", result=failure or "approved", order_number=order.order_number)
    if failure == PaymentResult.DECLINED:
        raise BusinessError(
            "決済が承認されませんでした。お支払いは完了していません。注文は注文受付のままです。再度お支払いいただけます。",
            code=PAYMENT_DECLINED,
        )
    if failure == PaymentResult.ERROR:
        raise PaymentServiceError()
    return detail


# ----------------------------------------------------------------------
# FR-032 / FR-033 購入者の照会
# ----------------------------------------------------------------------

# trace: FR-032
def list_my_orders(user, params) -> dict:
    """FR-032: the buyer's own orders, newest first (ties: order number
    descending), 20 per page.
    """
    require_buyer(user)
    errors = FieldErrors()
    page = parse_page(params.get("page"), errors)
    errors.raise_if_any()
    queryset = (Order.objects.filter(buyer=user).annotate(total_quantity=Sum("items__quantity"))
                .order_by("-ordered_at", "-order_number"))
    orders, meta = paginate(queryset, page, ORDER_PAGE_SIZE)
    results = [{
        "order_id": order.pk,
        "order_number": order.order_number,
        "ordered_at": clock.iso(order.ordered_at),
        "status": order.status,
        "total": order.total,
        "total_quantity": order.total_quantity or 0,
    } for order in orders]
    return {"results": results, **meta}


# trace: FR-033
def get_my_order(user, raw_order_id) -> dict:
    """FR-033: payment records and actor user ids are not included
    (MSG-04).
    """
    require_buyer(user)
    return order_detail(_own_order(user, raw_order_id))


# ----------------------------------------------------------------------
# FR-034 / FR-045 キャンセル
# ----------------------------------------------------------------------

# trace: FR-034, FR-045
def _cancel(order: Order, actor, now) -> None:
    previous = order.status
    order.status = OrderStatus.CANCELLED
    order.cancelled_at = now
    order.save(update_fields=["status", "cancelled_at"])
    for item in order.items.order_by("sku_id"):
        Sku.objects.filter(pk=item.sku_id).update(
            stock_quantity=F("stock_quantity") + item.quantity, updated_at=now
        )
    _record_history(order, previous, OrderStatus.CANCELLED, now, actor)


# trace: FR-034
def cancel_my_order(user, raw_order_id) -> dict:
    """FR-034: cancel an own order in 注文受付 / 支払済 and return every
    item quantity to stock once.
    """
    require_buyer(user)
    with transaction.atomic():
        order = _own_order(user, raw_order_id, lock=True)
        if order.status not in CANCELLABLE:
            raise invalid_status_error(
                order, "この注文はキャンセルできません（現在の状態：{status}）。"
            )
        _cancel(order, user, clock.now())
        detail = order_detail(order)
    log_event(
        APP_LOGGER,
        "order_cancel",
        result="success",
        order_number=order.order_number,
        actor_role="buyer",
    )
    return detail


# ----------------------------------------------------------------------
# FR-041〜FR-045 管理者
# ----------------------------------------------------------------------

# trace: FR-041
def _parse_day(raw, field: str, errors: FieldErrors) -> date | None:
    value = strip_ws(raw) if isinstance(raw, str) else ("" if raw is None else None)
    if value == "":
        return None
    if value is None or not _DATE_RE.fullmatch(value):
        errors.add(field, "日付を正しく入力してください（例：2027-04-01）。")
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        errors.add(field, "日付を正しく入力してください（例：2027-04-01）。")
        return None


# trace: FR-041
def admin_search_orders(user, params, statuses: list | None = None) -> dict:
    """FR-041: all buyers' orders; conditions are combined with AND,
    statuses with OR.
    """
    require_admin(user)
    errors = FieldErrors()
    raw_number = params.get("order_number")
    order_number = strip_ws(raw_number) if isinstance(raw_number, str) else ""
    if order_number and not _ORDER_NUMBER_RE.fullmatch(order_number):
        errors.add("order_number", "注文番号は「PO-」と数字8桁で入力してください。")
    selected: list[str] = []
    for raw_status in statuses or []:
        value = strip_ws(raw_status) if isinstance(raw_status, str) else raw_status
        if value in (None, ""):
            continue
        if value not in OrderStatus.values:
            errors.add(
                "status",
                "注文状態は注文受付・支払済・出荷済・配達完了・キャンセル済のいずれかを指定してください。",
            )
            break
        if value not in selected:
            selected.append(value)
    ordered_from = _parse_day(params.get("ordered_from"), "ordered_from", errors)
    ordered_to = _parse_day(params.get("ordered_to"), "ordered_to", errors)
    if ordered_from and ordered_to and ordered_from > ordered_to:
        errors.add(
            "ordered_from", "注文日（開始）には注文日（終了）以前の日付を指定してください。"
        )
    raw_email = params.get("buyer_email")
    buyer_email = strip_ws(raw_email) if isinstance(raw_email, str) else ""
    if len(buyer_email) > 254:
        errors.add("buyer_email", "購入者のメールアドレスは254文字以内で入力してください。")
    page = parse_page(params.get("page"), errors)
    errors.raise_if_any()

    queryset = Order.objects.select_related("buyer").annotate(
        total_quantity=Sum("items__quantity")
    )
    if order_number:
        queryset = queryset.filter(order_number=order_number)
    if selected:
        queryset = queryset.filter(status__in=selected)
    if ordered_from:
        queryset = queryset.filter(
            ordered_at__gte=datetime.combine(ordered_from, time.min, tzinfo=clock.JST)
        )
    if ordered_to:
        queryset = queryset.filter(
            ordered_at__lt=datetime.combine(
                ordered_to + timedelta(days=1), time.min, tzinfo=clock.JST
            )
        )
    if buyer_email:
        queryset = queryset.filter(buyer__email__icontains=buyer_email)
    queryset = queryset.order_by("-ordered_at", "-order_number")

    orders, meta = paginate(queryset, page, ORDER_PAGE_SIZE)
    results = [{
        "order_id": order.pk,
        "order_number": order.order_number,
        "ordered_at": clock.iso(order.ordered_at),
        "buyer_email": order.buyer.email,
        "buyer_name": order.buyer.name,
        "status": order.status,
        "total": order.total,
        "total_quantity": order.total_quantity or 0,
    } for order in orders]
    return {"results": results, **meta, "filters": {
        "order_number": order_number, "status": selected,
        "ordered_from": ordered_from.isoformat() if ordered_from else "",
        "ordered_to": ordered_to.isoformat() if ordered_to else "", "buyer_email": buyer_email,
    }}


# trace: FR-042
def admin_get_order(user, raw_order_id) -> dict:
    require_admin(user)
    return order_detail(_any_order(raw_order_id), for_admin=True)


# trace: FR-043
def admin_ship(user, raw_order_id, data: dict) -> dict:
    """FR-043: 支払済 -> 出荷済 with an optional tracking number."""
    require_admin(user)
    errors = FieldErrors()
    raw = data.get("tracking_number")
    tracking = strip_ws(raw) if isinstance(raw, str) else ("" if raw is None else None)
    if tracking is None or (tracking and not _TRACKING_RE.fullmatch(tracking)):
        errors.add(
            "tracking_number", "配送伝票番号は英数字とハイフンの30文字以内で入力してください。"
        )
    errors.raise_if_any()
    with transaction.atomic():
        order = _any_order(raw_order_id, lock=True)
        if order.status != OrderStatus.PAID:
            raise invalid_status_error(
                order,
                "この注文は出荷登録できません。出荷登録できるのは支払済の注文に限ります（現在の状態：{status}）。",
            )
        now = clock.now()
        order.status = OrderStatus.SHIPPED
        order.shipped_at = now
        order.tracking_number = tracking or None
        order.save(update_fields=["status", "shipped_at", "tracking_number"])
        _record_history(order, OrderStatus.PAID, OrderStatus.SHIPPED, now, user)
        detail = order_detail(order, for_admin=True)
    log_event(APP_LOGGER, "order_ship", result="success", order_number=order.order_number)
    return detail


# trace: FR-044
def admin_deliver(user, raw_order_id) -> dict:
    """FR-044: 出荷済 -> 配達完了."""
    require_admin(user)
    with transaction.atomic():
        order = _any_order(raw_order_id, lock=True)
        if order.status != OrderStatus.SHIPPED:
            raise invalid_status_error(
                order,
                "この注文は配達完了登録できません。配達完了を登録できるのは出荷済の注文に限ります（現在の状態：{status}）。",
            )
        now = clock.now()
        order.status = OrderStatus.DELIVERED
        order.delivered_at = now
        order.save(update_fields=["status", "delivered_at"])
        _record_history(order, OrderStatus.SHIPPED, OrderStatus.DELIVERED, now, user)
        detail = order_detail(order, for_admin=True)
    log_event(APP_LOGGER, "order_deliver", result="success", order_number=order.order_number)
    return detail


# trace: FR-045
def admin_cancel(user, raw_order_id) -> dict:
    """FR-045: same rule as FR-034 for any buyer's order; the actor is
    recorded as 管理者.
    """
    require_admin(user)
    with transaction.atomic():
        order = _any_order(raw_order_id, lock=True)
        if order.status not in CANCELLABLE:
            raise invalid_status_error(
                order,
                "この注文はキャンセルできません。キャンセルできるのは注文受付・支払済の注文に限ります（現在の状態：{status}）。",
            )
        _cancel(order, user, clock.now())
        detail = order_detail(order, for_admin=True)
    log_event(
        APP_LOGGER,
        "order_cancel",
        result="success",
        order_number=order.order_number,
        actor_role="admin",
    )
    return detail
