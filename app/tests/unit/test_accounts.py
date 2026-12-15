# trace: FR-001, FR-002, FR-003, FR-004, NFR-SC-01, NFR-SC-08, NFR-SC-09, NFR-SC-12, NFR-SC-15, NFR-SC-16, NFR-SC-22
# trace: NFR-SC-23, DR-001, DR-015
"""Unit tests of membership and authentication: FR-001 会員登録, FR-002 ログイン, FR-003 ログアウト,
FR-004 ログイン利用者情報照会 (Web API, screens SCR-003 / SCR-004 and the service rules)."""

from datetime import datetime

import pytest
from django.db import IntegrityError

from accounts import services
from accounts.models import ApiToken, AuditLog, User
from core.authentication import token_digest
from core.clock import JST
from core.errors import AuthenticationRequired, BusinessError, InvalidCredentials, ValidationFailed

pytestmark = pytest.mark.django_db

VALID = {
    "email": "new.member@example.com",
    "password": "Abcdefg1",
    "password_confirmation": "Abcdefg1",
    "name": "新規 会員",
}


# trace: FR-001, NFR-SC-01, NFR-SC-15
def test_register_api_creates_buyer_with_normalized_values(anon_api, clock_at):
    """[FR-001, NFR-SC-01, NFR-SC-15] normal-case:
    会員登録は正規化したメール・氏名で購入者を登録し201、パスワードはソルト付き一方向ハッシュで保存し応答に含めない
    """
    clock_at("2027-04-01T10:00:00.700+09:00")
    body = {**VALID, "email": "  New.Member@Example.COM ", "name": "\u3000新規 会員 ", "role": "admin"}
    response = anon_api.post("/api/auth/register", body, format="json")
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "new.member@example.com" and data["name"] == "新規 会員" and data["role"] == "buyer"
    assert data["registered_at"] == "2027-04-01T10:00:00+09:00"
    assert "password" not in data
    user = User.objects.get(pk=data["user_id"])
    assert user.role == "buyer"
    assert user.password != "Abcdefg1" and user.password.startswith("pbkdf2_sha256$")
    assert user.check_password("Abcdefg1")


# trace: FR-001
def test_register_reports_every_missing_item(anon_api):
    """[FR-001] invalid-input:
    E-001-01 未入力の全項目（メール・パスワード・確認・氏名）の項目名と理由をまとめて通知し登録しない
    """
    response = anon_api.post("/api/auth/register", {}, format="json")
    assert response.status_code == 400
    fields = [item["field"] for item in response.json()["error"]["details"]]
    assert fields == ["email", "password", "password_confirmation", "name"]
    assert User.objects.count() == 0


# trace: FR-001, NFR-SC-16
@pytest.mark.parametrize(
    ("password", "ok"),
    [
        ("Abcdef1", False),
        ("Abcdefg1", True),
        ("A1" + "b" * 62, True),
        ("A1" + "b" * 63, False),
        ("abcdefgh", False),
        ("12345678", False),
        (" Abcdef1", True),
        ("Abcdef1 ", True),
    ],
)
def test_register_password_policy_boundaries(password, ok):
    """[FR-001, NFR-SC-16] boundary-value:
    パスワードは8〜64文字・英字と数字を各1文字以上。前後の空白は除去せず文字数に数える
    """
    body = {**VALID, "password": password, "password_confirmation": password}
    if ok:
        user = services.register_member(body["email"], password, password, body["name"])
        assert user.check_password(password)
    else:
        with pytest.raises(ValidationFailed) as raised:
            services.register_member(body["email"], password, password, body["name"])
        assert {item["field"] for item in raised.value.details} == {"password"}


# trace: FR-001, NFR-SC-16
def test_register_rejects_password_equal_to_the_email():
    """[FR-001, NFR-SC-16] invalid-input:
    E-001-01 英小文字化したパスワードが正規化後のメールアドレスと一致する場合は、パスワードの項目名と
    理由を通知し登録しない（大小文字の違いは区別しない。一致しなければ同じパスワードで登録できる）
    """
    with pytest.raises(ValidationFailed) as raised:
        services.register_member("Abc123@Example.com", "ABC123@EXAMPLE.COM", "ABC123@EXAMPLE.COM", "氏名")
    # E-001-01 notifies the item name and a reason; the wording of the reason is not defined by the requirements.
    assert [item["field"] for item in raised.value.details] == ["password"]
    assert isinstance(raised.value.details[0]["reason"], str) and raised.value.details[0]["reason"].strip()
    assert User.objects.count() == 0
    other = services.register_member("other123@example.com", "ABC123@EXAMPLE.COM", "ABC123@EXAMPLE.COM", "氏名")
    assert other.check_password("ABC123@EXAMPLE.COM")


# trace: FR-001
@pytest.mark.parametrize(
    ("field", "value", "ok"),
    [
        ("name", "あ" * 50, True),
        ("name", "あ" * 51, False),
        ("name", "   ", False),
        ("email", "a" * 64 + "@" + "b" * 189, True),
        ("email", "a" * 64 + "@" + "b" * 190, False),
        ("email", "no-at-mark.example.com", False),
        ("email", "with space@example.com", False),
    ],
)
def test_register_email_and_name_boundaries(field, value, ok):
    """[FR-001] boundary-value: 氏名は除去後1〜50文字、メールは正規化後254文字以下かつメールアドレス形式"""
    body = {**VALID, field: value}
    if ok:
        assert services.register_member(body["email"], body["password"], body["password_confirmation"], body["name"]).pk
    else:
        with pytest.raises(ValidationFailed) as raised:
            services.register_member(body["email"], body["password"], body["password_confirmation"], body["name"])
        assert [item["field"] for item in raised.value.details] == [field]


# trace: FR-001
@pytest.mark.parametrize("confirmation", ["", "Abcdefg2", "Abcdefg1 "])
def test_register_requires_matching_confirmation(confirmation):
    """[FR-001] invalid-input:
    E-001-01 パスワード（確認）の未入力・不一致（前後の空白は除去しない）は、パスワード（確認）の
    項目名と理由を通知し登録しない
    """
    with pytest.raises(ValidationFailed) as raised:
        services.register_member(VALID["email"], VALID["password"], confirmation, VALID["name"])
    # E-001-01 notifies the item name and a reason; the wording of the reason is not defined by the requirements.
    assert [item["field"] for item in raised.value.details] == ["password_confirmation"]
    assert isinstance(raised.value.details[0]["reason"], str) and raised.value.details[0]["reason"].strip()
    assert User.objects.count() == 0


# trace: FR-001
def test_register_rejects_already_registered_email(make, anon_api):
    """[FR-001] invalid-input:
    E-001-02 正規化後に同じメールアドレスが登録済みなら409 EMAIL_ALREADY_REGISTERED、利用者を追加しない
    """
    make.buyer(email="taken@example.com")
    response = anon_api.post("/api/auth/register", {**VALID, "email": " TAKEN@example.com"}, format="json")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"
    assert User.objects.count() == 1


# trace: FR-001
def test_register_concurrent_duplicate_is_reported_as_registered(monkeypatch):
    """[FR-001] exception: 同一メールの同時登録で他方が先に登録した場合（一意制約違反）もE-001-02とし、登録しない"""

    def raise_integrity(**kwargs):
        raise IntegrityError("duplicate key value")

    monkeypatch.setattr(User.objects, "create_user", raise_integrity)
    with pytest.raises(BusinessError) as raised:
        services.register_member(
            **{
                "email_raw": VALID["email"],
                "password_raw": VALID["password"],
                "password_confirmation_raw": VALID["password"],
                "name_raw": VALID["name"],
            }
        )
    assert raised.value.code == "EMAIL_ALREADY_REGISTERED"
    assert User.objects.count() == 0


# trace: FR-002, NFR-SC-08, NFR-SC-22
def test_login_api_issues_random_login_state_valid_for_24_hours(make, anon_api, clock_at):
    """[FR-002, NFR-SC-08, NFR-SC-22] normal-case:
    ログインは128bit以上の推測困難な値を発行し有効期限＝ログイン時刻＋24時間、値はダイジェストのみ保存し監査ログにロ
    グイン成功を記録
    """
    buyer = make.buyer(email="login@example.com")
    clock_at("2027-04-01T10:00:00.500+09:00")
    response = anon_api.post(
        "/api/auth/login",
        {"email": " LOGIN@example.com ", "password": buyer.raw_password},
        format="json",
        HTTP_X_REQUEST_ID="aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
    )
    assert response.status_code == 200
    data = response.json()
    assert len(data["token"]) >= 43  # 32 random bytes = 256 bits
    assert data["expires_at"] == "2027-04-02T10:00:00+09:00"
    assert data["user"] == {"user_id": buyer.pk, "email": "login@example.com", "name": buyer.name, "role": "buyer"}
    stored = ApiToken.objects.get(user=buyer)
    assert stored.key_digest == token_digest(data["token"]) and data["token"] not in stored.key_digest
    audit = AuditLog.objects.get(event_type="login_success")
    assert audit.user_id == buyer.pk and audit.result == "success"
    assert audit.request_id == "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
    assert audit.occurred_at == datetime(2027, 4, 1, 10, 0, tzinfo=JST)


# trace: FR-002, NFR-SC-08
def test_login_states_are_unique_and_multiple_logins_stay_valid(make, api_as):
    """[FR-002, NFR-SC-08] normal-case:
    CMN-11 多重ログインを認め、ログインのたびに異なる値を発行し既存の値も有効のまま
    """
    buyer = make.buyer()
    first, second = api_as(buyer), api_as(buyer)
    assert first.raw_token != second.raw_token
    assert first.get("/api/auth/me").status_code == 200
    assert second.get("/api/auth/me").status_code == 200


# trace: FR-002
def test_login_requires_both_items_without_audit(anon_api):
    """[FR-002] invalid-input:
    E-002-01 メール・パスワードの未入力は全項目を通知（400）し、ログイン状態を開始せず監査ログも記録しない
    """
    response = anon_api.post("/api/auth/login", {"email": "  ", "password": ""}, format="json")
    assert response.status_code == 400
    assert [item["field"] for item in response.json()["error"]["details"]] == ["email", "password"]
    assert AuditLog.objects.count() == 0 and ApiToken.objects.count() == 0


# trace: FR-002, NFR-SC-12, NFR-SC-22
def test_login_failure_does_not_tell_which_item_is_wrong(make, anon_api):
    """[FR-002, NFR-SC-12, NFR-SC-22] security:
    E-002-02 未登録メール・パスワード誤りは同じ401 INVALID_CREDENTIALSで区別せず、監査ログにログイン失敗を記録
    """
    buyer = make.buyer(email="known@example.com")
    wrong = anon_api.post("/api/auth/login", {"email": "known@example.com", "password": "Wrong1234"}, format="json")
    unknown = anon_api.post("/api/auth/login", {"email": "nobody@example.com", "password": "Wrong1234"}, format="json")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert wrong.json()["error"]["code"] == "INVALID_CREDENTIALS"
    failures = list(AuditLog.objects.filter(event_type="login_failure").order_by("id"))
    assert [(a.user_id, a.result) for a in failures] == [(buyer.pk, "failure"), (None, "failure")]
    assert ApiToken.objects.count() == 0


# trace: FR-002
def test_login_is_not_locked_after_repeated_failures(make):
    """[FR-002] normal-case:
    E-002-02 アカウントロックを行わず再試行回数を制限しない（失敗が続いても正しいパスワードでログインできる）
    """
    buyer = make.buyer()
    for _ in range(6):
        with pytest.raises(InvalidCredentials):
            services.authenticate_member(buyer.email, "Wrong1234")
    assert services.login_api(buyer.email, buyer.raw_password).user == buyer


# trace: NFR-SC-08, FR-004
@pytest.mark.parametrize(
    ("now", "status"), [("2027-04-02T09:59:59.999+09:00", 200), ("2027-04-02T10:00:00+09:00", 401)]
)
def test_api_login_state_expires_at_24_hours(make, api_as, clock_at, now, status):
    """[NFR-SC-08, FR-004] boundary-value:
    CMN-09/CMN-29 処理時刻（秒）＜有効期限の間だけ有効。ログイン10:00:00の翌日9:59:59.999は有効、10:00:00は401
    """
    buyer = make.buyer()
    clock_at("2027-04-01T10:00:00+09:00")
    client = api_as(buyer)
    clock_at(now)
    assert client.get("/api/auth/me").status_code == status


# trace: FR-004, NFR-SC-08
@pytest.mark.parametrize("header", ["", "Bearer", "Token abc", "Bearer a b", "bearer xyz", "Bearer not-issued-value"])
def test_api_rejects_malformed_or_unknown_login_state(anon_api, header):
    """[FR-004, NFR-SC-08] security: 形式不正・未発行のログイン状態は未ログインとして401 AUTHENTICATION_REQUIRED"""
    response = anon_api.get("/api/auth/me", HTTP_AUTHORIZATION=header)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"


# trace: FR-003, NFR-SC-22
def test_logout_ends_only_the_requesting_login_state(make, api_as):
    """[FR-003, NFR-SC-22] normal-case:
    CMN-12 ログアウトは要求したログイン状態だけを解除（204）し他は有効、監査ログにログアウトを記録
    """
    buyer = make.buyer()
    first, second = api_as(buyer), api_as(buyer)
    response = first.post("/api/auth/logout")
    assert response.status_code == 204 and response.content == b""
    assert first.get("/api/auth/me").status_code == 401
    assert second.get("/api/auth/me").status_code == 200
    assert AuditLog.objects.filter(event_type="logout", user_id=buyer.pk, result="success").count() == 1


# trace: FR-003
def test_logout_requires_login(anon_api):
    """[FR-003] security: E-003-01 未ログインのログアウトは401 AUTHENTICATION_REQUIRED、監査ログを記録しない"""
    response = anon_api.post("/api/auth/logout")
    assert response.status_code == 401
    assert AuditLog.objects.count() == 0


# trace: FR-003
def test_logout_of_already_removed_login_state_is_authentication_error(make):
    """[FR-003] exception:
    E-003-01 同時のログアウトで既に解除済みのログイン状態は認証エラーとし、監査ログを記録しない
    """
    buyer = make.buyer()
    services.login_api(buyer.email, buyer.raw_password)
    token = ApiToken.objects.get(user=buyer)
    ApiToken.objects.filter(pk=token.pk).delete()
    with pytest.raises(AuthenticationRequired):
        services.logout_api(token)
    assert AuditLog.objects.filter(event_type="logout").count() == 0


# trace: FR-004
def test_me_returns_only_the_four_profile_items(make, api_as, anon_api):
    """[FR-004] normal-case: ログイン利用者情報は利用者ID・メール・氏名・利用者区分のみを返す。未ログインは401"""
    admin = make.admin(email="admin@example.com")
    response = api_as(admin).get("/api/auth/me")
    assert response.status_code == 200
    assert response.json() == {"user_id": admin.pk, "email": "admin@example.com", "name": admin.name, "role": "admin"}
    assert anon_api.get("/api/auth/me").status_code == 401


# trace: NFR-SC-23
def test_audit_log_is_append_only(make):
    """[NFR-SC-23] security: 監査ログは追記のみで、アプリケーションから更新・削除できない"""
    buyer = make.buyer()
    services.record_screen_login(buyer)
    audit = AuditLog.objects.get()
    audit.result = "failure"
    with pytest.raises(PermissionError):
        audit.save()
    with pytest.raises(PermissionError):
        audit.delete()
    with pytest.raises(PermissionError):
        AuditLog.objects.filter(pk=audit.pk).update(result="failure")
    with pytest.raises(PermissionError):
        AuditLog.objects.all().delete()
    assert AuditLog.objects.get().result == "success"


# trace: FR-001
def test_signup_screen_registers_without_logging_in(client):
    """[FR-001] normal-case: SCR-003 会員登録成功でSCR-004へ遷移し登録完了を案内、ログイン状態は開始しない"""
    assert client.get("/signup/").status_code == 200
    response = client.post("/signup/", VALID)
    assert response.status_code == 302 and response["Location"] == "/login/"
    assert User.objects.filter(email=VALID["email"], role="buyer").exists()
    page = client.get("/login/")
    assert "会員登録が完了しました。ログインしてください。" in page.content.decode()
    assert "_auth_user_id" not in client.session


# trace: FR-001
def test_signup_screen_keeps_input_except_passwords_on_error(make, client):
    """[FR-001] invalid-input:
    SCR-003 入力エラーは項目ごとに理由を表示し入力値を保持（パスワードは保持しない）、登録済みメールは業務エラー表示
    """
    response = client.post("/signup/", {**VALID, "password": "short", "password_confirmation": "short"})
    content = response.content.decode()
    assert response.status_code == 200
    assert "パスワードは8文字以上64文字以下で入力してください。" in content
    assert VALID["email"] in content and "short" not in content
    make.buyer(email="dup@example.com")
    duplicate = client.post("/signup/", {**VALID, "email": "dup@example.com"})
    assert "このメールアドレスは既に登録されています。" in duplicate.content.decode()


# trace: FR-002, NFR-SC-22
@pytest.mark.parametrize(("role", "landing"), [("buyer", "/"), ("admin", "/backoffice/orders/")])
def test_login_screen_starts_session_and_lands_on_role_top(make, client, role, landing):
    """[FR-002, NFR-SC-22] normal-case:
    SCR-004 ログイン成功で購入者はSCR-001、管理者はSCR-102へ遷移し、監査ログにログイン成功を記録
    """
    user = make.user(role=role)
    assert client.get("/login/").status_code == 200
    response = client.post("/login/", {"email": user.email, "password": user.raw_password})
    assert response.status_code == 302 and response["Location"] == landing
    assert client.session["_auth_user_id"] == str(user.pk)
    assert AuditLog.objects.filter(event_type="login_success", user_id=user.pk).count() == 1


# trace: FR-002
def test_login_screen_errors(make, client):
    """[FR-002] invalid-input:
    SCR-004 未入力は項目別の理由、認証失敗はどちらが誤りか区別しないメッセージを表示し、メールを保持
    """
    blank = client.post("/login/", {"email": "", "password": ""}).content.decode()
    assert "メールアドレスを入力してください。" in blank and "パスワードを入力してください。" in blank
    make.buyer(email="screen@example.com")
    failed = client.post("/login/", {"email": "screen@example.com", "password": "Wrong1234"}).content.decode()
    assert "メールアドレスまたはパスワードが正しくありません。" in failed and "screen@example.com" in failed


# trace: FR-002, NFR-SC-09
def test_login_screen_returns_to_the_screen_that_required_login(make, client):
    """[FR-002, NFR-SC-09] normal-case:
    UI-17 ログインが必要な画面から遷移した場合、ログイン後は元の画面へ戻る（区分が異なる場合は権限なし）
    """
    buyer = make.buyer()
    redirect = client.get("/orders/?page=1")
    assert redirect.status_code == 302 and redirect["Location"] == "/login/"
    response = client.post("/login/", {"email": buyer.email, "password": buyer.raw_password})
    assert response["Location"] == "/orders/?page=1"
    client.post("/logout/")
    admin = make.admin()
    client.get("/cart/")
    forbidden = client.post("/login/", {"email": admin.email, "password": admin.raw_password})
    assert forbidden.status_code == 403


# trace: FR-002
def test_header_login_link_forgets_the_previous_return_screen(make, client):
    """[FR-002] normal-case:
    SCR-004-NT05 ヘッダーのログインから表示した場合は戻り先を持たず、ログイン後は区分のトップ画面
    """
    buyer = make.buyer()
    client.get("/cart/")
    client.get("/login/?from=header")
    response = client.post("/login/", {"email": buyer.email, "password": buyer.raw_password})
    assert response["Location"] == "/"


# trace: FR-003, NFR-SC-22
def test_logout_screen_ends_session(make, screen_as, client):
    """[FR-003, NFR-SC-22] normal-case:
    共通のログアウトでログイン状態を終了し、来訪者としてSCR-001へ戻る。未ログインはSCR-004へ
    """
    buyer = make.buyer()
    logged_in = screen_as(buyer)
    response = logged_in.post("/logout/")
    assert response.status_code == 302 and response["Location"] == "/"
    assert "_auth_user_id" not in logged_in.session
    assert AuditLog.objects.filter(event_type="logout", user_id=buyer.pk).count() == 1
    anonymous = client.post("/logout/")
    assert anonymous["Location"] == "/login/"


# trace: NFR-SC-09
def test_screen_login_ends_after_30_minutes_without_requests(make, screen_as, clock_at):
    """[NFR-SC-09] boundary-value:
    CMN-10 最後の画面要求から無操作29分59秒は継続、30分経過でログイン状態を切断しSCR-004へ（切断の旨を表示）
    """
    buyer = make.buyer()
    client = screen_as(buyer, "2027-04-01T10:00:00+09:00")
    assert client.get("/cart/").status_code == 200
    clock_at("2027-04-01T10:29:59+09:00")
    assert client.get("/cart/").status_code == 200
    clock_at("2027-04-01T10:59:58+09:00")
    assert client.get("/orders/").status_code == 200
    clock_at("2027-04-01T11:29:58+09:00")
    expired = client.get("/cart/")
    assert expired.status_code == 302 and expired["Location"] == "/login/"
    page = client.get("/login/").content.decode()
    assert "30分間操作がなかったためログインが切れています" in page


# trace: NFR-SC-15
def test_no_screen_or_api_creates_administrators(anon_api, client):
    """[NFR-SC-15] security:
    管理者は初期データ一括投入以外で作成できない（会員登録で区分を指定しても購入者、管理API・管理サイトの経路なし）
    """
    anon_api.post("/api/auth/register", {**VALID, "role": "admin"}, format="json")
    client.post("/signup/", {**VALID, "email": "second@example.com", "role": "admin"})
    assert set(User.objects.values_list("role", flat=True)) == {"buyer"}
    assert client.get("/admin/").status_code == 404
    assert anon_api.post("/api/admin/users", {}, format="json").status_code == 404
