# trace: FR-030, FR-031, FR-032, FR-033, FR-034, NFR-SC-03
"""Web API for buyer orders (/api/orders...). Buyers only; other buyers' orders are 'not found' (PRM-01)."""

from rest_framework.response import Response

from core import access
from core.api import ApiView
from orders import presenters, services


# trace: FR-030, FR-032
class OrdersApi(ApiView):
    """GET /api/orders?page= (FR-032); POST /api/orders {shipping address} (FR-030, 201)."""

    access_rule = "buyer"

    def get(self, request):
        buyer = access.require_buyer(request.user)
        return Response(services.list_buyer_orders(buyer, request.query_params.get("page")))

    def post(self, request):
        buyer = access.require_buyer(request.user)
        data = self.body(request)
        order = services.confirm_order(buyer, data)
        return Response(presenters.buyer_order_detail(order), status=201)


# trace: FR-033
class OrderDetailApi(ApiView):
    """GET /api/orders/{order_id} (FR-033)."""

    access_rule = "buyer"

    def get(self, request, order_id):
        buyer = access.require_buyer(request.user)
        return Response(services.buyer_order_detail(buyer, order_id))


# trace: FR-031
class OrderPaymentApi(ApiView):
    """POST /api/orders/{order_id}/payment {mock_instruction: approve|decline} (FR-031)."""

    access_rule = "buyer"

    def post(self, request, order_id):
        buyer = access.require_buyer(request.user)
        data = self.body(request)
        order = services.pay_order(buyer, order_id, data.get("mock_instruction"))
        return Response(presenters.buyer_order_detail(order))


# trace: FR-034
class OrderCancelApi(ApiView):
    """POST /api/orders/{order_id}/cancel (FR-034)."""

    access_rule = "buyer"

    def post(self, request, order_id):
        buyer = access.require_buyer(request.user)
        order = services.cancel_by_buyer(buyer, order_id)
        return Response(presenters.buyer_order_detail(order))
