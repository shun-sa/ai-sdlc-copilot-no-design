# trace: FR-001, FR-002, FR-003, FR-004, FR-010, FR-011, FR-012, FR-020, FR-021, FR-022, FR-023
# trace: FR-024, FR-025, FR-030, FR-031, FR-032, FR-033, FR-034, FR-040, FR-041, FR-042, FR-043
# trace: FR-044, FR-045
"""Web API routing (base path ``/api``, administrator paths ``/api/admin``).

This module is the only place that contains API URL paths. The physical
mapping was decided by the implementation because
``docs/specifications/api-contract.md`` does not exist in this repository; it
follows the conventions of Project AI Steering 6 (REST/JSON, lower case,
hyphen separated paths, snake_case JSON fields). The list of endpoints is
documented in ``docs/specifications/api-contract.md`` produced by the
implementation phase.
"""

from django.urls import path

from api import views

urlpatterns = [
    # 会員・認証
    path("members", views.MemberRegistrationView.as_view(), name="member-registration"),
    path("auth/login", views.LoginView.as_view(), name="login"),
    path("auth/logout", views.LogoutView.as_view(), name="logout"),
    path("me", views.CurrentUserView.as_view(), name="current-user"),
    # 商品カタログ
    path("categories", views.CategoryListView.as_view(), name="category-list"),
    path("products", views.ProductListView.as_view(), name="product-list"),
    path("products/<str:product_id>", views.ProductDetailView.as_view(), name="product-detail"),
    # カート
    path("cart", views.CartView.as_view(), name="cart"),
    path("cart/items", views.CartItemCollectionView.as_view(), name="cart-item-collection"),
    path("cart/items/<str:cart_item_id>", views.CartItemView.as_view(), name="cart-item"),
    path("cart/coupon", views.CartCouponView.as_view(), name="cart-coupon"),
    # 注文（購入者）
    path("orders", views.OrderCollectionView.as_view(), name="order-collection"),
    path("orders/<str:order_id>", views.OrderDetailView.as_view(), name="order-detail"),
    path("orders/<str:order_id>/payment", views.OrderPaymentView.as_view(), name="order-payment"),
    path(
        "orders/<str:order_id>/cancellation",
        views.OrderCancellationView.as_view(),
        name="order-cancellation",
    ),
    # 管理者
    path("admin/skus", views.AdminSkuListView.as_view(), name="admin-sku-list"),
    path("admin/orders", views.AdminOrderListView.as_view(), name="admin-order-list"),
    path(
        "admin/orders/<str:order_id>",
        views.AdminOrderDetailView.as_view(),
        name="admin-order-detail",
    ),
    path(
        "admin/orders/<str:order_id>/shipment",
        views.AdminOrderShipmentView.as_view(),
        name="admin-order-shipment",
    ),
    path(
        "admin/orders/<str:order_id>/delivery",
        views.AdminOrderDeliveryView.as_view(),
        name="admin-order-delivery",
    ),
    path(
        "admin/orders/<str:order_id>/cancellation",
        views.AdminOrderCancellationView.as_view(),
        name="admin-order-cancellation",
    ),
]
