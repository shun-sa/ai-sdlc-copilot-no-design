# trace: FR-030, FR-031, FR-032, FR-033, FR-034, FR-026, IFR-001
# trace: NFR-SC-24, NFR-SC-06, AC-UC-006-001, AC-UC-006-002
# trace: AC-UC-006-003, AC-UC-006-004, AC-UC-006-005, AC-UC-006-006
# trace: AC-UC-006-007, AC-UC-006-008, AC-UC-006-009, AC-UC-006-010
# trace: AC-UC-006-011, AC-UC-006-012, AC-UC-006-013, AC-UC-006-014
# trace: AC-UC-006-015, AC-UC-006-016, AC-UC-006-017, AC-UC-006-018
# trace: AC-UC-006-021, AC-UC-006-022, AC-UC-006-023, AC-UC-006-024
# trace: AC-UC-006-025, AC-UC-006-031, AC-UC-006-032, AC-UC-007-001
# trace: AC-UC-007-003, AC-UC-007-004, AC-UC-007-005, AC-UC-007-006
# trace: AC-UC-007-007, AC-UC-007-008, AC-UC-007-009, AC-UC-007-010
# trace: AC-UC-007-011, AC-UC-007-012, AC-UC-007-014, AC-UC-007-015
# trace: AC-UC-007-016, AC-UC-007-018, AC-UC-008-001, AC-UC-008-002
# trace: AC-UC-008-003, AC-UC-008-004, AC-UC-008-005, AC-UC-008-006
# trace: AC-UC-008-007, AC-UC-008-008, AC-UC-008-009, AC-UC-008-010
# trace: AC-UC-008-011, AC-UC-008-012, AC-UC-008-015, AC-UC-009-001
# trace: AC-UC-009-002, AC-UC-009-005, AC-UC-009-006, AC-UC-009-008
# trace: AC-UC-009-009, AC-UC-009-010
"""Buyer order features: FR-030 注文確定, FR-031 支払（模擬決済）,
FR-032 注文履歴, FR-033 注文詳細, FR-034 キャンセル.
"""

from __future__ import annotations

import logging
import re
from datetime import timedelta

import pytest

from cart import services as cart_services
from cart.models import Cart, CartItem, CartStatus
from catalog.models import DiscountType, Product, Sku
from core import testhooks
from orders import services as order_services
from orders.models import (
    Order,
    OrderNumberCounter,
    OrderStatus,
    OrderStatusHistory,
    PaymentRecord,
    PaymentResult,
)
from payments import gateway
from tests.unit.conftest import BASE_TIME, SHIPPING


# trace: FR-030
@pytest.fixture(autouse=True)
def _fixed_time(frozen):
    return frozen


# trace: FR-030
def _confirm(client, **overrides):
    return client.post("/api/orders", {**SHIPPING, **overrides}, format="json")


# trace: FR-030, FR-031, FR-032, FR-033, FR-034
def _error(response):
    return response.json()["error"]


# trace: FR-030
def _counts():
    return (
        Order.objects.count(),
        OrderStatusHistory.objects.count(),
        list(Sku.objects.order_by("pk").values_list("stock_quantity", flat=True)),
        Cart.objects.filter(status=CartStatus.ACTIVE).count(),
    )


# AC: AC-UC-006-001, AC-UC-006-005, AC-UC-006-006, AC-UC-006-007
# trace: FR-030
@pytest.mark.django_db
class TestPlaceOrderSuccess:
    def test_order_is_created_stock_reserved_and_cart_ordered(self, login_api, buyer, catalog):
        client = login_api(buyer)
        product = catalog.product("ノート")
        first = catalog.sku(product, price=1200, stock=5, spec="A5", code="NOTE-A5")
        second = catalog.sku(catalog.product("ペン"), price=300, stock=3, spec="黒", code="PEN-BK")
        cart_services.add_item(buyer, {"sku_id": first.pk, "quantity": 3})
        cart_services.add_item(buyer, {"sku_id": second.pk, "quantity": 2})
        cart = Cart.objects.get()
        response = _confirm(client)
        assert response.status_code == 201
        body = response.json()
        order = Order.objects.get()
        assert re.fullmatch(r"PO-\d{8}", order.order_number)
        assert body["order_id"] == order.pk and body["order_number"] == order.order_number
        assert body["status"] == "created"
        assert body["ordered_at"] == "2027-04-10T10:00:00+09:00"
        assert (
            body["paid_at"]
            is body["shipped_at"]
            is body["delivered_at"]
            is body["cancelled_at"]
            is None
        )
        assert body["tracking_number"] is None
        assert body["items"] == [
            {
                "sku_id": first.pk,
                "sku": "NOTE-A5",
                "product_name": "ノート",
                "spec_name": "A5",
                "unit_price": 1200,
                "unit_price_incl_tax": 1320,
                "quantity": 3,
                "line_total": 3600,
            },
            {
                "sku_id": second.pk,
                "sku": "PEN-BK",
                "product_name": "ペン",
                "spec_name": "黒",
                "unit_price": 300,
                "unit_price_incl_tax": 330,
                "quantity": 2,
                "line_total": 600,
            },
        ]
        assert body["coupon"] is None
        assert body["amounts"] == {
            "subtotal": 4200,
            "discount_amount": 0,
            "discounted_subtotal": 4200,
            "shipping_fee": 500,
            "tax": 470,
            "total": 5170,
        }
        assert body["status_history"] == [
            {
                "from_status": None,
                "to_status": "created",
                "changed_at": "2027-04-10T10:00:00+09:00",
                "actor_role": "buyer",
            }
        ]
        assert body["can_pay"] is True and body["can_cancel"] is True
        assert "payments" not in body and "buyer" not in body
        first.refresh_from_db()
        second.refresh_from_db()
        assert (first.stock_quantity, second.stock_quantity) == (2, 1)
        assert first.updated_at == BASE_TIME
        cart.refresh_from_db()
        assert cart.status == CartStatus.ORDERED and cart.ordered_at == BASE_TIME
        assert not Cart.objects.filter(buyer=buyer, status=CartStatus.ACTIVE).exists()
        history = OrderStatusHistory.objects.get()
        assert (history.from_status, history.to_status, history.actor_id, history.actor_role) == (
            None,
            "created",
            buyer.pk,
            "buyer",
        )

    def test_shipping_values_are_trimmed_and_hyphens_removed(self, login_api, buyer, catalog):
        client = login_api(buyer)
        cart_services.add_item(buyer, {"sku_id": catalog.sku().pk, "quantity": 1})
        body = _confirm(
            client,
            recipient_name="  山田\u3000花子 ",
            postal_code=" 123-4567 ",
            phone="03-1234-5678",
            address1="\t千代田区1-1 ",
            address2="  ",
        ).json()
        assert body["shipping_address"] == {
            "recipient_name": "山田\u3000花子",
            "postal_code": "1234567",
            "prefecture_code": "13",
            "prefecture_name": "東京都",
            "address1": "千代田区1-1",
            "address2": None,
            "phone": "0312345678",
        }

    def test_upper_bounds_are_accepted(self, login_api, buyer, catalog):
        client = login_api(buyer)
        cart_services.add_item(buyer, {"sku_id": catalog.sku().pk, "quantity": 1})
        response = _confirm(
            client,
            recipient_name="あ" * 50,
            address1="い" * 100,
            address2="う" * 100,
            prefecture_code="47",
            phone="090-1234-5678",
        )
        assert response.status_code == 201
        address = response.json()["shipping_address"]
        assert address["phone"] == "09012345678" and address["prefecture_name"] == "沖縄県"
        assert len(address["address2"]) == 100

    def test_price_is_fixed_at_confirmation(self, login_api, buyer, catalog):
        client = login_api(buyer)
        sku = catalog.sku(price=1000)
        cart_services.add_item(buyer, {"sku_id": sku.pk, "quantity": 2})
        order_id = _confirm(client).json()["order_id"]
        Sku.objects.filter(pk=sku.pk).update(price=5000)
        detail = client.get(f"/api/orders/{order_id}").json()
        assert detail["items"][0]["unit_price"] == 1000
        assert detail["amounts"]["subtotal"] == 2000

    def test_order_numbers_increase_and_counter_is_created_when_missing(
        self, buyer, catalog, place_order
    ):
        OrderNumberCounter.objects.all().delete()
        first = place_order(buyer, [(catalog.sku(), 1)])
        second = place_order(buyer, [(catalog.sku(), 1)])
        assert first["order_number"] < second["order_number"]
        assert int(second["order_number"][3:]) == int(first["order_number"][3:]) + 1


# AC: AC-UC-006-002, AC-UC-006-003, AC-UC-006-004, AC-UC-006-031
# trace: FR-030, FR-026
@pytest.mark.django_db
class TestPlaceOrderAmounts:
    def test_coupon_is_recorded_with_discounted_amounts(self, buyer, catalog, place_order):
        catalog.coupon("SAVE10", DiscountType.PERCENT, 10)
        detail = place_order(buyer, [(catalog.sku(price=1850), 3)], coupon_code="SAVE10")
        assert detail["coupon"] == {
            "code": "SAVE10",
            "discount_type": "percent",
            "discount_value": 10,
        }
        assert detail["amounts"] == {
            "subtotal": 5550,
            "discount_amount": 555,
            "discounted_subtotal": 4995,
            "shipping_fee": 500,
            "tax": 549,
            "total": 6044,
        }
        order = Order.objects.get()
        assert order.coupon.code == "SAVE10"

    def test_discounted_4999_pays_shipping(self, buyer, catalog, place_order):
        catalog.coupon("ONE", DiscountType.FIXED, 1)
        detail = place_order(buyer, [(catalog.sku(price=5000), 1)], coupon_code="ONE")
        assert (detail["amounts"]["discounted_subtotal"], detail["amounts"]["shipping_fee"]) == (
            4999,
            500,
        )

    def test_discounted_5000_has_free_shipping(self, buyer, catalog, place_order):
        catalog.coupon("K1000", DiscountType.FIXED, 1000)
        detail = place_order(buyer, [(catalog.sku(price=3000), 2)], coupon_code="K1000")
        assert detail["amounts"] == {
            "subtotal": 6000,
            "discount_amount": 1000,
            "discounted_subtotal": 5000,
            "shipping_fee": 0,
            "tax": 500,
            "total": 5500,
        }

    def test_confirmation_in_the_same_second_as_valid_to_is_valid(
        self, buyer, catalog, place_order, frozen
    ):
        catalog.coupon("LAST", valid_to=BASE_TIME + timedelta(hours=1))
        cart_services.add_item(buyer, {"sku_id": catalog.sku().pk, "quantity": 1})
        cart_services.apply_coupon(buyer, {"coupon_code": "LAST"})
        frozen.set(BASE_TIME + timedelta(hours=1, milliseconds=900))
        detail = order_services.place_order(buyer, dict(SHIPPING))
        assert detail["coupon"]["code"] == "LAST"
        assert detail["ordered_at"] == (BASE_TIME + timedelta(hours=1)).isoformat()


# AC: AC-UC-006-008, AC-UC-006-009, AC-UC-006-010, AC-UC-006-011
# AC: AC-UC-006-012, AC-UC-006-013, AC-UC-006-024, AC-UC-006-025
# trace: FR-030
@pytest.mark.django_db
class TestPlaceOrderInput:
    @pytest.fixture
    def client(self, login_api, buyer, catalog):
        cart_services.add_item(buyer, {"sku_id": catalog.sku().pk, "quantity": 1})
        return login_api(buyer)

    @pytest.mark.parametrize(
        "field, value",
        [
            ("postal_code", "123456"),
            ("postal_code", "12345678"),
            ("postal_code", "1234-567"),
            ("postal_code", "123 4567"),
            ("postal_code", "〒123-4567"),
            ("postal_code", "１２３４５６７"),
            ("prefecture_code", "00"),
            ("prefecture_code", "48"),
            ("prefecture_code", "1"),
            ("prefecture_code", "東京都"),
            ("phone", "031234567"),
            ("phone", "031234567890"),
            ("phone", "03(1234)5678"),
            ("phone", "+81312345678"),
            ("recipient_name", "あ" * 51),
            ("address1", "い" * 101),
            ("address2", "う" * 101),
            ("recipient_name", "  "),
            ("address1", ""),
            ("address2", 5),
            ("phone", ""),
            ("postal_code", None),
        ],
    )
    def test_invalid_shipping_field(self, client, field, value):
        before = _counts()
        response = _confirm(client, **{field: value})
        assert response.status_code == 400
        assert [d["field"] for d in _error(response)["details"]] == [field]
        assert _counts() == before

    def test_ten_and_eleven_digit_phones_are_accepted(self, client, buyer, catalog):
        assert _confirm(client, phone="0312345678").status_code == 201
        cart_services.add_item(buyer, {"sku_id": catalog.sku().pk, "quantity": 1})
        assert _confirm(client, phone="09012345678").status_code == 201

    def test_all_invalid_fields_are_reported_together(self, client):
        response = client.post("/api/orders", {}, format="json")
        assert {d["field"] for d in _error(response)["details"]} == {
            "recipient_name",
            "postal_code",
            "prefecture_code",
            "address1",
            "phone",
        }

    def test_empty_cart_is_business_error_after_input_check(self, login_api, buyer2):
        client = login_api(buyer2)
        assert _confirm(client, postal_code="x").status_code == 400
        response = _confirm(client)
        assert response.status_code == 409
        assert _error(response)["code"] == "CART_EMPTY"
        assert Cart.objects.filter(buyer=buyer2).count() == 0

    def test_visitor_and_admin(self, api, login_api, admin_user):
        assert _confirm(api).status_code == 401
        response = login_api(admin_user).post("/api/orders", {}, format="json")
        assert response.status_code == 403


# AC: AC-UC-006-014, AC-UC-006-015, AC-UC-006-016, AC-UC-006-017
# AC: AC-UC-006-018, AC-UC-006-021, AC-UC-006-022, AC-UC-006-032
# trace: FR-030
@pytest.mark.django_db
class TestPlaceOrderBusinessRules:
    def test_unpublished_products_are_listed_in_cart_order_and_nothing_changes(
        self, login_api, buyer, catalog
    ):
        client = login_api(buyer)
        a, b, c = catalog.sku(), catalog.sku(), catalog.sku()
        for sku in (a, b, c):
            cart_services.add_item(buyer, {"sku_id": sku.pk, "quantity": 1})
        Product.objects.filter(pk__in=[c.product_id, a.product_id]).update(is_published=False)
        before = _counts()
        response = _confirm(client)
        assert response.status_code == 409
        assert _error(response)["code"] == "PRODUCT_NOT_AVAILABLE"
        assert _error(response)["context"]["sku_ids"] == [a.pk, c.pk]
        assert _counts() == before
        assert CartItem.objects.count() == 3

    def test_item_over_ten_is_rejected(self, login_api, buyer, catalog):
        client = login_api(buyer)
        a, b = catalog.sku(stock=50), catalog.sku(stock=50)
        cart_services.add_item(buyer, {"sku_id": a.pk, "quantity": 1})
        cart_services.add_item(buyer, {"sku_id": b.pk, "quantity": 1})
        CartItem.objects.update(quantity=12)
        response = _confirm(client)
        assert _error(response)["code"] == "QUANTITY_LIMIT_EXCEEDED"
        assert _error(response)["context"] == {
            "sku_id": a.pk,
            "max_quantity": 10,
            "current_quantity": 12,
            "requested_quantity": 12,
        }
        assert Order.objects.count() == 0

    def test_all_shortages_are_reported_and_no_stock_is_reserved(self, login_api, buyer, catalog):
        client = login_api(buyer)
        a, b, c = catalog.sku(stock=5), catalog.sku(stock=5), catalog.sku(stock=5)
        cart_services.add_item(buyer, {"sku_id": a.pk, "quantity": 3})
        cart_services.add_item(buyer, {"sku_id": b.pk, "quantity": 2})
        cart_services.add_item(buyer, {"sku_id": c.pk, "quantity": 4})
        Sku.objects.filter(pk=b.pk).update(stock_quantity=1)
        Sku.objects.filter(pk=c.pk).update(stock_quantity=0)
        response = _confirm(client)
        assert response.status_code == 409
        assert _error(response)["code"] == "INSUFFICIENT_STOCK"
        assert _error(response)["context"]["items"] == [
            {"sku_id": b.pk, "sku": b.sku, "requested_quantity": 2, "stock_quantity": 1},
            {"sku_id": c.pk, "sku": c.sku, "requested_quantity": 4, "stock_quantity": 0},
        ]
        assert list(Sku.objects.order_by("pk").values_list("stock_quantity", flat=True)) == [
            5,
            1,
            0,
        ]
        assert Order.objects.count() == 0

    @pytest.mark.parametrize(
        "valid_from, valid_to, code",
        [
            (
                BASE_TIME + timedelta(seconds=1),
                BASE_TIME + timedelta(days=1),
                "COUPON_NOT_YET_VALID",
            ),
            (BASE_TIME - timedelta(days=1), BASE_TIME - timedelta(seconds=1), "COUPON_EXPIRED"),
        ],
    )
    def test_coupon_outside_its_period_blocks_confirmation(
        self, login_api, buyer, catalog, frozen, valid_from, valid_to, code
    ):
        client = login_api(buyer)
        coupon = catalog.coupon("C1")
        cart_services.add_item(buyer, {"sku_id": catalog.sku().pk, "quantity": 1})
        cart_services.apply_coupon(buyer, {"coupon_code": "C1"})
        coupon.valid_from, coupon.valid_to = valid_from, valid_to
        coupon.save()
        before = _counts()
        response = _confirm(client)
        assert response.status_code == 409
        assert _error(response)["code"] == code
        assert _counts() == before
        assert Cart.objects.get(status=CartStatus.ACTIVE).coupon_id == coupon.pk

    def test_coupon_minimum_is_rechecked_with_current_prices(self, login_api, buyer, catalog):
        client = login_api(buyer)
        catalog.coupon("MIN3000", min_purchase=3000)
        sku = catalog.sku(price=3000)
        cart_services.add_item(buyer, {"sku_id": sku.pk, "quantity": 1})
        cart_services.apply_coupon(buyer, {"coupon_code": "MIN3000"})
        Sku.objects.filter(pk=sku.pk).update(price=2999)
        response = _confirm(client)
        assert _error(response)["code"] == "COUPON_MINIMUM_NOT_MET"
        assert _error(response)["context"] == {"min_purchase_amount": 3000, "subtotal": 2999}
        assert Order.objects.count() == 0
        Sku.objects.filter(pk=sku.pk).update(price=3000)
        assert _confirm(client).status_code == 201

    def test_check_order_is_unpublished_then_coupon_then_stock(self, login_api, buyer, catalog):
        client = login_api(buyer)
        coupon = catalog.coupon("C1")
        sku = catalog.sku(stock=5)
        cart_services.add_item(buyer, {"sku_id": sku.pk, "quantity": 2})
        cart_services.apply_coupon(buyer, {"coupon_code": "C1"})
        Sku.objects.filter(pk=sku.pk).update(stock_quantity=0)
        coupon.valid_to = BASE_TIME - timedelta(seconds=1)
        coupon.save()
        Product.objects.filter(pk=sku.product_id).update(is_published=False)
        assert _error(_confirm(client))["code"] == "PRODUCT_NOT_AVAILABLE"
        Product.objects.filter(pk=sku.product_id).update(is_published=True)
        assert _error(_confirm(client))["code"] == "COUPON_EXPIRED"
        coupon.valid_to = BASE_TIME + timedelta(days=1)
        coupon.save()
        assert _error(_confirm(client))["code"] == "INSUFFICIENT_STOCK"

    def test_second_submission_of_the_same_cart_is_cart_empty(self, login_api, buyer, catalog):
        client = login_api(buyer)
        cart_services.add_item(buyer, {"sku_id": catalog.sku().pk, "quantity": 1})
        assert _confirm(client).status_code == 201
        response = _confirm(client)
        assert response.status_code == 409 and _error(response)["code"] == "CART_EMPTY"
        assert Order.objects.count() == 1

    def test_storage_failure_during_confirmation_changes_nothing(
        self, login_api, buyer, catalog, settings
    ):
        client = login_api(buyer)
        cart_services.add_item(buyer, {"sku_id": catalog.sku(stock=5).pk, "quantity": 2})
        settings.MC_TEST_HOOKS_ENABLED = True
        testhooks.set_state(testhooks.FAILURE, {"order_placement": True})
        before = _counts()
        response = _confirm(client)
        assert response.status_code == 500
        assert _error(response) == {
            "code": "INTERNAL_ERROR",
            "message": _error(response)["message"],
            "details": [],
            "context": {},
        }
        assert "Traceback" not in response.content.decode()
        assert _counts() == before
        assert CartItem.objects.get().quantity == 2

    def test_logs_contain_no_shipping_or_email(self, login_api, buyer, catalog, caplog):
        client = login_api(buyer)
        cart_services.add_item(buyer, {"sku_id": catalog.sku().pk, "quantity": 1})
        with caplog.at_level(logging.INFO):
            _confirm(
                client, recipient_name="秘密 太郎", address1="秘密区1-2-3", phone="09098765432"
            )
        text = " ".join(str(getattr(r, "fields", r.getMessage())) for r in caplog.records)
        for value in (
            "秘密 太郎",
            "秘密区1-2-3",
            "09098765432",
            buyer.email,
            SHIPPING["postal_code"],
        ):
            assert value not in text


# AC: AC-UC-007-001, AC-UC-007-003, AC-UC-007-004, AC-UC-007-005
# AC: AC-UC-007-014, AC-UC-007-015, AC-UC-007-016
# trace: FR-031, IFR-001, NFR-SC-24
@pytest.mark.django_db
class TestPayment:
    @pytest.fixture
    def order(self, buyer, catalog, place_order):
        return place_order(buyer, [(catalog.sku(price=1000, stock=5), 2)])

    def test_approval_marks_the_order_paid(self, login_api, buyer, order, frozen):
        client = login_api(buyer)
        frozen.advance(minutes=5)
        response = client.post(
            f"/api/orders/{order['order_id']}/payment", {"instruction": "approve"}, format="json"
        )
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "paid"
        assert body["paid_at"] == (BASE_TIME + timedelta(minutes=5)).isoformat()
        assert body["can_pay"] is False and body["can_cancel"] is True
        assert body["status_history"][-1] == {
            "from_status": "created",
            "to_status": "paid",
            "changed_at": body["paid_at"],
            "actor_role": "buyer",
        }
        assert "payments" not in body
        record = PaymentRecord.objects.get()
        assert record.result == PaymentResult.APPROVED
        assert record.amount == Order.objects.get().total
        assert re.fullmatch(r"MOCK-[A-Za-z0-9]{16}", record.transaction_reference)
        assert Sku.objects.get().stock_quantity == 3

    @pytest.mark.parametrize(
        "payload", [{}, {"instruction": ""}, {"instruction": None}, {"instruction": " approve "}]
    )
    def test_omitted_instruction_is_approval(self, login_api, buyer, order, payload):
        response = login_api(buyer).post(
            f"/api/orders/{order['order_id']}/payment", payload, format="json"
        )
        assert response.status_code == 200
        assert response.json()["status"] == "paid"

    def test_decline_keeps_the_order_and_records_the_result_then_retry_succeeds(
        self, login_api, buyer, order
    ):
        client = login_api(buyer)
        response = client.post(
            f"/api/orders/{order['order_id']}/payment", {"instruction": "decline"}, format="json"
        )
        assert response.status_code == 409
        assert _error(response)["code"] == "PAYMENT_DECLINED"
        stored = Order.objects.get()
        assert stored.status == OrderStatus.CREATED and stored.paid_at is None
        record = PaymentRecord.objects.get()
        assert (record.result, record.transaction_reference, record.amount) == (
            PaymentResult.DECLINED,
            None,
            stored.total,
        )
        assert record.processed_at == BASE_TIME
        assert OrderStatusHistory.objects.count() == 1
        retry = client.post(
            f"/api/orders/{order['order_id']}/payment", {"instruction": "approve"}, format="json"
        )
        assert retry.status_code == 200
        assert list(PaymentRecord.objects.order_by("pk").values_list("result", flat=True)) == [
            "declined",
            "approved",
        ]

    @pytest.mark.parametrize("mode", ["unreachable", "invalid_result", "missing_reference"])
    def test_payment_service_errors_keep_the_order_created(
        self, login_api, buyer, order, settings, mode
    ):
        settings.MC_TEST_HOOKS_ENABLED = True
        testhooks.set_state(testhooks.PAYMENT_MOCK, {"mode": mode, "delay_seconds": 0})
        response = login_api(buyer).post(
            f"/api/orders/{order['order_id']}/payment", {}, format="json"
        )
        assert response.status_code == 502
        assert _error(response)["code"] == "PAYMENT_SERVICE_ERROR"
        assert Order.objects.get().status == OrderStatus.CREATED
        record = PaymentRecord.objects.get()
        assert (record.result, record.transaction_reference, record.processed_at) == (
            PaymentResult.ERROR,
            None,
            BASE_TIME,
        )
        assert OrderStatusHistory.objects.count() == 1

    def test_request_carries_only_order_number_amount_currency_and_instruction(
        self, monkeypatch, login_api, buyer, order
    ):
        sent = []

        def fake(request):
            sent.append(request)
            return gateway.PaymentOutcome(gateway.DECLINED, None, BASE_TIME)

        monkeypatch.setattr(gateway, "request_payment", fake)
        login_api(buyer).post(
            f"/api/orders/{order['order_id']}/payment", {"instruction": "decline"}, format="json"
        )
        assert sent == [
            gateway.PaymentRequest(
                order_number=order["order_number"],
                amount=order["amounts"]["total"],
                currency="JPY",
                instruction="decline",
            )
        ]


# AC: AC-UC-007-006, AC-UC-007-007, AC-UC-007-008, AC-UC-007-009
# AC: AC-UC-007-010, AC-UC-007-011, AC-UC-007-012, AC-UC-007-018
# trace: FR-031
@pytest.mark.django_db
class TestPaymentRejections:
    @pytest.fixture
    def order(self, buyer, catalog, place_order):
        return place_order(buyer, [(catalog.sku(), 1)])

    @pytest.mark.parametrize("status", ["paid", "shipped", "delivered", "cancelled"])
    def test_only_created_orders_can_be_paid(self, login_api, buyer, order, monkeypatch, status):
        Order.objects.filter(pk=order["order_id"]).update(status=status)
        monkeypatch.setattr(
            gateway, "request_payment", lambda request: pytest.fail("must not send")
        )
        response = login_api(buyer).post(
            f"/api/orders/{order['order_id']}/payment", {}, format="json"
        )
        assert response.status_code == 409
        assert _error(response)["code"] == "INVALID_ORDER_STATUS"
        assert _error(response)["context"] == {"current_status": status}
        assert PaymentRecord.objects.count() == 0

    @pytest.mark.parametrize("instruction", ["approved", "APPROVE", "ok", 1, True])
    def test_invalid_instruction(self, login_api, buyer, order, instruction):
        response = login_api(buyer).post(
            f"/api/orders/{order['order_id']}/payment", {"instruction": instruction}, format="json"
        )
        assert response.status_code == 400
        assert [d["field"] for d in _error(response)["details"]] == ["instruction"]
        assert PaymentRecord.objects.count() == 0

    def test_input_check_comes_before_ownership(self, login_api, buyer2, order):
        response = login_api(buyer2).post(
            f"/api/orders/{order['order_id']}/payment", {"instruction": "x"}, format="json"
        )
        assert response.status_code == 400

    @pytest.mark.parametrize("target", ["other", "999999", "abc", "0"])
    def test_other_or_missing_order_is_not_found(self, login_api, buyer2, order, target):
        order_id = order["order_id"] if target == "other" else target
        response = login_api(buyer2).post(f"/api/orders/{order_id}/payment", {}, format="json")
        assert response.status_code == 404
        assert _error(response)["code"] == "ORDER_NOT_FOUND"
        assert PaymentRecord.objects.count() == 0

    def test_visitor_and_admin(self, api, login_api, admin_user, order):
        assert (
            api.post(f"/api/orders/{order['order_id']}/payment", {}, format="json").status_code
            == 401
        )
        assert (
            login_api(admin_user)
            .post(f"/api/orders/{order['order_id']}/payment", {"instruction": "x"}, format="json")
            .status_code
            == 403
        )

    def test_after_cancellation_payment_is_invalid_status(self, login_api, buyer, order):
        client = login_api(buyer)
        client.post(f"/api/orders/{order['order_id']}/cancel")
        response = client.post(f"/api/orders/{order['order_id']}/payment", {}, format="json")
        assert _error(response)["code"] == "INVALID_ORDER_STATUS"


# AC: AC-UC-008-001, AC-UC-008-002, AC-UC-008-003, AC-UC-008-004
# AC: AC-UC-008-005, AC-UC-008-011, AC-UC-008-012
# trace: FR-032
@pytest.mark.django_db
class TestOrderHistory:
    def test_only_own_orders_newest_first_with_fields(
        self, login_api, buyer, buyer2, catalog, place_order, frozen
    ):
        sku = catalog.sku(price=1000, stock=50)
        older = place_order(buyer, [(sku, 2)])
        place_order(buyer2, [(sku, 1)])
        frozen.advance(hours=1)
        newer = place_order(buyer, [(sku, 3)])
        body = login_api(buyer).get("/api/orders").json()
        assert [r["order_id"] for r in body["results"]] == [newer["order_id"], older["order_id"]]
        assert body["results"][0] == {
            "order_id": newer["order_id"],
            "order_number": newer["order_number"],
            "ordered_at": newer["ordered_at"],
            "status": "created",
            "total": newer["amounts"]["total"],
            "total_quantity": 3,
        }
        assert (body["page"], body["page_size"], body["total_count"], body["total_pages"]) == (
            1,
            20,
            2,
            1,
        )

    def test_same_time_orders_are_by_order_number_descending(
        self, login_api, buyer, catalog, place_order
    ):
        sku = catalog.sku(stock=50)
        first = place_order(buyer, [(sku, 1)])
        second = place_order(buyer, [(sku, 1)])
        numbers = [
            r["order_number"] for r in login_api(buyer).get("/api/orders").json()["results"]
        ]
        assert numbers == [second["order_number"], first["order_number"]]

    def test_twenty_per_page_and_beyond_is_empty(self, login_api, buyer, catalog, place_order):
        sku = catalog.sku(stock=100)
        for _ in range(21):
            place_order(buyer, [(sku, 1)])
        client = login_api(buyer)
        assert len(client.get("/api/orders").json()["results"]) == 20
        assert len(client.get("/api/orders", {"page": 2}).json()["results"]) == 1
        beyond = client.get("/api/orders", {"page": 3})
        assert beyond.status_code == 200 and beyond.json()["results"] == []

    def test_no_orders(self, login_api, buyer):
        assert login_api(buyer).get("/api/orders").json() == {
            "results": [],
            "page": 1,
            "page_size": 20,
            "total_count": 0,
            "total_pages": 0,
        }

    @pytest.mark.parametrize("page", ["0", "-1", "x", "1.5"])
    def test_invalid_page(self, login_api, buyer, page):
        response = login_api(buyer).get("/api/orders", {"page": page})
        assert response.status_code == 400
        assert [d["field"] for d in _error(response)["details"]] == ["page"]

    def test_visitor_and_admin(self, api, login_api, admin_user):
        assert api.get("/api/orders").status_code == 401
        assert login_api(admin_user).get("/api/orders").status_code == 403


# AC: AC-UC-008-006, AC-UC-008-007, AC-UC-008-008, AC-UC-008-009
# AC: AC-UC-008-010, AC-UC-008-011, AC-UC-008-015
# trace: FR-033
@pytest.mark.django_db
class TestOrderDetail:
    def test_detail_history_is_ascending_and_hides_payments_and_actor_ids(
        self, login_api, buyer, catalog, place_order, frozen
    ):
        client = login_api(buyer)
        order = place_order(buyer, [(catalog.sku(), 1)])
        frozen.advance(minutes=1)
        client.post(f"/api/orders/{order['order_id']}/payment", {}, format="json")
        frozen.advance(minutes=1)
        client.post(f"/api/orders/{order['order_id']}/cancel")
        body = client.get(f"/api/orders/{order['order_id']}").json()
        assert [(h["from_status"], h["to_status"]) for h in body["status_history"]] == [
            (None, "created"),
            ("created", "paid"),
            ("paid", "cancelled"),
        ]
        assert all(
            set(h) == {"from_status", "to_status", "changed_at", "actor_role"}
            for h in body["status_history"]
        )
        assert "payments" not in body and "MOCK-" not in str(body)
        assert body["cancelled_at"] == (BASE_TIME + timedelta(minutes=2)).isoformat()

    @pytest.mark.parametrize(
        "status, can_pay, can_cancel",
        [
            ("created", True, True),
            ("paid", False, True),
            ("shipped", False, False),
            ("delivered", False, False),
            ("cancelled", False, False),
        ],
    )
    def test_pay_and_cancel_availability(
        self, login_api, buyer, catalog, place_order, status, can_pay, can_cancel
    ):
        order = place_order(buyer, [(catalog.sku(), 1)])
        Order.objects.filter(pk=order["order_id"]).update(status=status)
        body = login_api(buyer).get(f"/api/orders/{order['order_id']}").json()
        assert (body["status"], body["can_pay"], body["can_cancel"]) == (
            status,
            can_pay,
            can_cancel,
        )

    def test_items_keep_the_cart_order(self, login_api, buyer, catalog, place_order, frozen):
        z, a = catalog.sku(code="Z-9"), catalog.sku(code="A-1")
        cart_services.add_item(buyer, {"sku_id": z.pk, "quantity": 1})
        frozen.advance(seconds=1)
        order = place_order(buyer, [(a, 1)])
        assert [
            i["sku"]
            for i in login_api(buyer).get(f"/api/orders/{order['order_id']}").json()["items"]
        ] == ["Z-9", "A-1"]

    @pytest.mark.parametrize("target", ["other", "999999", "abc"])
    def test_other_or_missing_order_is_not_found(
        self, login_api, buyer, buyer2, catalog, place_order, target
    ):
        order = place_order(buyer, [(catalog.sku(), 1)])
        order_id = order["order_id"] if target == "other" else target
        response = login_api(buyer2).get(f"/api/orders/{order_id}")
        assert response.status_code == 404
        assert _error(response)["code"] == "ORDER_NOT_FOUND"

    def test_visitor_and_admin(self, api, login_api, admin_user):
        assert api.get("/api/orders/1").status_code == 401
        assert login_api(admin_user).get("/api/orders/1").status_code == 403


# AC: AC-UC-009-001, AC-UC-009-002, AC-UC-009-005, AC-UC-009-006
# AC: AC-UC-009-008, AC-UC-009-009, AC-UC-009-010
# trace: FR-034
@pytest.mark.django_db
class TestCancelOrder:
    @pytest.fixture
    def setup(self, buyer, catalog, place_order):
        a, b = catalog.sku(stock=5), catalog.sku(stock=1)
        order = place_order(buyer, [(a, 3), (b, 1)])
        Sku.objects.filter(pk=a.pk).update(stock_quantity=2)  # A 2, B 0 before cancellation
        return order, a, b

    def test_cancel_created_order_returns_stock_once(self, login_api, buyer, setup, frozen):
        order, a, b = setup
        frozen.advance(minutes=3)
        response = login_api(buyer).post(f"/api/orders/{order['order_id']}/cancel")
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "cancelled"
        assert body["cancelled_at"] == (BASE_TIME + timedelta(minutes=3)).isoformat()
        assert body["can_pay"] is False and body["can_cancel"] is False
        assert body["status_history"][-1]["from_status"] == "created"
        assert body["status_history"][-1]["actor_role"] == "buyer"
        a.refresh_from_db()
        b.refresh_from_db()
        assert (a.stock_quantity, b.stock_quantity) == (5, 1)
        assert a.updated_at == BASE_TIME + timedelta(minutes=3)

    def test_cancel_paid_order_keeps_payment_records(self, login_api, buyer, setup):
        order = setup[0]
        client = login_api(buyer)
        client.post(f"/api/orders/{order['order_id']}/payment", {}, format="json")
        before = list(
            PaymentRecord.objects.values_list("result", "amount", "transaction_reference")
        )
        response = client.post(f"/api/orders/{order['order_id']}/cancel")
        assert response.status_code == 200
        assert response.json()["status_history"][-1]["from_status"] == "paid"
        assert (
            list(PaymentRecord.objects.values_list("result", "amount", "transaction_reference"))
            == before
        )

    @pytest.mark.parametrize("status", ["shipped", "delivered", "cancelled"])
    def test_cannot_cancel_and_stock_is_not_returned(self, login_api, buyer, setup, status):
        order, a, b = setup
        Order.objects.filter(pk=order["order_id"]).update(status=status)
        response = login_api(buyer).post(f"/api/orders/{order['order_id']}/cancel")
        assert response.status_code == 409
        assert _error(response)["code"] == "INVALID_ORDER_STATUS"
        assert _error(response)["context"] == {"current_status": status}
        assert list(Sku.objects.order_by("pk").values_list("stock_quantity", flat=True)) == [2, 0]

    def test_second_cancellation_does_not_return_stock_twice(self, login_api, buyer, setup):
        order = setup[0]
        client = login_api(buyer)
        assert client.post(f"/api/orders/{order['order_id']}/cancel").status_code == 200
        assert client.post(f"/api/orders/{order['order_id']}/cancel").status_code == 409
        assert list(Sku.objects.order_by("pk").values_list("stock_quantity", flat=True)) == [5, 1]
        assert OrderStatusHistory.objects.filter(to_status="cancelled").count() == 1

    @pytest.mark.parametrize("target", ["other", "999999", "abc"])
    def test_other_or_missing_order_is_not_found(self, login_api, buyer2, setup, target):
        order_id = setup[0]["order_id"] if target == "other" else target
        response = login_api(buyer2).post(f"/api/orders/{order_id}/cancel")
        assert response.status_code == 404
        assert Order.objects.get().status == OrderStatus.CREATED

    def test_visitor_and_admin(self, api, login_api, admin_user, setup):
        order_id = setup[0]["order_id"]
        assert api.post(f"/api/orders/{order_id}/cancel").status_code == 401
        assert login_api(admin_user).post(f"/api/orders/{order_id}/cancel").status_code == 403
        assert Order.objects.get().status == OrderStatus.CREATED
