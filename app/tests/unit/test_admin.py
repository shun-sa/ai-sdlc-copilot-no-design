# trace: FR-040, FR-041, FR-042, FR-043, FR-044, FR-045, NFR-SC-03
# trace: AC-UC-010-001, AC-UC-010-002, AC-UC-010-003, AC-UC-010-004
# trace: AC-UC-010-005, AC-UC-010-006, AC-UC-010-007, AC-UC-010-008
# trace: AC-UC-010-009, AC-UC-010-010, AC-UC-010-011, AC-UC-011-001
# trace: AC-UC-011-002, AC-UC-011-003, AC-UC-011-004, AC-UC-011-005
# trace: AC-UC-011-006, AC-UC-011-007, AC-UC-011-008, AC-UC-011-009
# trace: AC-UC-011-010, AC-UC-011-012, AC-UC-011-013, AC-UC-011-014
# trace: AC-UC-011-015, AC-UC-011-016, AC-UC-011-017, AC-UC-011-018
# trace: AC-UC-011-019, AC-UC-012-001, AC-UC-012-002, AC-UC-012-004
# trace: AC-UC-012-005, AC-UC-012-006, AC-UC-012-007, AC-UC-012-008
"""Administrator features through the Web API: FR-040 在庫単位一覧,
FR-041 注文一覧検索, FR-042 注文詳細（管理）, FR-043 出荷登録, FR-044
配達完了登録, FR-045 注文キャンセル（管理者）."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from catalog import services as catalog_services
from catalog.models import Sku
from core.clock import JST
from core.errors import ValidationFailed
from orders.models import Order, OrderStatus, OrderStatusHistory, PaymentRecord
from tests.unit.conftest import BASE_TIME


# trace: FR-041
@pytest.fixture(autouse=True)
def _fixed_time(frozen):
    return frozen


# trace: FR-040, FR-041, FR-042, FR-043, FR-044, FR-045
def _error(response):
    return response.json()["error"]


# AC: AC-UC-010-001, AC-UC-010-002, AC-UC-010-003, AC-UC-010-004
# AC: AC-UC-010-005, AC-UC-010-006, AC-UC-010-007, AC-UC-010-008
# trace: FR-040
@pytest.mark.django_db
class TestSkuList:
    def test_all_skus_including_unpublished_in_sku_order(self, login_api, admin_user, catalog):
        hidden = catalog.product("非公開ノート", published=False)
        b = catalog.sku(hidden, price=500, stock=6, spec="B5", code="KC-0102")
        a = catalog.sku(catalog.product("ペン"), price=100, stock=5, spec="黒", code="KC-0101-BL")
        body = login_api(admin_user).get("/api/admin/skus").json()
        assert [r["sku"] for r in body["results"]] == ["KC-0101-BL", "KC-0102"]
        assert body["results"][0] == {
            "sku_id": a.pk,
            "sku": "KC-0101-BL",
            "product_id": a.product_id,
            "product_code": a.product.code,
            "product_name": "ペン",
            "spec_name": "黒",
            "is_published": True,
            "supplier_name": "仕入先A",
            "price": 100,
            "stock_quantity": 5,
            "low_stock": True,
        }
        assert (
            body["results"][1]["is_published"] is False
            and body["results"][1]["low_stock"] is False
        )
        assert (body["page"], body["page_size"], body["total_count"], body["total_pages"]) == (
            1,
            50,
            2,
            1,
        )
        assert b.pk == body["results"][1]["sku_id"]

    def test_sku_prefix_is_case_insensitive(self, login_api, admin_user, catalog):
        catalog.sku(code="KC-0101-BL")
        catalog.sku(code="XKC-01")
        rows = login_api(admin_user).get("/api/admin/skus", {"sku": " kc-01 "}).json()["results"]
        assert [r["sku"] for r in rows] == ["KC-0101-BL"]

    def test_product_name_is_partial_and_case_insensitive(self, login_api, admin_user, catalog):
        catalog.sku(catalog.product("Blue Notebook"))
        catalog.sku(catalog.product("Pen"))
        rows = (
            login_api(admin_user)
            .get("/api/admin/skus", {"product_name": "NOTE"})
            .json()["results"]
        )
        assert [r["product_name"] for r in rows] == ["Blue Notebook"]

    def test_supplier_exact_and_conditions_are_and(self, login_api, admin_user, catalog):
        other = catalog.supplier_row("SUP-02", "仕入先B")
        catalog.sku(catalog.product("Pen"), code="A-1", supplier=other, stock=1)
        catalog.sku(catalog.product("Pen"), code="A-2", stock=1)
        catalog.sku(catalog.product("Pen"), code="A-3", supplier=other, stock=9)
        rows = (
            login_api(admin_user)
            .get(
                "/api/admin/skus",
                {
                    "supplier_id": other.pk,
                    "low_stock_only": "true",
                    "sku": "a-",
                    "product_name": "pen",
                },
            )
            .json()["results"]
        )
        assert [r["sku"] for r in rows] == ["A-1"]

    @pytest.mark.parametrize("value", ["true", " true ", "TRUE"])
    def test_low_stock_only_includes_five_and_excludes_six(
        self, login_api, admin_user, catalog, value
    ):
        for stock in (0, 5, 6):
            catalog.sku(code=f"S-{stock}", stock=stock)
        rows = (
            login_api(admin_user)
            .get("/api/admin/skus", {"low_stock_only": value})
            .json()["results"]
        )
        assert [r["stock_quantity"] for r in rows] == [0, 5]

    @pytest.mark.parametrize("value", ["false", "", None])
    def test_low_stock_not_specified(self, login_api, admin_user, catalog, value):
        for stock in (0, 6):
            catalog.sku(code=f"S-{stock}", stock=stock)
        params = {} if value is None else {"low_stock_only": value}
        assert login_api(admin_user).get("/api/admin/skus", params).json()["total_count"] == 2

    def test_fifty_per_page(self, login_api, admin_user, catalog):
        product = catalog.product()
        for number in range(51):
            catalog.sku(product, code=f"S-{number:03d}")
        client = login_api(admin_user)
        assert len(client.get("/api/admin/skus").json()["results"]) == 50
        assert [
            r["sku"] for r in client.get("/api/admin/skus", {"page": 2}).json()["results"]
        ] == ["S-050"]
        assert client.get("/api/admin/skus", {"page": 3}).json()["results"] == []

    def test_stock_after_order_and_cancellation_is_reflected(
        self, login_api, admin_user, buyer, catalog, place_order
    ):
        sku = catalog.sku(stock=5)
        order = place_order(buyer, [(sku, 2)])
        client = login_api(admin_user)
        assert client.get("/api/admin/skus").json()["results"][0]["stock_quantity"] == 3
        client.post(f"/api/admin/orders/{order['order_id']}/cancel")
        assert client.get("/api/admin/skus").json()["results"][0]["stock_quantity"] == 5


# trace: FR-040, AC-UC-010-009, AC-UC-010-010, AC-UC-010-011
@pytest.mark.django_db
class TestSkuListErrors:
    @pytest.mark.parametrize(
        "params, field",
        [
            ({"sku": "A" * 33}, "sku"),
            ({"product_name": "あ" * 101}, "product_name"),
            ({"supplier_id": "999999"}, "supplier_id"),
            ({"supplier_id": "x"}, "supplier_id"),
            ({"low_stock_only": "yes"}, "low_stock_only"),
            ({"page": "0"}, "page"),
            ({"page": "a"}, "page"),
        ],
    )
    def test_invalid_conditions(self, login_api, admin_user, catalog, params, field):
        response = login_api(admin_user).get("/api/admin/skus", params)
        assert response.status_code == 400
        assert [d["field"] for d in _error(response)["details"]] == [field]

    def test_length_boundaries_are_accepted(self, login_api, admin_user, catalog):
        response = login_api(admin_user).get(
            "/api/admin/skus", {"sku": "A" * 32, "product_name": "あ" * 100}
        )
        assert response.status_code == 200

    def test_all_invalid_conditions_reported(self, login_api, admin_user, catalog):
        response = login_api(admin_user).get(
            "/api/admin/skus",
            {"sku": "A" * 33, "supplier_id": "x", "low_stock_only": "1", "page": "-1"},
        )
        assert {d["field"] for d in _error(response)["details"]} == {
            "sku",
            "supplier_id",
            "low_stock_only",
            "page",
        }

    def test_buyer_and_visitor(self, api, login_api, buyer):
        assert login_api(buyer).get("/api/admin/skus", {"page": "x"}).status_code == 403
        assert api.get("/api/admin/skus").status_code == 401

    def test_service_level_value_types(self, admin_user, catalog):
        errors_params = {"low_stock_only": 3}
        with pytest.raises(ValidationFailed):
            catalog_services.admin_sku_list(admin_user, errors_params)
        assert catalog_services.admin_sku_list(admin_user, {"low_stock_only": True})["filters"][
            "low_stock_only"
        ]
        with pytest.raises(ValidationFailed):
            catalog_services.admin_sku_list(admin_user, {"sku": 5})

    def test_supplier_choices_in_code_order(self, catalog):
        catalog.supplier_row("A-SUP", "先頭")
        assert [s["code"] for s in catalog_services.supplier_choices()] == ["A-SUP", "SUP-01"]


# AC: AC-UC-011-001, AC-UC-011-002, AC-UC-011-003, AC-UC-011-004
# AC: AC-UC-011-006, AC-UC-011-007, AC-UC-011-008
# trace: FR-041
@pytest.mark.django_db
class TestAdminOrderSearch:
    @pytest.fixture
    def orders(self, buyer, buyer2, catalog, place_order, frozen):
        sku = catalog.sku(stock=100, price=1000)
        frozen.set(datetime(2027, 4, 9, 23, 59, 59, tzinfo=JST))
        o1 = place_order(buyer, [(sku, 1)])
        frozen.set(datetime(2027, 4, 10, 0, 0, 0, tzinfo=JST))
        o2 = place_order(buyer2, [(sku, 2)])
        frozen.set(datetime(2027, 4, 30, 23, 59, 59, tzinfo=JST))
        o3 = place_order(buyer, [(sku, 3)])
        frozen.set(datetime(2027, 5, 1, 0, 0, 0, tzinfo=JST))
        o4 = place_order(buyer2, [(sku, 4)])
        Order.objects.filter(pk=o3["order_id"]).update(status=OrderStatus.PAID)
        Order.objects.filter(pk=o4["order_id"]).update(status=OrderStatus.CANCELLED)
        return o1, o2, o3, o4

    @staticmethod
    def _ids(client, params=None, statuses=None):
        query = dict(params or {})
        if statuses is not None:
            query["status"] = statuses
        return [r["order_id"] for r in client.get("/api/admin/orders", query).json()["results"]]

    def test_no_condition_lists_all_newest_first(self, login_api, admin_user, buyer, orders):
        client = login_api(admin_user)
        body = client.get("/api/admin/orders").json()
        assert [r["order_id"] for r in body["results"]] == [
            o["order_id"] for o in reversed(orders)
        ]
        first = body["results"][-1]
        assert first == {
            "order_id": orders[0]["order_id"],
            "order_number": orders[0]["order_number"],
            "ordered_at": "2027-04-09T23:59:59+09:00",
            "buyer_email": buyer.email,
            "buyer_name": buyer.name,
            "status": "created",
            "total": orders[0]["amounts"]["total"],
            "total_quantity": 1,
        }
        assert (body["page_size"], body["total_count"]) == (20, 4)

    def test_order_number_exact_match(self, login_api, admin_user, orders):
        client = login_api(admin_user)
        assert self._ids(client, {"order_number": f" {orders[1]['order_number']} "}) == [
            orders[1]["order_id"]
        ]

    def test_multiple_statuses_duplicates_and_blank_values(self, login_api, admin_user, orders):
        client = login_api(admin_user)
        ids = self._ids(client, statuses=["paid", "cancelled", "paid", ""])
        assert ids == [orders[3]["order_id"], orders[2]["order_id"]]
        assert len(self._ids(client, statuses=[""])) == 4

    def test_date_range_includes_both_days_in_jst(self, login_api, admin_user, orders):
        client = login_api(admin_user)
        ids = self._ids(client, {"ordered_from": "2027-04-10", "ordered_to": "2027-04-30"})
        assert ids == [orders[2]["order_id"], orders[1]["order_id"]]
        assert self._ids(client, {"ordered_from": "2027-04-10", "ordered_to": "2027-04-10"}) == [
            orders[1]["order_id"]
        ]
        assert self._ids(client, {"ordered_from": "  ", "ordered_to": ""}) == [
            o["order_id"] for o in reversed(orders)
        ]

    def test_buyer_email_is_partial_and_case_insensitive(self, login_api, admin_user, orders):
        client = login_api(admin_user)
        assert self._ids(client, {"buyer_email": "BUYER2@"}) == [
            orders[3]["order_id"],
            orders[1]["order_id"],
        ]

    def test_conditions_are_combined_with_and(self, login_api, admin_user, orders):
        client = login_api(admin_user)
        assert self._ids(
            client, {"buyer_email": "buyer1", "ordered_from": "2027-04-10"}, statuses=["paid"]
        ) == [orders[2]["order_id"]]

    def test_twenty_per_page_and_ties_by_order_number(
        self, login_api, admin_user, buyer, catalog, place_order
    ):
        sku = catalog.sku(stock=100)
        created = [place_order(buyer, [(sku, 1)]) for _ in range(21)]
        client = login_api(admin_user)
        page1 = client.get("/api/admin/orders").json()
        assert len(page1["results"]) == 20 and page1["total_pages"] == 2
        assert page1["results"][0]["order_number"] == created[-1]["order_number"]
        assert [
            r["order_number"]
            for r in client.get("/api/admin/orders", {"page": 2}).json()["results"]
        ] == [created[0]["order_number"]]
        assert client.get("/api/admin/orders", {"page": 3}).json()["results"] == []


# trace: FR-041, AC-UC-011-005, AC-UC-011-018, AC-UC-011-019
@pytest.mark.django_db
class TestAdminOrderSearchErrors:
    @pytest.mark.parametrize(
        "params, field",
        [
            ({"order_number": "PO-1234567"}, "order_number"),
            ({"order_number": "po-12345678"}, "order_number"),
            ({"order_number": "PO-123456789"}, "order_number"),
            ({"status": "unknown"}, "status"),
            ({"ordered_from": "2027/04/01"}, "ordered_from"),
            ({"ordered_to": "2027-02-30"}, "ordered_to"),
            ({"ordered_from": "2027-4-1"}, "ordered_from"),
            ({"ordered_from": "2027-04-10", "ordered_to": "2027-04-09"}, "ordered_from"),
            ({"buyer_email": "a" * 255}, "buyer_email"),
            ({"page": "0"}, "page"),
        ],
    )
    def test_invalid_conditions(self, login_api, admin_user, params, field):
        response = login_api(admin_user).get("/api/admin/orders", params)
        assert response.status_code == 400
        assert [d["field"] for d in _error(response)["details"]] == [field]

    def test_email_of_254_characters_is_accepted(self, login_api, admin_user):
        assert (
            login_api(admin_user).get("/api/admin/orders", {"buyer_email": "a" * 254}).status_code
            == 200
        )

    def test_all_errors_reported(self, login_api, admin_user):
        response = login_api(admin_user).get(
            "/api/admin/orders",
            {"order_number": "x", "status": "x", "ordered_to": "x", "page": "x"},
        )
        assert {d["field"] for d in _error(response)["details"]} == {
            "order_number",
            "status",
            "ordered_to",
            "page",
        }

    def test_buyer_and_visitor(self, api, login_api, buyer):
        assert login_api(buyer).get("/api/admin/orders").status_code == 403
        assert api.get("/api/admin/orders").status_code == 401

    def test_non_string_values_from_service(self, admin_user):
        from orders import services as order_services

        with pytest.raises(ValidationFailed):
            order_services.admin_search_orders(admin_user, {"ordered_from": 20270401})
        result = order_services.admin_search_orders(
            admin_user, {"order_number": 5, "buyer_email": None}
        )
        assert result["filters"]["order_number"] == ""


# trace: FR-042, AC-UC-011-009, AC-UC-011-017
@pytest.mark.django_db
class TestAdminOrderDetail:
    def test_detail_adds_buyer_payments_actor_ids_and_operations(
        self, login_api, admin_user, buyer, catalog, place_order, frozen
    ):
        order = place_order(buyer, [(catalog.sku(), 1)])
        buyer_client = login_api(buyer)
        frozen.advance(minutes=1)
        buyer_client.post(
            f"/api/orders/{order['order_id']}/payment", {"instruction": "decline"}, format="json"
        )
        frozen.advance(minutes=1)
        buyer_client.post(f"/api/orders/{order['order_id']}/payment", {}, format="json")
        body = login_api(admin_user).get(f"/api/admin/orders/{order['order_id']}").json()
        assert body["buyer"] == {"user_id": buyer.pk, "email": buyer.email, "name": buyer.name}
        assert [p["result"] for p in body["payments"]] == ["declined", "approved"]
        assert body["payments"][0]["transaction_reference"] is None
        assert body["payments"][1]["transaction_reference"].startswith("MOCK-")
        assert body["payments"][1]["amount"] == order["amounts"]["total"]
        assert [h["actor_user_id"] for h in body["status_history"]] == [buyer.pk, buyer.pk]
        assert (body["can_pay"], body["can_cancel"], body["can_ship"], body["can_deliver"]) == (
            False,
            True,
            True,
            False,
        )

    @pytest.mark.parametrize(
        "status, flags",
        [
            ("created", (True, True, False, False)),
            ("paid", (False, True, True, False)),
            ("shipped", (False, False, False, True)),
            ("delivered", (False, False, False, False)),
            ("cancelled", (False, False, False, False)),
        ],
    )
    def test_operation_flags_by_status(
        self, login_api, admin_user, buyer, catalog, place_order, status, flags
    ):
        order = place_order(buyer, [(catalog.sku(), 1)])
        Order.objects.filter(pk=order["order_id"]).update(status=status)
        body = login_api(admin_user).get(f"/api/admin/orders/{order['order_id']}").json()
        assert (
            body["can_pay"],
            body["can_cancel"],
            body["can_ship"],
            body["can_deliver"],
        ) == flags

    def test_no_payments_gives_empty_list(
        self, login_api, admin_user, buyer, catalog, place_order
    ):
        order = place_order(buyer, [(catalog.sku(), 1)])
        assert (
            login_api(admin_user).get(f"/api/admin/orders/{order['order_id']}").json()["payments"]
            == []
        )

    @pytest.mark.parametrize("target", ["999999", "abc"])
    def test_missing_order_is_not_found(self, login_api, admin_user, target):
        response = login_api(admin_user).get(f"/api/admin/orders/{target}")
        assert response.status_code == 404
        assert _error(response)["code"] == "ORDER_NOT_FOUND"

    def test_buyer_and_visitor(self, api, login_api, buyer, catalog, place_order):
        order = place_order(buyer, [(catalog.sku(), 1)])
        assert login_api(buyer).get(f"/api/admin/orders/{order['order_id']}").status_code == 403
        assert api.get(f"/api/admin/orders/{order['order_id']}").status_code == 401


# AC: AC-UC-011-010, AC-UC-011-012, AC-UC-011-013, AC-UC-011-014
# AC: AC-UC-011-015, AC-UC-011-016, AC-UC-011-017, AC-UC-011-018
# AC: AC-UC-011-019
# trace: FR-043, FR-044
@pytest.mark.django_db
class TestShipAndDeliver:
    @pytest.fixture
    def paid_order(self, buyer, catalog, place_order, login_api):
        order = place_order(buyer, [(catalog.sku(stock=5), 2)])
        login_api(buyer).post(f"/api/orders/{order['order_id']}/payment", {}, format="json")
        return order

    def test_ship_paid_order_with_tracking_number(self, login_api, admin_user, paid_order, frozen):
        client = login_api(admin_user)
        frozen.advance(hours=1)
        stock_before = Sku.objects.get().stock_quantity
        payments_before = PaymentRecord.objects.count()
        response = client.post(
            f"/api/admin/orders/{paid_order['order_id']}/shipment",
            {"tracking_number": " Ab-12345 "},
            format="json",
        )
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "shipped"
        assert body["tracking_number"] == "Ab-12345"
        assert body["shipped_at"] == (BASE_TIME + timedelta(hours=1)).isoformat()
        assert body["delivered_at"] is None and body["cancelled_at"] is None
        assert body["status_history"][-1] == {
            "from_status": "paid",
            "to_status": "shipped",
            "changed_at": body["shipped_at"],
            "actor_role": "admin",
            "actor_user_id": admin_user.pk,
        }
        assert Sku.objects.get().stock_quantity == stock_before
        assert PaymentRecord.objects.count() == payments_before

    @pytest.mark.parametrize(
        "payload",
        [{}, {"tracking_number": ""}, {"tracking_number": "   "}, {"tracking_number": None}],
    )
    def test_tracking_number_can_be_omitted(self, login_api, admin_user, paid_order, payload):
        response = login_api(admin_user).post(
            f"/api/admin/orders/{paid_order['order_id']}/shipment", payload, format="json"
        )
        assert response.status_code == 200
        assert response.json()["tracking_number"] is None

    def test_thirty_characters_accepted(self, login_api, admin_user, paid_order):
        response = login_api(admin_user).post(
            f"/api/admin/orders/{paid_order['order_id']}/shipment",
            {"tracking_number": "A" * 30},
            format="json",
        )
        assert response.status_code == 200

    @pytest.mark.parametrize("tracking", ["A" * 31, "AB_12", "伝票123", "AB 12", 12345])
    def test_invalid_tracking_number_is_checked_before_existence(
        self, login_api, admin_user, tracking
    ):
        response = login_api(admin_user).post(
            "/api/admin/orders/999999/shipment", {"tracking_number": tracking}, format="json"
        )
        assert response.status_code == 400
        assert [d["field"] for d in _error(response)["details"]] == ["tracking_number"]

    @pytest.mark.parametrize("status", ["created", "shipped", "delivered", "cancelled"])
    def test_ship_requires_paid(self, login_api, admin_user, paid_order, status):
        Order.objects.filter(pk=paid_order["order_id"]).update(status=status)
        history = OrderStatusHistory.objects.count()
        response = login_api(admin_user).post(
            f"/api/admin/orders/{paid_order['order_id']}/shipment", {}, format="json"
        )
        assert response.status_code == 409
        assert _error(response)["code"] == "INVALID_ORDER_STATUS"
        assert _error(response)["context"] == {"current_status": status}
        assert OrderStatusHistory.objects.count() == history

    def test_deliver_shipped_order(self, login_api, admin_user, paid_order, frozen):
        client = login_api(admin_user)
        client.post(
            f"/api/admin/orders/{paid_order['order_id']}/shipment",
            {"tracking_number": "T-1"},
            format="json",
        )
        frozen.advance(
            hours=23
        )  # stays within the 24-hour login state of the administrator (CMN-09)
        response = client.post(f"/api/admin/orders/{paid_order['order_id']}/delivery")
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "delivered"
        assert body["delivered_at"] == (BASE_TIME + timedelta(hours=23)).isoformat()
        assert body["tracking_number"] == "T-1"
        assert body["status_history"][-1]["from_status"] == "shipped"
        assert body["status_history"][-1]["actor_role"] == "admin"
        assert (body["can_ship"], body["can_deliver"], body["can_cancel"]) == (False, False, False)

    @pytest.mark.parametrize("status", ["created", "paid", "delivered", "cancelled"])
    def test_deliver_requires_shipped(self, login_api, admin_user, paid_order, status):
        Order.objects.filter(pk=paid_order["order_id"]).update(status=status)
        response = login_api(admin_user).post(
            f"/api/admin/orders/{paid_order['order_id']}/delivery"
        )
        assert response.status_code == 409
        assert _error(response)["context"] == {"current_status": status}

    @pytest.mark.parametrize("path", ["shipment", "delivery"])
    def test_missing_order_buyer_and_visitor(
        self, api, login_api, admin_user, buyer, paid_order, path
    ):
        assert (
            login_api(admin_user)
            .post(f"/api/admin/orders/abc/{path}", {}, format="json")
            .status_code
            == 404
        )
        assert (
            login_api(buyer)
            .post(f"/api/admin/orders/{paid_order['order_id']}/{path}", {}, format="json")
            .status_code
            == 403
        )
        assert (
            api.post(
                f"/api/admin/orders/{paid_order['order_id']}/{path}", {}, format="json"
            ).status_code
            == 401
        )
        assert Order.objects.get().status == OrderStatus.PAID


# AC: AC-UC-012-001, AC-UC-012-002, AC-UC-012-004, AC-UC-012-005
# AC: AC-UC-012-006, AC-UC-012-007, AC-UC-012-008
# trace: FR-045
@pytest.mark.django_db
class TestAdminCancel:
    @pytest.fixture
    def order(self, buyer, catalog, place_order):
        a, b = catalog.sku(stock=8), catalog.sku(stock=2)
        order = place_order(buyer, [(a, 3), (b, 2)])  # stock A 5, B 0 after confirmation
        return order, a, b

    def test_cancel_returns_stock_even_for_unpublished_products(
        self, login_api, admin_user, buyer, order
    ):
        data, a, b = order
        a.product.is_published = False
        a.product.save()
        response = login_api(admin_user).post(f"/api/admin/orders/{data['order_id']}/cancel")
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "cancelled"
        assert body["status_history"][-1]["actor_role"] == "admin"
        assert body["status_history"][-1]["actor_user_id"] == admin_user.pk
        assert list(Sku.objects.order_by("pk").values_list("stock_quantity", flat=True)) == [8, 2]
        buyer_view = login_api(buyer).get(f"/api/orders/{data['order_id']}").json()
        assert buyer_view["status"] == "cancelled"
        assert buyer_view["status_history"][-1]["actor_role"] == "admin"

    def test_cancel_paid_order_keeps_payment_records(self, login_api, admin_user, buyer, order):
        data = order[0]
        login_api(buyer).post(f"/api/orders/{data['order_id']}/payment", {}, format="json")
        paid_at = Order.objects.get().paid_at
        before = list(
            PaymentRecord.objects.values_list("result", "amount", "transaction_reference")
        )
        response = login_api(admin_user).post(f"/api/admin/orders/{data['order_id']}/cancel")
        assert response.status_code == 200
        assert (
            list(PaymentRecord.objects.values_list("result", "amount", "transaction_reference"))
            == before
        )
        assert Order.objects.get().paid_at == paid_at

    @pytest.mark.parametrize("status", ["shipped", "delivered", "cancelled"])
    def test_cannot_cancel_and_stock_stays(self, login_api, admin_user, order, status):
        data = order[0]
        Order.objects.filter(pk=data["order_id"]).update(status=status)
        response = login_api(admin_user).post(f"/api/admin/orders/{data['order_id']}/cancel")
        assert response.status_code == 409
        assert _error(response)["context"] == {"current_status": status}
        assert list(Sku.objects.order_by("pk").values_list("stock_quantity", flat=True)) == [5, 0]

    def test_missing_buyer_and_visitor(self, api, login_api, admin_user, buyer, order):
        data = order[0]
        assert login_api(admin_user).post("/api/admin/orders/999999/cancel").status_code == 404
        assert (
            login_api(buyer).post(f"/api/admin/orders/{data['order_id']}/cancel").status_code
            == 403
        )
        assert api.post(f"/api/admin/orders/{data['order_id']}/cancel").status_code == 401
        assert Order.objects.get().status == OrderStatus.CREATED
