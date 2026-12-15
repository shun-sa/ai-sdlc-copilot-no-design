# trace: FR-033, FR-042, NFR-SC-24
"""Order detail representations.

- Buyer view (FR-033 6.18.5; also returned by FR-030 / FR-031 / FR-034): no payment records and no actor user id.
- Administrator view (FR-042 6.22.5; also returned by FR-043 .. FR-045): adds buyer, payment records, actor ids and
  shipping/delivery availability.
"""

from core import clock, codes
from orders.models import Order


# trace: FR-033, FR-042
def _base(order: Order) -> dict:
    address = order.shipping_address
    coupon = None
    if order.coupon_code:
        coupon = {
            "coupon_code": order.coupon_code,
            "discount_type": order.discount_type,
            "discount_value": order.discount_value,
        }
    return {
        "order_id": order.pk,
        "order_number": order.order_number,
        "status": order.status,
        "ordered_at": clock.iso(order.ordered_at),
        "paid_at": clock.iso(order.paid_at),
        "shipped_at": clock.iso(order.shipped_at),
        "delivered_at": clock.iso(order.delivered_at),
        "cancelled_at": clock.iso(order.cancelled_at),
        "tracking_number": order.tracking_number,
        "items": [
            {
                "stock_unit_id": item.stock_unit_id,
                "sku": item.sku,
                "product_name": item.product_name,
                "spec_name": item.spec_name,
                "unit_price": item.unit_price,
                "quantity": item.quantity,
                "line_amount": item.line_amount,
            }
            for item in order.items.all().order_by("position", "id")
        ],
        "coupon": coupon,
        "amounts": {
            "subtotal": order.subtotal,
            "discount_amount": order.discount_amount,
            "discounted_subtotal": order.discounted_subtotal,
            "shipping_fee": order.shipping_fee,
            "tax_amount": order.tax_amount,
            "total": order.total,
        },
        "shipping_address": {
            "recipient_name": address.recipient_name,
            "postal_code": address.postal_code,
            "prefecture_code": address.prefecture_code,
            "prefecture_name": codes.PREFECTURES.get(address.prefecture_code),
            "address1": address.address1,
            "address2": address.address2,
            "phone_number": address.phone_number,
        },
        "can_pay": order.status == codes.ORDER_CREATED,
        "can_cancel": order.status in (codes.ORDER_CREATED, codes.ORDER_PAID),
    }


# trace: FR-033, NFR-SC-24
def buyer_order_detail(order: Order) -> dict:
    """FR-033: payment records and the actor's user id are not returned to buyers (MSG-04, REF-23, REF-25)."""
    payload = _base(order)
    payload["status_history"] = [
        {
            "from_status": h.from_status,
            "to_status": h.to_status,
            "changed_at": clock.iso(h.changed_at),
            "actor_role": h.actor_role,
        }
        for h in order.status_history.all().order_by("changed_at", "id")
    ]
    return payload


# trace: FR-042
def admin_order_detail(order: Order) -> dict:
    """FR-042 注文詳細照会（管理者）."""
    payload = _base(order)
    payload["status_history"] = [
        {
            "from_status": h.from_status,
            "to_status": h.to_status,
            "changed_at": clock.iso(h.changed_at),
            "actor_role": h.actor_role,
            "actor_user_id": h.actor_id,
        }
        for h in order.status_history.all().order_by("changed_at", "id")
    ]
    buyer = order.buyer
    payload["buyer"] = {"user_id": buyer.pk, "email": buyer.email, "name": buyer.name}
    payload["payments"] = [
        {
            "result": p.result,
            "amount": p.amount,
            "transaction_ref": p.transaction_ref,
            "processed_at": clock.iso(p.processed_at),
        }
        for p in order.payments.all().order_by("processed_at", "id")
    ]
    payload["can_ship"] = order.status == codes.ORDER_PAID
    payload["can_deliver"] = order.status == codes.ORDER_SHIPPED
    return payload
