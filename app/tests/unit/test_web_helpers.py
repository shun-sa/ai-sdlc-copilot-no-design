# trace: SCR-001, SCR-004, SCR-005, SCR-009, SCR-010, SCR-103, SCR-901
# trace: NFR-SC-10, NFR-LG-02, NFR-US-10, FR-020
"""Screen display rules (UI-13, UI-23〜UI-33) and the SCR-901 error
handling shared by every screen.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from django.test import RequestFactory

from catalog import services as catalog_services
from core.errors import SystemFailure
from web.templatetags import mc
from web.views import base, errors

DASH = "－"


# trace: SCR-005, SCR-009, SCR-010, SCR-103, NFR-LG-02, NFR-US-10
class TestDisplayFilters:
    def test_yen_and_price_pair(self):
        assert mc.yen(1234567) == "1,234,567円" and mc.yen(0) == "0円" and mc.yen(None) == DASH
        assert (
            mc.price_pair(1000) == "1,100円（税込）／1,000円（税抜）"
            and mc.price_pair(None) == DASH
        )

    def test_jst_datetime_format(self):
        assert mc.jst(datetime(2027, 4, 1, 1, 5, 59, tzinfo=UTC)) == "2027/04/01 10:05"
        assert mc.jst("2027-04-01T10:05:00+09:00") == "2027/04/01 10:05"
        assert (
            mc.jst(None) == DASH
            and mc.jst("") == DASH
            and mc.jst("bad") == DASH
            and mc.jst(5) == DASH
        )

    def test_labels(self):
        assert mc.status_label("paid") == "支払済" and mc.status_label(None) == DASH
        assert mc.payment_label("error") == "連携エラー" and mc.payment_label(None) == DASH
        assert mc.role_label("admin") == "管理者" and mc.role_label("x") == DASH
        assert (
            mc.discount_text("fixed", 1000) == "1,000円引き"
            and mc.discount_text("percent", 10) == "10%引き"
        )
        assert (
            mc.coupon_reason("cart_empty") == "カートに商品がありません"
            and mc.coupon_reason("x") == ""
        )

    def test_postal_prefecture_and_dash(self):
        assert (
            mc.postal("1234567") == "123-4567"
            and mc.postal("") == DASH
            and mc.postal("12") == "12"
        )
        assert mc.prefecture("13") == "東京都" and mc.prefecture("99") == DASH
        assert mc.dash(None) == DASH and mc.dash("x") == "x"

    def test_form_token_markup(self):
        html = str(mc.form_token())
        assert html.startswith('<input type="hidden" name="form_token" value="')


# trace: SCR-001, SCR-009, SCR-004
class TestScreenHelpers:
    def test_page_links_window_and_conditions(self):
        links = base.page_links(
            {"page": 5, "total_pages": 9, "page_size": 20, "total_count": 170},
            {"keyword": "pen", "category_id": "", "status": ["paid", "created"]},
        )
        assert [n["number"] for n in links["numbers"]] == [3, 4, 5, 6, 7]
        assert links["prev"] == "?keyword=pen&status=paid&status=created&page=4"
        assert links["first"].endswith("page=1") and links["last"].endswith("page=9")
        assert [n["current"] for n in links["numbers"]].index(True) == 2

    def test_no_links_for_a_single_page(self):
        assert base.page_links({"page": 1, "total_pages": 1}, {}) is None

    def test_last_page_has_no_next(self):
        links = base.page_links({"page": 3, "total_pages": 3}, {})
        assert links["next"] is None and links["prev"] is not None

    def test_range_text(self):
        assert (
            base.range_text({"page": 2, "page_size": 20, "total_count": 25}, 5)
            == "全25件（21〜25件目を表示）"
        )
        assert base.range_text({"page": 9, "page_size": 20, "total_count": 25}, 0) is None

    def test_field_errors_group_by_field(self):
        assert base.field_errors(
            [{"field": "a", "reason": "1"}, {"field": "a", "reason": "2"}]
        ) == {"a": ["1", "2"]}

    def test_safe_next(self):
        request = RequestFactory().get("/")
        assert base.safe_next(request, "/orders?page=2") == "/orders?page=2"
        for value in (None, "", 5, "http://x", "//x", "/api/a", "/\\x"):
            assert base.safe_next(request, value) is None


# trace: SCR-901, NFR-SC-10
@pytest.mark.django_db
class TestErrorScreens:
    def test_unexpected_failure_is_system_error_page_without_details(self, client, monkeypatch):
        def boom():
            raise RuntimeError("Traceback secret path /srv/app")

        monkeypatch.setattr(catalog_services, "category_tree", boom)
        response = client.get("/")
        assert response.status_code == 500
        text = response.content.decode()
        assert (
            "システムエラーが発生しました" in text
            and "secret" not in text
            and "RuntimeError" not in text
        )

    def test_application_system_error_is_system_error_page(self, client, monkeypatch):
        def failure():
            raise SystemFailure()

        monkeypatch.setattr(catalog_services, "category_tree", failure)
        assert client.get("/").status_code == 500

    def test_unknown_screen_path(self, client):
        assert client.get("/no-such-screen").status_code == 404

    @pytest.mark.parametrize(
        "handler, status",
        [(errors.handler404, 404), (errors.handler403, 403), (errors.handler400, 400)],
    )
    def test_api_handlers_return_json(self, rf, handler, status):
        response = handler(rf.get("/api/x"))
        assert response.status_code == status and response["Content-Type"] == "application/json"

    def test_api_500_handler(self, rf):
        response = errors.handler500(rf.get("/api/x"))
        assert response.status_code == 500 and b"INTERNAL_ERROR" in response.content

    @pytest.mark.parametrize(
        "handler, status, title",
        [
            (errors.handler404, 404, "お探しのページ・データが見つかりません"),
            (errors.handler403, 403, "この画面・操作を利用する権限がありません"),
            (errors.handler400, 404, "お探しのページ・データが見つかりません"),
        ],
    )
    def test_screen_handlers_render_scr901(self, rf, handler, status, title):
        request = rf.get("/x")
        request.user = None
        response = handler(request)
        assert response.status_code == status and title in response.content.decode()

    def test_screen_500_handler(self, rf):
        request = rf.get("/x")
        request.user = None
        assert errors.handler500(request).status_code == 500


# trace: FR-020, SCR-005
@pytest.mark.django_db
class TestHeaderCartCount:
    def test_header_still_renders_when_the_cart_count_fails(
        self, web_login, buyer, monkeypatch, caplog
    ):
        from cart import services as cart_services

        def broken(user):
            raise RuntimeError("db down")

        monkeypatch.setattr(cart_services, "get_cart", broken)
        with caplog.at_level("ERROR"):
            response = web_login(buyer).get("/")
        assert response.status_code == 200
        assert any(
            getattr(r, "fields", {}).get("event") == "cart_count_failure" for r in caplog.records
        )
