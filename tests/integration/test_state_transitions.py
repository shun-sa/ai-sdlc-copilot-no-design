# trace: FR-030, FR-031, FR-033, FR-034, FR-043, FR-044, FR-045
"""Order state transition integration cases (ITC-STATE-001 .. ITC-STATE-006).

Expected results: 8.1 状態遷移表 (ST-PO-01..ST-PO-06), the rule that a
transition outside the table is a business error (ERR-02) that changes nothing,
CMN-26 and AC-UC-007-006/007/018, AC-UC-008-008, AC-UC-009-005/006,
AC-UC-011-014/016, AC-UC-012-005.
"""

import pytest

from conftest import api_login, screen_login
from core import constants
from core.models import OrderStatusHistory, PaymentRecord


# trace: FR-030
def _states(factory, buyer, sku):
    """One order per status (注文受付/支払済/出荷済/配達完了/キャンセル済)."""
    return {
        status: factory.order(buyer, lines=[(sku, 1)], status=status)
        for status in (
            constants.OrderStatus.CREATED,
            constants.OrderStatus.PAID,
            constants.OrderStatus.SHIPPED,
            constants.OrderStatus.DELIVERED,
            constants.OrderStatus.CANCELLED,
        )
    }


# trace: FR-030, FR-031, FR-043, FR-044
@pytest.mark.django_db
def test_itc_state_001_valid_chain(factory, shipping):
    """ITC-STATE-001 注文受付→支払済→出荷済→配達完了 と操作可否の変化."""
    sku = factory.sku(price=3000, stock_quantity=10)
    buyer = factory.buyer(email="state.chain@example.test")
    admin = factory.admin(email="state.chain.admin@example.test")
    client = api_login(buyer.email)
    manager = api_login(admin.email)
    client.post("/api/cart/items", {"sku_id": sku.id, "quantity": 1})
    created = client.post("/api/orders", shipping).json()
    order_id = created["order_id"]
    assert created["can_pay"] is True and created["can_cancel"] is True
    assert manager.get(f"/api/admin/orders/{order_id}").json()["can_ship"] is False

    paid = client.post(f"/api/orders/{order_id}/payment", {"instruction": "approve"}).json()
    assert paid["status"] == constants.OrderStatus.PAID
    assert paid["can_pay"] is False and paid["can_cancel"] is True
    admin_view = manager.get(f"/api/admin/orders/{order_id}").json()
    assert admin_view["can_ship"] is True and admin_view["can_deliver"] is False

    shipped = manager.post(f"/api/admin/orders/{order_id}/shipment", {"tracking_number": "TRK-1"}).json()
    assert shipped["status"] == constants.OrderStatus.SHIPPED
    assert shipped["can_cancel"] is False and shipped["can_deliver"] is True

    delivered = manager.post(f"/api/admin/orders/{order_id}/delivery").json()
    assert delivered["status"] == constants.OrderStatus.DELIVERED
    assert delivered["can_pay"] is False and delivered["can_cancel"] is False
    assert delivered["can_ship"] is False and delivered["can_deliver"] is False
    assert delivered["delivered_at"] is not None

    history = list(
        OrderStatusHistory.objects.filter(order_id=order_id)
        .order_by("changed_at", "id")
        .values_list("from_status", "to_status")
    )
    assert history == [
        ("", constants.OrderStatus.CREATED),
        (constants.OrderStatus.CREATED, constants.OrderStatus.PAID),
        (constants.OrderStatus.PAID, constants.OrderStatus.SHIPPED),
        (constants.OrderStatus.SHIPPED, constants.OrderStatus.DELIVERED),
    ]


# trace: FR-031
@pytest.mark.django_db
def test_itc_state_002_invalid_payment(factory):
    """ITC-STATE-002 注文受付以外への支払は状態不正となり何も変更しない (ST-PO-02)."""
    sku = factory.sku(price=1000, stock_quantity=10)
    buyer = factory.buyer(email="state.pay@example.test")
    orders = _states(factory, buyer, sku)
    client = api_login(buyer.email)
    sku.refresh_from_db()
    stock_before = sku.stock_quantity

    for status in (
        constants.OrderStatus.PAID,
        constants.OrderStatus.SHIPPED,
        constants.OrderStatus.DELIVERED,
        constants.OrderStatus.CANCELLED,
    ):
        order = orders[status]
        response = client.post(f"/api/orders/{order.id}/payment", {"instruction": "approve"})
        assert response.status_code == 409
        error = response.json()["error"]
        assert error["code"] == "ORDER_STATE_INVALID"
        assert error["context"]["order_status"] == status
        order.refresh_from_db()
        assert order.status == status and order.paid_at is None
        assert PaymentRecord.objects.filter(order=order).count() == 0
        assert OrderStatusHistory.objects.filter(order=order).count() == 1

    sku.refresh_from_db()
    assert sku.stock_quantity == stock_before


# trace: FR-043, FR-044
@pytest.mark.django_db
def test_itc_state_003_invalid_shipment_delivery(factory):
    """ITC-STATE-003 出荷登録は支払済のみ、配達完了登録は出荷済のみ (ST-PO-05, ST-PO-06)."""
    sku = factory.sku(price=1000, stock_quantity=10)
    buyer = factory.buyer(email="state.ship@example.test")
    admin = factory.admin(email="state.ship.admin@example.test")
    orders = _states(factory, buyer, sku)
    manager = api_login(admin.email)

    for status in (
        constants.OrderStatus.CREATED,
        constants.OrderStatus.SHIPPED,
        constants.OrderStatus.DELIVERED,
        constants.OrderStatus.CANCELLED,
    ):
        order = orders[status]
        response = manager.post(
            f"/api/admin/orders/{order.id}/shipment", {"tracking_number": "TRK-9"}
        )
        assert response.status_code == 409
        assert response.json()["error"]["context"]["order_status"] == status
        order.refresh_from_db()
        assert order.status == status and order.tracking_number == ""
        assert OrderStatusHistory.objects.filter(order=order).count() == 1

    for status in (
        constants.OrderStatus.CREATED,
        constants.OrderStatus.PAID,
        constants.OrderStatus.DELIVERED,
        constants.OrderStatus.CANCELLED,
    ):
        order = orders[status]
        response = manager.post(f"/api/admin/orders/{order.id}/delivery")
        assert response.status_code == 409
        order.refresh_from_db()
        assert order.status == status and order.delivered_at is None

    assert manager.post(
        f"/api/admin/orders/{orders[constants.OrderStatus.PAID].id}/shipment", {}
    ).status_code == 200
    assert manager.post(
        f"/api/admin/orders/{orders[constants.OrderStatus.SHIPPED].id}/delivery"
    ).status_code == 200


# trace: FR-034, FR-045
@pytest.mark.django_db
def test_itc_state_004_cancel_guard(factory):
    """ITC-STATE-004 キャンセル可能な状態と在庫戻しが1回だけであること (ST-PO-03, ST-PO-04)."""
    sku = factory.sku(price=1000, stock_quantity=10)
    buyer = factory.buyer(email="state.cancel@example.test")
    orders = _states(factory, buyer, sku)
    client = api_login(buyer.email)
    sku.refresh_from_db()
    stock_before = sku.stock_quantity

    assert client.post(f"/api/orders/{orders[constants.OrderStatus.CREATED].id}/cancellation").status_code == 200
    assert client.post(f"/api/orders/{orders[constants.OrderStatus.PAID].id}/cancellation").status_code == 200
    sku.refresh_from_db()
    assert sku.stock_quantity == stock_before + 2  # 明細数量1の注文を2件キャンセル

    for status in (
        constants.OrderStatus.SHIPPED,
        constants.OrderStatus.DELIVERED,
        constants.OrderStatus.CANCELLED,
    ):
        order = orders[status]
        response = client.post(f"/api/orders/{order.id}/cancellation")
        assert response.status_code == 409
        assert response.json()["error"]["context"]["order_status"] == status
        order.refresh_from_db()
        assert order.status == status

    repeated = client.post(f"/api/orders/{orders[constants.OrderStatus.CREATED].id}/cancellation")
    assert repeated.status_code == 409
    sku.refresh_from_db()
    assert sku.stock_quantity == stock_before + 2  # 在庫は2回戻らない


# trace: FR-031, FR-034
@pytest.mark.django_db
def test_itc_state_005_cancel_then_pay(factory):
    """ITC-STATE-005 キャンセル後の支払は状態不正、支払後のキャンセルは成功する."""
    sku = factory.sku(price=1000, stock_quantity=10)
    buyer = factory.buyer(email="state.order@example.test")
    first = factory.order(buyer, lines=[(sku, 1)])
    second = factory.order(buyer, lines=[(sku, 1)])
    client = api_login(buyer.email)

    assert client.post(f"/api/orders/{first.id}/cancellation").status_code == 200
    blocked = client.post(f"/api/orders/{first.id}/payment", {"instruction": "approve"})
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "ORDER_STATE_INVALID"
    assert PaymentRecord.objects.filter(order=first).count() == 0

    assert client.post(f"/api/orders/{second.id}/payment", {"instruction": "approve"}).status_code == 200
    cancelled = client.post(f"/api/orders/{second.id}/cancellation")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == constants.OrderStatus.CANCELLED
    payments = list(PaymentRecord.objects.filter(order=second))
    assert len(payments) == 1 and payments[0].result == constants.PaymentResult.APPROVED


# trace: FR-033, FR-034
@pytest.mark.django_db
def test_itc_state_006_screen_operations(factory):
    """ITC-STATE-006 画面に表示される操作が注文状態と一致する (AC-UC-008-008, MSG-01)."""
    sku = factory.sku(price=1000, stock_quantity=10)
    buyer = factory.buyer(email="state.screen@example.test")
    orders = _states(factory, buyer, sku)
    screen = screen_login(buyer.email)

    created = screen.get(f"/orders/{orders[constants.OrderStatus.CREATED].id}").content.decode()
    assert "支払う" in created and "キャンセルする" in created

    paid = screen.get(f"/orders/{orders[constants.OrderStatus.PAID].id}").content.decode()
    assert "支払う" not in paid and "キャンセルする" in paid

    shipped_order = orders[constants.OrderStatus.SHIPPED]
    shipped = screen.get(f"/orders/{shipped_order.id}").content.decode()
    assert "支払う" not in shipped and "キャンセルする" not in shipped

    forced = screen.post(f"/orders/{shipped_order.id}/cancel", follow=True)
    content = forced.content.decode()
    assert "キャンセルできません" in content and "出荷済" in content
    shipped_order.refresh_from_db()
    assert shipped_order.status == constants.OrderStatus.SHIPPED
