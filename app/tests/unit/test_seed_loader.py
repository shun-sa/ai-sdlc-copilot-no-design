# trace: FR-060, NFR-OM-04, NFR-OM-11, NFR-SC-01, NFR-SC-06, NFR-SC-16
"""初期データ一括投入 FR-060（定義ファイルの検証・投入・監査ログ）.

Expected results come from 機能要件 6.26（E-060-01〜E-060-06）, CMN-24/CMN-25,
CMN-39, NFR-SC-01/NFR-SC-06/NFR-SC-16, LOG-05 and the acceptance criteria
AC-UC-013-*. Only fictional verification data is used (Project AI Steering 11).
"""

import io
import json

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from core import constants
from core.models import (
    AuditLog,
    Cart,
    Category,
    Coupon,
    Order,
    Product,
    ProductCategory,
    Sku,
    Supplier,
    User,
)
from core.services import seed_loader

PASSWORD = "Verify2027pass"


# trace: FR-060
def definition(**overrides):
    """違反のない定義ファイルの内容（最小構成）."""
    data = {
        "users": [
            {
                "email": "ops.admin@example.test",
                "password": PASSWORD,
                "name": "検証 管理者",
                "role": "admin",
            }
        ],
        "suppliers": [{"supplier_code": "SUP-001", "supplier_name": "検証商事"}],
        "categories": [{"category_code": "kitchen", "category_name": "キッチン"}],
        "products": [
            {
                "product_code": "PRD-0001",
                "product_name": "ほうろう鍋",
                "category_codes": ["kitchen"],
            }
        ],
        "skus": [
            {
                "sku": "SKU-0001",
                "product_code": "PRD-0001",
                "supplier_code": "SUP-001",
                "variant_name": "24cm",
                "price": 4980,
                "stock_quantity": 12,
            }
        ],
        "coupons": [
            {
                "coupon_code": "SPRING2027",
                "coupon_name": "春の割引",
                "discount_type": "rate",
                "discount_value": 10,
                "valid_from": "2027-04-01T00:00:00",
                "valid_to": "2027-04-30T23:59:59",
            }
        ],
    }
    data.update(overrides)
    return data


# trace: FR-060
def validate_rows(data_name, rows, at):
    """データ名に対応する検証を行い、違反の一覧を返す（6.26.4 手順5〜7）."""
    if data_name == "users":
        return seed_loader.validate_users(rows, True)[0]
    if data_name == "suppliers":
        return seed_loader.validate_suppliers(rows, True)[0]
    if data_name == "categories":
        return seed_loader.validate_categories(rows, True)[0]
    if data_name == "products":
        return seed_loader.validate_products(rows, True, {"kitchen"}, at)[0]
    if data_name == "skus":
        return seed_loader.validate_skus(rows, True, {"PRD-0001"}, {"SUP-001"})[0]
    return seed_loader.validate_coupons(rows, True)[0]


# trace: FR-060
def run_load(tmp_path, data, reset=False):
    """定義ファイルを作成して管理コマンドを実行する（運用者の実行）."""
    path = tmp_path / "initial_data.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    arguments = [str(path)]
    if reset:
        arguments.append("--reset")
    call_command("load_initial_data", *arguments)
    return path


# trace: FR-060
def test_loading_stores_every_row_and_reports_the_counts(factory, tmp_path, capsys):
    """FR-060 6.26.6 / AC-UC-013-001: 件数が定義ファイルと一致する."""
    run_load(tmp_path, definition())
    output = capsys.readouterr().out

    assert User.objects.count() == 1
    assert Supplier.objects.count() == 1
    assert Category.objects.count() == 1
    assert Product.objects.count() == 1
    assert ProductCategory.objects.count() == 1
    assert Sku.objects.count() == 1
    assert Coupon.objects.count() == 1
    assert "利用者=1" in output
    assert "在庫単位=1" in output


# trace: FR-060, NFR-SC-01, NFR-SC-16
def test_loaded_users_can_sign_in_with_the_given_password(factory, tmp_path):
    """AC-UC-013-002 / CMN-06: 記載したパスワードでログインでき、平文では保持しない."""
    run_load(tmp_path, definition())
    user = User.objects.get(email="ops.admin@example.test")
    assert user.role == constants.UserRole.ADMIN
    assert user.check_password(PASSWORD) is True
    assert PASSWORD not in user.password


# trace: FR-060
def test_optional_fields_fall_back_to_their_default(factory, tmp_path):
    """FR-060 手順4 / AC-UC-013-003: 省略した項目は既定値で登録する."""
    run_load(tmp_path, definition())
    product = Product.objects.get(product_code="PRD-0001")
    coupon = Coupon.objects.get(coupon_code="SPRING2027")
    category = Category.objects.get(category_code="kitchen")
    assert product.is_published is True  # 省略時は公開
    assert product.description == ""
    assert coupon.min_purchase_amount == 0
    assert category.sort_order == 0
    assert category.parent is None


# trace: FR-060
def test_rows_are_stored_in_the_order_of_the_definition_file(factory, tmp_path):
    """CMN-39: 定義ファイルの記載順に登録されたものとする."""
    data = definition(
        suppliers=[
            {"supplier_code": "SUP-B", "supplier_name": "B商事"},
            {"supplier_code": "SUP-A", "supplier_name": "A商事"},
        ],
        skus=[],
    )
    run_load(tmp_path, data)
    assert [supplier.supplier_code for supplier in Supplier.objects.order_by("id")] == [
        "SUP-B",
        "SUP-A",
    ]


# trace: FR-060
def test_reset_deletes_existing_data_except_the_audit_log(factory, tmp_path):
    """AC-UC-013-004 / FR-060 手順9: 監査ログ以外の全データを削除してから投入する."""
    buyer = factory.buyer()
    sku = factory.sku(stock_quantity=3)
    cart = factory.cart(buyer)
    factory.cart_item(cart, sku, 1)
    factory.order(buyer, [(sku, 1)])
    AuditLog.objects.create(
        occurred_at=factory.at,
        event_type=constants.AuditEventType.LOGIN_SUCCESS,
        user=None,
        result=constants.AuditResult.SUCCESS,
    )
    audit_before = AuditLog.objects.count()

    run_load(tmp_path, definition(), reset=True)

    assert Order.objects.count() == 0
    assert Cart.objects.count() == 0
    assert User.objects.count() == 1  # 定義ファイルの1件のみ
    assert Sku.objects.count() == 1
    assert AuditLog.objects.count() == audit_before + 1  # 監査ログは残り1件増える


# trace: FR-060
def test_without_reset_a_duplicate_business_key_is_a_violation(factory, tmp_path):
    """AC-UC-013-005 / E-060-05: 登録済みデータとの業務キー重複は違反となる."""
    run_load(tmp_path, definition())
    with pytest.raises(CommandError):
        run_load(tmp_path, definition())
    assert Supplier.objects.count() == 1
    assert Sku.objects.count() == 1


# trace: FR-060
def test_a_single_violation_prevents_every_row_from_being_stored(factory, tmp_path):
    """E-060-04 / AC-UC-013-006: 1行でも違反があれば全件投入しない."""
    data = definition()
    data["skus"].append(
        {
            "sku": "SKU-0002",
            "product_code": "PRD-0001",
            "supplier_code": "SUP-001",
            "variant_name": "20cm",
            "price": -1,  # 値域違反
            "stock_quantity": 3,
        }
    )
    with pytest.raises(CommandError):
        run_load(tmp_path, data)
    assert Sku.objects.count() == 0
    assert User.objects.count() == 0
    assert Supplier.objects.count() == 0


# trace: FR-060
def test_reset_does_not_delete_anything_when_the_file_has_violations(factory, tmp_path):
    """AC-UC-013-007 / E-060-04: 違反があれば削除も投入も行わない."""
    existing = factory.sku(stock_quantity=4)
    data = definition()
    data["coupons"][0]["discount_value"] = 0  # 定率は1以上100以下
    with pytest.raises(CommandError):
        run_load(tmp_path, data, reset=True)
    existing.refresh_from_db()
    assert Sku.objects.filter(id=existing.id).exists()
    assert Coupon.objects.count() == 0


# trace: FR-060
@pytest.mark.parametrize(
    ("data_key", "row", "field"),
    [
        ("users", {"email": "bad", "password": PASSWORD, "name": "名", "role": "admin"}, "email"),
        ("users", {"email": "a@example.test", "password": "short1", "name": "名", "role": "admin"}, "password"),
        ("users", {"email": "a@example.test", "password": PASSWORD, "name": "", "role": "admin"}, "name"),
        ("users", {"email": "a@example.test", "password": PASSWORD, "name": "名", "role": "owner"}, "role"),
        ("suppliers", {"supplier_code": "sup-001", "supplier_name": "検証"}, "supplier_code"),
        ("suppliers", {"supplier_code": "SUP-001", "supplier_name": ""}, "supplier_name"),
        ("categories", {"category_code": "KITCHEN", "category_name": "キッチン"}, "category_code"),
        ("categories", {"category_code": "kitchen", "category_name": "あ" * 51}, "category_name"),
        ("categories", {"category_code": "kitchen", "category_name": "キッチン", "sort_order": 1000}, "sort_order"),
    ],
)
def test_value_range_violations_are_reported_per_field(factory, tmp_path, data_key, row, field):
    """E-060-04: 値域の違反をデータ名・行番号・項目・理由で示す."""
    violations, _ = {
        "users": lambda: seed_loader.validate_users([row], False),
        "suppliers": lambda: seed_loader.validate_suppliers([row], False),
        "categories": lambda: seed_loader.validate_categories([row], False),
    }[data_key]()
    assert any(
        violation.data == data_key and violation.row == 1 and violation.field == field
        for violation in violations
    )


# trace: FR-060
@pytest.mark.parametrize(
    ("data_name", "key_field", "first", "second"),
    [
        (
            "users",
            "email",
            {"email": "dup.user@example.test", "password": PASSWORD, "name": "一番目", "role": "buyer"},
            {"email": "DUP.user@example.test", "password": PASSWORD, "name": "二番目", "role": "buyer"},
        ),
        (
            "suppliers",
            "supplier_code",
            {"supplier_code": "SUP-001", "supplier_name": "一番目"},
            {"supplier_code": "SUP-001", "supplier_name": "二番目"},
        ),
        (
            "categories",
            "category_code",
            {"category_code": "kitchen", "category_name": "一番目"},
            {"category_code": "kitchen", "category_name": "二番目"},
        ),
        (
            "products",
            "product_code",
            {"product_code": "PRD-0001", "product_name": "一番目", "category_codes": ["kitchen"]},
            {"product_code": "PRD-0001", "product_name": "二番目", "category_codes": ["kitchen"]},
        ),
        (
            "skus",
            "sku",
            {
                "sku": "SKU-0001",
                "product_code": "PRD-0001",
                "supplier_code": "SUP-001",
                "variant_name": "一番目",
                "price": 4980,
                "stock_quantity": 12,
            },
            {
                "sku": "SKU-0001",
                "product_code": "PRD-0001",
                "supplier_code": "SUP-001",
                "variant_name": "二番目",
                "price": 5980,
                "stock_quantity": 13,
            },
        ),
        (
            "coupons",
            "coupon_code",
            {
                "coupon_code": "SPRING2027",
                "coupon_name": "一番目",
                "discount_type": "fixed",
                "discount_value": 100,
                "valid_from": "2027-04-01T00:00:00",
                "valid_to": "2027-04-30T23:59:59",
            },
            {
                "coupon_code": "SPRING2027",
                "coupon_name": "二番目",
                "discount_type": "rate",
                "discount_value": 10,
                "valid_from": "2027-05-01T00:00:00",
                "valid_to": "2027-05-31T23:59:59",
            },
        ),
    ],
)
def test_duplicate_keys_inside_the_file_report_the_later_row(
    factory, tmp_path, data_name, key_field, first, second
):
    """E-060-05: 定義ファイル内の業務キー重複は2回目以降の行を違反とする.

    業務キーはデータごとに異なる（6.26.3）。1種類だけを確かめても他の種類の
    判定が失われたことに気づけないため、全データの業務キーを個別に確かめる。
    最初に現れた行は違反としない点も同時に確かめる。
    """
    violations = validate_rows(data_name, [first, second], factory.at)
    duplicates = [
        violation for violation in violations if violation.field == key_field and "重複" in violation.reason
    ]
    assert [violation.row for violation in duplicates] == [2]  # 2回目の行だけ
    assert [violation.row for violation in violations] == [2]  # 他の違反は起きない


# trace: FR-060
def test_the_first_occurrence_of_a_business_key_is_never_a_violation(factory, tmp_path):
    """E-060-05: 同じ業務キーが3行ある場合でも、1行目は違反としない."""
    rows = [
        {"supplier_code": "SUP-001", "supplier_name": "一番目"},
        {"supplier_code": "SUP-001", "supplier_name": "二番目"},
        {"supplier_code": "SUP-001", "supplier_name": "三番目"},
    ]
    violations, _ = seed_loader.validate_suppliers(rows, True)
    assert [violation.row for violation in violations] == [2, 3]


# trace: FR-060
def test_missing_reference_is_a_violation(factory, tmp_path):
    """E-060-05: 参照先の業務キーが存在しない行は違反とする."""
    data = definition()
    data["skus"][0]["product_code"] = "PRD-9999"
    with pytest.raises(CommandError):
        run_load(tmp_path, data)
    assert Sku.objects.count() == 0


# trace: FR-060
def test_category_depth_is_limited_to_three_levels(factory, tmp_path):
    """E-060-05 / FR-060 手順7: 4階層目以降になる分類は違反とする."""
    rows = [
        {"category_code": "l1", "category_name": "1階層"},
        {"category_code": "l2", "category_name": "2階層", "parent_category_code": "l1"},
        {"category_code": "l3", "category_name": "3階層", "parent_category_code": "l2"},
        {"category_code": "l4", "category_name": "4階層", "parent_category_code": "l3"},
    ]
    violations, prepared = seed_loader.validate_categories(rows, True)
    assert [violation.row for violation in violations] == [4]
    assert [item["depth"] for item in prepared[:3]] == [1, 2, 3]


# trace: FR-060
def test_cyclic_categories_are_a_violation(factory, tmp_path):
    """E-060-05 / FR-060 手順7: 親分類をたどって循環する分類は違反とする."""
    rows = [
        {"category_code": "a", "category_name": "A", "parent_category_code": "b"},
        {"category_code": "b", "category_name": "B", "parent_category_code": "a"},
    ]
    violations, _ = seed_loader.validate_categories(rows, True)
    assert any("循環" in violation.reason for violation in violations)


# trace: FR-060
def test_duplicate_category_name_in_the_same_parent_is_a_violation(factory, tmp_path):
    """E-060-05: 同じ親分類の中で分類名が重複する行は違反とする."""
    rows = [
        {"category_code": "a", "category_name": "同じ名前"},
        {"category_code": "b", "category_name": "同じ名前"},
    ]
    violations, _ = seed_loader.validate_categories(rows, True)
    assert any(violation.field == "category_name" and violation.row == 2 for violation in violations)


# trace: FR-060
def test_coupon_period_order_is_validated(factory, tmp_path):
    """E-060-04: 有効開始日時＞有効終了日時は違反とする."""
    rows = [
        {
            "coupon_code": "BADPERIOD",
            "coupon_name": "逆転",
            "discount_type": "fixed",
            "discount_value": 100,
            "valid_from": "2027-05-01T00:00:00",
            "valid_to": "2027-04-01T00:00:00",
        }
    ]
    violations, _ = seed_loader.validate_coupons(rows, True)
    assert any(violation.field == "valid_from" for violation in violations)


# trace: FR-060, NFR-SC-06
def test_violations_never_contain_the_offending_value(factory, tmp_path):
    """NFR-SC-06 / E-060-04: 違反の提示に項目の値（個人情報・パスワード）を含めない.

    NFR-SC-06 は初期データ一括投入の結果通知にも、パスワード・メールアドレス・
    氏名を出力しないことを求める。違反が1件も起きない行で判定しても何も確かめ
    られないため、各項目が確かに違反する行を与えて違反の発生そのものを先に確認
    する。
    """
    forbidden_password = "secretpassword"  # 数字を含まない（6.26.3 の違反）
    forbidden_name = "秘密 太郎" * 11  # 50文字超（6.26.3 の違反）
    forbidden_email = "SECRET.person@@example.test"  # 形式が不正（6.26.3 の違反）
    duplicated_email = "Dup.Secret@example.test"
    rows = [
        {
            "email": forbidden_email,
            "password": forbidden_password,
            "name": forbidden_name,
            "role": "buyer",
        },
        {
            "email": duplicated_email,
            "password": PASSWORD,
            "name": "重複 太郎",
            "role": "buyer",
        },
        {
            "email": duplicated_email,
            "password": PASSWORD,
            "name": "重複 次郎",
            "role": "buyer",
        },
    ]
    violations, _ = seed_loader.validate_users(rows, True)

    # 値を隠していることを確かめる前に、違反が実際に起きていることを確かめる。
    assert {(violation.row, violation.field) for violation in violations} == {
        (1, "email"),
        (1, "password"),
        (1, "name"),
        (3, "email"),
    }
    duplicate = next(violation for violation in violations if violation.row == 3)
    assert "重複" in duplicate.reason

    text = " ".join(violation.as_text() for violation in violations)
    assert text  # 空文字列に対する判定になっていないこと
    assert forbidden_password not in text
    assert "secret.person" not in text.lower()
    assert "dup.secret" not in text.lower()
    assert "秘密 太郎" not in text
    assert "重複 太郎" not in text and "重複 次郎" not in text


# trace: FR-060, NFR-SC-06, NFR-OM-11
def test_a_failed_load_reports_the_violation_without_the_personal_data(
    factory, tmp_path, capture_logs
):
    """NFR-SC-06: 一括投入の結果通知・ログ・監査ログのいずれにも値を出力しない.

    E-060-04 の異常終了時に運用者へ返る文言、LOG-05 の実行ログ、CMN-24 の監査
    ログの3か所を同じ基準で確かめる。
    """
    records = capture_logs("minicommerce.job")
    secret_email = "Leak.Person@example.test"
    secret_name = "漏洩 太郎"
    secret_password = "leakedpassword"  # 数字を含まない（違反）
    data = definition()
    data["users"] = [
        {
            "email": secret_email,
            "password": secret_password,
            "name": secret_name,
            "role": "buyer",
        }
    ]
    path = tmp_path / "initial_data.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    output = io.StringIO()

    with pytest.raises(CommandError):
        call_command("load_initial_data", str(path), stdout=output, stderr=output)

    notification = output.getvalue()
    violation_lines = [
        line for line in notification.splitlines() if "利用者" in line and "password" in line
    ]
    assert violation_lines  # 6.26.5: 違反をデータ名・行番号・項目名・理由で示している
    assert "1" in violation_lines[0]
    log_line = json.dumps(records[-1].violations, ensure_ascii=False)
    assert records[-1].result == "error"
    assert records[-1].violations  # 違反が1件以上記録されている
    audit_detail = AuditLog.objects.get(
        event_type=constants.AuditEventType.INITIAL_DATA_LOAD
    ).detail

    for secret in (secret_password, secret_name, "leak.person", "Leak.Person"):
        assert secret not in notification
        assert secret not in log_line
        assert secret not in audit_detail
    assert User.objects.count() == 0


# trace: FR-060
def test_audit_log_records_the_successful_load_without_personal_data(factory, tmp_path):
    """CMN-24 / CMN-25 / AC-UC-013-008: 成功を監査ログに1件記録する."""
    run_load(tmp_path, definition())
    log = AuditLog.objects.get(event_type=constants.AuditEventType.INITIAL_DATA_LOAD)
    assert log.result == constants.AuditResult.SUCCESS
    assert log.user is None
    assert "利用者=1" in log.detail
    assert PASSWORD not in log.detail
    assert "ops.admin@example.test" not in log.detail


# trace: FR-060
def test_audit_log_records_a_failed_load(factory, tmp_path):
    """FR-060 6.26.6 異常終了 / AC-UC-013-008: 失敗も監査ログに1件記録する."""
    data = definition()
    data["skus"][0]["stock_quantity"] = 100000  # 0..99,999 の範囲外
    with pytest.raises(CommandError):
        run_load(tmp_path, data)
    log = AuditLog.objects.get(event_type=constants.AuditEventType.INITIAL_DATA_LOAD)
    assert log.result == constants.AuditResult.FAILURE
    assert "利用者=0" in log.detail


# trace: FR-060
def test_unreadable_definition_file_is_an_error(factory, tmp_path):
    """E-060-02 / E-060-03 / AC-UC-013-009: 読み込めない・解釈できない場合は失敗."""
    missing = tmp_path / "missing.json"
    with pytest.raises(CommandError):
        call_command("load_initial_data", str(missing))
    broken = tmp_path / "broken.json"
    broken.write_text("{ not json", encoding="utf-8")
    with pytest.raises(CommandError):
        call_command("load_initial_data", str(broken))
    not_an_object = tmp_path / "array.json"
    not_an_object.write_text("[]", encoding="utf-8")
    with pytest.raises(CommandError):
        call_command("load_initial_data", str(not_an_object))
    assert User.objects.count() == 0
    assert AuditLog.objects.filter(result=constants.AuditResult.FAILURE).count() == 3


# trace: FR-060, NFR-OM-11
def test_job_log_reports_the_counts_without_values(factory, tmp_path, capture_logs):
    """LOG-05 / NFR-SC-06: 投入件数と違反内容（値は含めない）を記録する."""
    records = capture_logs("minicommerce.job")
    run_load(tmp_path, definition())
    success = records[-1]
    assert success.log == "LOG-05"
    assert success.result == "success"
    assert success.counts["利用者"] == 1
    assert success.violations == []

    data = definition()
    data["users"][0]["password"] = "short1"
    with pytest.raises(CommandError):
        run_load(tmp_path, data)
    failure = records[-1]
    assert failure.result == "error"
    assert failure.violations[0]["data"] == "利用者"
    assert failure.violations[0]["row"] == 1
    assert "short1" not in json.dumps(failure.violations, ensure_ascii=False)


# trace: FR-060
def test_empty_definition_file_is_accepted_as_zero_rows(factory, tmp_path):
    """FR-060 手順3: 記載のないデータは0行として扱う."""
    run_load(tmp_path, {})
    assert User.objects.count() == 0
    log = AuditLog.objects.get(event_type=constants.AuditEventType.INITIAL_DATA_LOAD)
    assert log.result == constants.AuditResult.SUCCESS


# trace: FR-060
@pytest.mark.parametrize(
    ("value", "expected"),
    [("1234", 1234), (1234, 1234), ("１２", None), ("", None), (None, None), (True, None), ("-1", None)],
)
def test_integer_values_of_the_file_are_half_width_digits(value, expected):
    """CMN-15 / E-060-04: 数値として解釈できない値は違反（システムエラーにしない）."""
    assert seed_loader.parse_int_value(value) == expected


# trace: FR-060
@pytest.mark.parametrize(
    ("value", "expected"),
    [("true", True), ("公開", True), ("false", False), ("非公開", False), (None, "default"), ("maybe", None)],
)
def test_publication_flag_values_of_the_file(value, expected):
    """FR-060 6.26.3 / E-060-04: 公開状態として解釈できない値は違反とする."""
    result = seed_loader.parse_bool_value(value, True)
    assert result == (True if expected == "default" else expected)


# trace: FR-060
def test_datetime_values_without_offset_are_japanese_time(factory):
    """CMN-29 / FR-060 6.26.3: 日時は日本時間として解釈する."""
    parsed = seed_loader.parse_datetime_value("2027-04-30T23:59:59")
    assert parsed.utcoffset().total_seconds() == 9 * 60 * 60
    assert parsed.microsecond == 0
    assert seed_loader.parse_datetime_value("not a date") is None
    assert seed_loader.parse_datetime_value("") is None


# trace: FR-060
def test_load_result_counts_text_lists_every_data_kind(factory, tmp_path):
    """FR-060 6.26.5: 投入件数はデータ別に示す."""
    result = seed_loader.load(definition(), reset=True, at=factory.at)
    assert result.succeeded is True
    text = result.counts_text()
    for label in ("利用者", "仕入先", "商品分類", "商品", "商品分類所属", "在庫単位", "クーポン"):
        assert label in text


# trace: FR-060
def test_violation_text_names_the_data_row_and_field(factory):
    """E-060-04 / E-060-05: 違反はデータ名・行番号・項目名・理由で示す."""
    violation = seed_loader.Violation("skus", 3, "price", "0以上9,999,999以下の整数で指定してください。")
    text = violation.as_text()
    assert "在庫単位" in text and "行3" in text and "price" in text
