# trace: FR-060, NFR-OM-04, NFR-OM-13, NFR-SC-01, NFR-SC-06, NFR-SC-16, NFR-SC-23, NFR-EN-04, DR-001, DR-003, DR-015
"""Unit tests of FR-060 初期データ一括投入 (``manage.py load_initial_data``): definition file reading, value and
integrity validation of every row, the reset option, audit logging and the all-or-nothing behaviour."""

import json
from io import StringIO

import pytest
from django.contrib.auth.hashers import check_password
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError

from accounts.models import ApiToken, AuditLog, User
from cart.models import Cart, Coupon
from catalog.models import Category, Product, ProductCategory, StockUnit, Supplier
from orders.models import Order
from seeding import loader
from seeding.management.commands.load_initial_data import Command

pytestmark = pytest.mark.django_db


# trace: FR-060
def _definition():
    return {
        "users": [
            {"email": " Admin01@Example.com ", "password": "Admin2027pass", "name": "運営 一郎", "role": "admin"},
            {"email": "buyer-a@example.com", "password": "Buyer2027pass", "name": "購入 太郎", "role": "購入者"},
        ],
        "suppliers": [{"code": "SUP-A", "name": "青葉金物"}],
        "categories": [
            {"code": "kitchen", "name": "キッチン", "display_order": 1},
            {"code": "fry-pan", "name": "フライパン", "parent_code": "cookware"},
            {"code": "cookware", "name": "調理器具", "parent_code": "kitchen", "display_order": "2"},
        ],
        "products": [
            {
                "code": "ITEM-001",
                "name": "鉄フライパン",
                "description": "説明\n2行目",
                "category_codes": ["fry-pan", "kitchen"],
                "registered_at": "2027-03-03T10:00:00.900+09:00",
                "is_published": "公開",
            },
            {"code": "ITEM-002", "name": "非公開品", "is_published": False},
        ],
        "stock_units": [
            {
                "sku": "PAN-24",
                "product_code": "ITEM-001",
                "supplier_code": "SUP-A",
                "spec_name": "24cm",
                "price": 3200,
                "stock_quantity": 10,
            },
            {
                "sku": "HID-1",
                "product_code": "ITEM-002",
                "supplier_code": "SUP-A",
                "spec_name": "白",
                "price": "0",
                "stock_quantity": 0,
            },
        ],
        "coupons": [
            {
                "code": "SPRING10",
                "name": "春",
                "discount_type": "定率",
                "discount_value": 100,
                "valid_from": "2027-01-01T00:00:00",
                "valid_to": "2027-12-31T23:59:59+09:00",
            },
        ],
    }


# trace: FR-060
def _run(tmp_path, document=None, *args, raw: bytes | None = None, name="data.json"):
    path = tmp_path / name
    path.write_bytes(raw if raw is not None else json.dumps(document, ensure_ascii=False).encode("utf-8"))
    out, err = StringIO(), StringIO()
    try:
        call_command("load_initial_data", str(path), *args, stdout=out, stderr=err)
        code = 0
    except CommandError as error:
        code = error.returncode
    return code, out.getvalue(), err.getvalue()


# trace: FR-060, NFR-SC-01, NFR-EN-04
def test_initial_data_load_registers_every_definition_in_file_order(tmp_path, clock_at, app_logs):
    """[FR-060, NFR-SC-01, NFR-EN-04] normal-case:
    定義ファイル（UTF-8）の全データを記載順に登録し、件数を表示、パスワードはハッシュ化、日本語は同じ文字で登録、監
    査ログに成功と件数を1件記録
    """
    clock_at("2027-03-31T09:00:00.500+09:00")
    code, out, err = _run(tmp_path, _definition())
    assert code == 0, err
    assert "初期データ一括投入が成功しました。" in out
    assert "投入件数: 利用者=2, 仕入先=1, 商品分類=3, 商品=2, 商品分類所属=2, 在庫単位=2, クーポン=1" in out
    admin = User.objects.get(email="admin01@example.com")
    assert (
        admin.role == "admin" and check_password("Admin2027pass", admin.password) and admin.password != "Admin2027pass"
    )
    assert User.objects.get(email="buyer-a@example.com").role == "buyer"
    assert list(Category.objects.order_by("id").values_list("code", "depth")) == [
        ("kitchen", 1),
        ("fry-pan", 3),
        ("cookware", 2),
    ]
    assert Category.objects.get(code="fry-pan").parent.code == "cookware"
    item = Product.objects.get(code="ITEM-001")
    assert item.description == "説明\n2行目" and item.name == "鉄フライパン" and item.is_published
    assert item.registered_at.isoformat() == "2027-03-03T01:00:00+00:00"
    hidden = Product.objects.get(code="ITEM-002")
    assert hidden.is_published is False and hidden.registered_at.isoformat() == "2027-03-31T00:00:00+00:00"
    assert ProductCategory.objects.count() == 2 and StockUnit.objects.get(sku="HID-1").price == 0
    coupon = Coupon.objects.get()
    assert coupon.discount_type == "percentage" and coupon.min_purchase_amount == 0
    assert coupon.valid_from.isoformat() == "2026-12-31T15:00:00+00:00"
    audit = AuditLog.objects.get()
    assert (audit.event_type, audit.result, audit.user_id, audit.request_id) == (
        "initial_data_load",
        "success",
        None,
        None,
    )
    assert audit.detail == "利用者=2, 仕入先=1, 商品分類=3, 商品=2, 商品分類所属=2, 在庫単位=2, クーポン=1"
    job = [line for line in app_logs.lines() if line.get("log_type") == "job"]
    assert job[-1]["result"] == "success" and job[-1]["counts"]["users"] == 2
    assert "Admin2027pass" not in app_logs.text() and "admin01@example.com" not in app_logs.text()


# trace: NFR-OM-04, FR-060, NFR-SC-23
def test_reset_deletes_all_data_except_audit_logs(make, tmp_path, api_as):
    """[NFR-OM-04, FR-060, NFR-SC-23] normal-case:
    削除指定ありは注文・カート・ログイン状態を含む既存データ（監査ログを除く）を削除してから投入し、実行前の監査ログ
    を残して1件増やす
    """
    buyer = make.buyer()
    api_as(buyer)
    make.order(buyer, [(make.unit(), 1)])
    make.cart(buyer, [(make.unit(), 1)])
    audits_before = AuditLog.objects.count()
    code, out, err = _run(tmp_path, _definition(), "--reset")
    assert code == 0, err
    assert Order.objects.count() == 0 and Cart.objects.count() == 0 and ApiToken.objects.count() == 0
    assert User.objects.count() == 2 and Supplier.objects.count() == 1 and StockUnit.objects.count() == 2
    assert AuditLog.objects.count() == audits_before + 1
    assert AuditLog.objects.order_by("-id").first().result == "success"


# trace: FR-060, NFR-OM-13
def test_existing_business_keys_are_violations_without_reset(make, tmp_path):
    """[FR-060, NFR-OM-13] invalid-input:
    E-060-05 削除指定なしで登録済みの業務キーと重複する行は違反とし、何も登録せず監査ログに失敗を記録（終了コード1）
    """
    make.buyer(email="buyer-a@example.com")
    make.supplier(code="SUP-A")
    code, out, err = _run(tmp_path, _definition())
    assert code == 1 and out == ""
    assert "初期データ一括投入に失敗しました（E-060-05）。何も投入しませんでした。" in err
    assert "違反: データ名=利用者, 行番号=2, 項目名=メールアドレス, 理由=既存データと重複" in err
    assert "違反: データ名=仕入先, 行番号=1, 項目名=仕入先コード, 理由=既存データと重複" in err
    assert Product.objects.count() == 0 and User.objects.count() == 1
    audit = AuditLog.objects.get()
    assert (audit.result, audit.detail) == (
        "failure",
        "利用者=0, 仕入先=0, 商品分類=0, 商品=0, 商品分類所属=0, 在庫単位=0, クーポン=0",
    )


# trace: FR-060, NFR-OM-13, NFR-SC-06, NFR-SC-16
def test_value_violations_of_all_rows_are_reported_without_values(make, tmp_path, app_logs):
    """[FR-060, NFR-OM-13, NFR-SC-06, NFR-SC-16] invalid-input:
    E-060-04 全データ・全行の値域違反（欠落・範囲・数値/日時/公開状態・パスワード条件・期間逆転）を項目値を示さずに
    全件通知し、削除指定があっても何も削除しない
    """
    existing = make.buyer(email="keep@example.com")
    document = {
        "users": [
            {"email": "bad-mail", "password": "short1", "name": "", "role": "owner"},
            {"email": "pw1@example.com", "password": "PW1@EXAMPLE.COM", "name": "あ" * 51},
            {"email": "x@example.com", "password": "Password1", "name": "氏名", "role": "buyer", "extra": 1},
        ],
        "suppliers": [{"code": "sup-lower", "name": "仕"}],
        "categories": [{"code": "UPPER", "name": "分類", "display_order": 1000, "parent_code": 5}],
        "products": [
            {
                "code": "ITEM-1",
                "name": "商品",
                "is_published": "yes",
                "registered_at": "昨日",
                "description": "あ" * 2001,
                "category_codes": "kitchen",
            }
        ],
        "stock_units": [
            {
                "sku": "S-1",
                "product_code": "ITEM-1",
                "supplier_code": "SUP-X",
                "spec_name": "標準",
                "price": "1.5",
                "stock_quantity": 100000,
            }
        ],
        "coupons": [
            {
                "code": "C-1",
                "name": "券",
                "discount_type": "percent",
                "discount_value": 0,
                "min_purchase_amount": -1,
                "valid_from": "2027-02-01T00:00:00",
                "valid_to": "2027-01-01T00:00:00",
            },
            {
                "code": "C-2",
                "name": "券",
                "discount_type": "定率",
                "discount_value": 101,
                "valid_from": "2027-01-01T00:00:00",
                "valid_to": "2027-01-01T00:00:00",
            },
        ],
    }
    code, out, err = _run(tmp_path, document, "--reset")
    assert code == 1
    assert "（E-060-04）" in err
    expected = [
        "データ名=利用者, 行番号=1, 項目名=メールアドレス, 理由=値域外",
        "データ名=利用者, 行番号=1, 項目名=パスワード, 理由=パスワードの条件を満たさない",
        "データ名=利用者, 行番号=1, 項目名=氏名, 理由=必須項目が欠落している",
        "データ名=利用者, 行番号=1, 項目名=利用者区分, 理由=値域外",
        "データ名=利用者, 行番号=2, 項目名=パスワード, 理由=パスワードの条件を満たさない",
        "データ名=利用者, 行番号=2, 項目名=氏名, 理由=値域外",
        "データ名=利用者, 行番号=2, 項目名=利用者区分, 理由=必須項目が欠落している",
        "データ名=利用者, 行番号=3, 項目名=extra, 理由=定義されていない項目",
        "データ名=仕入先, 行番号=1, 項目名=仕入先コード, 理由=値域外",
        "データ名=商品分類, 行番号=1, 項目名=分類コード, 理由=値域外",
        "データ名=商品分類, 行番号=1, 項目名=親分類コード, 理由=値域外",
        "データ名=商品分類, 行番号=1, 項目名=表示順, 理由=値域外",
        "データ名=商品, 行番号=1, 項目名=商品説明, 理由=値域外",
        "データ名=商品, 行番号=1, 項目名=公開状態, 理由=公開状態として解釈できない",
        "データ名=商品, 行番号=1, 項目名=所属分類コード, 理由=値域外",
        "データ名=商品, 行番号=1, 項目名=登録日時, 理由=日時として解釈できない",
        "データ名=在庫単位, 行番号=1, 項目名=税抜価格, 理由=数値として解釈できない",
        "データ名=在庫単位, 行番号=1, 項目名=在庫数量, 理由=値域外",
        "データ名=クーポン, 行番号=1, 項目名=割引方式, 理由=値域外",
        "データ名=クーポン, 行番号=1, 項目名=割引値, 理由=値域外",
        "データ名=クーポン, 行番号=1, 項目名=最低購入金額, 理由=値域外",
        "データ名=クーポン, 行番号=1, 項目名=有効開始日時・有効終了日時, 理由=有効開始日時が有効終了日時より後",
        "データ名=クーポン, 行番号=2, 項目名=割引値, 理由=値域外",
        "データ名=在庫単位, 行番号=1, 項目名=仕入先コード, 理由=参照先の仕入先が存在しない",
    ]
    for text in expected:
        assert f"違反: {text}" in err
    for value in ("bad-mail", "short1", "PW1@EXAMPLE.COM", "pw1@example.com", "sup-lower", "昨日"):
        assert value not in err and value not in app_logs.text()
    assert User.objects.get() == existing
    assert AuditLog.objects.get().result == "failure"


# trace: FR-060
def test_integrity_violations_are_reported_for_every_row(make, tmp_path):
    """[FR-060] invalid-input:
    E-060-05 ファイル内重複（2回目以降の行）、同じ親の分類名重複、循環、4階層目、参照先なし、同じ商品の所属分類重複
    を全件通知し何も登録しない
    """
    parent = make.category(code="exist-root", name="既存")
    make.category(code="exist-child", name="既存子", parent=parent)
    document = {
        "users": [
            {"email": "a@example.com", "password": "Password1", "name": "甲", "role": "buyer"},
            {"email": "A@example.com", "password": "Password1", "name": "乙", "role": "buyer"},
        ],
        "categories": [
            {"code": "c1", "name": "同名"},
            {"code": "c2", "name": "同名"},
            {"code": "loop-a", "name": "A", "parent_code": "loop-b"},
            {"code": "loop-b", "name": "B", "parent_code": "loop-a"},
            {"code": "lv3", "name": "三", "parent_code": "exist-child"},
            {"code": "lv4", "name": "四", "parent_code": "lv3"},
            {"code": "orphan", "name": "孤", "parent_code": "nothing"},
            {"code": "c1", "name": "再"},
            {"code": "dup-name", "name": "既存子", "parent_code": "exist-root"},
        ],
        "products": [{"code": "P-1", "name": "品", "category_codes": ["c1", "c1", "missing"]}],
        "stock_units": [
            {
                "sku": "S-1",
                "product_code": "P-404",
                "supplier_code": "SUP-404",
                "spec_name": "標準",
                "price": 1,
                "stock_quantity": 1,
            }
        ],
    }
    code, _, err = _run(tmp_path, document)
    assert code == 1 and "（E-060-05）" in err
    for text in [
        "データ名=利用者, 行番号=2, 項目名=メールアドレス, 理由=定義ファイル内で重複",
        "データ名=商品分類, 行番号=8, 項目名=分類コード, 理由=定義ファイル内で重複",
        "データ名=商品分類, 行番号=2, 項目名=分類名, 理由=同じ親分類の中で分類名が重複",
        "データ名=商品分類, 行番号=3, 項目名=親分類コード, 理由=親分類が循環している",
        "データ名=商品分類, 行番号=4, 項目名=親分類コード, 理由=親分類が循環している",
        "データ名=商品分類, 行番号=6, 項目名=親分類コード, 理由=階層が3階層を超える",
        "データ名=商品分類, 行番号=7, 項目名=親分類コード, 理由=参照先の商品分類が存在しない",
        "データ名=商品分類, 行番号=9, 項目名=分類名, 理由=同じ親分類の中で分類名が重複",
        "データ名=商品, 行番号=1, 項目名=所属分類コード, 理由=同じ商品で所属分類が重複",
        "データ名=商品, 行番号=1, 項目名=所属分類コード, 理由=参照先の商品分類が存在しない",
        "データ名=在庫単位, 行番号=1, 項目名=商品コード, 理由=参照先の商品が存在しない",
        "データ名=在庫単位, 行番号=1, 項目名=仕入先コード, 理由=参照先の仕入先が存在しない",
    ]:
        assert f"違反: {text}" in err
    assert "行番号=1, 項目名=メールアドレス" not in err
    assert "データ名=商品分類, 行番号=5" not in err
    assert User.objects.count() == 0 and Category.objects.count() == 2


# trace: NFR-OM-13, FR-060
def test_rerun_after_fixing_the_violation_loads_all_rows(tmp_path):
    """[NFR-OM-13, FR-060] normal-case:
    違反行を1件含む定義ファイルの投入件数は0件、修正後の再実行で定義ファイルの件数どおり投入される
    """
    document = _definition()
    document["stock_units"][0]["price"] = 10_000_000
    code, _, err = _run(tmp_path, document)
    assert code == 1 and "項目名=税抜価格, 理由=値域外" in err
    assert sum(model.objects.count() for model in (User, Supplier, Category, Product, StockUnit, Coupon)) == 0
    document["stock_units"][0]["price"] = 9_999_999
    code, out, _ = _run(tmp_path, document)
    assert code == 0
    assert (User.objects.count(), Category.objects.count(), StockUnit.objects.count(), Coupon.objects.count()) == (
        2,
        3,
        2,
        1,
    )
    assert [a.result for a in AuditLog.objects.order_by("id")] == ["failure", "success"]


# trace: FR-060, NFR-EN-04
@pytest.mark.parametrize(
    ("raw", "reason"),
    [
        ('{"users": [{"name": "運営"}]}'.encode("shift_jis"), "文字コードの誤り"),
        (b"{not json", "JSONとして解釈できません"),
        (b"[]", "最上位はオブジェクトです"),
        (b'{"admins": []}', "定義されていないデータ名があります"),
        (b'{"users": {}}', "各データは行オブジェクトの配列です"),
        (b'{"users": [1]}', "各データは行オブジェクトの配列です"),
    ],
)
def test_unreadable_definition_files_are_rejected(tmp_path, raw, reason):
    """[FR-060, NFR-EN-04] invalid-input:
    E-060-03 UTF-8でない・記載形式の誤りは解釈できない旨と理由を示し、何も投入せず監査ログに失敗を記録
    """
    code, _, err = _run(tmp_path, raw=raw)
    assert code == 1 and "（E-060-03）" in err and reason in err
    assert AuditLog.objects.get().result == "failure" and User.objects.count() == 0


# trace: FR-060, NFR-EN-04
def test_null_sections_are_empty_and_bom_is_accepted(tmp_path):
    """[FR-060, NFR-EN-04] boundary-value: データの指定がnull・省略は0件として扱い、BOM付きUTF-8も解釈する"""
    raw = "\ufeff".encode() + json.dumps({"users": None, "suppliers": [{"code": "S-1", "name": "仕入"}]}).encode()
    code, out, err = _run(tmp_path, raw=raw)
    assert code == 0, err
    assert "仕入先=1" in out and Supplier.objects.get().name == "仕入"


# trace: FR-060
def test_missing_definition_file(tmp_path):
    """[FR-060] invalid-input:
    E-060-02 指定した定義ファイルが存在しない場合は見つからない旨と指定されたファイルを示し、監査ログに失敗を記録
    """
    out, err = StringIO(), StringIO()
    with pytest.raises(CommandError) as raised:
        call_command("load_initial_data", str(tmp_path / "absent.json"), stdout=out, stderr=err)
    assert raised.value.returncode == 1
    assert "（E-060-02）" in err.getvalue() and "absent.json" in err.getvalue()
    assert AuditLog.objects.get().result == "failure"


# trace: FR-060
@pytest.mark.parametrize("argv", [["a.json", "b.json"], ["a.json", "--purge"]])
def test_wrong_execution_options_are_rejected(argv, capsys):
    """[FR-060] invalid-input:
    E-060-01 定義ファイルの複数指定・定義外の実行条件は実行時の指定誤りと指定できる内容を示し、終了コード1、監査ログ
    に失敗を記録
    """
    with pytest.raises(SystemExit) as raised:
        Command().run_from_argv(["manage.py", "load_initial_data", *argv])
    assert raised.value.code == 1
    err = capsys.readouterr().err
    assert "（E-060-01）" in err and "指定できる内容: 定義ファイル（1件）と --reset" in err
    assert AuditLog.objects.get().result == "failure"


# trace: FR-060
@pytest.mark.parametrize(
    "extra",
    [
        ["--force"],
        ["--force-color"],
        ["--no-color"],
        ["--verbosity", "0"],
        ["--skip-checks"],
        ["--traceback"],
        ["--settings", "config.settings"],
        ["--pythonpath", "."],
    ],
)
def test_options_other_than_definition_file_and_reset_are_rejected(extra, tmp_path, capsys):
    """[FR-060] invalid-input:
    E-060-01 指定できる実行条件は定義ファイル（1件）と既存データ（監査ログを除く）を削除して
    から投入する指定だけであり、それ以外の指定（実行基盤の共通オプション名やその省略形と同じ綴り
    の指定を含む）は、正しい定義ファイルと削除の指定があっても実行時の指定誤りとして処理を中断し、
    既存データを削除せず何も登録せず、指定できる内容を示して終了コード1、監査ログに失敗を1件記録する
    """
    Supplier.objects.create(code="KEEP", name="既存仕入先")
    path = tmp_path / "data.json"
    path.write_text(json.dumps(_definition(), ensure_ascii=False), encoding="utf-8")
    with pytest.raises(SystemExit) as raised:
        Command().run_from_argv(["manage.py", "load_initial_data", str(path), "--reset", *extra])
    assert raised.value.code == 1
    captured = capsys.readouterr()
    assert "（E-060-01）" in captured.err and "指定できる内容: 定義ファイル（1件）と --reset" in captured.err
    assert "初期データ一括投入が成功しました。" not in captured.out
    assert list(Supplier.objects.values_list("code", flat=True)) == ["KEEP"]
    assert User.objects.count() == 0 and Product.objects.count() == 0 and Coupon.objects.count() == 0
    assert AuditLog.objects.get().result == "failure"


# trace: FR-060
def test_missing_definition_argument_through_call_command():
    """[FR-060] invalid-input: E-060-01 定義ファイルの指定なしは入力エラーで何も投入しない"""
    err = StringIO()
    with pytest.raises(CommandError):
        call_command("load_initial_data", stdout=StringIO(), stderr=err)
    assert "（E-060-01）" in err.getvalue()


# trace: FR-060
def test_system_failure_during_registration_rolls_back(tmp_path, monkeypatch, app_logs):
    """[FR-060] exception:
    E-060-06 登録中のシステム障害は削除・登録をすべて取り消し、内部の詳細を示さず、障害をLOG-02に記録し監査ログに失
    敗を記録（Mockで障害を再現）
    """

    def broken(prep, started_at):
        Supplier.objects.create(code="TEMP", name="途中")
        raise DatabaseError("relation mc_supplier violates something secret")

    monkeypatch.setattr(loader, "_register", broken)
    code, _, err = _run(tmp_path, _definition(), "--reset")
    assert code == 1 and "（E-060-06）" in err and "システム障害のため、何も投入しませんでした。" in err
    assert "secret" not in err and "secret" not in app_logs.text()
    assert Supplier.objects.count() == 0
    assert AuditLog.objects.get().result == "failure"
    assert any(line.get("error_type") == "system_error" for line in app_logs.lines())


# trace: FR-060
def test_failure_when_audit_log_cannot_be_written(tmp_path, monkeypatch, app_logs):
    """[FR-060] exception: E-060-06 監査ログを記録できない障害の場合は記録せず、障害をLOG-02に記録して失敗終了する"""

    def broken_audit(result, counts, occurred_at):
        raise DatabaseError("audit table unavailable")

    monkeypatch.setattr("seeding.management.commands.load_initial_data.record_audit", broken_audit)
    code, _, err = _run(tmp_path, raw=b"{bad")
    assert code == 1 and "（E-060-03）" in err
    assert AuditLog.objects.count() == 0
    assert any(line.get("error_type") == "system_error" for line in app_logs.lines())


# trace: FR-060, NFR-SC-16
@pytest.mark.parametrize(
    ("row", "item"),
    [
        ({"email": "u@example.com", "password": "abcdefgh", "name": "n", "role": "buyer"}, "パスワード"),
        ({"email": "u@example.com", "password": 12345678, "name": "n", "role": "buyer"}, "パスワード"),
        ({"email": "u@example.com", "name": "n", "role": "buyer"}, "パスワード"),
        ({"password": "Password1", "name": "n", "role": "buyer"}, "メールアドレス"),
        ({"email": "u@example.com", "password": "Password1", "name": ["x"], "role": "buyer"}, "氏名"),
    ],
)
def test_user_rows_follow_the_member_rules(tmp_path, row, item):
    """[FR-060, NFR-SC-16] invalid-input:
    投入する利用者もパスワード方針・必須項目を満たす必要がある（満たさない行は違反）
    """
    code, _, err = _run(tmp_path, {"users": [row]})
    assert code == 1 and f"項目名={item}" in err


# trace: FR-060
def test_loader_helpers_for_existing_category_depth(make):
    """[FR-060] boundary-value: 既存の商品分類を親にする場合も階層を数え、3階層目は登録可、4階層目は違反"""
    root = make.category(code="r")
    make.category(code="r-c", parent=root)
    document = {
        "categories": [
            {"code": "r-c-g", "name": "孫", "parent_code": "r-c"},
            {"code": "r-c-g-x", "name": "曾孫", "parent_code": "r-c-g"},
        ]
    }
    with pytest.raises(loader.LoadFailure) as raised:
        loader.load(document, False, loader.clock.now_seconds())
    assert [(v.row, v.reason) for v in raised.value.violations] == [(2, "階層が3階層を超える")]
    counts = loader.load({"categories": [document["categories"][0]]}, False, loader.clock.now_seconds())
    assert counts["categories"] == 1 and Category.objects.get(code="r-c-g").depth == 3
