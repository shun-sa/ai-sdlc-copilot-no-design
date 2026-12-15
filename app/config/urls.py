# trace: FR-001, FR-002, FR-003, FR-004, FR-010, FR-011, FR-012, FR-020, FR-021, FR-022, FR-023, FR-024
# trace: FR-025, FR-030, FR-031, FR-032, FR-033, FR-034, FR-040, FR-041, FR-042, FR-043, FR-044, FR-045
# trace: SCR-001, SCR-002, SCR-003, SCR-004, SCR-005, SCR-006, SCR-007, SCR-008, SCR-009, SCR-010, SCR-101
# trace: SCR-102, SCR-103, SCR-901
"""URL routing: Web API under /api (administrator API under /api/admin) and the screens.

There is deliberately no route for the initial data load (FR-060 runs only on the server, NFR-SC-15) and no
master maintenance or Django admin site (OOS-02).
"""

from django.urls import path

from accounts import api_views as account_api
from accounts import views as account_views
from backoffice import api_views as admin_api
from backoffice import views as admin_views
from cart import api_views as cart_api
from cart import views as cart_views
from catalog import api_views as catalog_api
from catalog import views as catalog_views
from orders import api_views as order_api
from orders import views as order_views

api_patterns = [
    path("api/auth/register", account_api.RegisterApi.as_view()),
    path("api/auth/login", account_api.LoginApi.as_view()),
    path("api/auth/logout", account_api.LogoutApi.as_view()),
    path("api/auth/me", account_api.MeApi.as_view()),
    path("api/categories", catalog_api.CategoryListApi.as_view()),
    path("api/products", catalog_api.ProductListApi.as_view()),
    path("api/products/<str:product_id>", catalog_api.ProductDetailApi.as_view()),
    path("api/cart", cart_api.CartApi.as_view()),
    path("api/cart/items", cart_api.CartItemCreateApi.as_view()),
    path("api/cart/items/<str:cart_item_id>", cart_api.CartItemApi.as_view()),
    path("api/cart/coupon", cart_api.CartCouponApi.as_view()),
    path("api/orders", order_api.OrdersApi.as_view()),
    path("api/orders/<str:order_id>", order_api.OrderDetailApi.as_view()),
    path("api/orders/<str:order_id>/payment", order_api.OrderPaymentApi.as_view()),
    path("api/orders/<str:order_id>/cancel", order_api.OrderCancelApi.as_view()),
    path("api/admin/stock-units", admin_api.StockUnitListApi.as_view()),
    path("api/admin/orders", admin_api.AdminOrderListApi.as_view()),
    path("api/admin/orders/<str:order_id>", admin_api.AdminOrderDetailApi.as_view()),
    path("api/admin/orders/<str:order_id>/ship", admin_api.AdminOrderShipApi.as_view()),
    path("api/admin/orders/<str:order_id>/deliver", admin_api.AdminOrderDeliverApi.as_view()),
    path("api/admin/orders/<str:order_id>/cancel", admin_api.AdminOrderCancelApi.as_view()),
]

screen_patterns = [
    path("", catalog_views.product_list),
    path("products/<str:product_id>/", catalog_views.product_detail),
    path("products/<str:product_id>/add-to-cart/", catalog_views.add_to_cart),
    path("signup/", account_views.signup),
    path("login/", account_views.login_view),
    path("logout/", account_views.logout_view),
    path("cart/", cart_views.cart_view),
    path("cart/items/<str:item_id>/quantity/", cart_views.change_quantity),
    path("cart/items/<str:item_id>/delete/", cart_views.remove_item),
    path("cart/coupon/apply/", cart_views.apply_coupon),
    path("cart/coupon/remove/", cart_views.remove_coupon),
    path("checkout/", cart_views.checkout),
    path("orders/", order_views.order_history),
    path("orders/<str:order_id>/", order_views.order_detail),
    path("orders/<str:order_id>/complete/", order_views.order_complete),
    path("orders/<str:order_id>/payment/", order_views.payment),
    path("orders/<str:order_id>/cancel/", order_views.order_cancel),
    path("backoffice/stock-units/", admin_views.stock_units),
    path("backoffice/orders/", admin_views.order_list),
    path("backoffice/orders/<str:order_id>/", admin_views.order_detail),
    path("backoffice/orders/<str:order_id>/ship/", admin_views.order_ship),
    path("backoffice/orders/<str:order_id>/deliver/", admin_views.order_deliver),
    path("backoffice/orders/<str:order_id>/cancel/", admin_views.order_cancel),
]

urlpatterns = api_patterns + screen_patterns

handler400 = "core.screens.handler400"
handler403 = "core.screens.handler403"
handler404 = "core.screens.handler404"
handler500 = "core.screens.handler500"
