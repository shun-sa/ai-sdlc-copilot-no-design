# trace: FR-041, FR-042, FR-043, FR-044, FR-045, NFR-PF-08, NFR-SC-03
"""Administrator order services.

FR-041 注文一覧検索 / FR-042 注文詳細照会 / FR-043 出荷登録 /
FR-044 配達完了登録 / FR-045 注文キャンセル（管理者）.
Only administrators may use them (BR-16); the state transitions follow
ST-PO-01..ST-PO-06 and never skip or go backwards (BR-12).
"""

import re
from datetime import date, datetime, time, timedelta
from typing import Any

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from core import constants, errors
from core.errors import AppError
from core.models import Order, User
from core.services.authorization import ensure_admin
from core.services.common import Page, paginate, parse_int, parse_page, trim
from core.services.orders import (
    annotate_display_prices,
    cancel_order_internal,
    load_order,
    record_status_change,
)

# Half width ASCII digits only (CMN-15, D-10-02: 注文番号は「PO-」＋半角数字8桁).
_ORDER_NUMBER = re.compile(r"^PO-[0-9]{8}$")
_TRACKING_NUMBER = re.compile(r"^[A-Za-z0-9-]{1,30}$")
_ISO_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


# trace: FR-041
def parse_date(value: str) -> date | None:
    """FR-041: ``YYYY-MM-DD`` that is a real calendar date (JST).

    The format is judged with half width ASCII digits only (CMN-15); the
    pattern of ``datetime.strptime`` would otherwise accept full width digits.
    """
    if not _ISO_DATE.match(value):
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


# trace: FR-041
def day_start(day: date) -> datetime:
    return timezone.make_aware(datetime.combine(day, time.min))


# trace: FR-041, NFR-PF-08
def search_orders(
    user: User,
    *,
    order_number: Any = None,
    statuses: Any = None,
    ordered_from: Any = None,
    ordered_to: Any = None,
    buyer_email: Any = None,
    page: Any = None,
) -> Page:
    """FR-041 注文一覧検索（管理者）: every order of every buyer, 20 per page."""
    ensure_admin(user)
    details: list[dict[str, str]] = []

    # 入力エラーの理由は SCR-102-OP01【失敗時】が定める文言をそのまま用いる。
    order_number_text = trim(order_number)
    if order_number_text and not _ORDER_NUMBER.match(order_number_text):
        details.append(
            AppError.field("order_number", "注文番号は「PO-」と数字8桁で入力してください。")
        )

    if statuses is None or statuses == "":
        status_values: list[str] = []
    elif isinstance(statuses, str):
        status_values = [trim(statuses)] if trim(statuses) else []
    else:
        status_values = [trim(value) for value in statuses if trim(value)]
    status_values = list(dict.fromkeys(status_values))
    unknown_status = [value for value in status_values if value not in constants.OrderStatus.values]
    if unknown_status:
        details.append(AppError.field("status", "注文状態の指定が正しくありません。"))

    from_text = trim(ordered_from)
    from_date = parse_date(from_text) if from_text else None
    if from_text and from_date is None:
        details.append(AppError.field("ordered_from", "日付を正しく入力してください。"))

    to_text = trim(ordered_to)
    to_date = parse_date(to_text) if to_text else None
    if to_text and to_date is None:
        details.append(AppError.field("ordered_to", "日付を正しく入力してください。"))

    if from_date and to_date and from_date > to_date:
        details.append(
            AppError.field(
                "ordered_from", "注文日（開始）には注文日（終了）以前の日付を指定してください。"
            )
        )

    email_text = trim(buyer_email)
    if len(email_text) > 254:
        details.append(AppError.field("buyer_email", "購入者のメールアドレスは254文字以下で入力してください。"))

    page_number = parse_page(page)
    if page_number is None:
        details.append(AppError.field("page", "ページ番号は1以上の整数で指定してください。"))

    if details:
        raise AppError.validation(details)

    queryset = Order.objects.select_related("buyer").annotate(item_quantity=Sum("items__quantity"))
    if order_number_text:
        queryset = queryset.filter(order_number=order_number_text)
    if status_values:
        queryset = queryset.filter(status__in=status_values)
    if from_date:
        queryset = queryset.filter(ordered_at__gte=day_start(from_date))
    if to_date:
        queryset = queryset.filter(ordered_at__lt=day_start(to_date + timedelta(days=1)))
    if email_text:
        queryset = queryset.filter(buyer__email__icontains=email_text)

    queryset = queryset.order_by("-ordered_at", "-order_number")
    return paginate(queryset, page_number, constants.PAGE_SIZE_DEFAULT)


# trace: FR-042
def get_order(user: User, *, order_id: Any) -> Order:
    """FR-042 注文詳細照会（管理者）: any buyer's order."""
    ensure_admin(user)
    parsed_order_id = parse_int(order_id)
    order = (
        Order.objects.select_related("buyer", "shipping_address", "coupon")
        .prefetch_related("items", "status_history", "payments")
        .filter(id=parsed_order_id)
        .first()
        if parsed_order_id is not None
        else None
    )
    if order is None:
        raise AppError.not_found("指定した注文が見つかりません。")
    return annotate_display_prices(order)


# trace: FR-043
def register_shipment(
    user: User, *, order_id: Any, tracking_number: Any = None, at: datetime
) -> Order:
    """FR-043 出荷登録 (paid -> shipped, ST-PO-05)."""
    admin = ensure_admin(user)

    tracking_text = trim(tracking_number)
    if tracking_text and not _TRACKING_NUMBER.match(tracking_text):
        raise AppError.validation(
            [
                AppError.field(
                    "tracking_number",
                    # SCR-103-OP01【失敗時】が定める文言
                    "配送伝票番号は英数字とハイフンの30文字以内で入力してください。",
                )
            ]
        )

    parsed_order_id = parse_int(order_id)
    with transaction.atomic():
        order = (
            Order.objects.select_for_update().filter(id=parsed_order_id).first()
            if parsed_order_id is not None
            else None
        )
        if order is None:
            raise AppError.not_found("指定した注文が見つかりません。")
        if order.status != constants.OrderStatus.PAID:
            raise AppError.business(
                errors.ORDER_STATE_INVALID,
                message="出荷登録できるのは支払済の注文に限ります。",
                context={"order_status": order.status},
            )

        order.status = constants.OrderStatus.SHIPPED
        order.shipped_at = at
        if tracking_text:
            order.tracking_number = tracking_text
        order.save(update_fields=["status", "shipped_at", "tracking_number"])
        record_status_change(
            order, constants.OrderStatus.PAID, constants.OrderStatus.SHIPPED, admin, at
        )

    return load_order(order.id)


# trace: FR-044
def register_delivery(user: User, *, order_id: Any, at: datetime) -> Order:
    """FR-044 配達完了登録 (shipped -> delivered, ST-PO-06)."""
    admin = ensure_admin(user)
    parsed_order_id = parse_int(order_id)

    with transaction.atomic():
        order = (
            Order.objects.select_for_update().filter(id=parsed_order_id).first()
            if parsed_order_id is not None
            else None
        )
        if order is None:
            raise AppError.not_found("指定した注文が見つかりません。")
        if order.status != constants.OrderStatus.SHIPPED:
            raise AppError.business(
                errors.ORDER_STATE_INVALID,
                message="配達完了を登録できるのは出荷済の注文に限ります。",
                context={"order_status": order.status},
            )

        order.status = constants.OrderStatus.DELIVERED
        order.delivered_at = at
        order.save(update_fields=["status", "delivered_at"])
        record_status_change(
            order, constants.OrderStatus.SHIPPED, constants.OrderStatus.DELIVERED, admin, at
        )

    return load_order(order.id)


# trace: FR-045
def cancel_order(user: User, *, order_id: Any, at: datetime) -> Order:
    """FR-045 注文キャンセル（管理者）: restores the stock exactly once."""
    admin = ensure_admin(user)
    parsed_order_id = parse_int(order_id)

    with transaction.atomic():
        order = (
            Order.objects.select_for_update().filter(id=parsed_order_id).first()
            if parsed_order_id is not None
            else None
        )
        if order is None:
            raise AppError.not_found("指定した注文が見つかりません。")
        cancel_order_internal(order, admin, at)

    return load_order(order.id)
