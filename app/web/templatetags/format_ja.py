# trace: FR-011, FR-020, FR-024, FR-032, FR-033, FR-040, FR-041
"""Template filters and tags for the display conventions (UI-13, UI-23, UI-24, UI-32)."""

from django import template

from core import constants
from web import messages as screen_messages

register = template.Library()

# UI-13: pages within this distance of the current page are offered directly,
# in addition to the first and the last page.
PAGER_WINDOW = 2


# trace: FR-020
@register.filter
def yen(value) -> str:
    """UI-24: integer yen, thousands separated, with the 円 suffix.

    A template filter must never raise: an unexpected value is shown as the
    unset mark (UI-32) instead of turning the screen into SCR-901.
    """
    if value is None or value == "":
        return "－"
    try:
        return f"{int(value):,}円"
    except (TypeError, ValueError):
        return "－"


# trace: FR-033
@register.filter
def dash(value) -> str:
    """UI-32: unset values are shown as a dash."""
    if value is None or value == "":
        return "－"
    return value


# trace: FR-033
@register.filter
def order_status_label(value) -> str:
    """UI-27, MSG-06: show the display name of the order status."""
    return dict(constants.OrderStatus.choices).get(value, dash(value))


# trace: FR-033
@register.filter
def payment_result_label(value) -> str:
    return dict(constants.PaymentResult.choices).get(value, dash(value))


# trace: FR-020
def discount_type_label(value) -> str:
    return dict(constants.DiscountType.choices).get(value, dash(value))


register.filter("discount_type_label", discount_type_label)


# trace: FR-033
@register.filter
def role_label(value) -> str:
    return dict(constants.UserRole.choices).get(value, dash(value))


# trace: FR-020
@register.filter
def coupon_reason_label(value) -> str:
    """FR-026 適用不可理由 display name (MSG-07)."""
    return dict(constants.CouponUnavailableReason.choices).get(value, dash(value))


# trace: FR-024
@register.filter
def coupon_reason_sentence(value) -> str:
    """SCR-005-V15 / SCR-006-V04 で表示する理由の文（画面要件の文言）."""
    return screen_messages.COUPON_REASON_TEXT.get(value, dash(value))


# trace: FR-033
@register.filter
def postal_code_display(value) -> str:
    """UI-33: 1234567 -> 123-4567."""
    if not value or len(value) != 7:
        return dash(value)
    return f"{value[:3]}-{value[3:]}"


# trace: FR-011, FR-032, FR-040, FR-041
@register.simple_tag
def pager_numbers(page_obj) -> list[int]:
    """UI-13: the first page, the last page and every page within ±2.

    Returned in ascending order without duplicates; the current page is part
    of the list so that the screen can render it as text (UI-13 requires the
    displayed page to be identifiable in text).
    """
    total_pages = int(getattr(page_obj, "total_pages", 0) or 0)
    if total_pages < 1:
        return []
    current = int(getattr(page_obj, "page", 1) or 1)
    window = range(max(1, current - PAGER_WINDOW), min(total_pages, current + PAGER_WINDOW) + 1)
    return sorted({1, total_pages, *window})


# trace: FR-011, FR-032, FR-040, FR-041
@register.simple_tag(takes_context=True)
def page_url(context, number) -> str:
    """URL of ``number`` on the current screen, keeping every other condition.

    UI-13: 検索条件・並び順 are preserved when moving pages. Only the ``page``
    parameter is replaced; multi valued conditions (e.g. 注文状態) are kept.
    """
    request = context["request"]
    params = request.GET.copy()
    params.setlist("page", [str(number)])
    query = params.urlencode()
    return f"{request.path}?{query}" if query else request.path


# trace: FR-011, FR-032, FR-040, FR-041
@register.simple_tag
def display_from(page_obj) -> int:
    """First row number shown on the current page（「a〜b件目」の a）."""
    if not getattr(page_obj, "results", None):
        return 0
    return (int(page_obj.page) - 1) * int(page_obj.page_size) + 1


# trace: FR-011, FR-032, FR-040, FR-041
@register.simple_tag
def display_to(page_obj) -> int:
    """Last row number shown on the current page（「a〜b件目」の b）."""
    if not getattr(page_obj, "results", None):
        return 0
    return display_from(page_obj) + len(page_obj.results) - 1
