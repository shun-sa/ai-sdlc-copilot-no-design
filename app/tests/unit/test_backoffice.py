# trace: FR-040, FR-041, FR-042, FR-043, FR-044, FR-045, NFR-SC-03, DR-010, DR-013, DR-014
"""Unit tests of the administrator functions: FR-040 在庫単位一覧照会, FR-041 注文一覧検索, FR-042 注文詳細照会,
FR-043 出荷登録, FR-044 配達完了登録, FR-045 注文キャンセル（管理者） (service, Web API, screens SCR-101..SCR-103)."""

import pytest

from backoffice import services
from catalog.models import StockUnit
from core.errors import BusinessError, ValidationFailed
from orders import services as order_services
from orders.models import Order, OrderStatusHistory

pytestmark = pytest.mark.django_db


# trace: FR-040
def test_stock_unit_list_includes_unpublished_products_in_sku_order(make, api_as):
    """[FR-040] normal-case:
    在庫単位一覧は非公開商品を含む全在庫単位をSKU昇順（コードポイント）で、商品・公開状態・仕入先名・税抜価格・在庫
    数量・低在庫(5以下)を返す
    """
    admin = make.admin()
    supplier = make.supplier(name="青葉金物")
    hidden = make.product(name="非公開品", published=False)
    lower = make.unit(hidden, sku="abc-1", stock=6, supplier=supplier, price=1200, spec_name="白")
    upper = make.unit(sku="ABC-2", stock=5)
    response = api_as(admin).get("/api/admin/stock-units")
    assert response.status_code == 200
    data = response.json()
    assert [row["sku"] for row in data["results"]] == ["ABC-2", "abc-1"]
    assert data["results"][1] == {
        "stock_unit_id": lower.pk,
        "sku": "abc-1",
        "product_id": hidden.pk,
        "product_code": hidden.code,
        "product_name": "非公開品",
        "spec_name": "白",
        "is_published": False,
        "supplier_name": "青葉金物",
        "price": 1200,
        "stock_quantity": 6,
        "is_low_stock": False,
    }
    assert data["results"][0]["is_low_stock"] is True and data["results"][0]["stock_unit_id"] == upper.pk
    assert data["page_size"] == 50


# trace: FR-040
def test_stock_unit_filters(make):
    """[FR-040] normal-case:
    SKU前方一致・商品名部分一致（大小区別なし）、仕入先、低在庫のみ（在庫数量5以下、0を含む）で絞り込む
    """
    supplier = make.supplier()
    make.unit(make.product(name="Steel Mug"), sku="MUG-1", stock=0, supplier=supplier)
    make.unit(make.product(name="Plate"), sku="XMUG-1", stock=5)
    make.unit(make.product(name="steel pan"), sku="PAN-1", stock=6)

    def skus(**kwargs):
        return [row["sku"] for row in services.list_stock_units(**kwargs)["results"]]

    assert skus(sku_raw=" mug ") == ["MUG-1"]
    assert skus(product_name_raw="STEEL") == ["MUG-1", "PAN-1"]
    assert skus(supplier_id_raw=str(supplier.pk)) == ["MUG-1"]
    assert skus(low_stock_raw="true") == ["MUG-1", "XMUG-1"]
    assert skus(low_stock_raw=" TRUE ") == ["MUG-1", "XMUG-1"]
    assert skus(low_stock_raw="false") == ["MUG-1", "PAN-1", "XMUG-1"]
    assert skus(low_stock_raw=True) == ["MUG-1", "XMUG-1"]
    assert skus(low_stock_raw="") == ["MUG-1", "PAN-1", "XMUG-1"]


# trace: FR-040
def test_stock_unit_search_input_errors(make, api_as):
    """[FR-040] invalid-input:
    E-040-03 SKU33文字・商品名101文字・存在しない仕入先・低在庫のみの値不正・ページ不正を全項目400で通知
    """
    response = api_as(make.admin()).get(
        "/api/admin/stock-units",
        {"sku": "S" * 33, "product_name": "あ" * 101, "supplier_id": "999999", "low_stock_only": "yes", "page": "0"},
    )
    assert response.status_code == 400
    assert [d["field"] for d in response.json()["error"]["details"]] == [
        "sku",
        "product_name",
        "supplier_id",
        "low_stock_only",
        "page",
    ]
    assert services.list_stock_units(sku_raw="S" * 32, product_name_raw="あ" * 100)["total_count"] == 0
    with pytest.raises(ValidationFailed):
        services.list_stock_units(supplier_id_raw="abc")


# trace: FR-040
def test_stock_unit_list_pages_by_50(make):
    """[FR-040] boundary-value: CMN-35 1ページ50件。51件は2ページ目に1件"""
    product, supplier = make.product(), make.supplier()
    for index in range(51):
        make.unit(product, sku=f"SKU-{index:03d}", supplier=supplier)
    assert len(services.list_stock_units(page_raw="1")["results"]) == 50
    second = services.list_stock_units(page_raw="2")
    assert [row["sku"] for row in second["results"]] == ["SKU-050"] and second["total_pages"] == 2


# trace: NFR-SC-03, FR-040, FR-041, FR-042, FR-043, FR-044, FR-045
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/admin/stock-units"),
        ("get", "/api/admin/orders"),
        ("get", "/api/admin/orders/1"),
        ("post", "/api/admin/orders/1/ship"),
        ("post", "/api/admin/orders/1/deliver"),
        ("post", "/api/admin/orders/1/cancel"),
    ],
)
def test_admin_api_is_for_administrators_only(make, api_as, anon_api, method, path):
    """[NFR-SC-03, FR-040, FR-041, FR-042, FR-043, FR-044, FR-045] security:
    管理APIは未ログイン401、購入者403（画面表示に関係なくサーバー側で判定）
    """
    assert getattr(anon_api, method)(path).status_code == 401
    response = getattr(api_as(make.buyer()), method)(path)
    assert response.status_code == 403 and response.json()["error"]["code"] == "PERMISSION_DENIED"


# trace: FR-041
def _orders_at(make, times):
    created = []
    for value in times:
        from core import testhooks

        testhooks.set_state(fixed_now=value)
        created.append(make.order(make.buyer(), [(make.unit(), 1)]))
    return created


# trace: FR-041
def test_order_search_returns_all_buyers_newest_first(make, api_as):
    """[FR-041] normal-case:
    全購入者の注文を注文日時降順・注文番号降順で、購入者のメール・氏名・状態・合計・合計点数とともに返す
    """
    first, second = _orders_at(make, ["2027-04-01T10:00:00+09:00", "2027-04-02T10:00:00+09:00"])
    data = api_as(make.admin()).get("/api/admin/orders").json()
    assert [row["order_number"] for row in data["results"]] == [second.order_number, first.order_number]
    row = data["results"][1]
    assert row == {
        "order_id": first.pk,
        "order_number": first.order_number,
        "ordered_at": "2027-04-01T10:00:00+09:00",
        "buyer_email": first.buyer.email,
        "buyer_name": first.buyer.name,
        "status": "created",
        "total": first.total,
        "total_quantity": 1,
    }


# trace: FR-041
def test_order_search_conditions(make):
    """[FR-041] normal-case:
    注文番号完全一致、注文状態の複数指定（重複・空値は無視）、購入者メールの部分一致（大小区別なし）で絞り込む
    """
    a, b, c = _orders_at(make, ["2027-04-01T10:00:00+09:00"] * 3)
    Order.objects.filter(pk=b.pk).update(status="paid")
    Order.objects.filter(pk=c.pk).update(status="cancelled")
    a.buyer.email = "Alice@Example.com"
    a.buyer.save()

    def numbers(**kwargs):
        return [row["order_number"] for row in services.search_orders(**kwargs)["results"]]

    assert numbers(order_number_raw=f" {b.order_number} ") == [b.order_number]
    assert numbers(statuses_raw=["paid", "cancelled", "paid", ""]) == [c.order_number, b.order_number]
    assert numbers(statuses_raw="created") == [a.order_number]
    assert numbers(email_raw="alice@EXAMPLE") == [a.order_number]
    assert numbers(statuses_raw=["", " "]) == [c.order_number, b.order_number, a.order_number]


# trace: FR-041
@pytest.mark.parametrize(
    ("ordered_from", "ordered_to", "expected"),
    [
        ("2027-04-01", "2027-04-01", [1, 0]),
        ("2027-04-02", "", [2]),
        ("", "2027-03-31", []),
        ("2027-03-31", "2027-04-02", [2, 1, 0]),
    ],
)
def test_order_search_by_order_date_in_jst(make, ordered_from, ordered_to, expected):
    """[FR-041] boundary-value:
    注文日（開始）は指定日0:00:00以降、注文日（終了）は指定日23:59:59以前（JST、指定日を含む）
    """
    orders = _orders_at(make, ["2027-04-01T00:00:00+09:00", "2027-04-01T23:59:59+09:00", "2027-04-02T00:00:00+09:00"])
    result = services.search_orders(from_raw=ordered_from, to_raw=ordered_to)
    assert [row["order_number"] for row in result["results"]] == [orders[i].order_number for i in expected]


# trace: FR-041
def test_order_search_input_errors(make, api_as):
    """[FR-041] invalid-input:
    E-041-03 注文番号形式・状態の選択肢外・日付形式/実在しない日付・開始＞終了・メール255文字・ページ不正を全項目400
    """
    response = api_as(make.admin()).get(
        "/api/admin/orders",
        {
            "order_number": "PO-1234567",
            "status": ["paid", "lost", "gone"],
            "ordered_from": "2027-02-30",
            "ordered_to": "2027/04/01",
            "buyer_email": "a" * 255,
            "page": "x",
        },
    )
    assert response.status_code == 400
    fields = [d["field"] for d in response.json()["error"]["details"]]
    assert fields == ["order_number", "status", "ordered_from", "ordered_to", "buyer_email", "page"]
    with pytest.raises(ValidationFailed) as raised:
        services.search_orders(from_raw="2027-04-02", to_raw="2027-04-01")
    assert raised.value.details[0]["field"] == "ordered_from"
    assert services.search_orders(email_raw="a" * 254, from_raw="2027-04-01", to_raw="2027-04-01")["total_count"] == 0


# trace: FR-042
def test_admin_order_detail_includes_buyer_payments_and_actors(make, api_as):
    """[FR-042] normal-case:
    管理者の注文詳細は購入者・決済記録（処理日時順）・実行者の利用者ID・出荷/配達完了可否を含む。存在しない注文は404
    """
    admin, buyer = make.admin(), make.buyer()
    order = make.order(buyer, [(make.unit(), 1)])
    with pytest.raises(BusinessError):
        order_services.pay_order(buyer, order.pk, "decline")
    order_services.pay_order(buyer, order.pk, "approve")
    client = api_as(admin)
    data = client.get(f"/api/admin/orders/{order.pk}").json()
    assert data["buyer"] == {"user_id": buyer.pk, "email": buyer.email, "name": buyer.name}
    assert [p["result"] for p in data["payments"]] == ["declined", "approved"]
    assert data["payments"][1]["transaction_ref"].startswith("MOCK-")
    assert [h["actor_user_id"] for h in data["status_history"]] == [buyer.pk, buyer.pk]
    assert data["can_ship"] is True and data["can_deliver"] is False and data["can_cancel"] is True
    for identifier in ("999999", "abc", "0"):
        assert client.get(f"/api/admin/orders/{identifier}").status_code == 404


# trace: FR-043
def test_ship_paid_order_with_tracking_number(make, api_as, clock_at):
    """[FR-043] normal-case:
    支払済の注文を出荷済にし出荷日時・配送伝票番号（大小文字は変換せず記録）・履歴（実行者＝管理者）を記録
    """
    admin = make.admin()
    order = make.paid_order(make.buyer(), [(make.unit(), 1)])
    clock_at("2027-04-05T15:00:00+09:00")
    response = api_as(admin).post(f"/api/admin/orders/{order.pk}/ship", {"tracking_number": " Ab-123 "}, format="json")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "shipped" and data["tracking_number"] == "Ab-123"
    assert data["shipped_at"] == "2027-04-05T15:00:00+09:00" and data["can_deliver"] is True
    assert data["status_history"][-1] == {
        "from_status": "paid",
        "to_status": "shipped",
        "changed_at": "2027-04-05T15:00:00+09:00",
        "actor_role": "admin",
        "actor_user_id": admin.pk,
    }


# trace: FR-043
@pytest.mark.parametrize(("tracking", "stored"), [("", None), ("   ", None), (None, None), ("A" * 30, "A" * 30)])
def test_ship_tracking_number_is_optional(make, tracking, stored):
    """[FR-043] boundary-value: 配送伝票番号は除去後0文字なら記録しない、30文字まで記録する"""
    order = make.paid_order(make.buyer(), [(make.unit(), 1)])
    assert order_services.ship_order(make.admin(), order.pk, tracking).tracking_number == stored


# trace: FR-043
def test_ship_input_and_state_errors(make, api_as):
    """[FR-043] invalid-input:
    E-043-03〜05 伝票番号31文字・使用不可文字は存在判定より先に400、存在しない注文404、支払済以外は409（現在の状態）
    で変更しない
    """
    admin = make.admin()
    client = api_as(admin)
    for tracking in ("A" * 31, "AB_12", "ＡＢ１"):
        response = client.post("/api/admin/orders/999999/ship", {"tracking_number": tracking}, format="json")
        assert response.status_code == 400 and response.json()["error"]["details"][0]["field"] == "tracking_number"
    assert client.post("/api/admin/orders/999999/ship", {}, format="json").status_code == 404
    order = make.order(make.buyer(), [(make.unit(), 1)])
    response = client.post(f"/api/admin/orders/{order.pk}/ship", {}, format="json")
    assert response.status_code == 409 and response.json()["error"]["context"] == {"current_status": "created"}
    order.refresh_from_db()
    assert order.status == "created" and order.shipped_at is None


# trace: FR-044
def test_deliver_only_shipped_orders(make, api_as, clock_at):
    """[FR-044] normal-case: 出荷済の注文を配達完了にし配達完了日時・履歴を記録。出荷済以外は409、存在しない注文は404"""
    admin = make.admin()
    clock_at("2027-04-05T10:00:00+09:00")
    client = api_as(admin)
    order = make.paid_order(make.buyer(), [(make.unit(), 1)])
    early = client.post(f"/api/admin/orders/{order.pk}/deliver")
    assert early.status_code == 409 and early.json()["error"]["context"] == {"current_status": "paid"}
    order_services.ship_order(admin, order.pk, "")
    clock_at("2027-04-06T09:00:00+09:00")
    done = client.post(f"/api/admin/orders/{order.pk}/deliver").json()
    assert done["status"] == "delivered" and done["delivered_at"] == "2027-04-06T09:00:00+09:00"
    assert done["can_deliver"] is False and done["can_cancel"] is False
    assert client.post(f"/api/admin/orders/{order.pk}/deliver").status_code == 409
    assert client.post("/api/admin/orders/x/deliver").status_code == 404


# trace: FR-045
def test_admin_cancellation_returns_stock_once(make, api_as):
    """[FR-045] normal-case:
    注文受付・支払済の注文をキャンセル済にし在庫を戻す（1回だけ）、履歴の実行者は管理者。出荷済・キャンセル済は409で
    在庫を戻さない
    """
    admin = make.admin()
    client = api_as(admin)
    unit = make.unit(stock=10)
    paid = make.paid_order(make.buyer(), [(unit, 3)])
    response = client.post(f"/api/admin/orders/{paid.pk}/cancel")
    assert response.status_code == 200 and response.json()["status"] == "cancelled"
    assert response.json()["status_history"][-1]["actor_role"] == "admin"
    unit.refresh_from_db()
    assert unit.stock_quantity == 10
    again = client.post(f"/api/admin/orders/{paid.pk}/cancel")
    assert again.status_code == 409 and again.json()["error"]["context"] == {"current_status": "cancelled"}
    shipped = make.paid_order(make.buyer(), [(unit, 2)])
    order_services.ship_order(admin, shipped.pk, "")
    assert client.post(f"/api/admin/orders/{shipped.pk}/cancel").status_code == 409
    assert StockUnit.objects.get(pk=unit.pk).stock_quantity == 8
    created = make.order(make.buyer(), [(unit, 1)])
    assert client.post(f"/api/admin/orders/{created.pk}/cancel").status_code == 200
    assert OrderStatusHistory.objects.filter(order=created, to_status="cancelled", actor=admin).count() == 1
    assert client.post("/api/admin/orders/999999/cancel").status_code == 404


# trace: FR-040
def test_stock_units_screen(make, screen_as):
    """[FR-040] normal-case:
    SCR-101 在庫単位一覧と仕入先の選択肢（仕入先コード順）を表示し、仕入先・ページ不正は検索条件エラー、文字数超過は
    項目エラー
    """
    admin = make.admin()
    client = screen_as(admin)
    make.supplier(code="SUP-B")
    make.supplier(code="SUP-A")
    make.unit(sku="MUG-1")
    page = client.get("/backoffice/stock-units/")
    assert page.status_code == 200 and page.context["result"]["total_count"] == 1
    codes = [s["code"] for s in page.context["suppliers"]]
    assert codes.index("SUP-A") < codes.index("SUP-B")
    bad = client.get("/backoffice/stock-units/", {"supplier_id": "x", "page": "0"})
    assert bad.context["search_error"] == "検索条件に誤りがあります。条件を指定し直してください。"
    assert [label for label, _ in bad.context["error_items"]] == ["仕入先", "ページ"]
    long = client.get("/backoffice/stock-units/", {"sku": "S" * 33})
    assert "search_error" not in long.context and [label for label, _ in long.context["error_items"]] == ["SKU"]


# trace: FR-041
def test_order_list_screen_keeps_search_conditions(make, screen_as):
    """[FR-041] normal-case:
    SCR-102 検索結果を表示し検索条件を保持、詳細から戻る（back=1）と直前の条件で再表示。ページ不正は検索条件エラー
    """
    admin = make.admin()
    client = screen_as(admin)
    order = make.order(make.buyer(), [(make.unit(), 1)])
    page = client.get("/backoffice/orders/", {"status": "created", "order_number": order.order_number})
    assert page.context["result"]["total_count"] == 1
    back = client.get("/backoffice/orders/", {"back": "1"})
    assert (
        back.status_code == 302
        and back["Location"] == f"/backoffice/orders/?status=created&order_number={order.order_number}"
    )
    bad = client.get("/backoffice/orders/", {"page": "-1", "status": "zzz"})
    assert bad.context["search_error"] and set(bad.context["errors"]) == {"status", "page"}
    fresh = screen_as(make.admin())
    assert fresh.get("/backoffice/orders/", {"back": "1"}).status_code == 200


# trace: FR-042, FR-043, FR-044, FR-045
def test_admin_order_detail_screen_operations(make, screen_as):
    """[FR-042, FR-043, FR-044, FR-045] normal-case:
    SCR-103 詳細表示、出荷登録・配達完了・キャンセルの完了メッセージ、伝票番号エラーと状態エラーの理由表示
    """
    admin = make.admin()
    client = screen_as(admin)
    order = make.paid_order(make.buyer(), [(make.unit(), 1)])
    base = f"/backoffice/orders/{order.pk}/"
    assert client.get(base).context["order"]["order_number"] == order.order_number
    bad = client.post(base + "ship/", {"tracking_number": "bad_no"})
    assert bad.context["tracking_error"] == "配送伝票番号は英数字とハイフンの30文字以内で入力してください。"
    assert bad.context["tracking_input"] == "bad_no"
    assert client.post(base + "ship/", {"tracking_number": "T-1"})["Location"] == base
    assert "出荷登録しました。" in client.get(base).content.decode()
    client.post(base + "ship/", {})
    assert "この注文は出荷登録できません（現在の状態：出荷済）。" in client.get(base).content.decode()
    client.post(base + "cancel/")
    assert "この注文はキャンセルできません（現在の状態：出荷済）。" in client.get(base).content.decode()
    client.post(base + "deliver/")
    assert "配達完了を登録しました。" in client.get(base).content.decode()
    client.post(base + "deliver/")
    assert "この注文は配達完了登録できません（現在の状態：配達完了）。" in client.get(base).content.decode()
    other = make.order(make.buyer(), [(make.unit(), 1)])
    client.post(f"/backoffice/orders/{other.pk}/cancel/")
    assert (
        "注文をキャンセルしました。在庫を戻しました。" in client.get(f"/backoffice/orders/{other.pk}/").content.decode()
    )
    assert client.get("/backoffice/orders/999999/").status_code == 404


# trace: FR-043, FR-044, FR-045, NFR-SC-03
@pytest.mark.parametrize("operation", ["ship", "deliver", "cancel"])
def test_admin_order_operations_require_admin_login(make, client, screen_as, operation):
    """[FR-043, FR-044, FR-045, NFR-SC-03] security:
    E-043-01等 未ログインはSCR-004（ログイン後SCR-103へ戻る）、購入者はSCR-901（権限なし）とし、
    いずれもデータ（注文の状態・各日時・配送伝票番号・状態履歴・在庫数量）を変更しない
    """
    unit = make.unit(stock=10)
    order = make.paid_order(make.buyer(), [(unit, 1)])
    order.refresh_from_db()
    unit.refresh_from_db()
    fields = ("status", "paid_at", "shipped_at", "delivered_at", "cancelled_at", "tracking_number")
    before = {name: getattr(order, name) for name in fields}
    history_before = OrderStatusHistory.objects.filter(order=order).count()
    stock_before = unit.stock_quantity
    response = client.post(f"/backoffice/orders/{order.pk}/{operation}/", {"tracking_number": "TRK-1"})
    assert response["Location"] == "/login/"
    assert client.session["mc_login_next"] == f"/backoffice/orders/{order.pk}/"
    denied = screen_as(make.buyer()).post(f"/backoffice/orders/{order.pk}/{operation}/", {"tracking_number": "TRK-1"})
    assert denied.status_code == 403
    assert "この画面・操作を利用する権限がありません" in denied.content.decode()
    assert screen_as(make.buyer()).get("/backoffice/stock-units/").status_code == 403
    order.refresh_from_db()
    unit.refresh_from_db()
    assert {name: getattr(order, name) for name in fields} == before and before["status"] == "paid"
    assert OrderStatusHistory.objects.filter(order=order).count() == history_before
    assert unit.stock_quantity == stock_before
