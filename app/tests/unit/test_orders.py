# trace: FR-030, FR-031, FR-032, FR-033, FR-034, FR-026
"""購入者の注文 FR-030〜FR-034（BR-10, BR-11, BR-13, BR-14, BR-18, BR-19）.

Expected results come from 機能要件 6.15〜6.19, 8.1 状態遷移 (ST-PO-01..ST-PO-04),
業務要件 BR-10〜BR-14/BR-18/BR-19, 外部インターフェース要件 IF-01 and the
acceptance criteria AC-UC-006-*, AC-UC-007-*, AC-UC-008-*, AC-UC-009-*.
"""

from datetime import timedelta

import pytest

from core import constants, errors
from core.errors import AppError
from core.models import Order, OrderStatusHistory, PaymentRecord, Sku
from core.services import orders, payment_gateway


# trace: FR-030
def filled_cart(factory, buyer, lines, coupon=None):
    """利用中カートに複数の明細を追加した状態を作る（追加順を保つ）."""
    cart = factory.cart(buyer, coupon=coupon)
    for index, (sku, quantity) in enumerate(lines):
        factory.cart_item(cart, sku, quantity, added_at=factory.at + timedelta(seconds=index))
    return cart


# trace: FR-031
def stub_response(result, reference="MOCK-ABCDEFGHIJ123456", reason=None, at=None):
    """IF-01 応答（結果・取引参照番号・否認理由・処理日時）のスタブ."""
    return payment_gateway.PaymentResponse(
        result=result, transaction_reference=reference, decline_reason=reason, processed_at=at
    )


# trace: FR-030
def test_confirming_an_order_allocates_stock_and_closes_the_cart(
    factory, shipping_input
):
    """FR-030 6.15.5 / AC-UC-006-001: 注文受付の注文ができ在庫が減りカートは注文済."""
    buyer = factory.buyer()
    first = factory.sku(price=1000, stock_quantity=5)
    second = factory.sku(price=2000, stock_quantity=4)
    cart = filled_cart(factory, buyer, [(first, 2), (second, 1)])

    order = orders.place_order(buyer, shipping_input, factory.at)

    first.refresh_from_db()
    second.refresh_from_db()
    cart.refresh_from_db()
    assert order.status == constants.OrderStatus.CREATED
    assert order.ordered_at == factory.at
    assert order.order_number.startswith("PO-")
    assert len(order.order_number) == 11
    assert (first.stock_quantity, second.stock_quantity) == (3, 3)
    assert cart.status == constants.CartStatus.ORDERED
    assert cart.ordered_at == factory.at
    assert order.subtotal == 1000 * 2 + 2000
    assert [item.sku_id for item in order.items.all()] == [first.id, second.id]


# trace: FR-030
def test_order_items_copy_the_values_of_the_moment_of_confirmation(
    factory, shipping_input
):
    """FR-030 手順14 / BR-19 / AC-UC-006-005: 単価は確定時点の税抜価格で固定する."""
    buyer = factory.buyer()
    sku = factory.sku(price=1200, stock_quantity=10, variant_name="S")
    filled_cart(factory, buyer, [(sku, 2)])

    order = orders.place_order(buyer, shipping_input, factory.at)
    sku.price = 9999
    sku.save(update_fields=["price"])

    item = order.items.get()
    assert (item.unit_price, item.quantity, item.line_amount) == (1200, 2, 2400)
    assert (item.sku_code, item.variant_name) == (sku.sku, "S")
    order.refresh_from_db()
    assert order.subtotal == 2400


# trace: FR-030, FR-026
def test_amounts_are_fixed_with_the_coupon_applied_to_the_cart(factory, shipping_input):
    """AC-UC-006-002 / AC-UC-006-004: 割引後の金額とクーポン内容を注文に記録する."""
    buyer = factory.buyer()
    sku = factory.sku(price=6000, stock_quantity=10)
    coupon = factory.coupon(
        code="FIXED1000", discount_type=constants.DiscountType.FIXED, discount_value=1000
    )
    filled_cart(factory, buyer, [(sku, 1)], coupon=coupon)

    order = orders.place_order(buyer, shipping_input, factory.at)
    assert (order.subtotal, order.discount_amount, order.discounted_subtotal) == (6000, 1000, 5000)
    assert (order.shipping_fee, order.tax_amount, order.total_amount) == (0, 500, 5500)
    assert order.coupon_code == "FIXED1000"
    assert order.discount_type == constants.DiscountType.FIXED
    assert order.discount_value == 1000


# trace: FR-030, FR-026
def test_shipping_fee_boundary_is_applied_to_the_order(factory, shipping_input):
    """AC-UC-006-003: 割引後小計4,999円の注文は送料500円で確定する."""
    buyer = factory.buyer()
    sku = factory.sku(price=4999, stock_quantity=10)
    filled_cart(factory, buyer, [(sku, 1)])
    order = orders.place_order(buyer, shipping_input, factory.at)
    assert (order.shipping_fee, order.tax_amount, order.total_amount) == (500, 549, 6048)


# trace: FR-030
def test_shipping_address_is_stored_without_hyphens_and_whitespace(factory, shipping_input):
    """FR-030 手順15 / AC-UC-006-006: 郵便番号・電話番号はハイフンを除いて登録する."""
    buyer = factory.buyer()
    filled_cart(factory, buyer, [(factory.sku(stock_quantity=5), 1)])
    shipping_input.update(
        {
            "recipient_name": "  検証 花子  ",
            "postal_code": " 123-4567 ",
            "phone_number": "090-1234-5678",
        }
    )
    order = orders.place_order(buyer, shipping_input, factory.at)
    address = order.shipping_address
    assert address.recipient_name == "検証 花子"
    assert address.postal_code == "1234567"
    assert address.phone_number == "09012345678"
    assert address.prefecture_name == "東京都"


# trace: FR-030
def test_shipping_address_upper_bounds_are_accepted(factory, shipping_input):
    """AC-UC-006-007: 氏名50文字・住所各100文字・都道府県47・電話11桁を受け付ける."""
    buyer = factory.buyer()
    filled_cart(factory, buyer, [(factory.sku(stock_quantity=5), 1)])
    shipping_input.update(
        {
            "recipient_name": "あ" * 50,
            "address1": "い" * 100,
            "address2": "う" * 100,
            "prefecture_code": "47",
            "phone_number": "09012345678",
        }
    )
    order = orders.place_order(buyer, shipping_input, factory.at)
    assert order.shipping_address.prefecture_name == "沖縄県"


# trace: FR-030
@pytest.mark.parametrize(
    ("field", "value", "rule"),
    [
        ("postal_code", "123456", "7桁"),  # 6桁
        ("postal_code", "12345678", "7桁"),  # 8桁
        ("postal_code", "12-34567", "7桁"),  # ハイフン位置違い
        ("postal_code", "123 4567", "7桁"),  # 空白区切り
        ("postal_code", "〒1234567", "7桁"),
        ("postal_code", "１２３４５６７", "7桁"),  # 全角数字（CMN-15）
        ("postal_code", "", "入力してください"),
        ("prefecture_code", "00", "正しくありません"),
        ("prefecture_code", "48", "正しくありません"),
        ("prefecture_code", "", "選択してください"),
        ("phone_number", "090123456", "10桁または11桁"),  # 9桁
        ("phone_number", "090123456789", "10桁または11桁"),  # 12桁
        ("phone_number", "090-1234-567a", "半角数字とハイフン"),
        ("phone_number", "", "入力してください"),
        ("recipient_name", "", "入力してください"),
        ("recipient_name", "あ" * 51, "50文字以下"),
        ("address1", "", "入力してください"),
        ("address1", "い" * 101, "100文字以下"),
        ("address2", "う" * 101, "100文字以下"),
    ],
)
def test_invalid_shipping_fields_are_input_errors(factory, shipping_input, field, value, rule):
    """AC-UC-006-008〜012 / FR-030 手順3: 配送先の条件違反は入力エラー（理由まで確認）."""
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=5)
    filled_cart(factory, buyer, [(sku, 1)])
    shipping_input[field] = value

    with pytest.raises(AppError) as raised:
        orders.place_order(buyer, shipping_input, factory.at)
    assert raised.value.code == errors.VALIDATION_ERROR
    assert rule in raised.value.field_reasons()[field][0]
    sku.refresh_from_db()
    assert sku.stock_quantity == 5
    assert Order.objects.count() == 0


# trace: FR-030
def test_every_invalid_shipping_field_is_reported_together(factory):
    """CMN-16 / AC-UC-006-011: 複数項目の不備は全項目分をまとめて通知する."""
    buyer = factory.buyer()
    filled_cart(factory, buyer, [(factory.sku(stock_quantity=5), 1)])
    with pytest.raises(AppError) as raised:
        orders.place_order(
            buyer,
            {
                "recipient_name": "",
                "postal_code": "",
                "prefecture_code": "",
                "address1": "",
                "address2": "",
                "phone_number": "",
            },
            factory.at,
        )
    assert set(raised.value.field_reasons()) == {
        "recipient_name",
        "postal_code",
        "prefecture_code",
        "address1",
        "phone_number",
    }


# trace: FR-030
def test_empty_cart_cannot_be_confirmed_and_input_is_judged_first(factory, shipping_input):
    """AC-UC-006-013 / CMN-14: カートが空の業務エラー、入力判定を先に行う."""
    buyer = factory.buyer()
    factory.cart(buyer)
    with pytest.raises(AppError) as business:
        orders.place_order(buyer, shipping_input, factory.at)
    assert business.value.code == errors.CART_EMPTY

    shipping_input["postal_code"] = "abc"
    with pytest.raises(AppError) as invalid:
        orders.place_order(buyer, shipping_input, factory.at)
    assert invalid.value.code == errors.VALIDATION_ERROR


# trace: FR-030
def test_unpublished_product_blocks_the_confirmation(factory, shipping_input):
    """FR-030 手順5 / AC-UC-006-014: 非公開商品を含むカートは確定せず何も変更しない."""
    buyer = factory.buyer()
    hidden = factory.sku(product=factory.product(is_published=False), stock_quantity=5)
    cart = filled_cart(factory, buyer, [(hidden, 1)])

    with pytest.raises(AppError) as raised:
        orders.place_order(buyer, shipping_input, factory.at)
    assert raised.value.code == errors.PRODUCT_UNAVAILABLE
    assert raised.value.context["sku_ids"] == [hidden.id]
    hidden.refresh_from_db()
    cart.refresh_from_db()
    assert hidden.stock_quantity == 5
    assert cart.status == constants.CartStatus.ACTIVE
    assert Order.objects.count() == 0


# trace: FR-030
def test_stock_shortage_reports_every_short_sku_and_allocates_nothing(
    factory, shipping_input
):
    """BR-10 / BR-11 / AC-UC-006-015 / AC-UC-006-016: 一部の明細だけを引き当てない."""
    buyer = factory.buyer()
    plenty = factory.sku(code="SKU-A", stock_quantity=5)
    short = factory.sku(code="SKU-B", stock_quantity=1)
    empty = factory.sku(code="SKU-C", stock_quantity=0)
    filled_cart(factory, buyer, [(plenty, 3), (short, 2), (empty, 4)])

    with pytest.raises(AppError) as raised:
        orders.place_order(buyer, shipping_input, factory.at)

    assert raised.value.code == errors.OUT_OF_STOCK
    shortages = raised.value.context["shortages"]
    assert [item["sku"] for item in shortages] == ["SKU-B", "SKU-C"]
    assert [item["requested_quantity"] for item in shortages] == [2, 4]
    assert [item["stock_quantity"] for item in shortages] == [1, 0]
    assert [sku.stock_quantity for sku in Sku.objects.order_by("sku")] == [5, 1, 0]
    assert Order.objects.count() == 0


# trace: FR-030
def test_stock_is_allowed_to_reach_exactly_zero(factory, shipping_input):
    """BR-11 / AC-UC-006-019: 引当後の在庫数量は0以上（0未満にならない）."""
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=2)
    filled_cart(factory, buyer, [(sku, 2)])
    orders.place_order(buyer, shipping_input, factory.at)
    sku.refresh_from_db()
    assert sku.stock_quantity == 0


# trace: FR-030
def test_quantity_cap_is_re_evaluated_at_confirmation(factory, shipping_input):
    """BR-18 / FR-030 手順6: 確定時に各明細の数量10個以下を改めて判定する.

    数量10個ちょうどのカートは確定できる（BR-01 の上限値）。11個以上の明細は
    FR-021・FR-022 で受け付けず、データ要件 D-09 の制約でも保持できないため、
    確定時に11個以上となる状態は作成できない（test_models の数量制約で確認）。
    """
    buyer = factory.buyer()
    sku = factory.sku(price=100, stock_quantity=20)
    cart = factory.cart(buyer)
    factory.cart_item(cart, sku, constants.MAX_QUANTITY_PER_SKU)

    order = orders.place_order(buyer, shipping_input, factory.at)

    sku.refresh_from_db()
    assert order.items.get().quantity == 10
    assert sku.stock_quantity == 10


# trace: FR-030
@pytest.mark.parametrize(
    ("valid_from_offset", "valid_to_offset", "expected"),
    [
        (timedelta(seconds=1), timedelta(days=1), errors.COUPON_NOT_STARTED),
        (timedelta(days=-1), timedelta(seconds=-1), errors.COUPON_EXPIRED),
        (timedelta(days=-1), timedelta(seconds=0), None),  # AC-UC-006-031 終了ちょうど
    ],
)
def test_coupon_period_is_re_evaluated_at_confirmation(
    factory, shipping_input, valid_from_offset, valid_to_offset, expected
):
    """BR-18 / AC-UC-006-017: 確定時刻でクーポンの有効期間を判定する."""
    buyer = factory.buyer()
    sku = factory.sku(price=1000, stock_quantity=5)
    coupon = factory.coupon(
        valid_from=factory.at + valid_from_offset, valid_to=factory.at + valid_to_offset
    )
    cart = filled_cart(factory, buyer, [(sku, 1)], coupon=coupon)

    if expected is None:
        order = orders.place_order(buyer, shipping_input, factory.at)
        assert order.discount_amount == 100
    else:
        with pytest.raises(AppError) as raised:
            orders.place_order(buyer, shipping_input, factory.at)
        assert raised.value.code == expected
        sku.refresh_from_db()
        cart.refresh_from_db()
        assert sku.stock_quantity == 5
        assert cart.status == constants.CartStatus.ACTIVE
        assert Order.objects.count() == 0


# trace: FR-030
def test_minimum_purchase_amount_is_re_evaluated_at_confirmation(factory, shipping_input):
    """BR-18 / AC-UC-006-018: 確定時の小計が最低購入金額未満なら確定しない."""
    buyer = factory.buyer()
    sku = factory.sku(price=2999, stock_quantity=5)
    coupon = factory.coupon(min_purchase_amount=3000)
    filled_cart(factory, buyer, [(sku, 1)], coupon=coupon)

    with pytest.raises(AppError) as raised:
        orders.place_order(buyer, shipping_input, factory.at)
    assert raised.value.code == errors.COUPON_MIN_PURCHASE_NOT_MET
    assert raised.value.context == {"min_purchase_amount": 3000, "subtotal": 2999}
    sku.refresh_from_db()
    assert sku.stock_quantity == 5


# trace: FR-030
def test_judgement_order_is_product_then_coupon_then_stock(factory, shipping_input):
    """AC-UC-006-032: 非公開の商品→クーポン条件→在庫 の順に先に該当したエラー."""
    buyer = factory.buyer()
    hidden = factory.sku(product=factory.product(is_published=False), stock_quantity=0)
    coupon = factory.coupon(
        valid_from=factory.at - timedelta(days=2), valid_to=factory.at - timedelta(days=1)
    )
    filled_cart(factory, buyer, [(hidden, 1)], coupon=coupon)
    with pytest.raises(AppError) as raised:
        orders.place_order(buyer, shipping_input, factory.at)
    assert raised.value.code == errors.PRODUCT_UNAVAILABLE

    published = factory.sku(stock_quantity=0)
    buyer2 = factory.buyer()
    filled_cart(factory, buyer2, [(published, 1)], coupon=coupon)
    with pytest.raises(AppError) as second:
        orders.place_order(buyer2, shipping_input, factory.at)
    assert second.value.code == errors.COUPON_EXPIRED


# trace: FR-030
def test_order_records_the_first_status_history_row(factory, shipping_input):
    """CMN-26 / ST-PO-01 / LOG-07: 変更前の状態を「なし」として1件記録する."""
    buyer = factory.buyer()
    filled_cart(factory, buyer, [(factory.sku(stock_quantity=5), 1)])
    order = orders.place_order(buyer, shipping_input, factory.at)

    history = OrderStatusHistory.objects.get(order=order)
    assert history.from_status == ""
    assert history.to_status == constants.OrderStatus.CREATED
    assert history.changed_at == factory.at
    assert history.actor_id == buyer.id
    assert history.actor_role == constants.UserRole.BUYER


# trace: FR-030
def test_confirming_the_same_cart_twice_creates_only_one_order(factory, shipping_input):
    """CMN-23 / AC-UC-006-021: 同一カートの二重送信は2件目をカートが空とする."""
    buyer = factory.buyer()
    filled_cart(factory, buyer, [(factory.sku(stock_quantity=9), 1)])
    orders.place_order(buyer, shipping_input, factory.at)
    with pytest.raises(AppError) as raised:
        orders.place_order(buyer, shipping_input, factory.at)
    assert raised.value.code == errors.CART_EMPTY
    assert Order.objects.count() == 1


# trace: FR-030
def test_order_numbers_increase(factory, shipping_input):
    """D-10-02 / FR-030 手順12: 注文番号は全注文で一意で確定順に大きくなる."""
    numbers = []
    for _ in range(2):
        buyer = factory.buyer()
        filled_cart(factory, buyer, [(factory.sku(stock_quantity=5), 1)])
        numbers.append(orders.place_order(buyer, shipping_input, factory.at).order_number)
    assert numbers[0] < numbers[1]
    assert len(set(numbers)) == 2


# trace: FR-030
def test_order_confirmation_requires_a_signed_in_buyer(factory, shipping_input):
    """AC-UC-006-024 / AC-UC-006-025: 未ログインは認証エラー、管理者は権限エラー."""
    with pytest.raises(AppError) as unauthenticated:
        orders.place_order(None, shipping_input, factory.at)
    assert unauthenticated.value.code == errors.AUTHENTICATION_REQUIRED
    with pytest.raises(AppError) as forbidden:
        orders.place_order(factory.admin(), shipping_input, factory.at)
    assert forbidden.value.code == errors.PERMISSION_DENIED


# trace: FR-031
def test_approved_payment_moves_the_order_to_paid(factory):
    """ST-PO-02 / AC-UC-007-001: 承認で支払済になり決済記録が登録される."""
    buyer = factory.buyer()
    sku = factory.sku(price=1000, stock_quantity=5)
    order = factory.order(buyer, [(sku, 2)])

    result = orders.pay_order(
        buyer, order_id=order.id, instruction=constants.PaymentInstruction.APPROVE, at=factory.at
    )

    assert result.status == constants.OrderStatus.PAID
    assert result.paid_at == factory.at
    payment = PaymentRecord.objects.get(order=order)
    assert payment.result == constants.PaymentResult.APPROVED
    assert payment.amount == order.total_amount
    assert payment.transaction_reference.startswith("MOCK-")
    history = OrderStatusHistory.objects.filter(order=order).latest("id")
    assert (history.from_status, history.to_status) == (
        constants.OrderStatus.CREATED,
        constants.OrderStatus.PAID,
    )
    assert history.actor_role == constants.UserRole.BUYER


# trace: FR-031
def test_payment_without_an_instruction_is_treated_as_approval(factory):
    """IF-01-DAT-04 / AC-UC-007-003: 模擬決済指示を指定しないと承認として処理する."""
    buyer = factory.buyer()
    order = factory.order(buyer, [(factory.sku(stock_quantity=5), 1)])
    result = orders.pay_order(buyer, order_id=order.id, at=factory.at)
    assert result.status == constants.OrderStatus.PAID


# trace: FR-031
def test_declined_payment_keeps_the_order_created_and_records_the_attempt(factory):
    """IF-01-EXC-01 / AC-UC-007-004: 否認では注文受付のまま否認の決済記録が残る."""
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=5)
    order = factory.order(buyer, [(sku, 1)])

    with pytest.raises(AppError) as raised:
        orders.pay_order(
            buyer,
            order_id=order.id,
            instruction=constants.PaymentInstruction.DECLINE,
            at=factory.at,
        )

    assert raised.value.code == errors.PAYMENT_DECLINED
    order.refresh_from_db()
    sku.refresh_from_db()
    assert order.status == constants.OrderStatus.CREATED
    assert order.paid_at is None
    assert sku.stock_quantity == 5
    payment = PaymentRecord.objects.get(order=order)
    assert payment.result == constants.PaymentResult.DECLINED
    assert payment.transaction_reference == ""


# trace: FR-031
def test_payment_can_be_retried_after_a_decline(factory):
    """IF-01-EXC-01 / AC-UC-007-005: 否認の後に再度承認で支払うと支払済になる."""
    buyer = factory.buyer()
    order = factory.order(buyer, [(factory.sku(stock_quantity=5), 1)])
    with pytest.raises(AppError):
        orders.pay_order(
            buyer,
            order_id=order.id,
            instruction=constants.PaymentInstruction.DECLINE,
            at=factory.at,
        )
    result = orders.pay_order(
        buyer,
        order_id=order.id,
        instruction=constants.PaymentInstruction.APPROVE,
        at=factory.at + timedelta(minutes=1),
    )
    assert result.status == constants.OrderStatus.PAID
    assert PaymentRecord.objects.filter(order=order).count() == 2


# trace: FR-031
@pytest.mark.parametrize(
    "status",
    [
        constants.OrderStatus.PAID,
        constants.OrderStatus.SHIPPED,
        constants.OrderStatus.DELIVERED,
        constants.OrderStatus.CANCELLED,
    ],
)
def test_payment_of_an_order_in_another_state_is_refused(factory, status):
    """ST-PO-02 / AC-UC-007-006 / AC-UC-007-007: 注文受付以外は状態不正."""
    buyer = factory.buyer()
    order = factory.order(buyer, [(factory.sku(stock_quantity=5), 1)], status=status)
    with pytest.raises(AppError) as raised:
        orders.pay_order(buyer, order_id=order.id, at=factory.at)
    assert raised.value.code == errors.ORDER_STATE_INVALID
    assert raised.value.context["order_status"] == status
    order.refresh_from_db()
    assert order.status == status
    assert PaymentRecord.objects.count() == 0


# trace: FR-031
def test_invalid_instruction_is_an_input_error_judged_before_the_state(factory):
    """AC-UC-007-008 / AC-UC-007-009: 模擬決済指示の不正は入力エラーで、状態判定より先."""
    buyer = factory.buyer()
    order = factory.order(
        buyer, [(factory.sku(stock_quantity=5), 1)], status=constants.OrderStatus.PAID
    )
    with pytest.raises(AppError) as raised:
        orders.pay_order(buyer, order_id=order.id, instruction="maybe", at=factory.at)
    assert raised.value.code == errors.VALIDATION_ERROR
    assert "instruction" in raised.value.field_reasons()
    assert PaymentRecord.objects.count() == 0


# trace: FR-031
def test_payment_of_another_buyers_order_is_not_found(factory):
    """CMN-04 / AC-UC-007-010: 他人の注文・存在しない注文は対象なしとする."""
    owner = factory.buyer()
    other = factory.buyer()
    order = factory.order(owner, [(factory.sku(stock_quantity=5), 1)])
    with pytest.raises(AppError) as foreign:
        orders.pay_order(other, order_id=order.id, at=factory.at)
    with pytest.raises(AppError) as missing:
        orders.pay_order(other, order_id=999999, at=factory.at)
    assert foreign.value.code == missing.value.code == errors.NOT_FOUND
    assert foreign.value.message == missing.value.message


# trace: FR-031
def test_payment_requires_a_signed_in_buyer(factory):
    """AC-UC-007-011 / AC-UC-007-012: 管理者は権限エラー、未ログインは認証エラー."""
    with pytest.raises(AppError) as forbidden:
        orders.pay_order(factory.admin(), order_id=1, at=factory.at)
    assert forbidden.value.code == errors.PERMISSION_DENIED
    with pytest.raises(AppError) as unauthenticated:
        orders.pay_order(None, order_id=1, at=factory.at)
    assert unauthenticated.value.code == errors.AUTHENTICATION_REQUIRED


# trace: FR-031
def test_payment_service_failure_records_an_error_and_keeps_the_order(factory, monkeypatch):
    """IF-01-EXC-02/03/04 / AC-UC-007-014 / AC-UC-007-015: 連携エラーは注文受付のまま."""
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=5)
    order = factory.order(buyer, [(sku, 1)])

    def unavailable(request):
        raise payment_gateway.PaymentUnavailableError("timed out")

    monkeypatch.setattr(payment_gateway, "request_payment", unavailable)

    with pytest.raises(AppError) as raised:
        orders.pay_order(buyer, order_id=order.id, at=factory.at)

    assert raised.value.code == errors.PAYMENT_SERVICE_ERROR
    assert raised.value.http_status == 502
    order.refresh_from_db()
    sku.refresh_from_db()
    assert order.status == constants.OrderStatus.CREATED
    assert sku.stock_quantity == 5
    payment = PaymentRecord.objects.get(order=order)
    assert payment.result == constants.PaymentResult.ERROR
    assert payment.processed_at == factory.at


# trace: FR-031
def test_payment_request_carries_the_order_number_amount_and_currency(factory, monkeypatch):
    """IF-01-DAT-01〜04 / AC-UC-007-016: 要求に注文番号・合計金額・通貨・指示を渡す."""
    buyer = factory.buyer()
    order = factory.order(buyer, [(factory.sku(price=1000, stock_quantity=5), 3)])
    captured = {}

    def capture(request):
        captured["request"] = request
        return stub_response(constants.PaymentResult.APPROVED, at=factory.at)

    monkeypatch.setattr(payment_gateway, "request_payment", capture)
    orders.pay_order(
        buyer, order_id=order.id, instruction=constants.PaymentInstruction.APPROVE, at=factory.at
    )

    request = captured["request"]
    assert request.order_number == order.order_number
    assert request.amount == order.total_amount
    assert request.currency == "JPY"
    assert request.instruction == constants.PaymentInstruction.APPROVE


# trace: FR-031
def test_payment_is_not_requested_when_the_state_does_not_allow_it(factory, monkeypatch):
    """IF-01-TRG-01: 状態が注文受付以外の場合は決済要求を起動しない."""
    buyer = factory.buyer()
    order = factory.order(
        buyer, [(factory.sku(stock_quantity=5), 1)], status=constants.OrderStatus.SHIPPED
    )
    calls = []
    monkeypatch.setattr(payment_gateway, "request_payment", lambda request: calls.append(request))

    with pytest.raises(AppError):
        orders.pay_order(buyer, order_id=order.id, at=factory.at)
    assert calls == []


# trace: FR-032
def test_order_history_lists_only_the_own_orders_newest_first(factory):
    """FR-032 / AC-UC-008-001 / AC-UC-008-002: 自分の注文だけを注文日時降順で返す."""
    buyer = factory.buyer()
    other = factory.buyer()
    sku = factory.sku(stock_quantity=30)
    older = factory.order(buyer, [(sku, 1)], ordered_at=factory.at - timedelta(days=1))
    same_time_first = factory.order(buyer, [(sku, 1)], ordered_at=factory.at)
    same_time_second = factory.order(buyer, [(sku, 1)], ordered_at=factory.at)
    factory.order(other, [(sku, 1)], ordered_at=factory.at)

    page = orders.list_orders(buyer)
    assert [order.id for order in page.results] == [
        same_time_second.id,
        same_time_first.id,
        older.id,
    ]
    assert page.total_count == 3


# trace: FR-032
def test_order_history_is_empty_without_orders(factory):
    """AC-UC-008-004: 注文が0件の場合は空の一覧となる."""
    page = orders.list_orders(factory.buyer())
    assert (page.results, page.total_count, page.total_pages) == ([], 0, 0)


# trace: FR-032
def test_order_history_rejects_an_invalid_page(factory):
    """CMN-35 / AC-UC-008-005: ページ指定が不正な場合は入力エラー."""
    with pytest.raises(AppError) as raised:
        orders.list_orders(factory.buyer(), page="0")
    assert raised.value.code == errors.VALIDATION_ERROR
    assert "page" in raised.value.field_reasons()


# trace: FR-032
def test_order_history_uses_twenty_rows_per_page(factory):
    """NFR-PF-08 / AC-UC-008-003: 1ページ20件、総ページ数を超えるページは空."""
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=99)
    for index in range(21):
        factory.order(buyer, [(sku, 1)], ordered_at=factory.at + timedelta(seconds=index))
    first = orders.list_orders(buyer, page=1)
    second = orders.list_orders(buyer, page=2)
    beyond = orders.list_orders(buyer, page=3)
    assert (len(first.results), first.page_size, first.total_pages) == (20, 20, 2)
    assert len(second.results) == 1
    assert beyond.results == []


# trace: FR-033
def test_order_detail_of_another_buyer_is_not_found(factory):
    """CMN-04 / AC-UC-008-010: 他人の注文は存在しない場合と区別しない."""
    owner = factory.buyer()
    other = factory.buyer()
    order = factory.order(owner, [(factory.sku(stock_quantity=5), 1)])
    with pytest.raises(AppError) as foreign:
        orders.get_order(other, order_id=order.id)
    with pytest.raises(AppError) as missing:
        orders.get_order(other, order_id=999999)
    assert foreign.value.code == missing.value.code == errors.NOT_FOUND
    assert foreign.value.message == missing.value.message


# trace: FR-033
def test_order_detail_contains_items_history_and_flags(factory):
    """FR-033 6.18.5 / AC-UC-008-006〜008: 明細・履歴・操作可否を返す."""
    buyer = factory.buyer()
    order = factory.order(buyer, [(factory.sku(price=1000, stock_quantity=5), 2)])
    detail = orders.get_order(buyer, order_id=order.id)
    assert [item.quantity for item in detail.items.all()] == [2]
    assert [history.to_status for history in detail.status_history.all()] == [
        constants.OrderStatus.CREATED
    ]
    assert detail.can_pay is True
    assert detail.can_cancel is True
    assert detail.paid_at is None  # AC-UC-008-009 未発生の日時は値なし
    assert detail.items.all()[0].unit_price_incl_tax == 1100  # BR-17


# trace: FR-033
def test_order_detail_rejects_an_identifier_that_cannot_be_read(factory):
    """CMN-18: 識別子として解釈できない値も対象なしエラーとする."""
    with pytest.raises(AppError) as raised:
        orders.get_order(factory.buyer(), order_id="abc")
    assert raised.value.code == errors.NOT_FOUND


# trace: FR-034
@pytest.mark.parametrize(
    "status", [constants.OrderStatus.CREATED, constants.OrderStatus.PAID]
)
def test_cancelling_restores_the_stock_of_every_line(factory, status):
    """BR-13 / BR-14 / ST-PO-03 / AC-UC-009-001: 全明細の数量を在庫へ戻す."""
    buyer = factory.buyer()
    first = factory.sku(stock_quantity=3)
    second = factory.sku(stock_quantity=0)
    order = factory.order(buyer, [(first, 2), (second, 1)], status=status)

    result = orders.cancel_order(buyer, order_id=order.id, at=factory.at)

    first.refresh_from_db()
    second.refresh_from_db()
    assert result.status == constants.OrderStatus.CANCELLED
    assert result.cancelled_at == factory.at
    assert (first.stock_quantity, second.stock_quantity) == (5, 1)
    history = OrderStatusHistory.objects.filter(order=order).latest("id")
    assert (history.from_status, history.to_status) == (status, constants.OrderStatus.CANCELLED)


# trace: FR-034
def test_cancelling_a_paid_order_does_not_change_the_payment_record(factory):
    """FCN-05 / AC-UC-009-002: 支払済のキャンセルでも決済記録は変化しない."""
    buyer = factory.buyer()
    order = factory.order(buyer, [(factory.sku(stock_quantity=5), 1)])
    orders.pay_order(buyer, order_id=order.id, at=factory.at)
    payment = PaymentRecord.objects.get(order=order)

    orders.cancel_order(buyer, order_id=order.id, at=factory.at + timedelta(minutes=5))

    payment.refresh_from_db()
    assert payment.result == constants.PaymentResult.APPROVED
    assert PaymentRecord.objects.filter(order=order).count() == 1


# trace: FR-034
@pytest.mark.parametrize(
    "status",
    [
        constants.OrderStatus.SHIPPED,
        constants.OrderStatus.DELIVERED,
        constants.OrderStatus.CANCELLED,
    ],
)
def test_cancelling_is_refused_after_shipment(factory, status):
    """BR-13 / AC-UC-009-005 / AC-UC-009-006: 出荷済以降はキャンセルできない."""
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=4)
    order = factory.order(buyer, [(sku, 2)], status=status)

    with pytest.raises(AppError) as raised:
        orders.cancel_order(buyer, order_id=order.id, at=factory.at)

    assert raised.value.code == errors.ORDER_STATE_INVALID
    assert raised.value.context["order_status"] == status
    sku.refresh_from_db()
    order.refresh_from_db()
    assert sku.stock_quantity == 4
    assert order.status == status


# trace: FR-034
def test_cancelling_twice_restores_the_stock_only_once(factory):
    """BR-14 / AC-UC-009-006: 同じ注文の在庫を2回以上戻さない."""
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=1)
    order = factory.order(buyer, [(sku, 1)])
    orders.cancel_order(buyer, order_id=order.id, at=factory.at)
    with pytest.raises(AppError):
        orders.cancel_order(buyer, order_id=order.id, at=factory.at)
    sku.refresh_from_db()
    assert sku.stock_quantity == 2


# trace: FR-034
def test_cancelling_another_buyers_order_is_not_found(factory):
    """CMN-04 / AC-UC-009-008: 他人の注文のキャンセルは対象なしとする."""
    owner = factory.buyer()
    other = factory.buyer()
    order = factory.order(owner, [(factory.sku(stock_quantity=5), 1)])
    with pytest.raises(AppError) as raised:
        orders.cancel_order(other, order_id=order.id, at=factory.at)
    assert raised.value.code == errors.NOT_FOUND
    order.refresh_from_db()
    assert order.status == constants.OrderStatus.CREATED


# trace: FR-034
def test_cancellation_requires_a_signed_in_buyer(factory):
    """AC-UC-009-009 / AC-UC-009-010: 管理者は権限エラー、未ログインは認証エラー."""
    with pytest.raises(AppError) as forbidden:
        orders.cancel_order(factory.admin(), order_id=1, at=factory.at)
    assert forbidden.value.code == errors.PERMISSION_DENIED
    with pytest.raises(AppError) as unauthenticated:
        orders.cancel_order(None, order_id=1, at=factory.at)
    assert unauthenticated.value.code == errors.AUTHENTICATION_REQUIRED


# trace: FR-031, FR-034
def test_payment_after_a_cancellation_is_a_state_error(factory):
    """AC-UC-007-018: キャンセル確定後の支払は状態不正、支払後のキャンセルは成功する."""
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=5)
    cancelled = factory.order(buyer, [(sku, 1)])
    orders.cancel_order(buyer, order_id=cancelled.id, at=factory.at)
    with pytest.raises(AppError) as raised:
        orders.pay_order(buyer, order_id=cancelled.id, at=factory.at)
    assert raised.value.code == errors.ORDER_STATE_INVALID

    paid = factory.order(buyer, [(sku, 1)])
    orders.pay_order(buyer, order_id=paid.id, at=factory.at)
    result = orders.cancel_order(buyer, order_id=paid.id, at=factory.at)
    assert result.status == constants.OrderStatus.CANCELLED
