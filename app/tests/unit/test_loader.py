# trace: FR-060, NFR-OM-04, NFR-OM-13, NFR-SC-01, NFR-SC-06, NFR-SC-15
# trace: NFR-SC-16, NFR-SC-22, AC-UC-013-001, AC-UC-013-002
# trace: AC-UC-013-003, AC-UC-013-004, AC-UC-013-005, AC-UC-013-006
# trace: AC-UC-013-007, AC-UC-013-008, AC-UC-013-009, AC-UC-013-010
# trace: AC-UC-013-011
"""FR-060 初期データ一括投入 (`manage.py load_initial_data <file>
[--reset]`).
"""

from __future__ import annotations

import io
import json
from datetime import datetime
from pathlib import Path

import pytest
from django.db import DatabaseError, IntegrityError

from accounts.models import ApiToken, AuditEvent, AuditLog, AuditResult, Role, User
from cart.models import Cart
from catalog import services as catalog_services
from catalog.models import Category, Coupon, Product, ProductCategory, Sku, Supplier
from core.clock import JST
from operations import loader as loader_module
from operations.loader import InitialDataLoader, LoadError, read_definition
from operations.management.commands import load_initial_data as command_module
from orders.models import Order
from tests.unit.conftest import BASE_TIME

SEED_FILE = Path(__file__).resolve().parents[2] / "seed" / "initial_data.json"


# trace: FR-060
def _definition(**overrides) -> dict:
    data = {
        "users": [
            {
                "email": " Admin@Example.COM ",
                "password": "Admin2027x",
                "name": "管理者",
                "role": "admin",
            },
            {
                "email": "taro@example.com",
                "password": "Taro2027y",
                "name": "  山田 太郎 ",
                "role": "buyer",
            },
        ],
        "suppliers": [{"code": "SUP-01", "name": "仕入先A"}],
        "categories": [
            {"code": "child", "name": "子分類", "parent_code": "root", "display_order": 2},
            {"code": "root", "name": "親分類"},
        ],
        "products": [
            {"code": "P-001", "name": "ノート", "category_codes": ["root", "child"]},
            {
                "code": "P-002",
                "name": "非公開品",
                "description": "説明",
                "visibility": "private",
                "registered_at": "2027-04-01T09:00:00",
            },
        ],
        "skus": [
            {
                "sku": "P-001-A",
                "product_code": "P-001",
                "supplier_code": "SUP-01",
                "spec_name": "A5",
                "price": 9_999_999,
                "stock_quantity": 99_999,
            },
            {
                "sku": "P-002-A",
                "product_code": "P-002",
                "supplier_code": "SUP-01",
                "spec_name": "B5",
                "price": 0,
                "stock_quantity": 0,
            },
        ],
        "coupons": [
            {
                "code": "SAVE10",
                "name": "10%",
                "discount_type": "percent",
                "discount_value": 100,
                "valid_from": "2027-04-01T00:00:00+09:00",
                "valid_to": "2027-04-01T00:00:00+09:00",
            },
            {
                "code": "OFF1",
                "name": "1円",
                "discount_type": "fixed",
                "discount_value": 1,
                "min_purchase_amount": 9_999_999,
                "valid_from": "2027-04-01T00:00:00+09:00",
                "valid_to": "2027-12-31T23:59:59+09:00",
            },
        ],
    }
    data.update(overrides)
    return data


# trace: FR-060
def _write(tmp_path, document, name="data.json", encoding="utf-8") -> str:
    path = tmp_path / name
    if isinstance(document, (bytes, str)):
        path.write_bytes(document if isinstance(document, bytes) else document.encode(encoding))
    else:
        path.write_text(json.dumps(document, ensure_ascii=False), encoding=encoding)
    return str(path)


# trace: FR-060
@pytest.fixture
def run(monkeypatch, frozen):
    """Runs the command like `manage.py load_initial_data ...`; returns
    (exit code, stdout, stderr).
    """
    monkeypatch.setattr(command_module.connections, "close_all", lambda: None)

    def execute(*arguments):
        stdout, stderr = io.StringIO(), io.StringIO()
        command = command_module.Command(stdout=stdout, stderr=stderr)
        code = 0
        try:
            command.run_from_argv(["manage.py", "load_initial_data", *arguments])
        except SystemExit as exit_:
            code = exit_.code
        return code, stdout.getvalue(), stderr.getvalue()

    return execute


# trace: FR-060
def _audit():
    return list(AuditLog.objects.filter(event_type=AuditEvent.INITIAL_DATA_LOAD).order_by("id"))


# trace: FR-060
def _snapshot():
    return tuple(
        model.objects.count()
        for model in (User, Supplier, Category, Product, ProductCategory, Sku, Coupon, Order, Cart)
    )


# AC: AC-UC-013-001, AC-UC-013-002, AC-UC-013-003, AC-UC-013-008
# AC: AC-UC-013-010
# trace: FR-060, NFR-SC-01, NFR-SC-15, NFR-SC-22
@pytest.mark.django_db
class TestLoadSuccess:
    def test_all_data_is_registered_with_counts_and_audit(self, tmp_path, run):
        code, out, err = run(_write(tmp_path, _definition()))
        assert code == 0, err
        assert "初期データ一括投入が完了しました" in out
        for label, count in (
            ("利用者", 2),
            ("仕入先", 1),
            ("商品分類", 2),
            ("商品", 2),
            ("商品分類所属", 2),
            ("在庫単位", 2),
            ("クーポン", 2),
        ):
            assert f"{label}：{count}件" in out
        assert _snapshot()[:7] == (2, 1, 2, 2, 2, 2, 2)
        entry = _audit()[-1]
        assert (entry.user_id, entry.result, entry.occurred_at) == (
            None,
            AuditResult.SUCCESS,
            BASE_TIME,
        )
        assert json.loads(entry.detail) == {
            "users": 2,
            "suppliers": 1,
            "categories": 2,
            "products": 2,
            "product_categories": 2,
            "skus": 2,
            "coupons": 2,
        }
        for secret in ("admin@example.com", "Admin2027x", "山田 太郎", "管理者"):
            assert secret not in out + err + entry.detail

    def test_users_can_log_in_with_the_given_password(self, tmp_path, run):
        run(_write(tmp_path, _definition()))
        admin = User.objects.get(email="admin@example.com")
        assert admin.role == Role.ADMIN and admin.check_password("Admin2027x")
        assert admin.password != "Admin2027x"
        buyer = User.objects.get(email="taro@example.com")
        assert buyer.name == "山田 太郎" and buyer.registered_at == BASE_TIME

    def test_defaults_and_relations(self, tmp_path, run):
        run(_write(tmp_path, _definition()))
        root, child = Category.objects.get(code="root"), Category.objects.get(code="child")
        assert (root.depth, root.display_order, root.parent) == (1, 0, None)
        assert (child.depth, child.display_order, child.parent_id) == (2, 2, root.pk)
        public, private = Product.objects.get(code="P-001"), Product.objects.get(code="P-002")
        assert (public.description, public.is_published, public.registered_at) == (
            "",
            True,
            BASE_TIME,
        )
        assert (private.is_published, private.registered_at) == (
            False,
            datetime(2027, 4, 1, 9, tzinfo=JST),
        )
        assert Sku.objects.get(sku="P-001-A").updated_at == BASE_TIME
        assert Coupon.objects.get(code="SAVE10").min_purchase_amount == 0
        assert [r["name"] for r in catalog_services.search_products({})["results"]] == ["ノート"]
        assert (
            catalog_services.admin_sku_list(User.objects.get(role=Role.ADMIN), {})["total_count"]
            == 2
        )

    def test_rows_are_registered_in_file_order(self, tmp_path, run):
        run(_write(tmp_path, _definition()))
        assert list(Product.objects.order_by("pk").values_list("code", flat=True)) == [
            "P-001",
            "P-002",
        ]
        assert list(User.objects.order_by("pk").values_list("email", flat=True)) == [
            "admin@example.com",
            "taro@example.com",
        ]

    def test_bundled_env01_sample_loads_with_matching_counts(self, run):
        document = json.loads(SEED_FILE.read_text(encoding="utf-8-sig"))
        code, out, _err = run(str(SEED_FILE), "--reset")
        assert code == 0
        assert User.objects.count() == len(document.get("users", []))
        assert Sku.objects.count() == len(document.get("skus", []))
        assert Coupon.objects.count() == len(document.get("coupons", []))
        assert f"在庫単位：{len(document.get('skus', []))}件" in out

    def test_empty_sections_and_bom_are_accepted(self, tmp_path, run):
        path = _write(tmp_path, b"\xef\xbb\xbf" + json.dumps({"users": None}).encode())
        code, out, _err = run(path)
        assert code == 0
        assert "利用者：0件" in out


# AC: AC-UC-013-004, AC-UC-013-005, AC-UC-013-007
# trace: FR-060, NFR-OM-04, NFR-OM-13
@pytest.mark.django_db
class TestResetAndExistingData:
    def test_reset_deletes_everything_but_the_audit_log(
        self, tmp_path, run, buyer, catalog, place_order, login_api
    ):
        place_order(buyer, [(catalog.sku(), 1)])
        login_api(buyer)
        existing_audit = AuditLog.objects.count()
        code, _out, err = run(_write(tmp_path, _definition()), "--reset")
        assert code == 0, err
        assert (
            Order.objects.count() == 0
            and Cart.objects.count() == 0
            and ApiToken.objects.count() == 0
        )
        assert not User.objects.filter(email=buyer.email).exists()
        assert _snapshot()[:7] == (2, 1, 2, 2, 2, 2, 2)
        assert AuditLog.objects.count() == existing_audit + 1

    def test_without_reset_duplicate_business_keys_load_nothing(self, tmp_path, run):
        path = _write(tmp_path, _definition())
        assert run(path)[0] == 0
        before = _snapshot()
        code, _out, err = run(path)
        assert code == 1
        assert "登録済みのデータと重複しています" in err
        assert "何も投入しませんでした" in err
        assert _snapshot() == before
        assert [e.result for e in _audit()] == [AuditResult.SUCCESS, AuditResult.FAILURE]

    def test_reset_twice_gives_the_same_state(self, tmp_path, run):
        path = _write(tmp_path, _definition())
        run(path, "--reset")
        first = _snapshot()
        assert run(path, "--reset")[0] == 0
        assert _snapshot() == first

    def test_rerun_after_fixing_the_violating_row_registers_the_file_exactly_once(
        self, tmp_path, run
    ):
        """NFR-OM-13 (SR-01): a definition file with one violating row
        registers nothing (0 rows, exactly one failure audit entry, the
        violation is reported with data name / row / item); after the
        row is fixed the same command registers exactly the counts of
        the file, without duplicates."""
        skus = _definition()["skus"]
        code, _out, err = run(
            _write(tmp_path, _definition(skus=[skus[0], {**skus[1], "price": -1}]))
        )
        assert code == 1
        assert "在庫単位 2行目 税抜価格" in err and "何も投入しませんでした" in err
        assert _snapshot() == (0,) * 9
        assert [(e.result, json.loads(e.detail)) for e in _audit()] == [
            (AuditResult.FAILURE, {key: 0 for key in loader_module.COUNT_KEYS})
        ]
        code, _out, err = run(_write(tmp_path, _definition()))
        assert code == 0, err
        assert _snapshot()[:7] == (2, 1, 2, 2, 2, 2, 2)
        assert [e.result for e in _audit()] == [AuditResult.FAILURE, AuditResult.SUCCESS]
        assert json.loads(_audit()[-1].detail) == {
            "users": 2,
            "suppliers": 1,
            "categories": 2,
            "products": 2,
            "product_categories": 2,
            "skus": 2,
            "coupons": 2,
        }

    def test_reset_with_violations_deletes_nothing(self, tmp_path, run, buyer):
        bad = _definition(
            skus=[
                {
                    "sku": "x",
                    "product_code": "P-001",
                    "supplier_code": "SUP-01",
                    "spec_name": "A",
                    "price": -1,
                    "stock_quantity": 0,
                }
            ]
        )
        code, _out, _err = run(_write(tmp_path, bad), "--reset")
        assert code == 1
        assert User.objects.filter(pk=buyer.pk).exists()
        failure = _audit()[-1]
        assert failure.result == AuditResult.FAILURE and failure.user_id is None
        assert json.loads(failure.detail) == {key: 0 for key in loader_module.COUNT_KEYS}

    def test_references_to_existing_data_are_allowed_without_reset(self, tmp_path, run, catalog):
        catalog.category("existing", "既存分類")
        document = {
            "products": [{"code": "P-NEW", "name": "新商品", "category_codes": ["existing"]}],
            "categories": [{"code": "sub", "name": "下位", "parent_code": "existing"}],
            "skus": [
                {
                    "sku": "P-NEW-1",
                    "product_code": "P-NEW",
                    "supplier_code": "SUP-01",
                    "spec_name": "x",
                    "price": 1,
                    "stock_quantity": 1,
                }
            ],
        }
        code, _out, err = run(_write(tmp_path, document))
        assert code == 0, err
        assert Category.objects.get(code="sub").depth == 2

    def test_existing_category_name_under_same_parent_is_duplicate(self, tmp_path, run, catalog):
        parent = catalog.category("p", "親")
        catalog.category("c", "同名", parent=parent)
        code, _out, err = run(
            _write(tmp_path, {"categories": [{"code": "c2", "name": "同名", "parent_code": "p"}]})
        )
        assert code == 1
        assert "同じ親分類を持つ登録済みの分類と分類名が重複しています" in err


# trace: FR-060, NFR-SC-16, AC-UC-013-006, AC-UC-013-008
@pytest.mark.django_db
class TestViolations:
    def _violations(self, document, reset=False):
        with pytest.raises(LoadError) as raised:
            InitialDataLoader(
                read_definition_from(document), reset=reset, loaded_at=BASE_TIME
            ).validate()
        return [(v.dataset, v.row, v.item, v.kind) for v in raised.value.violations]

    def test_all_value_and_integrity_violations_are_reported_together(self, tmp_path, run):
        document = _definition(
            users=[{"email": "bad", "password": "short", "name": "", "role": "owner", "extra": 1}],
            suppliers=[
                {"code": "sup-1", "name": "x"},
                {"code": "SUP-1", "name": "y"},
                {"code": "SUP-1", "name": "z"},
            ],
        )
        code, _out, err = run(_write(tmp_path, document))
        assert code == 1
        for text in (
            "利用者 1行目 メールアドレス",
            "利用者 1行目 パスワード",
            "利用者 1行目 氏名",
            "利用者 1行目 利用者区分",
            "利用者 1行目 extra",
            "仕入先 1行目 仕入先コード",
            "仕入先 3行目 仕入先コード：定義ファイル内で重複しています",
        ):
            assert text in err
        assert "仕入先 2行目 仕入先コード" not in err
        assert "値域の違反と一意性・参照整合性の違反" in err
        assert "bad" not in err.replace("badly", "") and "short" not in err
        assert _snapshot()[0] == 0

    @pytest.mark.parametrize(
        "row, item",
        [
            (
                {
                    "sku": "S-1",
                    "product_code": "P-001",
                    "supplier_code": "SUP-01",
                    "spec_name": "x",
                    "price": -1,
                    "stock_quantity": 0,
                },
                "税抜価格",
            ),
            (
                {
                    "sku": "S-1",
                    "product_code": "P-001",
                    "supplier_code": "SUP-01",
                    "spec_name": "x",
                    "price": 10_000_000,
                    "stock_quantity": 0,
                },
                "税抜価格",
            ),
            (
                {
                    "sku": "S-1",
                    "product_code": "P-001",
                    "supplier_code": "SUP-01",
                    "spec_name": "x",
                    "price": 1,
                    "stock_quantity": 100_000,
                },
                "在庫数量",
            ),
            (
                {
                    "sku": "S-1",
                    "product_code": "P-001",
                    "supplier_code": "SUP-01",
                    "spec_name": "x",
                    "price": "abc",
                    "stock_quantity": 1,
                },
                "税抜価格",
            ),
            (
                {
                    "sku": "s-1",
                    "product_code": "P-001",
                    "supplier_code": "SUP-01",
                    "spec_name": "x",
                    "price": 1,
                    "stock_quantity": 1,
                },
                "SKU",
            ),
            (
                {
                    "sku": "S" * 33,
                    "product_code": "P-001",
                    "supplier_code": "SUP-01",
                    "spec_name": "x",
                    "price": 1,
                    "stock_quantity": 1,
                },
                "SKU",
            ),
            (
                {
                    "sku": "S-1",
                    "product_code": "P-001",
                    "supplier_code": "SUP-01",
                    "spec_name": "",
                    "price": 1,
                    "stock_quantity": 1,
                },
                "規格名",
            ),
            (
                {
                    "sku": "S-1",
                    "product_code": "P-001",
                    "supplier_code": "SUP-01",
                    "price": 1,
                    "stock_quantity": 1,
                },
                "規格名",
            ),
            (
                {
                    "sku": "S-1",
                    "product_code": "P-001",
                    "supplier_code": "SUP-01",
                    "spec_name": 5,
                    "price": 1,
                    "stock_quantity": 1,
                },
                "規格名",
            ),
            (
                {
                    "sku": "S-1",
                    "product_code": "P-001",
                    "supplier_code": "SUP-01",
                    "spec_name": "x",
                    "price": "9" * 150,
                    "stock_quantity": 1,
                },
                "税抜価格",
            ),
        ],
    )
    def test_sku_value_ranges(self, row, item):
        violations = self._violations(_definition(skus=[row]))
        assert ("skus", 1, item, "value") in violations

    @pytest.mark.parametrize(
        "coupon, item",
        [
            ({"discount_type": "percent", "discount_value": 101}, "割引値"),
            ({"discount_type": "percent", "discount_value": 0}, "割引値"),
            ({"discount_type": "fixed", "discount_value": 0}, "割引値"),
            ({"discount_type": "fixed", "discount_value": 10_000_000}, "割引値"),
            ({"discount_type": "rate", "discount_value": 1}, "割引方式"),
            (
                {"discount_type": "fixed", "discount_value": 1, "min_purchase_amount": -1},
                "最低購入金額",
            ),
            (
                {
                    "discount_type": "fixed",
                    "discount_value": 1,
                    "valid_from": "2027-05-01T00:00:00+09:00",
                },
                "有効開始日時",
            ),
            (
                {"discount_type": "fixed", "discount_value": 1, "valid_to": "not a date"},
                "有効終了日時",
            ),
            ({"discount_type": "fixed", "discount_value": 1, "valid_to": None}, "有効終了日時"),
            (
                {"discount_type": "fixed", "discount_value": 1, "valid_to": 20270401},
                "有効終了日時",
            ),
            ({"discount_type": "fixed", "discount_value": 1, "code": "ab"}, "クーポンコード"),
        ],
    )
    def test_coupon_value_ranges(self, coupon, item):
        row = {
            "code": "C-1",
            "name": "c",
            "valid_from": "2027-04-01T00:00:00+09:00",
            "valid_to": "2027-04-30T23:59:59+09:00",
            **coupon,
        }
        assert ("coupons", 1, item, "value") in self._violations(_definition(coupons=[row]))

    def test_coupon_bounds_are_accepted(self):
        rows = [
            {
                "code": "C-1",
                "name": "c",
                "discount_type": "percent",
                "discount_value": 100,
                "valid_from": "2027-04-01T00:00:00+09:00",
                "valid_to": "2027-04-01T00:00:00+09:00",
            },
            {
                "code": "C-2",
                "name": "c",
                "discount_type": "fixed",
                "discount_value": 9_999_999,
                "min_purchase_amount": 9_999_999,
                "valid_from": "2027-04-01T00:00:00",
                "valid_to": "2027-04-02",
            },
        ]
        InitialDataLoader(read_definition_from(_definition(coupons=rows)), reset=True).validate()

    @pytest.mark.parametrize(
        "users, item",
        [
            ([{"password": "Abcd1234", "name": "a", "role": "buyer"}], "メールアドレス"),
            (
                [{"email": 5, "password": "Abcd1234", "name": "a", "role": "buyer"}],
                "メールアドレス",
            ),
            ([{"email": "a@example.com", "name": "a", "role": "buyer"}], "パスワード"),
            (
                [{"email": "a@example.com", "password": 12345678, "name": "a", "role": "buyer"}],
                "パスワード",
            ),
            (
                [
                    {
                        "email": "ab12345@ex.jp",
                        "password": "AB12345@EX.JP",
                        "name": "a",
                        "role": "buyer",
                    }
                ],
                "パスワード",
            ),
            ([{"email": "a@example.com", "password": "Abcd1234", "role": "buyer"}], "氏名"),
            (
                [{"email": "a@example.com", "password": "Abcd1234", "name": 1, "role": "buyer"}],
                "氏名",
            ),
            (
                [
                    {
                        "email": "a@example.com",
                        "password": "Abcd1234",
                        "name": "あ" * 51,
                        "role": "buyer",
                    }
                ],
                "氏名",
            ),
            ([{"email": "a@example.com", "password": "Abcd1234", "name": "a"}], "利用者区分"),
            (
                [{"email": "a@example.com", "password": "Abcd1234", "name": "a", "role": 1}],
                "利用者区分",
            ),
        ],
    )
    def test_user_value_ranges(self, users, item):
        assert ("users", 1, item, "value") in self._violations(_definition(users=users))

    def test_duplicate_email_after_normalisation(self):
        users = [
            {"email": "a@example.com", "password": "Abcd1234", "name": "a", "role": "buyer"},
            {"email": " A@EXAMPLE.com", "password": "Abcd1234", "name": "b", "role": "buyer"},
        ]
        assert ("users", 2, "メールアドレス", "integrity") in self._violations(
            _definition(users=users)
        )

    @pytest.mark.parametrize(
        "products, item, kind",
        [
            ([{"code": "P-1", "name": "x", "visibility": "hidden"}], "公開状態", "value"),
            ([{"code": "P-1", "name": "x", "category_codes": "root"}], "所属分類", "value"),
            ([{"code": "P-1", "name": "x", "category_codes": [1]}], "所属分類", "value"),
            (
                [{"code": "P-1", "name": "x", "category_codes": ["root", "root"]}],
                "所属分類",
                "integrity",
            ),
            (
                [{"code": "P-1", "name": "x", "category_codes": ["nothing"]}],
                "所属分類",
                "integrity",
            ),
            ([{"code": "P-1", "name": "x", "registered_at": "someday"}], "登録日時", "value"),
            ([{"code": "P-1", "name": "x", "description": "あ" * 2001}], "商品説明", "value"),
            ([{"code": "P-1", "name": "x" * 101}], "商品名", "value"),
            ([{"code": "p-1", "name": "x"}], "商品コード", "value"),
        ],
    )
    def test_product_rules(self, products, item, kind):
        assert ("products", 1, item, kind) in self._violations(
            _definition(products=products, skus=[])
        )

    def test_sku_references(self):
        skus = [
            {
                "sku": "S-1",
                "product_code": "NONE",
                "supplier_code": "NONE",
                "spec_name": "x",
                "price": 1,
                "stock_quantity": 1,
            }
        ]
        violations = self._violations(_definition(skus=skus))
        assert ("skus", 1, "商品", "integrity") in violations and (
            "skus",
            1,
            "仕入先",
            "integrity",
        ) in violations

    @pytest.mark.parametrize(
        "categories, row, item",
        [
            (
                [
                    {"code": "a", "name": "A"},
                    {"code": "b", "name": "B", "parent_code": "a"},
                    {"code": "c", "name": "C", "parent_code": "b"},
                    {"code": "d", "name": "D", "parent_code": "c"},
                ],
                4,
                "親分類",
            ),
            (
                [
                    {"code": "a", "name": "A", "parent_code": "b"},
                    {"code": "b", "name": "B", "parent_code": "a"},
                ],
                1,
                "親分類",
            ),
            ([{"code": "a", "name": "A", "parent_code": "missing"}], 1, "親分類"),
            ([{"code": "a", "name": "同名"}, {"code": "b", "name": "同名"}], 2, "分類名"),
            ([{"code": "A", "name": "x"}], 1, "分類コード"),
            ([{"code": "a", "name": "x", "display_order": 1000}], 1, "表示順"),
            ([{"code": "a", "name": "x", "display_order": -1}], 1, "表示順"),
            ([{"code": "a", "name": "x", "parent_code": 5}], 1, "親分類"),
        ],
    )
    def test_category_rules(self, categories, row, item):
        violations = self._violations(_definition(categories=categories, products=[], skus=[]))
        assert any(v[0] == "categories" and v[1] == row and v[2] == item for v in violations)

    def test_three_levels_and_display_order_bounds_are_accepted(self):
        categories = [
            {"code": "a", "name": "A", "display_order": 999},
            {"code": "b", "name": "B", "parent_code": "a"},
            {"code": "c", "name": "C", "parent_code": "b", "display_order": 0},
        ]
        InitialDataLoader(
            read_definition_from(_definition(categories=categories, products=[], skus=[])),
            reset=True,
        ).validate()


# trace: FR-060
def read_definition_from(document: dict) -> dict:
    """Same normalisation as read_definition for an in-memory document
    (sections default to []).
    """
    return {key: list(document.get(key) or []) for key, _label in loader_module.DATASETS}


# trace: FR-060, NFR-OM-13, AC-UC-013-009, AC-UC-013-011
@pytest.mark.django_db
class TestFileAndArgumentErrors:
    @pytest.mark.parametrize(
        "content, reason",
        [
            ("{not json", "記載形式の誤り"),
            ("[]", "最上位はオブジェクト"),
            ('{"others": []}', "定義されていないデータの種類"),
            ('{"users": {"email": "x"}}', "行（オブジェクト）の配列"),
            ('{"users": [1, 2]}', "行（オブジェクト）の配列"),
        ],
    )
    def test_format_errors(self, tmp_path, run, content, reason):
        code, _out, err = run(_write(tmp_path, content))
        assert code == 1
        assert reason in err and "何も投入しませんでした" in err
        assert _audit()[-1].result == AuditResult.FAILURE

    def test_not_utf8_is_encoding_error(self, tmp_path, run):
        code, _out, err = run(
            _write(tmp_path, '{"users": []} ' + "　日本語", encoding="shift_jis")
        )
        assert code == 1 and "文字コードの誤り" in err

    def test_missing_file(self, tmp_path, run):
        missing = str(tmp_path / "missing.json")
        code, _out, err = run(missing)
        assert code == 1
        assert "定義ファイルが見つからないか、読み込めません" in err
        assert len(_audit()) == 1

    @pytest.mark.parametrize(
        "arguments",
        [
            (),
            ("--verbosity", "2"),
            ("--no-color",),
            ("--settings=x",),
            ("a.json", "b.json"),
            ("--rest",),
        ],
    )
    def test_argument_errors(self, tmp_path, run, arguments):
        code, _out, err = run(*arguments)
        assert code == 1
        assert "実行時の指定が誤っています" in err
        failure = _audit()[-1]
        assert (failure.result, failure.user_id) == (AuditResult.FAILURE, None)
        assert _snapshot()[0] == 0

    def test_storage_failure_rolls_back_and_records_failure(
        self, tmp_path, run, monkeypatch, buyer
    ):
        def broken(self):
            Supplier.objects.create(code="TMP", name="tmp")
            raise DatabaseError("disk full")

        monkeypatch.setattr(InitialDataLoader, "_register", broken)
        code, _out, err = run(_write(tmp_path, _definition()), "--reset")
        assert code == 1
        assert "システム障害のため何も投入しませんでした" in err
        assert "disk full" not in err
        assert (
            User.objects.filter(pk=buyer.pk).exists()
            and not Supplier.objects.filter(code="TMP").exists()
        )
        assert _audit()[-1].result == AuditResult.FAILURE

    def test_concurrent_duplicate_is_reported_as_integrity_violation(
        self, tmp_path, run, monkeypatch
    ):
        def race(self, on_success):
            raise IntegrityError("duplicate key")

        monkeypatch.setattr(InitialDataLoader, "load", race)
        code, _out, err = run(_write(tmp_path, _definition()))
        assert code == 1
        assert "登録済みのデータと業務キーが重複しています" in err

    def test_failure_audit_that_cannot_be_written_is_logged(
        self, tmp_path, run, monkeypatch, caplog
    ):
        def no_audit(*args, **kwargs):
            raise DatabaseError("audit unavailable")

        monkeypatch.setattr(command_module, "record_audit", no_audit)
        with caplog.at_level("ERROR"):
            code, _out, _err = run(str(tmp_path / "missing.json"))
        assert code == 1
        assert any(
            getattr(r, "fields", {}).get("event") == "audit_log_failure" for r in caplog.records
        )

    def test_handle_without_file_via_call_command(self, frozen):
        from django.core.management import CommandError, call_command

        with pytest.raises(CommandError):
            call_command("load_initial_data", stdout=io.StringIO(), stderr=io.StringIO())
        assert _audit()[-1].result == AuditResult.FAILURE

    def test_read_definition_direct(self, tmp_path):
        assert read_definition(_write(tmp_path, {"coupons": []}))["users"] == []

    @pytest.mark.parametrize("opening, closing", [("[", "]"), ('{"x": ', "}")])
    def test_deeply_nested_file_is_format_error_and_changes_nothing(
        self, tmp_path, run, buyer, catalog, opening, closing
    ):
        """UT-DEF-001 related regression (FR-060 E-060-03,
        AC-UC-013-009): a syntactically valid but deeply nested
        definition file cannot be interpreted -> input error 'format',
        not a system failure (E-060-06); with --reset nothing is deleted
        or registered and exactly one failure audit entry (no user, all
        counts 0) is recorded."""
        catalog.sku(catalog.product("既存商品"))
        depth = 5000
        path = _write(tmp_path, '{"users": ' + opening * depth + "1" + closing * depth + "}")
        before, audits_before = _snapshot(), len(_audit())
        code, out, err = run(path, "--reset")
        assert code == 1
        assert (
            "定義ファイルを解釈できません" in err
            and "記載形式の誤り" in err
            and "何も投入しませんでした" in err
        )
        for wrong in ("システム障害", "文字コードの誤り", "Recursion", "Traceback"):
            assert wrong not in out + err
        assert _snapshot() == before
        assert User.objects.filter(pk=buyer.pk).exists()
        audits = _audit()
        assert len(audits) == audits_before + 1
        failure = audits[-1]
        assert (failure.result, failure.user_id, failure.occurred_at) == (
            AuditResult.FAILURE,
            None,
            BASE_TIME,
        )
        assert json.loads(failure.detail) == {
            "users": 0,
            "suppliers": 0,
            "categories": 0,
            "products": 0,
            "product_categories": 0,
            "skus": 0,
            "coupons": 0,
        }
        with pytest.raises(LoadError) as raised:
            read_definition(path)
        assert raised.value.kind == "format"

    def test_not_available_from_the_web_api(self, api):
        for path in ("/api/initial-data", "/api/admin/initial-data", "/api/load_initial_data"):
            assert api.post(path, {}, format="json").status_code == 404
