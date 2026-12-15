# trace: FR-020, FR-021, FR-022, FR-023, FR-024, FR-025, FR-026, NFR-SC-03
"""Web API for the buyer's cart (/api/cart...). Buyers only: 401 when not logged in, 403 for administrators."""

from rest_framework.response import Response

from cart import services
from core import access
from core.api import ApiView


# trace: FR-020, FR-026
class CartApi(ApiView):
    """GET /api/cart (FR-020)."""

    access_rule = "buyer"

    def get(self, request):
        buyer = access.require_buyer(request.user)
        return Response(services.view_cart(buyer))


# trace: FR-021
class CartItemCreateApi(ApiView):
    """POST /api/cart/items {stock_unit_id, quantity} (FR-021)."""

    access_rule = "buyer"

    def post(self, request):
        buyer = access.require_buyer(request.user)
        data = self.body(request)
        return Response(services.add_item(buyer, data.get("stock_unit_id"), data.get("quantity")))


# trace: FR-022, FR-023
class CartItemApi(ApiView):
    """PATCH /api/cart/items/{cart_item_id} {quantity} (FR-022); DELETE /api/cart/items/{cart_item_id} (FR-023)."""

    access_rule = "buyer"

    def patch(self, request, cart_item_id):
        buyer = access.require_buyer(request.user)
        data = self.body(request)
        return Response(services.change_quantity(buyer, cart_item_id, data.get("quantity")))

    def delete(self, request, cart_item_id):
        buyer = access.require_buyer(request.user)
        return Response(services.remove_item(buyer, cart_item_id))


# trace: FR-024, FR-025
class CartCouponApi(ApiView):
    """POST /api/cart/coupon {coupon_code} (FR-024); DELETE /api/cart/coupon (FR-025)."""

    access_rule = "buyer"

    def post(self, request):
        buyer = access.require_buyer(request.user)
        data = self.body(request)
        return Response(services.apply_coupon(buyer, data.get("coupon_code")))

    def delete(self, request):
        buyer = access.require_buyer(request.user)
        return Response(services.remove_coupon(buyer))
