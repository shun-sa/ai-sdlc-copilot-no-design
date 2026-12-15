# trace: FR-010, FR-011, FR-012, FR-021, NFR-SC-24, NFR-LG-02
"""Unit tests of catalog browsing: FR-010 商品分類一覧照会, FR-011 商品一覧検索, FR-012 商品詳細照会 (service, Web API,
screens SCR-001 / SCR-002) and the screen operation 「カートに入れる」 (FR-021 on SCR-002)."""

from datetime import datetime, timedelta

import pytest

from catalog import services
from catalog.views import _page_links, _range_text
from core.clock import JST
from core.errors import NotFound, ValidationFailed

pytestmark = pytest.mark.django_db


# trace: FR-010
def test_categories_are_listed_depth_first_in_display_order(make, anon_api):
    """[FR-010] normal-case:
    商品分類を木構造の深さ優先順、同じ親の中は表示順→分類名（コードポイント）→登録順で全件返す（ログイン不要）
    """
    root_b = make.category(code="b", name="リビング", display_order=2)
    root_a = make.category(code="a", name="キッチン", display_order=1)
    child_2 = make.category(code="a2", name="食器", parent=root_a, display_order=1)
    child_1 = make.category(code="a1", name="調理器具", parent=root_a, display_order=1)
    child_same = make.category(code="a3", name="食器", parent=root_a, display_order=1)
    grandchild = make.category(code="a11", name="フライパン", parent=child_1)
    response = anon_api.get("/api/categories")
    assert response.status_code == 200
    rows = response.json()
    assert [row["code"] for row in rows] == ["a", "a1", "a11", "a2", "a3", "b"]  # 調(U+8ABF) < 食(U+98DF)
    assert rows[0] == {
        "category_id": root_a.pk,
        "code": "a",
        "name": "キッチン",
        "parent_id": None,
        "depth": 1,
        "display_order": 1,
    }
    assert rows[2]["parent_id"] == child_1.pk and rows[2]["depth"] == 3
    assert {child_2.pk, child_same.pk, grandchild.pk, root_b.pk} <= {row["category_id"] for row in rows}


# trace: FR-010
def test_categories_empty_list():
    """[FR-010] boundary-value: 商品分類が0件の場合は空の一覧を返す（エラーにしない）"""
    assert services.list_categories() == []


# trace: FR-011, NFR-SC-24, NFR-LG-02
def test_product_search_returns_published_products_with_stock_units(make, anon_api):
    """[FR-011, NFR-SC-24, NFR-LG-02] normal-case:
    公開かつ在庫単位を1件以上持つ商品だけを返し、最低税抜・最低税込（切捨て）価格・在庫有無・所属分類を返す。仕入先
    は返さない
    """
    category = make.category(name="食器")
    mug = make.product(name="マグ", categories=[category])
    make.unit(mug, price=1999, stock=0)
    make.unit(mug, price=2500, stock=3)
    hidden = make.product(name="非公開", published=False)
    make.unit(hidden)
    make.product(name="在庫単位なし")
    empty_stock = make.product(name="在庫切れ")
    make.unit(empty_stock, price=100, stock=0)
    response = anon_api.get("/api/products")
    assert response.status_code == 200
    data = response.json()
    assert data["page"] == 1 and data["page_size"] == 20 and data["total_count"] == 2 and data["total_pages"] == 1
    by_name = {row["name"]: row for row in data["results"]}
    assert set(by_name) == {"マグ", "在庫切れ"}
    assert by_name["マグ"] == {
        "product_id": mug.pk,
        "product_code": mug.code,
        "name": "マグ",
        "min_price": 1999,
        "min_price_incl_tax": 2198,
        "in_stock": True,
        "categories": [{"category_id": category.pk, "name": "食器"}],
    }
    assert by_name["在庫切れ"]["in_stock"] is False
    assert "supplier" not in response.content.decode() and "試験仕入先" not in response.content.decode()


# trace: FR-011
def test_product_search_by_category_includes_descendants(make):
    """[FR-011] normal-case: 分類IDを指定するとその分類と配下の分類に所属する商品を対象とする"""
    root = make.category()
    child = make.category(parent=root)
    other = make.category()
    in_root = make.product(name="親所属", categories=[root])
    in_child = make.product(name="子所属", categories=[child])
    elsewhere = make.product(name="他所属", categories=[other])
    for product in (in_root, in_child, elsewhere):
        make.unit(product)
    names = {row["name"] for row in services.search_products(category_id_raw=str(root.pk))["results"]}
    assert names == {"親所属", "子所属"}
    assert {row["name"] for row in services.search_products(category_id_raw=child.pk)["results"]} == {"子所属"}


# trace: FR-011
def test_product_search_keyword_matches_name_or_description_ignoring_case(make):
    """[FR-011] normal-case: キーワード（前後空白除去）は商品名または商品説明への部分一致で英字の大小を区別しない"""
    make.unit(make.product(name="Steel MUG"))
    make.unit(make.product(name="皿", description="木製のplate"))
    make.unit(make.product(name="鍋"))
    assert {r["name"] for r in services.search_products(keyword_raw=" mug ")["results"]} == {"Steel MUG"}
    assert {r["name"] for r in services.search_products(keyword_raw="PLATE")["results"]} == {"皿"}
    assert services.search_products(keyword_raw="   ")["total_count"] == 3


# trace: FR-011
@pytest.mark.parametrize(("length", "ok"), [(50, True), (51, False)])
def test_product_search_keyword_length_boundary(make, length, ok):
    """[FR-011] boundary-value: キーワードは前後空白除去後50文字以下、51文字は入力エラー(E-011-01)"""
    keyword = "あ" * length
    if ok:
        assert services.search_products(keyword_raw=f"  {keyword}  ")["total_count"] == 0
    else:
        with pytest.raises(ValidationFailed) as raised:
            services.search_products(keyword_raw=keyword)
        assert [item["field"] for item in raised.value.details] == ["keyword"]


# trace: FR-011
def test_product_search_reports_all_invalid_conditions(make, anon_api):
    """[FR-011] invalid-input: E-011-01 未登録の分類ID・並び順外・ページ番号不正を全項目まとめて400で通知する"""
    response = anon_api.get(
        "/api/products", {"category_id": "99999", "sort": "popular", "page": "0", "keyword": "x" * 51}
    )
    assert response.status_code == 400
    assert [d["field"] for d in response.json()["error"]["details"]] == ["category_id", "keyword", "sort", "page"]
    for raw in ("abc", "0", str(2**64)):
        with pytest.raises(ValidationFailed):
            services.search_products(category_id_raw=raw)


# trace: FR-011
def test_product_search_sort_orders(make):
    """[FR-011] normal-case:
    新着順（登録日時降順、同値は後登録が先）・価格の安い順/高い順（最低税抜価格、同値は先登録が先）・商品名順（コー
    ドポイント）
    """
    base = datetime(2027, 3, 1, 10, 0, tzinfo=JST)
    products = [
        ("あ", 300, base),
        ("B", 100, base + timedelta(days=1)),
        ("a", 300, base + timedelta(days=1)),
        ("C", 200, base),
    ]
    created = {}
    for name, price, registered in products:
        product = make.product(name=name, registered_at=registered)
        make.unit(product, price=price)
        created[name] = product

    def order(sort):
        return [r["name"] for r in services.search_products(sort_raw=sort)["results"]]

    assert order(None) == ["a", "B", "C", "あ"]
    assert order("newest") == ["a", "B", "C", "あ"]
    assert order("price_asc") == ["B", "C", "あ", "a"]
    assert order("price_desc") == ["あ", "a", "C", "B"]
    assert order("name") == ["B", "C", "a", "あ"]


# trace: FR-011
def test_product_search_pages_by_20(make):
    """[FR-011] boundary-value: CMN-35 1ページ20件。21件は2ページ、2ページ目に1件、総ページ超過は0件"""
    for index in range(21):
        make.unit(make.product(name=f"商品{index:02d}"))
    first = services.search_products(page_raw="1")
    second = services.search_products(page_raw="2")
    beyond = services.search_products(page_raw="3")
    assert len(first["results"]) == 20 and len(second["results"]) == 1 and beyond["results"] == []
    assert first["total_count"] == 21 and first["total_pages"] == 2


# trace: FR-012, NFR-SC-24, NFR-LG-02
def test_product_detail_lists_stock_units_in_sku_order(make, anon_api):
    """[FR-012, NFR-SC-24, NFR-LG-02] normal-case:
    商品詳細は在庫単位をSKU昇順（コードポイント）で税込価格（切捨て）・在庫数量・在庫有無とともに返し、仕入先を返さ
    ない
    """
    category = make.category(name="食器")
    product = make.product(name="マグ", description="説明", categories=[category])
    lower = make.unit(product, sku="mug-1", price=1001, stock=0, spec_name="赤")
    upper = make.unit(product, sku="MUG-2", price=1500, stock=4, spec_name="青")
    response = anon_api.get(f"/api/products/{product.pk}")
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "マグ" and data["description"] == "説明" and data["product_code"] == product.code
    assert data["categories"] == [{"category_id": category.pk, "name": "食器"}]
    assert data["stock_units"] == [
        {
            "stock_unit_id": upper.pk,
            "sku": "MUG-2",
            "spec_name": "青",
            "price": 1500,
            "price_incl_tax": 1650,
            "stock_quantity": 4,
            "in_stock": True,
        },
        {
            "stock_unit_id": lower.pk,
            "sku": "mug-1",
            "spec_name": "赤",
            "price": 1001,
            "price_incl_tax": 1101,
            "stock_quantity": 0,
            "in_stock": False,
        },
    ]
    assert "supplier" not in response.content.decode()


# trace: FR-012
def test_product_detail_not_found_cases_are_indistinguishable(make, anon_api):
    """[FR-012] invalid-input:
    E-012-01 存在しない・識別子として解釈できない・非公開・在庫単位なしは同じ404 NOT_FOUND（区別しない）
    """
    hidden = make.product(published=False)
    make.unit(hidden)
    unitless = make.product()
    bodies = []
    for identifier in ("999999", "abc", "-1", str(hidden.pk), str(unitless.pk)):
        response = anon_api.get(f"/api/products/{identifier}")
        assert response.status_code == 404
        bodies.append(response.json())
    assert all(body == bodies[0] for body in bodies)
    assert bodies[0]["error"]["code"] == "NOT_FOUND"
    with pytest.raises(NotFound):
        services.product_detail(None)


# trace: FR-010, FR-011
def test_product_list_screen_shows_results_and_page_links(make, client):
    """[FR-010, FR-011] normal-case:
    SCR-001 分類一覧と検索結果（件数・表示範囲・ページ移動）を表示し、検索条件を保持する
    """
    category = make.category(name="食器")
    for index in range(21):
        make.unit(make.product(name=f"商品{index:02d}", categories=[category]))
    response = client.get("/", {"category": str(category.pk), "page": "2"})
    content = response.content.decode()
    assert response.status_code == 200
    assert "全21件（21〜21件目を表示）" in content
    assert response.context["selected_category"]["name"] == "食器"
    assert response.context["pager"]["base"] == f"&category={category.pk}"


# trace: FR-011
def test_product_list_screen_shows_input_errors(make, client):
    """[FR-011] invalid-input:
    SCR-001 キーワード51文字はキーワード欄に理由、その他の条件不正は検索条件エラーと項目を表示し結果を出さない
    """
    keyword_only = client.get("/", {"keyword": "x" * 51})
    assert keyword_only.context["keyword_error"] == "キーワードは50文字以内で入力してください。"
    assert keyword_only.context["result"] is None
    mixed = client.get("/", {"keyword": "x" * 51, "sort": "bad", "page": "0", "category": "abc"})
    assert mixed.context["search_error"] == "検索条件に誤りがあります。条件を指定し直してください。"
    assert [label for label, _ in mixed.context["error_items"]] == ["商品分類", "並び順", "ページ"]
    assert mixed.context["keyword_error"]


# trace: FR-011
def test_page_link_and_range_text_helpers():
    """[FR-011] boundary-value: UI-13 前後2ページ・先頭/末尾へのリンク、1ページのみは非表示、0件は範囲表示なし"""
    links = _page_links({"page": 5, "total_pages": 9})
    assert links["pages"] == [3, 4, 5, 6, 7] and links["has_prev"] and links["has_next"] and links["show"]
    single = _page_links({"page": 1, "total_pages": 1})
    assert not single["show"] and not single["has_prev"] and not single["has_next"]
    beyond = _page_links({"page": 4, "total_pages": 2})
    assert beyond["prev"] == 2
    empty = _page_links({"page": 1, "total_pages": 0})
    assert empty["prev"] == 1 and empty["pages"] == []
    assert _range_text({"page": 2, "page_size": 20, "total_count": 25}, 5) == "全25件（21〜25件目を表示）"
    assert _range_text({"page": 3, "page_size": 20, "total_count": 25}, 0) == ""


# trace: FR-012
def test_product_detail_screen_hides_cart_operation_for_administrators(make, client, screen_as):
    """[FR-012] normal-case:
    SCR-002 規格の初期選択は在庫ありの先頭、全規格在庫切れを示し、管理者にはカート操作を表示しない
    """
    product = make.product()
    make.unit(product, sku="A-1", stock=0)
    available = make.unit(product, sku="A-2", stock=2)
    visitor = client.get(f"/products/{product.pk}/")
    assert visitor.status_code == 200
    assert visitor.context["form"]["stock_unit_id"] == str(available.pk)
    assert visitor.context["can_add"] and not visitor.context["all_out_of_stock"]
    admin_page = screen_as(make.admin()).get(f"/products/{product.pk}/")
    assert admin_page.context["can_add"] is False
    soldout = make.product()
    make.unit(soldout, stock=0)
    assert client.get(f"/products/{soldout.pk}/").context["all_out_of_stock"] is True
    assert client.get("/products/abc/").status_code == 404


# trace: FR-021
def test_add_to_cart_screen_requires_buyer_login(make, client, screen_as):
    """[FR-021] security:
    E-021-01/02 来訪者はSCR-004へ（ログイン後は商品詳細へ戻る）、管理者は権限なし(403)。いずれもカートを変更しない
    """
    unit = make.unit()
    response = client.post(f"/products/{unit.product_id}/add-to-cart/", {"stock_unit_id": unit.pk, "quantity": 1})
    assert response.status_code == 302 and response["Location"] == "/login/"
    assert client.session["mc_login_next"] == f"/products/{unit.product_id}/"
    admin = screen_as(make.admin())
    assert (
        admin.post(f"/products/{unit.product_id}/add-to-cart/", {"stock_unit_id": unit.pk, "quantity": 1}).status_code
        == 403
    )
    from cart.models import CartItem

    assert CartItem.objects.count() == 0


# trace: FR-021
def test_add_to_cart_screen_success_and_errors(make, screen_as):
    """[FR-021] normal-case:
    SCR-002 カートに入れると完了メッセージ（規格・数量）、数量不正・上限超過・在庫不足は理由を表示しカートを変更しな
    い
    """
    buyer = make.buyer()
    client = screen_as(buyer)
    unit = make.unit(stock=12, spec_name="ブルー")
    url = f"/products/{unit.product_id}/add-to-cart/"
    done = client.post(url, {"stock_unit_id": unit.pk, "quantity": " 9 "})
    assert done.status_code == 302 and done["Location"] == f"/products/{unit.product_id}/"
    assert "カートに追加しました（ブルー、9個）。" in client.get(done["Location"]).content.decode()
    invalid = client.post(url, {"stock_unit_id": "", "quantity": "0"})
    assert invalid.context["quantity_error"] == "数量は1以上の整数で入力してください。"
    assert invalid.context["unit_error"] == "規格を選択してください。"
    limit = client.post(url, {"stock_unit_id": unit.pk, "quantity": "2"})
    assert limit.context["page_error"] == "同じ規格は1注文につき10個までです（現在のカート内数量：9個）。"
    small = make.unit(unit.product, stock=1)
    short = client.post(url, {"stock_unit_id": small.pk, "quantity": "2"})
    assert short.context["page_error"] == "在庫が不足しています（現在の在庫数量：1個）。"
    from cart.models import CartItem

    assert list(CartItem.objects.values_list("quantity", flat=True)) == [9]
