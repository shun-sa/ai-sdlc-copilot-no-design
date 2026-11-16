# trace: FR-001, FR-002, FR-003, FR-004, FR-011, FR-012, FR-020, FR-021, FR-022, FR-023, FR-024
# trace: FR-025, FR-030, FR-031, FR-032, FR-033, FR-034, FR-040, FR-041, FR-042, FR-043, FR-044
# trace: FR-045, NFR-SC-04
"""画面（SCR-001〜SCR-103, SCR-901）の振る舞い.

The screens call the same services as the Web API and add no business rule
(FCN-09). Expected results come from 画面要件 (SCR-001 5.1.2, SCR-002-OP01,
SCR-003-OP01, SCR-004-OP01, SCR-005-OP01/OP03, SCR-006-OP01, SCR-007-V01,
SCR-008-OP01, SCR-010-OP02, SCR-101/102/103, SCR-901), CMN-17（入力値の保持）,
UI-16/UI-17（ログイン後に元の画面へ戻る）and MSG-01..MSG-07.
"""

from datetime import timedelta

import pytest
from conftest import TEST_PASSWORD
from django.test import Client

from core import constants
from core.models import AuditLog, CartItem, Order
from core.services.common import now


# trace: FR-002
def signed_in(buyer):
    """画面のログイン状態を持つクライアント."""
    client = Client()
    client.force_login(buyer)
    return client


# trace: FR-021
def message_texts(response):
    """画面に表示されたメッセージの文言."""
    return [str(message) for message in response.context["messages"]]


# trace: FR-011
def test_product_list_screen_is_available_to_a_visitor(factory):
    """SCR-001 / AC-UC-003-019: 来訪者も商品一覧を閲覧できる."""
    product = factory.product(name="公開商品")
    factory.sku(product=product, price=1000, stock_quantity=1)
    response = Client().get("/")
    assert response.status_code == 200
    assert "公開商品" in response.content.decode()


# trace: FR-011
def test_product_list_screen_reports_invalid_conditions_without_the_list(factory):
    """SCR-001 5.1.2 / AC-UC-003-009: 条件誤りは定型文と項目別の理由を示す."""
    response = Client().get("/", {"sort": "cheapest", "page": "0"})
    assert response.status_code == 200
    assert response.context["search_failed"] is True
    assert response.context["page_obj"] is None
    assert "検索条件に誤りがあります" in " ".join(message_texts(response))


# trace: FR-012
def test_product_detail_screen_and_the_not_found_screen(factory):
    """SCR-002 / SCR-901-V01: 非公開・存在しない商品は対象なしの画面を表示する."""
    product = factory.product(name="詳細商品")
    factory.sku(product=product, stock_quantity=0)
    assert Client().get(f"/products/{product.id}").status_code == 200

    missing = Client().get("/products/999999")
    assert missing.status_code == 404
    # SCR-901-V01 の見出しとメッセージ（文言は test_screen_texts.py で固定）
    assert "お探しのページ・データが見つかりません" in missing.content.decode()


# trace: FR-001
def test_registration_screen_completes_and_redirects_to_the_login_screen(factory):
    """SCR-003 / MSG-02 / AC-UC-001-002: 登録完了後はログイン画面へ遷移する."""
    response = Client().post(
        "/register",
        {
            "email": "screen.buyer@example.test",
            "password": TEST_PASSWORD,
            "password_confirm": TEST_PASSWORD,
            "name": "検証 太郎",
        },
    )
    assert response.status_code == 302
    assert response["Location"] == "/login"


# trace: FR-001
def test_registration_screen_keeps_the_input_except_the_password(factory):
    """CMN-17 / AC-UC-001-018: 入力値を保持し、パスワードは保持しない."""
    response = Client().post(
        "/register",
        {
            "email": "bad-address",
            "password": TEST_PASSWORD,
            "password_confirm": "",
            "name": "検証 太郎",
        },
    )
    assert response.status_code == 200
    assert response.context["values"]["email"] == "bad-address"
    assert response.context["values"]["name"] == "検証 太郎"
    assert "email" in response.context["field_errors"]
    assert TEST_PASSWORD not in response.content.decode()


# trace: FR-001
def test_registration_screen_shows_the_duplicate_email_message(factory):
    """SCR-003-OP01: 登録済みのメールアドレスは所定の文言で通知する."""
    factory.buyer(email="dup.screen@example.test")
    response = Client().post(
        "/register",
        {
            "email": "dup.screen@example.test",
            "password": TEST_PASSWORD,
            "password_confirm": TEST_PASSWORD,
            "name": "検証",
        },
    )
    assert "このメールアドレスは既に登録されています。" in message_texts(response)


# trace: FR-002
@pytest.mark.parametrize(
    ("role", "expected"),
    [(constants.UserRole.BUYER, "/"), (constants.UserRole.ADMIN, "/manage/orders")],
)
def test_login_screen_redirects_by_role(factory, role, expected):
    """SCR-004 / AC-UC-002-003: 購入者は商品一覧、管理者は注文一覧へ遷移する."""
    user = factory.user(role=role, email=f"{role}.screen@example.test")
    response = Client().post("/login", {"email": user.email, "password": TEST_PASSWORD})
    assert response.status_code == 302
    assert response["Location"] == expected


# trace: FR-002
def test_login_screen_returns_to_the_requested_internal_screen(factory):
    """UI-16 / UI-17 / AC-UC-002-016: ログイン後は元の画面へ戻る."""
    buyer = factory.buyer(email="next.screen@example.test")
    response = Client().post(
        "/login", {"email": buyer.email, "password": TEST_PASSWORD, "next": "/cart"}
    )
    assert response["Location"] == "/cart"


# trace: FR-002, NFR-SC-04
@pytest.mark.parametrize("target", ["https://example.invalid/steal", "//example.invalid", "javascript:alert(1)"])
def test_login_screen_refuses_an_external_redirect_target(factory, target):
    """NFR-SC-04 / CWE-601: 外部のアドレスへは遷移しない."""
    buyer = factory.buyer(email="safe.screen@example.test")
    response = Client().post(
        "/login", {"email": buyer.email, "password": TEST_PASSWORD, "next": target}
    )
    assert response["Location"] == "/"


# trace: FR-002
def test_login_screen_shows_the_authentication_failure_message(factory):
    """SCR-004-OP01 / AC-UC-002-017: どちらが誤りかを区別しない文言を表示する."""
    factory.buyer(email="fail.screen@example.test")
    response = Client().post(
        "/login", {"email": "fail.screen@example.test", "password": "Wrong2027pass"}
    )
    assert response.status_code == 200
    assert "メールアドレスまたはパスワードが正しくありません。" in message_texts(response)


# trace: FR-020, FR-021, FR-030, FR-032, FR-033, FR-040, FR-041, FR-042, FR-043
def test_every_screen_applies_the_authentication_and_authorization_funnel(factory):
    """CMN-02 / CMN-03 / UI-17 / SCR-901-V02: どの画面も未ログイン・区分違いを通さない."""
    buyer = factory.buyer()
    admin = factory.admin()
    sku = factory.sku(price=1000, stock_quantity=9)
    cart = factory.cart(buyer)
    item = factory.cart_item(cart, sku, 1)
    order = factory.order(buyer, [(sku, 1)], status=constants.OrderStatus.PAID)

    buyer_screens = [
        ("GET", "/cart", {}),
        ("POST", "/cart/items", {"sku_id": sku.id, "quantity": 1}),
        ("POST", f"/cart/items/{item.id}/quantity", {"quantity": 2}),
        ("POST", f"/cart/items/{item.id}/delete", {}),
        ("POST", "/cart/coupon", {"coupon_code": "ANYCODE"}),
        ("POST", "/cart/coupon/clear", {}),
        ("GET", "/checkout", {}),
        ("GET", "/orders", {}),
        ("GET", f"/orders/{order.id}", {}),
        ("GET", f"/orders/{order.id}/complete", {}),
        ("GET", f"/orders/{order.id}/payment", {}),
        ("POST", f"/orders/{order.id}/cancel", {}),
    ]
    admin_screens = [
        ("GET", "/manage/skus", {}),
        ("GET", "/manage/orders", {}),
        ("GET", f"/manage/orders/{order.id}", {}),
        ("POST", f"/manage/orders/{order.id}/shipment", {}),
        ("POST", f"/manage/orders/{order.id}/delivery", {}),
        ("POST", f"/manage/orders/{order.id}/cancellation", {}),
    ]

    visitor = Client()
    for method, path, data in buyer_screens + admin_screens:
        response = visitor.post(path, data) if method == "POST" else visitor.get(path, data)
        assert response.status_code == 302, path
        assert response["Location"].startswith("/login"), path

    as_admin = signed_in(admin)
    for method, path, data in buyer_screens:
        response = as_admin.post(path, data) if method == "POST" else as_admin.get(path, data)
        assert response.status_code == 403, path

    as_buyer = signed_in(buyer)
    for method, path, data in admin_screens:
        response = as_buyer.post(path, data) if method == "POST" else as_buyer.get(path, data)
        assert response.status_code == 403, path

    order.refresh_from_db()
    item.refresh_from_db()
    assert order.status == constants.OrderStatus.PAID
    assert item.quantity == 1


# trace: FR-003
def test_logout_without_a_login_state_is_accepted_without_a_message(factory):
    """UI-20 / CMN-02: ログイン状態が無い場合のログアウトは SCR-001 へ戻すだけとする."""
    response = Client().post("/logout")
    assert response.status_code == 302
    assert response["Location"] == "/"
    assert AuditLog.objects.count() == 0


# trace: FR-011, FR-040, FR-041
def test_field_only_search_errors_are_shown_without_the_fixed_sentence(factory):
    """SCR-001-OP01 / SCR-101-OP01 / SCR-102-OP01: 項目別の理由だけを表示する場合.

    固定文の不在は、表示文言の一覧（空になり得る）だけでなく、画面本文（空に
    ならない）に対しても判定する。
    """
    fixed_sentence = "検索条件に誤りがあります。条件を指定し直してください。"
    visitor = Client()
    product_list = visitor.get("/", {"keyword": "あ" * 51})
    assert product_list.context["search_failed"] is True
    assert "keyword" in product_list.context["field_errors"]
    assert fixed_sentence not in message_texts(product_list)
    assert fixed_sentence not in product_list.content.decode()
    assert "キーワードは50文字以内で入力してください。" in product_list.context["field_errors"]["keyword"]

    admin_screen = Client()
    admin_screen.force_login(factory.admin())
    skus = admin_screen.get("/manage/skus", {"sku": "A" * 33})
    assert "sku" in skus.context["field_errors"]
    assert fixed_sentence not in message_texts(skus)
    assert fixed_sentence not in skus.content.decode()

    orders_list = admin_screen.get("/manage/orders", {"order_number": "PO-1"})
    assert "order_number" in orders_list.context["field_errors"]
    assert fixed_sentence not in message_texts(orders_list)
    assert fixed_sentence not in orders_list.content.decode()


# trace: FR-002, NFR-SC-04
@pytest.mark.parametrize("target", ["cart", "//example.invalid", "", "  "])
def test_login_accepts_only_a_path_of_this_site_as_the_return_target(factory, target):
    """UI-16 / UI-17 / NFR-SC-04: 戻り先は本システム内の画面の経路に限る."""
    buyer = factory.buyer(email="target.check@example.test")
    response = Client().post(
        "/login",
        {"email": "target.check@example.test", "password": TEST_PASSWORD, "next": target},
    )
    assert response.status_code == 302
    assert response["Location"] == "/"
    assert buyer.is_buyer


# trace: FR-003
def test_logout_screen_records_the_audit_log(factory):
    """CMN-24 / AC-UC-002-018: 画面のログアウトを監査ログに記録する."""
    buyer = factory.buyer()
    response = signed_in(buyer).post("/logout")
    assert response["Location"] == "/"
    assert AuditLog.objects.filter(
        event_type=constants.AuditEventType.LOGOUT, user=buyer
    ).exists()


# trace: FR-020
def test_cart_screen_requires_a_login_and_returns_after_it(factory):
    """CMN-02 / UI-16 / AC-UC-004-021: 未ログインはログイン画面へ誘導する."""
    response = Client().get("/cart")
    assert response.status_code == 302
    assert response["Location"] == "/login?next=%2Fcart"


# trace: FR-021
def test_add_to_cart_as_a_visitor_returns_to_the_product_screen(factory):
    """SCR-002-OP01【来訪者】/ AC-UC-004-024: ログイン後に商品詳細へ戻る."""
    sku = factory.sku(stock_quantity=3)
    response = Client().post(
        "/cart/items",
        {"sku_id": sku.id, "quantity": 1, "return_to": f"/products/{sku.product_id}"},
    )
    assert response.status_code == 302
    assert response["Location"] == f"/login?next=%2Fproducts%2F{sku.product_id}"


# trace: FR-021
def test_add_to_cart_shows_the_completion_message(factory):
    """SCR-002-OP01 / AC-UC-004-023: 完了メッセージに規格名と数量を表示する."""
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=5, variant_name="24cm")
    response = signed_in(buyer).post(
        "/cart/items", {"sku_id": sku.id, "quantity": 2}, follow=True
    )
    assert "カートに追加しました（24cm、2個）。" in message_texts(response)
    assert CartItem.objects.get(sku=sku).quantity == 2


# trace: FR-021
def test_add_to_cart_shows_the_quantity_limit_message(factory):
    """SCR-002-OP01 失敗時: 数量上限超過の文言と現在のカート内数量を示す."""
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=20)
    client = signed_in(buyer)
    client.post("/cart/items", {"sku_id": sku.id, "quantity": 10})
    response = client.post("/cart/items", {"sku_id": sku.id, "quantity": 1}, follow=True)
    assert "同じ規格は1注文につき10個までです（現在のカート内数量：10個）。" in message_texts(response)


# trace: FR-022, FR-023
def test_cart_screen_quantity_change_and_removal(factory):
    """SCR-005 / FR-022 / FR-023: 数量変更・削除の完了メッセージを表示する."""
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=10)
    cart = factory.cart(buyer)
    item = factory.cart_item(cart, sku, 1)
    client = signed_in(buyer)

    changed = client.post(f"/cart/items/{item.id}/quantity", {"quantity": 3}, follow=True)
    assert "数量を変更しました。" in message_texts(changed)
    removed = client.post(f"/cart/items/{item.id}/delete", follow=True)
    assert "カートから削除しました。" in message_texts(removed)
    assert CartItem.objects.count() == 0


# trace: FR-024, FR-025
def test_cart_screen_coupon_messages(factory):
    """SCR-005-OP03: クーポンの適用・解除と、条件を満たさない場合の文言."""
    buyer = factory.buyer()
    sku = factory.sku(price=1000, stock_quantity=5)
    cart = factory.cart(buyer)
    factory.cart_item(cart, sku, 1)
    moment = now()
    factory.coupon(
        code="SCREEN10",
        min_purchase_amount=3000,
        valid_from=moment - timedelta(days=1),
        valid_to=moment + timedelta(days=1),
    )
    client = signed_in(buyer)

    failed = client.post("/cart/coupon", {"coupon_code": "SCREEN10"}, follow=True)
    assert any("最低購入金額" in text for text in message_texts(failed))

    cleared = client.post("/cart/coupon/clear", follow=True)
    assert "クーポンを解除しました。" in message_texts(cleared)


# trace: FR-030
def test_checkout_screen_without_lines_returns_to_the_cart(factory):
    """SCR-006 表示条件 / AC-UC-006-013: 明細0件では注文手続きを表示しない."""
    buyer = factory.buyer()
    response = signed_in(buyer).get("/checkout")
    assert response.status_code == 302
    assert response["Location"] == "/cart"


# trace: FR-030
def test_checkout_screen_prefills_the_recipient_with_the_buyer_name(factory):
    """SCR-006-IN01: 受取人氏名の初期値はログイン中の購入者の氏名."""
    buyer = factory.buyer(name="検証 花子")
    sku = factory.sku(price=1000, stock_quantity=5)
    cart = factory.cart(buyer)
    factory.cart_item(cart, sku, 1)
    response = signed_in(buyer).get("/checkout")
    assert response.status_code == 200
    assert response.context["values"]["recipient_name"] == "検証 花子"


# trace: FR-030
def test_checkout_screen_confirms_the_order_and_goes_to_the_completion_screen(
    factory, shipping_input
):
    """SCR-007 / MSG-02 / AC-UC-006-026: 完了画面に注文番号と合計金額を表示する."""
    buyer = factory.buyer()
    sku = factory.sku(price=5000, stock_quantity=5)
    cart = factory.cart(buyer)
    factory.cart_item(cart, sku, 1)

    response = signed_in(buyer).post("/checkout", shipping_input, follow=True)
    order = Order.objects.get()
    assert response.status_code == 200
    assert response.redirect_chain[-1][0] == f"/orders/{order.id}/complete"
    body = response.content.decode()
    assert order.order_number in body
    assert "5,500円" in body


# trace: FR-030
def test_checkout_screen_keeps_the_input_when_the_address_is_invalid(factory, shipping_input):
    """SCR-006-OP01 / CMN-17 / AC-UC-006-028: 項目別の理由を示し入力値を保持する."""
    buyer = factory.buyer()
    sku = factory.sku(price=1000, stock_quantity=5)
    cart = factory.cart(buyer)
    factory.cart_item(cart, sku, 1)
    shipping_input["postal_code"] = "12345"

    response = signed_in(buyer).post("/checkout", shipping_input)
    assert response.status_code == 200
    assert "postal_code" in response.context["field_errors"]
    assert response.context["values"]["recipient_name"] == "検証 花子"
    assert Order.objects.count() == 0


# trace: FR-031
def test_payment_screen_is_skipped_for_an_order_that_cannot_be_paid(factory):
    """SCR-008 5.8.2 / AC-UC-007-006: 注文受付以外は注文詳細へ遷移する."""
    buyer = factory.buyer()
    order = factory.order(
        buyer, [(factory.sku(stock_quantity=5), 1)], status=constants.OrderStatus.PAID
    )
    response = signed_in(buyer).get(f"/orders/{order.id}/payment", follow=True)
    assert response.redirect_chain[-1][0] == f"/orders/{order.id}"
    assert "この注文は支払できません（現在の状態：支払済）。" in message_texts(response)


# trace: FR-031
def test_payment_screen_reports_a_decline_and_keeps_the_order(factory):
    """SCR-008-OP01 / AC-UC-007-004: 否認の文言を表示し注文受付のままとする."""
    buyer = factory.buyer()
    order = factory.order(buyer, [(factory.sku(stock_quantity=5), 1)])
    response = signed_in(buyer).post(
        f"/orders/{order.id}/payment",
        {"instruction": constants.PaymentInstruction.DECLINE},
    )
    assert response.status_code == 200
    assert any("決済が承認されませんでした" in text for text in message_texts(response))
    order.refresh_from_db()
    assert order.status == constants.OrderStatus.CREATED


# trace: FR-031
def test_payment_screen_reports_an_invalid_instruction_as_a_field_error(factory):
    """SCR-008-OP01 / AC-UC-007-008: 模擬決済の結果の入力エラーとして表示する."""
    buyer = factory.buyer()
    order = factory.order(buyer, [(factory.sku(stock_quantity=5), 1)])
    response = signed_in(buyer).post(f"/orders/{order.id}/payment", {"instruction": "maybe"})
    assert response.status_code == 200
    assert "instruction" in response.context["field_errors"]


# trace: FR-031
def test_payment_screen_completes_the_payment(factory):
    """SCR-008 / MSG-02 / AC-UC-007-002: 承認後は注文詳細へ遷移し完了を表示する."""
    buyer = factory.buyer()
    order = factory.order(buyer, [(factory.sku(stock_quantity=5), 1)])
    response = signed_in(buyer).post(
        f"/orders/{order.id}/payment",
        {"instruction": constants.PaymentInstruction.APPROVE},
        follow=True,
    )
    assert response.redirect_chain[-1][0] == f"/orders/{order.id}"
    assert "支払が完了しました。" in message_texts(response)


# trace: FR-032, FR-033
def test_order_history_and_detail_screens(factory):
    """SCR-009 / SCR-010 / AC-UC-008-013: 一覧と詳細を所定の形式で表示する."""
    buyer = factory.buyer()
    order = factory.order(buyer, [(factory.sku(price=1000, stock_quantity=5), 2)])
    client = signed_in(buyer)

    history = client.get("/orders")
    assert history.status_code == 200
    assert order.order_number in history.content.decode()

    detail = client.get(f"/orders/{order.id}")
    assert detail.status_code == 200
    body = detail.content.decode()
    assert "注文受付" in body
    assert "2,000円" in body


# trace: FR-032
def test_order_history_screen_reports_an_invalid_page(factory):
    """SCR-009 5.9.2 / AC-UC-008-005: ページ指定の誤りは定型文で通知し一覧を出さない."""
    buyer = factory.buyer()
    response = signed_in(buyer).get("/orders", {"page": "0"})
    assert response.context["search_failed"] is True
    assert response.context["page_obj"] is None


# trace: FR-033
def test_order_detail_of_another_buyer_shows_the_not_found_screen(factory):
    """CMN-04 / SCR-901-V01 / AC-UC-008-010: 他の購入者の注文は対象なしとする."""
    owner = factory.buyer()
    other = factory.buyer()
    order = factory.order(owner, [(factory.sku(stock_quantity=5), 1)])
    response = signed_in(other).get(f"/orders/{order.id}")
    assert response.status_code == 404


# trace: FR-034
def test_order_cancellation_screen_shows_the_refund_notice_for_a_paid_order(factory):
    """SCR-010-OP02 / BR-15: 支払済だった注文のキャンセルは返金の案内を併記する."""
    buyer = factory.buyer()
    order = factory.order(
        buyer,
        [(factory.sku(stock_quantity=5), 1)],
        status=constants.OrderStatus.PAID,
        paid_at=factory.at,
    )
    response = signed_in(buyer).post(f"/orders/{order.id}/cancel", follow=True)
    assert any("返金は当社が5営業日以内に行います。" in text for text in message_texts(response))
    order.refresh_from_db()
    assert order.status == constants.OrderStatus.CANCELLED


# trace: FR-034
def test_order_cancellation_screen_reports_the_state_error(factory):
    """SCR-010-OP02 / AC-UC-009-005: 出荷済はキャンセルできない旨を表示する."""
    buyer = factory.buyer()
    order = factory.order(
        buyer, [(factory.sku(stock_quantity=5), 1)], status=constants.OrderStatus.SHIPPED
    )
    response = signed_in(buyer).post(f"/orders/{order.id}/cancel", follow=True)
    assert "この注文はキャンセルできません（現在の状態：出荷済）。" in message_texts(response)


# trace: FR-040, FR-041
def test_administration_screens_are_refused_for_a_buyer(factory):
    """CMN-03 / SCR-901-V02 / AC-UC-010-010: 購入者には権限なしの画面を表示する."""
    client = signed_in(factory.buyer())
    for path in ("/manage/skus", "/manage/orders"):
        response = client.get(path)
        assert response.status_code == 403
        assert "この画面・操作を利用する権限がありません" in response.content.decode()


# trace: FR-040
def test_administration_sku_screen_lists_the_stock(factory):
    """SCR-101 / AC-UC-010-001: 管理者は在庫単位一覧を参照できる."""
    admin = factory.admin()
    factory.sku(code="SKU-ADMIN", stock_quantity=2)
    response = Client()
    response.force_login(admin)
    page = response.get("/manage/skus")
    assert page.status_code == 200
    assert "SKU-ADMIN" in page.content.decode()


# trace: FR-040
def test_administration_sku_screen_reports_invalid_conditions(factory):
    """SCR-101 5.11.2 / AC-UC-010-009: 条件誤りは一覧を表示せず理由を示す."""
    client = Client()
    client.force_login(factory.admin())
    response = client.get("/manage/skus", {"supplier_id": "999999"})
    assert response.context["search_failed"] is True
    assert "supplier_id" in response.context["field_errors"]


# trace: FR-041, FR-042
def test_administration_order_screens(factory):
    """SCR-102 / SCR-103 / AC-UC-011-001 / AC-UC-011-009: 注文一覧と注文詳細."""
    admin = factory.admin()
    buyer = factory.buyer(email="admin.screen@example.test")
    order = factory.order(buyer, [(factory.sku(stock_quantity=5), 1)])
    client = Client()
    client.force_login(admin)

    listing = client.get("/manage/orders")
    assert listing.status_code == 200
    assert order.order_number in listing.content.decode()

    detail = client.get(f"/manage/orders/{order.id}")
    assert detail.status_code == 200
    assert "admin.screen@example.test" in detail.content.decode()


# trace: FR-041
def test_administration_order_screen_reports_invalid_conditions(factory):
    """SCR-102 5.12.2 / AC-UC-011-005: 検索条件の誤りは一覧を表示しない."""
    client = Client()
    client.force_login(factory.admin())
    response = client.get("/manage/orders", {"ordered_from": "2027-13-01"})
    assert response.context["search_failed"] is True
    assert "ordered_from" in response.context["field_errors"]


# trace: FR-043
def test_shipment_registration_screen(factory):
    """SCR-103-OP01 / AC-UC-011-010 / AC-UC-011-013: 出荷登録と入力エラーの保持."""
    admin = factory.admin()
    buyer = factory.buyer()
    order = factory.order(
        buyer, [(factory.sku(stock_quantity=5), 1)], status=constants.OrderStatus.PAID
    )
    client = Client()
    client.force_login(admin)

    invalid = client.post(
        f"/manage/orders/{order.id}/shipment", {"tracking_number": "A" * 31}
    )
    assert invalid.status_code == 200
    assert "tracking_number" in invalid.context["field_errors"]
    assert invalid.context["values"]["tracking_number"] == "A" * 31

    shipped = client.post(
        f"/manage/orders/{order.id}/shipment", {"tracking_number": "TRACK-1"}, follow=True
    )
    assert "出荷登録しました。" in message_texts(shipped)


# trace: FR-044, FR-045
def test_delivery_and_cancellation_screens(factory):
    """SCR-103-OP02 / SCR-103-OP03 / AC-UC-011-015 / AC-UC-012-001."""
    admin = factory.admin()
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=5)
    shipped = factory.order(buyer, [(sku, 1)], status=constants.OrderStatus.SHIPPED)
    created = factory.order(buyer, [(sku, 1)])
    client = Client()
    client.force_login(admin)

    delivered = client.post(f"/manage/orders/{shipped.id}/delivery", follow=True)
    assert "配達完了を登録しました。" in message_texts(delivered)

    cancelled = client.post(f"/manage/orders/{created.id}/cancellation", follow=True)
    assert "注文をキャンセルしました。在庫を戻しました。" in message_texts(cancelled)


# trace: FR-043
def test_shipment_registration_reports_the_state_error(factory):
    """SCR-103-OP01 / AC-UC-011-014: 支払済以外の注文は出荷登録できない旨を示す."""
    admin = factory.admin()
    order = factory.order(factory.buyer(), [(factory.sku(stock_quantity=5), 1)])
    client = Client()
    client.force_login(admin)
    response = client.post(f"/manage/orders/{order.id}/shipment", follow=True)
    assert "この注文は出荷登録できません（現在の状態：注文受付）。" in message_texts(response)


# trace: FR-004, FR-020
def test_layout_shows_the_cart_quantity_for_a_signed_in_buyer(factory):
    """UI-05 / UI-06 / AC-UC-004-023: ヘッダーにカートの合計点数を表示する."""
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=10)
    cart = factory.cart(buyer)
    factory.cart_item(cart, sku, 3)
    response = signed_in(buyer).get("/")
    assert response.context["layout_cart_quantity"] == 3
    assert response.context["layout_is_buyer"] is True

    visitor = Client().get("/")
    assert visitor.context["layout_user"] is None
    assert visitor.context["layout_cart_quantity"] is None


# trace: FR-022
def test_cart_screen_reports_a_failed_quantity_change(factory):
    """SCR-005-OP01 失敗時: 数量変更の失敗を文言で表示し、数量を変えない."""
    buyer = factory.buyer()
    sku = factory.sku(price=1000, stock_quantity=2)
    cart = factory.cart(buyer)
    item = factory.cart_item(cart, sku, 1)

    response = signed_in(buyer).post(
        f"/cart/items/{item.id}/quantity", {"quantity": 5}, follow=True
    )
    assert "在庫が不足しています（現在の在庫数量：2個）。" in message_texts(response)
    item.refresh_from_db()
    assert item.quantity == 1


# trace: FR-041
def test_administration_order_screen_reports_a_page_error_with_the_fixed_sentence(factory):
    """SCR-102 5.12.2: ページの指定誤りは定型文と項目（ページ）の理由を表示する."""
    client = Client()
    client.force_login(factory.admin())
    response = client.get("/manage/orders", {"page": "0"})
    assert response.context["search_failed"] is True
    assert response.context["page_obj"] is None
    assert "検索条件に誤りがあります。条件を指定し直してください。" in message_texts(response)
    assert ("ページ", "ページ番号は1以上の整数で指定してください。") in response.context[
        "condition_items"
    ]


# trace: FR-030
def test_confirming_twice_from_the_screen_creates_one_order_and_returns_to_the_cart(
    factory, shipping_input
):
    """SCR-006-OP01「カートが空（連続操作の2回目以降を含む）」: 2回目は SCR-005 へ戻す."""
    buyer = factory.buyer()
    sku = factory.sku(price=1000, stock_quantity=9)
    cart = factory.cart(buyer)
    factory.cart_item(cart, sku, 1)
    client = signed_in(buyer)

    first = client.post("/checkout", shipping_input, follow=True)
    assert first.status_code == 200
    assert Order.objects.count() == 1

    second = client.post("/checkout", shipping_input, follow=True)
    assert second.redirect_chain[-1][0] == "/cart"
    assert "カートに商品がありません。" in message_texts(second)
    assert Order.objects.count() == 1
    sku.refresh_from_db()
    assert sku.stock_quantity == 8  # 引当は1回だけ


# trace: FR-031
def test_paying_twice_from_the_screen_is_refused_with_the_state_message(factory):
    """SCR-008 5.8.2 / AC-UC-007-006: 2回目の支払は状態不正として注文詳細へ戻す."""
    buyer = factory.buyer()
    order = factory.order(buyer, [(factory.sku(stock_quantity=5), 1)])
    client = signed_in(buyer)

    first = client.post(
        f"/orders/{order.id}/payment",
        {"instruction": constants.PaymentInstruction.APPROVE},
        follow=True,
    )
    assert "支払が完了しました。" in message_texts(first)

    second = client.post(
        f"/orders/{order.id}/payment",
        {"instruction": constants.PaymentInstruction.APPROVE},
        follow=True,
    )
    assert second.redirect_chain[-1][0] == f"/orders/{order.id}"
    assert "この注文は支払できません（現在の状態：支払済）。" in message_texts(second)
    order.refresh_from_db()
    assert order.status == constants.OrderStatus.PAID
    assert order.payments.count() == 1  # 承認の決済記録は1件だけ


# trace: FR-012
def test_error_screens_are_rendered_for_each_kind(factory):
    """SCR-901-V01/V02/V03: 対象なし・権限なし・システムエラーの画面を持つ."""
    from django.test import RequestFactory

    from web import views

    request = RequestFactory().get("/")
    assert views.error_404(request).status_code == 404
    assert views.error_403(request).status_code == 403
    assert views.error_500(request).status_code == 500


# trace: FR-023, FR-033
def test_screens_show_the_not_found_screen_for_targets_of_another_buyer(factory):
    """SCR-901-V01 / CMN-04: 他人の注文・削除済み明細の操作は対象なしの画面とする."""
    owner = factory.buyer()
    other = factory.buyer()
    sku = factory.sku(stock_quantity=5)
    order = factory.order(owner, [(sku, 1)])
    cart = factory.cart(owner)
    item = factory.cart_item(cart, sku, 1)

    client = signed_in(other)
    assert client.get(f"/orders/{order.id}").status_code == 404
    assert client.get(f"/orders/{order.id}/complete").status_code == 404
    assert client.get(f"/orders/{order.id}/payment").status_code == 404
    assert client.post(f"/cart/items/{item.id}/delete").status_code == 404
    # 入力は正しい値を与え、対象の所有の判定まで到達させる（CMN-14 ③→④）
    assert client.post(f"/cart/items/{item.id}/quantity", {"quantity": 2}).status_code == 404
    item.refresh_from_db()
    assert item.quantity == 1


# trace: FR-042, FR-044, FR-045
def test_administration_screens_report_the_state_and_missing_targets(factory):
    """SCR-103-OP02 / SCR-103-OP03 / SCR-901-V01: 状態不正の文言と対象なしの画面."""
    admin = factory.admin()
    sku = factory.sku(stock_quantity=5)
    created = factory.order(factory.buyer(), [(sku, 1)])
    client = Client()
    client.force_login(admin)

    delivery = client.post(f"/manage/orders/{created.id}/delivery", follow=True)
    assert "この注文は配達完了登録できません（現在の状態：注文受付）。" in message_texts(delivery)

    shipped = factory.order(
        factory.buyer(), [(sku, 1)], status=constants.OrderStatus.SHIPPED
    )
    cancellation = client.post(f"/manage/orders/{shipped.id}/cancellation", follow=True)
    assert "この注文はキャンセルできません（現在の状態：出荷済）。" in message_texts(cancellation)

    assert client.get("/manage/orders/999999").status_code == 404


# trace: FR-031
def test_payment_screen_reports_the_interface_error(factory, monkeypatch):
    """SCR-008-OP01 / ERR-07: 連携エラーの文言を表示し注文受付のままとする."""
    from core.services import payment_gateway

    buyer = factory.buyer()
    order = factory.order(buyer, [(factory.sku(stock_quantity=5), 1)])

    def unavailable(request):
        raise payment_gateway.PaymentUnavailableError("timed out")

    monkeypatch.setattr(payment_gateway, "request_payment", unavailable)
    response = signed_in(buyer).post(
        f"/orders/{order.id}/payment",
        {"instruction": constants.PaymentInstruction.APPROVE},
    )
    assert response.status_code == 200
    assert (
        "決済サービスとの通信でエラーが発生しました。お支払いは完了していません。"
        "時間をおいて再度お支払いください。"
    ) in message_texts(response)
    order.refresh_from_db()
    assert order.status == constants.OrderStatus.CREATED


# trace: FR-030
def test_checkout_screen_returns_to_the_cart_when_the_cart_became_empty(factory, shipping_input):
    """SCR-006-OP01 / AC-UC-006-021: 連続操作の2回目以降はカートが空として SCR-005 へ戻す."""
    buyer = factory.buyer()
    sku = factory.sku(price=1000, stock_quantity=9)
    cart = factory.cart(buyer)
    item = factory.cart_item(cart, sku, 1)
    client = signed_in(buyer)
    client.get("/checkout")  # 画面表示まではカートに明細がある
    item.delete()

    response = client.post("/checkout", shipping_input, follow=True)
    assert response.redirect_chain[-1][0] == "/cart"
    assert "カートに商品がありません。" in message_texts(response)
    assert Order.objects.count() == 0


# trace: FR-030, FR-024
def test_checkout_screen_warns_about_a_coupon_that_cannot_be_applied(factory):
    """SCR-006-V04 / MSG-07: 適用条件を満たさないクーポンの警告を表示する."""
    buyer = factory.buyer()
    sku = factory.sku(price=1000, stock_quantity=9)
    moment = now()
    coupon = factory.coupon(
        code="CHECKOUT10",
        min_purchase_amount=5000,
        valid_from=moment - timedelta(days=1),
        valid_to=moment + timedelta(days=1),
    )
    cart = factory.cart(buyer, coupon=coupon)
    factory.cart_item(cart, sku, 1)

    response = signed_in(buyer).get("/checkout")
    assert response.status_code == 200
    assert (
        "適用中のクーポンは適用条件を満たしていません（小計が最低購入金額に達していません）。"
        "カートでクーポンを解除するか、条件を満たしてから注文してください。"
    ) == response.context["coupon_notice"]


# trace: FR-033
def test_order_detail_shows_the_refund_notice_for_a_cancelled_paid_order(factory):
    """SCR-010-V14: キャンセル済で支払日時があるときも返金の案内を表示する."""
    buyer = factory.buyer()
    order = factory.order(
        buyer,
        [(factory.sku(stock_quantity=5), 1)],
        status=constants.OrderStatus.CANCELLED,
        paid_at=factory.at,
    )
    response = signed_in(buyer).get(f"/orders/{order.id}")
    assert response.context["show_refund_notice"] is True
    assert "支払済の注文をキャンセルした場合、返金は当社が5営業日以内に行います。" in (
        response.content.decode()
    )


# trace: FR-002, FR-040
def test_login_returns_the_permission_screen_for_a_forbidden_target(factory):
    """UI-17: 戻り先の画面の権限が無い利用者区分でログインした場合は SCR-901（権限なし）."""
    buyer = factory.buyer(email="forbidden.next@example.test")
    client = Client()
    response = client.post(
        "/login",
        {
            "email": "forbidden.next@example.test",
            "password": TEST_PASSWORD,
            "next": "/manage/orders",
        },
        follow=True,
    )
    assert response.status_code == 403
    assert "この画面・操作を利用する権限がありません" in response.content.decode()
    assert buyer.is_buyer
