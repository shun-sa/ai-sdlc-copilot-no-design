# trace: FR-060, NFR-SC-16
"""初期データ一括投入の値域・一意性・参照整合性（FR-060 6.26.3 の各条件）.

FR-060 は「全データの全行が 6.26.3 の値域・一意性・参照整合性を満たす」ことを
事前条件とし、違反は全件（データ名・行番号・項目・理由）を示して何も投入しない
（E-060-04, E-060-05）。ここでは条件ごとに1つだけ違反する行を与え、その条件が
実際に判定されていることを確認する（別の条件が先に成立して通る状態を防ぐ）。
"""

import pytest

from core.services import seed_loader


# trace: FR-060
def violated_fields(violations):
    """検出された違反の（データ名, 行番号, 項目）の集合."""
    return {(item.data, item.row, item.field) for item in violations}


# trace: FR-060
def product_row(**overrides):
    """条件を満たす商品の行（上書きした項目だけが違反となる）."""
    row = {
        "product_code": "PRD-0001",
        "product_name": "検証商品",
        "description": "",
        "is_published": True,
        "category_codes": [],
        "registered_at": "2027-04-01T00:00:00",
    }
    row.update(overrides)
    return row


# trace: FR-060
def sku_row(**overrides):
    """条件を満たす在庫単位の行."""
    row = {
        "sku": "SKU-0001",
        "product_code": "PRD-0001",
        "supplier_code": "SUP-001",
        "variant_name": "24cm",
        "price": 1000,
        "stock_quantity": 10,
    }
    row.update(overrides)
    return row


# trace: FR-060
def coupon_row(**overrides):
    """条件を満たすクーポンの行."""
    row = {
        "coupon_code": "SPRING2027",
        "coupon_name": "春の割引",
        "discount_type": "rate",
        "discount_value": 10,
        "min_purchase_amount": 0,
        "valid_from": "2027-04-01T00:00:00",
        "valid_to": "2027-04-30T23:59:59",
    }
    row.update(overrides)
    return row


# trace: FR-060
@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"product_code": "prd-0001"}, "product_code"),  # 英大文字・数字・ハイフンのみ
        ({"product_code": "P" * 21}, "product_code"),  # 20文字以下
        ({"product_code": ""}, "product_code"),  # 必須
        ({"product_name": ""}, "product_name"),  # 1文字以上
        ({"product_name": "あ" * 101}, "product_name"),  # 100文字以下
        ({"description": "あ" * 2001}, "description"),  # 2000文字以下
        ({"is_published": "maybe"}, "is_published"),  # 公開／非公開のいずれか
        ({"registered_at": "not-a-moment"}, "registered_at"),  # 日時として解釈できる
        ({"category_codes": "kitchen"}, "category_codes"),  # 分類コードの配列
        ({"category_codes": ["unknown"]}, "category_codes"),  # 定義ファイル内に存在する
        ({"category_codes": ["kitchen", "kitchen"]}, "category_codes"),  # 重複しない
    ],
)
def test_product_rows_are_validated_field_by_field(db, factory, overrides, field):
    """FR-060 6.26.3 商品: 各条件の違反をその項目の違反として記録する."""
    violations, _prepared = seed_loader.validate_products(
        [product_row(**overrides)], True, {"kitchen"}, factory.at
    )
    assert ("products", 1, field) in violated_fields(violations)


# trace: FR-060
def test_a_valid_product_row_has_no_violation(db, factory):
    """FR-060 6.26.3 商品: 条件を満たす行は違反としない（対照）."""
    violations, prepared = seed_loader.validate_products(
        [product_row(category_codes=["kitchen"])], True, {"kitchen"}, factory.at
    )
    assert violations == []
    assert prepared[0]["category_codes"] == ["kitchen"]
    assert prepared[0]["is_published"] is True


# trace: FR-060
@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"sku": "sku-0001"}, "sku"),  # 英大文字・数字・ハイフンのみ
        ({"sku": "S" * 33}, "sku"),  # 32文字以下
        ({"sku": ""}, "sku"),  # 必須
        ({"product_code": "PRD-9999"}, "product_code"),  # 参照先が存在する
        ({"supplier_code": "SUP-999"}, "supplier_code"),  # 参照先が存在する
        ({"variant_name": ""}, "variant_name"),  # 1文字以上
        ({"variant_name": "あ" * 51}, "variant_name"),  # 50文字以下
        ({"price": -1}, "price"),  # 0以上
        ({"price": 10_000_000}, "price"),  # 9,999,999以下
        ({"price": "千円"}, "price"),  # 整数として解釈できる
        ({"stock_quantity": -1}, "stock_quantity"),  # 0以上
        ({"stock_quantity": 100_000}, "stock_quantity"),  # 99,999以下
    ],
)
def test_sku_rows_are_validated_field_by_field(db, overrides, field):
    """FR-060 6.26.3 在庫単位: 各条件の違反をその項目の違反として記録する."""
    violations, _prepared = seed_loader.validate_skus(
        [sku_row(**overrides)], True, {"PRD-0001"}, {"SUP-001"}
    )
    assert ("skus", 1, field) in violated_fields(violations)


# trace: FR-060
def test_a_valid_sku_row_has_no_violation(db):
    """FR-060 6.26.3 在庫単位: 条件を満たす行は違反としない（対照）."""
    violations, prepared = seed_loader.validate_skus(
        [sku_row()], True, {"PRD-0001"}, {"SUP-001"}
    )
    assert violations == []
    assert prepared[0]["price"] == 1000


# trace: FR-060
@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"coupon_code": "spring"}, "coupon_code"),  # 英大文字・数字・ハイフンのみ
        ({"coupon_code": "C" * 21}, "coupon_code"),  # 20文字以下
        ({"coupon_code": ""}, "coupon_code"),  # 必須
        ({"coupon_name": ""}, "coupon_name"),  # 1文字以上
        ({"coupon_name": "あ" * 51}, "coupon_name"),  # 50文字以下
        ({"discount_type": "percent"}, "discount_type"),  # 定額または定率
        ({"discount_type": "rate", "discount_value": 0}, "discount_value"),  # 定率は1以上
        ({"discount_type": "rate", "discount_value": 101}, "discount_value"),  # 定率は100以下
        ({"discount_type": "fixed", "discount_value": 0}, "discount_value"),  # 定額は1以上
        (
            {"discount_type": "fixed", "discount_value": 10_000_000},
            "discount_value",
        ),  # 定額は9,999,999以下
        ({"min_purchase_amount": -1}, "min_purchase_amount"),  # 0以上
        ({"min_purchase_amount": 10_000_000}, "min_purchase_amount"),  # 9,999,999以下
        ({"valid_from": "not-a-moment"}, "valid_from"),  # 日時として解釈できる
        ({"valid_to": "not-a-moment"}, "valid_to"),  # 日時として解釈できる
        (
            {"valid_from": "2027-05-01T00:00:00", "valid_to": "2027-04-01T00:00:00"},
            "valid_from",
        ),  # 有効開始日時 ≦ 有効終了日時
    ],
)
def test_coupon_rows_are_validated_field_by_field(db, overrides, field):
    """FR-060 6.26.3 クーポン: 各条件の違反をその項目の違反として記録する."""
    violations, _prepared = seed_loader.validate_coupons([coupon_row(**overrides)], True)
    assert ("coupons", 1, field) in violated_fields(violations)


# trace: FR-060
def test_a_valid_coupon_row_has_no_violation(db):
    """FR-060 6.26.3 クーポン: 条件を満たす行は違反としない（対照）."""
    violations, prepared = seed_loader.validate_coupons([coupon_row()], True)
    assert violations == []
    assert prepared[0]["min_purchase_amount"] == 0


# trace: FR-060
def test_a_category_with_an_unknown_parent_is_a_reference_violation(db):
    """FR-060 6.26.3 / E-060-05: 親の分類コードが存在しない行は違反とする."""
    rows = [{"category_code": "child", "category_name": "子", "parent_category_code": "none"}]
    violations, _prepared = seed_loader.validate_categories(rows, True)
    assert ("categories", 1, "parent_category_code") in violated_fields(violations)


# trace: FR-060
def test_an_empty_email_is_reported_once_as_a_value_violation(db):
    """FR-060 6.26.3 利用者 / E-060-04: 未入力のメールアドレスは値域違反のみとする."""
    rows = [{"email": "", "password": "Verify2027pass", "name": "検証", "role": "buyer"}]
    violations, _prepared = seed_loader.validate_users(rows, True)
    fields = [item.field for item in violations]
    assert fields.count("email") == 1  # 重複判定は行わない


# trace: FR-060
@pytest.mark.parametrize(
    ("value", "expected"),
    [(True, True), (False, False)],
)
def test_boolean_values_of_the_file_are_accepted(value, expected):
    """FR-060 6.26.3: 公開状態は定義ファイルの真偽値でも指定できる."""
    assert seed_loader.parse_bool_value(value, not expected) is expected


# trace: FR-060
def test_a_moment_with_an_offset_is_kept_as_given():
    """CMN-29 / FR-060 6.26.3: 時差を明記した日時はその時刻として解釈する."""
    parsed = seed_loader.parse_datetime_value("2027-04-01T00:00:00+09:00")
    assert parsed.utcoffset().total_seconds() == 9 * 60 * 60
    assert parsed.hour == 0


# trace: FR-060
def test_a_data_key_that_is_not_a_list_is_read_as_zero_rows():
    """FR-060 手順3: 記載のないデータ・配列でない記載は0行として扱う."""
    assert seed_loader.rows_of({"skus": "not-a-list"}, "skus") == []
    assert seed_loader.rows_of({}, "skus") == []
    assert seed_loader.rows_of({"skus": [{"sku": "SKU-1"}, "broken"]}, "skus") == [
        {"sku": "SKU-1"},
        {},
    ]


# trace: FR-060
def test_a_category_tree_is_stored_with_its_parent(db, factory, tmp_path):
    """FR-060 手順10 / 6.26.3: 親分類を指定した分類は親に関連付けて登録する."""
    import json

    from django.core.management import call_command

    from core.models import Category

    path = tmp_path / "initial_data.json"
    path.write_text(
        json.dumps(
            {
                "categories": [
                    {"category_code": "kitchen", "category_name": "キッチン"},
                    {
                        "category_code": "pans",
                        "category_name": "鍋",
                        "parent_category_code": "kitchen",
                    },
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    call_command("load_initial_data", str(path))

    child = Category.objects.get(category_code="pans")
    assert child.parent.category_code == "kitchen"
    assert (child.depth, child.parent.depth) == (2, 1)
