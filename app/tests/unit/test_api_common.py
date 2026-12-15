# trace: NFR-SC-10, NFR-SC-04, NFR-SC-03, NFR-OM-06, NFR-OM-18
# trace: NFR-OM-01, NFR-SC-06, FR-011, FR-021
"""Cross-cutting Web API behaviour: the error format and status mapping
(ERR-01..08, NFR-SC-10), input hardening (NFR-SC-04), request
correlation and access logs (NFR-OM-18, NFR-OM-01, NFR-SC-06) and the
NFR-OM-06 test-support endpoints."""

from __future__ import annotations

import logging
import re

import pytest
from django.http import Http404
from rest_framework import exceptions as drf_exceptions

from api import errors as api_errors
from cart.models import CartItem
from catalog import services as catalog_services
from core import testhooks
from core.errors import BusinessError


# trace: NFR-SC-10
def _error(response):
    return response.json()["error"]


# trace: NFR-SC-10, NFR-SC-04
@pytest.mark.django_db
class TestErrorResponses:
    def test_unknown_api_path_is_json_not_found(self, api):
        response = api.get("/api/no/such/resource")
        assert response.status_code == 404
        assert response.json() == {
            "error": {
                "code": "RESOURCE_NOT_FOUND",
                "message": "指定した対象が見つかりません。",
                "details": [],
                "context": {},
            }
        }

    def test_malformed_json_body_is_input_error(self, api):
        response = api.post("/api/users", data="{bad json", content_type="application/json")
        assert response.status_code == 400
        assert _error(response)["details"] == [
            {"field": "body", "reason": "要求本文を JSON として解釈できません。"}
        ]

    def test_non_json_media_type_is_input_error(self, api):
        response = api.post("/api/users", data="email=a", content_type="text/plain")
        assert response.status_code == 400
        assert _error(response)["details"][0]["field"] == "body"

    def test_method_not_allowed(self, api):
        response = api.get("/api/users")
        assert response.status_code == 405
        assert _error(response)["code"] == "METHOD_NOT_ALLOWED"

    def test_unexpected_failure_is_500_without_internal_details(self, api, monkeypatch, caplog):
        def boom():
            raise RuntimeError("SELECT * FROM mc_user WHERE password='x' /srv/app/secret.py")

        monkeypatch.setattr(catalog_services, "category_tree", boom)
        with caplog.at_level(logging.ERROR):
            response = api.get("/api/categories")
        assert response.status_code == 500
        assert _error(response)["code"] == "INTERNAL_ERROR"
        text = response.content.decode()
        for leaked in ("SELECT", "Traceback", "secret.py", "RuntimeError", "django"):
            assert leaked not in text
        logged = [
            r.fields
            for r in caplog.records
            if hasattr(r, "fields") and r.fields.get("event") == "system_error"
        ]
        assert logged and logged[0]["exception_type"] == "RuntimeError"
        assert "SELECT" not in str(logged)

    @pytest.mark.parametrize(
        "exc, status, code",
        [
            (drf_exceptions.NotAuthenticated(), 401, "AUTHENTICATION_REQUIRED"),
            (drf_exceptions.AuthenticationFailed(), 401, "AUTHENTICATION_REQUIRED"),
            (drf_exceptions.PermissionDenied(), 403, "PERMISSION_DENIED"),
            (drf_exceptions.NotFound(), 404, "RESOURCE_NOT_FOUND"),
            (Http404(), 404, "RESOURCE_NOT_FOUND"),
            (drf_exceptions.Throttled(), 429, "REQUEST_ERROR"),
            (BusinessError(code="CART_EMPTY"), 409, "CART_EMPTY"),
        ],
    )
    def test_exception_mapping(self, exc, status, code):
        response = api_errors.exception_handler(exc, {})
        assert response.status_code == status
        assert response.data["error"]["code"] == code

    def test_json_helpers(self, rf):
        assert api_errors.json_not_found(rf.get("/api/x")).status_code == 404
        assert api_errors.json_system_error(rf.get("/api/x")).status_code == 500


# trace: NFR-SC-04, NFR-SC-10, FR-011, FR-021
@pytest.mark.django_db
class TestInputHardening:
    def test_sql_like_keyword_is_an_ordinary_search(self, api, catalog):
        catalog.sku(catalog.product("通常商品"))
        response = api.get("/api/products", {"keyword": "' OR 1=1 --"})
        assert response.status_code == 200
        assert response.json()["total_count"] == 0

    def test_sql_like_identifier_is_not_found(self, api):
        assert api.get("/api/products/1%20OR%201=1").status_code == 404

    def test_huge_integer_literal_in_json_is_handled(self, login_api, buyer):
        body = '{"sku_id": %s, "quantity": 1}' % ("1" * 5000)
        response = login_api(buyer).post(
            "/api/cart/items", data=body, content_type="application/json"
        )
        # an integer identifier without a matching SKU is E-021-04 (not
        # found), never a system error
        assert response.status_code == 404
        assert _error(response)["code"] == "SKU_NOT_FOUND"

    def test_deeply_nested_json_body_is_an_input_error(self, login_api, buyer):
        """SEC-IMP-006 regression: a structurally deep but syntactically
        valid JSON body is an input error (400), never a system error
        (NFR-SC-04 validation of every external input, ERR-01)."""
        depth = 5000
        body = '{"sku_id": ' + "[" * depth + "]" * depth + ', "quantity": 1}'
        response = login_api(buyer).post(
            "/api/cart/items", data=body, content_type="application/json"
        )
        assert response.status_code == 400
        assert _error(response)["code"] == "VALIDATION_ERROR"

    @pytest.mark.parametrize("opening, closing", [("[", "]"), ('{"x": ', "}")])
    def test_deeply_nested_json_body_changes_nothing_and_reveals_no_internals(
        self, login_api, buyer, catalog, opening, closing
    ):
        """UT-DEF-001 regression: a deep (array or object) body on
        FR-021 is an input error naming the body item (ERR-01),
        registers nothing in the cart, reveals no internal detail
        (NFR-SC-10) and the API stays usable."""
        sku = catalog.sku(catalog.product("通常商品"), stock=5)
        client = login_api(buyer)
        depth = 5000
        body = '{"sku_id": ' + opening * depth + "1" + closing * depth + ', "quantity": 1}'
        response = client.post("/api/cart/items", data=body, content_type="application/json")
        assert response.status_code == 400
        error = _error(response)
        assert error["code"] == "VALIDATION_ERROR"
        assert [detail["field"] for detail in error["details"]] == ["body"]
        assert CartItem.objects.count() == 0
        text = response.content.decode()
        for leaked in ("Recursion", "recursion", "Traceback", "nesting", "maximum", "parsers.py"):
            assert leaked not in text
        follow_up = client.post(
            "/api/cart/items", {"sku_id": sku.pk, "quantity": 1}, format="json"
        )
        assert (
            follow_up.status_code == 200
        )  # FR-021 success status (provided constraints: 201 only for FR-001/FR-030)
        assert CartItem.objects.get().quantity == 1

    def test_json_array_body_is_rejected(self, login_api, buyer):
        response = login_api(buyer).post("/api/cart/items", [1, 2], format="json")
        assert response.status_code == 400
        assert _error(response)["details"][0]["field"] == "body"


# trace: NFR-OM-18, NFR-OM-01, NFR-SC-06
@pytest.mark.django_db
class TestRequestCorrelationAndAccessLog:
    def test_incoming_request_id_is_propagated(self, api):
        response = api.get("/api/categories", HTTP_X_REQUEST_ID="abc-123")
        assert response["X-Request-ID"] == "abc-123"

    @pytest.mark.parametrize("incoming", [None, "has space", "x" * 129, "日本語"])
    def test_missing_or_invalid_request_id_is_generated(self, api, incoming):
        headers = {"HTTP_X_REQUEST_ID": incoming} if incoming else {}
        response = api.get("/api/categories", **headers)
        assert re.fullmatch(r"[0-9a-f]{32}", response["X-Request-ID"])

    def test_access_log_has_required_fields_and_no_query_string(self, login_api, buyer, caplog):
        client = login_api(buyer)
        with caplog.at_level(logging.INFO, logger="minicommerce.access"):
            response = client.get("/api/products?keyword=secret-value", HTTP_X_REQUEST_ID="rid-1")
        access = [
            r.fields for r in caplog.records if getattr(r, "fields", {}).get("event") == "access"
        ][-1]
        assert (
            access["method"] == "GET"
            and access["path"] == "/api/products"
            and access["status"] == 200
        )
        assert access["user_id"] == buyer.pk and access["duration_ms"] >= 0
        assert "secret-value" not in str(access)
        assert response["X-Request-ID"] == "rid-1"

    def test_server_errors_are_logged_as_warning(self, api, monkeypatch, caplog):
        monkeypatch.setattr(catalog_services, "category_tree", lambda: 1 / 0)
        with caplog.at_level(logging.INFO, logger="minicommerce.access"):
            api.get("/api/categories")
        access = [r for r in caplog.records if getattr(r, "fields", {}).get("event") == "access"][
            -1
        ]
        assert access.levelno == logging.WARNING


# trace: NFR-OM-06
@pytest.mark.django_db
class TestTestSupportEndpoints:
    @pytest.mark.parametrize("path", ["clock", "payment-mock", "failures", "state"])
    def test_not_available_unless_enabled(self, api, path):
        assert api.get(f"/api/test-support/{path}").status_code == 404
        assert api.delete(f"/api/test-support/{path}").status_code == 404

    def test_not_available_in_production_even_if_enabled(self, api, settings):
        settings.MC_TEST_HOOKS_ENABLED = True
        settings.MC_ENVIRONMENT = "production"
        assert (
            api.put(
                "/api/test-support/clock", {"now": "2027-04-01T00:00:00+09:00"}, format="json"
            ).status_code
            == 404
        )

    def test_clock_can_be_fixed_with_sub_second_precision_and_cleared(self, api, settings):
        settings.MC_TEST_HOOKS_ENABLED = True
        response = api.put(
            "/api/test-support/clock", {"now": "2027-04-30T23:59:59.900+09:00"}, format="json"
        )
        assert response.status_code == 200
        assert response.json()["now"] == "2027-04-30T23:59:59.900000+09:00"
        assert response.json()["clock"] == {"fixed": "2027-04-30T23:59:59.900+09:00"}
        assert api.get("/api/test-support/clock").json()["clock"] is not None
        assert api.delete("/api/test-support/clock").json()["clock"] is None

    @pytest.mark.parametrize("body", [{"now": "yesterday"}, {"now": 5}, {}, []])
    def test_clock_input_errors(self, api, settings, body):
        settings.MC_TEST_HOOKS_ENABLED = True
        response = api.put("/api/test-support/clock", body, format="json")
        assert response.status_code == 400

    def test_payment_mock_state(self, api, settings):
        settings.MC_TEST_HOOKS_ENABLED = True
        response = api.put(
            "/api/test-support/payment-mock",
            {"mode": "unreachable", "delay_seconds": 12},
            format="json",
        )
        assert response.json()["payment_mock"] == {"mode": "unreachable", "delay_seconds": 12}
        assert testhooks.payment_mock_config() == {"mode": "unreachable", "delay_seconds": 12.0}
        assert api.put("/api/test-support/payment-mock", {}, format="json").json()[
            "payment_mock"
        ] == {"mode": "normal", "delay_seconds": 0}
        assert api.delete("/api/test-support/payment-mock").json()["payment_mock"] is None

    @pytest.mark.parametrize(
        "body, field",
        [
            ({"mode": "broken"}, "mode"),
            ({"delay_seconds": -1}, "delay_seconds"),
            ({"delay_seconds": 121}, "delay_seconds"),
            ({"delay_seconds": True}, "delay_seconds"),
            ({"delay_seconds": "3"}, "delay_seconds"),
        ],
    )
    def test_payment_mock_input_errors(self, api, settings, body, field):
        settings.MC_TEST_HOOKS_ENABLED = True
        response = api.put("/api/test-support/payment-mock", body, format="json")
        assert response.status_code == 400
        assert [d["field"] for d in _error(response)["details"]] == [field]

    def test_failure_state(self, api, settings):
        settings.MC_TEST_HOOKS_ENABLED = True
        assert api.put(
            "/api/test-support/failures", {"order_placement": True}, format="json"
        ).json()["failure"] == {"order_placement": True}
        assert testhooks.order_placement_failure() is True
        assert (
            api.put(
                "/api/test-support/failures", {"order_placement": "yes"}, format="json"
            ).status_code
            == 400
        )
        assert api.delete("/api/test-support/failures").json()["failure"] is None

    def test_clear_all_states(self, api, settings):
        settings.MC_TEST_HOOKS_ENABLED = True
        api.put("/api/test-support/failures", {"order_placement": True}, format="json")
        api.put("/api/test-support/clock", {"now": "2027-04-01T00:00:00+09:00"}, format="json")
        state = api.delete("/api/test-support/state").json()
        assert (
            state["clock"] is None and state["failure"] is None and state["payment_mock"] is None
        )
        assert api.get("/api/test-support/state").status_code == 200
