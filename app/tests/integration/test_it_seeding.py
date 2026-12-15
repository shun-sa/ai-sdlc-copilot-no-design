# trace: FR-060, NFR-OM-04, NFR-OM-13, NFR-EN-04, FR-002, FR-011, FR-012, FR-030, FR-031
"""Integration tests: the initial data load as the operator runs it (``python manage.py load_initial_data``, a
separate process on the same disposable test database) and its effect on login / catalogue / audit log
(FR-060, NFR-OM-04, NFR-OM-13, NFR-EN-04).

Expected values come from functional_requirements.md 6.26, CMN-21/24/25/39 and non_functional_requirements.md.
"""

import json
import os
import subprocess
import sys

import pytest
from django.conf import settings
from django.db import connection
from rest_framework.test import APIClient

from accounts.models import AuditLog, User
from cart.models import Cart, Coupon
from catalog.models import Category, Product, ProductCategory, StockUnit, Supplier
from orders.models import Order, OrderStatusHistory, PaymentRecord
from tests.integration._helpers import (
    ADMIN_EMAIL,
    BUYER_A,
    DEFINITION,
    PASSWORD,
    api_login,
    load_definition,
    pay,
    place_order,
)

pytestmark = pytest.mark.django_db(transaction=True)


# trace: FR-060
def _manage(*args, encoding_file=None):
    """Run manage.py in its own process against the pytest test database (operator entry point)."""
    env = {**os.environ, "DB_NAME": connection.settings_dict["NAME"], "MINICOMMERCE_ENV": "test",
           "DJANGO_SETTINGS_MODULE": "config.settings", "PYTHONIOENCODING": "utf-8",
           "MINICOMMERCE_TEST_HOOKS_ENABLED": "true", "MINICOMMERCE_TEST_HOOKS_FILE": settings.TEST_HOOKS_FILE}
    result = subprocess.run([sys.executable, "manage.py", *args], cwd=str(settings.BASE_DIR), env=env,
                            capture_output=True, timeout=120)
    return result.returncode, result.stdout.decode("utf-8"), result.stderr.decode("utf-8")


# trace: FR-060
def _write(tmp_path, name, document):
    path = tmp_path / name
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    return str(path)


# trace: FR-060
def _counts():
    return tuple(model.objects.count() for model in (User, Supplier, Category, Product, ProductCategory, StockUnit,
                                                     Coupon))


# trace: FR-060, FR-002, FR-011
def test_initial_load_registers_all_data_for_the_other_functions(tmp_path):
    """FR-060: one command run registers users, suppliers, categories, products, category memberships, stock units
    and coupons in file order (CMN-39), exits 0 and reports success with counts but no personal values; one audit
    record (initial_data_load, success, no user, no request id) is written; the loaded administrator can log in
    and the loaded catalogue is searchable."""
    code, out, err = _manage("load_initial_data", _write(tmp_path, "def.json", DEFINITION))
    assert code == 0, err
    assert "成功" in out
    assert _counts() == (3, 2, 5, 8, 9, 8, 6)
    for value in (PASSWORD, ADMIN_EMAIL, BUYER_A, "管理 結合", "購入 一子"):
        assert value not in out and value not in err
    categories = list(Category.objects.order_by("id").values_list("code", flat=True))
    assert categories == [row["code"] for row in DEFINITION["categories"]]
    assert list(Supplier.objects.order_by("id").values_list("code", flat=True)) == ["SUP-IT-B", "SUP-IT-A"]
    audit = AuditLog.objects.get()
    assert (audit.event_type, audit.result, audit.user_id, audit.request_id) == ("initial_data_load", "success", None,
                                                                                 None)
    assert "3" in audit.detail and "8" in audit.detail
    admin = api_login(ADMIN_EMAIL)
    assert admin.get("/api/auth/me").json()["role"] == "admin"
    assert admin.get("/api/admin/orders").status_code == 200
    assert APIClient().get("/api/products").json()["total_count"] == 6


# trace: FR-060
def test_initial_load_failures_register_nothing_and_report_every_violation(tmp_path):
    """FR-060 E-060-01..05: no definition file / an option other than --reset -> E-060-01; a missing file ->
    E-060-02; malformed JSON and a non-UTF-8 file -> E-060-03; value, uniqueness and reference violations are all
    reported (data name, row, item, reason) without the values; every failure exits non-zero, registers nothing
    (also with --reset) and writes one failure audit record."""
    load_definition(tmp_path, {"suppliers": [{"code": "SUP-KEEP", "name": "既存"}]}, name="keep.json")
    before = _counts()
    failures = []
    failures.append(_manage("load_initial_data"))
    failures.append(_manage("load_initial_data", _write(tmp_path, "a.json", {}), "--force"))
    failures.append(_manage("load_initial_data", str(tmp_path / "missing.json")))
    broken = tmp_path / "broken.json"
    broken.write_text("{users: [", encoding="utf-8")
    failures.append(_manage("load_initial_data", str(broken)))
    sjis = tmp_path / "sjis.json"
    sjis.write_bytes(json.dumps({"suppliers": [{"code": "SUP-SJ", "name": "仕入先"}]},
                                ensure_ascii=False).encode("shift_jis"))
    failures.append(_manage("load_initial_data", str(sjis)))
    violating = {
        "users": [{"email": "bad-address", "password": "short", "name": "違反 太郎", "role": "owner"}],
        "suppliers": [{"code": "SUP-DUP", "name": "重複1"}, {"code": "SUP-DUP", "name": "重複2"}],
        "stock_units": [{"sku": "NEW-01", "product_code": "NO-SUCH", "supplier_code": "SUP-DUP",
                         "spec_name": "標準", "price": -1, "stock_quantity": 1}],
    }
    failures.append(_manage("load_initial_data", _write(tmp_path, "violating.json", violating), "--reset"))
    for code, _out, err in failures:
        assert code != 0, err
        assert "何も投入しませんでした" in err
    assert "E-060-01" in failures[0][2] and "--reset" in failures[0][2]
    assert "E-060-01" in failures[1][2]
    assert "E-060-02" in failures[2][2]
    assert "E-060-03" in failures[3][2] and "E-060-03" in failures[4][2]
    report = failures[5][2]
    lines = [line for line in report.splitlines() if line.startswith("違反")]
    assert any("行番号=1" in line and "メールアドレス" in line for line in lines)
    assert any("パスワード" in line for line in lines) and any("利用者区分" in line for line in lines)
    assert any("仕入先" in line and "行番号=2" in line for line in lines)
    assert any("商品コード" in line for line in lines) and any("税抜価格" in line for line in lines)
    assert "bad-address" not in report and "違反 太郎" not in report and "short" not in report
    assert _counts() == before and Supplier.objects.filter(code="SUP-KEEP").exists()
    assert list(AuditLog.objects.order_by("id").values_list("result", flat=True)) == ["success"] + ["failure"] * 6


# trace: NFR-OM-04, FR-060, FR-030, FR-031
def test_reset_load_returns_env01_to_the_initial_state_in_one_run(tmp_path):
    """NFR-OM-04: after orders, payments and carts exist, one run with --reset deletes every table except the audit
    log (orders, carts, payment records, histories, masters) and loads exactly the file content; the audit records
    written before stay and exactly one is added."""
    load_definition(tmp_path)
    from tests.integration._helpers import World

    world = World("")
    client = api_login(BUYER_A)
    order = place_order(client, world, [("PAN-IT-24", 1)])
    pay(client, order["order_id"])
    client.post("/api/cart/items", {"stock_unit_id": world.units["MUG-IT-BL"].pk, "quantity": 1}, format="json")
    audits_before = list(AuditLog.objects.order_by("id").values_list("id", "event_type"))
    assert Order.objects.count() == 1 and Cart.objects.count() == 2 and len(audits_before) >= 2
    reduced = {key: DEFINITION[key][:2] for key in ("users", "suppliers", "coupons")}
    reduced.update({"categories": DEFINITION["categories"][:1],
                    "products": [{**DEFINITION["products"][3], "category_codes": ["it-kitchen"]}],
                    "stock_units": [{**DEFINITION["stock_units"][4], "supplier_code": "SUP-IT-B"}]})
    code, out, err = _manage("load_initial_data", _write(tmp_path, "reduced.json", reduced), "--reset")
    assert code == 0, err
    assert (Order.objects.count(), Cart.objects.count(), PaymentRecord.objects.count(),
            OrderStatusHistory.objects.count()) == (0, 0, 0, 0)
    assert _counts() == (2, 2, 1, 1, 1, 1, 2)
    audits_after = list(AuditLog.objects.order_by("id").values_list("id", "event_type"))
    assert audits_after[:-1] == audits_before and audits_after[-1][1] == "initial_data_load"
    assert APIClient().post("/api/auth/login", {"email": BUYER_A, "password": PASSWORD},
                            format="json").status_code == 200


# trace: NFR-OM-13, FR-060
def test_failed_load_can_be_rerun_after_fixing_without_duplicates(tmp_path):
    """NFR-OM-13: a file with one violating row loads 0 rows; after fixing the row the rerun loads exactly the file
    counts; running the same file again (without --reset) fails on uniqueness and adds nothing."""
    document = json.loads(json.dumps(DEFINITION))
    document["stock_units"][2]["price"] = "千円"
    code, out, err = _manage("load_initial_data", _write(tmp_path, "v1.json", document))
    assert code != 0 and "行番号=3" in err and "税抜価格" in err
    assert _counts() == (0, 0, 0, 0, 0, 0, 0)
    document["stock_units"][2]["price"] = 1850
    code, out, err = _manage("load_initial_data", _write(tmp_path, "v2.json", document))
    assert code == 0, err
    assert _counts() == (3, 2, 5, 8, 9, 8, 6)
    code, out, err = _manage("load_initial_data", _write(tmp_path, "v2.json", document))
    assert code != 0 and "E-060-05" in err
    assert _counts() == (3, 2, 5, 8, 9, 8, 6)


# trace: NFR-EN-04, FR-060, FR-012, FR-002
def test_utf8_japanese_values_and_jst_timestamps_round_trip(tmp_path):
    """NFR-EN-04: a UTF-8 definition file with Japanese text (including JIS level 3/4 kanji) is registered with
    exactly the same characters, returned unchanged by the API, and all API timestamps are JST (+09:00)."""
    names = {"user": "𠮷野 髙橋", "product": "𩸽の干物・﨑陽軒風", "supplier": "鷗外商店", "category": "𠀋分類"}
    document = {
        "users": [{"email": "kanji@example.com", "password": PASSWORD, "name": names["user"], "role": "buyer"}],
        "suppliers": [{"code": "SUP-KJ", "name": names["supplier"]}],
        "categories": [{"code": "kj", "name": names["category"]}],
        "products": [{"code": "P-KJ", "name": names["product"], "description": "説明：㈱①ⅱ", "category_codes": ["kj"],
                      "registered_at": "2027-03-01T01:02:03Z"}],
        "stock_units": [{"sku": "KJ-01", "product_code": "P-KJ", "supplier_code": "SUP-KJ", "spec_name": "標準",
                         "price": 500, "stock_quantity": 1}],
    }
    code, out, err = _manage("load_initial_data", _write(tmp_path, "kanji.json", document))
    assert code == 0, err
    product = Product.objects.get(code="P-KJ")
    assert product.name == names["product"] and product.description == "説明：㈱①ⅱ"
    assert User.objects.get(email="kanji@example.com").name == names["user"]
    detail = APIClient().get(f"/api/products/{product.pk}").json()
    assert detail["name"] == names["product"] and detail["categories"][0]["name"] == names["category"]
    me = api_login("kanji@example.com")
    assert me.get("/api/auth/me").json()["name"] == names["user"]
    login = APIClient().post("/api/auth/login", {"email": "kanji@example.com", "password": PASSWORD}, format="json")
    assert login.json()["expires_at"].endswith("+09:00")
    assert names["user"] in login.content.decode("utf-8")  # the JSON body is UTF-8 encoded
    listed = APIClient().get("/api/products").json()["results"][0]
    assert listed["name"] == names["product"]
