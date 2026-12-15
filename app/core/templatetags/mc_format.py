# trace: NFR-LG-02, NFR-US-03, NFR-EN-04
"""Display formats for screens (UI-23 .. UI-27, UI-32, UI-33). Values are escaped by the template engine."""

from django import template

from cart.pricing import price_including_tax
from core import clock, codes

register = template.Library()
DASH = "－"


# trace: NFR-EN-04
@register.filter
def jst(value):
    """UI-23: YYYY/MM/DD HH:MM (JST). Unset values are shown as '－' (UI-32)."""
    value = clock.to_jst(value) if not isinstance(value, str) else _parse(value)
    if value is None:
        return DASH
    return value.strftime("%Y/%m/%d %H:%M")


# trace: NFR-EN-04
def _parse(text):
    from datetime import datetime

    try:
        return clock.to_jst(datetime.fromisoformat(text))
    except ValueError:
        return None


# trace: NFR-LG-02
@register.filter
def yen(value):
    """UI-24: 1,234円."""
    if value is None or value == "":
        return DASH
    return f"{int(value):,}円"


# trace: NFR-LG-02
@register.filter
def price_both(value):
    """UI-25: tax-included price first with the tax-excluded price (e.g. 1,100円（税込）／1,000円（税抜））."""
    if value is None:
        return DASH
    return f"{price_including_tax(int(value)):,}円（税込）／{int(value):,}円（税抜）"


# trace: NFR-US-03
@register.filter
def dash(value):
    return DASH if value in (None, "") else value


# trace: NFR-US-03
@register.filter
def status_label(value):
    return codes.ORDER_STATUS_LABELS.get(value, DASH if value in (None, "") else value)


# trace: NFR-US-03
@register.filter
def role_label(value):
    return codes.ROLE_LABELS.get(value, value)


# trace: NFR-US-03
@register.filter
def payment_label(value):
    return codes.PAYMENT_RESULT_LABELS.get(value, value)


# trace: NFR-US-03
@register.filter
def coupon_reason_label(value):
    return codes.COUPON_REASON_LABELS.get(value, value)


# trace: NFR-LG-02
@register.filter
def discount_label(coupon):
    """SCR-005-V12: 定額は「1,000円引き」、定率は「10%引き」."""
    if not coupon:
        return DASH
    if coupon.get("discount_type") == codes.DISCOUNT_FIXED:
        return f"{int(coupon.get('discount_value')):,}円引き"
    return f"{coupon.get('discount_value')}%引き"


# trace: NFR-US-03
@register.filter
def postal(value):
    """UI-33: 123-4567."""
    if not value:
        return DASH
    return f"{value[:3]}-{value[3:]}"


# trace: NFR-US-03
@register.filter
def prefecture(value):
    return codes.PREFECTURES.get(value, DASH)
