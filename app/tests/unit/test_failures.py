# trace: FR-001, FR-002, FR-003, FR-020, FR-021, FR-022, FR-023, FR-024
# trace: FR-025, FR-031, FR-034, FR-043, FR-044, FR-045, NFR-SC-10
"""Storage failures in the middle of an update (E-001-03, E-002-03,
E-003-02, E-020-03, E-021-07, E-022-07, E-023-04, E-024-10, E-025-03,
E-031-08, E-034-05, E-043-06, E-044-05, E-045-05): the operation ends
with a system error without internal details and every change of that
operation is undone (CMN-21)."""

from __future__ import annotations

import pytest
from django.db import DatabaseError

from accounts import services as account_services
from accounts.models import ApiToken, AuditEvent, AuditLog, User, UserManager
from cart import services as cart_services
from cart.models import Cart, CartItem
from catalog.models import Sku
from orders import services as order_services
from orders.models import Order, OrderStatus, OrderStatusHistory, PaymentRecord
from tests.unit.conftest import PASSWORD


# trace: FR-020
@pytest.fixture(autouse=True)
def _fixed_time(frozen):
    return frozen


# Storage-failure stub shared by the failure tests of FR-001, FR-002,
# FR-003, FR-020 to FR-025, FR-031, FR-034 and FR-043 to FR-045 (the
# FR IDs are traced on the test classes below).  Its message must
# never reach the response (NFR-SC-10).
# trace: NFR-SC-10
def _raise(*args, **kwargs):
    raise DatabaseError("storage failure")


# trace: NFR-SC-10
def _assert_system_error(response):
    assert response.status_code == 500
    body = response.json()["error"]
    assert body["code"] == "INTERNAL_ERROR" and body["details"] == [] and body["context"] == {}
    assert "storage failure" not in response.content.decode()


# trace: FR-001, FR-002, FR-003
@pytest.mark.django_db
class TestAccountFailures:
    def test_registration_failure_registers_nothing(self, api, monkeypatch):
        monkeypatch.setattr(UserManager, "create_user", _raise)
        response = api.post(
            "/api/users",
            {
                "email": "a@example.com",
                "password": "abcd1234",
                "password_confirmation": "abcd1234",
                "name": "a",
            },
            format="json",
        )
        _assert_system_error(response)
        assert User.objects.count() == 0

    def test_login_failure_starts_no_login_state(self, api, buyer, monkeypatch):
        original = account_services.record_audit

        def audit(event_type, *args, **kwargs):
            if event_type == AuditEvent.LOGIN_SUCCESS:
                raise DatabaseError("storage failure")
            return original(event_type, *args, **kwargs)

        monkeypatch.setattr(account_services, "record_audit", audit)
        _assert_system_error(
            api.post(
                "/api/auth/login", {"email": buyer.email, "password": PASSWORD}, format="json"
            )
        )
        assert ApiToken.objects.count() == 0 and AuditLog.objects.count() == 0

    def test_logout_failure_keeps_the_login_state(self, login_api, buyer, monkeypatch):
        client = login_api(buyer)
        with monkeypatch.context() as patch:
            patch.setattr(account_services, "record_audit", _raise)
            _assert_system_error(client.post("/api/auth/logout"))
        assert client.get("/api/auth/me").status_code == 200
        assert not AuditLog.objects.filter(event_type=AuditEvent.LOGOUT).exists()
        assert not AuditLog.objects.filter(event_type=AuditEvent.LOGOUT).exists()


# trace: FR-020, FR-021, FR-022, FR-023, FR-024, FR-025
@pytest.mark.django_db
class TestCartFailures:
    @pytest.fixture
    def client(self, login_api, buyer):
        return login_api(buyer)

    def test_cart_creation_is_undone(self, client, buyer, monkeypatch):
        monkeypatch.setattr(cart_services, "cart_content", _raise)
        _assert_system_error(client.get("/api/cart"))
        assert Cart.objects.count() == 0

    def test_add_is_undone_including_the_new_cart(self, client, catalog, monkeypatch):
        sku = catalog.sku()
        monkeypatch.setattr(cart_services, "cart_content", _raise)
        _assert_system_error(
            client.post("/api/cart/items", {"sku_id": sku.pk, "quantity": 1}, format="json")
        )
        assert Cart.objects.count() == 0 and CartItem.objects.count() == 0

    def test_quantity_change_and_removal_are_undone(self, client, buyer, catalog, monkeypatch):
        cart_services.add_item(buyer, {"sku_id": catalog.sku().pk, "quantity": 1})
        item = CartItem.objects.get()
        monkeypatch.setattr(cart_services, "cart_content", _raise)
        _assert_system_error(
            client.patch(f"/api/cart/items/{item.pk}", {"quantity": 2}, format="json")
        )
        _assert_system_error(client.delete(f"/api/cart/items/{item.pk}"))
        item.refresh_from_db()
        assert item.quantity == 1

    def test_coupon_apply_and_remove_are_undone(self, client, buyer, catalog, monkeypatch):
        catalog.coupon("C1")
        catalog.coupon("C2")
        cart_services.add_item(buyer, {"sku_id": catalog.sku().pk, "quantity": 1})
        with monkeypatch.context() as patch:
            patch.setattr(cart_services, "cart_content", _raise)
            _assert_system_error(
                client.post("/api/cart/coupon", {"coupon_code": "C1"}, format="json")
            )
        assert Cart.objects.get().coupon is None
        cart_services.apply_coupon(buyer, {"coupon_code": "C2"})
        with monkeypatch.context() as patch:
            patch.setattr(cart_services, "cart_content", _raise)
            _assert_system_error(client.delete("/api/cart/coupon"))
        assert Cart.objects.get().coupon.code == "C2"


# trace: FR-031, FR-034, FR-043, FR-044, FR-045
@pytest.mark.django_db
class TestOrderFailures:
    @pytest.fixture
    def order(self, buyer, catalog, place_order):
        return place_order(buyer, [(catalog.sku(stock=5), 2)])

    def _state(self):
        order = Order.objects.get()
        return (
            order.status,
            order.paid_at,
            order.shipped_at,
            order.delivered_at,
            order.cancelled_at,
            order.tracking_number,
            OrderStatusHistory.objects.count(),
            PaymentRecord.objects.count(),
            Sku.objects.get().stock_quantity,
        )

    def test_failure_while_reflecting_an_approval_is_undone(
        self, login_api, buyer, order, monkeypatch
    ):
        before = self._state()
        monkeypatch.setattr(order_services, "_record_history", _raise)
        _assert_system_error(
            login_api(buyer).post(f"/api/orders/{order['order_id']}/payment", {}, format="json")
        )
        assert self._state() == before

    def test_failure_while_recording_a_decline_is_undone(
        self, login_api, buyer, order, monkeypatch
    ):
        before = self._state()
        monkeypatch.setattr(PaymentRecord.objects, "create", _raise)
        _assert_system_error(
            login_api(buyer).post(
                f"/api/orders/{order['order_id']}/payment",
                {"instruction": "decline"},
                format="json",
            )
        )
        assert self._state() == before

    def test_buyer_cancellation_failure_is_undone(self, login_api, buyer, order, monkeypatch):
        before = self._state()
        monkeypatch.setattr(order_services, "_record_history", _raise)
        _assert_system_error(login_api(buyer).post(f"/api/orders/{order['order_id']}/cancel"))
        assert self._state() == before

    @pytest.mark.parametrize(
        "status, path",
        [
            (OrderStatus.PAID, "shipment"),
            (OrderStatus.SHIPPED, "delivery"),
            (OrderStatus.PAID, "cancel"),
            (OrderStatus.CREATED, "cancel"),
        ],
    )
    def test_administrator_update_failures_are_undone(
        self, login_api, admin_user, order, monkeypatch, status, path
    ):
        Order.objects.filter(pk=order["order_id"]).update(status=status)
        before = self._state()
        monkeypatch.setattr(order_services, "_record_history", _raise)
        _assert_system_error(
            login_api(admin_user).post(
                f"/api/admin/orders/{order['order_id']}/{path}", {}, format="json"
            )
        )
        assert self._state() == before
