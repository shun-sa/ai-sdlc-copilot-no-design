# trace: FR-001, FR-002, FR-011, FR-020, FR-021, FR-022, FR-023, FR-024, FR-030, FR-031
# trace: FR-032, FR-033, FR-034, FR-040, FR-042, FR-043, FR-044, FR-045, FR-060, NFR-OM-04
"""End-to-end flow integration cases (ITC-E2E-001 .. ITC-E2E-009).

Expected results come from the functional requirements (FR-001..FR-060,
CMN-01..CMN-39, ST-PO-01..ST-PO-06, ST-CART-01/02), the business requirements
(BR-07, BR-08, BR-10..BR-14, BR-19) and the acceptance criteria of UC-001..
UC-013; never from the current behaviour of the production code.
"""

import json

import pytest
from django.core.management import call_command

from conftest import PASSWORD, SHIPPING, Api, api_login, screen_login
from core import constants
from core.models import Cart, Order, OrderStatusHistory, PaymentRecord, Product, Sku, User


# trace: FR-011
def _catalog(factory, price=3000, stock=10):
    """A published product with one SKU, inside one category."""
    category = factory.category(name="キッチン用品", sort_order=10)
    product = factory.product(name="検証マグカップ", categories=[category])
    sku = factory.sku(product=product, price=price, stock_quantity=stock, variant_name="ホワイト")
    return category, product, sku


# trace: FR-001, FR-002, FR-011, FR-021, FR-024, FR-030, FR-031, FR-043, FR-044
@pytest.mark.django_db
def test_itc_e2e_001_api_purchase_flow(factory, shipping):
    """ITC-E2E-001 会員登録→ログイン→検索→カート→クーポン→確定→支払→出荷→配達完了."""
    category, product, sku = _catalog(factory, price=3000, stock=10)
    coupon = factory.coupon(code="E2EAPI10", discount_value=10)
    admin = factory.admin()

    guest = Api()
    registration = guest.post(
        "/api/members",
        {
            "email": "e2e.api@example.test",
            "password": PASSWORD,
            "password_confirm": PASSWORD,
            "name": "検証 一郎",
        },
    )
    assert registration.status_code == 201
    assert registration.json()["role"] == constants.UserRole.BUYER

    buyer = api_login("e2e.api@example.test")

    listing = guest.get("/api/products", {"keyword": "マグ"})
    assert listing.status_code == 200
    assert [item["product_id"] for item in listing.json()["results"]] == [product.id]

    detail = guest.get(f"/api/products/{product.id}")
    assert detail.status_code == 200
    assert detail.json()["skus"][0]["sku_id"] == sku.id

    added = buyer.post("/api/cart/items", {"sku_id": sku.id, "quantity": 2})
    assert added.status_code == 200
    assert added.json()["total_quantity"] == 2

    with_coupon = buyer.post("/api/cart/coupon", {"coupon_code": coupon.coupon_code})
    assert with_coupon.status_code == 200
    # 小計6,000円・定率10% -> 割引額600円・割引後小計5,400円・送料0円・消費税540円 (BR-07, BR-08, CMN-31)
    assert with_coupon.json()["amounts"] == {
        "subtotal": 6000,
        "discount_amount": 600,
        "discounted_subtotal": 5400,
        "shipping_fee": 0,
        "tax_amount": 540,
        "total_amount": 5940,
    }

    placed = buyer.post("/api/orders", shipping)
    assert placed.status_code == 201
    order_body = placed.json()
    order_id = order_body["order_id"]
    assert order_body["status"] == constants.OrderStatus.CREATED
    assert order_body["amounts"]["total_amount"] == 5940
    assert order_body["coupon"]["coupon_code"] == coupon.coupon_code
    sku.refresh_from_db()
    assert sku.stock_quantity == 8
    assert Cart.objects.get(buyer__email="e2e.api@example.test").status == constants.CartStatus.ORDERED

    paid = buyer.post(f"/api/orders/{order_id}/payment", {"instruction": "approve"})
    assert paid.status_code == 200
    assert paid.json()["status"] == constants.OrderStatus.PAID
    assert paid.json()["paid_at"] is not None

    manager = api_login(admin.email)
    shipped = manager.post(
        f"/api/admin/orders/{order_id}/shipment", {"tracking_number": "TRK-00000001"}
    )
    assert shipped.status_code == 200
    assert shipped.json()["status"] == constants.OrderStatus.SHIPPED
    assert shipped.json()["tracking_number"] == "TRK-00000001"

    delivered = manager.post(f"/api/admin/orders/{order_id}/delivery")
    assert delivered.status_code == 200
    assert delivered.json()["status"] == constants.OrderStatus.DELIVERED

    sku.refresh_from_db()
    assert sku.stock_quantity == 8  # 引当以降は変化しない (ST-PO-02/05/06)
    assert OrderStatusHistory.objects.filter(order_id=order_id).count() == 4


# trace: FR-001, FR-002, FR-021, FR-030, FR-031, FR-033
@pytest.mark.django_db
def test_itc_e2e_002_screen_purchase_flow(factory):
    """ITC-E2E-002 画面（SCR-003→SCR-004→SCR-001/002→SCR-005→SCR-006→SCR-007→SCR-008→SCR-010）."""
    category, product, sku = _catalog(factory, price=3000, stock=10)
    client = Api().client

    registered = client.post(
        "/register",
        {
            "email": "e2e.screen@example.test",
            "password": PASSWORD,
            "password_confirm": PASSWORD,
            "name": "検証 二郎",
        },
    )
    assert registered.status_code == 302 and registered["Location"] == "/login"

    client = screen_login("e2e.screen@example.test", client=client)
    assert client.get("/").status_code == 200
    assert client.get(f"/products/{product.id}").status_code == 200

    added = client.post(
        "/cart/items", {"sku_id": sku.id, "quantity": 2, "return_to": "/cart"}
    )
    assert added.status_code == 302
    cart_screen = client.get("/cart")
    assert cart_screen.status_code == 200
    assert "6,000" in cart_screen.content.decode()  # 小計（SCR-005 金額内訳, CMN-32）

    confirmed = client.post("/checkout", dict(SHIPPING))
    assert confirmed.status_code == 302
    order = Order.objects.get(buyer__email="e2e.screen@example.test")
    assert confirmed["Location"] == f"/orders/{order.id}/complete"

    complete = client.get(f"/orders/{order.id}/complete")
    assert complete.status_code == 200
    body = complete.content.decode()
    assert order.order_number in body and "6,600" in body  # 注文番号と合計金額 (MSG-02)

    paid = client.post(f"/orders/{order.id}/payment", {"instruction": "approve"})
    assert paid.status_code == 302 and paid["Location"] == f"/orders/{order.id}"
    detail = client.get(f"/orders/{order.id}")
    assert detail.status_code == 200 and "支払済" in detail.content.decode()

    order.refresh_from_db()
    assert order.status == constants.OrderStatus.PAID and order.paid_at is not None
    assert PaymentRecord.objects.filter(order=order, result=constants.PaymentResult.APPROVED).count() == 1
    sku.refresh_from_db()
    assert sku.stock_quantity == 8


# trace: FR-030, FR-034
@pytest.mark.django_db
def test_itc_e2e_003_buyer_cancel_restores_stock(factory, shipping):
    """ITC-E2E-003 注文受付の注文を購入者がキャンセルすると在庫が戻る."""
    _, _, sku_a = _catalog(factory, price=1500, stock=10)
    sku_b = factory.sku(price=800, stock_quantity=5, variant_name="ブルー")
    buyer = factory.buyer(email="cancel.flow@example.test")
    client = api_login(buyer.email)
    client.post("/api/cart/items", {"sku_id": sku_a.id, "quantity": 2})
    client.post("/api/cart/items", {"sku_id": sku_b.id, "quantity": 3})

    order_id = client.post("/api/orders", shipping).json()["order_id"]
    sku_a.refresh_from_db()
    sku_b.refresh_from_db()
    assert (sku_a.stock_quantity, sku_b.stock_quantity) == (8, 2)

    cancelled = client.post(f"/api/orders/{order_id}/cancellation")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == constants.OrderStatus.CANCELLED
    assert cancelled.json()["cancelled_at"] is not None

    sku_a.refresh_from_db()
    sku_b.refresh_from_db()
    assert (sku_a.stock_quantity, sku_b.stock_quantity) == (10, 5)
    assert OrderStatusHistory.objects.filter(order_id=order_id).count() == 2


# trace: FR-031, FR-033, FR-045
@pytest.mark.django_db
def test_itc_e2e_004_admin_cancel_paid_order(factory, shipping):
    """ITC-E2E-004 支払済注文の管理者キャンセルでも決済記録は変化しない (FCN-05)."""
    _, _, sku = _catalog(factory, price=2000, stock=6)
    buyer = factory.buyer(email="admin.cancel@example.test")
    admin = factory.admin()
    client = api_login(buyer.email)
    client.post("/api/cart/items", {"sku_id": sku.id, "quantity": 2})
    order_id = client.post("/api/orders", shipping).json()["order_id"]
    assert client.post(f"/api/orders/{order_id}/payment", {"instruction": "approve"}).status_code == 200

    manager = api_login(admin.email)
    cancelled = manager.post(f"/api/admin/orders/{order_id}/cancellation")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == constants.OrderStatus.CANCELLED

    sku.refresh_from_db()
    assert sku.stock_quantity == 6
    payments = list(PaymentRecord.objects.filter(order_id=order_id))
    assert len(payments) == 1 and payments[0].result == constants.PaymentResult.APPROVED

    buyer_view = client.get(f"/api/orders/{order_id}").json()
    assert buyer_view["status"] == constants.OrderStatus.CANCELLED
    assert buyer_view["paid_at"] is not None
    assert buyer_view["status_history"][-1]["actor_role"] == constants.UserRole.ADMIN


# trace: FR-002, FR-011, FR-040, FR-060
@pytest.mark.django_db
def test_itc_e2e_005_seed_to_catalog_and_login(db, tmp_path, capsys):
    """ITC-E2E-005 初期データ一括投入の結果が認証・商品一覧・在庫単位一覧へ反映される."""
    definition = {
        "users": [
            {"email": "seed.admin@example.test", "password": "SeedAdmin2027", "name": "検証 管理者", "role": "admin"},
            {"email": "seed.buyer@example.test", "password": "SeedBuyer2027", "name": "検証 購入者", "role": "buyer"},
        ],
        "suppliers": [{"supplier_code": "SUP-900", "supplier_name": "架空仕入先"}],
        "categories": [
            {"category_code": "seed-top", "category_name": "検証分類", "sort_order": 10},
            {"category_code": "seed-child", "category_name": "検証小分類", "parent_category_code": "seed-top", "sort_order": 10},
        ],
        "products": [
            {
                "product_code": "SEED-001",
                "product_name": "検証シード商品",
                "is_published": True,
                "category_codes": ["seed-child"],
                "registered_at": "2027-03-01T10:00:00+09:00",
            },
            {
                "product_code": "SEED-002",
                "product_name": "検証非公開商品",
                "is_published": False,
                "category_codes": ["seed-top"],
                "registered_at": "2027-03-02T10:00:00+09:00",
            },
        ],
        "skus": [
            {"sku": "SEED-001-A", "product_code": "SEED-001", "supplier_code": "SUP-900", "variant_name": "A", "price": 1200, "stock_quantity": 7},
            {"sku": "SEED-002-B", "product_code": "SEED-002", "supplier_code": "SUP-900", "variant_name": "B", "price": 2400, "stock_quantity": 3},
        ],
        "coupons": [
            {
                "coupon_code": "SEEDCOUPON",
                "coupon_name": "検証クーポン",
                "discount_type": "fixed",
                "discount_value": 500,
                "min_purchase_amount": 1000,
                "valid_from": "2027-04-01T00:00:00+09:00",
                "valid_to": "2027-12-31T23:59:59+09:00",
            }
        ],
    }
    path = tmp_path / "seed.json"
    path.write_text(json.dumps(definition, ensure_ascii=False), encoding="utf-8")

    call_command("load_initial_data", str(path))
    output = capsys.readouterr().out
    assert "投入件数" in output

    assert User.objects.count() == 2
    assert Product.objects.count() == 2
    assert Sku.objects.count() == 2

    buyer = api_login("seed.buyer@example.test", "SeedBuyer2027")
    assert buyer.get("/api/me").status_code == 200
    manager = api_login("seed.admin@example.test", "SeedAdmin2027")

    products = Api().get("/api/products").json()
    assert [item["product_code"] for item in products["results"]] == ["SEED-001"]

    skus = manager.get("/api/admin/skus").json()
    assert [item["sku"] for item in skus["results"]] == ["SEED-001-A", "SEED-002-B"]


# trace: FR-021, FR-024, FR-030
@pytest.mark.django_db
def test_itc_e2e_006_screen_and_api_same_judgement(factory):
    """ITC-E2E-006 同じ業務ルールの境界を画面と Web API のどちらから操作しても同じ判定になる."""
    _, _, sku = _catalog(factory, price=1000, stock=20)
    coupon = factory.coupon(
        code="MINSPEND", discount_type=constants.DiscountType.FIXED,
        discount_value=500, min_purchase_amount=3000,
    )
    api_buyer = factory.buyer(email="rule.api@example.test")
    screen_buyer = factory.buyer(email="rule.screen@example.test")

    client = api_login(api_buyer.email)
    assert client.post("/api/cart/items", {"sku_id": sku.id, "quantity": 10}).status_code == 200
    over = client.post("/api/cart/items", {"sku_id": sku.id, "quantity": 1})
    assert over.status_code == 409
    assert over.json()["error"]["code"] == "QUANTITY_LIMIT_EXCEEDED"
    assert over.json()["error"]["context"]["max_quantity"] == 10

    screen = screen_login(screen_buyer.email)
    screen.post("/cart/items", {"sku_id": sku.id, "quantity": 10, "return_to": "/cart"})
    screen.post("/cart/items", {"sku_id": sku.id, "quantity": 1, "return_to": "/cart"})
    cart = screen.get("/cart").content.decode()
    assert "10" in cart
    from core.models import CartItem

    assert CartItem.objects.get(cart__buyer=screen_buyer).quantity == 10

    # 最低購入金額3,000円に対し小計2,000円（1,000円×2）
    small = factory.buyer(email="rule.api2@example.test")
    small_client = api_login(small.email)
    small_client.post("/api/cart/items", {"sku_id": sku.id, "quantity": 2})
    refused = small_client.post("/api/cart/coupon", {"coupon_code": coupon.coupon_code})
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "COUPON_MIN_PURCHASE_NOT_MET"
    assert refused.json()["error"]["context"] == {"min_purchase_amount": 3000, "subtotal": 2000}

    screen_small = screen_login(factory.buyer(email="rule.screen2@example.test").email)
    screen_small.post("/cart/items", {"sku_id": sku.id, "quantity": 2, "return_to": "/cart"})
    refused_screen = screen_small.post(
        "/cart/coupon", {"coupon_code": coupon.coupon_code}, follow=True
    )
    content = refused_screen.content.decode()
    assert "3,000円" in content and "2,000円" in content
    assert Cart.objects.get(buyer__email="rule.screen2@example.test").coupon is None


# trace: FR-033, FR-042
@pytest.mark.django_db
def test_itc_e2e_007_order_detail_visibility(factory, shipping):
    """ITC-E2E-007 購入者と管理者で注文詳細の内容が異なる (MSG-04)."""
    _, _, sku = _catalog(factory, price=2500, stock=5)
    buyer = factory.buyer(email="visibility@example.test")
    admin = factory.admin()
    client = api_login(buyer.email)
    client.post("/api/cart/items", {"sku_id": sku.id, "quantity": 2})
    order_id = client.post("/api/orders", shipping).json()["order_id"]
    client.post(f"/api/orders/{order_id}/payment", {"instruction": "approve"})

    buyer_view = client.get(f"/api/orders/{order_id}").json()
    assert "payments" not in buyer_view and "buyer" not in buyer_view
    assert all("actor_user_id" not in entry for entry in buyer_view["status_history"])

    manager = api_login(admin.email)
    admin_view = manager.get(f"/api/admin/orders/{order_id}").json()
    assert admin_view["buyer"]["email"] == buyer.email
    assert admin_view["payments"][0]["result"] == constants.PaymentResult.APPROVED
    assert admin_view["payments"][0]["transaction_reference"].startswith("MOCK-")
    assert admin_view["status_history"][0]["actor_user_id"] == buyer.id
    assert admin_view["can_ship"] is True


# trace: FR-020, FR-022, FR-023, FR-030
@pytest.mark.django_db
def test_itc_e2e_008_ordered_cart_is_closed(factory, shipping):
    """ITC-E2E-008 注文済カートは再利用されず明細も変更できない (ST-CART-02)."""
    _, _, sku = _catalog(factory, price=1000, stock=10)
    buyer = factory.buyer(email="cart.lifecycle@example.test")
    client = api_login(buyer.email)
    item_id = client.post("/api/cart/items", {"sku_id": sku.id, "quantity": 1}).json()["items"][0]["cart_item_id"]
    client.post("/api/orders", shipping)

    fresh = client.get("/api/cart")
    assert fresh.status_code == 200
    assert fresh.json()["items"] == [] and fresh.json()["total_quantity"] == 0
    assert Cart.objects.filter(buyer=buyer, status=constants.CartStatus.ACTIVE).count() == 1
    assert Cart.objects.filter(buyer=buyer, status=constants.CartStatus.ORDERED).count() == 1

    changed = client.patch(f"/api/cart/items/{item_id}", {"quantity": 5})
    removed = client.delete(f"/api/cart/items/{item_id}")
    assert changed.status_code == 404 and changed.json()["error"]["code"] == "NOT_FOUND"
    assert removed.status_code == 404
    from core.models import CartItem

    assert CartItem.objects.get(id=item_id).quantity == 1


# trace: FR-032
@pytest.mark.django_db
def test_itc_e2e_009_order_history_paging(factory):
    """ITC-E2E-009 注文履歴は自分の注文だけを降順・20件/ページで返す (CMN-35)."""
    _, _, sku = _catalog(factory, price=1000, stock=100)
    buyer = factory.buyer(email="history@example.test")
    other = factory.buyer(email="history.other@example.test")
    for _ in range(21):
        factory.order(buyer, lines=[(sku, 1)])
    factory.order(other, lines=[(sku, 1)])

    client = api_login(buyer.email)
    first = client.get("/api/orders").json()
    assert first["page_size"] == 20 and first["total_count"] == 21 and first["total_pages"] == 2
    assert len(first["results"]) == 20

    second = client.get("/api/orders", {"page": 2}).json()
    assert len(second["results"]) == 1

    numbers = [item["order_number"] for item in first["results"] + second["results"]]
    assert numbers == sorted(numbers, reverse=True)  # 注文日時降順・同時刻は注文番号降順
    assert all(Order.objects.get(order_number=number).buyer_id == buyer.id for number in numbers)

    beyond = client.get("/api/orders", {"page": 3})
    assert beyond.status_code == 200 and beyond.json()["results"] == []
