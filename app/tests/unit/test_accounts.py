# trace: FR-001, FR-002, FR-003, FR-004, NFR-SC-01, NFR-SC-06, NFR-SC-08, NFR-SC-16
"""FR-001 会員登録 / FR-002 ログイン / FR-003 ログアウト / FR-004 利用者情報照会.

Expected results come from 機能要件 6.1〜6.4, CMN-01/CMN-05〜CMN-12,
NFR-SC-01 (保存方式), NFR-SC-08 (ログイン状態), NFR-SC-16 (パスワード方針) and
the acceptance criteria AC-UC-001-*, AC-UC-002-*.
"""

from datetime import timedelta

import pytest
from conftest import TEST_PASSWORD

from core import constants, errors
from core.errors import AppError
from core.models import ApiToken, AuditLog, User
from core.services import accounts, audit


# trace: FR-001
def register(factory, **overrides):
    """会員登録の入力（6.1.3）に既定値を与えるヘルパー."""
    data = {
        "email": "buyer.new@example.test",
        "password": TEST_PASSWORD,
        "password_confirm": TEST_PASSWORD,
        "name": "検証 太郎",
        "at": factory.at,
    }
    data.update(overrides)
    return accounts.register_member(**data)


# trace: FR-001
def reasons_of(error):
    """入力エラーの項目名の集合（ERR-01 は全項目を通知する）."""
    return set(error.field_reasons())


# trace: FR-001
def test_registration_creates_a_buyer_with_the_normalized_values(factory):
    """FR-001 6.1.6 / CMN-08 / AC-UC-001-001: 購入者として1件登録される."""
    user = register(factory, email="  Buyer.New@Example.TEST  ", name="  検証 太郎  ")
    stored = User.objects.get(id=user.id)
    assert stored.email == "buyer.new@example.test"  # CMN-01 正規化
    assert stored.name == "検証 太郎"  # CMN-15 前後空白の除去
    assert stored.role == constants.UserRole.BUYER
    assert stored.created_at == factory.at
    assert ApiToken.objects.count() == 0  # 自動ログインは行わない


# trace: FR-001, NFR-SC-01
def test_password_is_stored_as_an_irreversible_hash(factory):
    """CMN-06 / NFR-SC-01: 平文・復号可能な形式で保持せず、利用者ごとに異なる."""
    first = register(factory, email="buyer.a@example.test")
    second = register(factory, email="buyer.b@example.test")
    assert TEST_PASSWORD not in first.password
    assert first.password != second.password
    assert first.check_password(TEST_PASSWORD) is True


# trace: FR-001
def test_duplicate_email_after_normalization_is_a_business_error(factory):
    """FR-001 E-001-02 / AC-UC-001-004: 正規化後に同一のメールアドレスは登録済み."""
    register(factory, email="buyer.dup@example.test")
    with pytest.raises(AppError) as raised:
        register(factory, email="  BUYER.DUP@example.test ")
    assert raised.value.code == errors.EMAIL_ALREADY_REGISTERED
    assert User.objects.filter(email="buyer.dup@example.test").count() == 1


# trace: FR-001, NFR-SC-16
@pytest.mark.parametrize(
    ("password", "valid", "rule"),
    [
        ("abc123g", False, "8文字以上"),  # 7文字（下限未満。他の条件は満たす）
        ("abc1234g", True, ""),  # 8文字ちょうど
        ("a1" + "b" * 62, True, ""),  # 64文字ちょうど
        ("a1" + "b" * 63, False, "64文字以下"),  # 65文字
        ("abcdefgh", False, "数字"),  # 英字のみ
        ("12345678", False, "英字"),  # 数字のみ
    ],
)
def test_password_policy_boundaries(factory, password, valid, rule):
    """NFR-SC-16 / AC-UC-001-005〜007: 8〜64文字、英字と数字を各1文字以上.

    各ケースは1つの条件だけを満たさない値とし、その条件の理由が返ることまで確認する
    （別の条件が先に成立して通ってしまう状態を検出するため）。
    """
    if valid:
        user = register(factory, password=password, password_confirm=password)
        assert user.check_password(password)
    else:
        with pytest.raises(AppError) as raised:
            register(factory, password=password, password_confirm=password)
        assert raised.value.code == errors.VALIDATION_ERROR
        assert rule in raised.value.field_reasons()["password"][0]


# trace: FR-001, NFR-SC-16
@pytest.mark.parametrize(
    "password",
    [
        # 判定に到達させるため、他の条件（8文字以上64文字以下、英字と数字を各1文字
        # 以上）はすべて満たす値を使う。正規化後のメールアドレスと一致する場合と、
        # 英大文字に変換した場合（英小文字化した値が一致する場合）を確認する。
        "buyer1.new@example.test",
        "BUYER1.NEW@EXAMPLE.TEST",
    ],
)
def test_password_equal_to_the_email_is_rejected(factory, password):
    """NFR-SC-16 / AC-UC-001-008: 英小文字化した値がメールアドレスと一致する場合は不可."""
    with pytest.raises(AppError) as raised:
        register(
            factory,
            email="buyer1.new@example.test",
            password=password,
            password_confirm=password,
        )
    assert raised.value.code == errors.VALIDATION_ERROR
    assert raised.value.field_reasons()["password"] == [
        "パスワードにメールアドレスと同じ値は使用できません。"
    ]
    assert User.objects.filter(email="buyer1.new@example.test").count() == 0


# trace: FR-001, NFR-SC-16
def test_a_password_that_merely_resembles_the_email_is_accepted(factory):
    """NFR-SC-16: 禁止するのは「一致する場合」であり、似た値まで拒否しない（対照）."""
    user = register(
        factory,
        email="buyer1.new@example.test",
        password="buyer1.new@example.tes",  # 1文字異なる
        password_confirm="buyer1.new@example.tes",
    )
    assert user.check_password("buyer1.new@example.tes") is True


# trace: FR-001, NFR-SC-16
def test_the_password_policy_reasons_are_reported_one_rule_at_a_time(factory):
    """NFR-SC-16: 各条件がそれぞれ単独で判定されること（他の条件に隠れないこと）.

    条件は「8文字以上64文字以下」「英字と数字を各1文字以上」「英小文字化した値が
    正規化後のメールアドレスと一致しない」。それぞれ1つだけを満たさない値で、
    その条件の理由が返ることを確認する。
    """
    email = "policy1.check@example.test"
    cases = {
        "abc123g": "パスワードは8文字以上で入力してください。",
        "a1" + "b" * 63: "パスワードは64文字以下で入力してください。",
        "12345678": "パスワードには英字を1文字以上含めてください。",
        "abcdefgh": "パスワードには数字を1文字以上含めてください。",
        email: "パスワードにメールアドレスと同じ値は使用できません。",
    }
    for password, reason in cases.items():
        assert accounts.validate_password_value(password, email) == reason
    assert accounts.validate_password_value("", email) == "パスワードを入力してください。"
    assert accounts.validate_password_value(TEST_PASSWORD, email) is None


# trace: FR-001
def test_password_confirmation_must_match(factory):
    """FR-001 6.1.3 / AC-UC-001-009: パスワード（確認）の不一致は入力エラー."""
    with pytest.raises(AppError) as raised:
        register(factory, password_confirm=TEST_PASSWORD + "9")
    assert "password_confirm" in reasons_of(raised.value)


# trace: FR-001
def test_password_whitespace_is_not_trimmed(factory):
    """AC-UC-001-019 / CMN-15: パスワードの前後空白は除去しない."""
    password = "  Verify2027  "
    user = register(factory, password=password, password_confirm=password)
    assert user.check_password(password) is True
    assert user.check_password(password.strip()) is False


# trace: FR-001
@pytest.mark.parametrize(
    ("name", "valid"),
    [("", False), ("あ", True), ("あ" * 50, True), ("あ" * 51, False)],
)
def test_name_length_boundaries(factory, name, valid):
    """FR-001 6.1.3 / AC-UC-001-010: 氏名は1文字以上50文字以下."""
    if valid:
        assert register(factory, name=name).name == name
    else:
        with pytest.raises(AppError) as raised:
            register(factory, name=name)
        assert "name" in reasons_of(raised.value)


# trace: FR-001
@pytest.mark.parametrize(
    ("email", "valid", "rule"),
    [
        ("a" * 241 + "@example.test", True, ""),  # 254文字ちょうど
        ("a" * 242 + "@example.test", False, "254文字以下"),  # 255文字
        ("not-an-email", False, "形式"),
        ("", False, "入力してください"),
        ("buyer @example.test", False, "空白"),
    ],
)
def test_email_format_and_length_boundaries(factory, email, valid, rule):
    """FR-001 6.1.3 / AC-UC-001-012: 254文字以下でメールアドレスの形式.

    不正値は1つの条件だけを満たさない値とし、その条件の理由が返ることを確認する。
    """
    if valid:
        assert register(factory, email=email).email == email
    else:
        with pytest.raises(AppError) as raised:
            register(factory, email=email)
        assert rule in raised.value.field_reasons()["email"][0]


# trace: FR-001
def test_all_invalid_fields_are_reported_together(factory):
    """CMN-16 / AC-UC-001-011: 入力エラーは全項目分をまとめて1回で通知する."""
    with pytest.raises(AppError) as raised:
        register(factory, email="bad", password="short", password_confirm="", name="")
    assert reasons_of(raised.value) == {"email", "password", "password_confirm", "name"}


# trace: FR-001
def test_input_is_judged_before_the_duplicate_check(factory):
    """CMN-14 / AC-UC-001-013: ③入力 は ④対象の存在（登録済み）より先に判定する."""
    register(factory, email="buyer.dup2@example.test")
    with pytest.raises(AppError) as raised:
        register(factory, email="buyer.dup2@example.test", password="x", password_confirm="x")
    assert raised.value.code == errors.VALIDATION_ERROR


# trace: FR-002
def test_login_succeeds_and_writes_the_audit_log(factory):
    """FR-002 / CMN-24 / AC-UC-002-001: ログイン成功を監査ログへ記録する."""
    user = factory.buyer(email="buyer.login@example.test")
    authenticated = accounts.authenticate(
        email="  BUYER.LOGIN@example.test ", password=TEST_PASSWORD, at=factory.at
    )
    assert authenticated.id == user.id
    log = AuditLog.objects.get()
    assert log.event_type == constants.AuditEventType.LOGIN_SUCCESS
    assert log.result == constants.AuditResult.SUCCESS
    assert log.user_id == user.id
    assert log.occurred_at == factory.at


# trace: FR-002
def test_password_is_case_sensitive(factory):
    """AC-UC-002-004: メールアドレスは正規化し、パスワードは大文字小文字を区別する."""
    factory.buyer(email="buyer.case@example.test")
    with pytest.raises(AppError) as raised:
        accounts.authenticate(
            email="buyer.case@example.test", password=TEST_PASSWORD.upper(), at=factory.at
        )
    assert raised.value.code == errors.INVALID_CREDENTIALS


# trace: FR-002
def test_unknown_email_and_wrong_password_are_not_distinguished(factory):
    """CMN-05 / ERR-05 / AC-UC-002-005: どちらが誤りかを区別しない."""
    factory.buyer(email="buyer.known@example.test")
    with pytest.raises(AppError) as unknown:
        accounts.authenticate(
            email="nobody@example.test", password=TEST_PASSWORD, at=factory.at
        )
    with pytest.raises(AppError) as wrong:
        accounts.authenticate(
            email="buyer.known@example.test", password="Wrong2027pass", at=factory.at
        )
    assert unknown.value.code == wrong.value.code == errors.INVALID_CREDENTIALS
    assert unknown.value.message == wrong.value.message


# trace: FR-002
def test_login_failure_is_recorded_in_the_audit_log(factory):
    """CMN-24 / ERR-05 / AC-UC-002-007: ログイン失敗を監査ログに記録する."""
    user = factory.buyer(email="buyer.fail@example.test")
    with pytest.raises(AppError):
        accounts.authenticate(
            email="buyer.fail@example.test", password="Wrong2027pass", at=factory.at
        )
    log = AuditLog.objects.get()
    assert log.event_type == constants.AuditEventType.LOGIN_FAILURE
    assert log.result == constants.AuditResult.FAILURE
    assert log.user_id == user.id


# trace: FR-002
def test_login_failure_of_an_unknown_email_records_no_user(factory, db):
    """CMN-24: メールアドレスに一致する利用者がいない場合は対象の利用者を値なしとする."""
    with pytest.raises(AppError):
        accounts.authenticate(
            email="nobody@example.test", password=TEST_PASSWORD, at=factory.at
        )
    log = AuditLog.objects.get()
    assert log.event_type == constants.AuditEventType.LOGIN_FAILURE
    assert log.user_id is None


# trace: FR-002, FR-003, NFR-SC-06
def test_audit_log_never_stores_credentials_or_personal_data(factory):
    """CMN-25 / NFR-SC-06 / AC-UC-002-008: 監査ログに認証情報・個人情報を残さない.

    監査ログは項目の値を持たない形で記録する（CMN-25）。detail だけを見ると、
    値が空の事象では何も確かめられないため、保存された全項目の値（利用者への
    参照の文字列表現を含む）を対象に判定する。判定対象が空でないことを先に
    確認する。
    """
    wrong_password = "Wrongpass2027"
    user = factory.buyer(email="buyer.audit@example.test", name="検証 花子")
    accounts.authenticate(email=user.email, password=TEST_PASSWORD, at=factory.at)
    with pytest.raises(AppError):
        accounts.authenticate(email=user.email, password=wrong_password, at=factory.at)
    audit.record_logout(user, factory.at)

    logs = list(AuditLog.objects.all())
    # 判定対象が実在すること（CMN-24: ログイン成功・失敗・ログアウトを記録する）
    assert {log.event_type for log in logs} == {
        constants.AuditEventType.LOGIN_SUCCESS,
        constants.AuditEventType.LOGIN_FAILURE,
        constants.AuditEventType.LOGOUT,
    }
    stored = " ".join(
        str(getattr(log, column.name)) for log in logs for column in log._meta.fields
    )
    assert stored.strip()  # 空文字列に対する判定になっていないこと

    for secret in (user.email, user.name, TEST_PASSWORD, wrong_password, "検証"):
        assert secret not in stored


# trace: FR-002
@pytest.mark.parametrize(
    ("email", "password", "expected_fields"),
    [
        ("", TEST_PASSWORD, {"email"}),
        ("buyer@example.test", "", {"password"}),
        ("", "", {"email", "password"}),
    ],
)
def test_missing_credentials_are_input_errors(factory, email, password, expected_fields):
    """FR-002 / AC-UC-002-006: 未入力は入力エラー（ERR-01）."""
    with pytest.raises(AppError) as raised:
        accounts.authenticate(email=email, password=password, at=factory.at)
    assert raised.value.code == errors.VALIDATION_ERROR
    assert reasons_of(raised.value) == expected_fields


# trace: FR-002, NFR-SC-08
def test_api_token_is_valid_for_twenty_four_hours(factory):
    """CMN-09 / NFR-SC-08: ログイン状態の有効期間はログイン時刻から24時間."""
    user = factory.buyer()
    raw_token, token = accounts.issue_api_token(user, factory.at)
    assert token.expires_at == factory.at + timedelta(hours=24)
    assert accounts.resolve_api_token(raw_token, factory.at).id == token.id


# trace: FR-002, NFR-SC-08
def test_api_token_expires_exactly_at_the_expiry_moment(factory):
    """AC-UC-002-011 / CMN-29: 有効期限日時ちょうど以降は認証エラーとする."""
    user = factory.buyer()
    raw_token, token = accounts.issue_api_token(user, factory.at)
    one_second_before = token.expires_at - timedelta(seconds=1)
    assert accounts.resolve_api_token(raw_token, one_second_before) is not None
    assert accounts.resolve_api_token(raw_token, token.expires_at) is None


# trace: FR-002, NFR-SC-08
def test_only_the_hash_of_the_token_is_stored(factory):
    """NFR-SC-08: ログイン状態を示す値そのものは保存しない."""
    user = factory.buyer()
    raw_token, token = accounts.issue_api_token(user, factory.at)
    assert token.token_hash != raw_token
    assert token.token_hash == accounts.hash_token(raw_token)
    assert len(raw_token) >= 32  # 128ビット以上相当の乱数


# trace: FR-002, NFR-SC-08
def test_multiple_logins_keep_every_login_state_valid(factory):
    """CMN-11 / AC-UC-002-010 / AC-UC-002-020: 多重ログインを認め、値は重複しない."""
    user = factory.buyer()
    first_raw, _ = accounts.issue_api_token(user, factory.at)
    second_raw, _ = accounts.issue_api_token(user, factory.at)
    assert first_raw != second_raw
    assert accounts.resolve_api_token(first_raw, factory.at) is not None
    assert accounts.resolve_api_token(second_raw, factory.at) is not None


# trace: FR-003, NFR-SC-08
def test_logout_revokes_only_the_login_state_of_the_request(factory):
    """CMN-12 / AC-UC-002-009: ログアウトは要求したログイン状態だけを解除する."""
    user = factory.buyer()
    first_raw, first = accounts.issue_api_token(user, factory.at)
    second_raw, _ = accounts.issue_api_token(user, factory.at)
    accounts.revoke_api_token(first, factory.at)
    assert accounts.resolve_api_token(first_raw, factory.at) is None
    assert accounts.resolve_api_token(second_raw, factory.at) is not None


# trace: FR-002, NFR-SC-08
def test_unknown_token_value_is_not_accepted(factory):
    """AC-UC-002-012: 発行されていない値での要求は認証エラーとする."""
    assert accounts.resolve_api_token("not-an-issued-token", factory.at) is None
    assert accounts.resolve_api_token("", factory.at) is None


# trace: FR-001
def test_email_normalization_helper_trims_and_lowercases():
    """CMN-01 / D-01-02: 前後の空白を除去し、全体を英小文字にする."""
    assert accounts.normalize_email("  Buyer@Example.TEST ") == "buyer@example.test"
    assert accounts.normalize_email(None) == ""


# trace: FR-001
def test_validation_helpers_report_the_reason_or_none():
    """FR-001 6.1.3 の各条件を単体で判定できる（他機能からも同じ条件を使う）."""
    assert accounts.validate_email_value("buyer@example.test") is None
    assert accounts.validate_email_value("") is not None
    assert accounts.validate_name_value("検証") is None
    assert accounts.validate_name_value("") is not None
    assert accounts.validate_password_value(TEST_PASSWORD, "buyer@example.test") is None
    assert accounts.validate_password_value("", "buyer@example.test") is not None
