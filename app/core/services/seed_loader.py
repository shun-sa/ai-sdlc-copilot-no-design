# trace: FR-060, NFR-OM-04, NFR-SC-01, NFR-SC-04, NFR-SC-06, NFR-SC-16
"""Initial data bulk load (FR-060).

Validates the whole definition file first: if a single row violates a value
range, a uniqueness rule or a referential rule, nothing is deleted and nothing
is inserted. Violations are reported as data name / row number / field /
reason, never with the value itself, so that passwords and personal data stay
out of the result (E-060-04, E-060-05, NFR-SC-06).
"""

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from django.db import transaction
from django.utils import timezone

from core import constants
from core.models import (
    ApiToken,
    Cart,
    CartItem,
    Category,
    Coupon,
    Order,
    OrderItem,
    OrderNumberSequence,
    OrderStatusHistory,
    PaymentRecord,
    Product,
    ProductCategory,
    ShippingAddress,
    Sku,
    Supplier,
    User,
)
from core.services.accounts import normalize_email, validate_email_value, validate_password_value
from core.services.common import in_numeric_range, is_ascii_digits, trim

DATA_KEYS = ("users", "suppliers", "categories", "products", "skus", "coupons")
DATA_LABELS = {
    "users": "利用者",
    "suppliers": "仕入先",
    "categories": "商品分類",
    "products": "商品",
    "product_categories": "商品分類所属",
    "skus": "在庫単位",
    "coupons": "クーポン",
}

_UPPER_CODE = re.compile(r"^[A-Z0-9-]+$")
_LOWER_CODE = re.compile(r"^[a-z0-9-]+$")


# trace: FR-060
@dataclass(frozen=True)
class Violation:
    """One rule violation found in the definition file."""

    data: str
    row: int
    field: str
    reason: str

    def as_text(self) -> str:
        return f"{DATA_LABELS.get(self.data, self.data)} 行{self.row} {self.field}: {self.reason}"


# trace: FR-060
@dataclass
class LoadResult:
    """Outcome of one bulk load run."""

    succeeded: bool
    counts: dict[str, int] = field(default_factory=dict)
    violations: list[Violation] = field(default_factory=list)

    def counts_text(self) -> str:
        return ", ".join(f"{DATA_LABELS[key]}={self.counts.get(key, 0)}" for key in DATA_LABELS)


# trace: FR-060
def parse_datetime_value(value: Any) -> datetime | None:
    """Parse an ISO 8601 date-time; a value without offset is JST."""
    text = trim(value)
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed)
    return parsed.replace(microsecond=0)


# trace: FR-060
def parse_int_value(value: Any) -> int | None:
    """Half width ASCII digits within the accepted width, so a malformed or
    oversized value is a定義ファイル違反 (E-060-04) instead of a system error
    (E-060-06)."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value if in_numeric_range(value) else None
    text = trim(value)
    if not is_ascii_digits(text):
        return None
    return int(text)


# trace: FR-060
def parse_bool_value(value: Any, default: bool) -> bool | None:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        return value
    text = trim(value).lower()
    if text in {"true", "公開"}:
        return True
    if text in {"false", "非公開"}:
        return False
    return None


# trace: FR-060
def rows_of(data: dict[str, Any], key: str) -> list[dict[str, Any]]:
    rows = data.get(key) or []
    if not isinstance(rows, list):
        return []
    return [row if isinstance(row, dict) else {} for row in rows]


# trace: FR-060, NFR-SC-01, NFR-SC-16
def validate_users(rows: list[dict[str, Any]], reset: bool) -> tuple[list[Violation], list[dict]]:
    violations: list[Violation] = []
    prepared: list[dict] = []
    seen: set[str] = set()
    existing = set() if reset else set(User.objects.values_list("email", flat=True))

    for index, row in enumerate(rows, start=1):
        email = normalize_email(row.get("email"))
        password = row.get("password") if isinstance(row.get("password"), str) else ""
        name = trim(row.get("name"))
        role = trim(row.get("role"))

        reason = validate_email_value(email)
        if reason:
            violations.append(Violation("users", index, "email", reason))
        reason = validate_password_value(password, email)
        if reason:
            violations.append(Violation("users", index, "password", reason))
        if not name or len(name) > 50:
            violations.append(Violation("users", index, "name", "1文字以上50文字以下で指定してください。"))
        if role not in constants.UserRole.values:
            violations.append(Violation("users", index, "role", "buyer または admin を指定してください。"))

        if email:
            if email in seen or email in existing:
                violations.append(Violation("users", index, "email", "メールアドレスが重複しています。"))
            else:
                seen.add(email)
        prepared.append({"email": email, "password": password, "name": name, "role": role})
    return violations, prepared


# trace: FR-060
def validate_suppliers(
    rows: list[dict[str, Any]], reset: bool
) -> tuple[list[Violation], list[dict]]:
    violations: list[Violation] = []
    prepared: list[dict] = []
    seen: set[str] = set()
    existing = set() if reset else set(Supplier.objects.values_list("supplier_code", flat=True))

    for index, row in enumerate(rows, start=1):
        code = trim(row.get("supplier_code"))
        name = trim(row.get("supplier_name"))
        if not code or len(code) > 20 or not _UPPER_CODE.match(code):
            violations.append(
                Violation("suppliers", index, "supplier_code", "半角英大文字・数字・ハイフンで20文字以下で指定してください。")
            )
        elif code in seen or code in existing:
            violations.append(Violation("suppliers", index, "supplier_code", "仕入先コードが重複しています。"))
        else:
            seen.add(code)
        if not name or len(name) > 100:
            violations.append(
                Violation("suppliers", index, "supplier_name", "1文字以上100文字以下で指定してください。")
            )
        prepared.append({"supplier_code": code, "supplier_name": name})
    return violations, prepared


# trace: FR-060
def validate_categories(
    rows: list[dict[str, Any]], reset: bool
) -> tuple[list[Violation], list[dict]]:
    violations: list[Violation] = []
    prepared: list[dict] = []
    seen: set[str] = set()
    existing_codes = set() if reset else set(Category.objects.values_list("category_code", flat=True))
    existing_parent_of: dict[str, str | None] = {}
    existing_names: set[tuple[str, str]] = set()
    if not reset:
        for category in Category.objects.select_related("parent"):
            parent_code = category.parent.category_code if category.parent else ""
            existing_parent_of[category.category_code] = parent_code
            existing_names.add((parent_code, category.category_name))

    file_parent_of: dict[str, str] = {}
    names_in_file: set[tuple[str, str]] = set()

    for index, row in enumerate(rows, start=1):
        code = trim(row.get("category_code"))
        name = trim(row.get("category_name"))
        parent_code = trim(row.get("parent_category_code"))
        sort_order = parse_int_value(row.get("sort_order")) if row.get("sort_order") not in (None, "") else 0

        if not code or len(code) > 30 or not _LOWER_CODE.match(code):
            violations.append(
                Violation("categories", index, "category_code", "半角英小文字・数字・ハイフンで30文字以下で指定してください。")
            )
        elif code in seen or code in existing_codes:
            violations.append(Violation("categories", index, "category_code", "分類コードが重複しています。"))
        else:
            seen.add(code)
            file_parent_of[code] = parent_code

        if not name or len(name) > 50:
            violations.append(
                Violation("categories", index, "category_name", "1文字以上50文字以下で指定してください。")
            )
        elif (parent_code, name) in names_in_file or (parent_code, name) in existing_names:
            violations.append(
                Violation("categories", index, "category_name", "同じ親分類の中で分類名が重複しています。")
            )
        else:
            names_in_file.add((parent_code, name))

        if sort_order is None or sort_order < 0 or sort_order > 999:
            violations.append(Violation("categories", index, "sort_order", "0以上999以下の整数で指定してください。"))
            sort_order = 0

        prepared.append(
            {
                "category_code": code,
                "category_name": name,
                "parent_category_code": parent_code,
                "sort_order": sort_order,
                "row": index,
            }
        )

    known_parents = dict(existing_parent_of)
    known_parents.update(file_parent_of)
    for item in prepared:
        parent_code = item["parent_category_code"]
        if parent_code and parent_code not in known_parents:
            violations.append(
                Violation("categories", item["row"], "parent_category_code", "親の分類コードが存在しません。")
            )
            continue
        depth = 1
        visited = {item["category_code"]}
        cursor = parent_code
        while cursor:
            if cursor in visited:
                violations.append(
                    Violation("categories", item["row"], "parent_category_code", "親子関係が循環しています。")
                )
                depth = 0
                break
            visited.add(cursor)
            depth += 1
            cursor = known_parents.get(cursor) or ""
        if depth > 3:
            violations.append(
                Violation("categories", item["row"], "parent_category_code", "商品分類は3階層までです。")
            )
        item["depth"] = depth
    return violations, prepared


# trace: FR-060
def validate_products(
    rows: list[dict[str, Any]],
    reset: bool,
    category_codes_in_file: set[str],
    at: datetime,
) -> tuple[list[Violation], list[dict]]:
    violations: list[Violation] = []
    prepared: list[dict] = []
    seen: set[str] = set()
    existing = set() if reset else set(Product.objects.values_list("product_code", flat=True))
    known_categories = category_codes_in_file | (
        set() if reset else set(Category.objects.values_list("category_code", flat=True))
    )

    for index, row in enumerate(rows, start=1):
        code = trim(row.get("product_code"))
        name = trim(row.get("product_name"))
        description = trim(row.get("description"))
        is_published = parse_bool_value(row.get("is_published"), True)
        category_codes = row.get("category_codes") or []
        registered_at = at if row.get("registered_at") in (None, "") else parse_datetime_value(row.get("registered_at"))

        if not code or len(code) > 20 or not _UPPER_CODE.match(code):
            violations.append(
                Violation("products", index, "product_code", "半角英大文字・数字・ハイフンで20文字以下で指定してください。")
            )
        elif code in seen or code in existing:
            violations.append(Violation("products", index, "product_code", "商品コードが重複しています。"))
        else:
            seen.add(code)

        if not name or len(name) > 100:
            violations.append(Violation("products", index, "product_name", "1文字以上100文字以下で指定してください。"))
        if len(description) > 2000:
            violations.append(Violation("products", index, "description", "2000文字以下で指定してください。"))
        if is_published is None:
            violations.append(Violation("products", index, "is_published", "true または false を指定してください。"))
            is_published = True
        if registered_at is None:
            violations.append(Violation("products", index, "registered_at", "日時として解釈できません。"))
            registered_at = at

        if not isinstance(category_codes, list):
            violations.append(Violation("products", index, "category_codes", "分類コードの配列で指定してください。"))
            category_codes = []
        normalized_categories: list[str] = []
        for category_code in category_codes:
            category_code = trim(category_code)
            if category_code in normalized_categories:
                violations.append(Violation("products", index, "category_codes", "同じ分類コードが重複しています。"))
                continue
            if category_code not in known_categories:
                violations.append(Violation("products", index, "category_codes", "分類コードが存在しません。"))
                continue
            normalized_categories.append(category_code)

        prepared.append(
            {
                "product_code": code,
                "product_name": name,
                "description": description,
                "is_published": is_published,
                "registered_at": registered_at,
                "category_codes": normalized_categories,
            }
        )
    return violations, prepared


# trace: FR-060
def validate_skus(
    rows: list[dict[str, Any]],
    reset: bool,
    product_codes_in_file: set[str],
    supplier_codes_in_file: set[str],
) -> tuple[list[Violation], list[dict]]:
    violations: list[Violation] = []
    prepared: list[dict] = []
    seen: set[str] = set()
    existing = set() if reset else set(Sku.objects.values_list("sku", flat=True))
    known_products = product_codes_in_file | (
        set() if reset else set(Product.objects.values_list("product_code", flat=True))
    )
    known_suppliers = supplier_codes_in_file | (
        set() if reset else set(Supplier.objects.values_list("supplier_code", flat=True))
    )

    for index, row in enumerate(rows, start=1):
        code = trim(row.get("sku"))
        product_code = trim(row.get("product_code"))
        supplier_code = trim(row.get("supplier_code"))
        variant_name = trim(row.get("variant_name"))
        price = parse_int_value(row.get("price"))
        stock_quantity = parse_int_value(row.get("stock_quantity"))

        if not code or len(code) > 32 or not _UPPER_CODE.match(code):
            violations.append(
                Violation("skus", index, "sku", "半角英大文字・数字・ハイフンで32文字以下で指定してください。")
            )
        elif code in seen or code in existing:
            violations.append(Violation("skus", index, "sku", "SKUが重複しています。"))
        else:
            seen.add(code)

        if product_code not in known_products:
            violations.append(Violation("skus", index, "product_code", "商品コードが存在しません。"))
        if supplier_code not in known_suppliers:
            violations.append(Violation("skus", index, "supplier_code", "仕入先コードが存在しません。"))
        if not variant_name or len(variant_name) > 50:
            violations.append(Violation("skus", index, "variant_name", "1文字以上50文字以下で指定してください。"))
        if price is None or price < 0 or price > 9_999_999:
            violations.append(Violation("skus", index, "price", "0以上9,999,999以下の整数で指定してください。"))
            price = 0
        if stock_quantity is None or stock_quantity < 0 or stock_quantity > 99_999:
            violations.append(Violation("skus", index, "stock_quantity", "0以上99,999以下の整数で指定してください。"))
            stock_quantity = 0

        prepared.append(
            {
                "sku": code,
                "product_code": product_code,
                "supplier_code": supplier_code,
                "variant_name": variant_name,
                "price": price,
                "stock_quantity": stock_quantity,
            }
        )
    return violations, prepared


# trace: FR-060
def validate_coupons(
    rows: list[dict[str, Any]], reset: bool
) -> tuple[list[Violation], list[dict]]:
    violations: list[Violation] = []
    prepared: list[dict] = []
    seen: set[str] = set()
    existing = set() if reset else set(Coupon.objects.values_list("coupon_code", flat=True))

    for index, row in enumerate(rows, start=1):
        code = trim(row.get("coupon_code"))
        name = trim(row.get("coupon_name"))
        discount_type = trim(row.get("discount_type"))
        discount_value = parse_int_value(row.get("discount_value"))
        min_purchase_amount = (
            0 if row.get("min_purchase_amount") in (None, "") else parse_int_value(row.get("min_purchase_amount"))
        )
        valid_from = parse_datetime_value(row.get("valid_from"))
        valid_to = parse_datetime_value(row.get("valid_to"))

        if not code or len(code) > 20 or not _UPPER_CODE.match(code):
            violations.append(
                Violation("coupons", index, "coupon_code", "半角英大文字・数字・ハイフンで20文字以下で指定してください。")
            )
        elif code in seen or code in existing:
            violations.append(Violation("coupons", index, "coupon_code", "クーポンコードが重複しています。"))
        else:
            seen.add(code)

        if not name or len(name) > 50:
            violations.append(Violation("coupons", index, "coupon_name", "1文字以上50文字以下で指定してください。"))
        if discount_type not in constants.DiscountType.values:
            violations.append(Violation("coupons", index, "discount_type", "fixed または rate を指定してください。"))
        elif discount_type == constants.DiscountType.RATE:
            if discount_value is None or discount_value < 1 or discount_value > 100:
                violations.append(Violation("coupons", index, "discount_value", "定率は1以上100以下で指定してください。"))
        elif discount_value is None or discount_value < 1 or discount_value > 9_999_999:
            violations.append(
                Violation("coupons", index, "discount_value", "定額は1以上9,999,999以下で指定してください。")
            )
        if min_purchase_amount is None or min_purchase_amount < 0 or min_purchase_amount > 9_999_999:
            violations.append(
                Violation("coupons", index, "min_purchase_amount", "0以上9,999,999以下の整数で指定してください。")
            )
            min_purchase_amount = 0
        if valid_from is None:
            violations.append(Violation("coupons", index, "valid_from", "日時として解釈できません。"))
        if valid_to is None:
            violations.append(Violation("coupons", index, "valid_to", "日時として解釈できません。"))
        if valid_from and valid_to and valid_from > valid_to:
            violations.append(Violation("coupons", index, "valid_from", "有効開始日時が有効終了日時より後です。"))

        prepared.append(
            {
                "coupon_code": code,
                "coupon_name": name,
                "discount_type": discount_type,
                "discount_value": discount_value or 0,
                "min_purchase_amount": min_purchase_amount,
                "valid_from": valid_from,
                "valid_to": valid_to,
            }
        )
    return violations, prepared


# trace: FR-060
def delete_all_except_audit_log() -> None:
    """UPD-33: delete every datum except the audit log (verification only)."""
    OrderStatusHistory.objects.all().delete()
    PaymentRecord.objects.all().delete()
    ShippingAddress.objects.all().delete()
    OrderItem.objects.all().delete()
    Order.objects.all().delete()
    OrderNumberSequence.objects.all().delete()
    CartItem.objects.all().delete()
    Cart.objects.all().delete()
    Coupon.objects.all().delete()
    Sku.objects.all().delete()
    ProductCategory.objects.all().delete()
    Product.objects.all().delete()
    # Detach the self reference first: Category.parent is PROTECT, so a single
    # bulk delete would be refused while children still point at their parent.
    Category.objects.update(parent=None)
    Category.objects.all().delete()
    Supplier.objects.all().delete()
    ApiToken.objects.all().delete()
    User.objects.all().delete()


# trace: FR-060, NFR-OM-04
def load(data: dict[str, Any], *, reset: bool, at: datetime) -> LoadResult:
    """Validate and, when the file is free of violations, store every row."""
    users_rows = rows_of(data, "users")
    suppliers_rows = rows_of(data, "suppliers")
    categories_rows = rows_of(data, "categories")
    products_rows = rows_of(data, "products")
    skus_rows = rows_of(data, "skus")
    coupons_rows = rows_of(data, "coupons")

    violations: list[Violation] = []
    user_violations, users = validate_users(users_rows, reset)
    supplier_violations, suppliers = validate_suppliers(suppliers_rows, reset)
    category_violations, categories = validate_categories(categories_rows, reset)
    product_violations, products = validate_products(
        products_rows, reset, {item["category_code"] for item in categories}, at
    )
    sku_violations, skus = validate_skus(
        skus_rows,
        reset,
        {item["product_code"] for item in products},
        {item["supplier_code"] for item in suppliers},
    )
    coupon_violations, coupons = validate_coupons(coupons_rows, reset)
    violations.extend(user_violations)
    violations.extend(supplier_violations)
    violations.extend(category_violations)
    violations.extend(product_violations)
    violations.extend(sku_violations)
    violations.extend(coupon_violations)

    if violations:
        return LoadResult(succeeded=False, counts=dict.fromkeys(DATA_LABELS, 0), violations=violations)

    with transaction.atomic():
        if reset:
            delete_all_except_audit_log()

        for row in users:
            user = User(
                email=row["email"], name=row["name"], role=row["role"], created_at=at
            )
            user.set_password(row["password"])
            user.save()

        for row in suppliers:
            Supplier.objects.create(
                supplier_code=row["supplier_code"], supplier_name=row["supplier_name"]
            )

        category_by_code: dict[str, Category] = {}
        for row in categories:
            category_by_code[row["category_code"]] = Category.objects.create(
                category_code=row["category_code"],
                category_name=row["category_name"],
                sort_order=row["sort_order"],
                depth=row["depth"],
            )
        existing_by_code = {
            category.category_code: category
            for category in Category.objects.exclude(
                id__in=[item.id for item in category_by_code.values()]
            )
        }
        for row in categories:
            parent_code = row["parent_category_code"]
            if not parent_code:
                continue
            category = category_by_code[row["category_code"]]
            parent = category_by_code.get(parent_code) or existing_by_code.get(parent_code)
            category.parent = parent
            category.save(update_fields=["parent"])

        product_by_code: dict[str, Product] = {}
        product_category_count = 0
        for row in products:
            product = Product.objects.create(
                product_code=row["product_code"],
                product_name=row["product_name"],
                description=row["description"],
                is_published=row["is_published"],
                registered_at=row["registered_at"],
            )
            product_by_code[row["product_code"]] = product
            for category_code in row["category_codes"]:
                category = category_by_code.get(category_code) or Category.objects.get(
                    category_code=category_code
                )
                ProductCategory.objects.create(product=product, category=category)
                product_category_count += 1

        supplier_by_code = {
            supplier.supplier_code: supplier
            for supplier in Supplier.objects.filter(
                supplier_code__in=[row["supplier_code"] for row in skus]
            )
        }
        for row in skus:
            product = product_by_code.get(row["product_code"]) or Product.objects.get(
                product_code=row["product_code"]
            )
            Sku.objects.create(
                sku=row["sku"],
                product=product,
                supplier=supplier_by_code[row["supplier_code"]],
                variant_name=row["variant_name"],
                price=row["price"],
                stock_quantity=row["stock_quantity"],
                updated_at=at,
            )

        for row in coupons:
            Coupon.objects.create(
                coupon_code=row["coupon_code"],
                coupon_name=row["coupon_name"],
                discount_type=row["discount_type"],
                discount_value=row["discount_value"],
                min_purchase_amount=row["min_purchase_amount"],
                valid_from=row["valid_from"],
                valid_to=row["valid_to"],
            )

    return LoadResult(
        succeeded=True,
        counts={
            "users": len(users),
            "suppliers": len(suppliers),
            "categories": len(categories),
            "products": len(products),
            "product_categories": product_category_count,
            "skus": len(skus),
            "coupons": len(coupons),
        },
    )
