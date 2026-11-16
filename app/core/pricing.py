# trace: FR-026, FR-030
"""Order amount calculation (FR-026, BR-06..BR-09, BR-17).

The single place where subtotal, discount, shipping, consumption tax and total
are computed. Screens, API and order confirmation all call it, so the rules are
never duplicated in templates or JavaScript (FCN-09).

Order of calculation: subtotal -> discount -> discounted subtotal -> shipping
-> consumption tax -> total. Every step truncates fractions below one yen
(CMN-30).
"""

from dataclasses import dataclass
from datetime import datetime

from core import constants


# trace: FR-026
@dataclass(frozen=True)
class CouponTerms:
    """Coupon conditions used for a calculation (current coupon or order copy)."""

    coupon_code: str
    coupon_name: str
    discount_type: str
    discount_value: int
    min_purchase_amount: int
    valid_from: datetime | None
    valid_to: datetime | None


# trace: FR-026
@dataclass(frozen=True)
class PriceBreakdown:
    """Result of FR-026 (all values are integer yen)."""

    subtotal: int
    discount_amount: int
    discounted_subtotal: int
    shipping_fee: int
    tax_amount: int
    total_amount: int
    coupon_applicable: bool | None = None
    coupon_unavailable_reason: str | None = None


# trace: FR-026
def tax_included_price(price_excluding_tax: int) -> int:
    """BR-17 総額表示: price x 110 / 100, fractions below one yen truncated."""
    return price_excluding_tax * (100 + constants.CONSUMPTION_TAX_PERCENT) // 100


# trace: FR-026
def coupon_unavailable_reason(
    coupon: CouponTerms, subtotal: int, item_count: int, at: datetime
) -> str | None:
    """BR-03, BR-04: reason why the applied coupon cannot discount, or None."""
    if item_count == 0:
        return constants.CouponUnavailableReason.CART_EMPTY
    if coupon.valid_from is not None and at < coupon.valid_from:
        return constants.CouponUnavailableReason.BEFORE_PERIOD
    if coupon.valid_to is not None and at > coupon.valid_to:
        return constants.CouponUnavailableReason.AFTER_PERIOD
    if subtotal < coupon.min_purchase_amount:
        return constants.CouponUnavailableReason.MIN_PURCHASE
    return None


# trace: FR-026
def discount_amount_for(coupon: CouponTerms, subtotal: int) -> int:
    """BR-06 割引額: fixed = min(value, subtotal), rate = truncated percentage."""
    if coupon.discount_type == constants.DiscountType.FIXED:
        return min(coupon.discount_value, subtotal)
    return subtotal * coupon.discount_value // 100


# trace: FR-026, FR-030
def calculate(
    lines: list[tuple[int, int]],
    coupon: CouponTerms | None,
    at: datetime,
) -> PriceBreakdown:
    """Compute the whole breakdown for ``lines`` of ``(unit_price, quantity)``."""
    subtotal = sum(unit_price * quantity for unit_price, quantity in lines)

    if not lines:
        # FR-026 step 1: an empty cart has every amount at zero.
        reason = constants.CouponUnavailableReason.CART_EMPTY if coupon else None
        return PriceBreakdown(
            subtotal=0,
            discount_amount=0,
            discounted_subtotal=0,
            shipping_fee=0,
            tax_amount=0,
            total_amount=0,
            coupon_applicable=False if coupon else None,
            coupon_unavailable_reason=reason,
        )

    discount = 0
    applicable: bool | None = None
    reason: str | None = None
    if coupon is not None:
        reason = coupon_unavailable_reason(coupon, subtotal, len(lines), at)
        applicable = reason is None
        if applicable:
            discount = discount_amount_for(coupon, subtotal)

    discounted_subtotal = subtotal - discount
    shipping_fee = (
        0 if discounted_subtotal >= constants.FREE_SHIPPING_THRESHOLD else constants.SHIPPING_FEE
    )
    tax_amount = (
        (discounted_subtotal + shipping_fee) * constants.CONSUMPTION_TAX_PERCENT // 100
    )
    total_amount = discounted_subtotal + shipping_fee + tax_amount

    return PriceBreakdown(
        subtotal=subtotal,
        discount_amount=discount,
        discounted_subtotal=discounted_subtotal,
        shipping_fee=shipping_fee,
        tax_amount=tax_amount,
        total_amount=total_amount,
        coupon_applicable=applicable,
        coupon_unavailable_reason=reason,
    )


# trace: FR-026
def terms_from_coupon(coupon) -> CouponTerms:
    """Build :class:`CouponTerms` from a D-07 coupon row."""
    return CouponTerms(
        coupon_code=coupon.coupon_code,
        coupon_name=coupon.coupon_name,
        discount_type=coupon.discount_type,
        discount_value=coupon.discount_value,
        min_purchase_amount=coupon.min_purchase_amount,
        valid_from=coupon.valid_from,
        valid_to=coupon.valid_to,
    )
