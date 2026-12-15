# trace: FR-060, DR-001, DR-002, DR-003, DR-004, DR-005, DR-006, DR-007, DR-015, NFR-OM-04, NFR-OM-13
# trace: NFR-SC-01, NFR-SC-06, NFR-SC-23, NFR-EN-04, NFR-SC-16
"""FR-060 初期データ一括投入 (initial data load).

Definition file format (chosen here, IH: "設計で定める記載形式"): one UTF-8 JSON object with the optional lists
``users``, ``suppliers``, ``categories``, ``products``, ``stock_units`` and ``coupons``. Rows reference each other by
business keys (e-mail address, supplier code, category code, product code, SKU, coupon code).

Behaviour:
- Every row of every list is validated (value range, uniqueness, references, category depth / cycles) and all
  violations are reported with data name, row number, item name and reason - never the item value (E-060-04/05).
- Nothing is deleted or registered when there is any violation, even with the reset option (NFR-OM-13).
- With the reset option every table except the audit log is cleared before loading (NFR-OM-04, UPD-33).
- One audit log record (event initial_data_load, no user, no request id) is written for success and failure.
"""

import json
import re
from dataclasses import dataclass, field
from datetime import datetime

from django.contrib.auth.hashers import make_password
from django.contrib.sessions.models import Session
from django.db import connection, transaction

from accounts.models import ApiToken, AuditLog, User
from accounts.services import email_problems, name_problems, normalize_email, password_problems
from cart.models import Cart, CartItem, Coupon
from catalog.models import Category, Product, ProductCategory, StockUnit, Supplier
from core import clock, codes, jsonlog
from core.validation import parse_int
from orders.models import (
    Order,
    OrderItem,
    OrderNumberCounter,
    OrderStatusHistory,
    PaymentRecord,
    ShippingAddress,
)

SECTIONS = ("users", "suppliers", "categories", "products", "stock_units", "coupons")
SECTION_LABELS = {
    "users": "利用者",
    "suppliers": "仕入先",
    "categories": "商品分類",
    "products": "商品",
    "stock_units": "在庫単位",
    "coupons": "クーポン",
}
COUNT_LABELS = (
    ("users", "利用者"),
    ("suppliers", "仕入先"),
    ("categories", "商品分類"),
    ("products", "商品"),
    ("product_categories", "商品分類所属"),
    ("stock_units", "在庫単位"),
    ("coupons", "クーポン"),
)
FIELDS = {
    "users": {"email": "メールアドレス", "password": "パスワード", "name": "氏名", "role": "利用者区分"},
    "suppliers": {"code": "仕入先コード", "name": "仕入先名"},
    "categories": {"code": "分類コード", "name": "分類名", "parent_code": "親分類コード", "display_order": "表示順"},
    "products": {
        "code": "商品コード",
        "name": "商品名",
        "description": "商品説明",
        "is_published": "公開状態",
        "category_codes": "所属分類コード",
        "registered_at": "登録日時",
    },
    "stock_units": {
        "sku": "SKU",
        "product_code": "商品コード",
        "supplier_code": "仕入先コード",
        "spec_name": "規格名",
        "price": "税抜価格",
        "stock_quantity": "在庫数量",
    },
    "coupons": {
        "code": "クーポンコード",
        "name": "表示名",
        "discount_type": "割引方式",
        "discount_value": "割引値",
        "min_purchase_amount": "最低購入金額",
        "valid_from": "有効開始日時",
        "valid_to": "有効終了日時",
    },
}
UPPER_CODE = re.compile(r"[A-Z0-9-]+")
LOWER_CODE = re.compile(r"[a-z0-9-]+")
ROLE_VALUES = {
    "buyer": codes.ROLE_BUYER,
    "admin": codes.ROLE_ADMIN,
    "購入者": codes.ROLE_BUYER,
    "管理者": codes.ROLE_ADMIN,
}
DISCOUNT_VALUES = {
    "fixed": codes.DISCOUNT_FIXED,
    "percentage": codes.DISCOUNT_PERCENTAGE,
    "定額": codes.DISCOUNT_FIXED,
    "定率": codes.DISCOUNT_PERCENTAGE,
}
PUBLISHED_VALUES = {True: True, False: False, "公開": True, "非公開": False}
REASON_MISSING = "必須項目が欠落している"
REASON_RANGE = "値域外"
REASON_NUMBER = "数値として解釈できない"
REASON_DATETIME = "日時として解釈できない"
REASON_PUBLISHED = "公開状態として解釈できない"
REASON_UNKNOWN_FIELD = "定義されていない項目"
REASON_DUP_FILE = "定義ファイル内で重複"
REASON_DUP_EXISTING = "既存データと重複"
ADVISORY_LOCK_KEY = 6060
MSG_ENCODING = "定義ファイルを解釈できません（文字コードの誤り：UTF-8で作成してください）。"
MSG_NOT_JSON = "定義ファイルを解釈できません（記載形式の誤り：JSONとして解釈できません）。"
MSG_NOT_OBJECT = "定義ファイルを解釈できません（記載形式の誤り：最上位はオブジェクトです）。"
MSG_UNKNOWN_SECTION = "定義ファイルを解釈できません（記載形式の誤り：定義されていないデータ名があります）。"
MSG_NOT_ROWS = "定義ファイルを解釈できません（記載形式の誤り：各データは行オブジェクトの配列です）。"


# trace: FR-060, NFR-OM-13
class LoadFailure(Exception):
    """A failure that ends the load without any data change (E-060-01 .. E-060-06)."""

    def __init__(self, error_id: str, reason: str, violations: list | None = None):
        super().__init__(error_id)
        self.error_id = error_id
        self.reason = reason
        self.violations = violations or []


# trace: FR-060
@dataclass
class Violation:
    data: str
    row: int
    item: str
    reason: str
    kind: str  # "value" (E-060-04) or "integrity" (E-060-05)

    def text(self) -> str:
        return f"データ名={self.data}, 行番号={self.row}, 項目名={self.item}, 理由={self.reason}"


# trace: FR-060
@dataclass
class Prepared:
    rows: dict = field(default_factory=dict)
    violations: list = field(default_factory=list)

    def add(self, section: str, row: int, item_key: str, reason: str, kind: str = "value") -> None:
        item = FIELDS[section].get(item_key, item_key)
        self.violations.append(Violation(SECTION_LABELS[section], row, item, reason, kind))


# trace: FR-060, NFR-EN-04
def read_definition(path: str) -> dict:
    """E-060-02 (missing / unreadable) and E-060-03 (not UTF-8 / malformed) checks."""
    try:
        with open(path, "rb") as handle:
            raw = handle.read()
    except OSError as exc:
        raise LoadFailure("E-060-02", f"定義ファイルが見つからない、または読み込めません（指定: {path}）。") from exc
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise LoadFailure("E-060-03", MSG_ENCODING) from exc
    try:
        document = json.loads(text)
    except ValueError as exc:
        raise LoadFailure("E-060-03", MSG_NOT_JSON) from exc
    if not isinstance(document, dict):
        raise LoadFailure("E-060-03", MSG_NOT_OBJECT)
    unknown = [key for key in document if key not in SECTIONS]
    if unknown:
        raise LoadFailure("E-060-03", MSG_UNKNOWN_SECTION)
    for section in SECTIONS:
        rows = document.get(section, [])
        if rows is None:
            document[section] = []
            continue
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise LoadFailure("E-060-03", MSG_NOT_ROWS)
    return document


# trace: FR-060
def _text(row: dict, key: str) -> str | None:
    value = row.get(key)
    if value is None:
        return None
    if isinstance(value, (dict, list, bool)):
        return None
    return str(value).strip()


# trace: FR-060
def _required_text(prep, section, index, row, key, max_len, pattern=None) -> str | None:
    value = row.get(key)
    if value is None or (isinstance(value, str) and value.strip() == ""):
        prep.add(section, index, key, REASON_MISSING)
        return None
    text = _text(row, key)
    if text is None or len(text) > max_len or (pattern is not None and not pattern.fullmatch(text)):
        prep.add(section, index, key, REASON_RANGE)
        return None
    return text


# trace: FR-060
def _int_value(prep, section, index, row, key, low, high, default=None, required=True):
    value = row.get(key)
    if value is None or (isinstance(value, str) and value.strip() == ""):
        if required:
            prep.add(section, index, key, REASON_MISSING)
        return default
    number = parse_int(value)
    if number is None:
        prep.add(section, index, key, REASON_NUMBER)
        return None
    if number < low or number > high:
        prep.add(section, index, key, REASON_RANGE)
        return None
    return number


# trace: FR-060, NFR-EN-04
def _datetime_value(prep, section, index, row, key, required=True, default=None):
    value = row.get(key)
    if value is None or (isinstance(value, str) and value.strip() == ""):
        if required:
            prep.add(section, index, key, REASON_MISSING)
        return default
    try:
        parsed = datetime.fromisoformat(str(value).strip())
    except ValueError:
        prep.add(section, index, key, REASON_DATETIME)
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=clock.JST)
    return clock.truncate(parsed.astimezone(clock.JST))


# trace: FR-060
def _check_unknown(prep, section, index, row) -> None:
    for key in row:
        if key not in FIELDS[section]:
            prep.add(section, index, key, REASON_UNKNOWN_FIELD)


# trace: FR-060, DR-001, NFR-SC-16
def _prepare_users(prep, rows) -> None:
    result = []
    for index, row in enumerate(rows, start=1):
        _check_unknown(prep, "users", index, row)
        raw_email = row.get("email")
        email = normalize_email(raw_email) if isinstance(raw_email, str) else ""
        if raw_email is None or email == "":
            prep.add("users", index, "email", REASON_MISSING)
            email = None
        elif email_problems(email):
            prep.add("users", index, "email", REASON_RANGE)
            email = None
        password = row.get("password")
        if password is None or password == "":
            prep.add("users", index, "password", REASON_MISSING)
            password = None
        elif not isinstance(password, str) or password_problems(password, email or ""):
            prep.add("users", index, "password", "パスワードの条件を満たさない")
            password = None
        name = _text(row, "name")
        if row.get("name") is None or name == "":
            prep.add("users", index, "name", REASON_MISSING)
            name = None
        elif name is None or name_problems(name):
            prep.add("users", index, "name", REASON_RANGE)
            name = None
        role_raw = _text(row, "role")
        role = ROLE_VALUES.get(role_raw) if role_raw else None
        if not role_raw:
            prep.add("users", index, "role", REASON_MISSING)
        elif role is None:
            prep.add("users", index, "role", REASON_RANGE)
        result.append({"row": index, "email": email, "password": password, "name": name, "role": role})
    prep.rows["users"] = result


# trace: FR-060, DR-002
def _prepare_suppliers(prep, rows) -> None:
    result = []
    for index, row in enumerate(rows, start=1):
        _check_unknown(prep, "suppliers", index, row)
        code = _required_text(prep, "suppliers", index, row, "code", 20, UPPER_CODE)
        name = _required_text(prep, "suppliers", index, row, "name", 100)
        result.append({"row": index, "code": code, "name": name})
    prep.rows["suppliers"] = result


# trace: FR-060, DR-003
def _prepare_categories(prep, rows) -> None:
    result = []
    for index, row in enumerate(rows, start=1):
        _check_unknown(prep, "categories", index, row)
        code = _required_text(prep, "categories", index, row, "code", 30, LOWER_CODE)
        name = _required_text(prep, "categories", index, row, "name", 50)
        parent_code = _text(row, "parent_code") or None
        if row.get("parent_code") is not None and not isinstance(row.get("parent_code"), str):
            prep.add("categories", index, "parent_code", REASON_RANGE)
            parent_code = None
        order = _int_value(prep, "categories", index, row, "display_order", 0, 999, default=0, required=False)
        result.append({"row": index, "code": code, "name": name, "parent_code": parent_code, "display_order": order})
    prep.rows["categories"] = result


# trace: FR-060, DR-004, DR-005
def _prepare_products(prep, rows, started_at) -> None:
    result = []
    for index, row in enumerate(rows, start=1):
        _check_unknown(prep, "products", index, row)
        code = _required_text(prep, "products", index, row, "code", 20, UPPER_CODE)
        name = _required_text(prep, "products", index, row, "name", 100)
        description = ""
        if row.get("description") is not None:
            description = _text(row, "description")
            if description is None or len(description) > 2000:
                prep.add("products", index, "description", REASON_RANGE)
                description = ""
        published = True
        if "is_published" in row and row.get("is_published") is not None:
            raw = row.get("is_published")
            key = raw.strip() if isinstance(raw, str) else raw
            if isinstance(key, (bool, str)) and key in PUBLISHED_VALUES:
                published = PUBLISHED_VALUES[key]
            else:
                prep.add("products", index, "is_published", REASON_PUBLISHED)
        category_codes = []
        raw_codes = row.get("category_codes")
        if raw_codes is not None:
            if not isinstance(raw_codes, list) or not all(isinstance(c, str) for c in raw_codes):
                prep.add("products", index, "category_codes", REASON_RANGE)
            else:
                category_codes = [c.strip() for c in raw_codes]
        registered_at = _datetime_value(
            prep, "products", index, row, "registered_at", required=False, default=started_at
        )
        result.append(
            {
                "row": index,
                "code": code,
                "name": name,
                "description": description,
                "is_published": published,
                "category_codes": category_codes,
                "registered_at": registered_at,
            }
        )
    prep.rows["products"] = result


# trace: FR-060, DR-006
def _prepare_stock_units(prep, rows) -> None:
    result = []
    for index, row in enumerate(rows, start=1):
        _check_unknown(prep, "stock_units", index, row)
        sku = _required_text(prep, "stock_units", index, row, "sku", 32, UPPER_CODE)
        product_code = _required_text(prep, "stock_units", index, row, "product_code", 20)
        supplier_code = _required_text(prep, "stock_units", index, row, "supplier_code", 20)
        spec_name = _required_text(prep, "stock_units", index, row, "spec_name", 50)
        price = _int_value(prep, "stock_units", index, row, "price", 0, 9_999_999)
        quantity = _int_value(prep, "stock_units", index, row, "stock_quantity", 0, 99_999)
        result.append(
            {
                "row": index,
                "sku": sku,
                "product_code": product_code,
                "supplier_code": supplier_code,
                "spec_name": spec_name,
                "price": price,
                "stock_quantity": quantity,
            }
        )
    prep.rows["stock_units"] = result


# trace: FR-060, DR-007
def _prepare_coupons(prep, rows) -> None:
    result = []
    for index, row in enumerate(rows, start=1):
        _check_unknown(prep, "coupons", index, row)
        code = _required_text(prep, "coupons", index, row, "code", 20, UPPER_CODE)
        name = _required_text(prep, "coupons", index, row, "name", 50)
        type_raw = _text(row, "discount_type")
        discount_type = DISCOUNT_VALUES.get(type_raw) if type_raw else None
        if not type_raw:
            prep.add("coupons", index, "discount_type", REASON_MISSING)
        elif discount_type is None:
            prep.add("coupons", index, "discount_type", REASON_RANGE)
        high = 100 if discount_type == codes.DISCOUNT_PERCENTAGE else 9_999_999
        value = _int_value(prep, "coupons", index, row, "discount_value", 1, high)
        minimum = _int_value(
            prep, "coupons", index, row, "min_purchase_amount", 0, 9_999_999, default=0, required=False
        )
        valid_from = _datetime_value(prep, "coupons", index, row, "valid_from")
        valid_to = _datetime_value(prep, "coupons", index, row, "valid_to")
        if valid_from is not None and valid_to is not None and valid_from > valid_to:
            prep.violations.append(
                Violation("クーポン", index, "有効開始日時・有効終了日時", "有効開始日時が有効終了日時より後", "value")
            )
        result.append(
            {
                "row": index,
                "code": code,
                "name": name,
                "discount_type": discount_type,
                "discount_value": value,
                "min_purchase_amount": minimum,
                "valid_from": valid_from,
                "valid_to": valid_to,
            }
        )
    prep.rows["coupons"] = result


# trace: FR-060
def _check_unique(prep, section, key, rows, existing: set) -> None:
    seen = set()
    for row in rows:
        value = row.get(key)
        if value is None:
            continue
        if value in seen:
            prep.add(section, row["row"], key, REASON_DUP_FILE, "integrity")
            continue
        seen.add(value)
        if value in existing:
            prep.add(section, row["row"], key, REASON_DUP_EXISTING, "integrity")


# trace: FR-060, DR-003, DR-005, DR-006
def _check_integrity(prep, reset: bool) -> None:
    """Uniqueness, references and category tree checks (E-060-05)."""
    rows = prep.rows

    def existing(model, attr):
        return set() if reset else set(model.objects.values_list(attr, flat=True))

    _check_unique(prep, "users", "email", rows["users"], existing(User, "email"))
    _check_unique(prep, "suppliers", "code", rows["suppliers"], existing(Supplier, "code"))
    _check_unique(prep, "categories", "code", rows["categories"], existing(Category, "code"))
    _check_unique(prep, "products", "code", rows["products"], existing(Product, "code"))
    _check_unique(prep, "stock_units", "sku", rows["stock_units"], existing(StockUnit, "sku"))
    _check_unique(prep, "coupons", "code", rows["coupons"], existing(Coupon, "code"))

    # category tree: parents from the file (and existing categories when not resetting)
    existing_categories = {} if reset else {c.code: c for c in Category.objects.all()}
    file_categories = {}
    for row in rows["categories"]:
        if row["code"] is not None and row["code"] not in file_categories:
            file_categories[row["code"]] = row
    for row in rows["categories"]:
        parent = row["parent_code"]
        if parent is not None and parent not in file_categories and parent not in existing_categories:
            prep.add("categories", row["row"], "parent_code", "参照先の商品分類が存在しない", "integrity")
            row["depth"] = None
            continue
        row["depth"] = _category_depth(row, file_categories, existing_categories)
        if row["depth"] == "cycle":
            prep.add("categories", row["row"], "parent_code", "親分類が循環している", "integrity")
        elif row["depth"] is not None and row["depth"] > 3:
            prep.add("categories", row["row"], "parent_code", "階層が3階層を超える", "integrity")
    # sibling name uniqueness (file rows + existing categories)
    sibling_names = {}
    if not reset:
        for c in existing_categories.values():
            parent_code = c.parent.code if c.parent_id else None
            sibling_names.setdefault((parent_code, c.name), "existing")
    for row in rows["categories"]:
        if row["name"] is None:
            continue
        key = (row["parent_code"], row["name"])
        if key in sibling_names:
            prep.add("categories", row["row"], "name", "同じ親分類の中で分類名が重複", "integrity")
        else:
            sibling_names[key] = row["row"]

    known_categories = set(file_categories) | set(existing_categories)
    for row in rows["products"]:
        seen = set()
        for code in row["category_codes"]:
            if code in seen:
                prep.add("products", row["row"], "category_codes", "同じ商品で所属分類が重複", "integrity")
                continue
            seen.add(code)
            if code not in known_categories:
                prep.add("products", row["row"], "category_codes", "参照先の商品分類が存在しない", "integrity")

    known_products = {r["code"] for r in rows["products"] if r["code"]} | existing(Product, "code")
    known_suppliers = {r["code"] for r in rows["suppliers"] if r["code"]} | existing(Supplier, "code")
    for row in rows["stock_units"]:
        if row["product_code"] is not None and row["product_code"] not in known_products:
            prep.add("stock_units", row["row"], "product_code", "参照先の商品が存在しない", "integrity")
        if row["supplier_code"] is not None and row["supplier_code"] not in known_suppliers:
            prep.add("stock_units", row["row"], "supplier_code", "参照先の仕入先が存在しない", "integrity")


# trace: FR-060, DR-003
def _category_depth(row, file_categories: dict, existing_categories: dict):
    depth = 1
    visited = {row["code"]}
    parent = row["parent_code"]
    while parent is not None:
        depth += 1
        if parent in visited or depth > 10:
            return "cycle"
        visited.add(parent)
        if parent in file_categories:
            parent = file_categories[parent]["parent_code"]
        elif parent in existing_categories:
            return depth - 1 + existing_categories[parent].depth
        else:
            return None
    return depth


# trace: FR-060, NFR-OM-04, NFR-SC-23
def _delete_all_except_audit_log() -> None:
    """UPD-33: delete every business table (DR-001 .. DR-014) and login states; audit logs are kept."""
    PaymentRecord.objects.all().delete()
    ShippingAddress.objects.all().delete()
    OrderItem.objects.all().delete()
    OrderStatusHistory.objects.all().delete()
    Order.objects.all().delete()
    OrderNumberCounter.objects.all().delete()
    CartItem.objects.all().delete()
    Cart.objects.all().delete()
    ProductCategory.objects.all().delete()
    StockUnit.objects.all().delete()
    Product.objects.all().delete()
    Category.objects.update(parent=None)
    Category.objects.all().delete()
    Supplier.objects.all().delete()
    Coupon.objects.all().delete()
    ApiToken.objects.all().delete()
    Session.objects.all().delete()
    User.objects.all().delete()


# trace: FR-060, DR-001, DR-002, DR-003, DR-004, DR-005, DR-006, DR-007, NFR-SC-01
def _register(prep, started_at) -> dict:
    """Register all rows in file order (CMN-39). Returns the counts per data."""
    rows = prep.rows
    for row in rows["users"]:
        User.objects.create(
            email=row["email"],
            password=make_password(row["password"]),
            name=row["name"],
            role=row["role"],
            registered_at=started_at,
        )
    for row in rows["suppliers"]:
        Supplier.objects.create(code=row["code"], name=row["name"])
    categories = {c.code: c for c in Category.objects.all()}
    created_categories = []
    for row in rows["categories"]:
        category = Category.objects.create(
            code=row["code"], name=row["name"], parent=None, depth=row["depth"], display_order=row["display_order"]
        )
        categories[row["code"]] = category
        created_categories.append((category, row["parent_code"]))
    for category, parent_code in created_categories:
        if parent_code is not None:
            category.parent = categories[parent_code]
            category.save(update_fields=["parent"])
    products = {p.code: p for p in Product.objects.all()}
    membership_count = 0
    for row in rows["products"]:
        product = Product.objects.create(
            code=row["code"],
            name=row["name"],
            description=row["description"],
            is_published=row["is_published"],
            registered_at=row["registered_at"],
        )
        products[row["code"]] = product
        for code in row["category_codes"]:
            ProductCategory.objects.create(product=product, category=categories[code])
            membership_count += 1
    all_suppliers = {s.code: s for s in Supplier.objects.all()}
    for row in rows["stock_units"]:
        StockUnit.objects.create(
            product=products[row["product_code"]],
            supplier=all_suppliers[row["supplier_code"]],
            sku=row["sku"],
            spec_name=row["spec_name"],
            price=row["price"],
            stock_quantity=row["stock_quantity"],
            updated_at=started_at,
        )
    for row in rows["coupons"]:
        Coupon.objects.create(
            code=row["code"],
            name=row["name"],
            discount_type=row["discount_type"],
            discount_value=row["discount_value"],
            min_purchase_amount=row["min_purchase_amount"],
            valid_from=row["valid_from"],
            valid_to=row["valid_to"],
        )
    return {
        "users": len(rows["users"]),
        "suppliers": len(rows["suppliers"]),
        "categories": len(rows["categories"]),
        "products": len(rows["products"]),
        "product_categories": membership_count,
        "stock_units": len(rows["stock_units"]),
        "coupons": len(rows["coupons"]),
    }


# trace: FR-060
def counts_text(counts: dict) -> str:
    return ", ".join(f"{label}={counts.get(key, 0)}" for key, label in COUNT_LABELS)


# trace: FR-060, DR-015, NFR-SC-23
def record_audit(result: str, counts: dict, occurred_at) -> None:
    """One audit record per execution; no user and no request identifier (DQ-37)."""
    AuditLog.objects.create(
        occurred_at=occurred_at,
        event_type=codes.AUDIT_INITIAL_DATA_LOAD,
        user_id=None,
        result=result,
        detail=counts_text(counts),
        request_id=None,
    )


# trace: FR-060, NFR-OM-04, NFR-OM-13
def load(document: dict, reset: bool, started_at) -> dict:
    """Validate and register in one transaction. Raises LoadFailure (E-060-04/05) without changing data."""
    with transaction.atomic():
        if connection.vendor == "postgresql":
            with connection.cursor() as cursor:  # serialise concurrent loads (FR-060 6.26.9)
                cursor.execute("SELECT pg_advisory_xact_lock(%s)", [ADVISORY_LOCK_KEY])
        prep = Prepared()
        _prepare_users(prep, document.get("users", []))
        _prepare_suppliers(prep, document.get("suppliers", []))
        _prepare_categories(prep, document.get("categories", []))
        _prepare_products(prep, document.get("products", []), started_at)
        _prepare_stock_units(prep, document.get("stock_units", []))
        _prepare_coupons(prep, document.get("coupons", []))
        _check_integrity(prep, reset)
        if prep.violations:
            value_errors = any(v.kind == "value" for v in prep.violations)
            error_id = "E-060-04" if value_errors else "E-060-05"
            raise LoadFailure(error_id, f"定義ファイルに違反があります（{len(prep.violations)}件）。", prep.violations)
        if reset:
            _delete_all_except_audit_log()
        counts = _register(prep, started_at)
        record_audit(codes.AUDIT_SUCCESS, counts, started_at)
    jsonlog.job_log("initial_data_load", "success", counts=counts, reset=reset)
    return counts
