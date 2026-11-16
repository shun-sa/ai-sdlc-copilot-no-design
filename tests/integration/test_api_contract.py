# trace: FR-001, FR-002, FR-004, FR-010, FR-011, FR-012, FR-020, FR-021, FR-022, FR-026
# trace: FR-030, FR-032, FR-033, FR-040, FR-041, NFR-OM-01, NFR-OM-18, NFR-PF-08, NFR-SC-10
"""Web API contract and common error specification (ITC-API-001 .. ITC-API-015).

Expected results: ERR-01..ERR-08 with their HTTP status mapping, CMN-13..CMN-18,
CMN-35, CMN-36, FR-026 money calculation, NFR-PF-08 list sizes. The status codes
are the ones the implementation recorded in docs/specifications/api-contract.md
for the error types defined by the requirements.
"""

from datetime import datetime, timedelta

import pytest
from django.utils import timezone

from conftest import PASSWORD, Api, api_login
from core import constants
from core.models import Cart, CartItem, Order, User


# trace: FR-002
def _buyer_client(factory, email="api.case@example.test"):
    buyer = factory.buyer(email=email)
    return buyer, api_login(buyer.email)


# trace: FR-001
@pytest.mark.django_db
def test_itc_api_001_validation_error_lists_all_fields(db):
    """ITC-API-001 入力エラーは HTTP 400 で全項目の理由を返す (CMN-16, ERR-01)."""
    response = Api().post(
        "/api/members",
        {"email": "not-an-email", "password": "abc1234", "password_confirm": "other", "name": ""},
    )
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert {item["field"] for item in error["details"]} == {
        "email",
        "password",
        "password_confirm",
        "name",
    }
    assert all(item["reason"] for item in error["details"])
    assert User.objects.count() == 0


# trace: FR-021, FR-030
@pytest.mark.django_db
def test_itc_api_002_business_error_context(factory, shipping):
    """ITC-API-002 業務エラーは HTTP 409 で判定に用いた値を返す (ERR-02, MSG-05)."""
    sku = factory.sku(price=1000, stock_quantity=3)
    buyer, client = _buyer_client(factory)

    over = client.post("/api/cart/items", {"sku_id": sku.id, "quantity": 11})
    assert over.status_code == 409
    error = over.json()["error"]
    assert error["code"] == "QUANTITY_LIMIT_EXCEEDED"
    assert error["context"]["max_quantity"] == 10
    assert error["context"]["requested_quantity"] == 11
    assert error["context"]["sku_id"] == sku.id

    client.post("/api/cart/items", {"sku_id": sku.id, "quantity": 3})
    sku.stock_quantity = 1
    sku.save(update_fields=["stock_quantity"])
    short = client.post("/api/orders", shipping)
    assert short.status_code == 409
    shortage = short.json()["error"]
    assert shortage["code"] == "OUT_OF_STOCK"
    assert shortage["context"]["shortages"] == [
        {"sku_id": sku.id, "sku": sku.sku, "requested_quantity": 3, "stock_quantity": 1}
    ]
    assert Order.objects.count() == 0


# trace: FR-020, FR-030, FR-040, FR-041
@pytest.mark.django_db
def test_itc_api_003_permission_matrix(factory, shipping):
    """ITC-API-003 権限エラーは双方向で HTTP 403 (CMN-03, ERR-03)."""
    buyer, buyer_client = _buyer_client(factory)
    admin = factory.admin()
    admin_client = api_login(admin.email)

    for response in (
        buyer_client.get("/api/admin/skus"),
        buyer_client.get("/api/admin/orders"),
    ):
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "PERMISSION_DENIED"

    for response in (admin_client.get("/api/cart"), admin_client.post("/api/orders", shipping)):
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "PERMISSION_DENIED"

    assert Cart.objects.count() == 0 and Order.objects.count() == 0


# trace: FR-004, FR-020, FR-030, FR-040
@pytest.mark.django_db
def test_itc_api_004_authentication_required(factory):
    """ITC-API-004 認証が必要な全エンドポイントは未ログインで HTTP 401 (CMN-02, ERR-04)."""
    sku = factory.sku()
    guest = Api()
    requests = [
        guest.get("/api/me"),
        guest.get("/api/cart"),
        guest.post("/api/cart/items", {"sku_id": sku.id, "quantity": 1}),
        guest.post("/api/cart/coupon", {"coupon_code": "ANY"}),
        guest.get("/api/orders"),
        guest.post("/api/orders", {}),
        guest.get("/api/orders/1"),
        guest.post("/api/orders/1/payment", {}),
        guest.post("/api/orders/1/cancellation"),
        guest.get("/api/admin/skus"),
        guest.get("/api/admin/orders"),
        guest.get("/api/admin/orders/1"),
        guest.post("/api/admin/orders/1/shipment", {}),
        guest.post("/api/admin/orders/1/delivery"),
        guest.post("/api/admin/orders/1/cancellation"),
        guest.post("/api/auth/logout"),
    ]
    for response in requests:
        assert response.status_code == 401, response.request["PATH_INFO"]
        assert response.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"

    unknown = Api(token="not-an-issued-value").get("/api/me")
    assert unknown.status_code == 401
    assert Cart.objects.count() == 0 and Order.objects.count() == 0


# trace: FR-002
@pytest.mark.django_db
def test_itc_api_005_invalid_credentials_indistinguishable(factory):
    """ITC-API-005 誤パスワードと未登録メールアドレスを区別しない (CMN-05, ERR-05)."""
    buyer = factory.buyer(email="known@example.test")
    wrong_password = Api().post(
        "/api/auth/login", {"email": buyer.email, "password": "Wrong2027pass"}
    )
    unknown_email = Api().post(
        "/api/auth/login", {"email": "unknown@example.test", "password": PASSWORD}
    )
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()
    assert wrong_password.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert wrong_password.json()["error"]["details"] == []

    from core.models import AuditLog

    assert AuditLog.objects.filter(event_type=constants.AuditEventType.LOGIN_FAILURE).count() == 2


# trace: FR-012, FR-022, FR-033
@pytest.mark.django_db
def test_itc_api_006_not_found_identifier(factory):
    """ITC-API-006 存在しない識別子と解釈できない値はいずれも HTTP 404 (CMN-18, ERR-06)."""
    sku = factory.sku()
    buyer, client = _buyer_client(factory)
    other = factory.buyer(email="other.owner@example.test")
    other_order = factory.order(other, lines=[(sku, 1)])

    responses = [
        Api().get("/api/products/999999"),
        Api().get("/api/products/abc"),
        client.patch("/api/cart/items/abc", {"quantity": 1}),
        client.delete("/api/cart/items/999999"),
        client.get(f"/api/orders/{other_order.id}"),
        client.get("/api/orders/abc"),
    ]
    for response in responses:
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "NOT_FOUND"
    assert responses[4].json() == responses[5].json()


# trace: NFR-SC-10
@pytest.mark.django_db
def test_itc_api_007_system_error_hides_internals(factory, monkeypatch, logs):
    """ITC-API-007 システムエラーは HTTP 500 で内部情報を返さない (ERR-08)."""

    def boom(**kwargs):
        raise RuntimeError("secret internal detail 0123456789")

    monkeypatch.setattr("core.services.catalog.search_products", boom)
    response = Api().get("/api/products")
    assert response.status_code == 500
    body = response.content.decode()
    assert response.json()["error"]["code"] == "INTERNAL_SERVER_ERROR"
    assert response.json()["error"]["details"] == []
    for leak in ("Traceback", "RuntimeError", "secret internal detail", "/srv/app", "SELECT"):
        assert leak not in body
    assert any(record.get("log") == "LOG-02" for record in logs.records())


# trace: FR-011, FR-032, FR-040, NFR-PF-08
@pytest.mark.django_db
def test_itc_api_008_pagination_contract(factory):
    """ITC-API-008 一覧の分割表示の契約 (CMN-35, NFR-PF-08)."""
    supplier = factory.supplier()
    buyer, client = _buyer_client(factory)
    admin_client = api_login(factory.admin().email)
    skus = []
    for index in range(21):
        product = factory.product(name=f"頁商品{index:02d}")
        skus.append(factory.sku(product=product, supplier=supplier, price=1000, stock_quantity=5))
    for index in range(30):
        # 商品件数を変えずに在庫単位だけを51件にする（在庫単位一覧は50件/ページ）
        factory.sku(product=skus[index % 21].product, price=1000, stock_quantity=5, supplier=supplier)
    for _ in range(21):
        factory.order(buyer, lines=[(skus[0], 1)])

    products = Api().get("/api/products").json()
    assert (products["page"], products["page_size"], products["total_count"], products["total_pages"]) == (1, 20, 21, 2)
    assert len(products["results"]) == 20
    assert len(Api().get("/api/products", {"page": 2}).json()["results"]) == 1

    orders = client.get("/api/orders").json()
    assert (orders["page_size"], orders["total_count"], orders["total_pages"]) == (20, 21, 2)

    sku_page = admin_client.get("/api/admin/skus").json()
    assert sku_page["page_size"] == 50 and sku_page["total_count"] == 51
    assert sku_page["total_pages"] == 2 and len(sku_page["results"]) == 50

    assert Api().get("/api/products", {"page": 99}).json()["results"] == []
    for value in ("0", "abc", "-1"):
        invalid = Api().get("/api/products", {"page": value})
        assert invalid.status_code == 400
        assert invalid.json()["error"]["code"] == "VALIDATION_ERROR"


# trace: FR-026, FR-030
@pytest.mark.django_db
def test_itc_api_009_amount_calculation(factory, shipping):
    """ITC-API-009 金額計算がカートから注文まで一貫する (CMN-30, CMN-31, BR-07, BR-08)."""
    sku = factory.sku(price=4999, stock_quantity=5)
    buyer, client = _buyer_client(factory)
    item = client.post("/api/cart/items", {"sku_id": sku.id, "quantity": 1}).json()
    # 小計4,999円 -> 送料500円・消費税額549円・合計6,048円
    assert item["amounts"] == {
        "subtotal": 4999,
        "discount_amount": 0,
        "discounted_subtotal": 4999,
        "shipping_fee": 500,
        "tax_amount": 549,
        "total_amount": 6048,
    }

    exact = factory.sku(price=5000, stock_quantity=5)
    buyer2, client2 = _buyer_client(factory, "api.amount2@example.test")
    amounts = client2.post("/api/cart/items", {"sku_id": exact.id, "quantity": 1}).json()["amounts"]
    # 小計5,000円 -> 送料0円・消費税額500円・合計5,500円
    assert amounts == {
        "subtotal": 5000,
        "discount_amount": 0,
        "discounted_subtotal": 5000,
        "shipping_fee": 0,
        "tax_amount": 500,
        "total_amount": 5500,
    }

    rate = factory.coupon(code="RATE15", discount_value=15)
    small = factory.sku(price=1999, stock_quantity=5)
    buyer3, client3 = _buyer_client(factory, "api.amount3@example.test")
    client3.post("/api/cart/items", {"sku_id": small.id, "quantity": 1})
    with_coupon = client3.post("/api/cart/coupon", {"coupon_code": rate.coupon_code}).json()
    # 1,999円の15% = 299.85 -> 1円未満切り捨てで299円
    assert with_coupon["amounts"]["discount_amount"] == 299
    assert with_coupon["amounts"]["total_amount"] == 2420

    order = client3.post("/api/orders", shipping).json()
    assert order["amounts"] == with_coupon["amounts"]


# trace: NFR-OM-01, NFR-OM-18
@pytest.mark.django_db
def test_itc_api_010_request_identifier(db):
    """ITC-API-010 要求の識別子が応答へ引き継がれる."""
    given = Api().get("/api/categories", headers={"X-Request-ID": "ITC-API-010-REQ"})
    assert given.status_code == 200
    assert given.headers["X-Request-ID"] == "ITC-API-010-REQ"

    generated = Api().get("/api/categories")
    assert generated.headers.get("X-Request-ID")
    assert generated.headers["X-Request-ID"] != "ITC-API-010-REQ"


# trace: FR-011
@pytest.mark.django_db
def test_itc_api_011_product_search_conditions(factory):
    """ITC-API-011 検索条件は「かつ」で絞り込まれ並び順どおりに返る (CMN-36)."""
    parent = factory.category(name="キッチン", sort_order=10)
    child = factory.category(name="調理道具", parent=parent, sort_order=10)
    other = factory.category(name="生活雑貨", sort_order=20)

    pan = factory.product(name="検証ミルクパン", categories=[child])
    board = factory.product(name="検証カッティングボード", categories=[parent, child])
    box = factory.product(name="検証ミルク収納ボックス", categories=[other])
    factory.sku(product=pan, price=3000, stock_quantity=5)
    factory.sku(product=board, price=1000, stock_quantity=5)
    factory.sku(product=box, price=2000, stock_quantity=5)

    guest = Api()
    by_parent = guest.get("/api/products", {"category_id": parent.id}).json()["results"]
    ids = [item["product_id"] for item in by_parent]
    assert sorted(ids) == sorted([pan.id, board.id])  # 配下分類を含み重複しない
    assert len(ids) == len(set(ids))

    both = guest.get("/api/products", {"category_id": parent.id, "keyword": "ミルク"}).json()
    assert [item["product_id"] for item in both["results"]] == [pan.id]

    # キーワードは部分一致・英字の大文字小文字を区別しない（前後空白は除去）
    partial = guest.get("/api/products", {"keyword": " ミルク "}).json()["results"]
    assert {item["product_id"] for item in partial} == {pan.id, box.id}

    ascending = guest.get("/api/products", {"sort": "price_asc"}).json()["results"]
    assert [item["min_price"] for item in ascending] == [1000, 2000, 3000]
    descending = guest.get("/api/products", {"sort": "price_desc"}).json()["results"]
    assert [item["min_price"] for item in descending] == [3000, 2000, 1000]
    invalid = guest.get("/api/products", {"sort": "unknown"})
    assert invalid.status_code == 400


# trace: FR-010, FR-011, FR-012
@pytest.mark.django_db
def test_itc_api_012_catalog_visibility(factory):
    """ITC-API-012 公開かつ在庫単位を持つ商品だけが一覧・詳細に現れる."""
    parent = factory.category(name="親分類", sort_order=10)
    child = factory.category(name="子分類", parent=parent, sort_order=10)
    published = factory.product(name="公開商品", categories=[child])
    factory.sku(product=published, price=1000, stock_quantity=1)
    unpublished = factory.product(name="非公開商品", is_published=False, categories=[child])
    factory.sku(product=unpublished, price=1000, stock_quantity=1)
    no_sku = factory.product(name="在庫単位なし商品", categories=[child])

    guest = Api()
    categories = guest.get("/api/categories").json()
    assert [item["category_id"] for item in categories] == [parent.id, child.id]
    assert categories[1]["depth"] == 2

    listed = guest.get("/api/products").json()["results"]
    assert [item["product_id"] for item in listed] == [published.id]

    assert guest.get(f"/api/products/{published.id}").status_code == 200
    assert guest.get(f"/api/products/{unpublished.id}").status_code == 404
    assert guest.get(f"/api/products/{no_sku.id}").status_code == 404


# trace: FR-041
@pytest.mark.django_db
def test_itc_api_013_admin_order_search(factory):
    """ITC-API-013 管理者の注文一覧検索の条件 (CMN-29)."""
    sku = factory.sku(price=1000, stock_quantity=50)
    buyer_a = factory.buyer(email="search.alpha@example.test")
    buyer_b = factory.buyer(email="search.beta@example.test")
    day1 = timezone.make_aware(datetime(2027, 4, 1, 10, 0, 0))
    day2 = timezone.make_aware(datetime(2027, 4, 2, 23, 59, 59))
    day3 = timezone.make_aware(datetime(2027, 4, 3, 0, 0, 0))
    created = factory.order(buyer_a, lines=[(sku, 1)], ordered_at=day1)
    paid = factory.order(buyer_a, lines=[(sku, 1)], status=constants.OrderStatus.PAID, ordered_at=day2)
    shipped = factory.order(buyer_b, lines=[(sku, 1)], status=constants.OrderStatus.SHIPPED, ordered_at=day3)

    manager = api_login(factory.admin().email)
    by_status = manager.get("/api/admin/orders", {"status": ["created", "paid"]}).json()
    assert {item["order_id"] for item in by_status["results"]} == {created.id, paid.id}

    by_period = manager.get(
        "/api/admin/orders", {"ordered_from": "2027-04-01", "ordered_to": "2027-04-02"}
    ).json()
    assert {item["order_id"] for item in by_period["results"]} == {created.id, paid.id}

    by_email = manager.get("/api/admin/orders", {"buyer_email": "SEARCH.ALPHA"}).json()
    assert {item["order_id"] for item in by_email["results"]} == {created.id, paid.id}

    combined = manager.get(
        "/api/admin/orders", {"status": ["paid"], "buyer_email": "search.alpha"}
    ).json()
    assert [item["order_id"] for item in combined["results"]] == [paid.id]

    reversed_period = manager.get(
        "/api/admin/orders", {"ordered_from": "2027-04-03", "ordered_to": "2027-04-01"}
    )
    assert reversed_period.status_code == 400
    assert manager.get("/api/admin/orders", {"ordered_from": "2027/04/01"}).status_code == 400
    assert shipped.id not in {item["order_id"] for item in by_status["results"]}


# trace: FR-040
@pytest.mark.django_db
def test_itc_api_014_admin_sku_search(factory):
    """ITC-API-014 在庫単位一覧の検索条件と低在庫判定 (BR-17)."""
    supplier_a = factory.supplier(code="SUP-A01", name="架空仕入先A")
    supplier_b = factory.supplier(code="SUP-B01", name="架空仕入先B")
    pan = factory.product(name="検証片手鍋")
    plate = factory.product(name="検証プレート")
    hidden = factory.product(name="非公開ひざ掛け", is_published=False)
    low = factory.sku(product=pan, code="KC-0101-18", price=3200, stock_quantity=5, supplier=supplier_a)
    normal = factory.sku(product=plate, code="KC-0201-WH", price=1500, stock_quantity=6, supplier=supplier_b)
    hidden_sku = factory.sku(product=hidden, code="LV-0102-GY", price=2800, stock_quantity=10, supplier=supplier_b)

    manager = api_login(factory.admin().email)
    everything = manager.get("/api/admin/skus").json()["results"]
    assert [item["sku"] for item in everything] == ["KC-0101-18", "KC-0201-WH", "LV-0102-GY"]
    assert any(item["is_published"] is False for item in everything)

    prefix = manager.get("/api/admin/skus", {"sku": "kc-01"}).json()["results"]
    assert [item["sku"] for item in prefix] == ["KC-0101-18"]

    by_name = manager.get("/api/admin/skus", {"product_name": "プレート"}).json()["results"]
    assert [item["sku_id"] for item in by_name] == [normal.id]

    by_supplier = manager.get("/api/admin/skus", {"supplier_id": supplier_b.id}).json()["results"]
    assert {item["sku_id"] for item in by_supplier} == {normal.id, hidden_sku.id}

    low_stock = manager.get("/api/admin/skus", {"low_stock_only": "true"}).json()["results"]
    assert [item["sku_id"] for item in low_stock] == [low.id]
    assert low_stock[0]["low_stock"] is True


# trace: FR-001, FR-002
@pytest.mark.django_db
def test_itc_api_015_registration_creates_buyer(db):
    """ITC-API-015 会員登録 API は購入者を作成しパスワードを返さない (CMN-08)."""
    response = Api().post(
        "/api/members",
        {
            "email": " New.Member@Example.TEST ",
            "password": PASSWORD,
            "password_confirm": PASSWORD,
            "name": " 検証 三郎 ",
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["role"] == constants.UserRole.BUYER
    assert body["email"] == "new.member@example.test"  # D-01-02 正規化
    assert body["name"] == "検証 三郎"  # CMN-15 前後空白の除去
    assert "password" not in response.content.decode()

    user = User.objects.get(email="new.member@example.test")
    assert user.password != PASSWORD and user.check_password(PASSWORD)
    assert api_login(user.email).get("/api/me").status_code == 200
