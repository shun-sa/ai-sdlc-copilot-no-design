# trace: FR-001, FR-002, FR-010, FR-011, FR-012, FR-020, FR-021, FR-024, FR-030, FR-031, FR-033
# trace: FR-040, FR-060, NFR-SC-01
"""データモデル D-01〜D-15 の一意性・値域・業務上の制約.

These tests use the disposable PostgreSQL test database created by
pytest-django (never a production or shared database), because the rules under
test are enforced by the schema itself: 一意性（DQ-01..DQ-38）, 在庫数量が0未満に
ならないこと（BR-11）, 1注文1在庫単位の数量上限（BR-01）, 承認済み決済が1注文に
最大1件であること（IF-01-CON-01）.
"""

import pytest
from conftest import TEST_PASSWORD
from django.db import IntegrityError, transaction

from core import constants
from core.models import (
    Cart,
    CartItem,
    Category,
    Coupon,
    Order,
    OrderItem,
    PaymentRecord,
    ProductCategory,
    Sku,
    User,
)


# trace: FR-030
def expect_integrity_error(action):
    """制約違反で登録できないことを確認する（取引は巻き戻す）."""
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            action()


# trace: FR-001
def test_user_email_is_unique(factory):
    """D-01 / DQ-01: メールアドレスは利用者の業務キーとして一意."""
    factory.buyer(email="unique@example.test")
    expect_integrity_error(lambda: factory.buyer(email="unique@example.test"))


# trace: FR-001, NFR-SC-01
def test_user_password_is_never_stored_in_plain_text(factory):
    """D-01-03 / NFR-SC-01: 保存値は平文と一致しない."""
    user = factory.buyer()
    stored = User.objects.get(id=user.id)
    assert stored.password != TEST_PASSWORD
    assert stored.password.startswith("pbkdf2_")


# trace: FR-010, FR-060
def test_category_code_and_name_within_a_parent_are_unique(factory):
    """D-03 / FR-060 6.26.3: 分類コードと、同じ親の中の分類名は一意."""
    parent = factory.category(code="kitchen", name="キッチン")
    factory.category(code="pans", name="鍋", parent=parent)
    expect_integrity_error(lambda: factory.category(code="kitchen", name="別名"))
    expect_integrity_error(lambda: factory.category(code="pans2", name="鍋", parent=parent))
    expect_integrity_error(lambda: factory.category(code="kitchen2", name="キッチン"))


# trace: FR-060
def test_category_depth_is_between_one_and_three(factory):
    """D-03 / FR-060: 商品分類は最大3階層."""
    expect_integrity_error(
        lambda: Category.objects.create(
            category_code="too-deep", category_name="4階層", depth=4, sort_order=0
        )
    )


# trace: FR-011, FR-060
def test_product_code_and_category_membership_are_unique(factory):
    """D-04 / D-05: 商品コードは一意、同じ商品に同じ分類を重複して登録しない."""
    category = factory.category()
    product = factory.product(code="PRD-0001", categories=[category])
    expect_integrity_error(lambda: factory.product(code="PRD-0001"))
    expect_integrity_error(
        lambda: ProductCategory.objects.create(product=product, category=category)
    )


# trace: FR-012, FR-060
def test_sku_code_is_unique_and_the_price_range_is_enforced(factory):
    """D-06: SKU は一意、税抜価格は0以上9,999,999以下."""
    factory.sku(code="SKU-0001")
    expect_integrity_error(lambda: factory.sku(code="SKU-0001"))
    expect_integrity_error(lambda: factory.sku(code="SKU-0002", price=10_000_000))


# trace: FR-030
def test_stock_quantity_can_never_become_negative(factory):
    """BR-11 / D-06: 在庫数量は0未満にならない."""
    sku = factory.sku(stock_quantity=1)
    expect_integrity_error(
        lambda: Sku.objects.filter(id=sku.id).update(stock_quantity=-1)
    )
    sku.refresh_from_db()
    assert sku.stock_quantity == 1


# trace: FR-024, FR-060
def test_coupon_period_must_not_be_inverted(factory):
    """D-07 / FR-060: 有効開始日時は有効終了日時以前."""
    expect_integrity_error(
        lambda: Coupon.objects.create(
            coupon_code="INVERTED",
            coupon_name="逆転",
            discount_type=constants.DiscountType.FIXED,
            discount_value=100,
            min_purchase_amount=0,
            valid_from=factory.at,
            valid_to=factory.at.replace(year=2026),
        )
    )


# trace: FR-020
def test_a_buyer_has_at_most_one_active_cart(factory):
    """D-08 / DQ-09: 利用中カートは1購入者につき最大1件."""
    buyer = factory.buyer()
    factory.cart(buyer)
    expect_integrity_error(lambda: factory.cart(buyer))
    # 注文済のカートは何件でも残る
    Cart.objects.create(
        buyer=buyer,
        status=constants.CartStatus.ORDERED,
        created_at=factory.at,
        updated_at=factory.at,
        ordered_at=factory.at,
    )
    assert Cart.objects.filter(buyer=buyer).count() == 2


# trace: FR-021
def test_one_cart_line_per_sku_and_quantity_between_one_and_ten(factory):
    """D-09 / DQ-10 / BR-01: 同一在庫単位の明細は1件、数量は1〜10."""
    buyer = factory.buyer()
    cart = factory.cart(buyer)
    sku = factory.sku(stock_quantity=20)
    item = factory.cart_item(cart, sku, 1)
    expect_integrity_error(lambda: factory.cart_item(cart, sku, 1))
    expect_integrity_error(lambda: CartItem.objects.filter(id=item.id).update(quantity=11))
    expect_integrity_error(lambda: CartItem.objects.filter(id=item.id).update(quantity=0))
    item.refresh_from_db()
    assert item.quantity == 1


# trace: FR-030
def test_order_number_is_unique_and_order_lines_respect_the_quantity_cap(factory):
    """D-10 / D-11 / BR-01: 注文番号は一意、注文明細の数量は1〜10."""
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=20)
    order = factory.order(buyer, [(sku, 2)])
    expect_integrity_error(
        lambda: Order.objects.create(
            order_number=order.order_number,
            buyer=buyer,
            status=constants.OrderStatus.CREATED,
            subtotal=0,
            discounted_subtotal=0,
            shipping_fee=0,
            tax_amount=0,
            total_amount=0,
            ordered_at=factory.at,
        )
    )
    expect_integrity_error(
        lambda: OrderItem.objects.filter(order=order).update(quantity=11)
    )


# trace: FR-031
def test_only_one_approved_payment_record_per_order(factory):
    """IF-01-CON-01 / D-13: 1注文につき承認済みの決済記録は最大1件."""
    buyer = factory.buyer()
    order = factory.order(buyer, [(factory.sku(stock_quantity=5), 1)])

    def approved(reference):
        return PaymentRecord.objects.create(
            order=order,
            result=constants.PaymentResult.APPROVED,
            amount=order.total_amount,
            transaction_reference=reference,
            processed_at=factory.at,
        )

    approved("MOCK-ABCDEFGHIJ123456")
    expect_integrity_error(lambda: approved("MOCK-ABCDEFGHIJ999999"))
    # 否認・連携エラーの記録は何件でも残せる（支払の試行の記録）
    for result in (constants.PaymentResult.DECLINED, constants.PaymentResult.ERROR):
        PaymentRecord.objects.create(
            order=order,
            result=result,
            amount=order.total_amount,
            transaction_reference="",
            processed_at=factory.at,
        )
    assert PaymentRecord.objects.filter(order=order).count() == 3


# trace: FR-033
@pytest.mark.parametrize(
    ("status", "can_pay", "can_cancel", "can_ship", "can_deliver"),
    [
        (constants.OrderStatus.CREATED, True, True, False, False),
        (constants.OrderStatus.PAID, False, True, True, False),
        (constants.OrderStatus.SHIPPED, False, False, False, True),
        (constants.OrderStatus.DELIVERED, False, False, False, False),
        (constants.OrderStatus.CANCELLED, False, False, False, False),
    ],
)
def test_operation_flags_follow_the_state_transition_table(
    factory, status, can_pay, can_cancel, can_ship, can_deliver
):
    """8.1 遷移表 / BR-12 / BR-13 / AC-UC-008-008: 状態ごとの操作可否."""
    order = factory.order(
        factory.buyer(), [(factory.sku(stock_quantity=5), 1)], status=status
    )
    assert (order.can_pay, order.can_cancel, order.can_ship, order.can_deliver) == (
        can_pay,
        can_cancel,
        can_ship,
        can_deliver,
    )


# trace: FR-033
def test_order_exposes_the_total_quantity_and_the_prefecture_name(factory):
    """D-10 / D-12 / CD-06: 合計点数と都道府県名を表示用に導出する."""
    buyer = factory.buyer()
    order = factory.order(buyer, [(factory.sku(stock_quantity=10), 3)])
    assert order.total_quantity == 3
    assert order.shipping_address.prefecture_name == "東京都"
    order.shipping_address.prefecture_code = "99"
    assert order.shipping_address.prefecture_name == ""


# trace: FR-040
def test_low_stock_threshold_of_the_sku(factory):
    """BP-09 / FR-040: 在庫数量5個以下を低在庫とする."""
    assert factory.sku(stock_quantity=0).is_low_stock is True
    assert factory.sku(stock_quantity=5).is_low_stock is True
    assert factory.sku(stock_quantity=6).is_low_stock is False


# trace: FR-001
def test_user_role_helpers(factory):
    """CD-01 / CMN-03: 利用者区分の判定を利用者自身が返す."""
    buyer = factory.buyer()
    admin = factory.admin()
    assert (buyer.is_buyer, buyer.is_admin_user) == (True, False)
    assert (admin.is_buyer, admin.is_admin_user) == (False, True)


# trace: FR-002
def test_user_lookup_by_the_natural_key_is_the_email(factory):
    """D-01 / CMN-01: 利用者はメールアドレスで特定する（ログインの照合に用いる）."""
    user = factory.buyer(email="natural.key@example.test")
    assert User.objects.get_by_natural_key("natural.key@example.test").id == user.id


# trace: FR-001
def test_registration_date_is_mandatory_for_every_user_row(factory):
    """D-01: 登録日時は必須（値なしでは登録できない）."""
    expect_integrity_error(
        lambda: User.objects.create(
            email="no.created.at@example.test",
            name="検証",
            role=constants.UserRole.BUYER,
            password="x",
            created_at=None,
        )
    )


# trace: FR-030
def test_order_status_history_is_ordered_by_change_time(factory):
    """LOG-07 / CMN-26 / AC-UC-008-007: 状態履歴は変更日時の昇順で並ぶ."""
    from datetime import timedelta

    from core.models import OrderStatusHistory

    buyer = factory.buyer()
    order = factory.order(buyer, [(factory.sku(stock_quantity=5), 1)])
    OrderStatusHistory.objects.create(
        order=order,
        from_status=constants.OrderStatus.CREATED,
        to_status=constants.OrderStatus.PAID,
        changed_at=factory.at + timedelta(minutes=5),
        actor=buyer,
        actor_role=buyer.role,
    )
    assert [history.to_status for history in order.status_history.all()] == [
        constants.OrderStatus.CREATED,
        constants.OrderStatus.PAID,
    ]
