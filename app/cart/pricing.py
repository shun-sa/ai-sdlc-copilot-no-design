# trace: FR-026
"""Order amount calculation (FR-026): subtotal, discount, discounted
subtotal, shipping, tax and total.

Pure functions in whole yen; used for carts (FR-020〜FR-025) and for
fixing the order amounts (FR-030).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from catalog.models import DiscountType

FREE_SHIPPING_THRESHOLD = 5000
SHIPPING_FEE = 500
TAX_PERCENT = 10

REASON_NOT_YET_VALID = "not_yet_valid"
REASON_EXPIRED = "expired"
REASON_BELOW_MINIMUM = "below_minimum"
REASON_CART_EMPTY = "cart_empty"


@dataclass(frozen=True)
class Amounts:
    subtotal: int
    discount_amount: int
    discounted_subtotal: int
    shipping_fee: int
    tax: int
    total: int
    coupon_applicable: bool | None  # None when no coupon is applied
    coupon_reason: str | None

    def as_dict(self) -> dict:
        return {
            "subtotal": self.subtotal,
            "discount_amount": self.discount_amount,
            "discounted_subtotal": self.discounted_subtotal,
            "shipping_fee": self.shipping_fee,
            "tax": self.tax,
            "total": self.total,
        }


def period_reason(coupon, at: datetime) -> str | None:
    """Coupon validity is inclusive at both ends, judged in seconds
    (CMN-29).
    """
    if at < coupon.valid_from:
        return REASON_NOT_YET_VALID
    if at > coupon.valid_to:
        return REASON_EXPIRED
    return None


def discount_for(coupon, subtotal: int) -> int:
    if coupon.discount_type == DiscountType.FIXED:
        return min(coupon.discount_value, subtotal)
    return subtotal * coupon.discount_value // 100


def calculate(lines: list[tuple[int, int]], coupon, at: datetime) -> Amounts:
    """lines: (current unit price excluding tax, quantity). at:
    processing time (seconds).
    """
    subtotal = sum(price * quantity for price, quantity in lines)
    if not lines:
        return Amounts(0, 0, 0, 0, 0, 0, False if coupon is not None else None,
                       REASON_CART_EMPTY if coupon is not None else None)
    discount = 0
    applicable = None
    reason = None
    if coupon is not None:
        reason = period_reason(coupon, at)
        if reason is None and subtotal < coupon.min_purchase_amount:
            reason = REASON_BELOW_MINIMUM
        if reason is None:
            discount = discount_for(coupon, subtotal)
            applicable = True
        else:
            applicable = False
    discounted = max(subtotal - discount, 0)
    shipping = 0 if discounted >= FREE_SHIPPING_THRESHOLD else SHIPPING_FEE
    tax = (discounted + shipping) * TAX_PERCENT // 100
    return Amounts(
        subtotal,
        discount,
        discounted,
        shipping,
        tax,
        discounted + shipping + tax,
        applicable,
        reason,
    )
