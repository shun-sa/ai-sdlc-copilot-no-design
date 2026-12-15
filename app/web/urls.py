# trace: SCR-001, SCR-002, SCR-003, SCR-004, SCR-005, SCR-006, SCR-007
# trace: SCR-008, SCR-009, SCR-010, SCR-101, SCR-102, SCR-103, FR-003
# trace: NFR-US-05
"""Screen URLs (lower-case, hyphen separated)."""
from django.urls import path

from web.views import account, admin, cart, catalog, orders

app_name = "web"

urlpatterns = [
    path("", catalog.product_list, name="product-list"),
    path("products/<str:product_id>", catalog.product_detail, name="product-detail"),
    path("products/<str:product_id>/add-to-cart", catalog.add_to_cart, name="add-to-cart"),
    path("signup", account.signup, name="signup"),
    path("login", account.login, name="login"),
    path("logout", account.logout, name="logout"),
    path("session/extend", account.extend_session, name="session-extend"),
    path("cart", cart.cart_view, name="cart"),
    path(
        "cart/items/<str:cart_item_id>/quantity", cart.change_quantity, name="cart-item-quantity"
    ),
    path("cart/items/<str:cart_item_id>/delete", cart.remove_item, name="cart-item-delete"),
    path("cart/coupon/apply", cart.apply_coupon, name="coupon-apply"),
    path("cart/coupon/remove", cart.remove_coupon, name="coupon-remove"),
    path("checkout", cart.checkout, name="checkout"),
    path("orders", orders.order_history, name="order-history"),
    path("orders/<str:order_id>", orders.order_detail, name="order-detail"),
    path("orders/<str:order_id>/complete", orders.order_complete, name="order-complete"),
    path("orders/<str:order_id>/payment", orders.payment, name="order-payment"),
    path("orders/<str:order_id>/cancel", orders.cancel_order, name="order-cancel"),
    path("admin/skus", admin.sku_list, name="admin-skus"),
    path("admin/orders", admin.order_list, name="admin-orders"),
    path("admin/orders/<str:order_id>", admin.order_detail, name="admin-order-detail"),
    path("admin/orders/<str:order_id>/ship", admin.ship, name="admin-order-ship"),
    path("admin/orders/<str:order_id>/deliver", admin.deliver, name="admin-order-deliver"),
    path("admin/orders/<str:order_id>/cancel", admin.cancel, name="admin-order-cancel"),
]
