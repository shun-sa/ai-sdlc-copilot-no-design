# trace: FR-001, FR-002, FR-003, FR-004, FR-010, FR-011, FR-012, FR-020
# trace: FR-021, FR-022, FR-023, FR-024, FR-025, FR-026, FR-030, FR-031
# trace: FR-032, FR-033, FR-034, FR-040, FR-041, FR-042, FR-043, FR-044
# trace: FR-045
"""Web API endpoints (REST / JSON, base path /api, administrator
features under /api/admin).

Views only translate HTTP <-> service calls; every rule lives in the
services shared with the screens (CMN-34). The role is checked before
the request body is read so the order authentication -> permission ->
input is kept (CMN-14). Success status: 201 for FR-001 / FR-030, 204 for
FR-003, 200 otherwise (受領補足条件 2.1).
"""
from __future__ import annotations

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from accounts import services as account_services
from accounts.access import require_admin, require_buyer, require_login
from cart import services as cart_services
from catalog import services as catalog_services
from core.errors import ValidationFailed
from orders import services as order_services

PAGE_KEYS = ("results", "page", "page_size", "total_count", "total_pages")


# trace: FR-001, FR-002, FR-021, FR-022, FR-024, FR-030, FR-031, FR-043
def _body(request) -> dict:
    data = request.data
    if data is None or data == "":
        return {}
    if isinstance(data, list) or not hasattr(data, "get"):
        raise ValidationFailed(
            details=[
                {"field": "body", "reason": "要求本文は JSON オブジェクトで送信してください。"}
            ]
        )
    return data


# trace: FR-021, FR-022, FR-024, FR-030, FR-031
def _buyer_body(request) -> dict:
    require_buyer(request.user)
    return _body(request)


# trace: FR-043
def _admin_body(request) -> dict:
    require_admin(request.user)
    return _body(request)


# trace: FR-011, FR-032, FR-040, FR-041
def _page(data: dict) -> dict:
    return {key: data[key] for key in PAGE_KEYS}


# trace: FR-001
@api_view(["POST"])
def register(request):
    user = account_services.register_member(_body(request))
    return Response(
        account_services.user_dict(user, include_registered_at=True),
        status=status.HTTP_201_CREATED,
    )


# trace: FR-002
@api_view(["POST"])
def login(request):
    return Response(account_services.api_login(_body(request)))


# trace: FR-003
@api_view(["POST"])
def logout(request):
    require_login(request.user)
    account_services.api_logout(request.auth)
    return Response(status=status.HTTP_204_NO_CONTENT)


# trace: FR-004
@api_view(["GET"])
def me(request):
    user = require_login(request.user)
    return Response(account_services.user_dict(user))


# trace: FR-010
@api_view(["GET"])
def categories(request):
    return Response(catalog_services.category_tree())


# trace: FR-011
@api_view(["GET"])
def products(request):
    return Response(_page(catalog_services.search_products(request.query_params)))


# trace: FR-012
@api_view(["GET"])
def product_detail(request, product_id):
    return Response(catalog_services.product_detail(product_id))


# trace: FR-020, FR-026
@api_view(["GET"])
def cart(request):
    return Response(cart_services.get_cart(request.user))


# trace: FR-021, FR-026
@api_view(["POST"])
def cart_items(request):
    return Response(cart_services.add_item(request.user, _buyer_body(request)))


# trace: FR-022, FR-023, FR-026
@api_view(["PATCH", "DELETE"])
def cart_item(request, cart_item_id):
    if request.method == "DELETE":
        return Response(cart_services.remove_item(request.user, cart_item_id))
    return Response(
        cart_services.change_quantity(request.user, cart_item_id, _buyer_body(request))
    )


# trace: FR-024, FR-025, FR-026
@api_view(["POST", "DELETE"])
def cart_coupon(request):
    if request.method == "DELETE":
        return Response(cart_services.remove_coupon(request.user))
    return Response(cart_services.apply_coupon(request.user, _buyer_body(request)))


# trace: FR-030, FR-032
@api_view(["GET", "POST"])
def orders(request):
    if request.method == "POST":
        detail = order_services.place_order(request.user, _buyer_body(request))
        return Response(detail, status=status.HTTP_201_CREATED)
    return Response(_page(order_services.list_my_orders(request.user, request.query_params)))


# trace: FR-033
@api_view(["GET"])
def order_detail(request, order_id):
    return Response(order_services.get_my_order(request.user, order_id))


# trace: FR-031
@api_view(["POST"])
def order_payment(request, order_id):
    return Response(order_services.pay_order(request.user, order_id, _buyer_body(request)))


# trace: FR-034
@api_view(["POST"])
def order_cancel(request, order_id):
    return Response(order_services.cancel_my_order(request.user, order_id))


# trace: FR-040
@api_view(["GET"])
def admin_skus(request):
    return Response(_page(catalog_services.admin_sku_list(request.user, request.query_params)))


# trace: FR-041
@api_view(["GET"])
def admin_orders(request):
    params = request.query_params
    return Response(
        _page(order_services.admin_search_orders(request.user, params, params.getlist("status")))
    )


# trace: FR-042
@api_view(["GET"])
def admin_order_detail(request, order_id):
    return Response(order_services.admin_get_order(request.user, order_id))


# trace: FR-043
@api_view(["POST"])
def admin_order_shipment(request, order_id):
    return Response(order_services.admin_ship(request.user, order_id, _admin_body(request)))


# trace: FR-044
@api_view(["POST"])
def admin_order_delivery(request, order_id):
    return Response(order_services.admin_deliver(request.user, order_id))


# trace: FR-045
@api_view(["POST"])
def admin_order_cancel(request, order_id):
    return Response(order_services.admin_cancel(request.user, order_id))
