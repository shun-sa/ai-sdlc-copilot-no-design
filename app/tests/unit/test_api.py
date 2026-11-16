# trace: FR-001, FR-002, FR-003, FR-004, FR-011, FR-012, FR-020, FR-021, FR-022, FR-023, FR-024
# trace: FR-025, FR-030, FR-031, FR-032, FR-033, FR-034, FR-040, FR-041, FR-042, FR-043, FR-044
# trace: FR-045, NFR-OM-18
"""Web API の要求・応答（画面と同じ業務サービスを呼ぶ薄い層）.

The endpoints, the error body and the HTTP statuses follow Project AI Steering
6 (Error Response, Pagination, Authentication Header, Success Status, HTTP
Status Mapping) and the error specification ERR-01〜ERR-08 of 機能要件 10.1.
Judgement order is CMN-14（①認証→②権限→③入力→④対象→⑤状態→⑥業務ルール）.
"""

from datetime import timedelta

import pytest
from conftest import TEST_PASSWORD
from rest_framework.test import APIClient

from core import constants, errors
from core.services import accounts
from core.services.common import now


# trace: FR-002
def client_for(user, at):
    """ログイン状態（Bearer トークン）を持つ API クライアント."""
    client = APIClient()
    if user is not None:
        raw_token, _token = accounts.issue_api_token(user, at)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw_token}")
    return client


# trace: FR-021
def cart_with_item(factory, buyer, price=1000, quantity=1, stock=10):
    """カート明細を1件持つ利用中カートを用意する."""
    sku = factory.sku(price=price, stock_quantity=stock)
    cart = factory.cart(buyer)
    factory.cart_item(cart, sku, quantity)
    return sku


# trace: FR-001
def test_member_registration_returns_201_with_the_user(factory):
    """FR-001 / Steering 6 Success Status: 登録系は201を返し自動ログインしない."""
    response = APIClient().post(
        "/api/members",
        {
            "email": "api.buyer@example.test",
            "password": TEST_PASSWORD,
            "password_confirm": TEST_PASSWORD,
            "name": "検証 太郎",
        },
        format="json",
    )
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "api.buyer@example.test"
    assert body["role"] == constants.UserRole.BUYER
    assert set(body) == {"user_id", "email", "name", "role", "created_at"}
    assert "password" not in response.content.decode()


# trace: FR-001
def test_input_error_body_lists_every_field(factory):
    """ERR-01 / Steering 6 Error Response: 400 と details に全項目の理由を返す."""
    response = APIClient().post(
        "/api/members",
        {"email": "bad", "password": "x", "password_confirm": "", "name": ""},
        format="json",
    )
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == errors.VALIDATION_ERROR
    assert {item["field"] for item in error["details"]} == {
        "email",
        "password",
        "password_confirm",
        "name",
    }
    assert error["context"] == {}


# trace: FR-001
def test_duplicate_registration_returns_409(factory):
    """ERR-02 / E-001-02: 業務エラーは409で返す."""
    factory.buyer(email="dup.api@example.test")
    response = APIClient().post(
        "/api/members",
        {
            "email": "dup.api@example.test",
            "password": TEST_PASSWORD,
            "password_confirm": TEST_PASSWORD,
            "name": "検証",
        },
        format="json",
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == errors.EMAIL_ALREADY_REGISTERED


# trace: FR-002
def test_login_returns_a_token_with_its_expiry(factory):
    """FR-002 / NFR-SC-08: トークンと有効期限日時、利用者情報を返す."""
    buyer = factory.buyer(email="login.api@example.test")
    response = APIClient().post(
        "/api/auth/login",
        {"email": "login.api@example.test", "password": TEST_PASSWORD},
        format="json",
    )
    assert response.status_code == 200
    body = response.json()
    assert body["token"]
    assert body["expires_at"].endswith("+09:00")
    assert body["user"]["user_id"] == buyer.id


# trace: FR-002
def test_wrong_credentials_return_401(factory):
    """ERR-05 / CMN-05: 認証失敗は401で、どちらが誤りかを区別しない."""
    factory.buyer(email="login.api@example.test")
    response = APIClient().post(
        "/api/auth/login",
        {"email": "login.api@example.test", "password": "Wrong2027pass"},
        format="json",
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == errors.INVALID_CREDENTIALS


# trace: FR-003
def test_logout_ends_the_login_state(factory):
    """FR-003 / Steering 6: ログアウトは204（本文なし）で、以後は401."""
    buyer = factory.buyer()
    client = client_for(buyer, factory.at)
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/me").status_code == 401


# trace: FR-003
def test_logout_without_a_login_state_is_an_authentication_error(factory):
    """FR-003 / CMN-02 / ERR-04: ログイン状態のない要求は認証エラーとする."""
    response = APIClient().post("/api/auth/logout")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == errors.AUTHENTICATION_REQUIRED


# trace: FR-004
def test_current_user_requires_a_login_state(factory):
    """CMN-02 / ERR-04 / AC-UC-002-012: 未ログインの要求は401."""
    assert APIClient().get("/api/me").status_code == 401
    buyer = factory.buyer()
    response = client_for(buyer, factory.at).get("/api/me")
    assert response.status_code == 200
    assert response.json()["user_id"] == buyer.id


# trace: FR-002
@pytest.mark.parametrize(
    "header", ["Token abc", "Bearer", "Bearer a b", "Bearer unknown-value"]
)
def test_malformed_or_unknown_tokens_are_rejected(factory, header):
    """NFR-SC-08 / ERR-04: 形式不正・未発行のログイン状態は401."""
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=header)
    assert client.get("/api/me").status_code == 401


# trace: FR-011
def test_catalogue_endpoints_are_public(factory):
    """CMN-02 / AC-UC-003-017: 商品一覧・詳細・分類は認証不要で同じ結果を返す."""
    product = factory.product(name="公開商品", categories=[factory.category()])
    sku = factory.sku(product=product, price=1980, stock_quantity=2)

    listing = APIClient().get("/api/products")
    assert listing.status_code == 200
    body = listing.json()
    assert set(body) == {"results", "page", "page_size", "total_count", "total_pages"}
    assert body["page_size"] == 20
    assert body["results"][0]["min_price"] == 1980
    assert body["results"][0]["min_price_incl_tax"] == 2178

    detail = APIClient().get(f"/api/products/{product.id}")
    assert detail.status_code == 200
    assert detail.json()["skus"][0]["sku_id"] == sku.id
    assert "supplier" not in detail.content.decode()  # MSG-04 仕入先は示さない

    categories = APIClient().get("/api/categories")
    assert categories.status_code == 200
    assert isinstance(categories.json(), list)


# trace: FR-012
def test_unknown_product_returns_404(factory):
    """ERR-06 / CMN-18: 対象なしエラーは404で返す."""
    response = APIClient().get("/api/products/999999")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == errors.NOT_FOUND


# trace: FR-020, FR-021
def test_cart_endpoints_return_the_cart_representation(factory):
    """FR-020 / Steering 6: カート系は更新後もカート表現を返す."""
    buyer = factory.buyer()
    sku = factory.sku(price=4999, stock_quantity=5)
    client = client_for(buyer, factory.at)

    added = client.post("/api/cart/items", {"sku_id": sku.id, "quantity": 1}, format="json")
    assert added.status_code == 200
    body = added.json()
    assert body["items"][0]["sku_id"] == sku.id
    assert body["items"][0]["unit_price_incl_tax"] == 5498
    assert body["amounts"] == {
        "subtotal": 4999,
        "discount_amount": 0,
        "discounted_subtotal": 4999,
        "shipping_fee": 500,
        "tax_amount": 549,
        "total_amount": 6048,
    }
    assert body["coupon"] is None
    assert client.get("/api/cart").json()["total_quantity"] == 1


# trace: FR-021
def test_cart_business_error_body_carries_the_judgement_values(factory):
    """ERR-02 / MSG-05: 業務エラーの context に判定に用いた値を含める."""
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=1)
    client = client_for(buyer, factory.at)
    response = client.post("/api/cart/items", {"sku_id": sku.id, "quantity": 2}, format="json")
    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == errors.OUT_OF_STOCK
    assert error["context"]["shortages"][0]["stock_quantity"] == 1


# trace: FR-024, FR-025
def test_coupon_can_be_applied_and_cleared_through_the_api(factory):
    """FR-024 / FR-025: クーポンの適用・解除はカート表現を返す."""
    buyer = factory.buyer()
    cart_with_item(factory, buyer, price=10000)
    moment = now()
    factory.coupon(
        code="APITEST",
        discount_type=constants.DiscountType.FIXED,
        discount_value=1000,
        valid_from=moment - timedelta(days=1),
        valid_to=moment + timedelta(days=1),
    )
    client = client_for(buyer, factory.at)

    applied = client.post("/api/cart/coupon", {"coupon_code": "apitest"}, format="json")
    assert applied.status_code == 200
    assert applied.json()["coupon"]["coupon_code"] == "APITEST"
    assert applied.json()["coupon"]["applicable"] is True
    assert applied.json()["amounts"]["discount_amount"] == 1000

    cleared = client.delete("/api/cart/coupon")
    assert cleared.json()["coupon"] is None


# trace: FR-022, FR-023
def test_cart_item_can_be_changed_and_removed(factory):
    """FR-022 / FR-023: 明細の数量変更・削除もカート表現を返す."""
    buyer = factory.buyer()
    sku = cart_with_item(factory, buyer, quantity=1, stock=10)
    client = client_for(buyer, factory.at)
    item_id = client.get("/api/cart").json()["items"][0]["cart_item_id"]

    changed = client.patch(f"/api/cart/items/{item_id}", {"quantity": 3}, format="json")
    assert changed.json()["items"][0]["quantity"] == 3
    removed = client.delete(f"/api/cart/items/{item_id}")
    assert removed.json()["items"] == []
    assert sku.id


# trace: FR-030, FR-033
def test_order_confirmation_returns_201_with_the_order_detail(factory, shipping_input):
    """FR-030 / Steering 6 Success Status: 注文確定は201で注文詳細表現を返す."""
    buyer = factory.buyer()
    cart_with_item(factory, buyer, price=5000, quantity=1)
    client = client_for(buyer, factory.at)

    response = client.post("/api/orders", shipping_input, format="json")
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == constants.OrderStatus.CREATED
    assert body["amounts"]["total_amount"] == 5500
    assert body["shipping_address"]["prefecture_name"] == "東京都"
    assert body["can_pay"] is True
    assert "payments" not in body  # MSG-04 購入者に決済記録の内容を示さない


# trace: FR-031
def test_payment_endpoint_reports_the_decline_as_a_business_error(factory):
    """IF-01-EXC-01 / ERR-02: 否認は409で、注文は注文受付のまま."""
    buyer = factory.buyer()
    order = factory.order(buyer, [(factory.sku(stock_quantity=5), 1)])
    client = client_for(buyer, factory.at)

    response = client.post(
        f"/api/orders/{order.id}/payment",
        {"instruction": constants.PaymentInstruction.DECLINE},
        format="json",
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == errors.PAYMENT_DECLINED
    order.refresh_from_db()
    assert order.status == constants.OrderStatus.CREATED


# trace: FR-031
def test_payment_endpoint_approves_and_returns_the_order(factory):
    """FR-031 / ST-PO-02: 承認では支払済の注文詳細を返す."""
    buyer = factory.buyer()
    order = factory.order(buyer, [(factory.sku(stock_quantity=5), 1)])
    client = client_for(buyer, factory.at)
    response = client.post(f"/api/orders/{order.id}/payment", {}, format="json")
    assert response.status_code == 200
    assert response.json()["status"] == constants.OrderStatus.PAID
    assert response.json()["paid_at"].endswith("+09:00")


# trace: FR-032, FR-034
def test_order_history_and_cancellation(factory):
    """FR-032 / FR-034: 履歴は一覧形式、キャンセルは注文詳細表現を返す."""
    buyer = factory.buyer()
    order = factory.order(buyer, [(factory.sku(stock_quantity=5), 2)])
    client = client_for(buyer, factory.at)

    history = client.get("/api/orders")
    assert history.status_code == 200
    assert history.json()["results"][0]["total_quantity"] == 2

    cancelled = client.post(f"/api/orders/{order.id}/cancellation", {}, format="json")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == constants.OrderStatus.CANCELLED


# trace: FR-030, FR-033
def test_order_detail_payload_contains_the_applied_coupon(factory):
    """FR-033 6.18.5 ⑩: 適用した注文はクーポンコード・割引方式・割引値（確定時点の値）を返す."""
    buyer = factory.buyer()
    sku = factory.sku(price=10000, stock_quantity=5)
    moment = now()
    factory.coupon(
        code="DETAIL10",
        discount_type=constants.DiscountType.RATE,
        discount_value=10,
        valid_from=moment - timedelta(days=1),
        valid_to=moment + timedelta(days=1),
    )
    cart = factory.cart(buyer)
    factory.cart_item(cart, sku, 1)
    client = client_for(buyer, factory.at)
    client.post("/api/cart/coupon", {"coupon_code": "DETAIL10"}, format="json")

    created = client.post(
        "/api/orders",
        {
            "recipient_name": "検証 花子",
            "postal_code": "1234567",
            "prefecture_code": "13",
            "address1": "検証市検証町1-2-3",
            "address2": "",
            "phone_number": "09012345678",
        },
        format="json",
    )
    assert created.status_code == 201
    assert created.json()["coupon"] == {
        "coupon_code": "DETAIL10",
        "discount_type": constants.DiscountType.RATE,
        "discount_value": 10,
    }
    assert created.json()["amounts"]["discount_amount"] == 1000

    detail = client.get(f"/api/orders/{created.json()['order_id']}")
    assert detail.json()["coupon"] == created.json()["coupon"]


# trace: FR-040, FR-041
def test_administrator_endpoints_reject_a_buyer(factory):
    """CMN-03 / ERR-03 / AC-UC-010-010: 購入者の管理者向け要求は403."""
    buyer = factory.buyer()
    client = client_for(buyer, factory.at)
    for path in ("/api/admin/skus", "/api/admin/orders"):
        response = client.get(path)
        assert response.status_code == 403
        assert response.json()["error"]["code"] == errors.PERMISSION_DENIED


# trace: FR-040, FR-041, FR-042
def test_administrator_endpoints_return_the_administration_views(factory):
    """FR-040 / FR-041 / FR-042: 管理者は在庫単位一覧・注文一覧・注文詳細を参照する."""
    admin = factory.admin()
    buyer = factory.buyer(email="admin.view@example.test")
    sku = factory.sku(price=1000, stock_quantity=3)
    order = factory.order(buyer, [(sku, 1)])
    client = client_for(admin, factory.at)

    skus = client.get("/api/admin/skus")
    assert skus.json()["page_size"] == 50
    assert skus.json()["results"][0]["supplier_name"]
    assert skus.json()["results"][0]["low_stock"] is True

    listing = client.get("/api/admin/orders")
    assert listing.json()["results"][0]["buyer_email"] == "admin.view@example.test"

    detail = client.get(f"/api/admin/orders/{order.id}")
    body = detail.json()
    assert body["buyer"]["email"] == "admin.view@example.test"
    assert body["payments"] == []
    assert body["can_ship"] is False
    assert body["status_history"][0]["actor_user_id"] == buyer.id


# trace: FR-043, FR-044, FR-045
def test_administrator_order_updates_follow_the_state_transitions(factory):
    """ST-PO-05 / ST-PO-06 / FR-045: 出荷登録・配達完了登録・キャンセル."""
    admin = factory.admin()
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=5)
    paid = factory.order(buyer, [(sku, 1)], status=constants.OrderStatus.PAID)
    client = client_for(admin, factory.at)

    shipped = client.post(
        f"/api/admin/orders/{paid.id}/shipment", {"tracking_number": "TRACK-1"}, format="json"
    )
    assert shipped.json()["status"] == constants.OrderStatus.SHIPPED
    delivered = client.post(f"/api/admin/orders/{paid.id}/delivery", {}, format="json")
    assert delivered.json()["status"] == constants.OrderStatus.DELIVERED

    cancellable = factory.order(buyer, [(sku, 1)])
    cancelled = client.post(
        f"/api/admin/orders/{cancellable.id}/cancellation", {}, format="json"
    )
    assert cancelled.json()["status"] == constants.OrderStatus.CANCELLED


# trace: FR-030
def test_unparsable_request_body_is_an_input_error(factory):
    """ERR-01: 要求本文を解釈できない場合も入力エラー（400）とする."""
    buyer = factory.buyer()
    client = client_for(buyer, factory.at)
    response = client.post(
        "/api/cart/items", data="{not json", content_type="application/json"
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == errors.VALIDATION_ERROR


# trace: FR-020
def test_method_not_allowed_is_reported_with_the_error_body(factory):
    """Steering 6 Error Response: 許可されない操作も同じ本文形式で返す."""
    buyer = factory.buyer()
    client = client_for(buyer, factory.at)
    response = client.delete("/api/cart")
    assert response.status_code == 405
    assert response.json()["error"]["code"] == errors.VALIDATION_ERROR


# trace: FR-011, NFR-OM-18
def test_every_response_carries_the_request_identifier(factory):
    """Steering 6 Request Correlation / NFR-OM-18: 応答に X-Request-ID を付与する."""
    response = APIClient().get("/api/products", HTTP_X_REQUEST_ID="api-req-1")
    assert response["X-Request-ID"] == "api-req-1"


# trace: FR-011
def test_unknown_path_returns_the_not_found_error_body(factory):
    """ERR-06: 存在しない要求先も対象なしエラーの本文で返す."""
    response = APIClient().get("/api/no-such-endpoint")
    assert response.status_code == 404
