# trace: FR-010, FR-011, FR-012, AC-UC-003-001, AC-UC-003-002
# trace: AC-UC-003-003, AC-UC-003-004, AC-UC-003-005, AC-UC-003-006
# trace: AC-UC-003-007, AC-UC-003-008, AC-UC-003-009, AC-UC-003-010
# trace: AC-UC-003-011, AC-UC-003-012, AC-UC-003-013, AC-UC-003-014
# trace: AC-UC-003-015, AC-UC-003-016, AC-UC-003-017
"""FR-010 商品分類一覧照会, FR-011 商品一覧検索, FR-012 商品詳細照会
(Web API, no login required).
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from catalog import services as catalog_services
from tests.unit.conftest import BASE_TIME


# trace: FR-011
def _search(api, **params):
    response = api.get("/api/products", params)
    return response


# trace: FR-011
def _names(response) -> list[str]:
    return [row["name"] for row in response.json()["results"]]


# trace: FR-010, AC-UC-003-001, AC-UC-003-002
@pytest.mark.django_db
class TestCategoryTree:
    def test_no_categories_returns_empty_array(self, api):
        response = api.get("/api/categories")
        assert response.status_code == 200
        assert response.json() == []

    def test_depth_first_order_with_display_order_name_and_registration(self, api, catalog):
        # registration order matters for the last tie-break
        b = catalog.category("b", "家電", display_order=2)
        a = catalog.category("a", "食品", display_order=1)
        a2 = catalog.category("a2", "飲料", parent=a, display_order=0)
        a1 = catalog.category("a1", "菓子", parent=a, display_order=0)
        a1x = catalog.category("a1x", "チョコ", parent=a1)
        c = catalog.category("c", "雑貨", display_order=2)
        response = api.get("/api/categories")
        rows = response.json()
        assert [r["code"] for r in rows] == ["a", "a1", "a1x", "a2", "b", "c"]
        assert rows[0] == {
            "category_id": a.pk,
            "code": "a",
            "name": "食品",
            "parent_id": None,
            "depth": 1,
            "display_order": 1,
        }
        assert rows[1]["parent_id"] == a.pk and rows[1]["depth"] == 2
        assert rows[2]["parent_id"] == a1.pk and rows[2]["depth"] == 3
        assert len(rows) == 6
        assert {b.pk, c.pk, a2.pk, a1x.pk} <= {r["category_id"] for r in rows}

    def test_same_display_order_and_name_follow_registration_order(self, catalog):
        parent1 = catalog.category("p1", "親1")
        parent2 = catalog.category("p2", "親2")
        first = catalog.category("x1", "同名", parent=parent1)
        second = catalog.category("x2", "同名", parent=parent2)
        tree = catalog_services.category_tree()
        assert [r["category_id"] for r in tree] == [parent1.pk, first.pk, parent2.pk, second.pk]


# AC: AC-UC-003-002, AC-UC-003-003, AC-UC-003-013, AC-UC-003-014
# AC: AC-UC-003-017
# trace: FR-011
@pytest.mark.django_db
class TestProductSearchScope:
    def test_only_published_products_with_skus_are_returned(self, api, catalog):
        visible = catalog.product("公開商品")
        catalog.sku(visible, price=1000)
        hidden = catalog.product("非公開商品", published=False)
        catalog.sku(hidden)
        catalog.product("在庫単位なし")
        response = _search(api)
        assert response.status_code == 200
        assert _names(response) == ["公開商品"]
        assert response.json()["total_count"] == 1

    def test_empty_result(self, api, catalog):
        body = _search(api).json()
        assert body == {
            "results": [],
            "page": 1,
            "page_size": 20,
            "total_count": 0,
            "total_pages": 0,
        }

    def test_min_price_incl_tax_stock_flag_and_categories(self, api, catalog):
        category = catalog.category("food", "食品")
        product = catalog.product("ペン", categories=[category])
        catalog.sku(product, price=1000, stock=0)
        catalog.sku(product, price=999, stock=0)
        row = _search(api).json()["results"][0]
        assert row == {
            "product_id": product.pk,
            "product_code": product.code,
            "name": "ペン",
            "min_price": 999,
            "min_price_incl_tax": 1098,
            "in_stock": False,
            "categories": [{"category_id": category.pk, "name": "食品"}],
        }

    def test_in_stock_when_any_sku_has_stock(self, api, catalog):
        product = catalog.product("ノート")
        catalog.sku(product, stock=0)
        catalog.sku(product, stock=1)
        assert _search(api).json()["results"][0]["in_stock"] is True

    def test_same_result_for_visitor_buyer_and_admin(
        self, api, catalog, login_api, buyer, admin_user
    ):
        catalog.sku(catalog.product("共通"))
        anonymous = _search(api).json()
        assert login_api(buyer).get("/api/products").json() == anonymous
        assert login_api(admin_user).get("/api/products").json() == anonymous


# trace: FR-011, AC-UC-003-004, AC-UC-003-005, AC-UC-003-006
@pytest.mark.django_db
class TestProductSearchFilters:
    def test_category_includes_descendants_without_duplicates(self, api, catalog):
        root = catalog.category("r", "ルート")
        child = catalog.category("c", "子", parent=root)
        grandchild = catalog.category("g", "孫", parent=child)
        other = catalog.category("o", "別")
        in_both = catalog.product("両方", categories=[root, grandchild])
        catalog.sku(in_both)
        catalog.sku(catalog.product("孫だけ", categories=[grandchild]))
        catalog.sku(catalog.product("別だけ", categories=[other]))
        response = _search(api, category_id=root.pk, sort="name")
        assert sorted(_names(response)) == sorted(["両方", "孫だけ"])
        assert response.json()["total_count"] == 2
        assert _names(_search(api, category_id=child.pk, sort="name")) == ["両方", "孫だけ"]

    def test_category_and_keyword_are_combined_with_and(self, api, catalog):
        food = catalog.category("f", "食品")
        catalog.sku(catalog.product("赤いリンゴ", categories=[food]))
        catalog.sku(catalog.product("青いリンゴ"))
        catalog.sku(catalog.product("赤い皿", categories=[food]))
        assert _names(_search(api, category_id=food.pk, keyword="リンゴ")) == ["赤いリンゴ"]

    def test_keyword_matches_name_or_description_case_insensitively_after_trimming(
        self, api, catalog
    ):
        catalog.sku(catalog.product("Blue Pen"))
        catalog.sku(catalog.product("鉛筆", description="writes like a PEN"))
        catalog.sku(catalog.product("消しゴム"))
        response = _search(api, keyword="\u3000pen ", sort="name")
        assert sorted(_names(response)) == ["Blue Pen", "鉛筆"]

    def test_empty_keyword_means_no_condition(self, api, catalog):
        catalog.sku(catalog.product("A"))
        catalog.sku(catalog.product("B"))
        assert _search(api, keyword="   ").json()["total_count"] == 2

    @pytest.mark.parametrize(
        "keyword, expected", [("%", ["100%綿"]), ("_", ["a_b"]), ("\\", ["x\\y"])]
    )
    def test_symbols_are_literal_characters(self, api, catalog, keyword, expected):
        for name in ("100%綿", "a_b", "x\\y", "plain"):
            catalog.sku(catalog.product(name))
        assert _names(_search(api, keyword=keyword)) == expected


# trace: FR-011, AC-UC-003-007, AC-UC-003-008
@pytest.mark.django_db
class TestProductSearchOrderAndPaging:
    @pytest.fixture
    def products(self, catalog):
        # registration order: p1, p2, p3, p4
        p1 = catalog.product("Banana", registered_at=BASE_TIME)
        catalog.sku(p1, price=500)
        p2 = catalog.product("apple", registered_at=BASE_TIME + timedelta(days=1))
        catalog.sku(p2, price=300)
        p3 = catalog.product("Cherry", registered_at=BASE_TIME + timedelta(days=1))
        catalog.sku(p3, price=500)
        p4 = catalog.product("Apple", registered_at=BASE_TIME - timedelta(days=1))
        catalog.sku(p4, price=700)
        catalog.sku(p4, price=300)
        return p1, p2, p3, p4

    def test_default_is_newest_with_later_registration_first_on_ties(self, api, products):
        assert _names(_search(api)) == ["Cherry", "apple", "Banana", "Apple"]

    def test_price_ascending_ties_by_earlier_registration(self, api, products):
        assert _names(_search(api, sort="price_asc")) == ["apple", "Apple", "Banana", "Cherry"]

    def test_price_descending_ties_by_earlier_registration(self, api, products):
        assert _names(_search(api, sort="price_desc")) == ["Banana", "Cherry", "apple", "Apple"]

    def test_name_order_is_unicode_code_point(self, api, products, catalog):
        catalog.sku(catalog.product("Banana"))  # same name registered later
        assert _names(_search(api, sort="name")) == [
            "Apple",
            "Banana",
            "Banana",
            "Cherry",
            "apple",
        ]
        rows = _search(api, sort="name").json()["results"]
        assert rows[1]["product_id"] == products[0].pk

    def test_twenty_per_page_and_pages_beyond_the_last_are_empty(self, api, catalog):
        for number in range(21):
            catalog.sku(catalog.product(f"商品{number:02d}"))
        first = _search(api).json()
        assert len(first["results"]) == 20
        assert (first["page"], first["page_size"], first["total_count"], first["total_pages"]) == (
            1,
            20,
            21,
            2,
        )
        second = _search(api, page=2).json()
        assert len(second["results"]) == 1
        beyond = _search(api, page=3)
        assert beyond.status_code == 200
        assert beyond.json()["results"] == [] and beyond.json()["total_pages"] == 2


# AC: AC-UC-003-009, AC-UC-003-010, AC-UC-003-011, AC-UC-003-012
# trace: FR-011
@pytest.mark.django_db
class TestProductSearchInputErrors:
    @pytest.mark.parametrize(
        "params, field",
        [
            ({"sort": "popular"}, "sort"),
            ({"page": "0"}, "page"),
            ({"page": "-1"}, "page"),
            ({"page": "1.5"}, "page"),
            ({"page": "abc"}, "page"),
            ({"category_id": "999999"}, "category_id"),
            ({"category_id": "abc"}, "category_id"),
            ({"keyword": "あ" * 51}, "keyword"),
        ],
    )
    def test_invalid_condition(self, api, catalog, params, field):
        response = _search(api, **params)
        assert response.status_code == 400
        body = response.json()["error"]
        assert body["code"] == "VALIDATION_ERROR"
        assert [d["field"] for d in body["details"]] == [field]

    def test_keyword_of_fifty_characters_is_accepted(self, api, catalog):
        assert _search(api, keyword="あ" * 50).status_code == 200

    def test_all_invalid_conditions_are_reported(self, api, catalog):
        response = _search(api, category_id="x", keyword="a" * 51, sort="bad", page="0")
        assert {d["field"] for d in response.json()["error"]["details"]} == {
            "category_id",
            "keyword",
            "sort",
            "page",
        }

    def test_empty_category_and_sort_mean_not_specified(self, api, catalog):
        catalog.sku(catalog.product("A"))
        assert _search(api, category_id="", sort="").json()["total_count"] == 1

    def test_non_string_keyword_from_service_is_input_error(self, catalog):
        from core.errors import ValidationFailed

        with pytest.raises(ValidationFailed):
            catalog_services.search_products({"keyword": 123})


# trace: FR-012, AC-UC-003-015, AC-UC-003-016
@pytest.mark.django_db
class TestProductDetail:
    def test_detail_with_skus_in_sku_order_and_without_supplier(self, api, catalog):
        category = catalog.category("k", "文具")
        product = catalog.product("ペン", description="説明\n2行目", categories=[category])
        later = catalog.sku(product, price=1000, stock=0, spec="赤", code="PEN-B")
        earlier = catalog.sku(product, price=999, stock=3, spec="青", code="PEN-A")
        response = api.get(f"/api/products/{product.pk}")
        assert response.status_code == 200
        body = response.json()
        assert body == {
            "product_id": product.pk,
            "product_code": product.code,
            "name": "ペン",
            "description": "説明\n2行目",
            "categories": [{"category_id": category.pk, "name": "文具"}],
            "skus": [
                {
                    "sku_id": earlier.pk,
                    "sku": "PEN-A",
                    "spec_name": "青",
                    "price": 999,
                    "price_incl_tax": 1098,
                    "stock_quantity": 3,
                    "in_stock": True,
                },
                {
                    "sku_id": later.pk,
                    "sku": "PEN-B",
                    "spec_name": "赤",
                    "price": 1000,
                    "price_incl_tax": 1100,
                    "stock_quantity": 0,
                    "in_stock": False,
                },
            ],
        }
        assert "supplier" not in response.content.decode()

    @pytest.mark.parametrize(
        "case", ["missing", "unparsable", "unpublished", "no_skus", "zero", "huge"]
    )
    def test_not_found_cases_are_indistinguishable(self, api, catalog, case):
        unpublished = catalog.product("非公開", published=False)
        catalog.sku(unpublished)
        no_skus = catalog.product("在庫単位なし")
        target = {
            "missing": "999999",
            "unparsable": "abc",
            "unpublished": unpublished.pk,
            "no_skus": no_skus.pk,
            "zero": "0",
            "huge": "9" * 120,
        }[case]
        response = api.get(f"/api/products/{target}")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "PRODUCT_NOT_FOUND"
        assert response.json()["error"]["message"] == "指定した商品が見つかりません。"
