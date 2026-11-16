# trace: FR-020, FR-021, FR-022, FR-023, FR-024, FR-025, FR-030, FR-031, FR-032, FR-033, FR-034
# trace: FR-040, FR-041, FR-042, FR-043, FR-044, FR-045, FR-001, FR-002, FR-003, FR-011, FR-012
# trace: NFR-SC-05, NFR-SC-09, NFR-SC-19, NFR-SC-24
"""画面のXSS・CSRF対策とログイン状態・個人情報の出力範囲.

NFR-SC-05（必須, 目標値「全画面の全出力値でスクリプトの実行 0件」「他のサイトから
送信させた更新要求によるデータ変更 0件」）は、①画面に出力する全ての値について
値に含まれるスクリプトが実行されないこと、②ログイン状態で行う画面からの全ての
更新操作について他のサイトから送信させた意図しない更新要求を受け付けないこと、
を求める（VUL-05, VUL-06）。確認方法も「氏名・商品名・配送先にスクリプトを含む値を
登録して全画面で表示し、スクリプトが実行されないことを確認する。他のサイトから
送信させた更新要求が拒否されることを確認する」と定められているため、ここでは
その手順どおりに判定する。

あわせて、画面のログイン状態を示す情報がスクリプトから参照できないこと・無操作
30分で無効になること（NFR-SC-19, NFR-SC-09, CMN-10）と、購入者へ返す注文詳細の
範囲（FR-033 6.18.5/6.18.6, NFR-SC-24, MSG-04）を確認する。
"""

import re

import pytest
from conftest import TEST_PASSWORD
from django.test import Client
from rest_framework.test import APIClient

from core import constants
from core.models import CartItem, Order
from core.services import accounts

# 氏名・商品名・配送先に登録する攻撃値（NFR-SC-05 の確認方法, VDC-06）。
SCRIPT_VALUE = '"><script>alert(1)</script>'
ATTRIBUTE_VALUE = 'S" onmouseover="alert(2)'


# trace: FR-011, NFR-SC-05
def hostile_data(factory):
    """氏名・商品名・規格名・配送先にスクリプトを含む値を持つ一式を作る."""
    buyer = factory.buyer(email="xss.buyer@example.test", name=f"検証{SCRIPT_VALUE}")
    product = factory.product(name=f"検証商品{SCRIPT_VALUE}")
    sku = factory.sku(product=product, variant_name=ATTRIBUTE_VALUE, price=1000, stock_quantity=9)
    cart = factory.cart(buyer)
    item = factory.cart_item(cart, sku, 2)
    order = factory.order(buyer, [(sku, 1)])
    address = order.shipping_address
    address.recipient_name = f"受取{SCRIPT_VALUE}"
    address.address1 = f"検証市{ATTRIBUTE_VALUE}"
    address.save(update_fields=["recipient_name", "address1"])
    return buyer, sku, item, order


# trace: NFR-SC-05
def assert_no_executable_script(response, where):
    """出力値に含まれるスクリプトが実行されない形で出力されていること.

    - 攻撃値がそのままタグ・イベントハンドラ属性として出力されていないこと
    - 画面内のスクリプト本体に利用者由来の値が埋め込まれていないこと
      （SEC-IMP-001 で修正した「JavaScript の文字列リテラルへの埋込み」の再発防止）
    - 値自体はエスケープされた形で出力されていること（表示が消えていないこと）
    """
    body = response.content.decode()
    assert "<script>alert(1)" not in body, where
    assert 'onmouseover="alert(2)' not in body, where
    assert "</script>alert" not in body, where
    assert not re.search(
        r"""\son(?:submit|click|mouseover|error|load)\s*=\s*["']""", body
    ), where
    for block in re.findall(r"<script[^>]*>(.*?)</script>", body, re.S):
        assert "alert(1)" not in block, where
        assert "alert(2)" not in block, where
        assert "検証商品" not in block, where
        assert "受取" not in block, where
    assert "&lt;script&gt;" in body, where


# trace: FR-011, FR-012, FR-020, FR-030, FR-033, NFR-SC-05
def test_buyer_screens_escape_values_that_contain_a_script(factory):
    """NFR-SC-05: 商品名・規格名・氏名・配送先を表示する画面でスクリプトが実行されない."""
    buyer, sku, _item, order = hostile_data(factory)
    client = Client()
    client.force_login(buyer)

    for path in (
        "/",
        f"/products/{sku.product_id}",
        "/cart",
        "/checkout",
        "/orders",
        f"/orders/{order.id}",
        f"/orders/{order.id}/complete",
        f"/orders/{order.id}/payment",
    ):
        response = client.get(path)
        assert response.status_code == 200, path
        assert_no_executable_script(response, path)


# trace: FR-001, FR-002, FR-012, NFR-SC-05
def test_screens_without_a_login_escape_values_that_contain_a_script(factory):
    """NFR-SC-05: 会員登録・ログイン・エラー画面でもスクリプトが実行されない.

    SCR-003・SCR-004 は入力エラー時に入力値（メールアドレス・氏名・戻り先）を
    保持して再表示し（CMN-17）、SCR-901 は共通表示（UI-05）でログイン中の氏名を
    表示するため、いずれも利用者由来の値が出力される画面である。
    """
    registration = Client().post(
        "/register",
        {
            "email": f"bad{SCRIPT_VALUE}",
            "password": "x",
            "password_confirm": "",
            "name": f"検証{SCRIPT_VALUE}",
        },
    )
    assert registration.status_code == 200
    assert_no_executable_script(registration, "SCR-003")

    login = Client().post(
        "/login",
        {"email": f"bad{SCRIPT_VALUE}", "password": "", "next": f"/cart{SCRIPT_VALUE}"},
    )
    assert login.status_code == 200
    assert_no_executable_script(login, "SCR-004")

    buyer = factory.buyer(email="error.screen@example.test", name=f"検証{SCRIPT_VALUE}")
    signed_in = Client()
    signed_in.force_login(buyer)
    not_found = signed_in.get("/products/999999")
    assert not_found.status_code == 404
    assert_no_executable_script(not_found, "SCR-901")


# trace: FR-040, FR-041, FR-042, NFR-SC-05
def test_administrator_screens_escape_values_that_contain_a_script(factory):
    """NFR-SC-05: 購入者が入力した値を表示する管理者画面でもスクリプトが実行されない."""
    _buyer, _sku, _item, order = hostile_data(factory)
    admin = factory.admin()
    client = Client()
    client.force_login(admin)

    for path in ("/manage/skus", "/manage/orders", f"/manage/orders/{order.id}"):
        response = client.get(path)
        assert response.status_code == 200, path
        assert_no_executable_script(response, path)


# trace: FR-023, NFR-SC-05
def test_the_confirmation_text_is_carried_by_an_escaped_attribute(factory):
    """NFR-SC-05 / MSG-01: 確認文に利用者由来の値を含めても属性として安全に出力する.

    確定前の確認（MSG-01）の文には商品名・規格名が含まれるため、値が属性から
    抜け出さない形（引用符・不等号がエスケープされた形）で出力されること、
    インラインのイベントハンドラ属性を使っていないことを確認する。
    """
    buyer, _sku, item, _order = hostile_data(factory)
    client = Client()
    client.force_login(buyer)
    body = client.get("/cart").content.decode()

    confirmations = re.findall(r'data-confirm="([^"]*)"', body)
    assert confirmations, "削除操作の確認文が出力されていない"
    assert any("をカートから削除します。よろしいですか？" in text for text in confirmations)
    for text in confirmations:
        assert "<" not in text and ">" not in text
    # 属性として解釈されるイベントハンドラが無いこと（エスケープ済みの表示文字列は対象外）
    assert not re.search(r"""\son(?:submit|click|mouseover|error|load)\s*=\s*["']""", body)
    assert CartItem.objects.filter(id=item.id).exists()


# trace: FR-001, FR-002, NFR-SC-05
def test_screens_open_to_visitors_reject_an_update_without_a_csrf_token(factory):
    """NFR-SC-05 / VUL-06: 他サイトから送信させた更新要求を受け付けない（未ログイン）."""
    client = Client(enforce_csrf_checks=True)
    registration = client.post(
        "/register",
        {
            "email": "csrf.visitor@example.test",
            "password": TEST_PASSWORD,
            "password_confirm": TEST_PASSWORD,
            "name": "検証 太郎",
        },
    )
    assert registration.status_code == 403
    login = client.post("/login", {"email": "a@example.test", "password": TEST_PASSWORD})
    assert login.status_code == 403
    from core.models import User

    assert User.objects.filter(email="csrf.visitor@example.test").count() == 0


# trace: FR-021, FR-022, FR-023, FR-024, FR-025, FR-030, FR-031, FR-034, NFR-SC-05
def test_buyer_updates_without_a_csrf_token_are_rejected_and_change_nothing(
    factory, shipping_input
):
    """NFR-SC-05 目標値: 他サイトから送信させた更新要求によるデータ変更 0件（購入者）."""
    buyer = factory.buyer()
    sku = factory.sku(price=1000, stock_quantity=9)
    cart = factory.cart(buyer)
    item = factory.cart_item(cart, sku, 2)
    order = factory.order(buyer, [(sku, 1)])
    orders_before = Order.objects.count()

    client = Client(enforce_csrf_checks=True)
    client.force_login(buyer)
    requests = [
        ("/cart/items", {"sku_id": sku.id, "quantity": 1}),
        (f"/cart/items/{item.id}/quantity", {"quantity": 5}),
        (f"/cart/items/{item.id}/delete", {}),
        ("/cart/coupon", {"coupon_code": "ANYCODE"}),
        ("/cart/coupon/clear", {}),
        ("/checkout", shipping_input),
        (f"/orders/{order.id}/payment", {"instruction": constants.PaymentInstruction.APPROVE}),
        (f"/orders/{order.id}/cancel", {}),
        ("/logout", {}),
    ]
    for path, data in requests:
        response = client.post(path, data)
        assert response.status_code == 403, path

    item.refresh_from_db()
    order.refresh_from_db()
    sku.refresh_from_db()
    assert item.quantity == 2
    assert order.status == constants.OrderStatus.CREATED
    assert sku.stock_quantity == 9
    assert Order.objects.count() == orders_before


# trace: FR-043, FR-044, FR-045, NFR-SC-05
def test_administrator_updates_without_a_csrf_token_are_rejected_and_change_nothing(factory):
    """NFR-SC-05 目標値: 他サイトから送信させた更新要求によるデータ変更 0件（管理者）."""
    admin = factory.admin()
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=4)
    order = factory.order(buyer, [(sku, 1)], status=constants.OrderStatus.PAID)

    client = Client(enforce_csrf_checks=True)
    client.force_login(admin)
    for path, data in (
        (f"/manage/orders/{order.id}/shipment", {"tracking_number": "TRACK-1"}),
        (f"/manage/orders/{order.id}/delivery", {}),
        (f"/manage/orders/{order.id}/cancellation", {}),
    ):
        assert client.post(path, data).status_code == 403, path

    order.refresh_from_db()
    sku.refresh_from_db()
    assert order.status == constants.OrderStatus.PAID
    assert sku.stock_quantity == 4


# trace: FR-022, NFR-SC-05
def test_an_update_from_the_own_screen_with_a_valid_token_is_accepted(factory):
    """NFR-SC-05: 本システムの画面から送信した更新要求は受け付ける（対策の正常系）.

    拒否だけを確認すると「全ての更新が失敗する」実装でも通ってしまうため、
    画面が発行した要求が成立することを併せて確認する。
    """
    buyer = factory.buyer()
    sku = factory.sku(price=1000, stock_quantity=9)
    cart = factory.cart(buyer)
    item = factory.cart_item(cart, sku, 2)

    client = Client(enforce_csrf_checks=True)
    client.force_login(buyer)
    body = client.get("/cart").content.decode()
    token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', body).group(1)

    response = client.post(
        f"/cart/items/{item.id}/quantity", {"quantity": 5, "csrfmiddlewaretoken": token}
    )
    assert response.status_code == 302
    item.refresh_from_db()
    assert item.quantity == 5


# trace: FR-021, FR-030, NFR-SC-05
def test_every_updating_form_carries_a_token(factory, shipping_input):
    """NFR-SC-05: 画面からの全ての更新操作に、本システムが発行した値を伴わせる."""
    buyer = factory.buyer()
    sku = factory.sku(price=1000, stock_quantity=9)
    cart = factory.cart(buyer)
    factory.cart_item(cart, sku, 2)
    client = Client()
    client.force_login(buyer)

    for path in ("/cart", "/checkout", f"/products/{sku.product_id}"):
        body = client.get(path).content.decode()
        forms = re.findall(r"<form[^>]*method=\"post\"[^>]*>(.*?)</form>", body, re.S | re.I)
        assert forms, path
        for form in forms:
            assert 'name="csrfmiddlewaretoken"' in form, path


# trace: FR-021, FR-034, NFR-SC-05
def test_updating_operations_are_not_executed_by_a_read_request(factory):
    """VUL-06: 更新操作は参照用の要求では実行できない."""
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=5)
    order = factory.order(buyer, [(sku, 1)])
    client = Client()
    client.force_login(buyer)

    for path in ("/cart/items", "/cart/coupon", f"/orders/{order.id}/cancel", "/logout"):
        assert client.get(path).status_code == 405, path
    order.refresh_from_db()
    sku.refresh_from_db()
    assert order.status == constants.OrderStatus.CREATED
    assert sku.stock_quantity == 5


# trace: FR-002, NFR-SC-09, NFR-SC-19
def test_the_screen_login_state_cookie_is_protected(factory):
    """NFR-SC-19 / NFR-SC-09 / CMN-10: スクリプトから参照できず、無操作30分で無効になる."""
    factory.buyer(email="cookie.buyer@example.test")
    client = Client()
    response = client.post(
        "/login", {"email": "cookie.buyer@example.test", "password": TEST_PASSWORD}
    )
    assert response.status_code == 302

    cookie = client.cookies["sessionid"]
    assert cookie["httponly"]  # NFR-SC-19 画面上のスクリプトから参照できない
    assert cookie["samesite"] == "Lax"  # NFR-SC-05 他サイトからの送信を抑止する
    assert int(cookie["max-age"]) == 30 * 60  # NFR-SC-09 無操作30分


# trace: FR-002, NFR-SC-19
def test_the_pre_login_login_state_value_is_regenerated_and_invalidated(factory):
    """NFR-SC-19: セッションの固定化を防止する（ログイン前の値を無効にする）.

    確認方法（NFR-SC-19）の「ログイン前に用いていた値での要求が、ログイン後も
    未ログインとして扱われること」を、ログイン前のログイン状態を実際に1件作って
    から判定する。画面1要求で完結し外部依存が無いため、単体スコープで確認する。
    """
    from django.conf import settings

    factory.buyer(email="fixation.buyer@example.test")
    client = Client()
    pre_login = client.session
    pre_login["probe"] = "pre-login"
    pre_login.save()
    before_value = pre_login.session_key
    assert before_value
    client.cookies[settings.SESSION_COOKIE_NAME] = before_value

    response = client.post(
        "/login", {"email": "fixation.buyer@example.test", "password": TEST_PASSWORD}
    )
    assert response.status_code == 302
    after_value = client.cookies[settings.SESSION_COOKIE_NAME].value
    assert after_value
    assert after_value != before_value

    # ログイン前に用いていた値での要求は未ログインとして扱われる
    reused = Client()
    reused.cookies[settings.SESSION_COOKIE_NAME] = before_value
    reuse_response = reused.get("/cart")
    assert reuse_response.status_code == 302
    assert reuse_response["Location"].startswith("/login")


# trace: FR-002, NFR-SC-09
def test_the_idle_period_is_measured_from_the_last_request(factory):
    """CMN-10 / NFR-SC-09: 「最後に要求を受け付けた時刻」から無操作30分で切断する."""
    from django.conf import settings

    assert settings.SESSION_COOKIE_AGE == 30 * 60
    assert settings.SESSION_SAVE_EVERY_REQUEST is True


# trace: FR-033, NFR-SC-24
def test_the_buyer_order_detail_returns_only_the_specified_content(factory):
    """FR-033 6.18.5 ①〜⑫ / 6.18.6 / NFR-SC-24: 決済記録・実行者の利用者IDを含めない.

    配送先の受取人氏名は本人の注文の内容として ⑨ で返す項目なので、ここでは
    「利用者（アカウント）のメールアドレス・氏名」が混入しないことを確認する。
    """
    buyer = factory.buyer(email="payload.buyer@example.test", name="購入者アカウント氏名")
    order = factory.order(buyer, [(factory.sku(price=1000, stock_quantity=5), 1)])
    client = APIClient()
    raw_token, _token = accounts.issue_api_token(buyer, factory.at)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw_token}")

    response = client.get(f"/api/orders/{order.id}")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "order_id",
        "order_number",
        "status",
        "ordered_at",
        "paid_at",
        "shipped_at",
        "delivered_at",
        "cancelled_at",
        "tracking_number",
        "items",
        "coupon",
        "amounts",
        "shipping_address",
        "status_history",
        "can_pay",
        "can_cancel",
    }
    assert set(body["status_history"][0]) == {
        "from_status",
        "to_status",
        "changed_at",
        "actor_role",
    }
    text = response.content.decode()
    assert "payload.buyer@example.test" not in text
    assert "購入者アカウント氏名" not in text


# trace: FR-032, NFR-SC-24
def test_the_buyer_order_list_returns_only_the_specified_content(factory):
    """FR-032 / NFR-SC-24: 注文履歴一覧にも購入者の個人情報を含めない."""
    buyer = factory.buyer(email="list.buyer@example.test", name="検証 次郎")
    factory.order(buyer, [(factory.sku(stock_quantity=5), 1)])
    client = APIClient()
    raw_token, _token = accounts.issue_api_token(buyer, factory.at)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw_token}")

    body = client.get("/api/orders").json()
    assert set(body["results"][0]) == {
        "order_id",
        "order_number",
        "ordered_at",
        "status",
        "total_amount",
        "total_quantity",
    }
    text = client.get("/api/orders").content.decode()
    assert "list.buyer@example.test" not in text
    assert "検証 次郎" not in text


# trace: FR-033, FR-042, NFR-SC-24
def test_the_payment_record_is_shown_to_the_administrator_only(factory):
    """MSG-04 ⑤ / NFR-SC-24: 購入者に決済記録の内容を示さない（管理者には示す）."""
    buyer = factory.buyer()
    order = factory.order(buyer, [(factory.sku(stock_quantity=5), 1)])
    from core.services import orders as order_services

    order_services.pay_order(buyer, order_id=order.id, at=factory.at)
    reference = order.payments.get().transaction_reference
    assert reference.startswith("MOCK-")

    buyer_client = Client()
    buyer_client.force_login(buyer)
    buyer_body = buyer_client.get(f"/orders/{order.id}").content.decode()
    assert reference not in buyer_body
    assert "決済記録" not in buyer_body

    admin_client = Client()
    admin_client.force_login(factory.admin())
    admin_body = admin_client.get(f"/manage/orders/{order.id}").content.decode()
    assert reference in admin_body


# trace: FR-031, NFR-SC-24
def test_the_payment_request_carries_no_personal_data(factory, monkeypatch):
    """NFR-SC-24: 決済サービスへの要求は注文番号・決済金額・通貨・模擬決済指示に限る."""
    from dataclasses import asdict

    from core.services import orders as order_services
    from core.services import payment_gateway

    buyer = factory.buyer(email="pay.buyer@example.test", name="検証 三郎")
    order = factory.order(buyer, [(factory.sku(stock_quantity=5), 1)])
    captured = {}

    def capture(request):
        captured["fields"] = asdict(request)
        return payment_gateway.PaymentResponse(
            result=constants.PaymentResult.APPROVED,
            transaction_reference="MOCK-ABCDEFGHIJ123456",
            decline_reason=None,
            processed_at=factory.at,
        )

    monkeypatch.setattr(payment_gateway, "request_payment", capture)
    order_services.pay_order(buyer, order_id=order.id, at=factory.at)

    assert set(captured["fields"]) == {"order_number", "amount", "currency", "instruction"}
    assert "pay.buyer@example.test" not in str(captured["fields"])
    assert "検証 三郎" not in str(captured["fields"])


# trace: FR-011, NFR-SC-05
@pytest.mark.parametrize("path", ["/", "/cart", "/orders"])
def test_the_screens_do_not_build_script_from_request_values(factory, path):
    """NFR-SC-05: 要求で受け取った値を画面のスクリプトへ埋め込まない."""
    buyer = factory.buyer()
    client = Client()
    client.force_login(buyer)
    response = client.get(path, {"keyword": SCRIPT_VALUE, "page": "1"})
    body = response.content.decode()
    assert "<script>alert(1)" not in body
    for block in re.findall(r"<script[^>]*>(.*?)</script>", body, re.S):
        assert "alert(1)" not in block
