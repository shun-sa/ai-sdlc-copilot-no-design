# trace: DR-001, DR-015, FR-001, FR-002, FR-003, NFR-SC-01, NFR-SC-08, NFR-SC-23
"""Account data: users (DR-001), Web API login states (FR-002/FR-003, NFR-SC-08) and audit logs (DR-015)."""

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models

from core import codes


# trace: DR-001, FR-001, NFR-SC-01
class UserManager(BaseUserManager):
    def create_user(self, email: str, password: str, name: str, role: str, registered_at):
        user = self.model(email=email, name=name, role=role, registered_at=registered_at)
        user.set_password(password)  # NFR-SC-01: salted one-way hash, never plain text
        user.save(using=self._db)
        return user


# trace: DR-001, NFR-SC-01
class User(AbstractBaseUser):
    """DR-001 利用者. ``password`` keeps only the salted one-way hash (D-01-03, CLS-04)."""

    email = models.CharField(max_length=254, unique=True)
    name = models.CharField(max_length=50)
    role = models.CharField(max_length=10, choices=list(codes.ROLE_LABELS.items()))
    registered_at = models.DateTimeField()
    last_login = None  # DR-001 has no last-login item; nothing beyond the data requirements is stored

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS: list = []

    class Meta:
        db_table = "mc_user"
        ordering = ["id"]

    @property
    def is_buyer(self) -> bool:
        return self.role == codes.ROLE_BUYER

    @property
    def is_admin(self) -> bool:
        return self.role == codes.ROLE_ADMIN


# trace: FR-002, FR-003, NFR-SC-08
class ApiToken(models.Model):
    """Web API login state. Only the SHA-256 digest of the 256-bit random value is stored."""

    key_digest = models.CharField(max_length=64, unique=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="api_tokens")
    created_at = models.DateTimeField()
    expires_at = models.DateTimeField()

    class Meta:
        db_table = "mc_api_token"


# trace: DR-015, NFR-SC-23
class AppendOnlyQuerySet(models.QuerySet):
    """NFR-SC-23: audit records cannot be changed through the application."""

    def update(self, **kwargs):
        raise PermissionError("Audit logs are append-only.")

    def delete(self):
        raise PermissionError("Audit logs cannot be deleted by the application.")


# trace: DR-015, FR-002, FR-003, NFR-SC-23
class AuditLog(models.Model):
    """DR-015 監査ログ. ``user_id`` is a plain value so that records survive deletion of users (DQ-48)."""

    occurred_at = models.DateTimeField()
    event_type = models.CharField(max_length=30, choices=list(codes.AUDIT_EVENT_LABELS.items()))
    user_id = models.BigIntegerField(null=True, blank=True)
    result = models.CharField(max_length=10, choices=list(codes.AUDIT_RESULT_LABELS.items()))
    detail = models.CharField(max_length=1000, null=True, blank=True)
    request_id = models.CharField(max_length=64, null=True, blank=True)

    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        db_table = "mc_audit_log"
        ordering = ["id"]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise PermissionError("Audit logs are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("Audit logs cannot be deleted by the application.")
