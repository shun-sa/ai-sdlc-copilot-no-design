# trace: FR-001, FR-030, FR-031, FR-033, FR-034, FR-040, FR-042, FR-043, FR-044, FR-060
# trace: NFR-EN-02, NFR-EN-04, NFR-SC-25
"""Persistence, transaction and environment cases (ITC-DB-001 .. ITC-DB-008).

Expected results: FR-030 事後条件, CMN-21, CMN-26, CMN-38, D-01-02, D-12,
AC-UC-004-019, AC-UC-006-006/015/022, AC-UC-010-008, AC-UC-013-004/006/007 and
NFR-EN-02 / NFR-EN-04 / NFR-SC-25 for the verification environment itself.
"""

import json

import pytest
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.utils import timezone

from conftest import Api, api_login
from core import constants
from core.models import (
    AuditLog,
    Cart,
    Order,
    OrderItem,
    OrderStatusHistory,
    Product,
    ShippingAddress,
    Sku,
    User,
)


# trace: FR-030, FR-033, FR-042
@pytest.mark.django_db
def test_itc_db_001_order_persistence(factory):
    """ITC-DB-001 注文確定で作成したデータが再取得しても一致する (D-10..D-12)."""
    first = factory.sku(price=1200, stock_quantity=10, variant_name="S")
    second = factory.sku(price=800, stock_quantity=10, variant_name="M")
    coupon = factory.coupon(code="PERSIST10", discount_value=10)
    buyer = factory.buyer(email="db.persist@example.test")
    admin = factory.admin(email="db.persist.admin@example.test")
    client = api_login(buyer.email)

    client.post("/api/cart/items", {"sku_id": first.id, "quantity": 2})
    client.post("/api/cart/items", {"sku_id": second.id, "quantity": 1})
    client.post("/api/cart/coupon", {"coupon_code": coupon.coupon_code})

    placed = client.post(
        "/api/orders",
        {
            "recipient_name": "  検証 住所子  ",
            "postal_code": "123-4567",
            "prefecture_code": "13",
            "address1": "検証市検証町1-2-3",
            "address2": "検証ビル101",
            "phone_number": "090-1234-5678",
        },
    )
    assert placed.status_code == 201
    created = placed.json()

    reloaded = client.get(f"/api/orders/{created['order_id']}").json()
    assert reloaded["amounts"] == created["amounts"]
    assert reloaded["items"] == created["items"]
    assert [item["sku_id"] for item in reloaded["items"]] == [first.id, second.id]
    assert [item["unit_price"] for item in reloaded["items"]] == [1200, 800]
    assert reloaded["coupon"]["coupon_code"] == coupon.coupon_code

    address = ShippingAddress.objects.get(order_id=created["order_id"])
    assert address.recipient_name == "検証 住所子"  # CMN-15 前後空白の除去
    assert address.postal_code == "1234567"  # ハイフンを除いた値
    assert address.phone_number == "09012345678"
    assert reloaded["shipping_address"]["prefecture_name"] == "東京都"

    manager = api_login(admin.email)
    admin_view = manager.get(f"/api/admin/orders/{created['order_id']}").json()
    assert admin_view["amounts"] == created["amounts"]
    assert OrderItem.objects.filter(order_id=created["order_id"]).count() == 2
    assert OrderStatusHistory.objects.filter(order_id=created["order_id"]).count() == 1


# trace: FR-030, FR-034, FR-040
@pytest.mark.django_db
def test_itc_db_002_stock_reflection(factory, shipping):
    """ITC-DB-002 在庫の引当・戻しが在庫単位一覧へ反映される (CMN-38, AC-UC-010-008)."""
    sku = factory.sku(price=1000, stock_quantity=10)
    buyer = factory.buyer(email="db.stock@example.test")
    admin = factory.admin(email="db.stock.admin@example.test")
    client = api_login(buyer.email)
    manager = api_login(admin.email)

    def listed_stock():
        results = manager.get("/api/admin/skus", {"sku": sku.sku}).json()["results"]
        return results[0]["stock_quantity"]

    assert listed_stock() == 10

    client.post("/api/cart/items", {"sku_id": sku.id, "quantity": 3})
    order_id = client.post("/api/orders", shipping).json()["order_id"]
    assert listed_stock() == 7

    client.post(f"/api/orders/{order_id}/cancellation")
    assert listed_stock() == 10


# trace: FR-030
@pytest.mark.django_db
def test_itc_db_003_partial_shortage_rollback(factory, shipping):
    """ITC-DB-003 1明細の在庫不足で注文全体が成立しない (CMN-21, AC-UC-006-015/016)."""
    enough = factory.sku(price=1000, stock_quantity=10)
    short = factory.sku(price=2000, stock_quantity=10)
    another = factory.sku(price=500, stock_quantity=10)
    buyer = factory.buyer(email="db.rollback@example.test")
    client = api_login(buyer.email)
    client.post("/api/cart/items", {"sku_id": enough.id, "quantity": 2})
    client.post("/api/cart/items", {"sku_id": short.id, "quantity": 2})
    client.post("/api/cart/items", {"sku_id": another.id, "quantity": 1})

    # 画面表示後に他の購入者が購入した状況（CMN-20: 確定時点の在庫数量で判定する）
    short.stock_quantity = 1
    short.save(update_fields=["stock_quantity"])

    response = client.post("/api/orders", shipping)
    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "OUT_OF_STOCK"
    assert [item["sku_id"] for item in error["context"]["shortages"]] == [short.id]

    for sku, expected in ((enough, 10), (short, 1), (another, 10)):
        sku.refresh_from_db()
        assert sku.stock_quantity == expected
    assert Order.objects.filter(buyer=buyer).count() == 0
    assert Cart.objects.get(buyer=buyer).status == constants.CartStatus.ACTIVE


# trace: FR-030
@pytest.mark.django_db
def test_itc_db_004_system_error_rollback(factory, shipping, monkeypatch, logs):
    """ITC-DB-004 確定処理の途中のシステムエラーで何も変更されない (CMN-21, AC-UC-006-022)."""
    sku = factory.sku(price=1000, stock_quantity=10)
    buyer = factory.buyer(email="db.systemerror@example.test")
    client = api_login(buyer.email)
    client.post("/api/cart/items", {"sku_id": sku.id, "quantity": 2})

    def boom(*args, **kwargs):
        raise RuntimeError("injected failure during order confirmation")

    monkeypatch.setattr("core.services.orders.record_status_change", boom)
    response = client.post("/api/orders", shipping)
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_SERVER_ERROR"

    sku.refresh_from_db()
    assert sku.stock_quantity == 10
    assert Order.objects.filter(buyer=buyer).count() == 0
    assert OrderItem.objects.count() == 0
    assert ShippingAddress.objects.count() == 0
    assert OrderStatusHistory.objects.count() == 0
    cart = Cart.objects.get(buyer=buyer)
    assert cart.status == constants.CartStatus.ACTIVE and cart.items.count() == 1
    assert "injected failure" not in logs.raw()


# trace: FR-001
@pytest.mark.django_db
def test_itc_db_005_email_unique(db):
    """ITC-DB-005 正規化後に同一のメールアドレスは1件しか登録できない (D-01-02)."""
    payload = {
        "email": "db.unique@example.test",
        "password": "Unique2027pass",
        "password_confirm": "Unique2027pass",
        "name": "検証 重複子",
    }
    first = Api().post("/api/members", payload)
    assert first.status_code == 201

    duplicate = Api().post("/api/members", {**payload, "email": "  DB.Unique@Example.TEST "})
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"
    assert User.objects.filter(email="db.unique@example.test").count() == 1
    assert User.objects.count() == 1


# trace: FR-060
@pytest.mark.django_db
def test_itc_db_006_seed_all_or_nothing(factory, tmp_path):
    """ITC-DB-006 違反時は全件投入せず、既存データも削除しない (AC-UC-013-004/006/007)."""
    sku = factory.sku(price=1000, stock_quantity=5)
    buyer = factory.buyer(email="db.seed@example.test")
    factory.order(buyer, lines=[(sku, 1)])
    AuditLog.objects.create(
        occurred_at=timezone.now(),
        event_type=constants.AuditEventType.LOGIN_SUCCESS,
        user=buyer,
        result=constants.AuditResult.SUCCESS,
    )
    users_before = User.objects.count()
    orders_before = Order.objects.count()
    audits_before = AuditLog.objects.count()

    invalid = {
        "suppliers": [{"supplier_code": "SUP-SEED", "supplier_name": "架空仕入先"}],
        "skus": [
            {
                "sku": "SEED-NG-01",
                "product_code": "NO-SUCH-PRODUCT",
                "supplier_code": "SUP-SEED",
                "variant_name": "A",
                "price": 1000,
                "stock_quantity": 1,
            }
        ],
    }
    bad = tmp_path / "invalid.json"
    bad.write_text(json.dumps(invalid, ensure_ascii=False), encoding="utf-8")

    with pytest.raises(CommandError):
        call_command("load_initial_data", str(bad))
    assert Sku.objects.filter(sku="SEED-NG-01").count() == 0
    assert User.objects.count() == users_before and Order.objects.count() == orders_before

    with pytest.raises(CommandError):
        call_command("load_initial_data", str(bad), "--reset")
    assert User.objects.count() == users_before  # 違反時は既存データを削除しない
    assert Order.objects.count() == orders_before

    valid = {
        "users": [
            {"email": "seed.reset@example.test", "password": "SeedReset2027", "name": "検証 初期化子", "role": "buyer"}
        ],
        "suppliers": [{"supplier_code": "SUP-SEED", "supplier_name": "架空仕入先"}],
    }
    good = tmp_path / "valid.json"
    good.write_text(json.dumps(valid, ensure_ascii=False), encoding="utf-8")
    call_command("load_initial_data", str(good), "--reset")

    assert Order.objects.count() == 0  # 監査ログ以外の既存データは削除される
    assert [user.email for user in User.objects.all()] == ["seed.reset@example.test"]
    assert AuditLog.objects.count() >= audits_before  # 監査ログは削除しない


# trace: NFR-EN-02, NFR-EN-04, NFR-SC-25
@pytest.mark.django_db
def test_itc_db_007_environment(factory):
    """ITC-DB-007 結合試験環境が使い捨ての PostgreSQL 16・日本時間・UTF-8 である."""
    assert connection.vendor == "postgresql"
    with connection.cursor() as cursor:
        cursor.execute("SELECT version(), current_setting('server_encoding'), current_database()")
        version, encoding, database = cursor.fetchone()
    assert "PostgreSQL 16" in version
    assert encoding == "UTF8"
    assert database.startswith("test_"), database  # 使い捨ての試験データベース
    assert connection.settings_dict["NAME"].startswith("test_")

    assert settings.TIME_ZONE == "Asia/Tokyo" and settings.USE_TZ is True
    assert settings.DEFAULT_CHARSET == "utf-8"

    sku = factory.sku(price=1000, stock_quantity=1)
    buyer = factory.buyer(email="db.env@example.test")
    order = factory.order(buyer, lines=[(sku, 1)])
    order.refresh_from_db()
    local = timezone.localtime(order.ordered_at)
    assert local.utcoffset().total_seconds() == 9 * 3600  # CMN-29 日本時間


# trace: FR-030, FR-031, FR-043, FR-044
@pytest.mark.django_db
def test_itc_db_008_status_history(factory, shipping):
    """ITC-DB-008 注文状態の全遷移で注文状態履歴が1件ずつ記録される (CMN-26, LOG-07)."""
    sku = factory.sku(price=3000, stock_quantity=5)
    buyer = factory.buyer(email="db.history@example.test")
    admin = factory.admin(email="db.history.admin@example.test")
    client = api_login(buyer.email)
    manager = api_login(admin.email)

    client.post("/api/cart/items", {"sku_id": sku.id, "quantity": 1})
    order_id = client.post("/api/orders", shipping).json()["order_id"]
    client.post(f"/api/orders/{order_id}/payment", {"instruction": "approve"})
    manager.post(f"/api/admin/orders/{order_id}/shipment", {"tracking_number": "TRK-DB-008"})
    manager.post(f"/api/admin/orders/{order_id}/delivery")

    history = list(
        OrderStatusHistory.objects.filter(order_id=order_id).order_by("changed_at", "id")
    )
    assert len(history) == 4
    expected = [
        ("", constants.OrderStatus.CREATED, buyer.id, constants.UserRole.BUYER),
        (constants.OrderStatus.CREATED, constants.OrderStatus.PAID, buyer.id, constants.UserRole.BUYER),
        (constants.OrderStatus.PAID, constants.OrderStatus.SHIPPED, admin.id, constants.UserRole.ADMIN),
        (constants.OrderStatus.SHIPPED, constants.OrderStatus.DELIVERED, admin.id, constants.UserRole.ADMIN),
    ]
    assert [
        (row.from_status, row.to_status, row.actor_id, row.actor_role) for row in history
    ] == expected
    assert all(row.changed_at is not None for row in history)
