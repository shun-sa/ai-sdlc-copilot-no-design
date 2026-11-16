# trace: FR-010, FR-011, FR-012, FR-026, FR-040, NFR-PF-08, NFR-SC-03
"""商品カタログ FR-010 / FR-011 / FR-012 と在庫単位一覧 FR-040.

Expected results come from 機能要件 6.5〜6.7, 6.20, CMN-35/CMN-36, BR-17 and
the acceptance criteria AC-UC-003-*, AC-UC-010-*.
"""

from datetime import timedelta

import pytest

from core import constants, errors
from core.errors import AppError
from core.services import catalog


# trace: FR-011
def published_product_with_stock(factory, name="検証商品", price=1000, stock=5, categories=()):
    """公開かつ在庫単位を持つ商品（FR-011 の対象）."""
    product = factory.product(name=name, categories=categories)
    factory.sku(product=product, price=price, stock_quantity=stock)
    return product


# trace: FR-010
def test_categories_are_returned_in_tree_order_with_their_depth(factory):
    """FR-010 6.5.4 / AC-UC-003-001: 表示順→分類名→登録順で深さ優先に並べる."""
    kitchen = factory.category(name="キッチン", sort_order=1)
    factory.category(name="リビング", sort_order=2)
    pans = factory.category(name="鍋", parent=kitchen, sort_order=1)
    factory.category(name="フライパン", parent=pans, sort_order=1)

    nodes = catalog.list_categories()
    assert [(node.category.category_name, node.depth) for node in nodes] == [
        ("キッチン", 1),
        ("鍋", 2),
        ("フライパン", 3),
        ("リビング", 1),
    ]


# trace: FR-010
def test_category_list_is_empty_when_nothing_is_registered(db):
    """AC-UC-003-002: 分類が0件のときは空の一覧とする."""
    assert catalog.list_categories() == []


# trace: FR-011
def test_only_published_products_with_a_sku_are_listed(factory):
    """REF-07 / AC-UC-003-003: 公開かつ在庫単位を持つ商品だけを返す."""
    visible = published_product_with_stock(factory, name="公開商品")
    hidden = factory.product(name="非公開商品", is_published=False)
    factory.sku(product=hidden)
    factory.product(name="在庫単位なし")

    page = catalog.search_products()
    assert [summary.product.id for summary in page.results] == [visible.id]


# trace: FR-011
def test_category_condition_includes_descendant_categories_without_duplicates(factory):
    """AC-UC-003-004: 分類指定は配下の分類の商品を含み、重複しない."""
    parent = factory.category(name="キッチン")
    child = factory.category(name="鍋", parent=parent)
    product = published_product_with_stock(factory, name="両方の分類", categories=[parent, child])
    published_product_with_stock(factory, name="別分類の商品")

    page = catalog.search_products(category_id=parent.id)
    assert [summary.product.id for summary in page.results] == [product.id]
    assert page.total_count == 1


# trace: FR-011
@pytest.mark.parametrize("keyword", ["ほうろう", "ろう鍋", " ほうろう "])
def test_keyword_matches_partially_and_ignores_surrounding_space(factory, keyword):
    """AC-UC-003-005: キーワードは部分一致、前後の空白を除去する."""
    product = published_product_with_stock(factory, name="ほうろう鍋 24cm")
    published_product_with_stock(factory, name="ステンレス鍋")
    page = catalog.search_products(keyword=keyword)
    assert [summary.product.id for summary in page.results] == [product.id]


# trace: FR-011
def test_keyword_is_case_insensitive_and_searches_the_description(factory):
    """AC-UC-003-005: 英字の大文字小文字を区別せず、商品説明も対象とする."""
    product = factory.product(name="Enamel Pot", description="キッチン用の HOLLOW 容器")
    factory.sku(product=product)
    assert catalog.search_products(keyword="enamel").total_count == 1
    assert catalog.search_products(keyword="hollow").total_count == 1


# trace: FR-011
def test_keyword_symbols_are_treated_as_characters(factory):
    """AC-UC-003-006: キーワード中の記号を文字そのものとして扱う（万能文字にしない）."""
    product = published_product_with_stock(factory, name="100%コットン")
    published_product_with_stock(factory, name="綿のふきん")
    page = catalog.search_products(keyword="%")
    assert [summary.product.id for summary in page.results] == [product.id]


# trace: FR-011
def test_sort_orders_and_the_tie_break_by_registration_order(factory):
    """AC-UC-003-007 / CMN-36 / CMN-39: 並び順4種と同値時の登録順."""
    first = factory.product(name="B商品", registered_at=factory.at - timedelta(days=2))
    factory.sku(product=first, price=500)
    second = factory.product(name="A商品", registered_at=factory.at - timedelta(days=1))
    factory.sku(product=second, price=1500)
    third = factory.product(name="C商品", registered_at=factory.at)
    factory.sku(product=third, price=500)

    def ids(sort):
        return [summary.product.id for summary in catalog.search_products(sort=sort).results]

    assert ids(constants.ProductSort.NEWEST) == [third.id, second.id, first.id]
    assert ids(constants.ProductSort.PRICE_ASC) == [first.id, third.id, second.id]
    assert ids(constants.ProductSort.PRICE_DESC) == [second.id, first.id, third.id]
    assert ids(constants.ProductSort.NAME) == [second.id, first.id, third.id]


# trace: FR-011, NFR-PF-08
def test_product_list_uses_twenty_rows_per_page(factory):
    """AC-UC-003-008 / CMN-35: 1ページ20件、総ページ数を超えるページは空."""
    for index in range(21):
        published_product_with_stock(factory, name=f"商品{index:02d}")
    first = catalog.search_products(page=1)
    assert (len(first.results), first.page_size, first.total_count, first.total_pages) == (
        20,
        20,
        21,
        2,
    )
    assert len(catalog.search_products(page=2).results) == 1
    assert catalog.search_products(page=3).results == []


# trace: FR-011
@pytest.mark.parametrize(
    ("conditions", "field", "rule"),
    [
        ({"sort": "cheapest"}, "sort", "並び順の指定"),
        ({"page": "0"}, "page", "1以上の整数"),
        ({"page": "abc"}, "page", "1以上の整数"),
        ({"category_id": 999999}, "category_id", "登録済みの商品分類"),
        ({"category_id": "abc"}, "category_id", "登録済みの商品分類"),
        ({"keyword": "あ" * 51}, "keyword", "50文字以下"),
    ],
)
def test_invalid_search_conditions_are_input_errors(factory, conditions, field, rule):
    """AC-UC-003-009〜011: 不正な検索条件は入力エラー（どの条件かまで確認）."""
    with pytest.raises(AppError) as raised:
        catalog.search_products(**conditions)
    assert raised.value.code == errors.VALIDATION_ERROR
    assert rule in raised.value.field_reasons()[field][0]


# trace: FR-011
def test_keyword_of_fifty_characters_is_accepted(factory):
    """AC-UC-003-011: キーワードの文字数境界（50文字は受け付ける）."""
    page = catalog.search_products(keyword="あ" * 50)
    assert page.total_count == 0


# trace: FR-011
def test_all_invalid_conditions_are_reported_together(factory):
    """CMN-16 / AC-UC-003-012: 複数の検索条件の不備を全項目分通知する."""
    with pytest.raises(AppError) as raised:
        catalog.search_products(sort="cheapest", page="0", keyword="あ" * 51)
    assert set(raised.value.field_reasons()) == {"sort", "page", "keyword"}


# trace: FR-011, FR-026
def test_summary_reports_the_lowest_price_and_its_tax_included_value(factory):
    """AC-UC-003-013 / BR-17: 最低価格と税込価格（1円未満切り捨て）を返す."""
    product = factory.product(name="複数規格")
    factory.sku(product=product, price=1980, stock_quantity=3)
    factory.sku(product=product, price=999, stock_quantity=3)

    summary = catalog.search_products().results[0]
    assert summary.min_price == 999
    assert summary.min_price_incl_tax == 1098  # 999 * 110 / 100 = 1098.9 → 1098


# trace: FR-011
def test_product_is_out_of_stock_when_every_sku_is_empty(factory):
    """AC-UC-003-014: 在庫数量0の在庫単位だけを持つ商品は在庫切れとなる."""
    empty = published_product_with_stock(factory, name="在庫切れ", stock=0)
    available = published_product_with_stock(factory, name="在庫あり", stock=1)
    stock_by_product = {
        summary.product.id: summary.in_stock for summary in catalog.search_products().results
    }
    assert stock_by_product[empty.id] is False
    assert stock_by_product[available.id] is True


# trace: FR-012
def test_product_detail_lists_the_skus_in_ascending_sku_order(factory):
    """AC-UC-003-015 / CMN-36: 在庫単位は SKU 昇順で返す."""
    product = factory.product(name="詳細対象", categories=[factory.category(name="キッチン")])
    factory.sku(product=product, code="SKU-B", price=1000, stock_quantity=0)
    factory.sku(product=product, code="SKU-A", price=2000, stock_quantity=3)

    detail = catalog.get_product_detail(product.id)
    assert [view.sku.sku for view in detail.skus] == ["SKU-A", "SKU-B"]
    assert [view.in_stock for view in detail.skus] == [True, False]
    assert detail.skus[0].price_incl_tax == 2200
    assert [category.category_name for category in detail.categories] == ["キッチン"]


# trace: FR-012
def test_unpublished_missing_and_sku_less_products_are_not_found(factory):
    """AC-UC-003-016 / CMN-18: 非公開・在庫単位なし・存在しない商品は対象なし."""
    hidden = factory.product(is_published=False)
    factory.sku(product=hidden)
    without_sku = factory.product()

    messages = set()
    for product_id in (hidden.id, without_sku.id, 999999, "abc"):
        with pytest.raises(AppError) as raised:
            catalog.get_product_detail(product_id)
        assert raised.value.code == errors.NOT_FOUND
        messages.add(raised.value.message)
    assert len(messages) == 1  # 区別しない


# trace: FR-040
def test_sku_list_contains_unpublished_products_in_sku_order(factory):
    """AC-UC-010-001 / REF-11: 非公開商品を含む全在庫単位を SKU昇順で返す."""
    admin = factory.admin()
    hidden = factory.product(is_published=False)
    factory.sku(product=hidden, code="SKU-B")
    factory.sku(code="SKU-A")

    page = catalog.search_skus(admin)
    assert [sku.sku for sku in page.results] == ["SKU-A", "SKU-B"]


# trace: FR-040
def test_sku_condition_is_a_case_insensitive_prefix_match(factory):
    """AC-UC-010-002: SKU は前方一致で大文字小文字を区別しない."""
    admin = factory.admin()
    factory.sku(code="ABC-001")
    factory.sku(code="XYZ-ABC")
    page = catalog.search_skus(admin, sku="abc")
    assert [sku.sku for sku in page.results] == ["ABC-001"]


# trace: FR-040
def test_product_name_condition_is_a_case_insensitive_partial_match(factory):
    """AC-UC-010-003: 商品名は部分一致で大文字小文字を区別しない."""
    admin = factory.admin()
    factory.sku(product=factory.product(name="Enamel Pot"), code="SKU-E")
    factory.sku(product=factory.product(name="木のまな板"), code="SKU-W")
    page = catalog.search_skus(admin, product_name="enamel")
    assert [sku.sku for sku in page.results] == ["SKU-E"]


# trace: FR-040
def test_supplier_condition_is_an_exact_match(factory):
    """AC-UC-010-004: 仕入先は完全一致で絞り込む."""
    admin = factory.admin()
    supplier = factory.supplier(name="検証商事")
    factory.sku(code="SKU-S", supplier=supplier)
    factory.sku(code="SKU-T")
    page = catalog.search_skus(admin, supplier_id=supplier.id)
    assert [sku.sku for sku in page.results] == ["SKU-S"]


# trace: FR-040
def test_low_stock_condition_includes_five_and_excludes_six(factory):
    """AC-UC-010-005 / BP-09: 低在庫は在庫数量5個以下（5を含み6を含まない）."""
    admin = factory.admin()
    factory.sku(code="SKU-5", stock_quantity=5)
    factory.sku(code="SKU-6", stock_quantity=6)
    page = catalog.search_skus(admin, low_stock_only="true")
    assert [sku.sku for sku in page.results] == ["SKU-5"]


# trace: FR-040
def test_sku_conditions_are_combined_with_and(factory):
    """AC-UC-010-006: 複数の検索条件は「かつ」で絞り込む."""
    admin = factory.admin()
    supplier = factory.supplier()
    factory.sku(code="AAA-1", supplier=supplier, stock_quantity=1)
    factory.sku(code="AAA-2", stock_quantity=1)
    page = catalog.search_skus(admin, sku="aaa", supplier_id=supplier.id, low_stock_only="true")
    assert [sku.sku for sku in page.results] == ["AAA-1"]


# trace: FR-040, NFR-PF-08
def test_sku_list_uses_fifty_rows_per_page(factory):
    """AC-UC-010-007 / NFR-PF-08: 1ページ50件、総ページ数を超えるページは空."""
    admin = factory.admin()
    product = factory.product()
    supplier = factory.supplier()
    for index in range(51):
        factory.sku(product=product, supplier=supplier, code=f"SKU-{index:04d}")
    first = catalog.search_skus(admin, page=1)
    assert (len(first.results), first.page_size, first.total_pages) == (50, 50, 2)
    assert len(catalog.search_skus(admin, page=2).results) == 1
    assert catalog.search_skus(admin, page=3).results == []


# trace: FR-040
@pytest.mark.parametrize(
    ("conditions", "field", "rule"),
    [
        ({"sku": "A" * 33}, "sku", "32文字以下"),
        ({"product_name": "あ" * 101}, "product_name", "100文字以下"),
        ({"supplier_id": 999999}, "supplier_id", "登録済みの仕入先"),
        ({"low_stock_only": "maybe"}, "low_stock_only", "低在庫のみの指定"),
        ({"page": "0"}, "page", "1以上の整数"),
    ],
)
def test_invalid_sku_conditions_are_input_errors(factory, conditions, field, rule):
    """AC-UC-010-009: 検索条件・ページ指定が不正な場合は入力エラー（理由まで確認）."""
    admin = factory.admin()
    with pytest.raises(AppError) as raised:
        catalog.search_skus(admin, **conditions)
    assert raised.value.code == errors.VALIDATION_ERROR
    assert rule in raised.value.field_reasons()[field][0]


# trace: FR-040, NFR-SC-03
def test_sku_list_and_suppliers_are_for_administrators_only(factory):
    """AC-UC-010-010 / AC-UC-010-011 / REF-04: 購入者・未ログインは利用できない."""
    for call in (catalog.search_skus, catalog.list_suppliers):
        with pytest.raises(AppError) as unauthenticated:
            call(None)
        assert unauthenticated.value.code == errors.AUTHENTICATION_REQUIRED
        with pytest.raises(AppError) as forbidden:
            call(factory.buyer())
        assert forbidden.value.code == errors.PERMISSION_DENIED


# trace: FR-040
def test_supplier_list_is_ordered_by_supplier_code(factory):
    """FR-040 / CMN-36: 仕入先は仕入先コードの文字コード順で返す."""
    admin = factory.admin()
    factory.supplier(code="SUP-B")
    factory.supplier(code="SUP-A")
    assert [supplier.supplier_code for supplier in catalog.list_suppliers(admin)] == [
        "SUP-A",
        "SUP-B",
    ]


# trace: FR-040
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, False),
        ("", False),
        ("true", True),
        ("指定する", True),
        ("false", False),
        ("maybe", None),
        (True, True),
        (False, False),
    ],
)
def test_parse_flag_reads_the_optional_on_off_condition(value, expected):
    """FR-040 6.20.3: 低在庫のみは指定あり／なしのいずれかとして判定する."""
    assert catalog.parse_flag(value) is expected


# trace: FR-040
def test_low_stock_flag_of_a_sku_follows_the_threshold(factory):
    """BP-09: 在庫数量5個以下を低在庫として示す."""
    assert factory.sku(stock_quantity=5).is_low_stock is True
    assert factory.sku(stock_quantity=6).is_low_stock is False
