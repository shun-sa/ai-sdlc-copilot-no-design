# trace: FR-020, FR-021, FR-022, FR-023, FR-024, FR-025, FR-026
# trace: AC-UC-004-001, AC-UC-004-002, AC-UC-004-003, AC-UC-004-004
# trace: AC-UC-004-005, AC-UC-004-006, AC-UC-004-007, AC-UC-004-008
# trace: AC-UC-004-009, AC-UC-004-010, AC-UC-004-011, AC-UC-004-012
# trace: AC-UC-004-013, AC-UC-004-014, AC-UC-004-015, AC-UC-004-016
# trace: AC-UC-004-017, AC-UC-004-018, AC-UC-004-019, AC-UC-004-020
# trace: AC-UC-004-021, AC-UC-004-022, AC-UC-004-027, AC-UC-005-001
# trace: AC-UC-005-005, AC-UC-005-006, AC-UC-005-007, AC-UC-005-008
# trace: AC-UC-005-009, AC-UC-005-010, AC-UC-005-011, AC-UC-005-012
# trace: AC-UC-005-013, AC-UC-005-014, AC-UC-005-015, AC-UC-005-016
# trace: AC-UC-005-017, AC-UC-005-018, AC-UC-005-019, AC-UC-005-020
# trace: AC-UC-005-021, AC-UC-005-022, AC-UC-005-023, AC-UC-005-024
# trace: AC-UC-005-025, AC-UC-005-029, AC-UC-005-030
"""Cart features FR-020〜FR-025 (with the FR-026 amounts) through the
Web API.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from cart import services as cart_services
from cart.models import Cart, CartItem, CartStatus
from catalog.models import DiscountType, Sku
from tests.unit.conftest import BASE_TIME


# trace: FR-024
@pytest.fixture(autouse=True)
def _fixed_time(frozen):
    """Coupons are valid around BASE_TIME; every cart test runs at
    BASE_TIME unless it moves the clock.
    """
    return frozen


# trace: FR-021
def _add(client, sku, quantity):
    sku_id = sku.pk if hasattr(sku, "pk") else sku
    return client.post("/api/cart/items", {"sku_id": sku_id, "quantity": quantity}, format="json")


# trace: FR-024
def _apply(client, code):
    return client.post("/api/cart/coupon", {"coupon_code": code}, format="json")


# trace: FR-020, FR-021, FR-022, FR-023, FR-024, FR-025
def _error(response):
    return response.json()["error"]


# AC: AC-UC-004-017, AC-UC-004-019, AC-UC-004-020, AC-UC-004-021
# AC: AC-UC-004-022
# trace: FR-020, FR-026
@pytest.mark.django_db
class TestCartView:
    def test_buyer_without_cart_gets_exactly_one_empty_cart(self, login_api, buyer):
        client = login_api(buyer)
        response = client.get("/api/cart")
        assert response.status_code == 200
        assert response.json() == {
            "items": [],
            "total_quantity": 0,
            "coupon": None,
            "amounts": {
                "subtotal": 0,
                "discount_amount": 0,
                "discounted_subtotal": 0,
                "shipping_fee": 0,
                "tax": 0,
                "total": 0,
            },
        }
        client.get("/api/cart")
        assert Cart.objects.filter(buyer=buyer, status=CartStatus.ACTIVE).count() == 1

    def test_cart_content_and_amount_breakdown(self, login_api, buyer, catalog):
        client = login_api(buyer)
        product = catalog.product("ノート")
        sku = catalog.sku(product, price=4999, stock=5, spec="A5")
        _add(client, sku, 1)
        body = client.get("/api/cart").json()
        item = body["items"][0]
        assert item == {
            "cart_item_id": CartItem.objects.get().pk,
            "sku_id": sku.pk,
            "sku": sku.sku,
            "product_id": product.pk,
            "product_name": "ノート",
            "spec_name": "A5",
            "unit_price": 4999,
            "unit_price_incl_tax": 5498,
            "quantity": 1,
            "line_total": 4999,
            "stock_quantity": 5,
        }
        assert body["total_quantity"] == 1
        assert body["amounts"] == {
            "subtotal": 4999,
            "discount_amount": 0,
            "discounted_subtotal": 4999,
            "shipping_fee": 500,
            "tax": 549,
            "total": 6048,
        }

    def test_unit_price_is_the_current_price(self, login_api, buyer, catalog):
        client = login_api(buyer)
        sku = catalog.sku(price=1000)
        _add(client, sku, 2)
        Sku.objects.filter(pk=sku.pk).update(price=1200)
        body = client.get("/api/cart").json()
        assert body["items"][0]["unit_price"] == 1200
        assert body["amounts"]["subtotal"] == 2400

    def test_items_are_in_the_order_they_were_added(self, login_api, buyer, catalog, frozen):
        client = login_api(buyer)
        first, second = catalog.sku(code="Z-1"), catalog.sku(code="A-1")
        _add(client, first, 1)
        frozen.advance(seconds=1)
        _add(client, second, 1)
        assert [i["sku"] for i in client.get("/api/cart").json()["items"]] == ["Z-1", "A-1"]

    def test_visitor_is_authentication_error(self, api):
        response = api.get("/api/cart")
        assert response.status_code == 401
        assert _error(response)["code"] == "AUTHENTICATION_REQUIRED"

    def test_admin_is_permission_error_and_no_cart_is_created(self, login_api, admin_user):
        response = login_api(admin_user).get("/api/cart")
        assert response.status_code == 403
        assert _error(response)["code"] == "PERMISSION_DENIED"
        assert Cart.objects.count() == 0


# AC: AC-UC-004-001, AC-UC-004-002, AC-UC-004-003, AC-UC-004-004
# AC: AC-UC-004-007, AC-UC-004-008, AC-UC-004-009, AC-UC-004-010
# AC: AC-UC-004-027
# trace: FR-021
@pytest.mark.django_db
class TestAddItem:
    def test_new_sku_creates_item_and_does_not_reserve_stock(self, login_api, buyer, catalog):
        client = login_api(buyer)
        sku = catalog.sku(stock=10)
        response = _add(client, sku, 3)
        assert response.status_code == 200
        assert response.json()["items"][0]["quantity"] == 3
        assert response.json()["total_quantity"] == 3
        sku.refresh_from_db()
        assert sku.stock_quantity == 10
        assert CartItem.objects.count() == 1

    def test_same_sku_is_combined_up_to_ten(self, login_api, buyer, catalog):
        client = login_api(buyer)
        sku = catalog.sku(stock=20)
        _add(client, sku, 8)
        response = _add(client, sku, 2)
        assert response.status_code == 200
        assert [i["quantity"] for i in response.json()["items"]] == [10]
        assert CartItem.objects.count() == 1

    def test_combined_eleven_is_rejected_and_quantity_stays(self, login_api, buyer, catalog):
        client = login_api(buyer)
        sku = catalog.sku(stock=20)
        _add(client, sku, 8)
        response = _add(client, sku, 3)
        assert response.status_code == 409
        error = _error(response)
        assert error["code"] == "QUANTITY_LIMIT_EXCEEDED"
        assert error["context"] == {
            "sku_id": sku.pk,
            "max_quantity": 10,
            "current_quantity": 8,
            "requested_quantity": 11,
        }
        assert CartItem.objects.get().quantity == 8

    def test_new_item_of_eleven_is_rejected(self, login_api, buyer, catalog):
        client = login_api(buyer)
        sku = catalog.sku(stock=20)
        response = _add(client, sku, 11)
        assert _error(response)["context"] == {
            "sku_id": sku.pk,
            "max_quantity": 10,
            "current_quantity": 0,
            "requested_quantity": 11,
        }
        assert CartItem.objects.count() == 0

    def test_limit_is_counted_per_sku(self, login_api, buyer, catalog):
        client = login_api(buyer)
        product = catalog.product()
        red, blue = catalog.sku(product, stock=20), catalog.sku(product, stock=20)
        assert _add(client, red, 10).status_code == 200
        assert _add(client, blue, 10).status_code == 200
        assert client.get("/api/cart").json()["total_quantity"] == 20

    def test_combined_equal_to_stock_is_accepted(self, login_api, buyer, catalog):
        client = login_api(buyer)
        sku = catalog.sku(stock=5)
        _add(client, sku, 3)
        assert _add(client, sku, 2).status_code == 200

    def test_combined_over_stock_is_insufficient_stock(self, login_api, buyer, catalog):
        client = login_api(buyer)
        sku = catalog.sku(stock=4)
        _add(client, sku, 3)
        response = _add(client, sku, 2)
        assert response.status_code == 409
        error = _error(response)
        assert error["code"] == "INSUFFICIENT_STOCK"
        assert error["context"] == {
            "items": [
                {"sku_id": sku.pk, "sku": sku.sku, "requested_quantity": 5, "stock_quantity": 4}
            ]
        }
        assert CartItem.objects.get().quantity == 3

    def test_stock_zero_is_insufficient_stock(self, login_api, buyer, catalog):
        response = _add(login_api(buyer), catalog.sku(stock=0), 1)
        assert _error(response)["code"] == "INSUFFICIENT_STOCK"

    def test_quantity_limit_is_judged_before_stock(self, login_api, buyer, catalog):
        response = _add(login_api(buyer), catalog.sku(stock=3), 11)
        assert _error(response)["code"] == "QUANTITY_LIMIT_EXCEEDED"

    def test_failed_add_does_not_create_a_cart(self, login_api, buyer, catalog):
        _add(login_api(buyer), catalog.sku(stock=0), 1)
        assert Cart.objects.count() == 0


# AC: AC-UC-004-012, AC-UC-004-013, AC-UC-004-021, AC-UC-004-022
# trace: FR-021
@pytest.mark.django_db
class TestAddItemErrors:
    @pytest.mark.parametrize(
        "payload, fields",
        [
            ({"sku_id": 1, "quantity": 0}, {"quantity"}),
            ({"sku_id": 1, "quantity": -1}, {"quantity"}),
            ({"sku_id": 1, "quantity": "a"}, {"quantity"}),
            ({"sku_id": 1, "quantity": 1.5}, {"quantity"}),
            ({"sku_id": 1}, {"quantity"}),
            ({"sku_id": "x", "quantity": 1}, {"sku_id"}),
            ({"sku_id": " ", "quantity": 1}, {"sku_id"}),
            ({"quantity": 1}, {"sku_id"}),
            ({}, {"sku_id", "quantity"}),
        ],
    )
    def test_input_errors(self, login_api, buyer, payload, fields):
        response = login_api(buyer).post("/api/cart/items", payload, format="json")
        assert response.status_code == 400
        assert {d["field"] for d in _error(response)["details"]} == fields

    def test_input_error_is_reported_before_existence(self, login_api, buyer):
        response = _add(login_api(buyer), 999999, 0)
        assert response.status_code == 400

    @pytest.mark.parametrize("target", ["missing", "unpublished", "negative"])
    def test_missing_or_unpublished_sku_is_not_found(self, login_api, buyer, catalog, target):
        sku = {
            "missing": 999999,
            "unpublished": catalog.sku(catalog.product(published=False)).pk,
            "negative": -1,
        }[target]
        response = _add(login_api(buyer), sku, 1)
        assert response.status_code == 404
        assert _error(response)["code"] == "SKU_NOT_FOUND"
        assert Cart.objects.count() == 0

    def test_visitor_is_authentication_error_before_input_check(self, api):
        response = api.post("/api/cart/items", {"quantity": "bad"}, format="json")
        assert response.status_code == 401

    def test_admin_is_permission_error(self, login_api, admin_user, catalog):
        response = _add(login_api(admin_user), catalog.sku(), 1)
        assert response.status_code == 403
        assert CartItem.objects.count() == 0

    def test_huge_quantity_is_a_business_error_not_a_crash(self, login_api, buyer, catalog):
        body = '{"sku_id": ' + str(catalog.sku().pk) + ', "quantity": ' + "9" * 150 + "}"
        response = login_api(buyer).post(
            "/api/cart/items", data=body, content_type="application/json"
        )
        assert response.status_code == 409
        assert _error(response)["code"] == "QUANTITY_LIMIT_EXCEEDED"


# AC: AC-UC-004-005, AC-UC-004-006, AC-UC-004-011, AC-UC-004-012
# AC: AC-UC-004-014, AC-UC-004-018
# trace: FR-022
@pytest.mark.django_db
class TestChangeQuantity:
    @pytest.fixture
    def setup(self, login_api, buyer, catalog):
        client = login_api(buyer)
        sku = catalog.sku(price=2500, stock=10)
        _add(client, sku, 1)
        return client, sku, CartItem.objects.get()

    def test_change_to_two_and_recalculate(self, setup):
        client, _sku, item = setup
        response = client.patch(f"/api/cart/items/{item.pk}", {"quantity": 2}, format="json")
        assert response.status_code == 200
        body = response.json()
        assert body["items"][0]["quantity"] == 2
        assert body["amounts"] == {
            "subtotal": 5000,
            "discount_amount": 0,
            "discounted_subtotal": 5000,
            "shipping_fee": 0,
            "tax": 500,
            "total": 5500,
        }

    def test_change_to_ten_is_accepted_and_eleven_is_rejected(self, setup):
        client, sku, item = setup
        assert (
            client.patch(f"/api/cart/items/{item.pk}", {"quantity": 10}, format="json").status_code
            == 200
        )
        response = client.patch(f"/api/cart/items/{item.pk}", {"quantity": 11}, format="json")
        assert response.status_code == 409
        assert _error(response)["context"] == {
            "sku_id": sku.pk,
            "max_quantity": 10,
            "current_quantity": 10,
            "requested_quantity": 11,
        }
        item.refresh_from_db()
        assert item.quantity == 10

    def test_decreasing_but_still_over_stock_is_insufficient(self, setup):
        client, sku, item = setup
        CartItem.objects.filter(pk=item.pk).update(quantity=8)
        Sku.objects.filter(pk=sku.pk).update(stock_quantity=5)
        response = client.patch(f"/api/cart/items/{item.pk}", {"quantity": 6}, format="json")
        assert _error(response)["code"] == "INSUFFICIENT_STOCK"
        assert _error(response)["context"]["items"][0]["requested_quantity"] == 6
        assert (
            client.patch(f"/api/cart/items/{item.pk}", {"quantity": 5}, format="json").status_code
            == 200
        )

    def test_same_quantity_is_success(self, setup):
        client, _sku, item = setup
        assert (
            client.patch(f"/api/cart/items/{item.pk}", {"quantity": 1}, format="json").status_code
            == 200
        )

    @pytest.mark.parametrize("quantity", [0, -1, "a", None, 2.5])
    def test_quantity_input_errors_come_before_existence(self, setup, quantity):
        client, _sku, _item = setup
        response = client.patch("/api/cart/items/999999", {"quantity": quantity}, format="json")
        assert response.status_code == 400
        assert [d["field"] for d in _error(response)["details"]] == ["quantity"]

    def test_stock_is_not_changed(self, setup):
        client, sku, item = setup
        client.patch(f"/api/cart/items/{item.pk}", {"quantity": 3}, format="json")
        sku.refresh_from_db()
        assert sku.stock_quantity == 10


# trace: FR-022, FR-023, AC-UC-004-014
@pytest.mark.django_db
class TestCartItemOwnership:
    @pytest.mark.parametrize("case", ["other_buyer", "missing", "unparsable", "ordered_cart"])
    def test_items_outside_the_own_active_cart_are_not_found(
        self, login_api, buyer, buyer2, catalog, place_order, case
    ):
        own = login_api(buyer)
        other = login_api(buyer2)
        sku = catalog.sku(stock=10)
        if case == "other_buyer":
            _add(other, sku, 1)
            target = CartItem.objects.get(cart__buyer=buyer2).pk
        elif case == "ordered_cart":
            place_order(buyer, [(sku, 1)])
            target = CartItem.objects.get(cart__buyer=buyer).pk
        else:
            target = {"missing": "999999", "unparsable": "abc"}[case]
        patched = own.patch(f"/api/cart/items/{target}", {"quantity": 2}, format="json")
        deleted = own.delete(f"/api/cart/items/{target}")
        for response in (patched, deleted):
            assert response.status_code == 404
            assert _error(response)["code"] == "CART_ITEM_NOT_FOUND"
        assert CartItem.objects.filter(quantity=2).count() == 0

    def test_visitor_and_admin(self, api, login_api, admin_user):
        assert api.delete("/api/cart/items/1").status_code == 401
        assert api.patch("/api/cart/items/1", {"quantity": 1}, format="json").status_code == 401
        admin = login_api(admin_user)
        assert admin.delete("/api/cart/items/1").status_code == 403
        assert (
            admin.patch("/api/cart/items/1", {"quantity": "x"}, format="json").status_code == 403
        )


# trace: FR-023, AC-UC-004-015, AC-UC-004-016
@pytest.mark.django_db
class TestRemoveItem:
    def test_remove_recalculates_and_keeps_stock(self, login_api, buyer, catalog):
        client = login_api(buyer)
        keep, drop = catalog.sku(price=1000, stock=5), catalog.sku(price=3000, stock=5)
        _add(client, keep, 1)
        _add(client, drop, 1)
        response = client.delete(f"/api/cart/items/{CartItem.objects.get(sku=drop).pk}")
        assert response.status_code == 200
        assert [i["sku_id"] for i in response.json()["items"]] == [keep.pk]
        assert response.json()["amounts"]["subtotal"] == 1000
        drop.refresh_from_db()
        assert drop.stock_quantity == 5

    def test_removing_all_items_keeps_the_coupon_and_amounts_are_zero(
        self, login_api, buyer, catalog
    ):
        client = login_api(buyer)
        catalog.coupon("SAVE10")
        sku = catalog.sku(price=1000)
        _add(client, sku, 1)
        _apply(client, "SAVE10")
        body = client.delete(f"/api/cart/items/{CartItem.objects.get().pk}").json()
        assert body["items"] == []
        assert set(body["amounts"].values()) == {0}
        assert body["coupon"]["code"] == "SAVE10"
        assert body["coupon"]["applicable"] is False
        assert body["coupon"]["unavailable_reason"] == "cart_empty"
        assert Cart.objects.get().coupon.code == "SAVE10"

    def test_deleted_item_cannot_be_deleted_again(self, login_api, buyer, catalog):
        client = login_api(buyer)
        _add(client, catalog.sku(), 1)
        item_id = CartItem.objects.get().pk
        assert client.delete(f"/api/cart/items/{item_id}").status_code == 200
        assert client.delete(f"/api/cart/items/{item_id}").status_code == 404


# AC: AC-UC-005-001, AC-UC-005-005, AC-UC-005-006, AC-UC-005-007
# AC: AC-UC-005-008, AC-UC-005-009, AC-UC-005-010, AC-UC-005-011
# AC: AC-UC-005-023, AC-UC-005-030
# trace: FR-024
@pytest.mark.django_db
class TestApplyCoupon:
    @pytest.fixture
    def client(self, login_api, buyer, catalog):
        client = login_api(buyer)
        _add(client, catalog.sku(price=1850, stock=10), 3)  # subtotal 5,550
        return client

    def test_percent_coupon_amounts(self, client, catalog):
        coupon = catalog.coupon("SAVE10", DiscountType.PERCENT, 10, name="10%オフ")
        response = _apply(client, "SAVE10")
        assert response.status_code == 200
        body = response.json()
        assert body["amounts"] == {
            "subtotal": 5550,
            "discount_amount": 555,
            "discounted_subtotal": 4995,
            "shipping_fee": 500,
            "tax": 549,
            "total": 6044,
        }
        assert body["coupon"] == {
            "code": "SAVE10",
            "name": "10%オフ",
            "discount_type": "percent",
            "discount_value": 10,
            "min_purchase_amount": 0,
            "valid_from": coupon.valid_from.isoformat(),
            "valid_to": coupon.valid_to.isoformat(),
            "applicable": True,
            "unavailable_reason": None,
        }

    def test_code_is_trimmed_and_upper_cased(self, client, catalog):
        catalog.coupon("SPRING-2027")
        assert _apply(client, "  spring-2027\u3000").status_code == 200

    def test_twenty_character_code_is_valid(self, client, catalog):
        code = "A-" + "9" * 18
        catalog.coupon(code)
        assert _apply(client, code).status_code == 200

    @pytest.mark.parametrize(
        "code", ["A" * 21, "SAVE_10", "SAVE 10", "   ", "", None, 123, "ＳＡＶＥ"]
    )
    def test_format_errors(self, client, code):
        response = client.post(
            "/api/cart/coupon", {} if code is None else {"coupon_code": code}, format="json"
        )
        assert response.status_code == 400
        assert [d["field"] for d in _error(response)["details"]] == ["coupon_code"]

    def test_empty_cart_is_business_error_but_format_is_checked_first(
        self, login_api, buyer2, catalog
    ):
        client = login_api(buyer2)
        catalog.coupon("SAVE10")
        assert _apply(client, "bad code!").status_code == 400
        response = _apply(client, "SAVE10")
        assert response.status_code == 409
        assert _error(response)["code"] == "CART_EMPTY"
        assert Cart.objects.filter(buyer=buyer2).count() == 0

    def test_second_coupon_or_same_coupon_is_already_applied(self, client, catalog):
        catalog.coupon("SAVE10")
        catalog.coupon("OTHER")
        _apply(client, "SAVE10")
        for code in ("OTHER", "SAVE10"):
            response = _apply(client, code)
            assert response.status_code == 409
            assert _error(response)["code"] == "COUPON_ALREADY_APPLIED"
            assert _error(response)["context"] == {"coupon_code": "SAVE10"}
        assert Cart.objects.get().coupon.code == "SAVE10"

    def test_already_applied_is_judged_before_unknown_code(self, client, catalog):
        catalog.coupon("SAVE10")
        _apply(client, "SAVE10")
        assert _error(_apply(client, "NOPE"))["code"] == "COUPON_ALREADY_APPLIED"

    def test_unknown_code(self, client):
        response = _apply(client, "NOPE")
        assert response.status_code == 409
        assert _error(response)["code"] == "COUPON_NOT_FOUND"
        assert Cart.objects.get().coupon is None

    def test_coupon_can_be_used_by_other_buyers_repeatedly(
        self, client, login_api, buyer2, catalog
    ):
        catalog.coupon("SAVE10")
        assert _apply(client, "SAVE10").status_code == 200
        other = login_api(buyer2)
        _add(other, catalog.sku(), 1)
        assert _apply(other, "SAVE10").status_code == 200


# AC: AC-UC-005-012, AC-UC-005-013, AC-UC-005-014, AC-UC-005-015
# AC: AC-UC-005-016, AC-UC-005-017, AC-UC-005-029, AC-UC-005-030
# trace: FR-024
@pytest.mark.django_db
class TestApplyCouponConditions:
    @pytest.fixture
    def client(self, login_api, buyer, catalog):
        client = login_api(buyer)
        _add(client, catalog.sku(price=2999, stock=10), 1)
        return client

    @pytest.mark.parametrize("offset, code", [(-1, "COUPON_NOT_YET_VALID"), (0, None)])
    def test_valid_from_boundary(self, client, catalog, frozen, offset, code):
        catalog.coupon("C1", valid_from=BASE_TIME - timedelta(seconds=offset))
        response = _apply(client, "C1")
        if code:
            assert response.status_code == 409 and _error(response)["code"] == code
            assert set(_error(response)["context"]) == {"valid_from", "valid_to"}
        else:
            assert response.status_code == 200

    @pytest.mark.parametrize("offset, code", [(0, None), (1, "COUPON_EXPIRED")])
    def test_valid_to_boundary(self, client, catalog, frozen, offset, code):
        catalog.coupon("C1", valid_to=BASE_TIME - timedelta(seconds=offset))
        response = _apply(client, "C1")
        if code:
            assert response.status_code == 409 and _error(response)["code"] == code
            assert (
                _error(response)["context"]["valid_to"]
                == (BASE_TIME - timedelta(seconds=1)).isoformat()
            )
        else:
            assert response.status_code == 200

    def test_milliseconds_are_truncated(self, client, catalog, frozen):
        catalog.coupon("C1", valid_to=BASE_TIME)
        frozen.set(BASE_TIME + timedelta(milliseconds=900))
        assert _apply(client, "C1").status_code == 200

    def test_minimum_purchase_boundary(self, client, catalog):
        catalog.coupon("MIN3000", min_purchase=3000)
        response = _apply(client, "MIN3000")
        assert response.status_code == 409
        assert _error(response)["code"] == "COUPON_MINIMUM_NOT_MET"
        assert _error(response)["context"] == {"min_purchase_amount": 3000, "subtotal": 2999}
        catalog.coupon("MIN2999", min_purchase=2999)
        assert _apply(client, "MIN2999").status_code == 200

    def test_period_is_judged_before_minimum(self, client, catalog, frozen):
        catalog.coupon("C1", min_purchase=99999, valid_to=BASE_TIME - timedelta(seconds=1))
        assert _error(_apply(client, "C1"))["code"] == "COUPON_EXPIRED"


# AC: AC-UC-005-018, AC-UC-005-019, AC-UC-005-020, AC-UC-005-021
# AC: AC-UC-005-022, AC-UC-005-024, AC-UC-005-025
# trace: FR-025, FR-026
@pytest.mark.django_db
class TestRemoveCouponAndReevaluation:
    def test_remove_coupon_sets_discount_to_zero(self, login_api, buyer, catalog):
        client = login_api(buyer)
        catalog.coupon("SAVE10")
        _add(client, catalog.sku(price=6000), 1)
        _apply(client, "SAVE10")
        response = client.delete("/api/cart/coupon")
        assert response.status_code == 200
        assert response.json()["coupon"] is None
        assert response.json()["amounts"]["discount_amount"] == 0
        assert response.json()["amounts"]["total"] == 6600

    def test_remove_without_coupon_is_not_an_error(self, login_api, buyer, catalog):
        client = login_api(buyer)
        _add(client, catalog.sku(), 1)
        assert client.delete("/api/cart/coupon").status_code == 200
        assert client.delete("/api/cart/coupon").json()["coupon"] is None

    def test_remove_without_cart_creates_one_empty_cart(self, login_api, buyer):
        response = login_api(buyer).delete("/api/cart/coupon")
        assert response.status_code == 200
        assert Cart.objects.filter(buyer=buyer, status=CartStatus.ACTIVE).count() == 1

    def test_coupon_stays_when_conditions_are_lost_and_recovers(self, login_api, buyer, catalog):
        client = login_api(buyer)
        catalog.coupon("MIN3000", DiscountType.FIXED, 500, min_purchase=3000)
        sku = catalog.sku(price=1500, stock=10)
        _add(client, sku, 2)
        _apply(client, "MIN3000")
        item_id = CartItem.objects.get().pk
        lowered = client.patch(f"/api/cart/items/{item_id}", {"quantity": 1}, format="json").json()
        assert lowered["coupon"]["code"] == "MIN3000"
        assert lowered["coupon"]["applicable"] is False
        assert lowered["coupon"]["unavailable_reason"] == "below_minimum"
        assert lowered["amounts"]["discount_amount"] == 0
        raised = client.patch(f"/api/cart/items/{item_id}", {"quantity": 2}, format="json").json()
        assert raised["coupon"]["applicable"] is True
        assert raised["amounts"]["discount_amount"] == 500

    def test_expired_while_applied_is_shown_as_expired(self, login_api, buyer, catalog, frozen):
        client = login_api(buyer)
        catalog.coupon("C1", valid_to=BASE_TIME + timedelta(hours=1))
        _add(client, catalog.sku(), 1)
        _apply(client, "C1")
        frozen.advance(hours=1, seconds=1)
        body = client.get("/api/cart").json()
        assert body["coupon"]["unavailable_reason"] == "expired"
        assert body["amounts"]["discount_amount"] == 0

    def test_visitor_and_admin(self, api, login_api, admin_user):
        assert api.delete("/api/cart/coupon").status_code == 401
        assert (
            api.post("/api/cart/coupon", {"coupon_code": "x!"}, format="json").status_code == 401
        )
        admin = login_api(admin_user)
        assert admin.delete("/api/cart/coupon").status_code == 403
        assert _apply(admin, "SAVE10").status_code == 403


# trace: FR-021, FR-024
class TestCartHelpers:
    def test_normalize_coupon_code(self):
        assert cart_services.normalize_coupon_code(" ab-1 ") == "AB-1"
        assert cart_services.normalize_coupon_code(1) is None
        assert cart_services.normalize_coupon_code("a" * 21) is None

    def test_discount_label(self):
        assert cart_services.discount_label(DiscountType.FIXED, 1000) == "1,000円引き"
        assert cart_services.discount_label(DiscountType.PERCENT, 10) == "10%引き"
