# trace: FR-026, AC-UC-004-016, AC-UC-004-017, AC-UC-004-018
# trace: AC-UC-005-001, AC-UC-005-002, AC-UC-005-003, AC-UC-005-004
# trace: AC-UC-005-020, AC-UC-005-022
"""FR-026 注文金額計算: the calculation examples 1-7 of 6.14.4 and the
coupon applicability rules (pure logic).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from cart import pricing
from core.clock import JST

AT = datetime(2027, 4, 10, 10, 0, 0, tzinfo=JST)


# trace: FR-026
def _coupon(discount_type="percent", value=10, minimum=0, valid_from=None, valid_to=None):
    return SimpleNamespace(
        discount_type=discount_type,
        discount_value=value,
        min_purchase_amount=minimum,
        valid_from=valid_from or AT - timedelta(days=1),
        valid_to=valid_to or AT + timedelta(days=1),
    )


# AC: AC-UC-004-016, AC-UC-004-017, AC-UC-004-018, AC-UC-005-001
# AC: AC-UC-005-002, AC-UC-005-003, AC-UC-005-004
# trace: FR-026
class TestCalculationExamples:
    """6.14.4 計算例 1-7: (subtotal, coupon) -> (discount, discounted,
    shipping, tax, total).
    """

    @pytest.mark.parametrize(
        "lines, coupon, expected",
        [
            # 例1: 5,000 no coupon -> free shipping (5,000 is >= 5,000)
            ([(5000, 1)], None, (5000, 0, 5000, 0, 500, 5500)),
            # 例2: 4,999 no coupon -> shipping 500, tax floor(549.9)=549
            ([(4999, 1)], None, (4999, 0, 4999, 500, 549, 6048)),
            # 例3: 5,550 percent 10% -> discount 555, discounted 4,995,
            # shipping 500, tax floor(549.5)=549
            ([(1850, 3)], ("percent", 10), (5550, 555, 4995, 500, 549, 6044)),
            # 例4: 6,000 fixed 1,000 -> discounted 5,000, free shipping
            ([(3000, 2)], ("fixed", 1000), (6000, 1000, 5000, 0, 500, 5500)),
            # 例5: 800 fixed 1,000 (min 0) -> discount min(1000, 800) =
            # 800, discounted 0
            ([(800, 1)], ("fixed", 1000), (800, 800, 0, 500, 50, 550)),
            # 例6: 1,999 percent 15% -> 299.85 truncated to 299
            ([(1999, 1)], ("percent", 15), (1999, 299, 1700, 500, 220, 2420)),
        ],
    )
    def test_examples(self, lines, coupon, expected):
        coupon_obj = _coupon(*coupon) if coupon else None
        amounts = pricing.calculate(lines, coupon_obj, AT)
        assert (
            amounts.subtotal,
            amounts.discount_amount,
            amounts.discounted_subtotal,
            amounts.shipping_fee,
            amounts.tax,
            amounts.total,
        ) == expected
        assert amounts.discounted_subtotal == amounts.subtotal - amounts.discount_amount
        assert amounts.total == amounts.discounted_subtotal + amounts.shipping_fee + amounts.tax
        if coupon:
            assert amounts.coupon_applicable is True and amounts.coupon_reason is None
        else:
            assert amounts.coupon_applicable is None and amounts.coupon_reason is None

    def test_example7_empty_cart_with_coupon_is_all_zero_and_not_applicable(self):
        amounts = pricing.calculate([], _coupon(), AT)
        assert amounts.as_dict() == {
            "subtotal": 0,
            "discount_amount": 0,
            "discounted_subtotal": 0,
            "shipping_fee": 0,
            "tax": 0,
            "total": 0,
        }
        assert amounts.coupon_applicable is False
        assert amounts.coupon_reason == pricing.REASON_CART_EMPTY

    def test_empty_cart_without_coupon_is_all_zero(self):
        amounts = pricing.calculate([], None, AT)
        assert amounts.total == 0 and amounts.shipping_fee == 0
        assert amounts.coupon_applicable is None and amounts.coupon_reason is None


# trace: FR-026, AC-UC-005-020, AC-UC-005-022
class TestCouponApplicability:
    """Step 3: period (inclusive both ends, seconds) is judged before
    the minimum purchase amount.
    """

    def test_valid_from_exactly_is_applicable(self):
        amounts = pricing.calculate([(1000, 1)], _coupon(valid_from=AT), AT)
        assert amounts.coupon_applicable is True
        assert amounts.discount_amount == 100

    def test_one_second_before_valid_from_is_not_yet_valid(self):
        amounts = pricing.calculate([(1000, 1)], _coupon(valid_from=AT + timedelta(seconds=1)), AT)
        assert amounts.coupon_applicable is False
        assert amounts.coupon_reason == pricing.REASON_NOT_YET_VALID
        assert amounts.discount_amount == 0
        assert amounts.total == 1000 + 500 + 150

    def test_valid_to_exactly_is_applicable(self):
        amounts = pricing.calculate([(1000, 1)], _coupon(valid_to=AT), AT)
        assert amounts.coupon_applicable is True

    def test_one_second_after_valid_to_is_expired(self):
        amounts = pricing.calculate([(1000, 1)], _coupon(valid_to=AT - timedelta(seconds=1)), AT)
        assert amounts.coupon_applicable is False
        assert amounts.coupon_reason == pricing.REASON_EXPIRED
        assert amounts.discount_amount == 0

    def test_subtotal_equal_to_minimum_is_applicable(self):
        amounts = pricing.calculate([(3000, 1)], _coupon(minimum=3000), AT)
        assert amounts.coupon_applicable is True
        assert amounts.discount_amount == 300

    def test_subtotal_one_yen_below_minimum_is_not_applicable_and_coupon_stays(self):
        amounts = pricing.calculate([(2999, 1)], _coupon(minimum=3000), AT)
        assert amounts.coupon_applicable is False
        assert amounts.coupon_reason == pricing.REASON_BELOW_MINIMUM
        assert amounts.discount_amount == 0

    def test_period_is_judged_before_minimum(self):
        amounts = pricing.calculate(
            [(100, 1)], _coupon(minimum=3000, valid_to=AT - timedelta(seconds=1)), AT
        )
        assert amounts.coupon_reason == pricing.REASON_EXPIRED

    def test_fixed_discount_never_makes_negative_amounts(self):
        amounts = pricing.calculate([(300, 1)], _coupon("fixed", 9_999_999), AT)
        assert amounts.discount_amount == 300
        assert amounts.discounted_subtotal == 0
        assert amounts.shipping_fee == 500
        assert amounts.tax == 50
        assert amounts.total == 550

    def test_percent_100_discounts_whole_subtotal(self):
        amounts = pricing.calculate([(4321, 1)], _coupon("percent", 100), AT)
        assert amounts.discount_amount == 4321
        assert amounts.discounted_subtotal == 0


# trace: FR-026, AC-UC-004-017, AC-UC-004-018
class TestShippingBoundary:
    """Step 6: free shipping when the discounted subtotal is 5,000 yen
    or more (4,999 / 5,000 / 5,001).
    """

    @pytest.mark.parametrize("subtotal, shipping", [(4999, 500), (5000, 0), (5001, 0)])
    def test_shipping_threshold(self, subtotal, shipping):
        amounts = pricing.calculate([(subtotal, 1)], None, AT)
        assert amounts.shipping_fee == shipping
        assert amounts.tax == (subtotal + shipping) * 10 // 100

    def test_threshold_uses_discounted_subtotal(self):
        # subtotal 5,000 but 1 yen discount -> 4,999 after discount ->
        # shipping 500
        amounts = pricing.calculate([(5000, 1)], _coupon("fixed", 1), AT)
        assert amounts.discounted_subtotal == 4999
        assert amounts.shipping_fee == 500

    def test_subtotal_is_sum_of_price_times_quantity(self):
        amounts = pricing.calculate([(1200, 3), (550, 2)], None, AT)
        assert amounts.subtotal == 1200 * 3 + 550 * 2


# trace: FR-026
class TestDiscountFor:
    def test_fixed_is_min_of_value_and_subtotal(self):
        assert pricing.discount_for(_coupon("fixed", 1000), 999) == 999
        assert pricing.discount_for(_coupon("fixed", 1000), 1001) == 1000

    def test_percent_is_truncated(self):
        assert pricing.discount_for(_coupon("percent", 15), 1999) == 299
