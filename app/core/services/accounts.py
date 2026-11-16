# trace: FR-001, FR-002, FR-003, FR-004, FR-060, NFR-SC-01, NFR-SC-08, NFR-SC-16
"""Member registration, authentication and Web API login state.

FR-001 会員登録 / FR-002 ログイン / FR-003 ログアウト / FR-004 ログイン利用者情報照会.
Passwords are stored as salted one-way hashes by Django's password hasher
(NFR-SC-01) and never returned or logged (NFR-SC-06).
"""

import hashlib
import re
import secrets
from datetime import datetime, timedelta

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction

from core import constants, errors
from core.errors import AppError
from core.models import ApiToken, User
from core.services import audit
from core.services.common import trim

_HAS_LETTER = re.compile(r"[A-Za-z]")
_HAS_DIGIT = re.compile(r"[0-9]")


# trace: FR-001, FR-002
def normalize_email(value: object) -> str:
    """D-01-02: trim, then lower-case the whole address."""
    return trim(value).lower()


# trace: FR-001
def validate_email_value(email: str) -> str | None:
    """Return the reason why ``email`` is invalid, or None."""
    if not email:
        return "メールアドレスを入力してください。"
    if len(email) > 254:
        return "メールアドレスは254文字以下で入力してください。"
    if any(char.isspace() for char in email):
        return "メールアドレスに空白を含めることはできません。"
    try:
        validate_email(email)
    except DjangoValidationError:
        return "メールアドレスの形式で入力してください。"
    return None


# trace: FR-001, FR-060, NFR-SC-16
def validate_password_value(password: str, normalized_email: str) -> str | None:
    """NFR-SC-16 password policy. Returns the reason or None."""
    if not password:
        return "パスワードを入力してください。"
    if len(password) < constants.PASSWORD_MIN_LENGTH:
        return f"パスワードは{constants.PASSWORD_MIN_LENGTH}文字以上で入力してください。"
    if len(password) > constants.PASSWORD_MAX_LENGTH:
        return f"パスワードは{constants.PASSWORD_MAX_LENGTH}文字以下で入力してください。"
    if not _HAS_LETTER.search(password):
        return "パスワードには英字を1文字以上含めてください。"
    if not _HAS_DIGIT.search(password):
        return "パスワードには数字を1文字以上含めてください。"
    if password.lower() == normalized_email and normalized_email:
        return "パスワードにメールアドレスと同じ値は使用できません。"
    return None


# trace: FR-001
def validate_name_value(name: str) -> str | None:
    if not name:
        return "氏名を入力してください。"
    if len(name) > 50:
        return "氏名は50文字以下で入力してください。"
    return None


# trace: FR-001, NFR-SC-01
def register_member(
    *,
    email: object,
    password: object,
    password_confirm: object,
    name: object,
    at: datetime,
) -> User:
    """FR-001 会員登録 (always creates a buyer; no automatic login)."""
    normalized_email = normalize_email(email)
    raw_password = password if isinstance(password, str) else ("" if password is None else str(password))
    raw_confirm = (
        password_confirm
        if isinstance(password_confirm, str)
        else ("" if password_confirm is None else str(password_confirm))
    )
    trimmed_name = trim(name)

    details: list[dict[str, str]] = []
    reason = validate_email_value(normalized_email)
    if reason:
        details.append(AppError.field("email", reason))
    reason = validate_password_value(raw_password, normalized_email)
    if reason:
        details.append(AppError.field("password", reason))
    if not raw_confirm:
        details.append(AppError.field("password_confirm", "パスワード（確認）を入力してください。"))
    elif raw_confirm != raw_password:
        details.append(AppError.field("password_confirm", "パスワードと一致しません。"))
    reason = validate_name_value(trimmed_name)
    if reason:
        details.append(AppError.field("name", reason))
    if details:
        raise AppError.validation(details)

    if User.objects.filter(email=normalized_email).exists():
        raise AppError.business(errors.EMAIL_ALREADY_REGISTERED)

    try:
        with transaction.atomic():
            user = User(
                email=normalized_email,
                name=trimmed_name,
                role=constants.UserRole.BUYER,
                created_at=at,
            )
            user.set_password(raw_password)
            user.save()
    except IntegrityError as exc:  # concurrent registration (CMN-19)
        raise AppError.business(errors.EMAIL_ALREADY_REGISTERED) from exc
    return user


# trace: FR-002
def authenticate(*, email: object, password: object, at: datetime) -> User:
    """FR-002 ログイン: verify credentials and write the audit log."""
    normalized_email = normalize_email(email)
    raw_password = password if isinstance(password, str) else ("" if password is None else str(password))

    details: list[dict[str, str]] = []
    if not normalized_email:
        details.append(AppError.field("email", "メールアドレスを入力してください。"))
    if not raw_password:
        details.append(AppError.field("password", "パスワードを入力してください。"))
    if details:
        raise AppError.validation(details)

    user = User.objects.filter(email=normalized_email).first()
    if user is None:
        # Run a hash to keep the response time independent of existence.
        User().set_password(raw_password)
        audit.record_login_failure(None, at)
        raise AppError(errors.INVALID_CREDENTIALS)
    if not user.check_password(raw_password):
        audit.record_login_failure(user, at)
        raise AppError(errors.INVALID_CREDENTIALS)

    audit.record_login_success(user, at)
    return user


# trace: FR-002, NFR-SC-08
def issue_api_token(user: User, at: datetime) -> tuple[str, ApiToken]:
    """Start a Web API login state: 256 bit random value, valid for 24 hours."""
    raw_token = secrets.token_urlsafe(constants.API_TOKEN_ENTROPY_BYTES)
    token = ApiToken.objects.create(
        user=user,
        token_hash=hash_token(raw_token),
        issued_at=at,
        expires_at=at + timedelta(hours=constants.API_TOKEN_VALID_HOURS),
    )
    return raw_token, token


# trace: FR-002, FR-003, NFR-SC-08
def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


# trace: FR-002, NFR-SC-08
def resolve_api_token(raw_token: str, at: datetime) -> ApiToken | None:
    """Return the valid login state for ``raw_token`` or None."""
    if not raw_token:
        return None
    token = (
        ApiToken.objects.select_related("user")
        .filter(token_hash=hash_token(raw_token), revoked_at__isnull=True)
        .first()
    )
    if token is None or at >= token.expires_at:
        return None
    return token


# trace: FR-003, NFR-SC-08
def revoke_api_token(token: ApiToken, at: datetime) -> None:
    """FR-003 ログアウト: end only the login state used by the request (CMN-12)."""
    token.revoked_at = at
    token.save(update_fields=["revoked_at"])
