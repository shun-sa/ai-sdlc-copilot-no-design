# trace: FR-004, FR-020, SCR-001, SCR-901
"""Common header data for every screen (UI-05 / UI-06): the logged-in user's name (FR-004), the cart total
quantity for buyers (FR-020) and the keyword search box value (SCR-001-IN01).

FR-020 E-020-03: a system failure while reading the cart total quantity for the header interrupts the screen
processing and SCR-901 (system error) is shown instead. The failure is written to LOG-02 once, and the cart is
not read again in the same request (no automatic retry), so rendering SCR-901 itself cannot fail on it again;
SCR-901 then shows "カート" without the quantity because no correct quantity is available.
"""

from core import codes, jsonlog
from core.errors import SystemFailure

CART_COUNT_FAILED_ATTR = "mc_cart_count_failed"


# trace: FR-020
class CartCountUnavailable(SystemFailure):
    """E-020-03 raised while rendering a screen; handled as ERR-08 (SCR-901 system error)."""


# trace: FR-004, FR-020, SCR-001
def common_header(request):
    user = getattr(request, "user", None)
    context = {
        "mc_user": None,
        "mc_is_admin": False,
        "mc_is_buyer": False,
        "mc_cart_count": 0,
        "mc_keyword": "",
    }
    if user is not None and user.is_authenticated:
        context["mc_user"] = user
        context["mc_is_admin"] = user.role == codes.ROLE_ADMIN
        context["mc_is_buyer"] = user.role == codes.ROLE_BUYER
        if context["mc_is_buyer"]:
            context["mc_cart_count"] = _cart_count(request, user)
    if request.path == "/":
        context["mc_keyword"] = request.GET.get("keyword", "")
    return context


# trace: FR-020, SCR-901
def _cart_count(request, user) -> int | None:
    """Cart total quantity for the buyer header, or None when it already failed in this request (E-020-03)."""
    if getattr(request, CART_COUNT_FAILED_ATTR, False):
        return None
    from cart.services import cart_total_quantity

    try:
        return cart_total_quantity(user)
    except Exception as exc:  # noqa: BLE001 - E-020-03: any failure is a system error (ERR-08)
        setattr(request, CART_COUNT_FAILED_ATTR, True)
        jsonlog.error_log("system_error", exc)
        raise CartCountUnavailable() from exc
