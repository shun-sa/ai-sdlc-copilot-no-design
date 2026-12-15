# trace: FR-004, FR-020, SCR-001, SCR-005, NFR-US-05
"""Common header data (UI-05 / UI-06 / UI-44): login user name (FR-004)
and the buyer's cart count (FR-020), and the inactivity limit used by
the screen's warning before the login state ends (NFR-US-05).
"""
from __future__ import annotations

from django.conf import settings

from core.logging import log_system_error

VERIFICATION_NOTICE = "稼働確認用：決済・出荷は模擬です。実際の支払・商品発送は行いません。"


# trace: FR-004, FR-020, SCR-001, SCR-005, NFR-US-05
def common(request) -> dict:
    user = getattr(request, "user", None)
    logged_in = user is not None and user.is_authenticated
    context = {
        "mc_user": user if logged_in else None,
        "mc_is_admin": bool(logged_in and user.is_admin),
        "mc_is_buyer": bool(logged_in and user.is_buyer),
        "mc_cart_count": None,
        "mc_notice": VERIFICATION_NOTICE,
        "mc_session_limit_seconds": settings.MC_SESSION_INACTIVITY_SECONDS,
        "mc_session_warning_seconds": settings.MC_SESSION_WARNING_SECONDS,
    }
    if context["mc_is_buyer"]:
        # FR-020 6.8.1: showing the cart count on buyer screens is
        # itself a trigger of FR-020 (カート照会), whose normal end
        # creates the empty active cart when none exists (6.8.4 手順4,
        # 6.8.6, ST-CART-01, UPD-11).
        from cart.services import get_cart

        try:
            context["mc_cart_count"] = get_cart(user)["total_quantity"]
        except Exception as exc:  # noqa: BLE001 - header must still render; the failure is logged
            log_system_error(exc, "cart_count_failure")
    return context
