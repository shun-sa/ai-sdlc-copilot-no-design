# trace: FR-001, FR-002, FR-003, FR-004, FR-060, DR-001, DR-015, NFR-SC-01, NFR-SC-04, NFR-SC-06, NFR-SC-08
# trace: NFR-SC-12, NFR-SC-14, NFR-SC-15, NFR-SC-16, NFR-SC-18, NFR-SC-22
"""Membership and authentication business rules shared by Web API and screens (CMN-34)."""

import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.contrib.auth.hashers import make_password
from django.db import IntegrityError, transaction

from accounts.models import ApiToken, AuditLog, User
from core import clock, codes, request_context
from core.authentication import token_digest
from core.errors import AuthenticationRequired, BusinessError, InvalidCredentials
from core.validation import Errors, strip_text

EMAIL_PATTERN = re.compile(r"[^\s@]+@[^\s@]+")
API_LOGIN_VALIDITY = timedelta(hours=24)


# trace: FR-001, NFR-SC-04
def normalize_email(raw) -> str:
    """Strip surrounding whitespace and lower-case the whole address (CMN-01, FR-001 step 1)."""
    return strip_text(raw).lower()


# trace: FR-001, FR-060, NFR-SC-16
def password_problems(password, normalized_email: str) -> list[str]:
    """Password policy (FR-001, NFR-SC-16). Leading/trailing spaces are kept and counted."""
    problems = []
    if not isinstance(password, str) or password == "":
        return ["パスワードを入力してください。"]
    if len(password) < 8 or len(password) > 64:
        problems.append("パスワードは8文字以上64文字以下で入力してください。")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"[0-9]", password):
        problems.append("パスワードには英字と数字をそれぞれ1文字以上含めてください。")
    if normalized_email and password.lower() == normalized_email:
        problems.append("メールアドレスと同じ文字列はパスワードに使用できません。")
    return problems


# trace: FR-001, FR-060, NFR-SC-04
def email_problems(normalized_email: str) -> list[str]:
    if normalized_email == "":
        return ["メールアドレスを入力してください。"]
    problems = []
    if len(normalized_email) > 254:
        problems.append("メールアドレスは254文字以内で入力してください。")
    if not EMAIL_PATTERN.fullmatch(normalized_email):
        problems.append("メールアドレスの形式で入力してください。")
    return problems


# trace: FR-001, FR-060
def name_problems(name: str) -> list[str]:
    if name == "":
        return ["氏名を入力してください。"]
    if len(name) > 50:
        return ["氏名は50文字以内で入力してください。"]
    return []


# trace: FR-001
def user_payload(user: User, include_registered_at: bool = False) -> dict:
    payload = {"user_id": user.pk, "email": user.email, "name": user.name, "role": user.role}
    if include_registered_at:
        payload["registered_at"] = clock.iso(user.registered_at)
    return payload


# trace: FR-001, DR-001, NFR-SC-01, NFR-SC-15, NFR-SC-16
def register_member(email_raw, password_raw, password_confirmation_raw, name_raw) -> User:
    """FR-001 会員登録. The role is always buyer; any role supplied by the caller is ignored (NFR-SC-15)."""
    email = normalize_email(email_raw)
    name = strip_text(name_raw)
    password = password_raw if isinstance(password_raw, str) else ("" if password_raw is None else str(password_raw))
    confirmation = (
        password_confirmation_raw
        if isinstance(password_confirmation_raw, str)
        else ("" if password_confirmation_raw is None else str(password_confirmation_raw))
    )
    errors = Errors()
    for reason in email_problems(email):
        errors.add("email", reason)
    for reason in password_problems(password, email):
        errors.add("password", reason)
    if confirmation == "":
        errors.add("password_confirmation", "パスワード（確認）を入力してください。")
    elif confirmation != password:
        errors.add("password_confirmation", "パスワード（確認）がパスワードと一致しません。")
    for reason in name_problems(name):
        errors.add("name", reason)
    errors.raise_if_any()  # E-001-01

    if User.objects.filter(email=email).exists():
        raise _email_registered()  # E-001-02
    try:
        with transaction.atomic():
            return User.objects.create_user(
                email=email, password=password, name=name, role=codes.ROLE_BUYER, registered_at=clock.now_seconds()
            )
    except IntegrityError as exc:  # concurrent registration of the same address (CMN-19)
        raise _email_registered() from exc


# trace: FR-001
def _email_registered() -> BusinessError:
    return BusinessError("EMAIL_ALREADY_REGISTERED", "入力したメールアドレスは既に登録されています。")


# trace: FR-002
@dataclass
class LoginResult:
    user: User
    token: str | None
    expires_at: datetime | None


# trace: FR-002, DR-015, NFR-SC-22
def _audit(event_type: str, result: str, user_id: int | None, occurred_at: datetime, detail_text=None) -> None:
    AuditLog.objects.create(
        occurred_at=occurred_at,
        event_type=event_type,
        user_id=user_id,
        result=result,
        detail=detail_text,
        request_id=request_context.request_id(),
    )


# trace: FR-002, NFR-SC-12, NFR-SC-14, NFR-SC-22
def authenticate_member(email_raw, password_raw) -> User:
    """FR-002 steps 1-6: input check, user lookup, password check and failure audit logging."""
    email = normalize_email(email_raw)
    password = password_raw if isinstance(password_raw, str) else ("" if password_raw is None else str(password_raw))
    errors = Errors()
    if email == "":
        errors.add("email", "メールアドレスを入力してください。")
    if password == "":
        errors.add("password", "パスワードを入力してください。")
    errors.raise_if_any()  # E-002-01 (no audit log)

    user = User.objects.filter(email=email).first()
    now = clock.now_seconds()
    if user is None:
        make_password(password)  # keep similar processing time for unknown addresses
        _audit(codes.AUDIT_LOGIN_FAILURE, codes.AUDIT_FAILURE, None, now)
        raise InvalidCredentials()  # E-002-02
    if not user.check_password(password):
        _audit(codes.AUDIT_LOGIN_FAILURE, codes.AUDIT_FAILURE, user.pk, now)
        raise InvalidCredentials()  # E-002-02
    return user


# trace: FR-002, NFR-SC-08, NFR-SC-18, NFR-SC-22
def login_api(email_raw, password_raw) -> LoginResult:
    """FR-002 for Web API: issues a new 256-bit random login state valid for 24 hours (CMN-09, CMN-11)."""
    user = authenticate_member(email_raw, password_raw)
    now = clock.now_seconds()
    raw_token = secrets.token_urlsafe(32)
    expires_at = now + API_LOGIN_VALIDITY
    with transaction.atomic():
        ApiToken.objects.create(key_digest=token_digest(raw_token), user=user, created_at=now, expires_at=expires_at)
        _audit(codes.AUDIT_LOGIN_SUCCESS, codes.AUDIT_SUCCESS, user.pk, now)
    return LoginResult(user=user, token=raw_token, expires_at=expires_at)


# trace: FR-002, NFR-SC-22
def record_screen_login(user: User) -> None:
    """FR-002 step 8 for screens (the session itself is started by django.contrib.auth.login)."""
    _audit(codes.AUDIT_LOGIN_SUCCESS, codes.AUDIT_SUCCESS, user.pk, clock.now_seconds())


# trace: FR-003, NFR-SC-08, NFR-SC-22
def logout_api(token: ApiToken) -> None:
    """FR-003 for Web API: ends only the login state used by the request (CMN-12)."""
    with transaction.atomic():
        deleted, _ = ApiToken.objects.filter(pk=token.pk).delete()
        if deleted == 0:  # already logged out by a concurrent request (E-003-01)
            raise AuthenticationRequired()
        _audit(codes.AUDIT_LOGOUT, codes.AUDIT_SUCCESS, token.user_id, clock.now_seconds())


# trace: FR-003, NFR-SC-22
def record_screen_logout(user: User) -> None:
    _audit(codes.AUDIT_LOGOUT, codes.AUDIT_SUCCESS, user.pk, clock.now_seconds())


# trace: FR-004
def member_profile(user: User) -> dict:
    """FR-004 ログイン利用者情報照会: user id, e-mail address, name and role only."""
    return user_payload(user)

