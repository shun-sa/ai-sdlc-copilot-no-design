# trace: NFR-SC-03
"""Server-side authorization (NFR-SC-03, CMN-02, CMN-03): checked on every API call and every screen request,
independent of what the screen displays. Order: authentication (401) then permission (403)."""

from core import codes
from core.errors import AuthenticationRequired, PermissionDenied


def require_login(user):
    if user is None or not getattr(user, "is_authenticated", False):
        raise AuthenticationRequired()
    return user


def require_buyer(user):
    require_login(user)
    if user.role != codes.ROLE_BUYER:
        raise PermissionDenied()
    return user


def require_admin(user):
    require_login(user)
    if user.role != codes.ROLE_ADMIN:
        raise PermissionDenied()
    return user
