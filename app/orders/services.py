# trace: FR-026, FR-030, FR-031, FR-032, FR-033, FR-034, FR-043, FR-044, FR-045, DR-010, DR-011, DR-012, NFR-PF-08
# trace: DR-013, DR-014, IFR-001, NFR-OM-06, NFR-PF-07, NFR-SC-03, NFR-LG-09
"""Order business rules: confirmation (FR-030), payment (FR-031), buyer queries (FR-032, FR-033), cancellation
(FR-034, FR-045), shipping (FR-043) and delivery (FR-044).

Consistency (CMN-19..CMN-23, NFR-PF-07): each operation is one transaction; rows are locked with
SELECT ... FOR UPDATE (cart -> stock units in id order -> number counter for confirmation; order -> stock units for
cancellation) so that concurrent requests give the same result as sequential execution and stock never goes
below zero. Failures leave no partial change (CMN-21) except the payment records of declines / link errors.
"""

import re

from django.db import transaction
from django.db.models import Sum

from cart import pricing
from cart.models import Cart, CartItem
from cart.services import MAX_QUANTITY_PER_STOCK_UNIT, insufficient_stock_error, shortage
from catalog.models import StockUnit
from core import clock, codes, jsonlog, testhooks
from core.errors import BusinessError, NotFound, PaymentServiceError, ValidationFailed
from core.pagination import paginate
from core.validation import Errors, parse_identifier, parse_page, strip_text
from orders import payment_gateway, presenters
from orders.models import Order, OrderItem, OrderNumberCounter, OrderStatusHistory, PaymentRecord, ShippingAddress

ORDER_PAGE_SIZE = 20
MSG_ORDER_NOT_FOUND = "指定した注文が見つかりません。"
POSTAL_PATTERN = re.compile(r"[0-9]{7}|[0-9]{3}-[0-9]{4}")
PHONE_PATTERN = re.compile(r"[0-9-]+")
TRACKING_PATTERN = re.compile(r"[A-Za-z0-9-]{1,30}")


# trace: FR-030, NFR-LG-09
def validate_shipping(data: dict) -> dict:
    """FR-030 step 3: all shipping items are checked and every failing item is reported (E-030-03)."""
    errors = Errors()
    recipient = strip_text(data.get("recipient_name"))
    if recipient == "":
        errors.add("recipient_name", "受取人氏名を入力してください。")
    elif len(recipient) > 50:
        errors.add("recipient_name", "受取人氏名は50文字以内で入力してください。")
    postal = strip_text(data.get("postal_code"))
    if postal == "":
        errors.add("postal_code", "郵便番号を入力してください。")
    elif not POSTAL_PATTERN.fullmatch(postal):
        errors.add("postal_code", "郵便番号は「1234567」または「123-4567」の形式で入力してください。")
    prefecture = strip_text(data.get("prefecture_code"))
    if prefecture == "":
        errors.add("prefecture_code", "都道府県を選択してください。")
    elif prefecture not in codes.PREFECTURES:
        errors.add("prefecture_code", "都道府県は47都道府県のいずれかを指定してください。")
    address1 = strip_text(data.get("address1"))
    if address1 == "":
        errors.add("address1", "住所1（市区町村・番地）を入力してください。")
    elif len(address1) > 100:
        errors.add("address1", "住所1（市区町村・番地）は100文字以内で入力してください。")
    address2 = strip_text(data.get("address2"))
    if len(address2) > 100:
        errors.add("address2", "住所2（建物名・部屋番号）は100文字以内で入力してください。")
    phone = strip_text(data.get("phone_number"))
    phone_digits = phone.replace("-", "")
    if phone == "":
        errors.add("phone_number", "電話番号を入力してください。")
    elif not PHONE_PATTERN.fullmatch(phone) or len(phone_digits) not in (10, 11):
        errors.add("phone_number", "電話番号は数字（ハイフン可）で、ハイフンを除いて10桁または11桁で入力してください。")
    errors.raise_if_any()
    return {
        "recipient_name": recipient,
        "postal_code": postal.replace("-", ""),
        "prefecture_code": prefecture,
        "address1": address1,
        "address2": address2 or None,
        "phone_number": phone_digits,
    }


# trace: FR-030, DR-010
def _next_order_number() -> str:
    counter = OrderNumberCounter.objects.select_for_update().filter(pk=1).first()
    if counter is None:
        OrderNumberCounter.objects.get_or_create(pk=1, defaults={"last_value": 0})
        counter = OrderNumberCounter.objects.select_for_update().get(pk=1)
    counter.last_value += 1
    counter.save(update_fields=["last_value"])
    return f"PO-{counter.last_value:08d}"


# trace: FR-030, FR-026, NFR-PF-07, NFR-OM-06
@jsonlog.logged_operation("order.confirm")
def confirm_order(buyer, shipping_input: dict) -> Order:
    """FR-030 注文確定. Re-checks publication, quantity limit, coupon and stock, then allocates all stock at once."""
    shipping = validate_shipping(shipping_input)  # E-030-03 (before cart checks)
    confirmed_at = clock.now_seconds()  # 確定時刻 (seconds; milliseconds truncated)
    with transaction.atomic():
        cart = Cart.objects.select_for_update().filter(buyer=buyer, status=codes.CART_ACTIVE).first()
        items = []
        if cart is not None:
            items = list(CartItem.objects.filter(cart=cart).order_by("added_at", "id"))
        if not items:
            raise BusinessError("CART_EMPTY", "カートに商品がないため、注文を確定できません。")  # E-030-04
        unit_ids = sorted({item.stock_unit_id for item in items})
        units = {
            unit.pk: unit
            for unit in StockUnit.objects.select_for_update().filter(pk__in=unit_ids).order_by("id")
        }
        products = {
            unit.pk: unit.product
            for unit in StockUnit.objects.filter(pk__in=unit_ids).select_related("product")
        }
        unpublished = [item.stock_unit_id for item in items if not products[item.stock_unit_id].is_published]
        if unpublished:
            raise BusinessError(
                "PRODUCT_NOT_AVAILABLE",
                "現在販売していない商品が含まれているため、注文を確定できません。",
                {"stock_unit_ids": unpublished},
            )  # E-030-05
        for item in items:
            if item.quantity > MAX_QUANTITY_PER_STOCK_UNIT:
                raise BusinessError(
                    "QUANTITY_LIMIT_EXCEEDED",
                    f"同一在庫単位の数量の上限（{MAX_QUANTITY_PER_STOCK_UNIT}個）を超えています。",
                    {
                        "stock_unit_id": item.stock_unit_id,
                        "limit": MAX_QUANTITY_PER_STOCK_UNIT,
                        "current_quantity": item.quantity,
                        "requested_quantity": item.quantity,
                    },
                )  # E-030-06
        lines = [(units[item.stock_unit_id].price, item.quantity) for item in items]
        coupon = cart.coupon
        if coupon is not None:
            terms = pricing.terms_of(coupon)
            period = {"valid_from": clock.iso(coupon.valid_from), "valid_to": clock.iso(coupon.valid_to)}
            reason = pricing.coupon_period_reason(terms, confirmed_at)
            if reason == codes.COUPON_REASON_NOT_YET_VALID:
                raise BusinessError("COUPON_NOT_YET_VALID", "クーポンの有効期間前です。", period)  # E-030-07
            if reason == codes.COUPON_REASON_EXPIRED:
                raise BusinessError("COUPON_EXPIRED", "クーポンの有効期間が終了しています。", period)  # E-030-08
            subtotal = sum(price * quantity for price, quantity in lines)
            if subtotal < coupon.min_purchase_amount:
                raise BusinessError(
                    "COUPON_MIN_PURCHASE_NOT_MET",
                    "最低購入金額に達していません。",
                    {"min_purchase_amount": coupon.min_purchase_amount, "subtotal": subtotal},
                )  # E-030-09
        shortages = [
            shortage(units[item.stock_unit_id], item.quantity)
            for item in items
            if item.quantity > units[item.stock_unit_id].stock_quantity
        ]
        if shortages:
            raise insufficient_stock_error(shortages)  # E-030-10 (no stock is reduced)
        for item in items:  # step 10: allocate all stock units
            unit = units[item.stock_unit_id]
            unit.stock_quantity -= item.quantity
            unit.updated_at = confirmed_at
            unit.save(update_fields=["stock_quantity", "updated_at"])
        breakdown = pricing.calculate(lines, pricing.terms_of(coupon), confirmed_at)
        order = Order.objects.create(
            order_number=_next_order_number(),
            buyer=buyer,
            status=codes.ORDER_CREATED,
            coupon=coupon,
            coupon_code=coupon.code if coupon else None,
            discount_type=coupon.discount_type if coupon else None,
            discount_value=coupon.discount_value if coupon else None,
            subtotal=breakdown.subtotal,
            discount_amount=breakdown.discount_amount,
            discounted_subtotal=breakdown.discounted_subtotal,
            shipping_fee=breakdown.shipping_fee,
            tax_amount=breakdown.tax_amount,
            total=breakdown.total,
            ordered_at=confirmed_at,
        )
        if testhooks.get("fail_order_confirmation"):
            # NFR-OM-06 (3): injected fault after stock allocation and order creation (E-030-11 rolls back all)
            raise RuntimeError("injected fault during order confirmation")
        for position, item in enumerate(items, start=1):
            unit = units[item.stock_unit_id]
            OrderItem.objects.create(
                order=order,
                stock_unit=unit,
                position=position,
                sku=unit.sku,
                product_name=products[unit.pk].name,
                spec_name=unit.spec_name,
                unit_price=unit.price,
                quantity=item.quantity,
                line_amount=unit.price * item.quantity,
            )
        ShippingAddress.objects.create(order=order, **shipping)
        OrderStatusHistory.objects.create(
            order=order,
            from_status=None,
            to_status=codes.ORDER_CREATED,
            changed_at=confirmed_at,
            actor=buyer,
            actor_role=codes.ROLE_BUYER,
        )
        cart.status = codes.CART_ORDERED
        cart.ordered_at = confirmed_at
        cart.updated_at = confirmed_at
        cart.save(update_fields=["status", "ordered_at", "updated_at"])
    return order


# trace: FR-031, FR-033, FR-034
def _buyer_order(buyer, order_id_raw, lock: bool = False) -> Order:
    """Orders of other buyers are reported exactly like absent orders (PRM-01, CMN-04)."""
    order_id = parse_identifier(order_id_raw)
    if order_id is None:
        raise NotFound(MSG_ORDER_NOT_FOUND)
    queryset = Order.objects.filter(pk=order_id, buyer=buyer)
    if lock:
        queryset = queryset.select_for_update()
    order = queryset.first()
    if order is None:
        raise NotFound(MSG_ORDER_NOT_FOUND)
    return order


# trace: FR-031
def validate_instruction(raw) -> str:
    """Mock payment instruction: approve / decline; omitted means approve (FR-031 step 3, E-031-03)."""
    if raw is None:
        return codes.INSTRUCTION_APPROVE
    value = strip_text(raw) if isinstance(raw, str) else raw
    if value == "":
        return codes.INSTRUCTION_APPROVE
    if value not in (codes.INSTRUCTION_APPROVE, codes.INSTRUCTION_DECLINE):
        raise ValidationFailed(
            [
                {
                    "field": "mock_instruction",
                    "reason": "模擬決済指示は approve（承認）または decline（否認）を指定してください。",
                }
            ]
        )
    return value


# trace: FR-031, IFR-001, DR-013, DR-014
@jsonlog.logged_operation("order.pay")
def pay_order(buyer, order_id_raw, instruction_raw) -> Order:
    """FR-031 支払（模擬決済）. The order row stays locked while waiting for the payment service, so concurrent
    payments / cancellations of the same order are serialised (at most one approval per order, DQ-14)."""
    instruction = validate_instruction(instruction_raw)  # E-031-03 before existence / status
    with transaction.atomic():
        order = _buyer_order(buyer, order_id_raw, lock=True)  # E-031-04
        if order.status != codes.ORDER_CREATED:
            raise _invalid_status(order, "現在の注文状態では支払えません。")  # E-031-05 (no request is sent)
        outcome = payment_gateway.request_payment(order.order_number, order.total, instruction)
        now = clock.now_seconds()
        if outcome.result == codes.PAYMENT_APPROVED:
            PaymentRecord.objects.create(
                order=order,
                result=codes.PAYMENT_APPROVED,
                amount=order.total,
                transaction_ref=outcome.transaction_ref,
                processed_at=outcome.processed_at,
            )
            order.status = codes.ORDER_PAID
            order.paid_at = now
            order.save(update_fields=["status", "paid_at"])
            OrderStatusHistory.objects.create(
                order=order,
                from_status=codes.ORDER_CREATED,
                to_status=codes.ORDER_PAID,
                changed_at=now,
                actor=buyer,
                actor_role=codes.ROLE_BUYER,
            )
        elif outcome.result == codes.PAYMENT_DECLINED:
            PaymentRecord.objects.create(
                order=order,
                result=codes.PAYMENT_DECLINED,
                amount=order.total,
                transaction_ref=None,
                processed_at=outcome.processed_at,
            )
        else:
            PaymentRecord.objects.create(
                order=order, result=codes.PAYMENT_ERROR, amount=order.total, transaction_ref=None, processed_at=now
            )
    # the decline / link error records are committed before the error is returned (CMN-21 exception)
    if outcome.result == codes.PAYMENT_DECLINED:
        raise BusinessError(
            "PAYMENT_DECLINED",
            "決済が否認されたため、支払は完了していません。注文は注文受付のままで、再度支払うことができます。",
        )  # E-031-06
    if outcome.result == codes.PAYMENT_ERROR:
        raise PaymentServiceError()  # E-031-07
    return order


# trace: FR-031, FR-034, FR-043, FR-044, FR-045
def _invalid_status(order: Order, message: str) -> BusinessError:
    return BusinessError("INVALID_ORDER_STATUS", message, {"current_status": order.status})


# trace: FR-032, NFR-PF-08
@jsonlog.logged_operation("order.list_for_buyer")
def list_buyer_orders(buyer, page_raw) -> dict:
    """FR-032 注文履歴一覧照会: own orders only, newest first, 20 per page."""
    errors = Errors()
    page = parse_page(page_raw, errors)
    errors.raise_if_any()  # E-032-03
    queryset = (
        Order.objects.filter(buyer=buyer)
        .annotate(total_quantity=Sum("items__quantity"))
        .order_by("-ordered_at", "-order_number")
    )
    orders, meta = paginate(queryset, page, ORDER_PAGE_SIZE)
    results = [
        {
            "order_id": o.pk,
            "order_number": o.order_number,
            "ordered_at": clock.iso(o.ordered_at),
            "status": o.status,
            "total": o.total,
            "total_quantity": o.total_quantity or 0,
        }
        for o in orders
    ]
    return {"results": results, **meta}


# trace: FR-033
@jsonlog.logged_operation("order.detail_for_buyer")
def buyer_order_detail(buyer, order_id_raw) -> dict:
    """FR-033 注文詳細照会（購入者）."""
    return presenters.buyer_order_detail(_buyer_order(buyer, order_id_raw))


# trace: FR-033
def buyer_order(buyer, order_id_raw) -> Order:
    return _buyer_order(buyer, order_id_raw)


# trace: FR-034, FR-045, NFR-PF-07
def _cancel(order: Order, actor, actor_role: str, now) -> None:
    """Common cancellation: status -> cancelled, stock returned once, one history row; payments unchanged."""
    previous = order.status
    order.status = codes.ORDER_CANCELLED
    order.cancelled_at = now
    order.save(update_fields=["status", "cancelled_at"])
    quantities: dict[int, int] = {}
    for item in OrderItem.objects.filter(order=order):
        quantities[item.stock_unit_id] = quantities.get(item.stock_unit_id, 0) + item.quantity
    for unit in StockUnit.objects.select_for_update().filter(pk__in=sorted(quantities)).order_by("id"):
        unit.stock_quantity += quantities[unit.pk]
        unit.updated_at = now
        unit.save(update_fields=["stock_quantity", "updated_at"])
    OrderStatusHistory.objects.create(
        order=order,
        from_status=previous,
        to_status=codes.ORDER_CANCELLED,
        changed_at=now,
        actor=actor,
        actor_role=actor_role,
    )


# trace: FR-034
@jsonlog.logged_operation("order.cancel_by_buyer")
def cancel_by_buyer(buyer, order_id_raw) -> Order:
    """FR-034 注文キャンセル（購入者）."""
    now = clock.now_seconds()
    with transaction.atomic():
        order = _buyer_order(buyer, order_id_raw, lock=True)  # E-034-03
        if order.status not in (codes.ORDER_CREATED, codes.ORDER_PAID):
            raise _invalid_status(order, "現在の注文状態ではキャンセルできません。")  # E-034-04
        _cancel(order, buyer, codes.ROLE_BUYER, now)
    return order


# trace: FR-043, FR-044, FR-045, NFR-SC-03
def _admin_order(order_id_raw, lock: bool = False) -> Order:
    order_id = parse_identifier(order_id_raw)
    if order_id is None:
        raise NotFound(MSG_ORDER_NOT_FOUND)
    queryset = Order.objects.filter(pk=order_id)
    if lock:
        queryset = queryset.select_for_update()
    order = queryset.first()
    if order is None:
        raise NotFound(MSG_ORDER_NOT_FOUND)
    return order


# trace: FR-043
@jsonlog.logged_operation("order.ship")
def ship_order(admin, order_id_raw, tracking_raw) -> Order:
    """FR-043 出荷登録 (paid -> shipped). The tracking number is optional and stored as entered."""
    tracking = strip_text(tracking_raw)
    if tracking and not TRACKING_PATTERN.fullmatch(tracking):
        raise ValidationFailed(
            [{"field": "tracking_number", "reason": "配送伝票番号は英数字とハイフンの30文字以内で入力してください。"}]
        )  # E-043-03
    now = clock.now_seconds()
    with transaction.atomic():
        order = _admin_order(order_id_raw, lock=True)  # E-043-04
        if order.status != codes.ORDER_PAID:
            raise _invalid_status(order, "出荷登録できるのは支払済の注文に限ります。")  # E-043-05
        order.status = codes.ORDER_SHIPPED
        order.shipped_at = now
        order.tracking_number = tracking or None
        order.save(update_fields=["status", "shipped_at", "tracking_number"])
        OrderStatusHistory.objects.create(
            order=order,
            from_status=codes.ORDER_PAID,
            to_status=codes.ORDER_SHIPPED,
            changed_at=now,
            actor=admin,
            actor_role=codes.ROLE_ADMIN,
        )
    return order


# trace: FR-044
@jsonlog.logged_operation("order.deliver")
def deliver_order(admin, order_id_raw) -> Order:
    """FR-044 配達完了登録 (shipped -> delivered)."""
    now = clock.now_seconds()
    with transaction.atomic():
        order = _admin_order(order_id_raw, lock=True)  # E-044-03
        if order.status != codes.ORDER_SHIPPED:
            raise _invalid_status(order, "配達完了を登録できるのは出荷済の注文に限ります。")  # E-044-04
        order.status = codes.ORDER_DELIVERED
        order.delivered_at = now
        order.save(update_fields=["status", "delivered_at"])
        OrderStatusHistory.objects.create(
            order=order,
            from_status=codes.ORDER_SHIPPED,
            to_status=codes.ORDER_DELIVERED,
            changed_at=now,
            actor=admin,
            actor_role=codes.ROLE_ADMIN,
        )
    return order


# trace: FR-045
@jsonlog.logged_operation("order.cancel_by_admin")
def cancel_by_admin(admin, order_id_raw) -> Order:
    """FR-045 注文キャンセル（管理者）."""
    now = clock.now_seconds()
    with transaction.atomic():
        order = _admin_order(order_id_raw, lock=True)  # E-045-03
        if order.status not in (codes.ORDER_CREATED, codes.ORDER_PAID):
            raise _invalid_status(order, "キャンセルできるのは注文受付・支払済の注文に限ります。")  # E-045-04
        _cancel(order, admin, codes.ROLE_ADMIN, now)
    return order


# trace: FR-043, FR-044, FR-045
def admin_order(order_id_raw) -> Order:
    return _admin_order(order_id_raw)

