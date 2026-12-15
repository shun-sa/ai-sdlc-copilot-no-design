# trace: FR-001, FR-002, FR-003, FR-004, NFR-SC-03, NFR-SC-08, NFR-SC-09
# trace: NFR-SC-19, SCR-003, SCR-004, FR-020, FR-021, FR-030, FR-031
# trace: FR-040, FR-043, FR-045
"""Integration cases IT-001〜IT-012: membership / authentication over
real HTTP with PostgreSQL.

Expected values come from FR-001〜FR-004, CMN-01〜CMN-12,
NFR-SC-03/08/09/19 and UC-001 / UC-002 ACs.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from tests.integration._helpers import (
    BASE_TIME,
    PASSWORD,
    Http,
    api_login,
    concurrently,
    make_user,
    order_with,
    screen_login,
    statuses,
    visible_text,
)


# trace: FR-001
def _register(base, email, password=PASSWORD, confirmation=None, name="新規 太郎", token=None):
    client = Http(base, token=token)
    return client.post(
        "/api/users",
        json={
            "email": email,
            "password": password,
            "password_confirmation": password if confirmation is None else confirmation,
            "name": name,
        },
    )


# trace: FR-001
def test_it_001_register_api_to_db(base, hooks):
    from accounts.models import User

    hooks.clock(BASE_TIME)
    response = _register(base, "  New.User@Example.COM ", name="\u3000新規 太郎 ")
    assert response.status == 201, response
    body = response.json()
    assert body["role"] == "buyer"
    assert body["email"] == "new.user@example.com"
    assert body["name"] == "新規 太郎"
    stored = User.objects.get(pk=body["user_id"])
    assert (
        stored.email == "new.user@example.com"
        and stored.role == "buyer"
        and stored.name == "新規 太郎"
    )
    assert PASSWORD not in stored.password and stored.password != PASSWORD
    assert stored.check_password(PASSWORD)
    # AC-UC-001-014: registration does not require (and is not refused
    # because of) a login state.
    buyer = make_user("logged.buyer@example.com")
    admin = make_user("logged.admin@example.com", role="admin", name="管理 一子")
    for user in (buyer, admin):
        token = api_login(base, user.email).token
        response = _register(base, f"by-{user.role}@example.com", token=token)
        assert response.status == 201, response
        assert response.json()["role"] == "buyer"
    assert (
        User.objects.filter(
            email__in=["by-buyer@example.com", "by-admin@example.com"], role="buyer"
        ).count()
        == 2
    )


# trace: FR-001
def test_it_002_register_validation_and_order(base):
    from accounts.models import User

    make_user("dup@example.com")
    before = User.objects.count()
    response = _register(
        base, "not-an-email", password="abc1234", confirmation="different", name="あ" * 51
    )
    assert response.status == 400, response
    assert response.code == "VALIDATION_ERROR"
    fields = {item["field"] for item in response.json()["error"]["details"]}
    assert {"email", "password", "password_confirmation", "name"} <= fields
    response = _register(base, "  DUP@Example.com ")
    assert response.status == 409 and response.code == "EMAIL_ALREADY_REGISTERED", response
    response = _register(base, "dup@example.com", password="short1")
    assert response.status == 400 and response.code == "VALIDATION_ERROR", response
    assert User.objects.count() == before


# trace: FR-001
def test_it_003_concurrent_registration_same_email(base):
    from accounts.models import User

    for trial in range(10):
        email = f"race{trial}@example.com"
        results, spread = concurrently([lambda e=email: _register(base, e)] * 2)
        assert spread <= 0.010, f"trial {trial}: send spread {spread * 1000:.1f}ms"
        assert statuses(results) == [201, 409], (trial, results)
        conflict = [r for r in results if r.status == 409][0]
        assert conflict.code == "EMAIL_ALREADY_REGISTERED"
        assert User.objects.filter(email=email).count() == 1


# trace: FR-001, SCR-003, SCR-004
def test_it_004_screen_signup_flow(base):
    from accounts.models import User

    client = Http(base)
    response = client.submit(
        "/signup",
        "/signup",
        {
            "email": "screen.user@example.com",
            "password": PASSWORD,
            "password_confirmation": PASSWORD,
            "name": "画面 花子",
        },
    )
    assert response.status == 302 and response.location == "/login", response
    page = client.follow(response)
    assert "会員登録が完了しました" in visible_text(page.text)
    assert User.objects.filter(email="screen.user@example.com", role="buyer").count() == 1

    response = client.submit(
        "/signup",
        "/signup",
        {
            "email": "keep.me@example.com",
            "password": "abcdefgh",
            "password_confirmation": "abcdefgh",
            "name": "保持 太郎",
        },
    )
    assert response.status == 200, response
    html = response.text
    assert 'value="keep.me@example.com"' in html and 'value="保持 太郎"' in html
    assert "abcdefgh" not in html  # passwords are not kept (CMN-17)
    assert 'class="field-error"' in html
    assert not User.objects.filter(email="keep.me@example.com").exists()


# trace: FR-002
def test_it_005_login_api_and_audit_log(base, hooks):
    from accounts.models import AuditLog

    hooks.clock(BASE_TIME)
    buyer = make_user("buyer1@example.com")
    admin = make_user("admin1@example.com", role="admin", name="管理 一子")
    client = Http(base)
    ok = client.post(
        "/api/auth/login", json={"email": "  BUYER1@EXAMPLE.COM ", "password": PASSWORD}
    )
    assert ok.status == 200, ok
    assert ok.json()["user"]["role"] == "buyer" and ok.json()["token"]
    assert ok.json()["expires_at"] == "2027-04-11T10:00:00+09:00"
    ok_admin = client.post("/api/auth/login", json={"email": admin.email, "password": PASSWORD})
    assert ok_admin.status == 200 and ok_admin.json()["user"]["role"] == "admin"
    wrong = client.post("/api/auth/login", json={"email": buyer.email, "password": "passw0rd1"})
    unknown = client.post(
        "/api/auth/login", json={"email": "nobody@example.com", "password": PASSWORD}
    )
    assert wrong.status == unknown.status == 401
    assert wrong.code == unknown.code == "INVALID_CREDENTIALS"
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]
    empty = client.post("/api/auth/login", json={"email": "", "password": ""})
    assert empty.status == 400 and empty.code == "VALIDATION_ERROR"

    events = list(AuditLog.objects.order_by("id").values_list("event_type", "user_id", "result"))
    assert ("login_success", buyer.pk, "success") in events
    assert ("login_success", admin.pk, "success") in events
    assert ("login_failure", buyer.pk, "failure") in events
    assert ("login_failure", None, "failure") in events
    for row in AuditLog.objects.all():
        text = f"{row.detail or ''}"
        assert "@" not in text and PASSWORD not in text and ok.json()["token"] not in text
    for _ in range(10):  # no account lock (CMN-05 / OOS-11)
        assert (
            client.post(
                "/api/auth/login", json={"email": buyer.email, "password": "Wrong0000"}
            ).status
            == 401
        )
    assert (
        client.post("/api/auth/login", json={"email": buyer.email, "password": PASSWORD}).status
        == 200
    )


# trace: FR-003, FR-002, NFR-SC-08
def test_it_006_logout_only_that_login_state(base):
    from accounts.models import AuditLog

    user = make_user("multi@example.com")
    first = api_login(base, user.email)
    second = api_login(base, user.email)
    assert first.token != second.token
    response = first.post("/api/auth/logout")
    assert response.status == 204 and response.body == b""
    again = first.get("/api/auth/me")
    assert again.status == 401 and again.code == "AUTHENTICATION_REQUIRED"
    assert second.get("/api/auth/me").status == 200
    assert (
        AuditLog.objects.filter(event_type="logout", user_id=user.pk, result="success").count()
        == 1
    )


# trace: FR-004
def test_it_007_me_returns_own_information(base):
    buyer = make_user("me.buyer@example.com", name="本人 確認")
    admin = make_user("me.admin@example.com", role="admin", name="管理 本人")
    for user in (buyer, admin):
        body = api_login(base, user.email).get("/api/auth/me").json()
        assert body == {
            "user_id": user.pk,
            "email": user.email,
            "name": user.name,
            "role": user.role,
        }
    assert Http(base).get("/api/auth/me").status == 401


# trace: NFR-SC-08, FR-002
def test_it_008_token_expiry_boundary(base, hooks):
    user = make_user("expiry@example.com")
    hooks.clock(BASE_TIME)
    client = api_login(base, user.email)
    hooks.clock("2027-04-11T09:59:59.900+09:00")
    assert client.get("/api/auth/me").status == 200
    hooks.clock("2027-04-11T10:00:00+09:00")
    response = client.get("/api/auth/me")
    assert response.status == 401 and response.code == "AUTHENTICATION_REQUIRED"
    hooks.clock("2027-04-11T10:00:01+09:00")
    assert client.get("/api/auth/me").status == 401


# trace: NFR-SC-03,FR-020,FR-021,FR-030,FR-031,FR-040,FR-043,FR-045
def test_it_009_api_authentication_and_permission_matrix(base, hooks, catalog):
    from cart.models import CartItem
    from orders.models import Order, OrderStatusHistory, PaymentRecord

    hooks.clock(BASE_TIME)
    buyer = make_user("matrix.buyer@example.com")
    admin = make_user("matrix.admin@example.com", role="admin", name="管理 一子")
    sku = catalog.sku(stock=10)
    buyer_client = api_login(base, buyer.email)
    order = order_with(buyer_client, [(sku, 1)])
    assert (
        buyer_client.post("/api/cart/items", json={"sku_id": sku.pk, "quantity": 1}).status == 200
    )
    item_id = CartItem.objects.get(cart__buyer=buyer, cart__status="active").pk
    oid = order["order_id"]
    snapshot = lambda: (  # noqa: E731
        list(CartItem.objects.order_by("id").values_list("id", "quantity")),
        list(Order.objects.order_by("id").values_list("id", "status")),
        PaymentRecord.objects.count(),
        OrderStatusHistory.objects.count(),
        sku.__class__.objects.get(pk=sku.pk).stock_quantity,
    )
    before = snapshot()
    bad = {
        "quantity": "abc",
        "sku_id": "x",
        "coupon_code": "!!",
        "instruction": "bogus",
        "tracking_number": "#" * 31,
        "recipient_name": "",
    }
    buyer_api = [
        ("GET", "/api/cart"),
        ("POST", "/api/cart/items"),
        ("PATCH", f"/api/cart/items/{item_id}"),
        ("DELETE", f"/api/cart/items/{item_id}"),
        ("POST", "/api/cart/coupon"),
        ("DELETE", "/api/cart/coupon"),
        ("POST", "/api/orders"),
        ("GET", "/api/orders"),
        ("GET", f"/api/orders/{oid}"),
        ("POST", f"/api/orders/{oid}/payment"),
        ("POST", f"/api/orders/{oid}/cancel"),
    ]
    admin_api = [
        ("GET", "/api/admin/skus"),
        ("GET", "/api/admin/orders"),
        ("GET", f"/api/admin/orders/{oid}"),
        ("POST", f"/api/admin/orders/{oid}/shipment"),
        ("POST", f"/api/admin/orders/{oid}/delivery"),
        ("POST", f"/api/admin/orders/{oid}/cancel"),
    ]
    login_api = [("GET", "/api/auth/me"), ("POST", "/api/auth/logout")]
    anonymous, forged = Http(base), Http(base, token="forged-token-value")
    for method, path in buyer_api + admin_api + login_api:
        body = bad if method in ("POST", "PATCH") else None
        for client in (anonymous, forged):
            response = client.request(method, path, json=body)
            assert response.status == 401 and response.code == "AUTHENTICATION_REQUIRED", (
                method,
                path,
                response,
            )
    admin_client = api_login(base, admin.email)
    for method, path in buyer_api:
        response = admin_client.request(
            method, path, json=bad if method in ("POST", "PATCH") else None
        )
        assert response.status == 403 and response.code == "PERMISSION_DENIED", (
            method,
            path,
            response,
        )
    for method, path in admin_api:
        response = buyer_client.request(method, path, json=bad if method == "POST" else None)
        assert response.status == 403 and response.code == "PERMISSION_DENIED", (
            method,
            path,
            response,
        )
    assert snapshot() == before


# trace: FR-002, SCR-004
def test_it_010_screen_login_destinations(base):
    make_user("screen.buyer@example.com")
    make_user("screen.admin@example.com", role="admin", name="管理 一子")
    buyer = Http(base)
    response = buyer.submit(
        "/login", "/login", {"email": "screen.buyer@example.com", "password": PASSWORD}
    )
    assert response.status == 302 and response.location == "/", response
    admin = Http(base)
    response = admin.submit(
        "/login", "/login", {"email": "screen.admin@example.com", "password": PASSWORD}
    )
    assert response.status == 302 and response.location == "/admin/orders", response

    visitor = Http(base)
    response = visitor.get("/cart")
    assert response.status == 302 and response.location.startswith("/login"), response
    login_page = response.location
    response = visitor.submit(
        login_page, "/login", {"email": "screen.buyer@example.com", "password": PASSWORD}
    )
    assert response.status == 302 and response.location == "/cart", response
    assert visitor.get("/cart").status == 200

    failing = Http(base)
    wrong = visible_text(
        failing.submit(
            "/login", "/login", {"email": "screen.buyer@example.com", "password": "Wrong0000"}
        ).text
    )
    unknown = visible_text(
        failing.submit(
            "/login", "/login", {"email": "nobody@example.com", "password": PASSWORD}
        ).text
    )
    message = "メールアドレスまたはパスワード"
    assert message in wrong and message in unknown


# trace: NFR-SC-09, FR-002
def test_it_011_screen_session_inactivity(base, hooks):
    make_user("idle@example.com")
    hooks.clock(BASE_TIME)
    client = screen_login(base, "idle@example.com")
    hooks.clock(BASE_TIME + timedelta(minutes=29))
    assert client.get("/cart").status == 200
    hooks.clock(BASE_TIME + timedelta(minutes=29 + 31))
    response = client.get("/cart")
    assert response.status == 302 and response.location.startswith("/login"), response
    page = client.follow(response)
    assert "30分" in visible_text(page.text) and "ログイン" in visible_text(page.text)
    again = client.get("/cart")
    assert again.status == 302 and again.location.startswith("/login")


# trace: NFR-SC-19, FR-002
def test_it_012_session_fixation_and_httponly(base):
    make_user("fixation@example.com")
    client = Http(base)
    client.get("/login")
    planted = "attackerchosensessionvalue0123456789"
    client.cookies["sessionid"] = planted
    pre_login = dict(client.cookies)
    response = client.submit(
        "/login", "/login", {"email": "fixation@example.com", "password": PASSWORD}
    )
    assert response.status == 302, response
    issued = client.cookies.get("sessionid")
    assert issued and issued != planted and issued != pre_login.get("sessionid")
    # NFR-SC-19 / AC-UC-002-021 concern the information that shows the
    # login state: every sessionid cookie that carries a value must be
    # HttpOnly (a deletion instruction with an empty value carries no
    # login state).
    session_cookies = [
        h
        for h in client.set_cookie_headers
        if h.startswith("sessionid=") and h.split(";", 1)[0] not in ("sessionid=", 'sessionid=""')
    ]
    assert session_cookies and all("httponly" in h.lower() for h in session_cookies)
    assert any(h.startswith(f"sessionid={issued};") for h in session_cookies)
    # Case definition IT-012 (expected result): the csrftoken Set-Cookie
    # is HttpOnly as well. Every csrftoken cookie issued during the
    # login flow (login page before and after login) must carry the
    # attribute.
    csrf_cookies = [
        h
        for h in client.set_cookie_headers
        if h.startswith("csrftoken=") and h.split(";", 1)[0] not in ("csrftoken=", 'csrftoken=""')
    ]
    assert csrf_cookies, client.set_cookie_headers
    assert all("httponly" in h.lower() for h in csrf_cookies), csrf_cookies
    attacker = Http(base)
    attacker.cookies["sessionid"] = planted
    response = attacker.get("/cart")
    assert response.status == 302 and response.location.startswith("/login"), response
    assert client.get("/cart").status == 200
    # A session issued before login is not reused after login either.
    second = Http(base)
    second.get("/cart")  # anonymous request: stores the login-required message / return path
    before = second.cookies.get("sessionid")
    second.submit("/login", "/login", {"email": "fixation@example.com", "password": PASSWORD})
    assert second.cookies.get("sessionid") and second.cookies.get("sessionid") != before
    if before:
        stale = Http(base)
        stale.cookies["sessionid"] = before
        assert stale.get("/cart").status == 302


pytestmark = pytest.mark.django_db(transaction=True)
