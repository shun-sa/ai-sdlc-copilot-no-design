# trace: FR-004, FR-010, FR-011, FR-012, FR-020, FR-026, FR-032, FR-033, FR-040, FR-041, FR-042
# trace: NFR-PF-08
"""JSON representations.

Field names are snake_case and follow the data requirements (D-01..D-15);
English names are chosen by the implementation because the requirements only
define Japanese names. Tax excluded prices use ``price``/``unit_price``/
``min_price`` and tax included prices use ``*_incl_tax`` (Project AI Steering 6).
Date-times are ISO 8601 with the +09:00 offset.
"""

from datetime import datetime
from typing import Any, Callable

from django.utils import timezone

from core.constants import PREFECTURES
from core.models import Order, Sku, User
from core.pricing import PriceBreakdown, tax_included_price
from core.services.carts import CartView
from core.services.catalog import CategoryNode, ProductDetail, ProductSummary
from core.services.common import Page


# trace: FR-033
def iso(value: datetime | None) -> str | None:
    """ISO 8601 with +09:00, or null when the moment has not happened yet."""
    if value is None:
        return None
    return timezone.localtime(value).isoformat()


# trace: FR-004
def user_payload(user: User) -> dict[str, Any]:
    return {
        "user_id": user.id,
        "email": user.email,
        "name": user.name,
        "role": user.role,
        "created_at": iso(user.created_at),
    }


# trace: FR-010
def category_payload(node: CategoryNode) -> dict[str, Any]:
    category = node.category
    return {
        "category_id": category.id,
        "category_code": category.category_code,
        "category_name": category.category_name,
        "parent_category_id": category.parent_id,
        "depth": node.depth,
        "sort_order": category.sort_order,
    }


# trace: FR-011
def product_summary_payload(summary: ProductSummary) -> dict[str, Any]:
    return {
        "product_id": summary.product.id,
        "product_code": summary.product.product_code,
        "product_name": summary.product.product_name,
        "min_price": summary.min_price,
        "min_price_incl_tax": summary.min_price_incl_tax,
        "in_stock": summary.in_stock,
        "categories": [
            {"category_id": category.id, "category_name": category.category_name}
            for category in summary.categories
        ],
    }


# trace: FR-012
def product_detail_payload(detail: ProductDetail) -> dict[str, Any]:
    return {
        "product_id": detail.product.id,
        "product_code": detail.product.product_code,
        "product_name": detail.product.product_name,
        "description": detail.product.description,
        "categories": [
            {"category_id": category.id, "category_name": category.category_name}
            for category in detail.categories
        ],
        "skus": [
            {
                "sku_id": view.sku.id,
                "sku": view.sku.sku,
                "variant_name": view.sku.variant_name,
                "price": view.sku.price,
                "price_incl_tax": view.price_incl_tax,
                "stock_quantity": view.sku.stock_quantity,
                "in_stock": view.in_stock,
            }
            for view in detail.skus
        ],
    }


# trace: FR-020, FR-026
def amounts_payload(amounts: PriceBreakdown) -> dict[str, Any]:
    return {
        "subtotal": amounts.subtotal,
        "discount_amount": amounts.discount_amount,
        "discounted_subtotal": amounts.discounted_subtotal,
        "shipping_fee": amounts.shipping_fee,
        "tax_amount": amounts.tax_amount,
        "total_amount": amounts.total_amount,
    }


# trace: FR-020
def cart_payload(view: CartView) -> dict[str, Any]:
    coupon = view.coupon
    return {
        "items": [
            {
                "cart_item_id": line.item.id,
                "sku_id": line.sku.id,
                "sku": line.sku.sku,
                "product_id": line.sku.product_id,
                "product_name": line.sku.product.product_name,
                "variant_name": line.sku.variant_name,
                "unit_price": line.unit_price,
                "unit_price_incl_tax": line.unit_price_incl_tax,
                "quantity": line.item.quantity,
                "line_amount": line.line_amount,
                "stock_quantity": line.stock_quantity,
            }
            for line in view.lines
        ],
        "total_quantity": view.total_quantity,
        "coupon": None
        if coupon is None
        else {
            "coupon_code": coupon.coupon_code,
            "coupon_name": coupon.coupon_name,
            "discount_type": coupon.discount_type,
            "discount_value": coupon.discount_value,
            "min_purchase_amount": coupon.min_purchase_amount,
            "valid_from": iso(coupon.valid_from),
            "valid_to": iso(coupon.valid_to),
            "applicable": view.coupon_applicable,
            "unavailable_reason": view.coupon_unavailable_reason,
        },
        "amounts": amounts_payload(view.amounts),
    }


# trace: FR-033
def order_items_payload(order: Order) -> list[dict[str, Any]]:
    return [
        {
            "sku_id": item.sku_id,
            "sku": item.sku_code,
            "product_name": item.product_name,
            "variant_name": item.variant_name,
            "unit_price": item.unit_price,
            "quantity": item.quantity,
            "line_amount": item.line_amount,
        }
        for item in order.items.all()
    ]


# trace: FR-033
def order_amounts_payload(order: Order) -> dict[str, Any]:
    return {
        "subtotal": order.subtotal,
        "discount_amount": order.discount_amount,
        "discounted_subtotal": order.discounted_subtotal,
        "shipping_fee": order.shipping_fee,
        "tax_amount": order.tax_amount,
        "total_amount": order.total_amount,
    }


# trace: FR-033
def shipping_address_payload(order: Order) -> dict[str, Any] | None:
    address = getattr(order, "shipping_address", None)
    if address is None:
        return None
    return {
        "recipient_name": address.recipient_name,
        "postal_code": address.postal_code,
        "prefecture_code": address.prefecture_code,
        "prefecture_name": PREFECTURES.get(address.prefecture_code, ""),
        "address1": address.address1,
        "address2": address.address2 or None,
        "phone_number": address.phone_number,
    }


# trace: FR-033, FR-042
def order_coupon_payload(order: Order) -> dict[str, Any] | None:
    if not order.coupon_code:
        return None
    return {
        "coupon_code": order.coupon_code,
        "discount_type": order.discount_type,
        "discount_value": order.discount_value,
    }


# trace: FR-033
def order_payload(order: Order) -> dict[str, Any]:
    """FR-033 注文詳細内容 (no payment records, no actor user id: MSG-04)."""
    return {
        "order_id": order.id,
        "order_number": order.order_number,
        "status": order.status,
        "ordered_at": iso(order.ordered_at),
        "paid_at": iso(order.paid_at),
        "shipped_at": iso(order.shipped_at),
        "delivered_at": iso(order.delivered_at),
        "cancelled_at": iso(order.cancelled_at),
        "tracking_number": order.tracking_number or None,
        "items": order_items_payload(order),
        "coupon": order_coupon_payload(order),
        "amounts": order_amounts_payload(order),
        "shipping_address": shipping_address_payload(order),
        "status_history": [
            {
                "from_status": history.from_status or None,
                "to_status": history.to_status,
                "changed_at": iso(history.changed_at),
                "actor_role": history.actor_role,
            }
            for history in order.status_history.all()
        ],
        "can_pay": order.can_pay,
        "can_cancel": order.can_cancel,
    }


# trace: FR-042
def admin_order_payload(order: Order) -> dict[str, Any]:
    """FR-042 注文詳細（管理者）: buyer information and payment records added."""
    payload = order_payload(order)
    payload["status_history"] = [
        {
            "from_status": history.from_status or None,
            "to_status": history.to_status,
            "changed_at": iso(history.changed_at),
            "actor_role": history.actor_role,
            "actor_user_id": history.actor_id,
        }
        for history in order.status_history.all()
    ]
    payload["buyer"] = {
        "user_id": order.buyer_id,
        "email": order.buyer.email,
        "name": order.buyer.name,
    }
    payload["payments"] = [
        {
            "result": payment.result,
            "amount": payment.amount,
            "transaction_reference": payment.transaction_reference or None,
            "processed_at": iso(payment.processed_at),
        }
        for payment in order.payments.all()
    ]
    payload["can_ship"] = order.can_ship
    payload["can_deliver"] = order.can_deliver
    return payload


# trace: FR-032
def order_summary_payload(order: Order) -> dict[str, Any]:
    return {
        "order_id": order.id,
        "order_number": order.order_number,
        "ordered_at": iso(order.ordered_at),
        "status": order.status,
        "total_amount": order.total_amount,
        "total_quantity": getattr(order, "item_quantity", None) or 0,
    }


# trace: FR-041
def admin_order_summary_payload(order: Order) -> dict[str, Any]:
    payload = order_summary_payload(order)
    payload["buyer_email"] = order.buyer.email
    payload["buyer_name"] = order.buyer.name
    return payload


# trace: FR-040
def admin_sku_payload(sku: Sku) -> dict[str, Any]:
    return {
        "sku_id": sku.id,
        "sku": sku.sku,
        "product_id": sku.product_id,
        "product_code": sku.product.product_code,
        "product_name": sku.product.product_name,
        "variant_name": sku.variant_name,
        "is_published": sku.product.is_published,
        "supplier_name": sku.supplier.supplier_name,
        "price": sku.price,
        "price_incl_tax": tax_included_price(sku.price),
        "stock_quantity": sku.stock_quantity,
        "low_stock": sku.is_low_stock,
    }


# trace: FR-011, FR-032, FR-040, FR-041, NFR-PF-08
def page_payload(page: Page, item_payload: Callable[[Any], dict[str, Any]]) -> dict[str, Any]:
    """Pagination shape fixed by Project AI Steering 6."""
    return {
        "results": [item_payload(item) for item in page.results],
        "page": page.page,
        "page_size": page.page_size,
        "total_count": page.total_count,
        "total_pages": page.total_pages,
    }
