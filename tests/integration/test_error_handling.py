# trace: FR-011, FR-021, FR-030, FR-031, FR-033, FR-041, NFR-SC-10, NFR-OM-18
"""Screen error propagation and judgement order (ITC-ERR-001 .. ITC-ERR-003).

Expected results: ERR-01..ERR-08 notification policy (10.1), MSG-03, CMN-13,
CMN-14, CMN-17 and NFR-SC-10.
"""

import pytest

from conftest import SHIPPING, Api, api_login, screen_login
from core import constants
from core.models import Order


# trace: FR-021, FR-030, FR-033, FR-041
@pytest.mark.django_db
def test_itc_err_001_screen_error_propagation(factory):
    """ITC-ERR-001 画面でのエラー通知先と入力値の保持 (MSG-03, CMN-17)."""
    sku = factory.sku(price=1000, stock_quantity=20)
    buyer = factory.buyer(email="err.screen@example.test")
    other = factory.buyer(email="err.other@example.test")
    others_order = factory.order(other, lines=[(sku, 1)])
    screen = screen_login(buyer.email)

    # 対象なしエラー -> SCR-901（404）
    not_found = screen.get(f"/orders/{others_order.id}")
    assert not_found.status_code == 404

    # 権限エラー -> SCR-901（403）
    forbidden = screen.get("/manage/orders")
    assert forbidden.status_code == 403

    # 業務エラー -> 操作した画面にメッセージ
    screen.post("/cart/items", {"sku_id": sku.id, "quantity": 10, "return_to": "/cart"})
    over = screen.post(
        "/cart/items", {"sku_id": sku.id, "quantity": 1, "return_to": "/cart"}, follow=True
    )
    assert over.status_code == 200
    assert "10" in over.content.decode()

    # 入力エラー -> 項目ごとの理由と入力値の保持
    invalid = dict(SHIPPING)
    invalid["postal_code"] = "123456"
    invalid["recipient_name"] = "検証 保持子"
    response = screen.post("/checkout", invalid)
    assert response.status_code == 200
    body = response.content.decode()
    assert "郵便番号" in body and "123456" in body and "検証 保持子" in body
    assert Order.objects.filter(buyer=buyer).count() == 0


# trace: FR-011, NFR-SC-10, NFR-OM-18
@pytest.mark.django_db
def test_itc_err_002_screen_system_error(factory, monkeypatch, logs):
    """ITC-ERR-002 画面のシステムエラーは内部情報を出さずログに記録される (ERR-08)."""

    def boom():
        raise RuntimeError("internal screen detail 0123456789")

    monkeypatch.setattr("core.services.catalog.list_categories", boom)
    client = Api().client
    client.raise_request_exception = False
    response = client.get("/", headers={"X-Request-ID": "ITC-ERR-002-REQ"})

    assert response.status_code == 500
    body = response.content.decode()
    for leak in ("Traceback", "RuntimeError", "internal screen detail", "/srv/app", "SELECT"):
        assert leak not in body

    errors = [record for record in logs.records() if record.get("log") == "LOG-02"]
    assert errors, logs.raw()
    assert errors[0]["request_id"] == "ITC-ERR-002-REQ"
    assert errors[0]["error_type"].endswith("RuntimeError")
    assert errors[0]["error_code"] == "INTERNAL_SERVER_ERROR"
    assert "internal screen detail" not in logs.raw()


# trace: FR-030, FR-031
@pytest.mark.django_db
def test_itc_err_003_judgement_order(factory):
    """ITC-ERR-003 ①認証→②権限→③入力→④存在・所有→⑤状態 の順で通知する (CMN-14)."""
    sku = factory.sku(price=1000, stock_quantity=10)
    buyer = factory.buyer(email="err.order@example.test")
    other = factory.buyer(email="err.order.other@example.test")
    admin = factory.admin(email="err.order.admin@example.test")
    paid = factory.order(buyer, lines=[(sku, 1)], status=constants.OrderStatus.PAID)
    others_order = factory.order(other, lines=[(sku, 1)])

    # ①認証: 未ログイン + 入力不正 + 存在しない注文 -> 認証エラー
    anonymous = Api().post("/api/orders/999999/payment", {"instruction": "WRONG"})
    assert anonymous.status_code == 401

    # ②権限: 管理者 + 入力不正 -> 権限エラー
    admin_client = api_login(admin.email)
    by_admin = admin_client.post(f"/api/orders/{paid.id}/payment", {"instruction": "WRONG"})
    assert by_admin.status_code == 403

    # ③入力: 入力不正 + 他人の注文 -> 入力エラー（対象の存在より先）
    client = api_login(buyer.email)
    bad_input = client.post(f"/api/orders/{others_order.id}/payment", {"instruction": "WRONG"})
    assert bad_input.status_code == 400
    assert bad_input.json()["error"]["code"] == "VALIDATION_ERROR"

    # ④存在・所有: 入力は正しく他人の注文 -> 対象なし
    foreign = client.post(f"/api/orders/{others_order.id}/payment", {"instruction": "approve"})
    assert foreign.status_code == 404

    # ⑤状態: 自分の注文で状態が支払済 -> 状態不正
    wrong_state = client.post(f"/api/orders/{paid.id}/payment", {"instruction": "approve"})
    assert wrong_state.status_code == 409
    assert wrong_state.json()["error"]["code"] == "ORDER_STATE_INVALID"

    # ⑥業務ルール: カートが空の状態で注文確定 -> 業務エラー
    empty_cart = client.post("/api/orders", SHIPPING)
    assert empty_cart.status_code == 409
    assert empty_cart.json()["error"]["code"] == "CART_EMPTY"
