# trace: SCR-001, SCR-002, SCR-005, SCR-006, SCR-009, SCR-010, SCR-101
# trace: SCR-102, SCR-103, NFR-LG-02, NFR-US-10
"""Display rules of the screens (UI-23〜UI-33): dates, yen amounts,
tax-included prices, labels, dashes.
"""
from __future__ import annotations

from datetime import datetime

from django import template
from django.utils.html import format_html

from cart import pricing
from catalog.models import DiscountType
from core import clock, formguard
from core.money import incl_tax
from orders.models import OrderStatus, PaymentResult
from orders.prefectures import PREFECTURE_NAMES

register = template.Library()
DASH = "－"
COUPON_REASONS = {
    pricing.REASON_NOT_YET_VALID: "有効期間の開始前です",
    pricing.REASON_EXPIRED: "有効期間が終了しています",
    pricing.REASON_BELOW_MINIMUM: "小計が最低購入金額に達していません",
    pricing.REASON_CART_EMPTY: "カートに商品がありません",
}
ROLE_LABELS = {"buyer": "購入者", "admin": "管理者"}


# trace: SCR-005, SCR-009, SCR-010, SCR-101, SCR-102, SCR-103
@register.filter
def yen(value):
    if value is None:
        return DASH
    return f"{int(value):,}円"


# trace: SCR-001, SCR-002, SCR-005, SCR-006, SCR-010, SCR-103, NFR-LG-02
@register.filter
def price_pair(price):
    """UI-25: 1,100円（税込）／1,000円（税抜）."""
    if price is None:
        return DASH
    return f"{incl_tax(int(price)):,}円（税込）／{int(price):,}円（税抜）"


# trace: SCR-009, SCR-010, SCR-102, SCR-103
@register.filter
def jst(value):
    """UI-23: YYYY/MM/DD HH:MM in JST; unset values are shown as －."""
    if value in (None, ""):
        return DASH
    if isinstance(value, str):
        value = clock.parse_datetime_jst(value)
        if value is None:
            return DASH
    if isinstance(value, datetime):
        return clock.to_jst(value).strftime("%Y/%m/%d %H:%M")
    return DASH


# trace: SCR-010, SCR-103
@register.filter
def dash(value):
    return DASH if value in (None, "") else value


# trace: SCR-009, SCR-010, SCR-102, SCR-103
@register.filter
def status_label(value):
    if not value:
        return DASH
    return OrderStatus(value).label


# trace: SCR-103
@register.filter
def payment_label(value):
    return PaymentResult(value).label if value else DASH


# trace: SCR-010, SCR-103
@register.filter
def role_label(value):
    return ROLE_LABELS.get(value, DASH)


# trace: SCR-005, SCR-006, SCR-010, SCR-103
@register.simple_tag
def discount_text(discount_type, value):
    if discount_type == DiscountType.FIXED:
        return f"{int(value):,}円引き"
    return f"{value}%引き"


# trace: SCR-005, SCR-006
@register.filter
def coupon_reason(value):
    return COUPON_REASONS.get(value, "")


# trace: SCR-010, SCR-103
@register.filter
def postal(value):
    """UI-33: 123-4567."""
    if not value or len(value) != 7:
        return dash(value)
    return f"{value[:3]}-{value[3:]}"


# trace: SCR-010, SCR-103
@register.filter
def prefecture(value):
    return PREFECTURE_NAMES.get(value, DASH)


# trace: NFR-US-10
@register.simple_tag
def form_token():
    return format_html(
        '<input type="hidden" name="{}" value="{}">', formguard.FIELD_NAME, formguard.issue()
    )
