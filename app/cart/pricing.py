# trace: FR-026, NFR-LG-02
"""FR-026 注文金額計算 (order amount calculation) and tax-included price display (CMN-30..CMN-32, NFR-LG-02).

All amounts are integer yen; fractions are truncated at each step (tax-included price, percentage discount,
consumption tax). The calculation never changes data.
"""

from dataclasses import dataclass
from datetime import datetime

from core import codes

TAX_RATE_PERCENT = 10
FREE_SHIPPING_THRESHOLD = 5000
SHIPPING_FEE = 500


# trace: FR-026, NFR-LG-02
def price_including_tax(price: int) -> int:
    """税込価格 = 税抜価格 × 110 ÷ 100 (1円未満切り捨て)."""
    return price * (100 + TAX_RATE_PERCENT) // 100


# trace: FR-026
@dataclass(frozen=True)
class CouponTerms:
    discount_type: str
    discount_value: int
    min_purchase_amount: int
    valid_from: datetime
    valid_to: datetime


# trace: FR-026
@dataclass(frozen=True)
class Breakdown:
    subtotal: int
    discount_amount: int
    discounted_subtotal: int
    shipping_fee: int
    tax_amount: int
    total: int
    coupon_applicable: bool | None
    coupon_reason: str | None

    def amounts(self) -> dict:
        return {
            "subtotal": self.subtotal,
            "discount_amount": self.discount_amount,
            "discounted_subtotal": self.discounted_subtotal,
            "shipping_fee": self.shipping_fee,
            "tax_amount": self.tax_amount,
            "total": self.total,
        }


# trace: FR-026
def coupon_period_reason(terms: CouponTerms, at: datetime) -> str | None:
    """Validity is judged in whole seconds, both ends inclusive (CMN-29)."""
    at = at.replace(microsecond=0)
    if at < terms.valid_from:
        return codes.COUPON_REASON_NOT_YET_VALID
    if at > terms.valid_to:
        return codes.COUPON_REASON_EXPIRED
    return None


# trace: FR-026
def discount_for(terms: CouponTerms, subtotal: int) -> int:
    if terms.discount_type == codes.DISCOUNT_FIXED:
        return min(terms.discount_value, subtotal)
    return subtotal * terms.discount_value // 100


# trace: FR-026
def calculate(lines: list[tuple[int, int]], coupon: CouponTerms | None, at: datetime) -> Breakdown:
    """lines: (current unit price excluding tax, quantity). ``at`` is the processing time."""
    if not lines:
        reason = codes.COUPON_REASON_CART_EMPTY if coupon is not None else None
        applicable = False if coupon is not None else None
        return Breakdown(0, 0, 0, 0, 0, 0, applicable, reason)
    subtotal = sum(price * quantity for price, quantity in lines)
    discount = 0
    applicable: bool | None = None
    reason: str | None = None
    if coupon is not None:
        reason = coupon_period_reason(coupon, at)
        if reason is None and subtotal < coupon.min_purchase_amount:
            reason = codes.COUPON_REASON_BELOW_MINIMUM
        if reason is None:
            discount = discount_for(coupon, subtotal)
            applicable = True
        else:
            applicable = False
    discounted = max(subtotal - discount, 0)
    shipping = 0 if discounted >= FREE_SHIPPING_THRESHOLD else SHIPPING_FEE
    tax = (discounted + shipping) * TAX_RATE_PERCENT // 100
    total = discounted + shipping + tax
    return Breakdown(subtotal, discount, discounted, shipping, tax, total, applicable, reason)


# trace: FR-026
def terms_of(coupon) -> CouponTerms | None:
    if coupon is None:
        return None
    return CouponTerms(
        discount_type=coupon.discount_type,
        discount_value=coupon.discount_value,
        min_purchase_amount=coupon.min_purchase_amount,
        valid_from=coupon.valid_from,
        valid_to=coupon.valid_to,
    )
