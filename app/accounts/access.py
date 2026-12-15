# trace: NFR-SC-03
"""Server-side role checks applied by every protected feature (CMN-02,
CMN-03, PRM-01).

The check order is always: ① authentication -> ② permission; input /
existence / state checks follow inside each service (CMN-14).
"""
from __future__ import annotations

from core.errors import AuthenticationRequired, PermissionDenied


def require_login(user):
    if user is None or not getattr(user, "is_authenticated", False):
        raise AuthenticationRequired()
    return user


def require_buyer(user):
    require_login(user)
    if not user.is_buyer:
        raise PermissionDenied()
    return user


def require_admin(user):
    require_login(user)
    if not user.is_admin:
        raise PermissionDenied()
    return user
