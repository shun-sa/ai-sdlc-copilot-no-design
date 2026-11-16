# trace: FR-004, FR-020
"""Template context shared by every screen (UI-05, UI-06)."""

from core import constants
from core.services.carts import build_cart_view, get_active_cart
from core.services.common import now


# trace: FR-004, FR-020
def layout(request):
    """Expose the signed-in user and the cart item count to the header."""
    user = getattr(request, "user", None)
    is_buyer = bool(user and user.is_authenticated and user.role == constants.UserRole.BUYER)
    is_admin = bool(user and user.is_authenticated and user.role == constants.UserRole.ADMIN)
    cart_quantity = None
    if is_buyer:
        cart = get_active_cart(user)
        cart_quantity = build_cart_view(cart, now()).total_quantity if cart else 0
    return {
        "layout_user": user if user and user.is_authenticated else None,
        "layout_is_buyer": is_buyer,
        "layout_is_admin": is_admin,
        "layout_cart_quantity": cart_quantity,
        "site_name": "MiniCommerce",
    }
