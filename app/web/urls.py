# trace: FR-001, FR-002, FR-003, FR-011, FR-012, FR-020, FR-021, FR-022, FR-023, FR-024, FR-025
# trace: FR-030, FR-031, FR-032, FR-033, FR-034, FR-040, FR-041, FR-042, FR-043, FR-044, FR-045
"""Screen routing (SCR-001..SCR-103).

This module is the only place that contains screen URL paths; paths are lower
case and hyphen separated (Project AI Steering 5.2). The administrator screens
live under ``/manage`` so that they never collide with the API prefix.
"""

from django.urls import path

from web import views

urlpatterns = [
    path("", views.product_list, name="product-list"),
    path("products/<str:product_id>", views.product_detail, name="product-detail"),
    path("register", views.register, name="register"),
    path("login", views.login_screen, name="login"),
    path("logout", views.logout_screen, name="logout"),
    path("cart", views.cart_screen, name="cart"),
    path("cart/items", views.cart_add, name="cart-add"),
    path("cart/items/<str:cart_item_id>/quantity", views.cart_change_quantity, name="cart-quantity"),
    path("cart/items/<str:cart_item_id>/delete", views.cart_remove, name="cart-remove"),
    path("cart/coupon", views.cart_apply_coupon, name="cart-coupon"),
    path("cart/coupon/clear", views.cart_clear_coupon, name="cart-coupon-clear"),
    path("checkout", views.checkout, name="checkout"),
    path("orders", views.order_history, name="order-history"),
    path("orders/<str:order_id>", views.order_detail, name="order-detail"),
    path("orders/<str:order_id>/complete", views.order_complete, name="order-complete"),
    path("orders/<str:order_id>/payment", views.payment_screen, name="order-payment"),
    path("orders/<str:order_id>/cancel", views.order_cancel, name="order-cancel"),
    path("manage/skus", views.admin_sku_list, name="admin-sku-list"),
    path("manage/orders", views.admin_order_list, name="admin-order-list"),
    path("manage/orders/<str:order_id>", views.admin_order_detail, name="admin-order-detail"),
    path("manage/orders/<str:order_id>/shipment", views.admin_order_ship, name="admin-order-ship"),
    path(
        "manage/orders/<str:order_id>/delivery",
        views.admin_order_deliver,
        name="admin-order-deliver",
    ),
    path(
        "manage/orders/<str:order_id>/cancellation",
        views.admin_order_cancel,
        name="admin-order-cancel",
    ),
]
