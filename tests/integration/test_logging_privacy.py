# trace: FR-001, FR-002, FR-003, FR-030, FR-031, FR-041, FR-060, NFR-OM-01, NFR-OM-11
# trace: NFR-OM-18, NFR-SC-06, NFR-SC-22
"""Logging, audit and log privacy integration cases (ITC-LOG-001 .. ITC-LOG-005).

Expected results: 6.3 LOG-01..LOG-07, NFR-OM-01, NFR-OM-18, NFR-SC-06,
NFR-SC-22, CMN-24, CMN-25 and AC-UC-002-007/008, AC-UC-006-023, AC-UC-013-008.
"""

import json

import pytest
from django.core.management import call_command
from django.utils import timezone

from conftest import PASSWORD, Api, api_login
from core import constants
from core.models import AuditLog
from core.services import payment_gateway

PERSONAL = {
    "email": "log.privacy@example.test",
    "name": "検証 個人情報子",
    "password": "LogPrivacy2027pass",
    "recipient_name": "検証 受取子",
    "postal_code": "9876543",
    "prefecture_code": "13",
    "address1": "検証市秘匿町9-8-7",
    "address2": "秘匿ビル987",
    "phone_number": "08098765432",
}


# trace: FR-031, NFR-OM-18
@pytest.mark.django_db
def test_itc_log_001_request_correlation(factory, monkeypatch, logs):
    """ITC-LOG-001 1件の支払要求を要求の識別子で LOG-01/02/03/06 から追跡できる."""
    sku = factory.sku(price=2500, stock_quantity=5)
    buyer = factory.buyer(email="log.correlation@example.test")
    order = factory.order(buyer, lines=[(sku, 1)])
    client = api_login(buyer.email)

    monkeypatch.setattr(
        payment_gateway,
        "_mock_service",
        lambda request: payment_gateway.PaymentResponse(
            result="unknown", transaction_reference=None, decline_reason=None,
            processed_at=timezone.now(),
        ),
    )
    request_id = "ITC-LOG-001-REQ"
    response = client.post(
        f"/api/orders/{order.id}/payment",
        {"instruction": "approve"},
        headers={"X-Request-ID": request_id},
    )
    assert response.status_code == 502
    assert response.headers["X-Request-ID"] == request_id

    correlated = [record for record in logs.records() if record.get("request_id") == request_id]
    by_log = {}
    for record in correlated:
        by_log.setdefault(record.get("log"), []).append(record)

    assert {"LOG-01", "LOG-02", "LOG-03", "LOG-06"} <= set(by_log)
    assert {record["event"] for record in by_log["LOG-01"]} == {"start", "end"}
    assert by_log["LOG-01"][-1]["result"] == "error"
    assert by_log["LOG-02"][0]["error_code"] == "PAYMENT_SERVICE_ERROR"
    assert by_log["LOG-03"][0]["path"] == f"/api/orders/{order.id}/payment"
    assert by_log["LOG-03"][0]["duration_ms"] >= 0
    events = {record["event"] for record in by_log["LOG-06"]}
    assert events == {"payment_request_sent", "payment_response_received"}
    assert by_log["LOG-06"][-1]["order_number"] == order.order_number


# trace: FR-001, FR-030, FR-041, FR-060, NFR-SC-06
@pytest.mark.django_db
def test_itc_log_002_forbidden_values(factory, tmp_path, logs):
    """ITC-LOG-002 全ログに禁止項目が出力されない (NFR-SC-06, AC-UC-006-023)."""
    sku = factory.sku(price=3000, stock_quantity=10)
    admin = factory.admin(email="log.admin@example.test")

    guest = Api()
    registered = guest.post(
        "/api/members",
        {
            "email": PERSONAL["email"],
            "password": PERSONAL["password"],
            "password_confirm": PERSONAL["password"],
            "name": PERSONAL["name"],
        },
    )
    assert registered.status_code == 201

    login = guest.post(
        "/api/auth/login", {"email": PERSONAL["email"], "password": PERSONAL["password"]}
    )
    token = login.json()["token"]
    client = Api(token=token)
    client.post("/api/cart/items", {"sku_id": sku.id, "quantity": 2})
    shipping = {key: PERSONAL[key] for key in (
        "recipient_name", "postal_code", "prefecture_code", "address1", "address2", "phone_number"
    )}
    order = client.post("/api/orders", shipping)
    assert order.status_code == 201
    client.post(f"/api/orders/{order.json()['order_id']}/payment", {"instruction": "approve"})

    manager = api_login(admin.email)
    manager.get("/api/admin/orders", {"buyer_email": PERSONAL["email"]})

    definition = {
        "users": [
            {
                "email": "seed.privacy@example.test",
                "password": "SeedPrivacy2027",
                "name": "検証 シード子",
                "role": "buyer",
            }
        ]
    }
    path = tmp_path / "privacy-seed.json"
    path.write_text(json.dumps(definition, ensure_ascii=False), encoding="utf-8")
    call_command("load_initial_data", str(path))

    raw = logs.raw()
    assert raw, "ログが1行も出力されていない"
    forbidden = [
        PERSONAL["password"], PERSONAL["email"], PERSONAL["name"], PERSONAL["recipient_name"],
        PERSONAL["postal_code"], PERSONAL["address1"], PERSONAL["address2"],
        PERSONAL["phone_number"], token, "seed.privacy@example.test", "SeedPrivacy2027",
        "検証 シード子",
    ]
    for value in forbidden:
        assert value not in raw, f"禁止項目がログへ出力されている: {value}"

    for record in logs.of("LOG-03"):
        assert "?" not in record["path"]  # 要求先に検索条件を含めない


# trace: FR-002, FR-003, FR-060, NFR-SC-22
@pytest.mark.django_db
def test_itc_log_003_audit_log(factory, tmp_path):
    """ITC-LOG-003 監査ログの記録対象と記録項目 (CMN-24, CMN-25, LOG-04)."""
    buyer = factory.buyer(email="log.audit@example.test", name="検証 監査子")
    sku = factory.sku(price=1000, stock_quantity=5)

    client = api_login(buyer.email)
    client.get("/api/me")
    client.post("/api/cart/items", {"sku_id": sku.id, "quantity": 1})
    Api().post("/api/auth/login", {"email": buyer.email, "password": "Wrong2027pass"})
    Api().post("/api/auth/login", {"email": "nobody@example.test", "password": PASSWORD})
    client.post("/api/auth/logout")

    path = tmp_path / "audit-seed.json"
    path.write_text(json.dumps({"suppliers": [{"supplier_code": "SUP-AUD", "supplier_name": "架空"}]}), encoding="utf-8")
    call_command("load_initial_data", str(path))

    logs_by_type = {
        event: list(AuditLog.objects.filter(event_type=event))
        for event in constants.AuditEventType.values
    }
    assert len(logs_by_type[constants.AuditEventType.LOGIN_SUCCESS]) == 1
    assert len(logs_by_type[constants.AuditEventType.LOGIN_FAILURE]) == 2
    assert len(logs_by_type[constants.AuditEventType.LOGOUT]) == 1
    assert len(logs_by_type[constants.AuditEventType.INITIAL_DATA_LOAD]) == 1
    assert AuditLog.objects.count() == 5  # 照会・カート操作は記録しない

    success = logs_by_type[constants.AuditEventType.LOGIN_SUCCESS][0]
    assert success.user_id == buyer.id and success.result == constants.AuditResult.SUCCESS
    assert success.occurred_at is not None

    failures = logs_by_type[constants.AuditEventType.LOGIN_FAILURE]
    assert {failure.user_id for failure in failures} == {buyer.id, None}
    assert all(failure.result == constants.AuditResult.FAILURE for failure in failures)

    load = logs_by_type[constants.AuditEventType.INITIAL_DATA_LOAD][0]
    assert load.user_id is None and "仕入先=1" in load.detail

    for row in AuditLog.objects.all():
        assert buyer.email not in row.detail and buyer.name not in row.detail
        assert PASSWORD not in row.detail


# trace: FR-041, NFR-OM-01, NFR-SC-06
@pytest.mark.django_db
def test_itc_log_004_access_log(factory, logs):
    """ITC-LOG-004 アクセスログの必須項目と検索条件の非出力 (LOG-03)."""
    sku = factory.sku(price=1000, stock_quantity=5)
    buyer = factory.buyer(email="log.access@example.test")
    admin = factory.admin(email="log.access.admin@example.test")
    factory.order(buyer, lines=[(sku, 1)])

    manager = api_login(admin.email)
    manager.get("/api/admin/orders", {"buyer_email": buyer.email, "status": "created"})

    access = logs.of("LOG-03")
    assert access
    entry = access[-1]
    for field in ("timestamp", "level", "request_id", "method", "path", "status", "user_id", "duration_ms"):
        assert field in entry, field
    assert entry["method"] == "GET"
    assert entry["path"] == "/api/admin/orders"
    assert "?" not in entry["path"] and buyer.email not in json.dumps(entry, ensure_ascii=False)
    assert entry["user_id"] == admin.id and entry["status"] == 200


# trace: FR-060, NFR-OM-11, NFR-SC-06
@pytest.mark.django_db
def test_itc_log_005_job_log(db, tmp_path, logs):
    """ITC-LOG-005 初期データ一括投入のジョブ実行ログ (LOG-05)."""
    valid = {
        "suppliers": [{"supplier_code": "SUP-JOB", "supplier_name": "架空仕入先"}],
        "categories": [{"category_code": "job-cat", "category_name": "検証分類", "sort_order": 1}],
    }
    path = tmp_path / "job-ok.json"
    path.write_text(json.dumps(valid, ensure_ascii=False), encoding="utf-8")
    call_command("load_initial_data", str(path))

    success = [record for record in logs.of("LOG-05") if record["result"] == "success"]
    assert success and success[-1]["counts"]["仕入先"] == 1
    assert success[-1]["counts"]["商品分類"] == 1

    invalid = {
        "suppliers": [{"supplier_code": "SUP-JOB2", "supplier_name": "架空仕入先2"}],
        "products": [
            {
                "product_code": "JOB-001",
                "product_name": "検証商品",
                "category_codes": ["NOT-EXIST-CODE-9999"],
                "registered_at": "2027-03-01T10:00:00+09:00",
            }
        ],
    }
    bad = tmp_path / "job-ng.json"
    bad.write_text(json.dumps(invalid, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(Exception):
        call_command("load_initial_data", str(bad))

    failures = [record for record in logs.of("LOG-05") if record["result"] == "error"]
    assert failures
    violations = failures[-1]["violations"]
    assert violations
    for violation in violations:
        assert set(violation) == {"data", "row", "field", "reason"}
        assert violation["row"] >= 0
    assert "NOT-EXIST-CODE-9999" not in logs.raw()  # 項目の値は出力しない
