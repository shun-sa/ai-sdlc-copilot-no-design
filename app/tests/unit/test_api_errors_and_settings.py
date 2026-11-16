# trace: FR-001, FR-002, FR-011, FR-012, FR-020, FR-030, FR-031, FR-040, NFR-SC-01
# trace: NFR-SC-05, NFR-SC-06, NFR-SC-07, NFR-SC-09, NFR-SC-10, NFR-SC-19, NFR-OM-01
"""Web API の例外から応答への変換と、設定の読み込み（秘密情報の扱い）.

変換の期待結果は 機能要件 10.1（ERR-01〜ERR-08）と Project AI Steering 6 の
HTTP Status Mapping、内部詳細を返さないこと（NFR-SC-10）、システムエラーを
LOG-02 に記録すること（LOG-02）による。設定の期待結果は NFR-SC-07（秘密情報は
環境変数で与え、リポジトリに含めない）による。

ここで確かめるのは設定モジュールが組み立てる値（導出規則）であり、稼働中の
本番設定ではない。NFR-SC-02（本番は HTTPS のみ）と NFR-SC-25（本番以外の環境で
本番データを使わない）は、要件が確認方法を運用時の測定・構成設定レビューと
定めているため、ここでは確認しない（SEC-OBS-015）。
"""

import importlib.util
import logging
from pathlib import Path
from types import SimpleNamespace

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework.exceptions import (
    APIException,
    MethodNotAllowed,
    NotAuthenticated,
    ParseError,
    Throttled,
)

from api.exception_handler import _user_id, api_exception_handler
from core import errors
from core.errors import AppError

SETTINGS_PATH = Path(__file__).resolve().parents[2] / "config" / "settings.py"


# trace: FR-001
def handled(exception, request=None):
    """例外ハンドラーの応答（状態・本文）."""
    response = api_exception_handler(exception, {"request": request})
    return response.status_code, response.data["error"]


# trace: NFR-SC-07
def load_settings(monkeypatch, **environment):
    """設定モジュールを環境変数を与えて独立に読み込む（現在の設定は変更しない）."""
    for name in (
        "DJANGO_SECRET_KEY",
        "DJANGO_DEBUG",
        "DJANGO_ALLOW_EPHEMERAL_SECRET_KEY",
        "DJANGO_SECURE_COOKIES",
        "DJANGO_ALLOWED_HOSTS",
    ):
        monkeypatch.delenv(name, raising=False)
    for name, value in environment.items():
        monkeypatch.setenv(name, value)

    spec = importlib.util.spec_from_file_location("config_settings_probe", SETTINGS_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# trace: FR-001
def test_a_business_error_keeps_its_code_and_status():
    """ERR-02: 業務エラーはそのまま種類と状態で返す."""
    status, error = handled(AppError.business(errors.OUT_OF_STOCK, context={"a": 1}))
    assert status == 409
    assert error["code"] == errors.OUT_OF_STOCK
    assert error["context"] == {"a": 1}


# trace: FR-012
def test_a_missing_target_becomes_the_not_found_error():
    """ERR-06: 対象なしは404で、存在の有無を区別しない文言で返す."""
    status, error = handled(Http404("missing"))
    assert status == 404
    assert error["code"] == errors.NOT_FOUND
    assert "missing" not in error["message"]


# trace: FR-040
def test_a_permission_denial_becomes_the_permission_error():
    """ERR-03: 権限エラーは403で返す."""
    status, error = handled(DjangoPermissionDenied())
    assert status == 403
    assert error["code"] == errors.PERMISSION_DENIED


# trace: FR-002
def test_a_missing_login_state_becomes_the_authentication_error():
    """ERR-04: 認証エラーは401で返す."""
    status, error = handled(NotAuthenticated())
    assert status == 401
    assert error["code"] == errors.AUTHENTICATION_REQUIRED


# trace: FR-030
def test_an_unreadable_request_body_becomes_an_input_error():
    """ERR-01: 要求本文を解釈できない場合は入力エラー（項目を示す）."""
    status, error = handled(ParseError())
    assert status == 400
    assert error["code"] == errors.VALIDATION_ERROR
    assert [item["field"] for item in error["details"]] == ["body"]


# trace: FR-020
def test_an_operation_that_is_not_allowed_is_reported_in_the_same_body():
    """Steering 6 Error Response: 許可されない操作も同じ本文形式で返す."""
    status, error = handled(MethodNotAllowed("DELETE"))
    assert status == 405
    assert error["code"] == errors.VALIDATION_ERROR


# trace: FR-011
def test_other_framework_errors_keep_their_status_in_the_same_body():
    """Steering 6: 他の要求起因のエラーも error 本文で返す."""
    status, error = handled(Throttled(wait=1))
    assert status == 429
    assert error["code"] == errors.VALIDATION_ERROR


# trace: FR-011, NFR-SC-10
def test_a_framework_error_keeps_the_fixed_body_and_its_status(db, capture_logs):
    """Steering 6 Error Response / NFR-SC-10: 要求起因の例外も固定の本文形式で返す.

    応答状態は枠組みが決めた値をそのまま用い、本文は code / message / details /
    context の4項目に限る。内部の詳細（例外の型名・発生箇所）は含めない。
    """

    class ServiceUnavailable(APIException):
        status_code = 503
        default_detail = "一時的に利用できません。"

    records = capture_logs("minicommerce.api", logging.ERROR)
    response = api_exception_handler(ServiceUnavailable(), {"request": None})

    assert response.status_code == 503
    assert set(response.data) == {"error"}
    error = response.data["error"]
    assert set(error) == {"code", "message", "details", "context"}
    assert error["code"] == errors.VALIDATION_ERROR
    assert "ServiceUnavailable" not in error["message"]
    assert "Traceback" not in error["message"]
    assert records == []  # 要求起因のため LOG-02（システムエラー）には記録しない


# trace: FR-031, NFR-SC-10
def test_an_unexpected_exception_becomes_a_system_error_without_internals(db, capture_logs):
    """ERR-08 / NFR-SC-10 / LOG-02: 内部の詳細を返さず、エラーログに記録する."""
    records = capture_logs("minicommerce.api", logging.ERROR)
    status, error = handled(RuntimeError("database connection lost at 10.0.0.1"))

    assert status == 500
    assert error["code"] == errors.INTERNAL_SERVER_ERROR
    assert "10.0.0.1" not in error["message"]
    assert "RuntimeError" not in error["message"]
    record = records[-1]
    assert record.log == "LOG-02"
    assert record.error_code == errors.INTERNAL_SERVER_ERROR
    assert record.error_type == "builtins.RuntimeError"


# trace: FR-002, NFR-SC-06
def test_the_error_log_records_the_user_identifier_only():
    """LOG-02 / NFR-SC-06: 利用者は識別子だけを記録する（メールアドレスは記録しない）."""
    signed_in = SimpleNamespace(is_authenticated=True, pk=7)
    anonymous = SimpleNamespace(is_authenticated=False, pk=None)
    assert _user_id({"request": SimpleNamespace(user=signed_in)}) == 7
    assert _user_id({"request": SimpleNamespace(user=anonymous)}) is None
    assert _user_id({"request": SimpleNamespace()}) is None
    assert _user_id(None) is None


# trace: NFR-SC-07
def test_the_secret_key_must_be_supplied_by_the_environment(monkeypatch):
    """NFR-SC-07: 秘密情報は環境変数で与える（既定値では起動しない）."""
    module = load_settings(monkeypatch, DJANGO_SECRET_KEY="verification-only-key")
    assert module.SECRET_KEY == "verification-only-key"

    with pytest.raises(ImproperlyConfigured):
        load_settings(monkeypatch)


# trace: NFR-SC-07
def test_the_verification_environment_may_use_a_generated_key(monkeypatch):
    """NFR-SC-07: 秘密鍵は環境変数で与え、検証環境に限り一時的な値で起動できる.

    本番以外の環境でのデータの扱い（NFR-SC-25）は構成設定レビューで確認する
    ものであり、ここでは確かめない。
    """
    debug_module = load_settings(monkeypatch, DJANGO_DEBUG="true")
    assert debug_module.DEBUG is True
    assert debug_module.SECRET_KEY

    ephemeral = load_settings(monkeypatch, DJANGO_ALLOW_EPHEMERAL_SECRET_KEY="true")
    assert ephemeral.DEBUG is False
    assert ephemeral.SECRET_KEY
    assert ephemeral.SECRET_KEY != debug_module.SECRET_KEY


# trace: NFR-SC-09, NFR-SC-19
def test_cookies_are_marked_secure_when_the_site_is_served_over_https(monkeypatch):
    """NFR-SC-19 / NFR-SC-09: ログイン状態の情報を暗号化通信限定にする設定を導く.

    通信そのものが本番で HTTPS のみであること（NFR-SC-02）は運用時の測定・
    構成設定レビューで確認するものであり、ここでは確かめない。
    """
    secure = load_settings(
        monkeypatch, DJANGO_SECRET_KEY="verification-only-key", DJANGO_SECURE_COOKIES="true"
    )
    assert secure.SESSION_COOKIE_SECURE is True
    assert secure.CSRF_COOKIE_SECURE is True
    assert secure.SESSION_COOKIE_HTTPONLY is True
    assert secure.SESSION_COOKIE_AGE == 30 * 60

    verification = load_settings(monkeypatch, DJANGO_SECRET_KEY="verification-only-key")
    assert verification.SESSION_COOKIE_SECURE is False  # ENV-01 は HTTP


# trace: NFR-SC-07
def test_allowed_hosts_are_read_from_the_environment(monkeypatch):
    """NFR-SC-07: 環境ごとの値を環境変数で与える."""
    module = load_settings(
        monkeypatch,
        DJANGO_SECRET_KEY="verification-only-key",
        DJANGO_ALLOWED_HOSTS=" example.test , 127.0.0.1 ,, ",
    )
    assert module.ALLOWED_HOSTS == ["example.test", "127.0.0.1"]

    default_module = load_settings(monkeypatch, DJANGO_SECRET_KEY="verification-only-key")
    assert default_module.ALLOWED_HOSTS == ["localhost", "127.0.0.1"]


# trace: FR-001, NFR-SC-01
def test_passwords_are_stored_with_a_one_way_hasher(monkeypatch):
    """NFR-SC-01: パスワードはソルト付き一方向ハッシュで保存する設定とする."""
    module = load_settings(monkeypatch, DJANGO_SECRET_KEY="verification-only-key")
    assert module.PASSWORD_HASHERS[0].endswith("PBKDF2PasswordHasher")
    assert module.AUTH_USER_MODEL == "core.User"
    assert module.TIME_ZONE == "Asia/Tokyo"  # NFR-EN-04 / CMN-29
    assert module.USE_TZ is True


# trace: FR-011, NFR-SC-05
def test_the_csrf_control_is_part_of_the_request_pipeline(monkeypatch):
    """NFR-SC-05: 画面からの更新要求の検査を要求処理の経路に含める.

    対象は設定ファイルが組み立てる値（モジュールの導出結果）であり、本番環境で
    実際に動作している設定の確認は構成・設定レビューと運用時の測定による
    （NFR-SC-02、NFR-SC-25 の確認方法）。
    """
    module = load_settings(monkeypatch, DJANGO_SECRET_KEY="verification-only-key")
    assert "django.middleware.csrf.CsrfViewMiddleware" in module.MIDDLEWARE
    assert "core.middleware.RequestLogMiddleware" in module.MIDDLEWARE
    assert module.CSRF_COOKIE_SAMESITE == "Lax"
