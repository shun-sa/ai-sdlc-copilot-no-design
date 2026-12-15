# trace: FR-001, FR-002, FR-003, FR-004, FR-010, FR-011, FR-012, FR-020
# trace: FR-021, FR-022, FR-023, FR-024, FR-025, FR-030, FR-031, FR-032
# trace: FR-033, FR-034, FR-040, FR-041, FR-042, FR-043, FR-044, FR-045
# trace: NFR-OM-06
"""URL map of the Web API. Path parameters are taken as strings so that
identifiers that cannot be read as integers are reported as "not found"
after the authentication / permission checks (CMN-18).
"""
from django.urls import path, re_path

from api import testsupport, views
from api.errors import json_not_found

app_name = "api"

urlpatterns = [
    path("users", views.register, name="register"),
    path("auth/login", views.login, name="login"),
    path("auth/logout", views.logout, name="logout"),
    path("auth/me", views.me, name="me"),
    path("categories", views.categories, name="categories"),
    path("products", views.products, name="products"),
    path("products/<str:product_id>", views.product_detail, name="product-detail"),
    path("cart", views.cart, name="cart"),
    path("cart/items", views.cart_items, name="cart-items"),
    path("cart/items/<str:cart_item_id>", views.cart_item, name="cart-item"),
    path("cart/coupon", views.cart_coupon, name="cart-coupon"),
    path("orders", views.orders, name="orders"),
    path("orders/<str:order_id>", views.order_detail, name="order-detail"),
    path("orders/<str:order_id>/payment", views.order_payment, name="order-payment"),
    path("orders/<str:order_id>/cancel", views.order_cancel, name="order-cancel"),
    path("admin/skus", views.admin_skus, name="admin-skus"),
    path("admin/orders", views.admin_orders, name="admin-orders"),
    path("admin/orders/<str:order_id>", views.admin_order_detail, name="admin-order-detail"),
    path(
        "admin/orders/<str:order_id>/shipment",
        views.admin_order_shipment,
        name="admin-order-shipment",
    ),
    path(
        "admin/orders/<str:order_id>/delivery",
        views.admin_order_delivery,
        name="admin-order-delivery",
    ),
    path(
        "admin/orders/<str:order_id>/cancel", views.admin_order_cancel, name="admin-order-cancel"
    ),
    path("test-support/clock", testsupport.clock_state, name="test-clock"),
    path("test-support/payment-mock", testsupport.payment_mock_state, name="test-payment-mock"),
    path("test-support/failures", testsupport.failure_state, name="test-failures"),
    path("test-support/state", testsupport.all_state, name="test-state"),
    re_path(r"^.*$", json_not_found),
]
