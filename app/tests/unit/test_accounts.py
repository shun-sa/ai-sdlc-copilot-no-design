# trace: FR-001, FR-002, FR-003, FR-004, NFR-SC-01, NFR-SC-08, NFR-SC-06
# trace: NFR-SC-12, NFR-SC-14, NFR-SC-15, NFR-SC-16, NFR-SC-18
# trace: NFR-SC-22, AC-UC-001-001, AC-UC-001-003, AC-UC-001-004
# trace: AC-UC-001-005, AC-UC-001-006, AC-UC-001-007, AC-UC-001-008
# trace: AC-UC-001-009, AC-UC-001-010, AC-UC-001-011, AC-UC-001-012
# trace: AC-UC-001-013, AC-UC-001-014, AC-UC-001-015, AC-UC-001-017
# trace: AC-UC-001-019, AC-UC-002-001, AC-UC-002-002, AC-UC-002-004
# trace: AC-UC-002-005, AC-UC-002-006, AC-UC-002-007, AC-UC-002-008
# trace: AC-UC-002-009, AC-UC-002-010, AC-UC-002-011, AC-UC-002-012
# trace: AC-UC-002-013, AC-UC-002-019, AC-UC-002-020
"""FR-001 会員登録, FR-002 ログイン, FR-003 ログアウト, FR-004
ログイン利用者情報照会 (Web API and services).
"""

from __future__ import annotations

import base64
import logging
from datetime import timedelta

import pytest
from django.conf import global_settings
from django.contrib.auth.hashers import make_password

from accounts import services as account_services
from accounts.models import ApiToken, AuditEvent, AuditLog, AuditResult, Role, User
from core.errors import AuthenticationRequired, BusinessError
from core.logging import JsonLinesFormatter
from tests.unit.conftest import BASE_TIME, PASSWORD

VALID = {
    "email": "new.user@example.com",
    "password": "abcd1234",
    "password_confirmation": "abcd1234",
    "name": "新規 花子",
}


# trace: FR-001
def _register(api, **overrides):
    return api.post("/api/users", {**VALID, **overrides}, format="json")


# trace: FR-001
def _fields(response) -> set[str]:
    return {item["field"] for item in response.json()["error"]["details"]}


# AC: AC-UC-001-001, AC-UC-001-003, AC-UC-001-014, AC-UC-001-015
# AC: AC-UC-001-019
# trace: FR-001, NFR-SC-01, NFR-SC-15
@pytest.mark.django_db
class TestRegisterNormal:
    def test_registers_a_buyer_and_returns_the_result(self, api, frozen):
        response = _register(api, email="  New.User@Example.COM ", name="\u3000新規 花子 ")
        assert response.status_code == 201
        body = response.json()
        user = User.objects.get()
        assert body == {
            "user_id": user.pk,
            "email": "new.user@example.com",
            "name": "新規 花子",
            "role": "buyer",
            "registered_at": "2027-04-10T10:00:00+09:00",
        }
        assert user.role == Role.BUYER
        assert user.registered_at == BASE_TIME

    def test_registration_does_not_start_a_login_state_or_audit_entry(self, api):
        _register(api)
        assert ApiToken.objects.count() == 0
        assert AuditLog.objects.count() == 0
        assert "token" not in _register(api, email="other@example.com").json()

    def test_password_is_not_stored_in_plain_text(self, api):
        _register(api)
        user = User.objects.get()
        assert user.password != VALID["password"]
        assert VALID["password"] not in user.password
        assert user.check_password(VALID["password"])

    def test_same_password_gives_different_stored_values_with_default_pbkdf2(self, settings):
        settings.PASSWORD_HASHERS = global_settings.PASSWORD_HASHERS
        first, second = make_password("abcd1234"), make_password("abcd1234")
        assert first.startswith("pbkdf2_sha256$")
        assert first != second

    def test_password_spaces_are_kept(self, api):
        response = _register(api, password=" abcd1234 ", password_confirmation=" abcd1234 ")
        assert response.status_code == 201
        user = User.objects.get()
        assert user.check_password(" abcd1234 ")
        assert not user.check_password("abcd1234")

    def test_logged_in_buyer_and_admin_can_also_register(self, login_api, buyer, admin_user):
        assert _register(login_api(buyer), email="a@example.com").status_code == 201
        assert _register(login_api(admin_user), email="b@example.com").json()["role"] == "buyer"

    def test_role_in_request_is_ignored(self, api):
        assert _register(api, role="admin").json()["role"] == "buyer"


# AC: AC-UC-001-005, AC-UC-001-006, AC-UC-001-007, AC-UC-001-008
# AC: AC-UC-001-009, AC-UC-001-010, AC-UC-001-011, AC-UC-001-012
# AC: AC-UC-001-013
# trace: FR-001, NFR-SC-16
@pytest.mark.django_db
class TestRegisterValidation:
    @pytest.mark.parametrize(
        "password, ok",
        [
            ("abcd123", False),
            ("abcd1234", True),
            ("a1" * 32, True),
            ("a1" * 32 + "b", False),
        ],
    )
    def test_password_length_boundaries(self, api, password, ok):
        response = _register(api, password=password, password_confirmation=password)
        assert response.status_code == (201 if ok else 400)
        if not ok:
            assert response.json()["error"]["code"] == "VALIDATION_ERROR"
            assert _fields(response) == {"password"}

    @pytest.mark.parametrize("password", ["abcdefgh", "12345678"])
    def test_password_needs_letters_and_digits(self, api, password):
        response = _register(api, password=password, password_confirmation=password)
        assert response.status_code == 400 and _fields(response) == {"password"}

    def test_password_equal_to_email_case_insensitively_is_rejected(self, api):
        response = _register(
            api, email="user1@ex.jp", password="USER1@EX.JP", password_confirmation="USER1@EX.JP"
        )
        assert response.status_code == 400 and _fields(response) == {"password"}

    def test_confirmation_mismatch(self, api):
        response = _register(api, password_confirmation="abcd12345")
        assert response.status_code == 400 and _fields(response) == {"password_confirmation"}

    def test_confirmation_missing(self, api):
        response = _register(api, password_confirmation="")
        assert _fields(response) == {"password_confirmation"}

    @pytest.mark.parametrize(
        "name, ok",
        [
            ("", False),
            ("\u3000 ", False),
            ("あ" * 50, True),
            ("あ" * 51, False),
            (" " + "あ" * 50 + " ", True),
        ],
    )
    def test_name_length_boundaries_after_trimming(self, api, name, ok):
        response = _register(api, name=name)
        assert response.status_code == (201 if ok else 400)
        if ok:
            assert response.json()["name"] == name.strip(" \u3000")

    @pytest.mark.parametrize("length, ok", [(254, True), (255, False)])
    def test_email_length_boundary(self, api, length, ok):
        email = "a" * (length - len("@example.com")) + "@example.com"
        response = _register(api, email=email)
        assert response.status_code == (201 if ok else 400)

    @pytest.mark.parametrize(
        "email", ["plainaddress", "a@b@c", "@example.com", "user@", "us er@example.com", ""]
    )
    def test_email_format(self, api, email):
        response = _register(api, email=email)
        assert response.status_code == 400 and "email" in _fields(response)

    def test_all_invalid_fields_are_reported_together(self, api):
        response = api.post(
            "/api/users",
            {"email": "", "password": "", "password_confirmation": "x", "name": ""},
            format="json",
        )
        assert response.status_code == 400
        assert _fields(response) == {"email", "password", "password_confirmation", "name"}
        assert User.objects.count() == 0

    def test_non_string_values_are_input_errors(self, api):
        response = api.post(
            "/api/users",
            {"email": 1, "password": 2, "password_confirmation": 3, "name": 4},
            format="json",
        )
        assert response.status_code == 400
        assert _fields(response) == {"email", "password", "password_confirmation", "name"}

    def test_body_must_be_a_json_object(self, api):
        response = api.post("/api/users", [VALID], format="json")
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"

    def test_input_errors_are_reported_before_duplicates(self, api, make_user):
        make_user(email=VALID["email"])
        response = _register(api, password="short1", password_confirmation="short1")
        assert response.status_code == 400


# trace: FR-001, AC-UC-001-004, AC-UC-001-017
@pytest.mark.django_db
class TestRegisterDuplicate:
    def test_normalised_duplicate_is_business_error(self, api, make_user):
        make_user(email="new.user@example.com", role=Role.ADMIN)
        response = _register(api, email=" NEW.USER@example.com")
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"
        assert User.objects.count() == 1

    def test_concurrent_winner_is_reported_as_duplicate(self, monkeypatch, make_user):
        """The pre-check passes but the unique constraint rejects the
        insert (the other request won).
        """
        make_user(email="race@example.com")
        original_filter = User.objects.filter

        class NotYet:
            def exists(self):
                return False

        monkeypatch.setattr(
            User.objects,
            "filter",
            lambda *a, **k: (
                NotYet() if k.get("email") == "race@example.com" else original_filter(*a, **k)
            ),
        )
        with pytest.raises(BusinessError) as raised:
            account_services.register_member({**VALID, "email": "race@example.com"})
        assert raised.value.code == "EMAIL_ALREADY_REGISTERED"


# AC: AC-UC-002-001, AC-UC-002-002, AC-UC-002-004, AC-UC-002-007
# AC: AC-UC-002-010, AC-UC-002-020
# trace: FR-002, NFR-SC-08, NFR-SC-12, NFR-SC-18, NFR-SC-22
@pytest.mark.django_db
class TestLoginSuccess:
    def test_buyer_login_returns_token_expiry_and_user(self, api, buyer, frozen):
        response = api.post(
            "/api/auth/login", {"email": buyer.email, "password": PASSWORD}, format="json"
        )
        assert response.status_code == 200
        body = response.json()
        assert body["token"]
        assert body["expires_at"] == (BASE_TIME + timedelta(hours=24)).isoformat()
        assert body["user"] == {
            "user_id": buyer.pk,
            "email": buyer.email,
            "name": buyer.name,
            "role": "buyer",
        }
        entry = AuditLog.objects.get()
        assert (entry.event_type, entry.user_id, entry.result) == (
            AuditEvent.LOGIN_SUCCESS,
            buyer.pk,
            AuditResult.SUCCESS,
        )
        assert entry.occurred_at == BASE_TIME
        assert entry.detail is None

    def test_admin_login(self, api, admin_user):
        response = api.post(
            "/api/auth/login", {"email": admin_user.email, "password": PASSWORD}, format="json"
        )
        assert response.status_code == 200
        assert response.json()["user"]["role"] == "admin"

    def test_email_is_normalised_but_password_is_case_sensitive(self, api, buyer):
        ok = api.post(
            "/api/auth/login",
            {"email": "  BUYER1@Example.com\t", "password": PASSWORD},
            format="json",
        )
        assert ok.status_code == 200
        ng = api.post(
            "/api/auth/login", {"email": buyer.email, "password": PASSWORD.upper()}, format="json"
        )
        assert ng.status_code == 401

    def test_token_is_random_128_bits_or_more_and_only_its_digest_is_stored(self, api, buyer):
        token = api.post(
            "/api/auth/login", {"email": buyer.email, "password": PASSWORD}, format="json"
        ).json()["token"]
        assert len(base64.urlsafe_b64decode(token + "=" * (-len(token) % 4))) >= 16
        stored = ApiToken.objects.get()
        assert stored.token_digest != token
        assert stored.token_digest == account_services.token_digest(token)

    def test_each_login_starts_a_new_distinct_login_state(self, login_api, buyer):
        first, second = login_api(buyer), login_api(buyer)
        assert first.token != second.token
        assert first.get("/api/auth/me").status_code == 200
        assert second.get("/api/auth/me").status_code == 200
        assert ApiToken.objects.filter(user=buyer).count() == 2


# AC: AC-UC-002-005, AC-UC-002-006, AC-UC-002-007, AC-UC-002-019
# trace: FR-002, NFR-SC-12, NFR-SC-14, NFR-SC-22
@pytest.mark.django_db
class TestLoginFailure:
    def test_wrong_password_and_unknown_email_are_indistinguishable(self, api, buyer):
        wrong = api.post(
            "/api/auth/login", {"email": buyer.email, "password": "wrong1234"}, format="json"
        )
        unknown = api.post(
            "/api/auth/login", {"email": "nobody@example.com", "password": PASSWORD}, format="json"
        )
        assert wrong.status_code == unknown.status_code == 401
        assert wrong.json() == unknown.json()
        assert wrong.json()["error"]["code"] == "INVALID_CREDENTIALS"
        entries = list(AuditLog.objects.order_by("id"))
        assert [(e.event_type, e.user_id, e.result) for e in entries] == [
            (AuditEvent.LOGIN_FAILURE, buyer.pk, AuditResult.FAILURE),
            (AuditEvent.LOGIN_FAILURE, None, AuditResult.FAILURE),
        ]
        assert all(e.detail is None for e in entries)
        assert ApiToken.objects.count() == 0

    def test_missing_values_are_input_errors_without_audit(self, api):
        response = api.post("/api/auth/login", {"email": "  ", "password": ""}, format="json")
        assert response.status_code == 400
        assert {d["field"] for d in response.json()["error"]["details"]} == {"email", "password"}
        assert AuditLog.objects.count() == 0

    def test_no_body_is_input_error(self, api):
        assert api.post("/api/auth/login").status_code == 400

    def test_repeated_failures_do_not_lock_the_account(self, api, buyer):
        for _ in range(10):
            api.post(
                "/api/auth/login", {"email": buyer.email, "password": "wrong1234"}, format="json"
            )
        assert (
            api.post(
                "/api/auth/login", {"email": buyer.email, "password": PASSWORD}, format="json"
            ).status_code
            == 200
        )


# AC: AC-UC-002-011, AC-UC-002-012, AC-UC-002-013
# trace: FR-002, FR-004, NFR-SC-08
@pytest.mark.django_db
class TestLoginStateValidity:
    def test_me_returns_own_information(self, login_api, buyer):
        response = login_api(buyer).get("/api/auth/me")
        assert response.status_code == 200
        assert response.json() == {
            "user_id": buyer.pk,
            "email": buyer.email,
            "name": buyer.name,
            "role": "buyer",
        }

    def test_valid_until_one_second_before_expiry(self, login_api, buyer, frozen):
        client = login_api(buyer)
        frozen.advance(hours=24, seconds=-1)
        assert client.get("/api/auth/me").status_code == 200
        frozen.advance(seconds=1)
        response = client.get("/api/auth/me")
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"

    @pytest.mark.parametrize(
        "header", [None, "Bearer", "Bearer unknown-token", "Token abc", "Bearer a b"]
    )
    def test_missing_or_unknown_token_is_authentication_error(self, api, header):
        if header:
            api.credentials(HTTP_AUTHORIZATION=header)
        response = api.get("/api/auth/me")
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"

    def test_resolve_token_rejects_empty(self):
        assert account_services.resolve_token("") is None


# AC: AC-UC-002-007, AC-UC-002-009, AC-UC-002-010
# trace: FR-003, NFR-SC-18, NFR-SC-22
@pytest.mark.django_db
class TestLogout:
    def test_logout_ends_only_the_used_login_state(self, login_api, buyer, frozen):
        first, second = login_api(buyer), login_api(buyer)
        AuditLog.objects.all().delete()
        response = first.post("/api/auth/logout")
        assert response.status_code == 204
        assert response.content == b""
        assert first.get("/api/auth/me").status_code == 401
        assert second.get("/api/auth/me").status_code == 200
        entry = AuditLog.objects.get()
        assert (entry.event_type, entry.user_id, entry.result, entry.occurred_at) == (
            AuditEvent.LOGOUT,
            buyer.pk,
            AuditResult.SUCCESS,
            BASE_TIME,
        )

    def test_logout_without_login_is_authentication_error(self, api):
        response = api.post("/api/auth/logout")
        assert response.status_code == 401
        assert AuditLog.objects.count() == 0

    def test_second_logout_is_authentication_error(self, login_api, buyer):
        client = login_api(buyer)
        assert client.post("/api/auth/logout").status_code == 204
        assert client.post("/api/auth/logout").status_code == 401
        assert AuditLog.objects.filter(event_type=AuditEvent.LOGOUT).count() == 1

    def test_service_rejects_missing_or_already_ended_state(self, login_api, buyer):
        with pytest.raises(AuthenticationRequired):
            account_services.api_logout(None)
        login_api(buyer)
        token = ApiToken.objects.get()
        ApiToken.objects.filter(pk=token.pk).update(revoked_at=BASE_TIME)
        with pytest.raises(AuthenticationRequired):
            account_services.api_logout(token)
        assert not AuditLog.objects.filter(event_type=AuditEvent.LOGOUT).exists()

    def test_screen_audit_helpers(self, buyer):
        account_services.record_screen_login(buyer)
        account_services.record_screen_logout(buyer.pk)
        assert list(AuditLog.objects.order_by("id").values_list("event_type", "user_id")) == [
            (AuditEvent.LOGIN_SUCCESS, buyer.pk),
            (AuditEvent.LOGOUT, buyer.pk),
        ]


# trace: FR-001, FR-002, FR-003, NFR-SC-06, AC-UC-002-008
@pytest.mark.django_db
class TestNoPersonalDataInLogs:
    def test_registration_and_login_logs_have_no_email_password_or_name(self, api, caplog):
        with caplog.at_level("INFO"):
            _register(api)
            api.post(
                "/api/auth/login",
                {"email": VALID["email"], "password": VALID["password"]},
                format="json",
            )
            api.post(
                "/api/auth/login",
                {"email": VALID["email"], "password": "wrong1234"},
                format="json",
            )
        text = " ".join(str(getattr(r, "fields", r.getMessage())) for r in caplog.records)
        for value in (VALID["email"], VALID["password"], VALID["name"], "wrong1234"):
            assert value not in text

    def test_api_login_state_value_never_reaches_application_or_audit_logs(
        self, api, make_user, caplog
    ):
        """NFR-SC-06 / AC-UC-002-008 (QR-UT-002): after the
        AC-UC-002-007 operations (login, wrong password, unknown e-mail,
        logout) and authenticated Web API requests, neither the written
        application log lines nor the audit log contain the notified
        login state value, the e-mail addresses, passwords or the name.
        """
        user = make_user(email="hanako.sato@example.com", password="Passw0rd", name="佐藤 花子")
        with caplog.at_level(logging.DEBUG):
            login = api.post(
                "/api/auth/login",
                {"email": "hanako.sato@example.com", "password": "Passw0rd"},
                format="json",
            )
            assert login.status_code == 200
            token = login.json()["token"]
            assert (
                api.post(
                    "/api/auth/login",
                    {"email": "hanako.sato@example.com", "password": "Wrong1234"},
                    format="json",
                ).status_code
                == 401
            )
            assert (
                api.post(
                    "/api/auth/login",
                    {"email": "nobody@example.com", "password": "Passw0rd"},
                    format="json",
                ).status_code
                == 401
            )
            api.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
            assert api.get("/api/auth/me").status_code == 200
            assert api.get("/api/cart").status_code == 200
            assert api.post("/api/auth/logout").status_code == 204
            assert (
                api.get("/api/auth/me").status_code == 401
            )  # the ended login state value is sent once more
        written = _written_log_lines(caplog.records)
        access = [
            r.fields for r in caplog.records if getattr(r, "fields", {}).get("event") == "access"
        ]
        assert (
            len(access) == 7 and access[3]["user_id"] == user.pk
        )  # the application log lines were captured
        audit = " ".join(
            f"{e.event_type} {e.user_id} {e.result} {e.detail}" for e in AuditLog.objects.all()
        )
        assert AuditLog.objects.count() == 4
        for value in (
            "hanako.sato@example.com",
            "nobody@example.com",
            "Passw0rd",
            "Wrong1234",
            "佐藤 花子",
            token,
        ):
            assert value not in written
            assert value not in audit

    def test_screen_login_state_value_never_reaches_logs(self, client, buyer, caplog):
        """NFR-SC-06 (QR-UT-002): the value identifying the screen login
        state is not written to any log line.
        """
        with caplog.at_level(logging.DEBUG):
            assert (
                client.post("/login", {"email": buyer.email, "password": PASSWORD}).status_code
                == 302
            )
            session_value = client.cookies["sessionid"].value
            assert client.get("/orders").status_code == 200
            assert client.post("/logout").status_code == 302
        written = _written_log_lines(caplog.records)
        assert any(getattr(r, "fields", {}).get("user_id") == buyer.pk for r in caplog.records)
        assert session_value
        for value in (session_value, buyer.email, PASSWORD, buyer.name):
            assert value not in written


# trace: NFR-SC-06
def _written_log_lines(records) -> str:
    """The lines the production JSON Lines formatter writes for the
    captured records, plus their raw messages.
    """
    formatter = JsonLinesFormatter()
    return "\n".join(
        f"{formatter.format(record)} {record.getMessage()} {record.args!r}" for record in records
    )
