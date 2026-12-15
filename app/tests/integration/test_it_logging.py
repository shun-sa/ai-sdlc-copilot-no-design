# trace: NFR-OM-01, NFR-OM-11, NFR-OM-18, NFR-SC-06, NFR-SC-22, NFR-SC-23, FR-001, FR-002, FR-003, FR-030
# trace: FR-031, FR-034, FR-041, FR-043, FR-044, FR-045, FR-060, IFR-001
"""Integration tests: logs (LOG-01..LOG-07), audit log and order state history produced by running the
functions end to end through Web API, screens and the initial data load (NFR-OM-01/11/18, NFR-SC-06/22/23).

Expected values come from non_functional_requirements.md 6.3 (LOG-01..LOG-07), NFR-OM-01/11/18, NFR-SC-06/22/23 and
functional_requirements.md CMN-24..27.
"""

import io
import json
import re
import uuid

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client
from rest_framework.test import APIClient

from accounts.models import AuditLog
from core import testhooks
from orders.models import OrderStatusHistory
from tests.integration._helpers import (
    ADMIN_EMAIL,
    BUYER_A,
    BUYER_B,
    PASSWORD,
    SHIPPING,
    LogCapture,
    api_login,
    pay,
    place_order,
    screen_login,
)

pytestmark = pytest.mark.django_db

UUID_TEXT = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
SECRET_PASSWORD = "Secret2027pw"
MEMBER = {"email": "Log.Member@Example.com", "name": "記録 花子", "password": SECRET_PASSWORD}
# Screen / API requests sent by exercise_all_functions (38 Web API + 13 screen + 3 for the failing confirmation).
EXERCISE_REQUESTS = 54
ADDRESS = {"recipient_name": "宛先 秘匿", "postal_code": "530-0001", "prefecture_code": "27",
           "address1": "北区梅田9-9-9", "address2": "秘匿タワー88", "phone_number": "06-9876-5432"}


# trace: NFR-OM-01, NFR-OM-11, NFR-SC-06, FR-001, FR-002, FR-030, FR-031, FR-041, FR-060
def exercise_all_functions(world, tmp_path):
    """Run every function once (API and screen) including errors, the payment link and the initial data load."""
    anon = APIClient()
    secrets = [SECRET_PASSWORD, MEMBER["email"], MEMBER["email"].lower(), MEMBER["name"], "Wrong2027pw"]
    secrets += [ADDRESS[key] for key in ADDRESS if key != "prefecture_code"] + ["5300001", "0698765432"]
    anon.post("/api/auth/register", {"email": MEMBER["email"], "password": SECRET_PASSWORD,
                                     "password_confirmation": SECRET_PASSWORD, "name": MEMBER["name"]}, format="json")
    anon.post("/api/auth/login", {"email": MEMBER["email"], "password": "Wrong2027pw"}, format="json")
    member = api_login(MEMBER["email"], SECRET_PASSWORD)
    secrets.append(member.token)
    member.get("/api/auth/me")
    anon.get("/api/categories")
    anon.get("/api/products", {"keyword": MEMBER["email"]})
    anon.get("/api/products", {"page": "0"})
    anon.get("/api/products/999999")
    anon.get(f"/api/products/{world.products['P-PAN'].pk}")
    member.get("/api/cart")
    body = member.post("/api/cart/items", {"stock_unit_id": world.units["PAN-IT-24"].pk, "quantity": 3},
                       format="json").json()
    member.patch(f"/api/cart/items/{body['items'][0]['cart_item_id']}", {"quantity": 2}, format="json")
    extra = member.post("/api/cart/items", {"stock_unit_id": world.units["MUG-IT-BL"].pk, "quantity": 1},
                        format="json").json()
    member.delete(f"/api/cart/items/{extra['items'][1]['cart_item_id']}")
    member.post("/api/cart/coupon", {"coupon_code": "PCT10"}, format="json")
    member.delete("/api/cart/coupon")
    member.post("/api/cart/items", {"stock_unit_id": world.units["MUG-IT-RD"].pk, "quantity": 1}, format="json")
    order = member.post("/api/orders", ADDRESS, format="json").json()
    pay(member, order["order_id"], "decline")
    testhooks.set_state(payment_fault="connection_error")
    pay(member, order["order_id"])
    testhooks.set_state(payment_fault=None)
    pay(member, order["order_id"])
    member.get("/api/orders")
    member.get(f"/api/orders/{order['order_id']}")
    second = place_order(member, world, [("SPOON-IT-01", 1)], shipping=ADDRESS)
    member.post(f"/api/orders/{second['order_id']}/cancel")
    admin = api_login(ADMIN_EMAIL)
    secrets.append(admin.token)
    admin.get("/api/admin/stock-units", {"sku": "PAN"})
    admin.get("/api/admin/orders", {"buyer_email": MEMBER["email"]})
    admin.get(f"/api/admin/orders/{order['order_id']}")
    admin.post(f"/api/admin/orders/{order['order_id']}/ship", {"tracking_number": "TRK-1"}, format="json")
    admin.post(f"/api/admin/orders/{order['order_id']}/deliver")
    third = place_order(api_login(BUYER_B), world, [("SPOON-IT-01", 1)], shipping=ADDRESS)
    admin.post(f"/api/admin/orders/{third['order_id']}/cancel")
    admin.post("/api/auth/logout")
    member.post("/api/auth/logout")
    browser = Client()
    browser.post("/signup/", {"email": "screen." + MEMBER["email"], "password": SECRET_PASSWORD,
                              "password_confirmation": SECRET_PASSWORD, "name": MEMBER["name"]})
    browser.post("/login/", {"email": "screen." + MEMBER["email"], "password": SECRET_PASSWORD})
    secrets.append(browser.cookies["sessionid"].value)
    for path in ("/", f"/products/{world.products['P-MUG'].pk}/", "/cart/", "/orders/", "/checkout/"):
        browser.get(path)
    browser.post(f"/products/{world.products['P-MUG'].pk}/add-to-cart/",
                 {"stock_unit_id": world.units["MUG-IT-BL"].pk, "quantity": "1"})
    browser.post("/checkout/", ADDRESS)
    browser.post("/logout/")
    admin_screen = screen_login(ADMIN_EMAIL)
    admin_screen.get("/backoffice/orders/", {"buyer_email": "screen." + MEMBER["email"]})
    admin_screen.get("/backoffice/stock-units/")
    testhooks.set_state(fail_order_confirmation=True)
    failing = api_login(BUYER_A)
    failing.post("/api/cart/items", {"stock_unit_id": world.units["SPOON-IT-01"].pk, "quantity": 1}, format="json")
    failing.post("/api/orders", SHIPPING, format="json")
    testhooks.set_state(fail_order_confirmation=None)
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"users": [{"email": "seed-secret@example.com", "password": "x", "name": "投入 秘匿",
                                          "role": "buyer"}]}, ensure_ascii=False), encoding="utf-8")
    secrets += ["seed-secret@example.com", "投入 秘匿"]
    with pytest.raises(CommandError):
        call_command("load_initial_data", str(bad), stdout=io.StringIO(), stderr=io.StringIO())
    good = tmp_path / "good.json"
    good.write_text(json.dumps({"suppliers": [{"code": "SUP-LOG", "name": "記録仕入"}]}, ensure_ascii=False),
                    encoding="utf-8")
    out, err = io.StringIO(), io.StringIO()
    call_command("load_initial_data", str(good), stdout=out, stderr=err)
    return {"secrets": secrets, "order": order, "seed_output": out.getvalue() + err.getvalue()}


# trace: NFR-OM-01, FR-001, FR-030, FR-041
def test_every_log_line_is_machine_readable_with_required_items(world, tmp_path):
    """NFR-OM-01: after running all functions, every log line parses as JSON; every request log line (LOG-03) has
    timestamp (JST), level, request id, method, path without query, status, duration and the user id for logged-in
    requests; LOG-01/02/06 lines carry timestamp, level and the request id."""
    with LogCapture() as logs:
        exercise_all_functions(world, tmp_path)
    raw = logs.raw_lines()
    assert len(raw) > 100
    lines = [json.loads(line) for line in raw]
    access = [line for line in lines if line.get("log_type") == "access"]
    assert len(access) == EXERCISE_REQUESTS  # LOG-03: exactly one line per screen / API request
    for line in access:
        assert line["timestamp"].endswith("+09:00") and line["level"] in ("INFO", "WARNING", "ERROR")
        assert UUID_TEXT.fullmatch(line["request_id"])
        assert line["method"] in ("GET", "POST", "PATCH", "DELETE") and "?" not in line["path"]
        assert isinstance(line["status"], int) and isinstance(line["duration_ms"], int)
    logged_in = [line for line in access if line["path"].startswith(("/api/cart", "/api/orders", "/api/admin"))
                 and line["status"] < 400]
    assert logged_in and all(isinstance(line["user_id"], int) for line in logged_in)
    for kind in ("application", "error", "external"):
        selected = [line for line in lines if line.get("log_type") == kind]
        assert selected, kind
        assert all(line["timestamp"].endswith("+09:00") and line["level"] and "request_id" in line
                   for line in selected)
    assert all(UUID_TEXT.fullmatch(line["request_id"]) for line in lines
               if line.get("log_type") in ("error", "external"))


# trace: NFR-OM-11, FR-002, FR-030, FR-031, FR-060, IFR-001
def test_all_log_types_are_output_with_their_defined_content(world, tmp_path):
    """NFR-OM-11: LOG-01 processing start/end and error outcomes with the error kind; LOG-02 system error and payment
    link error with exception type / location but no exception message; LOG-03 per request; LOG-04 audit records
    (login success / failure / logout / initial load); LOG-05 job log with counts and violations without values;
    LOG-06 payment request / response with order number, amount, currency, result, reference and elapsed time;
    LOG-07 one order state history row per transition."""
    with LogCapture() as logs:
        result = exercise_all_functions(world, tmp_path)
    lines = logs.lines()
    app = [line for line in lines if line.get("log_type") == "application"]
    assert {line["result"] for line in app} >= {"start", "success", "validation", "business", "not_found"}
    assert any(line.get("error_code") == "INSUFFICIENT_STOCK" for line in app)
    errors = [line for line in lines if line.get("log_type") == "error"]
    assert {line["error_type"] for line in errors} >= {"system_error", "payment_service_error"}
    system = next(line for line in errors if line["error_type"] == "system_error")
    assert system.get("exception") and system.get("location") and "message" not in system
    assert len([line for line in lines if line.get("log_type") == "access"]) == EXERCISE_REQUESTS
    jobs = [line for line in lines if line.get("log_type") == "job"]
    assert [line["result"] for line in jobs] == ["failure", "success"]
    assert jobs[0]["violations"] and all(set(v) == {"data", "row", "item", "reason"} for v in jobs[0]["violations"])
    assert jobs[1]["counts"]
    external = [line for line in lines if line.get("log_type") == "external"]
    responses = [line for line in external if line["direction"] == "response"]
    assert [line["result"] for line in responses] == ["declined", "error", "approved"]
    approved = responses[-1]
    assert approved["order_number"] == result["order"]["order_number"] and approved["currency"] == "JPY"
    assert approved["amount"] == result["order"]["amounts"]["total"]
    assert re.fullmatch(r"MOCK-[A-Za-z0-9]{16}", approved["transaction_ref"]) and "elapsed_ms" in approved
    assert len([line for line in external if line["direction"] == "request"]) == 3
    events = list(AuditLog.objects.values_list("event_type", "result"))
    assert {("login_success", "success"), ("login_failure", "failure"), ("logout", "success"),
            ("initial_data_load", "success"), ("initial_data_load", "failure")} <= set(events)
    history = list(OrderStatusHistory.objects.filter(order_id=result["order"]["order_id"]).order_by("id")
                   .values_list("from_status", "to_status"))
    assert history == [(None, "created"), ("created", "paid"), ("paid", "shipped"), ("shipped", "delivered")]


# trace: NFR-OM-18, FR-031, IFR-001
def test_one_payment_request_is_traceable_by_its_request_identifier(world):
    """NFR-OM-18: for one payment request (with and without a caller-supplied X-Request-ID), the identifier is
    returned in the response header and every LOG-01, LOG-03 and LOG-06 line of that request (and LOG-02 for a link
    error) carries it; no line of another request carries it."""
    client = api_login(BUYER_A)
    order = place_order(client, world, [("PAN-IT-24", 1)])
    supplied = str(uuid.uuid4())
    with LogCapture() as logs:
        testhooks.set_state(payment_fault="connection_error")
        failed = client.post(f"/api/orders/{order['order_id']}/payment", {"mock_instruction": "approve"},
                             format="json", HTTP_X_REQUEST_ID=supplied)
        testhooks.set_state(payment_fault=None)
        paid = pay(client, order["order_id"])
        client.get("/api/orders")
    assert failed["X-Request-ID"] == supplied
    generated = paid["X-Request-ID"]
    assert UUID_TEXT.fullmatch(generated) and generated != supplied
    lines = logs.lines()
    for request_id, expected in ((supplied, {"access", "external", "error", "application"}),
                                 (generated, {"access", "external", "application"})):
        mine = [line for line in lines if line["request_id"] == request_id]
        assert {line["log_type"] for line in mine} >= expected
        assert len([line for line in mine if line["log_type"] == "access"]) == 1
        assert [line["direction"] for line in mine if line["log_type"] == "external"] == ["request", "response"]
    others = [line for line in lines if line["request_id"] not in (supplied, generated)]
    assert others and all(line["log_type"] == "access" or line["log_type"] == "application" for line in others)


# trace: NFR-SC-06, FR-001, FR-002, FR-030, FR-041, FR-060
def test_no_credentials_or_personal_data_in_any_log_or_operator_output(world, tmp_path):
    """NFR-SC-06: after all functions ran (registration, login, order with address, administrator search by e-mail,
    initial data load success and failure), the passwords, login state values (bearer / session), e-mail
    addresses, names, address items and phone numbers used are found 0 times in LOG-01..LOG-06, the audit log
    and the initial data load output."""
    with LogCapture() as logs:
        result = exercise_all_functions(world, tmp_path)
    corpus = logs.text() + json.dumps(list(AuditLog.objects.values()), ensure_ascii=False, default=str)
    corpus += result["seed_output"]
    found = [value for value in result["secrets"] if value and value in corpus]
    assert found == []


# trace: NFR-SC-22, FR-002, FR-003, FR-030, FR-031, FR-034, FR-043, FR-044, FR-045, FR-060
def test_audit_log_and_state_history_record_every_target_operation_once(world, tmp_path):
    """NFR-SC-22: each login success / failure / logout / initial data load adds exactly one audit record with the
    LOG-04 items (time, event, user or none, result, request id for screen/API events, counts for the load); every
    order state transition (confirm, pay, ship, deliver, cancel by buyer / administrator) adds exactly one history
    row with before / after state, time, actor id and actor role; other operations add none."""
    start = AuditLog.objects.count()
    login = APIClient().post("/api/auth/login", {"email": BUYER_A, "password": PASSWORD}, format="json")
    APIClient().post("/api/auth/login", {"email": BUYER_A, "password": "Nope2027pw"}, format="json")
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Bearer " + login.json()["token"])
    client.get("/api/cart")
    order = place_order(client, world, [("PAN-IT-24", 1)])
    assert AuditLog.objects.count() == start + 2
    pay(client, order["order_id"])
    admin = api_login(ADMIN_EMAIL)
    admin.post(f"/api/admin/orders/{order['order_id']}/ship", {}, format="json")
    admin.post(f"/api/admin/orders/{order['order_id']}/deliver")
    second = place_order(client, world, [("SPOON-IT-01", 1)])
    client.post(f"/api/orders/{second['order_id']}/cancel")
    third = place_order(client, world, [("SPOON-IT-01", 1)])
    pay(client, third["order_id"])
    admin.post(f"/api/admin/orders/{third['order_id']}/cancel")
    logout = client.post("/api/auth/logout")
    rows = list(AuditLog.objects.order_by("id"))[start:]
    assert [(r.event_type, r.result) for r in rows] == [("login_success", "success"), ("login_failure", "failure"),
                                                        ("login_success", "success"), ("logout", "success")]
    assert rows[0].request_id == login["X-Request-ID"] and rows[-1].request_id == logout["X-Request-ID"]
    assert rows[1].user_id == world.users[BUYER_A].pk and rows[2].user_id == world.users[ADMIN_EMAIL].pk
    assert all(r.occurred_at is not None for r in rows)
    histories = {oid: list(OrderStatusHistory.objects.filter(order_id=oid).order_by("id")) for oid in
                 (order["order_id"], second["order_id"], third["order_id"])}
    assert [(h.from_status, h.to_status, h.actor_role) for h in histories[order["order_id"]]] == [
        (None, "created", "buyer"), ("created", "paid", "buyer"), ("paid", "shipped", "admin"),
        ("shipped", "delivered", "admin")]
    assert [(h.from_status, h.to_status) for h in histories[second["order_id"]]] == [(None, "created"),
                                                                                    ("created", "cancelled")]
    assert [(h.to_status, h.actor_id) for h in histories[third["order_id"]]][-1] == ("cancelled",
                                                                                    world.users[ADMIN_EMAIL].pk)
    load = tmp_path / "one.json"
    load.write_text(json.dumps({"suppliers": [{"code": "SUP-AUD", "name": "監査"}]}), encoding="utf-8")
    call_command("load_initial_data", str(load), stdout=io.StringIO(), stderr=io.StringIO())
    last = AuditLog.objects.latest("id")
    assert (last.event_type, last.user_id, last.request_id) == ("initial_data_load", None, None) and last.detail


# trace: NFR-SC-23, FR-060, FR-034
def test_audit_log_and_state_history_cannot_be_changed(world, tmp_path):
    """NFR-SC-23: audit records and state history rows cannot be updated or deleted through the application
    (model and queryset operations are refused); no Web API changes them; the reset load deletes the state history
    with the orders but keeps every audit record."""
    client = api_login(BUYER_A)
    order = place_order(client, world, [("PAN-IT-24", 1)])
    record = AuditLog.objects.latest("id")
    history = OrderStatusHistory.objects.get(order_id=order["order_id"])
    with pytest.raises(PermissionError):
        record.result = "failure"
        record.save()
    with pytest.raises(PermissionError):
        record.delete()
    with pytest.raises(PermissionError):
        AuditLog.objects.filter(pk=record.pk).update(result="failure")
    with pytest.raises(PermissionError):
        AuditLog.objects.all().delete()
    with pytest.raises(PermissionError):
        OrderStatusHistory.objects.filter(pk=history.pk).update(to_status="paid")
    with pytest.raises(PermissionError):
        history.to_status = "paid"
        history.save()
    for method in ("put", "patch", "delete"):
        assert getattr(client, method)(f"/api/orders/{order['order_id']}").status_code in (403, 404, 405)
    assert [(h.from_status, h.to_status) for h in OrderStatusHistory.objects.filter(order_id=order["order_id"])] == [
        (None, "created")]
    audits = list(AuditLog.objects.values_list("id", "event_type", "result"))
    reset = tmp_path / "reset.json"
    reset.write_text(json.dumps({"suppliers": [{"code": "SUP-R", "name": "再"}]}), encoding="utf-8")
    call_command("load_initial_data", str(reset), "--reset", stdout=io.StringIO(), stderr=io.StringIO())
    assert OrderStatusHistory.objects.count() == 0
    assert list(AuditLog.objects.values_list("id", "event_type", "result"))[: len(audits)] == audits
    assert AuditLog.objects.count() == len(audits) + 1
