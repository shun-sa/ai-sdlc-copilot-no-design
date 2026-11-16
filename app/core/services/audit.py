# trace: FR-002, FR-003, FR-060, NFR-SC-22, NFR-SC-06
"""Audit log writing (D-15, CMN-24, CMN-25, NFR-SC-22).

Only login success, login failure, logout and the initial data load are
recorded. The entered e-mail address, the password, login state and any
personal data are never stored in the audit log (CMN-25, NFR-SC-06).
"""

from datetime import datetime

from core.constants import AuditEventType, AuditResult
from core.models import AuditLog, User


# trace: FR-002
def record_login_success(user: User, at: datetime) -> AuditLog:
    return AuditLog.objects.create(
        occurred_at=at,
        event_type=AuditEventType.LOGIN_SUCCESS,
        user=user,
        result=AuditResult.SUCCESS,
    )


# trace: FR-002
def record_login_failure(user: User | None, at: datetime) -> AuditLog:
    return AuditLog.objects.create(
        occurred_at=at,
        event_type=AuditEventType.LOGIN_FAILURE,
        user=user,
        result=AuditResult.FAILURE,
    )


# trace: FR-003
def record_logout(user: User, at: datetime) -> AuditLog:
    return AuditLog.objects.create(
        occurred_at=at,
        event_type=AuditEventType.LOGOUT,
        user=user,
        result=AuditResult.SUCCESS,
    )


# trace: FR-060
def record_initial_data_load(succeeded: bool, detail: str, at: datetime) -> AuditLog:
    return AuditLog.objects.create(
        occurred_at=at,
        event_type=AuditEventType.INITIAL_DATA_LOAD,
        user=None,
        result=AuditResult.SUCCESS if succeeded else AuditResult.FAILURE,
        detail=detail,
    )
