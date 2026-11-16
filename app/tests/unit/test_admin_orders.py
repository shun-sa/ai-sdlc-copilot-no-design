# trace: FR-041, FR-042, FR-043, FR-044, FR-045, NFR-PF-08
"""管理者の注文機能 FR-041〜FR-045（BR-12, BR-13, BR-14, BR-16）.

Expected results come from 機能要件 6.21〜6.25, 8.1 遷移表 (ST-PO-03..ST-PO-06),
業務要件 BR-12/BR-13/BR-14/BR-16 and the acceptance criteria AC-UC-011-*,
AC-UC-012-*.
"""

from datetime import timedelta

import pytest
from conftest import jst

from core import constants, errors
from core.errors import AppError
from core.models import OrderStatusHistory, PaymentRecord
from core.services import admin_orders


# trace: FR-041
def placed(factory, buyer, sku, quantity=1, status=constants.OrderStatus.CREATED, ordered_at=None):
    """検索・更新の対象となる注文を1件用意する."""
    return factory.order(buyer, [(sku, quantity)], status=status, ordered_at=ordered_at)


# trace: FR-041
def test_search_returns_every_buyers_order_newest_first(factory):
    """FR-041 / AC-UC-011-001: 条件なしで全購入者の注文を注文日時降順で返す."""
    admin = factory.admin()
    first_buyer = factory.buyer()
    second_buyer = factory.buyer()
    sku = factory.sku(stock_quantity=50)
    older = placed(factory, first_buyer, sku, ordered_at=factory.at - timedelta(days=1))
    newer = placed(factory, second_buyer, sku, ordered_at=factory.at)

    page = admin_orders.search_orders(admin)
    assert [order.id for order in page.results] == [newer.id, older.id]
    assert page.total_count == 2


# trace: FR-041
def test_search_by_order_number_is_an_exact_match(factory):
    """AC-UC-011-002: 注文番号は完全一致で検索する."""
    admin = factory.admin()
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=50)
    target = placed(factory, buyer, sku)
    placed(factory, buyer, sku)

    page = admin_orders.search_orders(admin, order_number=target.order_number)
    assert [order.id for order in page.results] == [target.id]
    assert admin_orders.search_orders(admin, order_number="PO-99999999").total_count == 0


# trace: FR-041
def test_search_by_several_statuses_matches_any_of_them(factory):
    """AC-UC-011-003: 注文状態は複数指定でき、いずれかに一致する注文を返す."""
    admin = factory.admin()
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=50)
    created = placed(factory, buyer, sku)
    paid = placed(factory, buyer, sku, status=constants.OrderStatus.PAID)
    placed(factory, buyer, sku, status=constants.OrderStatus.SHIPPED)

    page = admin_orders.search_orders(
        admin, statuses=[constants.OrderStatus.CREATED, constants.OrderStatus.PAID]
    )
    assert {order.id for order in page.results} == {created.id, paid.id}


# trace: FR-041
def test_search_by_order_date_includes_both_ends_in_japanese_time(factory):
    """AC-UC-011-004 / CMN-29: 注文日の期間は日本時間で両端の日を含む."""
    admin = factory.admin()
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=50)
    first_day = placed(factory, buyer, sku, ordered_at=jst(2027, 4, 1, 0, 0, 0))
    last_day = placed(factory, buyer, sku, ordered_at=jst(2027, 4, 30, 23, 59, 59))
    placed(factory, buyer, sku, ordered_at=jst(2027, 5, 1, 0, 0, 0))

    page = admin_orders.search_orders(admin, ordered_from="2027-04-01", ordered_to="2027-04-30")
    assert {order.id for order in page.results} == {first_day.id, last_day.id}


# trace: FR-041
@pytest.mark.parametrize(
    ("conditions", "field", "rule"),
    [
        ({"ordered_from": "2027-13-01"}, "ordered_from", "日付を正しく"),
        ({"ordered_from": "2027/04/01"}, "ordered_from", "日付を正しく"),
        ({"ordered_to": "2027-04-31"}, "ordered_to", "日付を正しく"),
        (
            {"ordered_from": "2027-04-30", "ordered_to": "2027-04-01"},
            "ordered_from",
            "注文日（終了）以前",
        ),
        ({"order_number": "PO-1234567"}, "order_number", "数字8桁"),
        ({"status": ["unknown"]}, "status", "注文状態の指定"),
        ({"page": "0"}, "page", "1以上の整数"),
    ],
)
def test_invalid_search_conditions_are_input_errors(factory, conditions, field, rule):
    """AC-UC-011-005 / AC-UC-010-009 / CMN-35: 検索条件の誤りは入力エラー（理由まで確認）."""
    admin = factory.admin()
    arguments = dict(conditions)
    statuses = arguments.pop("status", None)
    with pytest.raises(AppError) as raised:
        admin_orders.search_orders(admin, statuses=statuses, **arguments)
    assert raised.value.code == errors.VALIDATION_ERROR
    assert rule in raised.value.field_reasons()[field][0]


# trace: FR-041
@pytest.mark.parametrize(("length", "accepted"), [(254, True), (255, False)])
def test_buyer_email_condition_has_a_length_limit(factory, length, accepted):
    """FR-041 6.21.3: 購入者のメールアドレスの検索条件は254文字以下とする.

    他の条件は与えず、この条件だけに到達させる。
    """
    admin = factory.admin()
    condition = "a" * length
    if accepted:
        page = admin_orders.search_orders(admin, buyer_email=condition)
        assert page.total_count == 0
    else:
        with pytest.raises(AppError) as raised:
            admin_orders.search_orders(admin, buyer_email=condition)
        assert raised.value.code == errors.VALIDATION_ERROR
        assert raised.value.field_reasons()["buyer_email"] == [
            "購入者のメールアドレスは254文字以下で入力してください。"
        ]


# trace: FR-041
def test_search_by_buyer_email_is_a_case_insensitive_partial_match(factory):
    """AC-UC-011-006: 購入者のメールアドレスは部分一致・大文字小文字を区別しない."""
    admin = factory.admin()
    buyer = factory.buyer(email="target.buyer@example.test")
    other = factory.buyer(email="another@example.test")
    sku = factory.sku(stock_quantity=50)
    target = placed(factory, buyer, sku)
    placed(factory, other, sku)

    page = admin_orders.search_orders(admin, buyer_email="TARGET.BU")
    assert [order.id for order in page.results] == [target.id]


# trace: FR-041
def test_several_conditions_are_combined_with_and(factory):
    """AC-UC-011-007: 異なる検索条件は「かつ」で絞り込む."""
    admin = factory.admin()
    buyer = factory.buyer(email="combo@example.test")
    sku = factory.sku(stock_quantity=50)
    match = placed(factory, buyer, sku, status=constants.OrderStatus.PAID)
    placed(factory, buyer, sku, status=constants.OrderStatus.CREATED)

    page = admin_orders.search_orders(
        admin, statuses=constants.OrderStatus.PAID, buyer_email="combo"
    )
    assert [order.id for order in page.results] == [match.id]


# trace: FR-041, NFR-PF-08
def test_admin_order_list_uses_twenty_rows_per_page(factory):
    """AC-UC-011-008 / NFR-PF-08: 1ページ20件、総ページ数を超えるページは空."""
    admin = factory.admin()
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=99)
    for index in range(21):
        placed(factory, buyer, sku, ordered_at=factory.at + timedelta(seconds=index))
    assert len(admin_orders.search_orders(admin, page=1).results) == 20
    assert len(admin_orders.search_orders(admin, page=2).results) == 1
    assert admin_orders.search_orders(admin, page=3).results == []


# trace: FR-042
def test_admin_detail_shows_any_buyers_order_with_payments(factory):
    """AC-UC-011-009: 管理者は全注文の詳細（購入者・決済記録・履歴）を参照できる."""
    admin = factory.admin()
    buyer = factory.buyer()
    order = placed(factory, buyer, factory.sku(stock_quantity=5))
    PaymentRecord.objects.create(
        order=order,
        result=constants.PaymentResult.DECLINED,
        amount=order.total_amount,
        transaction_reference="",
        processed_at=factory.at,
    )
    detail = admin_orders.get_order(admin, order_id=order.id)
    assert detail.buyer_id == buyer.id
    assert [payment.result for payment in detail.payments.all()] == [
        constants.PaymentResult.DECLINED
    ]
    assert [history.to_status for history in detail.status_history.all()] == [
        constants.OrderStatus.CREATED
    ]


# trace: FR-042, FR-043, FR-044
def test_unknown_order_is_not_found_for_every_administrator_operation(factory):
    """AC-UC-011-017 / AC-UC-012-006 / CMN-18: 存在しない注文は対象なしとする."""
    admin = factory.admin()
    for call in (
        lambda: admin_orders.get_order(admin, order_id=999999),
        lambda: admin_orders.register_shipment(admin, order_id=999999, at=factory.at),
        lambda: admin_orders.register_delivery(admin, order_id=999999, at=factory.at),
        lambda: admin_orders.cancel_order(admin, order_id=999999, at=factory.at),
        lambda: admin_orders.get_order(admin, order_id="abc"),
    ):
        with pytest.raises(AppError) as raised:
            call()
        assert raised.value.code == errors.NOT_FOUND


# trace: FR-043
def test_shipment_registration_moves_a_paid_order_to_shipped(factory):
    """ST-PO-05 / AC-UC-011-010: 支払済の注文を出荷登録すると出荷済になる."""
    admin = factory.admin()
    buyer = factory.buyer()
    order = placed(factory, buyer, factory.sku(stock_quantity=5), status=constants.OrderStatus.PAID)

    result = admin_orders.register_shipment(
        admin, order_id=order.id, tracking_number="ABC-123456", at=factory.at
    )

    assert result.status == constants.OrderStatus.SHIPPED
    assert result.shipped_at == factory.at
    assert result.tracking_number == "ABC-123456"
    history = OrderStatusHistory.objects.filter(order=order).latest("id")
    assert (history.from_status, history.to_status) == (
        constants.OrderStatus.PAID,
        constants.OrderStatus.SHIPPED,
    )
    assert history.actor_role == constants.UserRole.ADMIN


# trace: FR-043
def test_tracking_number_may_be_omitted(factory):
    """AC-UC-011-012: 配送伝票番号を省略して出荷登録できる."""
    admin = factory.admin()
    order = placed(
        factory, factory.buyer(), factory.sku(stock_quantity=5), status=constants.OrderStatus.PAID
    )
    result = admin_orders.register_shipment(admin, order_id=order.id, at=factory.at)
    assert result.status == constants.OrderStatus.SHIPPED
    assert result.tracking_number == ""


# trace: FR-043
@pytest.mark.parametrize(
    ("tracking_number", "accepted"),
    [("A" * 30, True), ("A" * 31, False), ("ABC_123", False), ("配送123", False)],
)
def test_tracking_number_boundaries(factory, tracking_number, accepted):
    """AC-UC-011-013: 配送伝票番号は英数字とハイフンの30文字まで."""
    admin = factory.admin()
    order = placed(
        factory, factory.buyer(), factory.sku(stock_quantity=5), status=constants.OrderStatus.PAID
    )
    if accepted:
        result = admin_orders.register_shipment(
            admin, order_id=order.id, tracking_number=tracking_number, at=factory.at
        )
        assert result.tracking_number == tracking_number
    else:
        with pytest.raises(AppError) as raised:
            admin_orders.register_shipment(
                admin, order_id=order.id, tracking_number=tracking_number, at=factory.at
            )
        assert raised.value.code == errors.VALIDATION_ERROR
        assert "tracking_number" in raised.value.field_reasons()
        order.refresh_from_db()
        assert order.status == constants.OrderStatus.PAID


# trace: FR-043
@pytest.mark.parametrize(
    "status",
    [
        constants.OrderStatus.CREATED,
        constants.OrderStatus.SHIPPED,
        constants.OrderStatus.DELIVERED,
        constants.OrderStatus.CANCELLED,
    ],
)
def test_shipment_of_an_order_in_another_state_is_refused(factory, status):
    """BR-12 / AC-UC-011-014: 支払済以外の注文への出荷登録は拒否する."""
    admin = factory.admin()
    order = placed(factory, factory.buyer(), factory.sku(stock_quantity=5), status=status)
    with pytest.raises(AppError) as raised:
        admin_orders.register_shipment(admin, order_id=order.id, at=factory.at)
    assert raised.value.code == errors.ORDER_STATE_INVALID
    assert raised.value.context["order_status"] == status
    order.refresh_from_db()
    assert order.status == status


# trace: FR-044
def test_delivery_registration_moves_a_shipped_order_to_delivered(factory):
    """ST-PO-06 / AC-UC-011-015: 出荷済の注文を配達完了登録すると配達完了になる."""
    admin = factory.admin()
    order = placed(
        factory,
        factory.buyer(),
        factory.sku(stock_quantity=5),
        status=constants.OrderStatus.SHIPPED,
    )
    result = admin_orders.register_delivery(admin, order_id=order.id, at=factory.at)
    assert result.status == constants.OrderStatus.DELIVERED
    assert result.delivered_at == factory.at
    history = OrderStatusHistory.objects.filter(order=order).latest("id")
    assert (history.from_status, history.to_status) == (
        constants.OrderStatus.SHIPPED,
        constants.OrderStatus.DELIVERED,
    )


# trace: FR-044
@pytest.mark.parametrize(
    "status",
    [
        constants.OrderStatus.CREATED,
        constants.OrderStatus.PAID,
        constants.OrderStatus.DELIVERED,
        constants.OrderStatus.CANCELLED,
    ],
)
def test_delivery_of_an_order_in_another_state_is_refused(factory, status):
    """BR-12 / AC-UC-011-016: 出荷済以外の注文への配達完了登録は拒否する."""
    admin = factory.admin()
    order = placed(factory, factory.buyer(), factory.sku(stock_quantity=5), status=status)
    with pytest.raises(AppError) as raised:
        admin_orders.register_delivery(admin, order_id=order.id, at=factory.at)
    assert raised.value.code == errors.ORDER_STATE_INVALID
    order.refresh_from_db()
    assert order.status == status


# trace: FR-045
@pytest.mark.parametrize(
    "status", [constants.OrderStatus.CREATED, constants.OrderStatus.PAID]
)
def test_administrator_cancellation_restores_the_stock(factory, status):
    """ST-PO-03 / ST-PO-04 / BR-14 / AC-UC-012-001: 管理者のキャンセルで在庫が戻る."""
    admin = factory.admin()
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=2)
    order = factory.order(buyer, [(sku, 3)], status=status)

    result = admin_orders.cancel_order(admin, order_id=order.id, at=factory.at)

    sku.refresh_from_db()
    assert result.status == constants.OrderStatus.CANCELLED
    assert sku.stock_quantity == 5
    history = OrderStatusHistory.objects.filter(order=order).latest("id")
    assert history.actor_id == admin.id
    assert history.actor_role == constants.UserRole.ADMIN


# trace: FR-045
def test_administrator_cancellation_keeps_the_payment_record(factory):
    """FCN-05 / AC-UC-012-002: 支払済のキャンセルでも決済記録は変化しない."""
    admin = factory.admin()
    buyer = factory.buyer()
    order = placed(
        factory, buyer, factory.sku(stock_quantity=5), status=constants.OrderStatus.PAID
    )
    payment = PaymentRecord.objects.create(
        order=order,
        result=constants.PaymentResult.APPROVED,
        amount=order.total_amount,
        transaction_reference="MOCK-ABCDEFGHIJ123456",
        processed_at=factory.at,
    )
    admin_orders.cancel_order(admin, order_id=order.id, at=factory.at)
    payment.refresh_from_db()
    assert payment.result == constants.PaymentResult.APPROVED
    assert payment.transaction_reference == "MOCK-ABCDEFGHIJ123456"


# trace: FR-045
@pytest.mark.parametrize(
    "status",
    [
        constants.OrderStatus.SHIPPED,
        constants.OrderStatus.DELIVERED,
        constants.OrderStatus.CANCELLED,
    ],
)
def test_administrator_cancellation_is_refused_after_shipment(factory, status):
    """BR-13 / AC-UC-012-005: 出荷済以降はキャンセルできず在庫も変わらない."""
    admin = factory.admin()
    sku = factory.sku(stock_quantity=4)
    order = factory.order(factory.buyer(), [(sku, 2)], status=status)
    with pytest.raises(AppError) as raised:
        admin_orders.cancel_order(admin, order_id=order.id, at=factory.at)
    assert raised.value.code == errors.ORDER_STATE_INVALID
    sku.refresh_from_db()
    assert sku.stock_quantity == 4


# trace: FR-041, FR-042, FR-043, FR-044, FR-045
@pytest.mark.parametrize(
    "call",
    [
        lambda user, at: admin_orders.search_orders(user),
        lambda user, at: admin_orders.get_order(user, order_id=1),
        lambda user, at: admin_orders.register_shipment(user, order_id=1, at=at),
        lambda user, at: admin_orders.register_delivery(user, order_id=1, at=at),
        lambda user, at: admin_orders.cancel_order(user, order_id=1, at=at),
    ],
)
def test_administrator_functions_require_an_administrator(factory, call):
    """BR-16 / AC-UC-011-018 / AC-UC-011-019 / AC-UC-012-007 / AC-UC-012-008."""
    with pytest.raises(AppError) as unauthenticated:
        call(None, factory.at)
    assert unauthenticated.value.code == errors.AUTHENTICATION_REQUIRED
    with pytest.raises(AppError) as forbidden:
        call(factory.buyer(), factory.at)
    assert forbidden.value.code == errors.PERMISSION_DENIED


# trace: FR-041
@pytest.mark.parametrize(
    ("text", "expected"),
    [("2027-04-01", True), ("2027-04-31", False), ("2027/04/01", False), ("２０２７-０４-０１", False)],
)
def test_parse_date_accepts_real_calendar_dates_in_half_width_digits(text, expected):
    """FR-041 / CMN-15: 日付は YYYY-MM-DD（半角数字）で実在する日のみ受け付ける."""
    assert (admin_orders.parse_date(text) is not None) is expected
