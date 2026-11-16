# trace: FR-026, NFR-LG-02
"""FR-026 注文金額計算 (BR-06..BR-09, BR-17, CMN-30, CMN-31).

Expected values are the worked examples of 機能要件 6.14.4 計算例 and 業務要件
7.2.3〜7.2.6, and the acceptance criteria AC-UC-005-001..004, AC-UC-004-017,
AC-UC-004-018, AC-UC-003-013. Nothing here is derived from the current
behaviour of the production code.
"""

from datetime import datetime, timedelta, timezone

import pytest

from core import constants
from core.pricing import (
    CouponTerms,
    calculate,
    coupon_unavailable_reason,
    discount_amount_for,
    tax_included_price,
)

JST = timezone(timedelta(hours=9))
NOW = datetime(2027, 4, 15, 10, 0, 0, tzinfo=JST)


# trace: FR-026
def terms(
    discount_type=constants.DiscountType.RATE,
    discount_value=10,
    min_purchase_amount=0,
    valid_from=datetime(2027, 4, 1, 0, 0, 0, tzinfo=JST),
    valid_to=datetime(2027, 4, 30, 23, 59, 59, tzinfo=JST),
):
    """A coupon (D-07) expressed as the conditions FR-026 judges."""
    return CouponTerms(
        coupon_code="CPN-TEST",
        coupon_name="検証クーポン",
        discount_type=discount_type,
        discount_value=discount_value,
        min_purchase_amount=min_purchase_amount,
        valid_from=valid_from,
        valid_to=valid_to,
    )


# trace: FR-026
@pytest.mark.parametrize(
    ("lines", "coupon", "expected"),
    [
        # 6.14.4 例1 / BR-09: 小計5,000円・クーポンなし
        ([(5000, 1)], None, (5000, 0, 5000, 0, 500, 5500)),
        # 6.14.4 例2 / AC-UC-004-017: 小計4,999円・クーポンなし
        ([(4999, 1)], None, (4999, 0, 4999, 500, 549, 6048)),
        # 6.14.4 例3 / AC-UC-005-001: 小計5,550円・定率10%
        ([(5550, 1)], terms(constants.DiscountType.RATE, 10), (5550, 555, 4995, 500, 549, 6044)),
        # 6.14.4 例4 / AC-UC-005-002: 小計6,000円・定額1,000円
        ([(6000, 1)], terms(constants.DiscountType.FIXED, 1000), (6000, 1000, 5000, 0, 500, 5500)),
        # 6.14.4 例5 / AC-UC-005-003: 小計800円・定額1,000円（最低購入金額0円）
        ([(800, 1)], terms(constants.DiscountType.FIXED, 1000), (800, 800, 0, 500, 50, 550)),
        # 6.14.4 例6 / AC-UC-005-004: 小計1,999円・定率15%（299.85 を切り捨て）
        ([(1999, 1)], terms(constants.DiscountType.RATE, 15), (1999, 299, 1700, 500, 220, 2420)),
    ],
)
def test_worked_examples_of_fr026(lines, coupon, expected):
    """FR-026 6.14.4 の計算例どおりの内訳を返す."""
    result = calculate(lines, coupon, NOW)
    assert (
        result.subtotal,
        result.discount_amount,
        result.discounted_subtotal,
        result.shipping_fee,
        result.tax_amount,
        result.total_amount,
    ) == expected


# trace: FR-026
def test_subtotal_is_the_sum_of_unit_price_times_quantity():
    """FR-026 手順1: 小計＝Σ（税抜価格×数量）."""
    result = calculate([(1200, 3), (450, 2)], None, NOW)
    assert result.subtotal == 1200 * 3 + 450 * 2


# trace: FR-026
def test_empty_cart_returns_zero_amounts_without_coupon():
    """FR-026 手順1: 明細0件は全額0円、クーポン未適用なら適用可否なし."""
    result = calculate([], None, NOW)
    assert (result.subtotal, result.discount_amount, result.discounted_subtotal) == (0, 0, 0)
    assert (result.shipping_fee, result.tax_amount, result.total_amount) == (0, 0, 0)
    assert result.coupon_applicable is None
    assert result.coupon_unavailable_reason is None


# trace: FR-026
def test_empty_cart_with_coupon_is_not_applicable_with_cart_empty_reason():
    """FR-026 例7 / AC-UC-004-016: 明細0件でもクーポンは外さず適用不可とする."""
    result = calculate([], terms(), NOW)
    assert result.total_amount == 0
    assert result.coupon_applicable is False
    assert result.coupon_unavailable_reason == constants.CouponUnavailableReason.CART_EMPTY


# trace: FR-026
@pytest.mark.parametrize(
    ("subtotal", "expected_shipping"),
    [(4999, 500), (5000, 0), (5001, 0), (1, 500)],
)
def test_shipping_fee_boundary_at_five_thousand_yen(subtotal, expected_shipping):
    """BR-07: 割引後小計5,000円ちょうどは送料0円、4,999円は500円."""
    result = calculate([(subtotal, 1)], None, NOW)
    assert result.shipping_fee == expected_shipping


# trace: FR-026
def test_shipping_is_judged_on_the_discounted_subtotal_not_the_subtotal():
    """BR-07 数値例: 小計5,550円でも割引後4,995円なら送料500円."""
    result = calculate([(5550, 1)], terms(constants.DiscountType.RATE, 10), NOW)
    assert result.discounted_subtotal == 4995
    assert result.shipping_fee == 500


# trace: FR-026
@pytest.mark.parametrize(
    ("discounted_subtotal", "shipping_fee", "expected_tax"),
    [(5000, 0, 500), (4999, 500, 549), (4995, 500, 549), (1700, 500, 220), (0, 500, 50)],
)
def test_consumption_tax_is_truncated_ten_percent_of_subtotal_plus_shipping(
    discounted_subtotal, shipping_fee, expected_tax
):
    """BR-08 7.2.5 の表: 消費税額＝（割引後小計＋送料）×10÷100 の切り捨て."""
    result = calculate([(discounted_subtotal, 1)], None, NOW)
    assert result.shipping_fee == shipping_fee
    assert result.tax_amount == expected_tax


# trace: FR-026
def test_total_is_discounted_subtotal_plus_shipping_plus_tax():
    """BR-09: 合計金額＝割引後小計＋送料＋消費税額（再度の端数処理なし）."""
    result = calculate([(3333, 2)], None, NOW)
    assert result.total_amount == (
        result.discounted_subtotal + result.shipping_fee + result.tax_amount
    )


# trace: FR-026
def test_fixed_discount_never_exceeds_the_subtotal():
    """BR-06: 定額の割引額＝min(割引値, 小計)、割引後小計は0円未満にならない."""
    assert discount_amount_for(terms(constants.DiscountType.FIXED, 1000), 800) == 800
    assert discount_amount_for(terms(constants.DiscountType.FIXED, 1000), 1000) == 1000
    assert discount_amount_for(terms(constants.DiscountType.FIXED, 1000), 1001) == 1000
    result = calculate([(800, 1)], terms(constants.DiscountType.FIXED, 1000), NOW)
    assert result.discounted_subtotal == 0


# trace: FR-026
@pytest.mark.parametrize(
    ("rate", "subtotal", "expected_discount"),
    [(10, 5550, 555), (15, 1999, 299), (1, 99, 0), (100, 1234, 1234)],
)
def test_rate_discount_truncates_fractions_below_one_yen(rate, subtotal, expected_discount):
    """BR-06 / CMN-30: 定率の割引額は1円未満切り捨て."""
    assert discount_amount_for(terms(constants.DiscountType.RATE, rate), subtotal) == expected_discount


# trace: FR-026
@pytest.mark.parametrize(
    ("moment", "expected_reason"),
    [
        # AC-UC-005-012: 有効開始日時の1秒前
        (datetime(2027, 3, 31, 23, 59, 59, tzinfo=JST), constants.CouponUnavailableReason.BEFORE_PERIOD),
        # AC-UC-005-013: 有効開始日時ちょうどは有効（両端を含む）
        (datetime(2027, 4, 1, 0, 0, 0, tzinfo=JST), None),
        # AC-UC-005-014: 有効終了日時ちょうどは有効
        (datetime(2027, 4, 30, 23, 59, 59, tzinfo=JST), None),
        # AC-UC-005-015: 有効終了日時の1秒後
        (datetime(2027, 5, 1, 0, 0, 0, tzinfo=JST), constants.CouponUnavailableReason.AFTER_PERIOD),
    ],
)
def test_coupon_validity_period_includes_both_ends(moment, expected_reason):
    """BR-04 / 7.2.2 数値例: 有効開始日時 ≦ 判定時刻 ≦ 有効終了日時."""
    assert coupon_unavailable_reason(terms(), 10000, 1, moment) == expected_reason


# trace: FR-026
@pytest.mark.parametrize(
    ("subtotal", "expected_reason"),
    [
        (2999, constants.CouponUnavailableReason.MIN_PURCHASE),  # AC-UC-005-017
        (3000, None),  # AC-UC-005-016: 最低購入金額と一致
        (3001, None),
    ],
)
def test_minimum_purchase_amount_boundary(subtotal, expected_reason):
    """BR-03: 小計が最低購入金額以上の場合に限り適用できる."""
    coupon = terms(min_purchase_amount=3000)
    assert coupon_unavailable_reason(coupon, subtotal, 1, NOW) == expected_reason


# trace: FR-026
def test_period_is_judged_before_the_minimum_purchase_amount():
    """FR-026 手順3 / AC-UC-005-030: ①有効期間 を ②最低購入金額 より先に判定する."""
    coupon = terms(min_purchase_amount=3000)
    reason = coupon_unavailable_reason(
        coupon, 10, 1, datetime(2027, 5, 1, 0, 0, 0, tzinfo=JST)
    )
    assert reason == constants.CouponUnavailableReason.AFTER_PERIOD


# trace: FR-026
def test_cart_empty_reason_wins_over_other_conditions():
    """FR-026 手順1: 明細0件は他の判定より先に「カート明細0件」とする."""
    coupon = terms(min_purchase_amount=3000)
    reason = coupon_unavailable_reason(
        coupon, 0, 0, datetime(2027, 5, 1, 0, 0, 0, tzinfo=JST)
    )
    assert reason == constants.CouponUnavailableReason.CART_EMPTY


# trace: FR-026
def test_discount_is_zero_when_the_applied_coupon_does_not_meet_its_conditions():
    """BR-06 例外 / AC-UC-005-020: 条件不成立のクーポンは割引額0円のまま残る."""
    result = calculate([(2999, 1)], terms(min_purchase_amount=3000), NOW)
    assert result.discount_amount == 0
    assert result.discounted_subtotal == 2999
    assert result.coupon_applicable is False
    assert result.coupon_unavailable_reason == constants.CouponUnavailableReason.MIN_PURCHASE


# trace: FR-026
def test_applicable_coupon_reports_no_unavailable_reason():
    """FR-026 手順4: 条件を満たすクーポンは適用可否＝可・理由なし."""
    result = calculate([(5550, 1)], terms(constants.DiscountType.RATE, 10), NOW)
    assert result.coupon_applicable is True
    assert result.coupon_unavailable_reason is None


# trace: FR-026
@pytest.mark.parametrize(
    ("price_excluding_tax", "expected"),
    [(0, 0), (1, 1), (9, 9), (99, 108), (1980, 2178), (5550, 6105), (9999999, 10999998)],
)
def test_tax_included_price_truncates_fractions(price_excluding_tax, expected):
    """BR-17 / AC-UC-003-013: 税込価格＝税抜価格×110÷100 の1円未満切り捨て."""
    assert tax_included_price(price_excluding_tax) == expected


# trace: FR-026
def test_every_amount_is_a_non_negative_integer_yen():
    """FR-026 6.14.6 事後条件: 返す金額はすべて0以上の整数の円."""
    result = calculate([(1, 1)], terms(constants.DiscountType.FIXED, 9_999_999), NOW)
    values = [
        result.subtotal,
        result.discount_amount,
        result.discounted_subtotal,
        result.shipping_fee,
        result.tax_amount,
        result.total_amount,
    ]
    assert all(isinstance(value, int) and value >= 0 for value in values)


# trace: FR-026
def test_calculation_does_not_depend_on_coupon_rows_without_a_period():
    """FR-026: 有効開始/終了日時が未設定の条件では期間判定を行わない."""
    coupon = terms(valid_from=None, valid_to=None)
    assert coupon_unavailable_reason(coupon, 100, 1, NOW) is None
