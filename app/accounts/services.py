# trace: FR-001, FR-002, FR-003, FR-004, DR-001, DR-015, NFR-SC-08
# trace: NFR-SC-12, NFR-SC-15, NFR-SC-18, NFR-SC-22
"""Member registration, login, logout and current-user lookup (FR-001〜
FR-004).

The Web API and the screens call the same functions so the rules, order
of checks and messages are identical (CMN-34). Audit log entries never
contain the entered e-mail address, password, token or any personal data
(CMN-25).
"""
from __future__ import annotations

import hashlib
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.db import IntegrityError, transaction

from accounts.models import ApiToken, AuditEvent, AuditLog, AuditResult, Role, User
from accounts.validators import email_error, name_error, normalize_email, password_error
from core import clock
from core.errors import AuthenticationRequired, BusinessError, FieldErrors, InvalidCredentials
from core.logging import APP_LOGGER, log_event
from core.text import strip_ws

EMAIL_ALREADY_REGISTERED = "EMAIL_ALREADY_REGISTERED"


# trace: FR-001, FR-004
def user_dict(user: User, include_registered_at: bool = False) -> dict:
    data = {"user_id": user.pk, "email": user.email, "name": user.name, "role": user.role}
    if include_registered_at:
        data["registered_at"] = clock.iso(user.registered_at)
    return data


# trace: FR-002, FR-003, DR-015, NFR-SC-22
def record_audit(event_type: str, user_id: int | None, result: str, detail: str | None = None,
                 occurred_at=None) -> AuditLog:
    """One audit entry (DR-015). occurred_at defaults to the current
    time; FR-060 passes its load time.
    """
    return AuditLog.objects.create(
        occurred_at=occurred_at or clock.now(),
        event_type=event_type,
        user_id=user_id,
        result=result,
        detail=detail,
    )


# trace: FR-001, NFR-SC-15
def register_member(data: dict) -> User:
    """FR-001: creates a buyer. Does not start a login state."""
    errors = FieldErrors()
    raw_email = data.get("email")
    raw_password = data.get("password")
    raw_confirmation = data.get("password_confirmation")
    raw_name = data.get("name")

    email = normalize_email(raw_email) if isinstance(raw_email, str) else ""
    password = raw_password if isinstance(raw_password, str) else ""
    confirmation = raw_confirmation if isinstance(raw_confirmation, str) else ""
    name = strip_ws(raw_name) if isinstance(raw_name, str) else ""

    reason = email_error(email)
    if reason:
        errors.add("email", reason)
    reason = password_error(password, email)
    if reason:
        errors.add("password", reason)
    if confirmation == "":
        errors.add("password_confirmation", "パスワード（確認）を入力してください。")
    elif confirmation != password:
        errors.add("password_confirmation", "パスワード（確認）がパスワードと一致しません。")
    reason = name_error(name)
    if reason:
        errors.add("name", reason)
    errors.raise_if_any()

    duplicate = BusinessError(
        "このメールアドレスは既に登録されています。", code=EMAIL_ALREADY_REGISTERED
    )
    if User.objects.filter(email=email).exists():
        raise duplicate
    try:
        with transaction.atomic():
            user = User.objects.create_user(
                email, password, name, Role.BUYER, registered_at=clock.now()
            )
    except IntegrityError:
        # Concurrent registration of the same address: only one wins
        # (CMN-19).
        raise duplicate from None
    log_event(APP_LOGGER, "member_registration", result="success", user_id=user.pk)
    return user


# trace: FR-002, NFR-SC-12, NFR-SC-22
def verify_credentials(raw_email, raw_password) -> User:
    """FR-002 steps 1-6. A failed attempt is written to the audit log
    before the error is raised.
    """
    errors = FieldErrors()
    email = normalize_email(raw_email) if isinstance(raw_email, str) else ""
    password = raw_password if isinstance(raw_password, str) else ""
    if email == "":
        errors.add("email", "メールアドレスを入力してください。")
    if password == "":
        errors.add("password", "パスワードを入力してください。")
    errors.raise_if_any()

    user = User.objects.filter(email=email).first()
    if user is None:
        make_password(password)  # keep the response time similar to a wrong password
        record_audit(AuditEvent.LOGIN_FAILURE, None, AuditResult.FAILURE)
        log_event(APP_LOGGER, "login", logging.INFO, result="failure")
        raise InvalidCredentials()
    if not user.check_password(password):
        record_audit(AuditEvent.LOGIN_FAILURE, user.pk, AuditResult.FAILURE)
        log_event(APP_LOGGER, "login", logging.INFO, result="failure")
        raise InvalidCredentials()
    return user


# trace: FR-002, NFR-SC-08
def token_digest(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


# trace: FR-002, NFR-SC-08, NFR-SC-18, NFR-SC-22
def api_login(data: dict) -> dict:
    """FR-002 (Web API): starts a new bearer-token login state valid for
    24 hours (CMN-09, CMN-11).
    """
    user = verify_credentials(data.get("email"), data.get("password"))
    raw_token = secrets.token_urlsafe(32)  # 256 bits of randomness (>= 128 bits required)
    now = clock.now()
    expires_at = now + timedelta(seconds=settings.MC_API_TOKEN_TTL_SECONDS)
    with transaction.atomic():
        ApiToken.objects.create(
            token_digest=token_digest(raw_token), user=user, created_at=now, expires_at=expires_at
        )
        record_audit(AuditEvent.LOGIN_SUCCESS, user.pk, AuditResult.SUCCESS)
    log_event(APP_LOGGER, "login", result="success", user_id=user.pk, channel="api")
    return {"token": raw_token, "expires_at": clock.iso(expires_at), "user": user_dict(user)}


# trace: FR-002, NFR-SC-22
def record_screen_login(user: User) -> None:
    """FR-002 (screen): audit entry for a session login started by the
    web layer.
    """
    record_audit(AuditEvent.LOGIN_SUCCESS, user.pk, AuditResult.SUCCESS)
    log_event(APP_LOGGER, "login", result="success", user_id=user.pk, channel="screen")


# trace: FR-002, FR-003, FR-004, NFR-SC-08
def resolve_token(raw_token: str) -> ApiToken | None:
    """Valid while processing time (seconds) < expiry, and not logged
    out (CMN-09, CMN-29).
    """
    if not raw_token:
        return None
    token = (
        ApiToken.objects.select_related("user")
        .filter(token_digest=token_digest(raw_token))
        .first()
    )
    if token is None or token.revoked_at is not None or not clock.now() < token.expires_at:
        return None
    return token


# trace: FR-003, NFR-SC-18, NFR-SC-22
def api_logout(token: ApiToken | None) -> None:
    """FR-003 (Web API): ends only the login state used for the request
    (CMN-12).
    """
    if token is None:
        raise AuthenticationRequired()
    now = clock.now()
    with transaction.atomic():
        updated = ApiToken.objects.filter(
            pk=token.pk, revoked_at__isnull=True, expires_at__gt=now
        ).update(revoked_at=now)
        if updated != 1:
            raise AuthenticationRequired()
        record_audit(AuditEvent.LOGOUT, token.user_id, AuditResult.SUCCESS)
    log_event(APP_LOGGER, "logout", result="success", user_id=token.user_id, channel="api")


# trace: FR-003, NFR-SC-22
def record_screen_logout(user_id: int) -> None:
    record_audit(AuditEvent.LOGOUT, user_id, AuditResult.SUCCESS)
    log_event(APP_LOGGER, "logout", result="success", user_id=user_id, channel="screen")
