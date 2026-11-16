# trace: FR-020, FR-021, FR-022, FR-023, FR-024, FR-025, FR-026
"""カート機能 FR-020〜FR-025（BR-01, BR-02, BR-03, BR-04, BR-10）.

Expected results come from 機能要件 6.8〜6.13, 業務要件 BR-01〜BR-04/BR-10 and
the acceptance criteria AC-UC-004-*, AC-UC-005-*. Adding to the cart never
allocates stock (BR-10); the quantity cap is 10 per 在庫単位 (BR-01).
"""

from datetime import timedelta

import pytest

from core import constants, errors
from core.errors import AppError
from core.models import Cart, CartItem
from core.services import carts


# trace: FR-021
def cart_with(factory, buyer, sku, quantity, coupon=None):
    """利用中カートに明細を1件持たせる（事前状態の準備）."""
    cart = factory.cart(buyer, coupon=coupon)
    factory.cart_item(cart, sku, quantity)
    return cart


# trace: FR-020
def test_viewing_the_cart_creates_one_empty_active_cart(factory):
    """ST-CART-01 / AC-UC-004-020: 利用中カートが無ければ空のカートを1件作成する."""
    buyer = factory.buyer()
    view = carts.view_cart(buyer, factory.at)
    assert view.lines == []
    assert view.amounts.total_amount == 0
    assert Cart.objects.filter(buyer=buyer, status=constants.CartStatus.ACTIVE).count() == 1
    carts.view_cart(buyer, factory.at)
    assert Cart.objects.filter(buyer=buyer, status=constants.CartStatus.ACTIVE).count() == 1


# trace: FR-021, FR-026
def test_adding_an_item_creates_a_line_and_leaves_the_stock_untouched(factory):
    """BR-10 / AC-UC-004-001: カート投入では在庫を引き当てない."""
    buyer = factory.buyer()
    sku = factory.sku(price=1000, stock_quantity=7)
    view = carts.add_item(buyer, sku_id=sku.id, quantity=2, at=factory.at)
    sku.refresh_from_db()
    assert [(line.sku.id, line.item.quantity) for line in view.lines] == [(sku.id, 2)]
    assert sku.stock_quantity == 7
    assert view.amounts.subtotal == 2000


# trace: FR-021
def test_adding_the_same_sku_sums_the_quantity_up_to_ten(factory):
    """BR-01 / AC-UC-004-002: 8個＋2個＝10個は受け付ける."""
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=20)
    cart_with(factory, buyer, sku, 8)
    view = carts.add_item(buyer, sku_id=sku.id, quantity=2, at=factory.at)
    assert view.lines[0].item.quantity == 10


# trace: FR-021
def test_adding_beyond_ten_is_refused_and_keeps_the_current_quantity(factory):
    """BR-01 / AC-UC-004-003: 8個＋3個＝11個は数量上限超過で受け付けない."""
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=20)
    cart_with(factory, buyer, sku, 8)
    with pytest.raises(AppError) as raised:
        carts.add_item(buyer, sku_id=sku.id, quantity=3, at=factory.at)
    assert raised.value.code == errors.QUANTITY_LIMIT_EXCEEDED
    assert raised.value.context["max_quantity"] == 10
    assert raised.value.context["current_quantity"] == 8
    assert raised.value.context["requested_quantity"] == 11
    assert CartItem.objects.get(sku=sku).quantity == 8


# trace: FR-021
def test_adding_eleven_at_once_is_refused(factory):
    """BR-01 / AC-UC-004-004: 新規追加で数量11は受け付けない."""
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=20)
    with pytest.raises(AppError) as raised:
        carts.add_item(buyer, sku_id=sku.id, quantity=11, at=factory.at)
    assert raised.value.code == errors.QUANTITY_LIMIT_EXCEEDED
    assert CartItem.objects.count() == 0


# trace: FR-021
def test_quantity_cap_is_counted_per_sku_not_per_product(factory):
    """BR-01 / AC-UC-004-007: 同一商品でも在庫単位が異なれば別に数える."""
    buyer = factory.buyer()
    product = factory.product()
    first = factory.sku(product=product, stock_quantity=20, variant_name="S")
    second = factory.sku(product=product, stock_quantity=20, variant_name="M")
    carts.add_item(buyer, sku_id=first.id, quantity=10, at=factory.at)
    view = carts.add_item(buyer, sku_id=second.id, quantity=10, at=factory.at)
    assert sorted(line.item.quantity for line in view.lines) == [10, 10]


# trace: FR-021
def test_adding_up_to_the_stock_quantity_is_accepted(factory):
    """AC-UC-004-008: 合算数量が在庫数量と一致する追加は受け付ける."""
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=5)
    view = carts.add_item(buyer, sku_id=sku.id, quantity=5, at=factory.at)
    assert view.lines[0].item.quantity == 5


# trace: FR-021
@pytest.mark.parametrize(("stock", "quantity"), [(5, 6), (0, 1)])
def test_adding_more_than_the_stock_quantity_is_out_of_stock(factory, stock, quantity):
    """AC-UC-004-009 / AC-UC-004-010: 在庫数量を超える追加は在庫不足とする."""
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=stock)
    with pytest.raises(AppError) as raised:
        carts.add_item(buyer, sku_id=sku.id, quantity=quantity, at=factory.at)
    assert raised.value.code == errors.OUT_OF_STOCK
    shortage = raised.value.context["shortages"][0]
    assert shortage["sku_id"] == sku.id
    assert shortage["stock_quantity"] == stock
    assert CartItem.objects.count() == 0


# trace: FR-021
def test_quantity_limit_is_judged_before_the_stock(factory):
    """AC-UC-004-027: 数量上限超過と在庫不足の両方に該当する場合は上限超過とする."""
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=3)
    with pytest.raises(AppError) as raised:
        carts.add_item(buyer, sku_id=sku.id, quantity=11, at=factory.at)
    assert raised.value.code == errors.QUANTITY_LIMIT_EXCEEDED


# trace: FR-021
@pytest.mark.parametrize(
    ("quantity", "rule"),
    [
        ("0", "1以上"),
        ("-1", "1以上"),
        ("abc", "整数"),
        ("", "整数"),
        (None, "整数"),
        ("１", "整数"),
    ],
)
def test_invalid_quantity_is_an_input_error(factory, quantity, rule):
    """AC-UC-004-012 / CMN-15: 数量の形式不正・1未満は入力エラー（理由まで確認）."""
    buyer = factory.buyer()
    sku = factory.sku()
    with pytest.raises(AppError) as raised:
        carts.add_item(buyer, sku_id=sku.id, quantity=quantity, at=factory.at)
    assert raised.value.code == errors.VALIDATION_ERROR
    assert rule in raised.value.field_reasons()["quantity"][0]


# trace: FR-021
def test_input_is_judged_before_the_existence_of_the_sku(factory):
    """CMN-14 / AC-UC-004-012: ③入力 を ④対象の存在 より先に判定する."""
    buyer = factory.buyer()
    with pytest.raises(AppError) as raised:
        carts.add_item(buyer, sku_id=999999, quantity="abc", at=factory.at)
    assert raised.value.code == errors.VALIDATION_ERROR


# trace: FR-021
def test_unknown_or_unpublished_sku_is_not_found(factory):
    """CMN-18 / AC-UC-004-013: 存在しない・非公開商品の在庫単位は対象なし."""
    buyer = factory.buyer()
    hidden = factory.sku(product=factory.product(is_published=False))
    with pytest.raises(AppError) as unknown:
        carts.add_item(buyer, sku_id=999999, quantity=1, at=factory.at)
    with pytest.raises(AppError) as unpublished:
        carts.add_item(buyer, sku_id=hidden.id, quantity=1, at=factory.at)
    assert unknown.value.code == unpublished.value.code == errors.NOT_FOUND
    assert unknown.value.message == unpublished.value.message


# trace: FR-021
@pytest.mark.parametrize("sku_id", ["abc", "", None, "１", "1.5", True])
def test_invalid_sku_identifier_is_an_input_error(factory, sku_id):
    """FR-021 6.9.3 / CMN-15: 在庫単位IDが整数でない場合は入力エラーとする.

    数量には正しい値を与え、この条件だけに到達させる（対象なしでもない）。
    """
    buyer = factory.buyer()
    factory.sku(stock_quantity=5)
    with pytest.raises(AppError) as raised:
        carts.add_item(buyer, sku_id=sku_id, quantity=1, at=factory.at)
    assert raised.value.code == errors.VALIDATION_ERROR
    assert raised.value.field_reasons()["sku_id"] == ["在庫単位IDは整数で指定してください。"]


# trace: FR-021
def test_both_invalid_identifier_and_quantity_are_reported_together(factory):
    """CMN-16 / FR-021 6.9.4 手順: 条件を満たさない全項目をまとめて通知する."""
    buyer = factory.buyer()
    with pytest.raises(AppError) as raised:
        carts.add_item(buyer, sku_id="abc", quantity="xyz", at=factory.at)
    assert set(raised.value.field_reasons()) == {"sku_id", "quantity"}


# trace: FR-022
@pytest.mark.parametrize(
    ("quantity", "reason"),
    [
        ("abc", "数量は整数で指定してください。"),
        ("", "数量は整数で指定してください。"),
        (None, "数量は整数で指定してください。"),
        ("１", "数量は整数で指定してください。"),
        ("0", "数量は1以上で指定してください。"),
        ("-1", "数量は1以上で指定してください。"),
    ],
)
def test_invalid_quantity_of_a_change_is_an_input_error(factory, quantity, reason):
    """FR-022 6.10.3 / CMN-15: 数量が整数でない・1未満の場合は入力エラーとする.

    明細は実在するものを指定し、入力の条件だけに到達させる（CMN-14 ③→④）。
    """
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=9)
    cart = factory.cart(buyer)
    item = factory.cart_item(cart, sku, 3)

    with pytest.raises(AppError) as raised:
        carts.change_quantity(buyer, cart_item_id=item.id, quantity=quantity, at=factory.at)
    assert raised.value.code == errors.VALIDATION_ERROR
    assert raised.value.field_reasons()["quantity"] == [reason]
    item.refresh_from_db()
    assert item.quantity == 3


# trace: FR-022
def test_invalid_quantity_is_judged_before_the_cart_item_is_looked_up(factory):
    """CMN-14 / AC-UC-004-012: ③入力 を ④対象の存在 より先に判定する（数量変更）."""
    buyer = factory.buyer()
    with pytest.raises(AppError) as raised:
        carts.change_quantity(buyer, cart_item_id=999999, quantity="abc", at=factory.at)
    assert raised.value.code == errors.VALIDATION_ERROR


# trace: FR-022
def test_changing_the_quantity_recalculates_the_amounts(factory):
    """FR-022 / AC-UC-004-005: 2個から10個への変更を受け付け金額を再計算する."""
    buyer = factory.buyer()
    sku = factory.sku(price=500, stock_quantity=20)
    cart = cart_with(factory, buyer, sku, 2)
    item = CartItem.objects.get(cart=cart)
    view = carts.change_quantity(buyer, cart_item_id=item.id, quantity=10, at=factory.at)
    assert view.lines[0].item.quantity == 10
    assert view.amounts.subtotal == 5000
    assert view.amounts.shipping_fee == 0


# trace: FR-022
def test_changing_the_quantity_above_ten_is_refused(factory):
    """BR-01 / AC-UC-004-006: 10個から11個への変更は受け付けず10個のまま."""
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=20)
    cart = cart_with(factory, buyer, sku, 10)
    item = CartItem.objects.get(cart=cart)
    with pytest.raises(AppError) as raised:
        carts.change_quantity(buyer, cart_item_id=item.id, quantity=11, at=factory.at)
    assert raised.value.code == errors.QUANTITY_LIMIT_EXCEEDED
    item.refresh_from_db()
    assert item.quantity == 10


# trace: FR-022
def test_changing_to_a_quantity_above_the_stock_is_out_of_stock(factory):
    """AC-UC-004-011: 数量を減らす変更でも在庫数量を超える場合は在庫不足."""
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=20)
    cart = cart_with(factory, buyer, sku, 9)
    item = CartItem.objects.get(cart=cart)
    sku.stock_quantity = 3
    sku.save(update_fields=["stock_quantity"])
    with pytest.raises(AppError) as raised:
        carts.change_quantity(buyer, cart_item_id=item.id, quantity=5, at=factory.at)
    assert raised.value.code == errors.OUT_OF_STOCK
    item.refresh_from_db()
    assert item.quantity == 9


# trace: FR-022, FR-023
def test_other_buyers_and_ordered_cart_items_are_not_found(factory):
    """AC-UC-004-014 / CMN-04: 他の購入者・注文済カート・存在しない明細は対象なし."""
    owner = factory.buyer()
    other = factory.buyer()
    sku = factory.sku(stock_quantity=10)
    owned_item = CartItem.objects.get(cart=cart_with(factory, owner, sku, 1))
    ordered_cart = factory.cart(other, status=constants.CartStatus.ORDERED)
    ordered_item = factory.cart_item(ordered_cart, sku, 1)

    with pytest.raises(AppError) as foreign:
        carts.change_quantity(other, cart_item_id=owned_item.id, quantity=2, at=factory.at)
    with pytest.raises(AppError) as ordered:
        carts.change_quantity(other, cart_item_id=ordered_item.id, quantity=2, at=factory.at)
    with pytest.raises(AppError) as missing:
        carts.remove_item(other, cart_item_id=999999, at=factory.at)
    assert foreign.value.code == ordered.value.code == missing.value.code == errors.NOT_FOUND


# trace: FR-023, FR-026
def test_removing_a_line_recalculates_the_amounts_and_keeps_the_stock(factory):
    """FR-023 / AC-UC-004-015: 明細を削除しても在庫数量は変わらない."""
    buyer = factory.buyer()
    first = factory.sku(price=1000, stock_quantity=10)
    second = factory.sku(price=2000, stock_quantity=10)
    cart = factory.cart(buyer)
    item = factory.cart_item(cart, first, 1)
    factory.cart_item(cart, second, 1, added_at=factory.at + timedelta(seconds=1))

    view = carts.remove_item(buyer, cart_item_id=item.id, at=factory.at)
    first.refresh_from_db()
    assert [line.sku.id for line in view.lines] == [second.id]
    assert view.amounts.subtotal == 2000
    assert first.stock_quantity == 10


# trace: FR-023, FR-026
def test_removing_every_line_keeps_the_coupon_and_zeroes_the_amounts(factory):
    """AC-UC-004-016: 全明細を削除してもクーポンの適用は維持し金額は0円."""
    buyer = factory.buyer()
    sku = factory.sku(price=1000, stock_quantity=10)
    coupon = factory.coupon(discount_type=constants.DiscountType.FIXED, discount_value=100)
    cart = cart_with(factory, buyer, sku, 1, coupon=coupon)
    item = CartItem.objects.get(cart=cart)

    view = carts.remove_item(buyer, cart_item_id=item.id, at=factory.at)
    assert view.coupon is not None
    assert view.amounts.total_amount == 0
    assert view.coupon_applicable is False
    assert view.coupon_unavailable_reason == constants.CouponUnavailableReason.CART_EMPTY


# trace: FR-020, FR-026
def test_cart_amounts_follow_fr026_at_the_four_thousand_nine_hundred_boundary(factory):
    """AC-UC-004-017 / AC-UC-004-018: 小計4,999円と5,000円の内訳."""
    buyer = factory.buyer()
    sku = factory.sku(price=4999, stock_quantity=10)
    cart = cart_with(factory, buyer, sku, 1)
    view = carts.view_cart(buyer, factory.at)
    assert (view.amounts.shipping_fee, view.amounts.tax_amount, view.amounts.total_amount) == (
        500,
        549,
        6048,
    )

    item = CartItem.objects.get(cart=cart)
    sku.price = 5000
    sku.save(update_fields=["price"])
    view = carts.change_quantity(buyer, cart_item_id=item.id, quantity=1, at=factory.at)
    assert (view.amounts.shipping_fee, view.amounts.tax_amount, view.amounts.total_amount) == (
        0,
        500,
        5500,
    )


# trace: FR-020, FR-026
def test_cart_lines_use_the_price_at_the_moment_of_the_enquiry(factory):
    """BR-19 / AC-UC-004-019: カートの単価は照会時点の税抜価格とする."""
    buyer = factory.buyer()
    sku = factory.sku(price=1000, stock_quantity=10)
    cart_with(factory, buyer, sku, 2)
    sku.price = 1500
    sku.save(update_fields=["price"])
    view = carts.view_cart(buyer, factory.at)
    assert view.lines[0].unit_price == 1500
    assert view.lines[0].line_amount == 3000
    assert view.lines[0].unit_price_incl_tax == 1650  # BR-17 税込価格


# trace: FR-024
def test_coupon_code_is_normalized_before_the_judgement(factory):
    """D-07-02 / AC-UC-005-005: 前後空白を除去し英大文字に正規化して適用する."""
    buyer = factory.buyer()
    sku = factory.sku(price=1000, stock_quantity=10)
    cart_with(factory, buyer, sku, 1)
    factory.coupon(code="SPRING-2027")
    view = carts.apply_coupon(buyer, coupon_code="  spring-2027 ", at=factory.at)
    assert view.coupon.coupon_code == "SPRING-2027"
    assert carts.normalize_coupon_code("  abc ") == "ABC"


# trace: FR-024
def test_twenty_character_code_is_accepted(factory):
    """AC-UC-005-006: 英大文字・数字・ハイフンの20文字は形式を満たす."""
    buyer = factory.buyer()
    sku = factory.sku(price=1000, stock_quantity=10)
    cart_with(factory, buyer, sku, 1)
    code = "A1234567890123456789"[:20]
    factory.coupon(code=code)
    view = carts.apply_coupon(buyer, coupon_code=code, at=factory.at)
    assert view.coupon.coupon_code == code


# trace: FR-024
@pytest.mark.parametrize("code", ["A" * 21, "ABC_DEF", "   ", "", None, "クーポン"])
def test_invalid_coupon_code_format_is_an_input_error(factory, code):
    """AC-UC-005-007: 形式不正のクーポンコードは入力エラー."""
    buyer = factory.buyer()
    sku = factory.sku(price=1000, stock_quantity=10)
    cart_with(factory, buyer, sku, 1)
    with pytest.raises(AppError) as raised:
        carts.apply_coupon(buyer, coupon_code=code, at=factory.at)
    assert raised.value.code == errors.VALIDATION_ERROR
    assert "coupon_code" in raised.value.field_reasons()


# trace: FR-024
def test_applying_to_an_empty_cart_is_a_business_error_after_the_format_check(factory):
    """AC-UC-005-008: 空カートはカートが空の業務エラー、形式判定を先に行う."""
    buyer = factory.buyer()
    factory.cart(buyer)
    factory.coupon(code="EMPTYCART")
    with pytest.raises(AppError) as business:
        carts.apply_coupon(buyer, coupon_code="EMPTYCART", at=factory.at)
    assert business.value.code == errors.CART_EMPTY
    with pytest.raises(AppError) as invalid:
        carts.apply_coupon(buyer, coupon_code="_bad_", at=factory.at)
    assert invalid.value.code == errors.VALIDATION_ERROR


# trace: FR-024
def test_only_one_coupon_can_be_applied(factory):
    """BR-02 / AC-UC-005-009 / AC-UC-005-010: 2枚目も同じコードの再適用も不可."""
    buyer = factory.buyer()
    sku = factory.sku(price=10000, stock_quantity=10)
    applied = factory.coupon(code="FIRST")
    factory.coupon(code="SECOND")
    cart_with(factory, buyer, sku, 1, coupon=applied)

    for code in ("SECOND", "FIRST"):
        with pytest.raises(AppError) as raised:
            carts.apply_coupon(buyer, coupon_code=code, at=factory.at)
        assert raised.value.code == errors.COUPON_ALREADY_APPLIED
        assert raised.value.context["coupon_code"] == "FIRST"
    assert carts.get_active_cart(buyer).coupon.coupon_code == "FIRST"


# trace: FR-024
def test_unknown_coupon_code_is_a_business_error(factory):
    """AC-UC-005-011: 登録されていないコードはクーポンなしの業務エラー."""
    buyer = factory.buyer()
    sku = factory.sku(price=1000, stock_quantity=10)
    cart_with(factory, buyer, sku, 1)
    with pytest.raises(AppError) as raised:
        carts.apply_coupon(buyer, coupon_code="NO-SUCH-CODE", at=factory.at)
    assert raised.value.code == errors.COUPON_NOT_FOUND


# trace: FR-024
@pytest.mark.parametrize(
    ("offset_seconds", "expected_code"),
    [
        (-1, errors.COUPON_NOT_STARTED),  # AC-UC-005-012 有効開始の1秒前
        (0, None),  # AC-UC-005-013 有効開始ちょうど
    ],
)
def test_coupon_start_boundary(factory, offset_seconds, expected_code):
    """BR-04: 有効開始日時ちょうどは適用できる（両端を含む）."""
    buyer = factory.buyer()
    sku = factory.sku(price=1000, stock_quantity=10)
    cart_with(factory, buyer, sku, 1)
    start = factory.at + timedelta(seconds=-offset_seconds) if offset_seconds else factory.at
    factory.coupon(code="PERIOD", valid_from=start, valid_to=start + timedelta(days=1))
    if expected_code is None:
        assert carts.apply_coupon(buyer, coupon_code="PERIOD", at=factory.at).coupon is not None
    else:
        with pytest.raises(AppError) as raised:
            carts.apply_coupon(buyer, coupon_code="PERIOD", at=factory.at)
        assert raised.value.code == expected_code
        assert raised.value.context["valid_from"] is not None


# trace: FR-024
@pytest.mark.parametrize(
    ("offset_seconds", "expected_code"),
    [
        (0, None),  # AC-UC-005-014 有効終了ちょうど
        (-1, errors.COUPON_EXPIRED),  # AC-UC-005-015 有効終了の1秒後
    ],
)
def test_coupon_end_boundary(factory, offset_seconds, expected_code):
    """BR-04: 有効終了日時ちょうどは適用でき、1秒後は有効期間終了."""
    buyer = factory.buyer()
    sku = factory.sku(price=1000, stock_quantity=10)
    cart_with(factory, buyer, sku, 1)
    end = factory.at + timedelta(seconds=offset_seconds)
    factory.coupon(code="ENDING", valid_from=end - timedelta(days=1), valid_to=end)
    if expected_code is None:
        assert carts.apply_coupon(buyer, coupon_code="ENDING", at=factory.at).coupon is not None
    else:
        with pytest.raises(AppError) as raised:
            carts.apply_coupon(buyer, coupon_code="ENDING", at=factory.at)
        assert raised.value.code == expected_code
        assert raised.value.context["valid_to"] is not None


# trace: FR-024
@pytest.mark.parametrize(("subtotal", "accepted"), [(3000, True), (2999, False)])
def test_minimum_purchase_amount_boundary_on_apply(factory, subtotal, accepted):
    """BR-03 / AC-UC-005-016 / AC-UC-005-017: 小計が最低購入金額以上のときだけ適用."""
    buyer = factory.buyer()
    sku = factory.sku(price=subtotal, stock_quantity=10)
    cart_with(factory, buyer, sku, 1)
    factory.coupon(code="MIN3000", min_purchase_amount=3000)
    if accepted:
        assert carts.apply_coupon(buyer, coupon_code="MIN3000", at=factory.at).coupon is not None
    else:
        with pytest.raises(AppError) as raised:
            carts.apply_coupon(buyer, coupon_code="MIN3000", at=factory.at)
        assert raised.value.code == errors.COUPON_MIN_PURCHASE_NOT_MET
        assert raised.value.context == {"min_purchase_amount": 3000, "subtotal": 2999}


# trace: FR-024
def test_period_is_judged_before_the_minimum_purchase_amount_on_apply(factory):
    """AC-UC-005-030: 有効期間 → 最低購入金額 の順に先に該当したエラーを示す."""
    buyer = factory.buyer()
    sku = factory.sku(price=10, stock_quantity=10)
    cart_with(factory, buyer, sku, 1)
    factory.coupon(
        code="EXPIREDMIN",
        min_purchase_amount=3000,
        valid_from=factory.at - timedelta(days=2),
        valid_to=factory.at - timedelta(days=1),
    )
    with pytest.raises(AppError) as raised:
        carts.apply_coupon(buyer, coupon_code="EXPIREDMIN", at=factory.at)
    assert raised.value.code == errors.COUPON_EXPIRED


# trace: FR-024
def test_applying_a_coupon_without_an_active_cart_is_a_business_error(factory):
    """AC-UC-005-008 / FR-024 6.12.4: 利用中カートが無い場合もカートが空とする."""
    buyer = factory.buyer()
    factory.coupon(code="NOCART")
    with pytest.raises(AppError) as raised:
        carts.apply_coupon(buyer, coupon_code="NOCART", at=factory.at)
    assert raised.value.code == errors.CART_EMPTY


# trace: FR-020, FR-026
def test_the_cart_view_of_a_buyer_without_a_cart_is_empty(factory):
    """FR-020 / FR-026 手順1: 利用中カートが無い場合も明細0件・全額0円として扱う."""
    view = carts.build_cart_view(None, factory.at)
    assert view.lines == []
    assert view.total_quantity == 0
    assert view.amounts.total_amount == 0
    assert view.coupon is None


# trace: FR-025, FR-026
def test_clearing_the_coupon_recalculates_without_the_discount(factory):
    """FR-025 / AC-UC-005-018: クーポンを解除すると割引額は0円になる."""
    buyer = factory.buyer()
    sku = factory.sku(price=10000, stock_quantity=10)
    coupon = factory.coupon(discount_type=constants.DiscountType.FIXED, discount_value=1000)
    cart_with(factory, buyer, sku, 1, coupon=coupon)
    assert carts.view_cart(buyer, factory.at).amounts.discount_amount == 1000

    view = carts.clear_coupon(buyer, factory.at)
    assert view.coupon is None
    assert view.amounts.discount_amount == 0
    assert view.amounts.subtotal == 10000


# trace: FR-025
def test_clearing_without_an_applied_coupon_is_not_an_error(factory):
    """AC-UC-005-019: クーポン未適用の状態での解除はエラーとせず変化なし."""
    buyer = factory.buyer()
    view = carts.clear_coupon(buyer, factory.at)
    assert view.coupon is None


# trace: FR-024, FR-026
def test_applied_coupon_stays_but_stops_discounting_when_conditions_break(factory):
    """AC-UC-005-020 / AC-UC-005-021: 条件を外れても自動では外さず、再び満たせば割引する."""
    buyer = factory.buyer()
    sku = factory.sku(price=1500, stock_quantity=10)
    cart = cart_with(factory, buyer, sku, 2)
    factory.coupon(code="MIN3000", min_purchase_amount=3000, discount_value=10)
    carts.apply_coupon(buyer, coupon_code="MIN3000", at=factory.at)

    item = CartItem.objects.get(cart=cart)
    view = carts.change_quantity(buyer, cart_item_id=item.id, quantity=1, at=factory.at)
    assert view.coupon is not None
    assert view.amounts.discount_amount == 0
    assert view.coupon_applicable is False
    assert view.coupon_unavailable_reason == constants.CouponUnavailableReason.MIN_PURCHASE

    view = carts.change_quantity(buyer, cart_item_id=item.id, quantity=2, at=factory.at)
    assert view.coupon_applicable is True
    assert view.amounts.discount_amount == 300


# trace: FR-020, FR-024
def test_cart_view_reports_the_expired_coupon_as_not_applicable(factory):
    """AC-UC-005-022 / MSG-07: 有効終了後は照会時に割引額0円・理由「有効期間終了」."""
    buyer = factory.buyer()
    sku = factory.sku(price=5000, stock_quantity=10)
    coupon = factory.coupon(
        valid_from=factory.at - timedelta(days=2), valid_to=factory.at - timedelta(seconds=1)
    )
    cart_with(factory, buyer, sku, 1, coupon=coupon)
    view = carts.view_cart(buyer, factory.at)
    assert view.amounts.discount_amount == 0
    assert view.coupon_unavailable_reason == constants.CouponUnavailableReason.AFTER_PERIOD


# trace: FR-024
def test_the_same_coupon_can_be_used_by_several_buyers(factory):
    """BR-05 / AC-UC-005-023: クーポンの利用回数は制限しない."""
    coupon_code = "REPEATABLE"
    factory.coupon(code=coupon_code)
    for _ in range(2):
        buyer = factory.buyer()
        sku = factory.sku(price=1000, stock_quantity=10)
        cart_with(factory, buyer, sku, 1)
        assert carts.apply_coupon(buyer, coupon_code=coupon_code, at=factory.at).coupon is not None


# trace: FR-020, FR-021, FR-024
@pytest.mark.parametrize(
    "call",
    [
        lambda user, at: carts.view_cart(user, at),
        lambda user, at: carts.add_item(user, sku_id=1, quantity=1, at=at),
        lambda user, at: carts.change_quantity(user, cart_item_id=1, quantity=1, at=at),
        lambda user, at: carts.remove_item(user, cart_item_id=1, at=at),
        lambda user, at: carts.apply_coupon(user, coupon_code="ABC", at=at),
        lambda user, at: carts.clear_coupon(user, at),
    ],
)
def test_cart_operations_require_a_signed_in_buyer(factory, call):
    """AC-UC-004-021 / AC-UC-004-022 / AC-UC-005-024 / AC-UC-005-025."""
    with pytest.raises(AppError) as unauthenticated:
        call(None, factory.at)
    assert unauthenticated.value.code == errors.AUTHENTICATION_REQUIRED

    with pytest.raises(AppError) as forbidden:
        call(factory.admin(), factory.at)
    assert forbidden.value.code == errors.PERMISSION_DENIED


# trace: FR-020
def test_cart_lines_keep_the_order_in_which_they_were_added(factory):
    """FR-020 6.8.5 / AC-UC-008-015: 明細はカートへ追加した順に並ぶ."""
    buyer = factory.buyer()
    first = factory.sku(code="SKU-B", stock_quantity=10)
    second = factory.sku(code="SKU-A", stock_quantity=10)
    cart = factory.cart(buyer)
    factory.cart_item(cart, first, 1)
    factory.cart_item(cart, second, 1, added_at=factory.at + timedelta(seconds=5))
    view = carts.view_cart(buyer, factory.at)
    assert [line.sku.sku for line in view.lines] == ["SKU-B", "SKU-A"]


# trace: FR-020
def test_total_quantity_sums_every_line(factory):
    """UI-06: カートの合計点数は全明細の数量の合計とする."""
    buyer = factory.buyer()
    cart = factory.cart(buyer)
    factory.cart_item(cart, factory.sku(stock_quantity=10), 3)
    factory.cart_item(
        cart, factory.sku(stock_quantity=10), 4, added_at=factory.at + timedelta(seconds=1)
    )
    assert carts.view_cart(buyer, factory.at).total_quantity == 7
