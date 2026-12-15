# trace: FR-010, FR-011, FR-012, FR-060, NFR-LG-02, SCR-001, SCR-002, SCR-005, SCR-006, SCR-010, SCR-101, SCR-901
"""Integration tests: catalogue browsing on data registered by the initial data load (FR-060 -> FR-010/011/012)
through Web API, screens and the PostgreSQL ordering/collation.

Expected values come from functional_requirements.md 6.5-6.7, CMN-30/32/35/36/39 and ui_report_requirements.md.
"""

import pytest
from django.db import DatabaseError
from django.test import Client
from rest_framework.test import APIClient

from catalog.models import Category
from tests.integration._helpers import (
    BUYER_A,
    SCR901_NOT_FOUND,
    SCR901_SYSTEM,
    SHIPPING,
    api_login,
    internal_markers,
    place_order,
    screen_login,
)

pytestmark = pytest.mark.django_db


# trace: FR-010, FR-060, SCR-001
def test_categories_are_returned_as_a_depth_first_tree(world):
    """FR-010: all categories in depth-first order (display order -> name -> registration order) with id, code,
    name, parent id (none for top level), depth 1-3 and display order; SCR-001 lists them in the same order."""
    response = APIClient().get("/api/categories")
    assert response.status_code == 200
    rows = response.json()
    assert [r["code"] for r in rows] == ["it-kitchen", "it-cook", "it-pan", "it-table", "it-living"]
    by_code = {r["code"]: r for r in rows}
    assert by_code["it-kitchen"]["parent_id"] is None and by_code["it-kitchen"]["depth"] == 1
    assert by_code["it-pan"]["parent_id"] == by_code["it-cook"]["category_id"] and by_code["it-pan"]["depth"] == 3
    assert by_code["it-table"]["display_order"] == 2 and by_code["it-table"]["name"] == "食器"
    html = Client().get("/").content.decode()
    positions = [html.index(name) for name in ("キッチン", "調理器具", "フライパン", "食器", "リビング")]
    assert positions == sorted(positions)


# trace: FR-010, SCR-901
def test_category_listing_empty_and_failure(db, monkeypatch):
    """FR-010: zero categories -> empty array (200); E-010-01 a failure while reading categories -> 500
    SYSTEM_ERROR without internal details (API) and SCR-901 system error (screen)."""
    assert APIClient().get("/api/categories").json() == []

    def broken(*args, **kwargs):
        raise DatabaseError("relation mc_category does not exist")

    monkeypatch.setattr(Category.objects, "all", broken)
    monkeypatch.setattr(Category.objects, "order_by", broken)
    monkeypatch.setattr(Category.objects, "select_related", broken)
    api = APIClient().get("/api/categories")
    assert api.status_code == 500 and api.json()["error"]["code"] == "SYSTEM_ERROR"
    assert internal_markers(api.content.decode()) == [] and "mc_category" not in api.content.decode()
    screen = Client().get("/")
    assert screen.status_code == 500 and SCR901_SYSTEM in screen.content.decode()
    assert "mc_category" not in screen.content.decode()


# trace: FR-011, FR-060, SCR-001
def test_product_search_filters_sorts_and_pages(world, tmp_path):
    """FR-011: published products with at least one stock unit; category filter includes descendants; keyword is
    case-insensitive on name/description; sorts; min price and min price incl. tax (floor of x1.1); stock flag;
    pages of 20 with total count / pages; page past the end is empty."""
    anon = APIClient()
    everything = anon.get("/api/products").json()
    codes = [p["product_code"] for p in everything["results"]]
    assert codes == ["P-TRAY", "P-SPOON", "P-CLOTH", "P-PAN", "P-PLATE", "P-MUG"]  # newest first
    assert "P-HIDDEN" not in codes and "P-NOUNIT" not in codes
    mug = next(p for p in everything["results"] if p["product_code"] == "P-MUG")
    assert (mug["min_price"], mug["min_price_incl_tax"], mug["in_stock"]) == (1000, 1100, True)
    assert everything["page"] == 1 and everything["page_size"] == 20 and everything["total_count"] == 6
    assert everything["total_pages"] == 1
    kitchen = world.categories["it-kitchen"].pk
    assert [p["product_code"] for p in anon.get("/api/products", {"category_id": kitchen}).json()["results"]] == [
        "P-SPOON", "P-CLOTH", "P-PAN", "P-PLATE", "P-MUG"]
    assert [p["product_code"] for p in anon.get("/api/products", {"keyword": " cotton "}).json()["results"]] == [
        "P-CLOTH"]
    assert [p["product_code"] for p in anon.get("/api/products", {"keyword": "350ML"}).json()["results"]] == ["P-MUG"]
    by_price = anon.get("/api/products", {"sort": "price_asc"}).json()["results"]
    assert [p["min_price"] for p in by_price] == [800, 1000, 1850, 1999, 2500, 4999]
    assert [p["min_price"] for p in anon.get("/api/products", {"sort": "price_desc"}).json()["results"]][0] == 4999
    by_name = [p["name"] for p in anon.get("/api/products", {"sort": "name"}).json()["results"]]
    assert by_name == sorted(by_name)  # code point order (CMN-36)
    beyond = anon.get("/api/products", {"page": 2}).json()
    assert beyond["results"] == [] and beyond["total_count"] == 6
    html = Client().get("/", {"keyword": "結合マグ"}).content.decode()
    assert "1,100円" in html and "1,000円" in html


# trace: FR-011, SCR-001
def test_product_search_input_errors_are_reported_together(world):
    """FR-011 E-011-01: unknown category, keyword of 51 characters, unknown sort and page 0 are reported in one 400
    response; non-integer page is also an input error; the screen keeps the keyword."""
    response = APIClient().get("/api/products", {"category_id": 999999, "keyword": "あ" * 51, "sort": "cheap",
                                                  "page": 0})
    assert response.status_code == 400
    fields = {d["field"] for d in response.json()["error"]["details"]}
    assert fields == {"category_id", "keyword", "sort", "page"}
    assert APIClient().get("/api/products", {"page": "abc"}).status_code == 400
    assert APIClient().get("/api/products", {"keyword": "あ" * 50}).status_code == 200
    page = Client().get("/", {"keyword": "あ" * 51})
    assert page.status_code == 200 and ("あ" * 51) in page.content.decode()


# trace: FR-012, FR-060, SCR-002
def test_product_detail_lists_stock_units_with_tax_included_prices(world):
    """FR-012: description, categories and stock units in SKU order with price, price incl. tax, stock quantity and
    stock flag; no supplier information; SCR-002 shows the tax-included price first; administrators see no
    add-to-cart form."""
    product = world.products["P-MUG"]
    body = APIClient().get(f"/api/products/{product.pk}").json()
    assert body["description"] == "保温マグ\n容量350ml"
    assert [c["name"] for c in body["categories"]] == ["食器"]
    assert [(u["sku"], u["price"], u["price_incl_tax"], u["stock_quantity"], u["in_stock"])
            for u in body["stock_units"]] == [("MUG-IT-BL", 1000, 1100, 20, True), ("MUG-IT-RD", 1200, 1320, 0, False)]
    text = str(body)
    assert "SUP-IT" not in text and "結合仕入" not in text and "supplier" not in text
    html = Client().get(f"/products/{product.pk}/").content.decode()
    assert html.index("1,100円") < html.index("1,000円") and "在庫切れ" in html
    assert "カートに入れる" in screen_login(BUYER_A).get(f"/products/{product.pk}/").content.decode()
    admin_html = screen_login("it-admin@example.com").get(f"/products/{product.pk}/").content.decode()
    assert "カートに入れる" not in admin_html


# trace: FR-012, SCR-901
def test_product_detail_not_found_variants_are_indistinguishable(world):
    """FR-012 E-012-01: unknown id, non-integer id, unpublished product and product without stock units -> the same
    404 NOT_FOUND body (API) and SCR-901 not-found (screen)."""
    targets = ["999999", "abc", str(world.products["P-HIDDEN"].pk), str(world.products["P-NOUNIT"].pk)]
    bodies = []
    for target in targets:
        response = APIClient().get(f"/api/products/{target}")
        assert response.status_code == 404
        bodies.append(response.json())
        page = Client().get(f"/products/{target}/")
        assert page.status_code == 404 and SCR901_NOT_FOUND in page.content.decode()
    assert all(body == bodies[0] for body in bodies) and bodies[0]["error"]["code"] == "NOT_FOUND"


# trace: NFR-LG-02, SCR-001, SCR-002, SCR-005, SCR-006, SCR-010, SCR-101
def test_prices_are_shown_tax_included_with_tax_excluded_alongside(world):
    """NFR-LG-02 / CMN-32 / UI-25: buyer-facing price displays (SCR-001, 002, 005, 006, 010) show the tax-included
    price as the main value together with the tax-excluded price; amount breakdowns show tax and total (tax
    included); SCR-101 (administrator) shows the tax-excluded price only."""
    client = api_login(BUYER_A)
    order = place_order(client, world, [("PAN-IT-24", 1)])
    client.post("/api/cart/items", {"stock_unit_id": world.units["PAN-IT-24"].pk, "quantity": 1}, format="json")
    browser = screen_login(BUYER_A)
    pages = {
        "SCR-001": browser.get("/").content.decode(),
        "SCR-002": browser.get(f"/products/{world.products['P-PAN'].pk}/").content.decode(),
        "SCR-005": browser.get("/cart/").content.decode(),
        "SCR-006": browser.get("/checkout/").content.decode(),
        "SCR-010": browser.get(f"/orders/{order['order_id']}/").content.decode(),
    }
    for name, html in pages.items():
        assert "2,750円" in html and "2,500円" in html, name
        assert html.index("2,750円") < html.index("2,500円"), name
        assert "税込" in html and "税抜" in html, name
    for name in ("SCR-005", "SCR-006", "SCR-010"):
        assert "消費税額" in pages[name] and "合計" in pages[name], name
    admin = screen_login("it-admin@example.com").get("/backoffice/stock-units/").content.decode()
    assert "2,500円" in admin and "2,750円" not in admin
    assert SHIPPING["recipient_name"] in pages["SCR-010"]
