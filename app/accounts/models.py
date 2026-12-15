# trace: DR-001, DR-015, FR-001, FR-002, FR-003, NFR-SC-01, NFR-SC-08
"""Users (DR-001), Web API login states (FR-002/FR-003) and the audit
log (DR-015).

Physical code values chosen for CD-01 / CD-07 / CD-08 follow the
representations already given in the received project constraints
(buyer/admin, login_failure, initial_data_load ...).
"""
from __future__ import annotations

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models


# trace: DR-001
class Role(models.TextChoices):
    """CD-01 利用者区分."""

    BUYER = "buyer", "購入者"
    ADMIN = "admin", "管理者"


# trace: DR-015
class AuditEvent(models.TextChoices):
    """CD-07 監査イベント種別."""

    LOGIN_SUCCESS = "login_success", "ログイン成功"
    LOGIN_FAILURE = "login_failure", "ログイン失敗"
    LOGOUT = "logout", "ログアウト"
    INITIAL_DATA_LOAD = "initial_data_load", "初期データ一括投入"


# trace: DR-015
class AuditResult(models.TextChoices):
    """CD-08 監査ログの結果."""

    SUCCESS = "success", "成功"
    FAILURE = "failure", "失敗"


# trace: DR-001, NFR-SC-01
class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(
        self, email: str, password: str, name: str, role: str = Role.BUYER, registered_at=None
    ):
        user = self.model(email=email, name=name, role=role)
        if registered_at is not None:
            user.registered_at = registered_at
        user.set_password(password)  # salted one-way hash (NFR-SC-01)
        user.save(using=self._db)
        return user


# trace: DR-001, FR-001, NFR-SC-01
class User(AbstractBaseUser):
    email = models.CharField(max_length=254, unique=True)
    name = models.CharField(max_length=50)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.BUYER)
    registered_at = models.DateTimeField()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["name"]

    objects = UserManager()

    class Meta:
        db_table = "mc_user"

    @property
    def is_active(self) -> bool:  # accounts are never deactivated in this release (OOS-09, OOS-11)
        return True

    @property
    def is_buyer(self) -> bool:
        return self.role == Role.BUYER

    @property
    def is_admin(self) -> bool:
        return self.role == Role.ADMIN

    def __str__(self) -> str:  # never used in logs; identifiers only
        return f"User({self.pk})"


# trace: FR-002, FR-003, NFR-SC-08
class ApiToken(models.Model):
    """One Web API login state. Only the SHA-256 digest of the bearer
    token is stored.
    """

    token_digest = models.CharField(max_length=64, unique=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="api_tokens")
    created_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mc_api_token"


# trace: DR-015
class AuditLog(models.Model):
    """Append-only audit log. user_id is kept without a FK so records
    survive a data reset (DQ-48).
    """

    occurred_at = models.DateTimeField()
    event_type = models.CharField(max_length=30, choices=AuditEvent.choices)
    user_id = models.BigIntegerField(null=True, blank=True)
    result = models.CharField(max_length=10, choices=AuditResult.choices)
    detail = models.CharField(max_length=1000, null=True, blank=True)

    class Meta:
        db_table = "mc_audit_log"
        ordering = ["occurred_at", "id"]
