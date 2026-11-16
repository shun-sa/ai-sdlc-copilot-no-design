# trace: FR-001, FR-002, FR-003, FR-004, FR-010, FR-011, FR-012, FR-020, FR-021, FR-022, FR-023
# trace: FR-024, FR-025, FR-030, FR-031, FR-032, FR-033, FR-034, FR-040, FR-041, FR-042, FR-043
# trace: FR-044, FR-045
"""Web API endpoints.

Thin layer: it reads the request, calls the same business services the screens
use (core.services) and renders the result with api.presenters. No business
rule is implemented here (FCN-09).
"""

from rest_framework.response import Response
from rest_framework.views import APIView

from api import presenters
from core.errors import AppError
from core.services import accounts, admin_orders, audit, carts, catalog, orders
from core.services.common import now


# trace: FR-001
class MemberRegistrationView(APIView):
    """FR-001 会員登録 (201, no automatic login)."""

    def post(self, request):
        at = now()
        user = accounts.register_member(
            email=request.data.get("email"),
            password=request.data.get("password"),
            password_confirm=request.data.get("password_confirm"),
            name=request.data.get("name"),
            at=at,
        )
        return Response(presenters.user_payload(user), status=201)


# trace: FR-002
class LoginView(APIView):
    """FR-002 ログイン: issues a bearer token valid for 24 hours."""

    def post(self, request):
        at = now()
        user = accounts.authenticate(
            email=request.data.get("email"), password=request.data.get("password"), at=at
        )
        raw_token, token = accounts.issue_api_token(user, at)
        return Response(
            {
                "token": raw_token,
                "expires_at": presenters.iso(token.expires_at),
                "user": presenters.user_payload(user),
            }
        )


# trace: FR-003
class LogoutView(APIView):
    """FR-003 ログアウト: ends only the login state used by this request."""

    def post(self, request):
        at = now()
        token = getattr(request, "api_token", None)
        if token is None:
            raise AppError.authentication_required()
        accounts.revoke_api_token(token, at)
        audit.record_logout(token.user, at)
        return Response(status=204)


# trace: FR-004
class CurrentUserView(APIView):
    """FR-004 ログイン利用者情報照会."""

    def get(self, request):
        if request.user is None:
            raise AppError.authentication_required()
        return Response(presenters.user_payload(request.user))


# trace: FR-010
class CategoryListView(APIView):
    """FR-010 商品分類一覧照会 (all rows, tree order, no paging)."""

    def get(self, request):
        nodes = catalog.list_categories()
        return Response([presenters.category_payload(node) for node in nodes])


# trace: FR-011
class ProductListView(APIView):
    """FR-011 商品一覧検索."""

    def get(self, request):
        page = catalog.search_products(
            category_id=request.query_params.get("category_id"),
            keyword=request.query_params.get("keyword"),
            sort=request.query_params.get("sort"),
            page=request.query_params.get("page"),
        )
        return Response(presenters.page_payload(page, presenters.product_summary_payload))


# trace: FR-012
class ProductDetailView(APIView):
    """FR-012 商品詳細照会."""

    def get(self, request, product_id):
        detail = catalog.get_product_detail(product_id)
        return Response(presenters.product_detail_payload(detail))


# trace: FR-020
class CartView(APIView):
    """FR-020 カート照会."""

    def get(self, request):
        view = carts.view_cart(request.user, now())
        return Response(presenters.cart_payload(view))


# trace: FR-021
class CartItemCollectionView(APIView):
    """FR-021 カート明細追加."""

    def post(self, request):
        view = carts.add_item(
            request.user,
            sku_id=request.data.get("sku_id"),
            quantity=request.data.get("quantity"),
            at=now(),
        )
        return Response(presenters.cart_payload(view))


# trace: FR-022, FR-023
class CartItemView(APIView):
    """FR-022 カート明細数量変更 / FR-023 カート明細削除."""

    def patch(self, request, cart_item_id):
        view = carts.change_quantity(
            request.user,
            cart_item_id=cart_item_id,
            quantity=request.data.get("quantity"),
            at=now(),
        )
        return Response(presenters.cart_payload(view))

    def delete(self, request, cart_item_id):
        view = carts.remove_item(request.user, cart_item_id=cart_item_id, at=now())
        return Response(presenters.cart_payload(view))


# trace: FR-024, FR-025
class CartCouponView(APIView):
    """FR-024 クーポン適用 / FR-025 クーポン解除."""

    def post(self, request):
        view = carts.apply_coupon(
            request.user, coupon_code=request.data.get("coupon_code"), at=now()
        )
        return Response(presenters.cart_payload(view))

    def delete(self, request):
        view = carts.clear_coupon(request.user, now())
        return Response(presenters.cart_payload(view))


# trace: FR-030, FR-032
class OrderCollectionView(APIView):
    """FR-032 注文履歴一覧照会 / FR-030 注文確定 (201)."""

    def get(self, request):
        page = orders.list_orders(request.user, page=request.query_params.get("page"))
        return Response(presenters.page_payload(page, presenters.order_summary_payload))

    def post(self, request):
        order = orders.place_order(request.user, dict(request.data), now())
        return Response(presenters.order_payload(order), status=201)


# trace: FR-033
class OrderDetailView(APIView):
    """FR-033 注文詳細照会（購入者）."""

    def get(self, request, order_id):
        order = orders.get_order(request.user, order_id=order_id)
        return Response(presenters.order_payload(order))


# trace: FR-031
class OrderPaymentView(APIView):
    """FR-031 支払（模擬決済）."""

    def post(self, request, order_id):
        order = orders.pay_order(
            request.user,
            order_id=order_id,
            instruction=request.data.get("instruction"),
            at=now(),
        )
        return Response(presenters.order_payload(order))


# trace: FR-034
class OrderCancellationView(APIView):
    """FR-034 注文キャンセル（購入者）."""

    def post(self, request, order_id):
        order = orders.cancel_order(request.user, order_id=order_id, at=now())
        return Response(presenters.order_payload(order))


# trace: FR-040
class AdminSkuListView(APIView):
    """FR-040 在庫単位一覧照会（管理者）."""

    def get(self, request):
        page = catalog.search_skus(
            request.user,
            sku=request.query_params.get("sku"),
            product_name=request.query_params.get("product_name"),
            supplier_id=request.query_params.get("supplier_id"),
            low_stock_only=request.query_params.get("low_stock_only"),
            page=request.query_params.get("page"),
        )
        return Response(presenters.page_payload(page, presenters.admin_sku_payload))


# trace: FR-041
class AdminOrderListView(APIView):
    """FR-041 注文一覧検索（管理者）."""

    def get(self, request):
        page = admin_orders.search_orders(
            request.user,
            order_number=request.query_params.get("order_number"),
            statuses=request.query_params.getlist("status"),
            ordered_from=request.query_params.get("ordered_from"),
            ordered_to=request.query_params.get("ordered_to"),
            buyer_email=request.query_params.get("buyer_email"),
            page=request.query_params.get("page"),
        )
        return Response(presenters.page_payload(page, presenters.admin_order_summary_payload))


# trace: FR-042
class AdminOrderDetailView(APIView):
    """FR-042 注文詳細照会（管理者）."""

    def get(self, request, order_id):
        order = admin_orders.get_order(request.user, order_id=order_id)
        return Response(presenters.admin_order_payload(order))


# trace: FR-043
class AdminOrderShipmentView(APIView):
    """FR-043 出荷登録."""

    def post(self, request, order_id):
        order = admin_orders.register_shipment(
            request.user,
            order_id=order_id,
            tracking_number=request.data.get("tracking_number"),
            at=now(),
        )
        return Response(presenters.admin_order_payload(order))


# trace: FR-044
class AdminOrderDeliveryView(APIView):
    """FR-044 配達完了登録."""

    def post(self, request, order_id):
        order = admin_orders.register_delivery(request.user, order_id=order_id, at=now())
        return Response(presenters.admin_order_payload(order))


# trace: FR-045
class AdminOrderCancellationView(APIView):
    """FR-045 注文キャンセル（管理者）."""

    def post(self, request, order_id):
        order = admin_orders.cancel_order(request.user, order_id=order_id, at=now())
        return Response(presenters.admin_order_payload(order))
