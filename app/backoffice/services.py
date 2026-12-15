# trace: FR-040, FR-041, FR-042, DR-002, DR-006, DR-010, NFR-PF-08
"""Administrator queries: stock unit list (FR-040), order search (FR-041) and order detail (FR-042)."""

import re
from datetime import date, datetime, time, timedelta

from django.db.models import Sum

from catalog.models import StockUnit, Supplier
from core import clock, codes, jsonlog
from core.db import codepoint_order
from core.pagination import paginate
from core.validation import Errors, in_db_range, is_blank, parse_int, parse_page, strip_text
from orders import presenters
from orders.models import Order
from orders.services import admin_order

STOCK_PAGE_SIZE = 50
ORDER_PAGE_SIZE = 20
LOW_STOCK_THRESHOLD = 5
ORDER_NUMBER_PATTERN = re.compile(r"PO-[0-9]{8}")
DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


# trace: FR-040, DR-002
def supplier_choices() -> list[dict]:
    """All suppliers ordered by supplier code (SCR-101-IN03, REF-04)."""
    return [
        {"supplier_id": s.pk, "code": s.code, "name": s.name}
        for s in Supplier.objects.order_by(codepoint_order("code"), "id")
    ]


# trace: FR-040
def validate_stock_unit_search(sku_raw, product_name_raw, supplier_id_raw, low_stock_raw, page_raw) -> dict:
    errors = Errors()
    sku = strip_text(sku_raw)
    if len(sku) > 32:
        errors.add("sku", "SKUは32文字以内で入力してください。")
    product_name = strip_text(product_name_raw)
    if len(product_name) > 100:
        errors.add("product_name", "商品名は100文字以内で入力してください。")
    supplier_id = None
    if not is_blank(supplier_id_raw):
        supplier_id = parse_int(supplier_id_raw)
        if supplier_id is None or not in_db_range(supplier_id) or not Supplier.objects.filter(pk=supplier_id).exists():
            errors.add("supplier_id", "指定した仕入先は存在しません。")
            supplier_id = None
    low_stock_only = False
    low_text = strip_text(low_stock_raw).lower() if isinstance(low_stock_raw, str) else low_stock_raw
    if low_text in (None, ""):
        low_stock_only = False
    elif low_text in (True, "true"):
        low_stock_only = True
    elif low_text in (False, "false"):
        low_stock_only = False
    else:
        errors.add(
            "low_stock_only", "低在庫のみは「指定する（true）」「指定しない（false）」のいずれかを指定してください。"
        )
    page = parse_page(page_raw, errors)
    errors.raise_if_any()  # E-040-03
    return {
        "sku": sku,
        "product_name": product_name,
        "supplier_id": supplier_id,
        "low_stock_only": low_stock_only,
        "page": page,
    }


# trace: FR-040, NFR-PF-08
@jsonlog.logged_operation("admin.list_stock_units")
def list_stock_units(sku_raw=None, product_name_raw=None, supplier_id_raw=None, low_stock_raw=None, page_raw=None):
    """FR-040 在庫単位一覧照会: all stock units including unpublished products, SKU order, 50 per page."""
    params = validate_stock_unit_search(sku_raw, product_name_raw, supplier_id_raw, low_stock_raw, page_raw)
    queryset = StockUnit.objects.select_related("product", "supplier")
    if params["sku"]:
        queryset = queryset.filter(sku__istartswith=params["sku"])
    if params["product_name"]:
        queryset = queryset.filter(product__name__icontains=params["product_name"])
    if params["supplier_id"] is not None:
        queryset = queryset.filter(supplier_id=params["supplier_id"])
    if params["low_stock_only"]:
        queryset = queryset.filter(stock_quantity__lte=LOW_STOCK_THRESHOLD)
    queryset = queryset.order_by(codepoint_order("sku"), "id")
    units, meta = paginate(queryset, params["page"], STOCK_PAGE_SIZE)
    results = [
        {
            "stock_unit_id": u.pk,
            "sku": u.sku,
            "product_id": u.product_id,
            "product_code": u.product.code,
            "product_name": u.product.name,
            "spec_name": u.spec_name,
            "is_published": u.product.is_published,
            "supplier_name": u.supplier.name,
            "price": u.price,
            "stock_quantity": u.stock_quantity,
            "is_low_stock": u.stock_quantity <= LOW_STOCK_THRESHOLD,
        }
        for u in units
    ]
    return {"results": results, **meta}


# trace: FR-041
def _parse_date(raw, field_name: str, errors: Errors) -> date | None:
    text = strip_text(raw)
    if text == "":
        return None
    if not DATE_PATTERN.fullmatch(text):
        errors.add(field_name, "日付を正しく入力してください（例 2027-04-01）。")
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        errors.add(field_name, "日付を正しく入力してください（実在する日付を指定してください）。")
        return None


# trace: FR-041
def validate_order_search(order_number_raw, statuses_raw, from_raw, to_raw, email_raw, page_raw) -> dict:
    errors = Errors()
    order_number = strip_text(order_number_raw)
    if order_number and not ORDER_NUMBER_PATTERN.fullmatch(order_number):
        errors.add("order_number", "注文番号は「PO-」と数字8桁で入力してください。")
    statuses: list[str] = []
    values = statuses_raw if isinstance(statuses_raw, (list, tuple)) else ([statuses_raw] if statuses_raw else [])
    for value in values:
        text = strip_text(value)
        if text == "":
            continue
        if text not in codes.ORDER_STATUSES:
            if not errors.has("status"):
                errors.add(
                    "status",
                    "注文状態は注文受付・支払済・出荷済・配達完了・キャンセル済のいずれかを指定してください。",
                )
            continue
        if text not in statuses:
            statuses.append(text)
    ordered_from = _parse_date(from_raw, "ordered_from", errors)
    ordered_to = _parse_date(to_raw, "ordered_to", errors)
    if ordered_from and ordered_to and ordered_from > ordered_to:
        errors.add("ordered_from", "注文日（開始）には注文日（終了）以前の日付を指定してください。")
    email = strip_text(email_raw)
    if len(email) > 254:
        errors.add("buyer_email", "購入者のメールアドレスは254文字以内で入力してください。")
    page = parse_page(page_raw, errors)
    errors.raise_if_any()  # E-041-03
    return {
        "order_number": order_number,
        "statuses": statuses,
        "ordered_from": ordered_from,
        "ordered_to": ordered_to,
        "buyer_email": email,
        "page": page,
    }


# trace: FR-041, NFR-PF-08
@jsonlog.logged_operation("admin.search_orders")
def search_orders(order_number_raw=None, statuses_raw=None, from_raw=None, to_raw=None, email_raw=None, page_raw=None):
    """FR-041 注文一覧検索（管理者）: all buyers' orders, newest first, 20 per page. Dates are JST days."""
    params = validate_order_search(order_number_raw, statuses_raw, from_raw, to_raw, email_raw, page_raw)
    queryset = Order.objects.select_related("buyer").annotate(total_quantity=Sum("items__quantity"))
    if params["order_number"]:
        queryset = queryset.filter(order_number=params["order_number"])
    if params["statuses"]:
        queryset = queryset.filter(status__in=params["statuses"])
    if params["ordered_from"]:
        start = datetime.combine(params["ordered_from"], time.min, tzinfo=clock.JST)
        queryset = queryset.filter(ordered_at__gte=start)
    if params["ordered_to"]:
        end = datetime.combine(params["ordered_to"] + timedelta(days=1), time.min, tzinfo=clock.JST)
        queryset = queryset.filter(ordered_at__lt=end)
    if params["buyer_email"]:
        queryset = queryset.filter(buyer__email__icontains=params["buyer_email"])
    queryset = queryset.order_by("-ordered_at", "-order_number")
    orders, meta = paginate(queryset, params["page"], ORDER_PAGE_SIZE)
    results = [
        {
            "order_id": o.pk,
            "order_number": o.order_number,
            "ordered_at": clock.iso(o.ordered_at),
            "buyer_email": o.buyer.email,
            "buyer_name": o.buyer.name,
            "status": o.status,
            "total": o.total,
            "total_quantity": o.total_quantity or 0,
        }
        for o in orders
    ]
    return {"results": results, **meta}


# trace: FR-042
@jsonlog.logged_operation("admin.order_detail")
def order_detail(order_id_raw) -> dict:
    """FR-042 注文詳細照会（管理者）."""
    return presenters.admin_order_detail(admin_order(order_id_raw))
