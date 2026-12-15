# trace: FR-001, FR-002, FR-003, SCR-003, SCR-004, SCR-901, NFR-SC-05
# trace: NFR-SC-09, NFR-US-10, NFR-SC-19, NFR-US-04, AC-UC-001-002
# trace: AC-UC-001-018, AC-UC-002-003, AC-UC-002-015, AC-UC-002-016
# trace: AC-UC-002-017, AC-UC-002-018, AC-UC-002-021, NFR-US-05
"""Screens SCR-003 会員登録 / SCR-004 ログイン and the common ログアウト
operation.
"""

from __future__ import annotations

import pytest
from django.test import Client

from accounts.models import AuditEvent, AuditLog, User
from core import formguard
from tests.unit.conftest import PASSWORD

NOTICE = "稼働確認用：決済・出荷は模擬です。実際の支払・商品発送は行いません。"
LOGIN_REQUIRED = (
    "ログインが必要です。ログインしていないか、30分間操作がなかったためログインが切れています。"
)


# trace: SCR-003, SCR-004
def _text(response) -> str:
    return response.content.decode()


# AC: AC-UC-001-002, AC-UC-001-018
# trace: FR-001, SCR-003, NFR-US-10, NFR-US-04
@pytest.mark.django_db
class TestSignupScreen:
    FORM = {
        "email": "Hanako@Example.com",
        "password": "abcd1234",
        "password_confirmation": "abcd1234",
        "name": "花子",
    }

    def test_form_and_verification_notice(self, client):
        response = client.get("/signup")
        assert response.status_code == 200
        assert "<title>会員登録｜MiniCommerce</title>" in _text(response)
        assert NOTICE in _text(response)

    def test_successful_signup_goes_to_login_with_message(self, client):
        response = client.post("/signup", self.FORM, follow=True)
        assert response.redirect_chain[-1][0] == "/login"
        assert "会員登録が完了しました。ログインしてください。" in _text(response)
        assert User.objects.get().email == "hanako@example.com"
        assert "_auth_user_id" not in client.session

    def test_input_errors_keep_values_except_passwords(self, client):
        response = client.post(
            "/signup",
            {**self.FORM, "password": "short", "password_confirmation": "short", "name": ""},
        )
        assert response.status_code == 200
        text = _text(response)
        assert 'value="Hanako@Example.com"' in text
        assert "short" not in text
        assert "氏名を入力してください。" in text
        assert User.objects.count() == 0

    def test_duplicate_email_message(self, client, make_user):
        make_user(email="hanako@example.com")
        response = client.post("/signup", self.FORM)
        assert response.status_code == 200
        assert "このメールアドレスは既に登録されています。" in _text(response)

    def test_repeated_submission_of_the_same_form_registers_once(self, client):
        token = formguard.issue()
        client.post("/signup", {**self.FORM, "form_token": token})
        second = client.post("/signup", {**self.FORM, "form_token": token})
        assert second.status_code == 302 and second.url == "/signup"
        assert User.objects.count() == 1


# AC: AC-UC-002-003, AC-UC-002-016, AC-UC-002-017, AC-UC-002-021
# trace: FR-002, SCR-004, NFR-SC-09, NFR-SC-19
@pytest.mark.django_db
class TestLoginScreen:
    def test_buyer_goes_to_product_list_and_admin_to_order_list(self, buyer, admin_user):
        buyer_client, admin_client = Client(), Client()
        assert buyer_client.post("/login", {"email": buyer.email, "password": PASSWORD}).url == "/"
        assert (
            admin_client.post("/login", {"email": admin_user.email, "password": PASSWORD}).url
            == "/admin/orders"
        )
        assert AuditLog.objects.filter(event_type=AuditEvent.LOGIN_SUCCESS).count() == 2

    def test_return_to_the_original_screen(self, client, buyer):
        redirected = client.get("/orders")
        assert redirected.status_code == 302 and redirected.url == "/login?next=%2Forders"
        page = client.get(redirected.url)
        assert 'name="next" value="/orders"' in _text(page)
        assert LOGIN_REQUIRED in _text(page)
        assert (
            client.post(
                "/login", {"email": buyer.email, "password": PASSWORD, "next": "/orders"}
            ).url
            == "/orders"
        )

    @pytest.mark.parametrize(
        "unsafe", ["https://evil.example/", "//evil.example/", "/api/cart", "/\\evil", "cart"]
    )
    def test_return_path_is_limited_to_own_screens(self, client, buyer, unsafe):
        response = client.post(
            "/login", {"email": buyer.email, "password": PASSWORD, "next": unsafe}
        )
        assert response.url == "/"

    def test_failure_message_keeps_email_and_records_audit(self, client, buyer):
        response = client.post("/login", {"email": buyer.email, "password": "wrong1234"})
        assert response.status_code == 200
        assert "メールアドレスまたはパスワードが正しくありません。" in _text(response)
        assert f'value="{buyer.email}"' in _text(response)
        assert "wrong1234" not in _text(response)
        assert AuditLog.objects.get().event_type == AuditEvent.LOGIN_FAILURE

    def test_missing_values(self, client):
        response = client.post("/login", {"email": "", "password": ""})
        assert "メールアドレスを入力してください。" in _text(response)
        assert "パスワードを入力してください。" in _text(response)

    def test_session_cookie_is_http_only_and_renewed(self, client, buyer):
        """NFR-SC-19 / SEC-UT-001: the value sent as the screen login
        state before logging in (an established pre-login session, e.g.
        one planted by an attacker) must be treated as not logged in
        after the login, and the login state must not be readable by
        scripts (HttpOnly, AC-UC-002-021)."""
        pre_login = (
            client.session
        )  # establishes a pre-login session and sends its cookie from now on
        pre_login["pre_login_marker"] = "planted"
        pre_login.save()
        old_value = client.cookies["sessionid"].value
        assert old_value == pre_login.session_key
        assert client.get("/login").status_code == 200
        assert (
            client.cookies["sessionid"].value == old_value
        )  # still the pre-login value when submitting

        response = client.post("/login", {"email": buyer.email, "password": PASSWORD})
        assert response.status_code == 302 and response.url == "/"
        cookie = client.cookies["sessionid"]
        assert cookie["httponly"] is True
        assert cookie.value != old_value
        assert client.get("/orders").status_code == 200  # the renewed value is the logged-in state

        attacker = Client()
        attacker.cookies["sessionid"] = old_value
        replay = attacker.get("/orders")
        assert replay.status_code == 302 and replay.url == "/login?next=%2Forders"
        assert "_auth_user_id" not in attacker.session

    def test_double_submission_is_ignored(self, client, buyer):
        token = formguard.issue()
        client.post("/login", {"email": buyer.email, "password": PASSWORD, "form_token": token})
        second = client.post(
            "/login", {"email": buyer.email, "password": PASSWORD, "form_token": token}
        )
        assert second.url == "/login"
        assert AuditLog.objects.count() == 1


# trace: FR-003, SCR-004, AC-UC-002-018
@pytest.mark.django_db
class TestLogoutScreen:
    def test_logout_returns_to_product_list_with_message(self, web_login, buyer):
        client = web_login(buyer)
        response = client.post("/logout", follow=True)
        assert response.redirect_chain[-1][0] == "/"
        assert "ログアウトしました。" in _text(response)
        assert "_auth_user_id" not in client.session
        entry = AuditLog.objects.get()
        assert (entry.event_type, entry.user_id) == (AuditEvent.LOGOUT, buyer.pk)

    def test_logout_when_not_logged_in_goes_to_login(self, client):
        response = client.post("/logout")
        assert response.status_code == 302 and response.url == "/login"

    def test_logout_requires_post(self, web_login, buyer):
        assert web_login(buyer).get("/logout").status_code == 405

    def test_screen_logout_keeps_other_login_states(self, client, login_api, buyer):
        api_client = login_api(buyer)
        client.post("/login", {"email": buyer.email, "password": PASSWORD})
        client.post("/logout")
        assert api_client.get("/api/auth/me").status_code == 200

    def test_login_without_permission_for_the_original_screen_shows_scr901(self, client, buyer):
        redirected = client.get("/admin/skus")
        response = client.post(
            "/login",
            {"email": buyer.email, "password": PASSWORD, "next": "/admin/skus"},
            follow=True,
        )
        assert redirected.url == "/login?next=%2Fadmin%2Fskus"
        assert response.status_code == 403
        assert "この画面・操作を利用する権限がありません" in _text(response)


# trace: SCR-004, NFR-SC-09, AC-UC-002-015
@pytest.mark.django_db
class TestInactivityTimeout:
    def test_screen_login_ends_after_thirty_minutes_without_requests(self, client, buyer, frozen):
        client.post("/login", {"email": buyer.email, "password": PASSWORD})
        frozen.advance(minutes=29, seconds=59)
        assert client.get("/orders").status_code == 200
        frozen.advance(minutes=30)
        response = client.get("/orders")
        assert response.status_code == 302 and response.url.startswith("/login?next=")
        assert LOGIN_REQUIRED in _text(client.get(response.url))

    def test_each_request_extends_the_session(self, client, buyer, frozen):
        client.post("/login", {"email": buyer.email, "password": PASSWORD})
        for _ in range(3):
            frozen.advance(minutes=20)
            assert client.get("/orders").status_code == 200
        frozen.advance(minutes=31)
        assert client.get("/orders").status_code == 302


# trace: NFR-US-05, NFR-SC-09, NFR-SC-05, SCR-004
@pytest.mark.django_db
class TestSessionExtension:
    """「ログインを延長する」 on the warning before the 30 minutes end
    (NFR-US-05 / JIS X 8341-3 2.2.1).  The extension is a screen
    request, so the 30 minutes restart from it (CMN-10, NFR-SC-09); a
    login state that has already ended is not revived.
    """

    EXTEND = "/session/extend"
    FROM_SCRIPT = {"HTTP_X_MC_SESSION_EXTEND": "1"}

    @pytest.mark.parametrize(
        "after_extension, status", [({"minutes": 29, "seconds": 59}, 200), ({"minutes": 30}, 302)]
    )
    def test_extension_restarts_the_thirty_minutes(
        self, client, buyer, frozen, after_extension, status
    ):
        client.post("/login", {"email": buyer.email, "password": PASSWORD})
        frozen.advance(minutes=29)
        response = client.post(self.EXTEND, **self.FROM_SCRIPT)
        assert response.status_code == 204 and response.content == b""
        frozen.advance(**after_extension)
        assert client.get("/orders").status_code == status

    def test_extension_after_the_end_is_401_and_does_not_revive_the_login(
        self, client, buyer, frozen
    ):
        client.post("/login", {"email": buyer.email, "password": PASSWORD})
        frozen.advance(minutes=30)
        assert client.post(self.EXTEND, **self.FROM_SCRIPT).status_code == 401
        assert "_auth_user_id" not in client.session
        response = client.get("/orders")
        assert response.status_code == 302 and response.url == "/login?next=%2Forders"

    def test_form_after_the_end_goes_to_login_and_back_to_the_screen(self, client, buyer, frozen):
        client.post("/login", {"email": buyer.email, "password": PASSWORD})
        frozen.advance(minutes=30)
        response = client.post(self.EXTEND, {"return_to": "/orders"})
        assert response.status_code == 302 and response.url == "/login?next=%2Forders"
        assert LOGIN_REQUIRED in _text(client.get(response.url))
        assert "_auth_user_id" not in client.session

    def test_extension_without_csrf_token_is_refused(self, buyer):
        client = Client(enforce_csrf_checks=True)
        client.force_login(buyer)
        assert client.post(self.EXTEND, **self.FROM_SCRIPT).status_code == 403

    def test_extension_requires_post(self, web_login, buyer):
        assert web_login(buyer).get(self.EXTEND).status_code == 405


# trace: NFR-SC-05, SCR-901
@pytest.mark.django_db
class TestCsrf:
    def test_update_without_csrf_token_is_refused(self, buyer):
        client = Client(enforce_csrf_checks=True)
        client.force_login(buyer)
        response = client.post("/logout")
        assert response.status_code == 403
        assert "この画面・操作を利用する権限がありません" in _text(response)
        assert "_auth_user_id" in client.session

    def test_api_csrf_failure_is_json(self, rf):
        from web.views.errors import csrf_failure

        response = csrf_failure(rf.post("/api/cart"))
        assert response.status_code == 403 and b"PERMISSION_DENIED" in response.content
