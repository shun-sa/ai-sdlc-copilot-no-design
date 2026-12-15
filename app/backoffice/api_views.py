# trace: FR-040, FR-041, FR-042, FR-043, FR-044, FR-045, NFR-SC-03
"""Administrator Web API (/api/admin/...). Administrators only: 401 when not logged in, 403 for buyers."""

from rest_framework.response import Response

from backoffice import services
from core import access
from core.api import ApiView
from orders import presenters
from orders import services as order_services


# trace: FR-040
class StockUnitListApi(ApiView):
    """GET /api/admin/stock-units?sku=&product_name=&supplier_id=&low_stock_only=true|false&page= (FR-040)."""

    access_rule = "admin"

    def get(self, request):
        access.require_admin(request.user)
        query = request.query_params
        return Response(
            services.list_stock_units(
                query.get("sku"),
                query.get("product_name"),
                query.get("supplier_id"),
                query.get("low_stock_only"),
                query.get("page"),
            )
        )


# trace: FR-041
class AdminOrderListApi(ApiView):
    """GET /api/admin/orders?order_number=&status=..&status=..&ordered_from=&ordered_to=&buyer_email=&page= (FR-041)."""

    access_rule = "admin"

    def get(self, request):
        access.require_admin(request.user)
        query = request.query_params
        return Response(
            services.search_orders(
                query.get("order_number"),
                query.getlist("status"),
                query.get("ordered_from"),
                query.get("ordered_to"),
                query.get("buyer_email"),
                query.get("page"),
            )
        )


# trace: FR-042
class AdminOrderDetailApi(ApiView):
    """GET /api/admin/orders/{order_id} (FR-042)."""

    access_rule = "admin"

    def get(self, request, order_id):
        access.require_admin(request.user)
        return Response(services.order_detail(order_id))


# trace: FR-043
class AdminOrderShipApi(ApiView):
    """POST /api/admin/orders/{order_id}/ship {tracking_number?} (FR-043)."""

    access_rule = "admin"

    def post(self, request, order_id):
        admin = access.require_admin(request.user)
        data = self.body(request)
        order = order_services.ship_order(admin, order_id, data.get("tracking_number"))
        return Response(presenters.admin_order_detail(order))


# trace: FR-044
class AdminOrderDeliverApi(ApiView):
    """POST /api/admin/orders/{order_id}/deliver (FR-044)."""

    access_rule = "admin"

    def post(self, request, order_id):
        admin = access.require_admin(request.user)
        order = order_services.deliver_order(admin, order_id)
        return Response(presenters.admin_order_detail(order))


# trace: FR-045
class AdminOrderCancelApi(ApiView):
    """POST /api/admin/orders/{order_id}/cancel (FR-045)."""

    access_rule = "admin"

    def post(self, request, order_id):
        admin = access.require_admin(request.user)
        order = order_services.cancel_by_admin(admin, order_id)
        return Response(presenters.admin_order_detail(order))
