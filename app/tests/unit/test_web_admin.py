# trace: FR-040, FR-041, FR-042, FR-043, FR-044, FR-045, SCR-101
# trace: SCR-102, SCR-103, SCR-901, NFR-SC-03, AC-UC-010-010
# trace: AC-UC-011-009, AC-UC-011-011, AC-UC-012-003
"""Administrator screens SCR-101 在庫単位一覧（管理）, SCR-102
注文一覧（管理）, SCR-103 注文詳細（管理）.
"""

from __future__ import annotations

import pytest

from core import formguard
from orders.models import Order, OrderStatus

FORBIDDEN_TITLE = "この画面・操作を利用する権限がありません"


# trace: SCR-101
@pytest.fixture(autouse=True)
def _fixed_time(frozen):
    return frozen


# trace: SCR-101, SCR-102, SCR-103
def _text(response) -> str:
    return response.content.decode()


# trace: FR-040, SCR-101, AC-UC-010-010
@pytest.mark.django_db
class TestSkuListScreen:
    def test_list_shows_publication_low_stock_and_tax_excluded_price(
        self, web_login, admin_user, catalog
    ):
        catalog.sku(
            catalog.product("非公開ノート", published=False), price=1200, stock=3, code="N-1"
        )
        text = _text(web_login(admin_user).get("/admin/skus"))
        assert "<title>在庫単位一覧（管理）｜MiniCommerce</title>" in text
        assert "非公開" in text and "N-1" in text and "1,200円" in text
        assert "（税込）" not in text

    def test_no_results(self, web_login, admin_user, catalog):
        assert "該当する在庫単位はありません。" in _text(
            web_login(admin_user).get("/admin/skus", {"sku": "ZZZ"})
        )

    def test_input_errors(self, web_login, admin_user, catalog):
        client = web_login(admin_user)
        summary = _text(client.get("/admin/skus", {"supplier_id": "x", "page": "0"}))
        assert "検索条件に誤りがあります。" in summary and "仕入先：" in summary
        field = _text(client.get("/admin/skus", {"sku": "A" * 33}))
        assert "SKUは32文字以内で入力してください。" in field

    def test_pagination(self, web_login, admin_user, catalog):
        product = catalog.product()
        for number in range(55):
            catalog.sku(product, code=f"S-{number:03d}")
        text = _text(web_login(admin_user).get("/admin/skus", {"low_stock_only": "false"}))
        assert "全55件（1〜50件目を表示）" in text and "page=2" in text

    def test_buyer_and_visitor(self, client, web_login, buyer):
        response = web_login(buyer).get("/admin/skus")
        assert response.status_code == 403 and FORBIDDEN_TITLE in _text(response)
        assert client.get("/admin/skus").url == "/login?next=%2Fadmin%2Fskus"


# trace: FR-041, FR-042, SCR-102, SCR-103, AC-UC-011-009
@pytest.mark.django_db
class TestOrderListAndDetailScreens:
    @pytest.fixture
    def order(self, buyer, catalog, place_order):
        return place_order(buyer, [(catalog.sku(price=1000, stock=5), 1)])

    def test_list_and_back_link_keep_the_search(self, web_login, admin_user, buyer, order):
        client = web_login(admin_user)
        text = _text(client.get("/admin/orders", {"buyer_email": "buyer1", "status": ["created"]}))
        assert order["order_number"] in text and buyer.email in text and "注文受付" in text
        detail = _text(client.get(f"/admin/orders/{order['order_id']}"))
        assert "buyer_email=buyer1" in detail
        assert "決済記録はありません。" in detail
        assert buyer.name in detail

    def test_no_results_and_errors(self, web_login, admin_user):
        client = web_login(admin_user)
        assert "該当する注文はありません。" in _text(client.get("/admin/orders"))
        text = _text(
            client.get(
                "/admin/orders", {"ordered_from": "2027-13-01", "order_number": "x", "page": "x"}
            )
        )
        assert "日付を正しく入力してください。" in text
        assert "注文番号は「PO-」と数字8桁で入力してください。" in text
        assert "検索条件に誤りがあります。" in text
        reversed_range = _text(
            client.get("/admin/orders", {"ordered_from": "2027-04-10", "ordered_to": "2027-04-09"})
        )
        assert "注文日（開始）には注文日（終了）以前の日付を指定してください。" in reversed_range

    def test_pagination_keeps_statuses(self, web_login, admin_user, buyer, catalog, place_order):
        sku = catalog.sku(stock=100)
        for _ in range(21):
            place_order(buyer, [(sku, 1)])
        text = _text(web_login(admin_user).get("/admin/orders", {"status": ["created", "paid"]}))
        assert "status=created" in text and "status=paid" in text and "page=2" in text

    def test_missing_order_is_not_found(self, web_login, admin_user):
        assert web_login(admin_user).get("/admin/orders/999999").status_code == 404

    def test_buyer_is_forbidden(self, web_login, buyer, order):
        client = web_login(buyer)
        assert client.get("/admin/orders").status_code == 403
        assert client.get(f"/admin/orders/{order['order_id']}").status_code == 403


# trace: FR-043, FR-044, FR-045, SCR-103, AC-UC-011-011, AC-UC-012-003
@pytest.mark.django_db
class TestAdminOperationScreens:
    @pytest.fixture
    def paid(self, buyer, catalog, place_order):
        order = place_order(buyer, [(catalog.sku(stock=5), 1)])
        Order.objects.filter(pk=order["order_id"]).update(status=OrderStatus.PAID)
        return order

    def test_ship_deliver_flow(self, web_login, admin_user, paid):
        client = web_login(admin_user)
        detail = _text(client.get(f"/admin/orders/{paid['order_id']}"))
        assert "出荷登録" in detail
        shipped = client.post(
            f"/admin/orders/{paid['order_id']}/ship", {"tracking_number": "TN-1"}, follow=True
        )
        assert "出荷登録しました。" in _text(shipped) and "TN-1" in _text(shipped)
        delivered = client.post(f"/admin/orders/{paid['order_id']}/deliver", follow=True)
        assert "配達完了を登録しました。" in _text(delivered)
        assert Order.objects.get().status == OrderStatus.DELIVERED

    def test_invalid_tracking_number_keeps_input(self, web_login, admin_user, paid):
        response = web_login(admin_user).post(
            f"/admin/orders/{paid['order_id']}/ship", {"tracking_number": "伝票!"}
        )
        text = _text(response)
        assert (
            "配送伝票番号は英数字とハイフンの30文字以内で入力してください。" in text
            and 'value="伝票!"' in text
        )
        assert Order.objects.get().status == OrderStatus.PAID

    @pytest.mark.parametrize("action, label", [("ship", "出荷登録"), ("deliver", "配達完了登録")])
    def test_state_errors(self, web_login, admin_user, paid, action, label):
        Order.objects.filter(pk=paid["order_id"]).update(status=OrderStatus.CANCELLED)
        response = web_login(admin_user).post(
            f"/admin/orders/{paid['order_id']}/{action}", follow=True
        )
        assert f"この注文は{label}できません（現在の状態：キャンセル済）。" in _text(response)

    def test_cancel_and_cancel_rejected(self, web_login, admin_user, paid):
        client = web_login(admin_user)
        ok = client.post(f"/admin/orders/{paid['order_id']}/cancel", follow=True)
        assert "注文をキャンセルしました。在庫を戻しました。" in _text(ok)
        again = client.post(f"/admin/orders/{paid['order_id']}/cancel", follow=True)
        assert "この注文はキャンセルできません（現在の状態：キャンセル済）。" in _text(again)

    @pytest.mark.parametrize("action", ["ship", "deliver", "cancel"])
    def test_double_submission_and_permissions(
        self, client, web_login, admin_user, buyer, paid, action
    ):
        token = formguard.issue()
        formguard.consume(token)
        admin = web_login(admin_user)
        response = admin.post(f"/admin/orders/{paid['order_id']}/{action}", {"form_token": token})
        assert response.status_code == 302 and response.url == f"/admin/orders/{paid['order_id']}"
        assert Order.objects.get().status == OrderStatus.PAID
        assert (
            web_login(buyer).post(f"/admin/orders/{paid['order_id']}/{action}").status_code == 403
        )
        visitor = client.post(
            f"/admin/orders/{paid['order_id']}/{action}",
            {"return_to": f"/admin/orders/{paid['order_id']}"},
        )
        assert visitor.url == f"/login?next=%2Fadmin%2Forders%2F{paid['order_id']}"
