# trace: FR-001, FR-002, FR-003, FR-011, FR-012, FR-020, FR-021, FR-023, FR-024, FR-030, FR-031
# trace: FR-032, FR-033, FR-034, FR-040, FR-041, FR-042, FR-043
"""画面の定型文（画面要件の文言どおりであること）.

文言は `docs/requirements/ui_report_requirements.md` の該当欄（UI-05, UI-13,
UI-16/UI-17, UI-20, UI-25, UI-30, SCR-001-V04, SCR-003-V01/V02/OP01,
SCR-004-V03/OP01, SCR-005-V09/V12/V13/V15/V16/V22/V23/V24/OP02/OP03,
SCR-006-V06/OP01, SCR-007-V01/V05, SCR-008-OP01, SCR-009-V01, SCR-010-V14,
SCR-101-V01, SCR-102-V01, SCR-103-V12/OP01, SCR-901-V01〜V03, 各画面の 5.x.2）から
そのまま転記した。実装の定数と比較すると文言の後退を検出できないため、要件側の
文字列を直接書いて確認する。
"""

from datetime import timedelta

import pytest
from conftest import TEST_PASSWORD
from django.test import Client

from core import constants, errors
from core.errors import AppError
from core.services.common import now
from web import messages as screen_messages

# --- SCR-901 エラー画面（見出しとメッセージ） ---
NOT_FOUND_HEADING = "お探しのページ・データが見つかりません"
NOT_FOUND_MESSAGE = "指定されたページまたはデータは存在しないか、表示できません。一覧から選び直してください。"
FORBIDDEN_HEADING = "この画面・操作を利用する権限がありません"
FORBIDDEN_MESSAGE = "権限のある利用者でログインしてください。"
SYSTEM_ERROR_HEADING = "システムエラーが発生しました"
SYSTEM_ERROR_MESSAGE = "時間をおいて再度操作してください。解消しない場合は当社までお問い合わせください。"


# trace: FR-020
def buyer_client(factory, buyer=None):
    """ログイン済みの購入者の画面クライアント."""
    client = Client()
    client.force_login(buyer or factory.buyer())
    return client


# trace: FR-020, FR-030
def cart_of(factory, buyer, price=1000, quantity=5, stock=9):
    """明細を1件持つ利用中カート."""
    sku = factory.sku(price=price, stock_quantity=stock)
    cart = factory.cart(buyer)
    factory.cart_item(cart, sku, quantity)
    return sku


# trace: FR-012
def test_not_found_screen_shows_the_required_wording(factory):
    """SCR-901-V01: 対象なしの見出しとメッセージ."""
    body = Client().get("/products/999999").content.decode()
    assert NOT_FOUND_HEADING in body
    assert NOT_FOUND_MESSAGE in body


# trace: FR-040
def test_forbidden_screen_shows_the_required_wording(factory):
    """SCR-901-V02: 権限なしの見出しとメッセージ."""
    body = buyer_client(factory).get("/manage/orders").content.decode()
    assert FORBIDDEN_HEADING in body
    assert FORBIDDEN_MESSAGE in body


# trace: FR-012
def test_system_error_screen_shows_the_required_wording(factory):
    """SCR-901-V03: システムエラーの見出しとメッセージ."""
    from django.test import RequestFactory

    from web import views

    body = views.error_500(RequestFactory().get("/")).content.decode()
    assert SYSTEM_ERROR_HEADING in body
    assert SYSTEM_ERROR_MESSAGE in body


# trace: FR-012
def test_product_detail_shows_the_out_of_stock_notice(factory):
    """SCR-002-V11: 「この商品は現在すべての規格が在庫切れのため、カートに入れられません。」."""
    product = factory.product(name="在庫切れ商品")
    factory.sku(product=product, stock_quantity=0)
    body = Client().get(f"/products/{product.id}").content.decode()
    assert "この商品は現在すべての規格が在庫切れのため、カートに入れられません。" in body


# trace: FR-020
def test_cart_screen_shows_the_required_notices_and_the_item_count(factory):
    """SCR-005-V09 / V22 / V23: 合計点数「n点」と送料・注文前の案内."""
    buyer = factory.buyer()
    cart_of(factory, buyer, quantity=5)
    body = buyer_client(factory, buyer).get("/cart").content.decode()
    assert "5点" in body
    assert "割引後小計が5,000円以上の場合、送料は無料です（5,000円未満は送料500円）。" in body
    assert "在庫は注文確定時に確保します。価格は注文確定時点の価格で確定します。" in body


# trace: FR-020
def test_empty_cart_screen_shows_the_zero_item_message(factory):
    """SCR-005-V24: 「カートに商品がありません。」."""
    body = buyer_client(factory).get("/cart").content.decode()
    assert "カートに商品がありません。" in body


# trace: FR-020
def test_header_shows_the_cart_item_count_in_the_required_form(factory):
    """UI-05: 購入者には合計点数を「カート（n点）」の形式で併記する."""
    buyer = factory.buyer()
    cart_of(factory, buyer, quantity=3)
    body = buyer_client(factory, buyer).get("/").content.decode()
    assert "カート（3点）" in body
    visitor_body = Client().get("/").content.decode()
    assert "カート（" not in visitor_body  # 来訪者には点数を表示しない


# trace: FR-030
def test_checkout_screen_shows_the_confirmation_notice(factory):
    """SCR-006-V06: 「注文を確定すると在庫を確保します。金額は注文確定時点の価格で確定します。」."""
    buyer = factory.buyer()
    cart_of(factory, buyer)
    body = buyer_client(factory, buyer).get("/checkout").content.decode()
    assert "注文を確定すると在庫を確保します。金額は注文確定時点の価格で確定します。" in body


# trace: FR-030, FR-033
def test_order_complete_screen_shows_the_required_wording(factory, shipping_input):
    """SCR-007-V01 / V05: 「ご注文を受け付けました。」「お支払いの完了後に出荷します。」."""
    buyer = factory.buyer()
    cart_of(factory, buyer)
    client = buyer_client(factory, buyer)
    response = client.post("/checkout", shipping_input, follow=True)
    body = response.content.decode()
    assert "ご注文を受け付けました。" in body
    assert "お支払いの完了後に出荷します。" in body


# trace: FR-033
def test_order_detail_shows_the_refund_notice_for_the_buyer(factory):
    """SCR-010-V14: 「支払済の注文をキャンセルした場合、返金は当社が5営業日以内に行います。」."""
    buyer = factory.buyer()
    order = factory.order(
        buyer,
        [(factory.sku(stock_quantity=5), 1)],
        status=constants.OrderStatus.PAID,
        paid_at=factory.at,
    )
    body = buyer_client(factory, buyer).get(f"/orders/{order.id}").content.decode()
    assert "支払済の注文をキャンセルした場合、返金は当社が5営業日以内に行います。" in body


# trace: FR-042
def test_administration_order_detail_shows_the_refund_notice(factory):
    """SCR-103-V12: 「支払済の注文です。キャンセルした場合、返金は本システム外で5営業日以内に行ってください。」."""
    buyer = factory.buyer()
    order = factory.order(
        buyer, [(factory.sku(stock_quantity=5), 1)], status=constants.OrderStatus.PAID
    )
    client = Client()
    client.force_login(factory.admin())
    body = client.get(f"/manage/orders/{order.id}").content.decode()
    assert "支払済の注文です。キャンセルした場合、返金は本システム外で5営業日以内に行ってください。" in body


# trace: FR-001
def test_registration_messages_use_the_required_wording(factory):
    """SCR-003-OP01: 完了と「このメールアドレスは既に登録されています。」."""
    client = Client()
    completed = client.post(
        "/register",
        {
            "email": "wording.buyer@example.test",
            "password": TEST_PASSWORD,
            "password_confirm": TEST_PASSWORD,
            "name": "検証 太郎",
        },
        follow=True,
    )
    assert "会員登録が完了しました。ログインしてください。" in [
        str(message) for message in completed.context["messages"]
    ]

    duplicated = client.post(
        "/register",
        {
            "email": "wording.buyer@example.test",
            "password": TEST_PASSWORD,
            "password_confirm": TEST_PASSWORD,
            "name": "検証 太郎",
        },
    )
    assert "このメールアドレスは既に登録されています。" in [
        str(message) for message in duplicated.context["messages"]
    ]


# trace: FR-002, FR-003
def test_login_and_logout_messages_use_the_required_wording(factory):
    """SCR-004-OP01 / UI-20: 認証失敗の文言と「ログアウトしました。」."""
    buyer = factory.buyer(email="wording.login@example.test")
    client = Client()
    failed = client.post(
        "/login", {"email": "wording.login@example.test", "password": "Wrong2027pass"}
    )
    assert "メールアドレスまたはパスワードが正しくありません。" in [
        str(message) for message in failed.context["messages"]
    ]

    client.force_login(buyer)
    logged_out = client.post("/logout", follow=True)
    assert "ログアウトしました。" in [str(message) for message in logged_out.context["messages"]]


# trace: FR-031
def test_payment_messages_use_the_required_wording(factory):
    """SCR-008-OP01: 否認・連携エラーの文言（画面要件の文のまま）."""
    assert screen_messages.payment_error(AppError.business(errors.PAYMENT_DECLINED)) == (
        "決済が承認されませんでした。お支払いは完了していません。再度お支払いください。"
    )
    assert screen_messages.payment_error(AppError.business(errors.PAYMENT_SERVICE_ERROR)) == (
        "決済サービスとの通信でエラーが発生しました。お支払いは完了していません。"
        "時間をおいて再度お支払いください。"
    )


# trace: FR-021
def test_add_to_cart_messages_use_the_required_wording(factory):
    """SCR-002-OP01: 完了「カートに追加しました（規格名、n個）。」と失敗時の文言."""
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=20, variant_name="24cm")
    client = buyer_client(factory, buyer)
    added = client.post("/cart/items", {"sku_id": sku.id, "quantity": 2}, follow=True)
    assert "カートに追加しました（24cm、2個）。" in [
        str(message) for message in added.context["messages"]
    ]

    assert screen_messages.add_to_cart_error(AppError.validation([])) == (
        "数量は1以上の整数で入力してください。"
    )
    assert screen_messages.add_to_cart_error(
        AppError.business(
            errors.QUANTITY_LIMIT_EXCEEDED, context={"max_quantity": 10, "current_quantity": 8}
        )
    ) == "同じ規格は1注文につき10個までです（現在のカート内数量：8個）。"


# trace: FR-024
def test_coupon_code_input_message_uses_the_required_wording():
    """SCR-005-OP03: クーポンコードの入力エラーの文言."""
    assert screen_messages.coupon_error(AppError.validation([])) == (
        "クーポンコードは英字・数字・ハイフンの20文字以内で入力してください。"
    )


# trace: FR-011, FR-032, FR-040, FR-041
def test_list_screens_show_the_result_count_in_the_required_form(factory):
    """SCR-001-V04 / SCR-009-V01 / SCR-101-V01 / SCR-102-V01: 「全n件（a〜b件目を表示）」."""
    for index in range(21):
        product = factory.product(name=f"件数確認商品{index:02d}")
        factory.sku(product=product, price=1000, stock_quantity=1)
    body = Client().get("/").content.decode()
    assert "全21件（1〜20件目を表示）" in body
    second = Client().get("/", {"page": "2"}).content.decode()
    assert "全21件（21〜21件目を表示）" in second


# trace: FR-011, FR-032, FR-040, FR-041, FR-042
def test_zero_result_messages_use_the_required_wording(factory):
    """UI-30: 一覧が0件のときの画面ごとのメッセージ."""
    buyer = factory.buyer()
    admin = factory.admin()
    order = factory.order(buyer, [(factory.sku(stock_quantity=5), 1)])

    assert "該当する商品はありません。" in Client().get(
        "/", {"keyword": "該当なしキーワード"}
    ).content.decode()

    buyer_screen = Client()
    buyer_screen.force_login(buyer)
    assert "注文履歴はありません。" in buyer_screen.get(
        "/orders", {"page": "2"}
    ).content.decode()

    admin_screen = Client()
    admin_screen.force_login(admin)
    assert "該当する在庫単位はありません。" in admin_screen.get(
        "/manage/skus", {"sku": "NO-SUCH-SKU"}
    ).content.decode()
    assert "該当する注文はありません。" in admin_screen.get(
        "/manage/orders", {"order_number": "PO-99999999"}
    ).content.decode()
    assert "決済記録はありません。" in admin_screen.get(
        f"/manage/orders/{order.id}"
    ).content.decode()


# trace: FR-020, FR-030
def test_login_required_message_uses_the_required_wording(factory):
    """UI-16 / UI-17: 「ログインが必要です。ログインしていないか、30分間操作がなかったためログインが切れています。」."""
    response = Client().get("/cart", follow=True)
    assert "ログインが必要です。ログインしていないか、30分間操作がなかったためログインが切れています。" in [
        str(message) for message in response.context["messages"]
    ]


# trace: FR-001, FR-002
def test_registration_and_login_screens_show_the_required_guidance(factory):
    """SCR-003-V01 / SCR-003-V02 / SCR-004-V03: 画面の案内文."""
    registration = Client().get("/register").content.decode()
    assert "会員登録後、ログイン画面からログインしてください。" in registration
    assert (
        "8〜64文字で、英字と数字をそれぞれ1文字以上含めてください。"
        "メールアドレスと同じ文字列（英字の大文字・小文字の違いは区別しない）は使用できません。"
    ) in registration
    assert "会員でない方は会員登録してください。" in Client().get("/login").content.decode()


# trace: FR-020, FR-024
def test_cart_screen_shows_the_coupon_details_in_the_required_form(factory):
    """SCR-005-V12 / V13 / V15 / V16: 割引内容・最低購入金額・適用状況・小計の表記."""
    buyer = factory.buyer()
    sku = factory.sku(price=1000, stock_quantity=9)
    moment = now()
    coupon = factory.coupon(
        code="TEXTS10",
        discount_type=constants.DiscountType.RATE,
        discount_value=10,
        min_purchase_amount=3000,
        valid_from=moment - timedelta(days=1),
        valid_to=moment + timedelta(days=1),
    )
    cart = factory.cart(buyer, coupon=coupon)
    item = factory.cart_item(cart, sku, 5)
    client = buyer_client(factory, buyer)

    body = client.get("/cart").content.decode()
    assert "10%引き" in body  # SCR-005-V12 定率
    assert "小計3,000円以上で利用可" in body  # SCR-005-V13
    assert "適用中" in body  # SCR-005-V15 条件を満たす場合
    assert "小計（税抜）" in body  # SCR-005-V16

    item.quantity = 2  # 小計2,000円（最低購入金額未満）
    item.save(update_fields=["quantity"])
    unavailable = client.get("/cart").content.decode()
    assert "適用条件を満たしていません（小計が最低購入金額に達していません）。" in unavailable
    assert "このままでは注文を確定できません。クーポンを解除するか、条件を満たしてください。" in unavailable


# trace: FR-020, FR-024
def test_cart_screen_shows_a_fixed_coupon_and_no_minimum_in_the_required_form(factory):
    """SCR-005-V12 / V13: 定額は「n円引き」、最低購入金額0円は「条件なし」."""
    buyer = factory.buyer()
    sku = factory.sku(price=1000, stock_quantity=9)
    moment = now()
    coupon = factory.coupon(
        code="TEXTSFIX",
        discount_type=constants.DiscountType.FIXED,
        discount_value=1000,
        min_purchase_amount=0,
        valid_from=moment - timedelta(days=1),
        valid_to=moment + timedelta(days=1),
    )
    cart = factory.cart(buyer, coupon=coupon)
    factory.cart_item(cart, sku, 2)
    body = buyer_client(factory, buyer).get("/cart").content.decode()
    assert "1,000円引き" in body
    assert "条件なし" in body


# trace: FR-012, FR-020, FR-033
def test_prices_are_shown_in_the_total_amount_form(factory):
    """UI-25: 「1,100円（税込）／1,000円（税抜）」の形式で税込を主表示する."""
    buyer = factory.buyer()
    sku = cart_of(factory, buyer, price=1000, quantity=1)
    client = buyer_client(factory, buyer)
    assert "1,100円（税込）／1,000円（税抜）" in client.get("/cart").content.decode()
    assert "1,100円（税込）／1,000円（税抜）" in Client().get(
        f"/products/{sku.product_id}"
    ).content.decode()


# trace: FR-023, FR-030
def test_confirmation_texts_use_the_required_wording(factory):
    """SCR-005-OP02 / SCR-006-OP01: 確定前の確認の文言."""
    buyer = factory.buyer(name="検証 太郎")
    product = factory.product(name="ほうろう鍋")
    sku = factory.sku(product=product, variant_name="24cm", price=5000, stock_quantity=9)
    cart = factory.cart(buyer)
    factory.cart_item(cart, sku, 1)
    client = buyer_client(factory, buyer)

    cart_body = client.get("/cart").content.decode()
    assert "ほうろう鍋（24cm）をカートから削除します。よろしいですか？" in cart_body

    checkout_body = client.get("/checkout").content.decode()
    assert "合計（税込）5,500円で注文を確定します。よろしいですか？" in checkout_body


# trace: FR-043
def test_tracking_number_input_error_uses_the_required_wording(factory):
    """SCR-103-OP01: 「配送伝票番号は英数字とハイフンの30文字以内で入力してください。」."""
    admin = factory.admin()
    order = factory.order(
        factory.buyer(), [(factory.sku(stock_quantity=5), 1)], status=constants.OrderStatus.PAID
    )
    client = Client()
    client.force_login(admin)
    response = client.post(
        f"/manage/orders/{order.id}/shipment", {"tracking_number": "A" * 31}
    )
    assert response.status_code == 200
    assert response.context["field_errors"]["tracking_number"] == [
        "配送伝票番号は英数字とハイフンの30文字以内で入力してください。"
    ]
    assert "配送伝票番号は英数字とハイフンの30文字以内で入力してください。" in response.content.decode()


# trace: FR-011, FR-041
@pytest.mark.parametrize(
    ("path", "conditions"),
    [("/", {"sort": "cheapest"}), ("/manage/skus", {"supplier_id": "999999"})],
)
def test_search_condition_error_uses_the_required_wording(factory, path, conditions):
    """SCR-001 5.1.2 / SCR-101 5.11.2: 「検索条件に誤りがあります。条件を指定し直してください。」."""
    client = Client()
    if path.startswith("/manage"):
        client.force_login(factory.admin())
    response = client.get(path, conditions)
    assert "検索条件に誤りがあります。条件を指定し直してください。" in [
        str(message) for message in response.context["messages"]
    ]
