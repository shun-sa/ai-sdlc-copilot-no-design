# trace: FR-060, NFR-OM-04, NFR-SC-06
"""Integration cases IT-054〜IT-058: FR-060 initial data load as a real
process against PostgreSQL.

The operator command (manage.py load_initial_data) runs in a separate
process on the same disposable test database the live server uses.
Expected values: FR-060 (6.26), CMN-24/25/37/38, NFR-OM-04, UC-013 ACs.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from django.conf import settings
from django.db import connection

from tests.integration._helpers import (
    BASE_TIME,
    Http,
    api_login,
    csrf_post,
    make_user,
    order_with,
    screen_login,
)

pytestmark = pytest.mark.django_db(transaction=True)
SEED = Path(settings.BASE_DIR) / "seed" / "initial_data.json"
SEED_COUNTS = {"users": 4, "suppliers": 3, "categories": 7, "products": 6, "skus": 7, "coupons": 2}


# trace: FR-060
def _load(*arguments: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["MC_DB_NAME"] = connection.settings_dict["NAME"]  # the pytest-django test database
    return subprocess.run(
        [sys.executable, "manage.py", "load_initial_data", *arguments],
        cwd=settings.BASE_DIR,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
    )


# trace: FR-060
def _model_counts() -> dict:
    from accounts.models import User
    from catalog.models import Category, Coupon, Product, Sku, Supplier

    return {
        "users": User.objects.count(),
        "suppliers": Supplier.objects.count(),
        "categories": Category.objects.count(),
        "products": Product.objects.count(),
        "skus": Sku.objects.count(),
        "coupons": Coupon.objects.count(),
    }


# trace: FR-060
def _write(tmp_path, document: dict, name="definition.json") -> str:
    path = tmp_path / name
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    return str(path)


# trace: FR-060
def _all_rows() -> dict:
    from accounts.models import User
    from catalog.models import Category, Coupon, Product, Sku, Supplier

    return {
        model.__name__: sorted(model.objects.values_list("pk", flat=True))
        for model in (User, Supplier, Category, Product, Sku, Coupon)
    }


# trace: FR-060, NFR-OM-04
def test_it_054_load_seed_and_use_it(base, hooks, tmp_path):
    from catalog.models import Category, Coupon, Product

    hooks.clock(BASE_TIME)
    result = _load(str(SEED))
    assert result.returncode == 0, result.stderr
    assert _model_counts() == SEED_COUNTS
    for label, count in (
        ("利用者", 4),
        ("仕入先", 3),
        ("商品分類", 7),
        ("商品", 6),
        ("在庫単位", 7),
        ("クーポン", 2),
    ):
        assert f"{label}：{count}件" in result.stdout, (label, result.stdout)
    admin = api_login(base, "admin01@example.test", "Kanri2027Alpha")
    buyer = api_login(base, "buyer01@example.test", "Kounyu2027One")
    assert (
        admin.get("/api/auth/me").json()["role"] == "admin"
        and buyer.get("/api/auth/me").json()["role"] == "buyer"
    )
    listed = {row["product_code"] for row in Http(base).get("/api/products").json()["results"]}
    assert listed == {"HM-0101", "HM-0102", "HM-0201", "HM-0301", "HM-0401"}
    skus = {row["sku"]: row for row in admin.get("/api/admin/skus").json()["results"]}
    assert "TST-001-X" in skus and skus["TST-001-X"]["is_published"] is False
    defaults = {
        "users": [
            {
                "email": "default.user@example.test",
                "password": "Default2027x",
                "name": "既定 太郎",
                "role": "buyer",
            }
        ],
        "suppliers": [{"code": "SUP-D", "name": "既定仕入先"}],
        "categories": [{"code": "dflt", "name": "既定分類"}],
        "products": [{"code": "DF-0001", "name": "既定商品", "category_codes": ["dflt"]}],
        "skus": [
            {
                "sku": "DF-0001-A",
                "product_code": "DF-0001",
                "supplier_code": "SUP-D",
                "spec_name": "標準",
                "price": 100,
                "stock_quantity": 1,
            }
        ],
        "coupons": [
            {
                "code": "DFLT",
                "name": "既定",
                "discount_type": "fixed",
                "discount_value": 10,
                "valid_from": "2027-01-01T00:00:00+09:00",
                "valid_to": "2027-12-31T23:59:59+09:00",
            }
        ],
    }
    result = _load(_write(tmp_path, defaults))
    assert result.returncode == 0, result.stderr
    product = Product.objects.get(code="DF-0001")
    assert (
        product.is_published is True
        and product.description == ""
        and product.registered_at == BASE_TIME
    )
    assert Category.objects.get(code="dflt").display_order == 0
    assert Coupon.objects.get(code="DFLT").min_purchase_amount == 0
    assert "DF-0001" in {
        row["product_code"] for row in Http(base).get("/api/products").json()["results"]
    }


# trace: FR-060, NFR-OM-04
def test_it_055_reset_reload_keeps_only_audit_log(base, hooks):
    from accounts.models import AuditLog
    from cart.models import Cart, CartItem
    from catalog.models import Sku
    from orders.models import Order, OrderItem, OrderStatusHistory, PaymentRecord, ShippingAddress

    hooks.clock(BASE_TIME)
    assert _load(str(SEED)).returncode == 0
    buyer = api_login(base, "buyer01@example.test", "Kounyu2027One")
    order = order_with(buyer, [(Sku.objects.get(sku="MUG-001-BL"), 2)])
    assert buyer.post(f"/api/orders/{order['order_id']}/payment", json={}).status == 200
    buyer.post(
        "/api/cart/items", json={"sku_id": Sku.objects.get(sku="CLO-002-WH").pk, "quantity": 1}
    )
    audit_before = list(AuditLog.objects.order_by("id").values_list("id", flat=True))
    result = _load(str(SEED), "--reset")
    assert result.returncode == 0, result.stderr
    for model in (
        Order,
        OrderItem,
        ShippingAddress,
        OrderStatusHistory,
        PaymentRecord,
        Cart,
        CartItem,
    ):
        assert model.objects.count() == 0, model.__name__
    assert _model_counts() == SEED_COUNTS
    assert Sku.objects.get(sku="MUG-001-BL").stock_quantity == 20
    audit_after = list(AuditLog.objects.order_by("id").values_list("id", flat=True))
    assert (
        audit_after[: len(audit_before)] == audit_before
        and len(audit_after) == len(audit_before) + 1
    )
    last = AuditLog.objects.order_by("id").last()
    assert (last.event_type, last.user_id, last.result) == ("initial_data_load", None, "success")
    assert (
        api_login(base, "buyer01@example.test", "Kounyu2027One").get("/api/cart").json()["items"]
        == []
    )


# trace: FR-060
def test_it_056_violations_change_nothing(base, hooks, tmp_path):
    from accounts.models import AuditLog

    hooks.clock(BASE_TIME)
    assert _load(str(SEED)).returncode == 0
    snapshot = _all_rows()
    audit = AuditLog.objects.count()
    broken = {
        "users": [
            {
                "email": "ok.user@example.test",
                "password": "Valid2027abc",
                "name": "正常",
                "role": "buyer",
            },
            {
                "email": "bad.role@example.test",
                "password": "Valid2027abc",
                "name": "区分",
                "role": "superuser-x9",
            },
        ],
        "suppliers": [{"code": "SUP-X", "name": "重複1"}, {"code": "SUP-X", "name": "重複2"}],
        "skus": [
            {
                "sku": "ORPHAN-1",
                "product_code": "NO-SUCH-PRODUCT",
                "supplier_code": "SUP-X",
                "spec_name": "標準",
                "price": 100,
                "stock_quantity": 1,
            }
        ],
    }
    path = _write(tmp_path, broken)
    for arguments in ((path,), (path, "--reset")):
        result = _load(*arguments)
        assert result.returncode != 0
        assert "利用者 2行目 利用者区分" in result.stderr, result.stderr
        assert "仕入先 2行目" in result.stderr and "在庫単位 1行目" in result.stderr
        assert "違反件数" in result.stderr and "superuser-x9" not in result.stderr + result.stdout
        assert _all_rows() == snapshot
    duplicate_existing = {"suppliers": [{"code": "SUP-001", "name": "既存と重複"}]}
    result = _load(_write(tmp_path, duplicate_existing, "dup.json"))
    assert result.returncode != 0 and "仕入先 1行目" in result.stderr
    assert _all_rows() == snapshot
    missing = _load(str(tmp_path / "does-not-exist.json"))
    invalid = tmp_path / "invalid.json"
    invalid.write_text("{not json", encoding="utf-8")
    malformed = _load(str(invalid), "--reset")
    assert missing.returncode != 0 and malformed.returncode != 0
    assert _all_rows() == snapshot
    failures = AuditLog.objects.filter(event_type="initial_data_load", result="failure").count()
    assert AuditLog.objects.count() == audit + 5 and failures == 5


# trace: FR-060, NFR-SC-06
def test_it_057_no_personal_data_in_load_output_or_audit(base, hooks, tmp_path):
    from accounts.models import AuditLog

    hooks.clock(BASE_TIME)
    secret = {
        "users": [
            {
                "email": "unique.person@example.test",
                "password": "Secret2027Pw",
                "name": "秘匿 花子",
                "role": "buyer",
            }
        ]
    }
    ok = _load(_write(tmp_path, secret))
    assert ok.returncode == 0, ok.stderr
    bad = {
        "users": [
            {
                "email": "another.person@example.test",
                "password": "short",
                "name": "秘匿 次郎",
                "role": "buyer",
            }
        ]
    }
    failed = _load(_write(tmp_path, bad, "bad.json"))
    assert failed.returncode != 0
    output = ok.stdout + ok.stderr + failed.stdout + failed.stderr
    for value in (
        "unique.person@example.test",
        "Secret2027Pw",
        "秘匿 花子",
        "another.person@example.test",
        "short",
        "秘匿 次郎",
    ):
        assert value not in output, value
    rows = list(AuditLog.objects.filter(event_type="initial_data_load").order_by("id"))
    assert [(r.user_id, r.result) for r in rows] == [(None, "success"), (None, "failure")]
    for row in rows:
        assert (
            "@" not in (row.detail or "")
            and "Secret" not in (row.detail or "")
            and "秘匿" not in (row.detail or "")
        )
    assert rows[0].detail and "1" in rows[0].detail


# trace: FR-060
def test_it_058_initial_load_not_reachable_from_web(base, hooks):
    from accounts.models import AuditLog

    hooks.clock(BASE_TIME)
    make_user("loader.admin@example.com", role="admin", name="管理 一子")
    api = api_login(base, "loader.admin@example.com")
    screen = screen_login(base, "loader.admin@example.com")
    before, audit = (
        _model_counts(),
        AuditLog.objects.filter(event_type="initial_data_load").count(),
    )
    payload = json.loads(SEED.read_text(encoding="utf-8"))
    for path in (
        "/api/admin/initial-data",
        "/api/admin/initial_data",
        "/api/admin/load_initial_data",
        "/api/initial-data",
        "/api/admin/seed",
    ):
        response = api.post(path, json=payload)
        # FR-060 / CMN-37: not accepted from the Web API (case
        # definition: "404等で受け付けず").
        assert response.status in (403, 404, 405), (path, response)
        assert response.code, (path, response)  # JSON error format, no data accepted
    for path in ("/admin/initial-data", "/admin/load", "/initial-data"):
        response = csrf_post(screen, path, {"definition": json.dumps(payload)})
        assert response.status in (403, 404, 405), (path, response.status)
    assert _model_counts() == before
    assert AuditLog.objects.filter(event_type="initial_data_load").count() == audit
