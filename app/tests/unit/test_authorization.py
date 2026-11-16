# trace: FR-020, FR-030, FR-040, NFR-SC-03
"""Authentication and authorization judgement (CMN-02, CMN-03, BR-16).

ERR-04 認証エラー is decided before ERR-03 権限エラー (CMN-14 ①認証 → ②権限),
and the judgement is made by the service layer so that screens and Web API
cannot differ (FCN-09, NFR-SC-03).
"""

from types import SimpleNamespace

import pytest

from core import constants, errors
from core.errors import AppError
from core.services.authorization import ensure_admin, ensure_buyer


# trace: FR-020
def account(role, authenticated=True):
    """A stand-in for 利用者 (D-01); no database row is needed to judge."""
    return SimpleNamespace(role=role, is_authenticated=authenticated)


# trace: FR-020, FR-030
def test_ensure_buyer_returns_the_signed_in_buyer():
    """CMN-03: 購入者はカート・注文の機能を利用できる."""
    user = account(constants.UserRole.BUYER)
    assert ensure_buyer(user) is user


# trace: FR-020, FR-030
@pytest.mark.parametrize("user", [None, account(constants.UserRole.BUYER, authenticated=False)])
def test_ensure_buyer_requires_authentication(user):
    """CMN-02 / ERR-04: 未ログインの要求は処理せず認証エラーとする."""
    with pytest.raises(AppError) as raised:
        ensure_buyer(user)
    assert raised.value.code == errors.AUTHENTICATION_REQUIRED
    assert raised.value.http_status == 401


# trace: FR-020, FR-030
def test_ensure_buyer_rejects_an_administrator_with_a_permission_error():
    """CMN-03 / AC-UC-004-022: 管理者の購入者向け機能は権限エラー."""
    with pytest.raises(AppError) as raised:
        ensure_buyer(account(constants.UserRole.ADMIN))
    assert raised.value.code == errors.PERMISSION_DENIED
    assert raised.value.http_status == 403


# trace: FR-040
def test_ensure_admin_returns_the_signed_in_administrator():
    """CMN-03: 管理者は管理者向け機能を利用できる."""
    user = account(constants.UserRole.ADMIN)
    assert ensure_admin(user) is user


# trace: FR-040
@pytest.mark.parametrize("user", [None, account(constants.UserRole.ADMIN, authenticated=False)])
def test_ensure_admin_requires_authentication(user):
    """CMN-02 / AC-UC-010-011: 未ログインの管理者向け機能は認証エラー."""
    with pytest.raises(AppError) as raised:
        ensure_admin(user)
    assert raised.value.code == errors.AUTHENTICATION_REQUIRED


# trace: FR-040
def test_ensure_admin_rejects_a_buyer_with_a_permission_error():
    """CMN-03 / AC-UC-010-010: 購入者の管理者向け機能は権限エラー."""
    with pytest.raises(AppError) as raised:
        ensure_admin(account(constants.UserRole.BUYER))
    assert raised.value.code == errors.PERMISSION_DENIED


# trace: FR-020, NFR-SC-03
def test_authentication_is_judged_before_authorization():
    """CMN-14: ①認証 → ②権限 の順に判定し、先に該当したエラーだけを通知する."""
    with pytest.raises(AppError) as raised:
        ensure_admin(account(constants.UserRole.BUYER, authenticated=False))
    assert raised.value.code == errors.AUTHENTICATION_REQUIRED
