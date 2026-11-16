# trace: FR-020, FR-030, FR-040, NFR-SC-03
"""Role based authorization used by both the screens and the Web API.

The judgement order is authentication -> authorization -> input -> existence /
ownership -> state -> business rule (CMN-14). The checks live in the service
layer so that screens and API cannot diverge (NFR-SC-03, FCN-09).
"""

from core import constants
from core.errors import AppError
from core.models import User


# trace: FR-020, FR-030
def ensure_buyer(user: User | None) -> User:
    """Only buyers may use cart, order confirmation, payment and own orders."""
    if user is None or not getattr(user, "is_authenticated", False):
        raise AppError.authentication_required()
    if user.role != constants.UserRole.BUYER:
        raise AppError.permission_denied()
    return user


# trace: FR-040
def ensure_admin(user: User | None) -> User:
    """Only administrators may use the stock list and the order administration."""
    if user is None or not getattr(user, "is_authenticated", False):
        raise AppError.authentication_required()
    if user.role != constants.UserRole.ADMIN:
        raise AppError.permission_denied()
    return user
