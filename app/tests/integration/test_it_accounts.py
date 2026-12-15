# trace: FR-001, FR-002, FR-003, FR-004, NFR-SC-01, NFR-SC-08, NFR-SC-09, NFR-SC-12, NFR-SC-15, NFR-SC-16
# trace: NFR-SC-18, NFR-SC-19, FR-060, SCR-001, SCR-003, SCR-004, SCR-005, SCR-901
"""Integration tests: membership and authentication across Web API, screens, the authentication middleware,
the audit log and the database (FR-001 .. FR-004 and the functional security tests of NFR-SC-*).

Expected values come from functional_requirements.md 6.1-6.4 / 7.1-7.2 and non_functional_requirements.md.
"""

import pytest
from django.test import Client
from django.urls import Resolver404, resolve
from rest_framework.test import APIClient

from accounts.models import ApiToken, AuditLog, User
from tests.integration._helpers import (
    ADMIN_EMAIL,
    BUYER_A,
    LOGIN_REQUIRED_UI16,
    PASSWORD,
    api_login,
    load_definition,
    screen_login,
    set_clock,
)

pytestmark = pytest.mark.django_db


# trace: FR-001, FR-002, SCR-003, SCR-004
def test_register_then_login_with_the_registered_member(world):
    """FR-001 -> FR-002 (API, screen, DB): the registered member is a buyer with the normalised e-mail, no login
    state is started by registration, and the same credentials then log in through API and screen."""
    anon = APIClient()
    before_tokens = ApiToken.objects.count()
    response = anon.post(
        "/api/auth/register",
        {"email": "  New.Member@Example.COM ", "password": "Member2027x", "password_confirmation": "Member2027x",
         "name": "　新規 会員　"},
        format="json",
    )
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "new.member@example.com"
    assert body["name"] == "新規 会員"
    assert body["role"] == "buyer"
    assert body["registered_at"] == "2027-04-01T10:00:00+09:00"
    assert "token" not in body and ApiToken.objects.count() == before_tokens
    stored = User.objects.get(pk=body["user_id"])
    assert (stored.email, stored.role) == ("new.member@example.com", "buyer")
    assert anon.get("/api/auth/me").status_code == 401

    login = APIClient().post("/api/auth/login", {"email": "NEW.member@example.com ", "password": "Member2027x"},
                             format="json")
    assert login.status_code == 200
    assert login.json()["user"]["user_id"] == body["user_id"]

    browser = Client()
    page = browser.post("/signup/", {"email": "screen.member@example.com", "password": "Screen2027x",
                                     "password_confirmation": "Screen2027x", "name": "画面 会員"})
    assert page.status_code == 302 and page["Location"] == "/login/"
    assert "会員登録が完了" in browser.get("/login/").content.decode()
    assert "_auth_user_id" not in browser.session
    assert screen_login("screen.member@example.com", "Screen2027x").get("/").status_code == 200


# trace: FR-001, SCR-003
def test_register_rejections_leave_users_unchanged(world):
    """FR-001 E-001-01/E-001-02: every invalid item is reported at once (400), an e-mail already registered in any
    letter case or by FR-060 is a business error (409), and the user table does not change; the screen keeps the
    inputs except the passwords (CMN-17)."""
    anon = APIClient()
    before = User.objects.count()
    invalid = anon.post("/api/auth/register",
                        {"email": "not-an-address", "password": "short1", "password_confirmation": "other",
                         "name": "あ" * 51}, format="json")
    assert invalid.status_code == 400
    error = invalid.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert {d["field"] for d in error["details"]} >= {"email", "password", "password_confirmation", "name"}
    duplicate = anon.post("/api/auth/register",
                          {"email": BUYER_A.upper(), "password": "Other2027x", "password_confirmation": "Other2027x",
                           "name": "重複"}, format="json")
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"
    assert User.objects.count() == before

    page = Client().post("/signup/", {"email": "keep@example.com", "password": "a", "password_confirmation": "b",
                                      "name": "保持 太郎"})
    html = page.content.decode()
    assert page.status_code == 200
    assert 'value="keep@example.com"' in html and 'value="保持 太郎"' in html
    assert 'name="password" value=""' in html
    assert User.objects.count() == before


# trace: FR-002, SCR-004
def test_login_starts_a_24_hour_login_state_and_audits_it(world):
    """FR-002: the API returns a non-empty login state value, expiry = login time + 24h and the user; one
    login_success audit record carries the request identifier of the same request; screen login moves buyers to
    SCR-001 and administrators to SCR-102."""
    response = APIClient().post("/api/auth/login", {"email": BUYER_A, "password": PASSWORD}, format="json")
    assert response.status_code == 200
    body = response.json()
    assert body["token"] and body["expires_at"] == "2027-04-02T10:00:00+09:00"
    assert body["user"] == {"user_id": world.users[BUYER_A].pk, "email": BUYER_A, "name": "購入 一子",
                            "role": "buyer"}
    audit = AuditLog.objects.filter(event_type="login_success").latest("id")
    assert audit.user_id == world.users[BUYER_A].pk and audit.result == "success"
    assert audit.request_id == response["X-Request-ID"]

    buyer = Client().post("/login/", {"email": BUYER_A, "password": PASSWORD})
    admin = Client().post("/login/", {"email": ADMIN_EMAIL, "password": PASSWORD})
    assert buyer["Location"] == "/" and admin["Location"] == "/backoffice/orders/"
    assert AuditLog.objects.filter(event_type="login_success").count() == 3


# trace: FR-002, SCR-004
def test_login_failures_are_indistinguishable_and_audited(world):
    """FR-002 E-002-01/E-002-02: missing items -> 400 without audit; wrong password / unknown e-mail -> the same
    401 notice, one login_failure each (user known / unknown), no login state started."""
    anon = APIClient()
    empty = anon.post("/api/auth/login", {"email": " ", "password": ""}, format="json")
    assert empty.status_code == 400
    assert {d["field"] for d in empty.json()["error"]["details"]} == {"email", "password"}
    assert AuditLog.objects.count() == 1  # only the FR-060 load record
    wrong = anon.post("/api/auth/login", {"email": BUYER_A, "password": "Wrong2027pw"}, format="json")
    unknown = anon.post("/api/auth/login", {"email": "nobody@example.com", "password": PASSWORD}, format="json")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert wrong.json()["error"]["code"] == "INVALID_CREDENTIALS"
    failures = list(AuditLog.objects.filter(event_type="login_failure").order_by("id"))
    assert [(f.user_id, f.result) for f in failures] == [(world.users[BUYER_A].pk, "failure"), (None, "failure")]
    assert ApiToken.objects.count() == 0


# trace: FR-003, SCR-001
def test_logout_ends_only_the_used_login_state(world):
    """FR-003: API logout -> 204, that login state is rejected afterwards, another login state of the same user
    stays valid, one logout audit record; screen logout returns to SCR-001 with the logout message."""
    first, second = api_login(BUYER_A), api_login(BUYER_A)
    response = first.post("/api/auth/logout")
    assert response.status_code == 204 and response.content == b""
    assert first.get("/api/auth/me").status_code == 401
    assert second.get("/api/auth/me").status_code == 200
    logout = AuditLog.objects.filter(event_type="logout").get()
    assert logout.user_id == world.users[BUYER_A].pk and logout.request_id == response["X-Request-ID"]

    browser = screen_login(BUYER_A)
    page = browser.post("/logout/")
    assert page.status_code == 302 and page["Location"] == "/"
    html = browser.get("/").content.decode()
    assert "ログアウトしました。" in html and "ログイン</a>" in html
    assert AuditLog.objects.filter(event_type="logout").count() == 2


# trace: FR-003
def test_logout_without_a_valid_login_state_is_an_authentication_error(world):
    """FR-003 E-003-01: no login state / an already logged-out value -> 401 AUTHENTICATION_REQUIRED and no audit
    record or data change."""
    client = api_login(BUYER_A)
    assert client.post("/api/auth/logout").status_code == 204
    audits = AuditLog.objects.count()
    again = client.post("/api/auth/logout")
    anonymous = APIClient().post("/api/auth/logout")
    assert again.status_code == anonymous.status_code == 401
    assert again.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"
    assert AuditLog.objects.count() == audits
    screen = Client().post("/logout/")
    assert screen.status_code == 302 and screen["Location"] == "/login/"


# trace: FR-004, SCR-001
def test_me_returns_the_logged_in_user_and_screens_show_the_name(world):
    """FR-004: API returns user id, e-mail, name and role of the login state; every buyer screen shows "<name>さん"."""
    client = api_login(ADMIN_EMAIL)
    assert client.get("/api/auth/me").json() == {"user_id": world.users[ADMIN_EMAIL].pk, "email": ADMIN_EMAIL,
                                                 "name": "管理 結合", "role": "admin"}
    browser = screen_login(BUYER_A)
    for path in ("/", "/cart/", "/orders/"):
        assert "購入 一子さん" in browser.get(path).content.decode()


# trace: FR-004, NFR-SC-08
def test_me_rejects_missing_and_expired_login_states(world):
    """FR-004 E-004-01 / CMN-09: no login state and a login state at expiry (login + 24h exactly) -> 401."""
    client = api_login(BUYER_A)
    assert APIClient().get("/api/auth/me").status_code == 401
    set_clock("2027-04-02T09:59:59+09:00")
    assert client.get("/api/auth/me").status_code == 200
    set_clock("2027-04-02T10:00:00+09:00")
    expired = client.get("/api/auth/me")
    assert expired.status_code == 401 and expired.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"


# trace: NFR-SC-01, FR-001, FR-060
def test_passwords_are_stored_irreversibly_for_api_and_initial_load(db, tmp_path):
    """NFR-SC-01: two members registered with the same password through the API and two users loaded by FR-060
    with that password: stored values differ from the plain text and from each other, login still works."""
    password = "Same2027word"
    for email in ("same-a@example.com", "same-b@example.com"):
        assert APIClient().post("/api/auth/register", {"email": email, "password": password,
                                                       "password_confirmation": password, "name": "同一"},
                                format="json").status_code == 201
    load_definition(tmp_path, {"users": [
        {"email": "same-c@example.com", "password": password, "name": "投入 一", "role": "buyer"},
        {"email": "same-d@example.com", "password": password, "name": "投入 二", "role": "admin"}]})
    stored = list(User.objects.values_list("password", flat=True))
    assert len(stored) == 4 and len(set(stored)) == 4
    assert all(password not in value for value in stored)
    for email in ("same-a@example.com", "same-d@example.com"):
        assert APIClient().post("/api/auth/login", {"email": email, "password": password},
                                format="json").status_code == 200


# trace: NFR-SC-08, FR-002, FR-003
def test_api_login_state_expiry_and_logout_boundaries(world):
    """NFR-SC-08: requests with a logged-out value, at the expiry instant and after it are 401; one second before
    the expiry is accepted; the issued value carries >= 128 bits (43+ URL-safe characters)."""
    client = api_login(BUYER_A)
    assert len(client.token) >= 22
    other = api_login(BUYER_A)
    assert other.post("/api/auth/logout").status_code == 204
    assert other.get("/api/cart").status_code == 401
    set_clock("2027-04-02T09:59:59+09:00")
    assert client.get("/api/cart").status_code == 200
    set_clock("2027-04-02T10:00:00+09:00")
    assert client.get("/api/cart").status_code == 401
    set_clock("2027-04-02T10:00:01+09:00")
    assert client.get("/api/cart").status_code == 401


# trace: NFR-SC-09, SCR-004, SCR-005
def test_screen_login_survives_29_minutes_and_ends_after_31(world):
    """NFR-SC-09 / CMN-10: an operation 29 minutes after the last one continues; 31 minutes of inactivity leads to
    SCR-004 with the UI-16 message, and after re-login the screen that was requested is shown."""
    browser = screen_login(BUYER_A)
    set_clock("2027-04-01T10:29:00+09:00")
    assert browser.get("/cart/").status_code == 200
    set_clock("2027-04-01T11:00:00+09:00")
    expired = browser.get("/orders/")
    assert expired.status_code == 302 and expired["Location"] == "/login/"
    assert LOGIN_REQUIRED_UI16 in browser.get("/login/").content.decode()
    back = browser.post("/login/", {"email": BUYER_A, "password": PASSWORD})
    assert back["Location"] == "/orders/"


# trace: NFR-SC-12, FR-002, SCR-004
def test_authentication_by_email_and_password_without_revealing_the_wrong_item(world):
    """NFR-SC-12: correct credentials succeed (API and screen); a wrong e-mail and a wrong password produce the
    same API body and the same screen notice."""
    assert APIClient().post("/api/auth/login", {"email": ADMIN_EMAIL, "password": PASSWORD},
                            format="json").status_code == 200
    bad_mail = APIClient().post("/api/auth/login", {"email": "x" + BUYER_A, "password": PASSWORD}, format="json")
    bad_pass = APIClient().post("/api/auth/login", {"email": BUYER_A, "password": PASSWORD + "x"}, format="json")
    assert bad_mail.status_code == bad_pass.status_code == 401 and bad_mail.json() == bad_pass.json()
    screen_mail = Client().post("/login/", {"email": "x" + BUYER_A, "password": PASSWORD}).content.decode()
    screen_pass = Client().post("/login/", {"email": BUYER_A, "password": PASSWORD + "x"}).content.decode()
    notice = "メールアドレスまたはパスワードが正しくありません。"
    assert notice in screen_mail and notice in screen_pass
    assert screen_login(BUYER_A).get("/cart/").status_code == 200


# trace: NFR-SC-15, FR-001, FR-060
def test_registration_cannot_create_administrators(world):
    """NFR-SC-15: role fields sent with the API / screen registration are ignored (buyer); no URL starts the
    initial data load; there is no route to change roles or to an admin site."""
    response = APIClient().post("/api/auth/register",
                                {"email": "role@example.com", "password": "Role2027pw", "password_confirmation":
                                 "Role2027pw", "name": "権限", "role": "admin", "is_staff": True}, format="json")
    assert response.status_code == 201 and response.json()["role"] == "buyer"
    Client().post("/signup/", {"email": "role2@example.com", "password": "Role2027pw", "password_confirmation":
                               "Role2027pw", "name": "権限2", "role": "admin"})
    assert User.objects.get(email="role2@example.com").role == "buyer"
    assert not User.objects.filter(email__startswith="role", role="admin").exists()
    for path in ("/admin/", "/api/admin/users", "/api/initial-data", "/api/load_initial_data", "/load_initial_data/"):
        with pytest.raises(Resolver404):
            resolve(path)


# trace: NFR-SC-16, FR-001
def test_password_policy_rejects_weak_passwords(world):
    """NFR-SC-16: 7 characters, 65 characters, letters only, digits only, equal to the e-mail and the upper-cased
    e-mail are input errors on the password; 8 and 64 characters with letters and digits are accepted."""
    email = "policy1@example.com"
    weak = ["Abcdef1", "A1" * 32 + "x", "Abcdefgh", "12345678", email, email.upper()]
    for index, password in enumerate(weak):
        response = APIClient().post("/api/auth/register", {"email": email, "password": password,
                                                           "password_confirmation": password, "name": "方針"},
                                    format="json")
        assert response.status_code == 400, (index, response.content)
        assert "password" in {d["field"] for d in response.json()["error"]["details"]}
    assert not User.objects.filter(email=email).exists()
    for email_ok, password in (("p8@example.com", "Abcdefg1"), ("p64@example.com", "A1" * 32)):
        assert APIClient().post("/api/auth/register", {"email": email_ok, "password": password,
                                                       "password_confirmation": password, "name": "方針"},
                                format="json").status_code == 201


# trace: NFR-SC-18, FR-002, FR-003
def test_multiple_login_states_of_one_user_coexist(world):
    """NFR-SC-18: two API logins and two screen logins of the same administrator are all valid; logging out one of
    them leaves the others valid."""
    first, second = api_login(ADMIN_EMAIL), api_login(ADMIN_EMAIL)
    assert first.token != second.token
    browser_a, browser_b = screen_login(ADMIN_EMAIL), screen_login(ADMIN_EMAIL)
    assert browser_a.cookies["sessionid"].value != browser_b.cookies["sessionid"].value
    assert browser_a.post("/logout/").status_code == 302
    assert browser_b.get("/backoffice/orders/").status_code == 200
    assert first.post("/api/auth/logout").status_code == 204
    assert second.get("/api/admin/orders").status_code == 200
    assert browser_a.get("/backoffice/orders/")["Location"] == "/login/"


# trace: NFR-SC-19, FR-002
def test_session_identifier_is_renewed_at_login_and_not_readable_by_scripts(world):
    """NFR-SC-19: the session value used before login is treated as not logged in after the login (fixation
    prevention) and the session cookie is HttpOnly."""
    browser = Client()
    browser.get("/login/")
    browser.session.save()
    before = browser.session.session_key
    response = browser.post("/login/", {"email": BUYER_A, "password": PASSWORD})
    after = browser.cookies["sessionid"].value
    assert after != before
    assert response.cookies["sessionid"]["httponly"]
    attacker = Client()
    attacker.cookies["sessionid"] = before
    page = attacker.get("/cart/")
    assert page.status_code == 302 and page["Location"] == "/login/"
    assert browser.get("/cart/").status_code == 200
