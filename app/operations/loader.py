# trace: FR-060, NFR-OM-04, NFR-OM-13, DR-001, DR-002, DR-003, DR-004
# trace: DR-005, DR-006, DR-007, NFR-SC-15
"""Initial data load (FR-060).

Definition file format (chosen for this release; UTF-8 JSON, BOM
allowed)::

    {
      "users": [{"email", "password", "name",
                 "role": "buyer"|"admin"}],
      "suppliers": [{"code", "name"}],
      "categories": [{"code", "name", "parent_code"?,
                      "display_order"?}],
      "products": [{"code", "name", "description"?,
                    "visibility"?: "public"|"private",
                    "category_codes"?: [...],
                    "registered_at"?: ISO 8601 (JST when no offset)}],
      "skus": [{"sku", "product_code", "supplier_code", "spec_name",
                "price", "stock_quantity"}],
      "coupons": [{"code", "name", "discount_type": "fixed"|"percent",
                   "discount_value", "min_purchase_amount"?,
                   "valid_from", "valid_to"}]
    }

Any section may be omitted (0 rows). Rows are numbered from 1 per data
kind in file order. All value, uniqueness and reference violations are
collected before anything is changed; with one or more violations
nothing is deleted or registered. The load itself (optional reset +
registration + audit log) is one transaction. Violation reports contain
data name, row, item and reason only - never the values.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from django.contrib.sessions.models import Session
from django.db import connection, transaction

from accounts.models import ApiToken, Role, User
from accounts.validators import email_error, name_error, normalize_email, password_error
from cart.models import Cart, CartItem
from catalog.models import Category, Coupon, DiscountType, Product, ProductCategory, Sku, Supplier
from core import clock
from core.text import int_from_json_literal, parse_int, strip_ws
from orders.models import Order, OrderItem, OrderStatusHistory, PaymentRecord, ShippingAddress

DATASETS = (
    ("users", "利用者"),
    ("suppliers", "仕入先"),
    ("categories", "商品分類"),
    ("products", "商品"),
    ("skus", "在庫単位"),
    ("coupons", "クーポン"),
)
DATASET_LABELS = dict(DATASETS)
COUNT_KEYS = (
    "users",
    "suppliers",
    "categories",
    "products",
    "product_categories",
    "skus",
    "coupons",
)
COUNT_LABELS = {
    "users": "利用者", "suppliers": "仕入先", "categories": "商品分類", "products": "商品",
    "product_categories": "商品分類所属", "skus": "在庫単位", "coupons": "クーポン",
}
FIELDS = {
    "users": {
        "email": "メールアドレス",
        "password": "パスワード",
        "name": "氏名",
        "role": "利用者区分",
    },
    "suppliers": {"code": "仕入先コード", "name": "仕入先名"},
    "categories": {
        "code": "分類コード",
        "name": "分類名",
        "parent_code": "親分類",
        "display_order": "表示順",
    },
    "products": {
        "code": "商品コード",
        "name": "商品名",
        "description": "商品説明",
        "visibility": "公開状態",
        "category_codes": "所属分類",
        "registered_at": "登録日時",
    },
    "skus": {
        "sku": "SKU",
        "product_code": "商品",
        "supplier_code": "仕入先",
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
MAX_DEPTH = 3
ADVISORY_LOCK_KEY = 60060


# trace: FR-060
@dataclass
class Violation:
    dataset: str
    row: int
    item: str
    reason: str
    kind: str  # "value" (E-060-04) or "integrity" (E-060-05)

    def describe(self) -> str:
        return f"{DATASET_LABELS[self.dataset]} {self.row}行目 {self.item}：{self.reason}"


# trace: FR-060
@dataclass
class LoadError(Exception):
    """kind: arguments (E-060-01) / not_found (E-060-02) / encoding,
    format (E-060-03) / violations (E-060-04, E-060-05) / system
    (E-060-06).
    """

    kind: str
    message: str
    violations: list[Violation] = field(default_factory=list)


# trace: FR-060
def empty_counts() -> dict:
    return {key: 0 for key in COUNT_KEYS}


# trace: FR-060
def read_definition(path: str) -> dict:
    """Steps 2-3: read and parse the file (E-060-02 / E-060-03)."""
    try:
        raw = Path(path).read_bytes()
    except OSError:
        raise LoadError(
            "not_found",
            f"定義ファイルが見つからないか、読み込めません（指定された定義ファイル：{path}）。",
        ) from None
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise LoadError(
            "encoding",
            "定義ファイルを解釈できません（文字コードの誤り：UTF-8 で作成してください）。",
        ) from None
    try:
        # NFR-SC-04: integer literals beyond the digit limit saturate
        # (range error E-060-04, never a crash).
        document = json.loads(text, parse_int=int_from_json_literal)
    except (json.JSONDecodeError, RecursionError):
        # NFR-SC-04: a too deeply nested (even if syntactically valid)
        # file is a format error (E-060-03).
        raise LoadError(
            "format", "定義ファイルを解釈できません（記載形式の誤り：JSON として読み込めません）。"
        ) from None
    if not isinstance(document, dict):
        raise LoadError(
            "format",
            "定義ファイルを解釈できません（記載形式の誤り：最上位はオブジェクトで記載してください）。",
        )
    unknown = [key for key in document if key not in DATASET_LABELS]
    if unknown:
        raise LoadError(
            "format",
            "定義ファイルを解釈できません（記載形式の誤り：定義されていないデータの種類があります）。",
        )
    for key, _label in DATASETS:
        rows = document.get(key, [])
        if rows is None:
            document[key] = []
            continue
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise LoadError(
                "format",
                "定義ファイルを解釈できません（記載形式の誤り：各データは行（オブジェクト）の配列で記載してください）。",
            )
        document[key] = rows
    return document


# trace: FR-060
class _RowReader:
    """Step 4/5 helpers: trims strings (except passwords) and records
    value violations.
    """

    def __init__(self, dataset: str, row_no: int, row: dict, violations: list[Violation]):
        self.dataset = dataset
        self.row_no = row_no
        self.row = row
        self.violations = violations
        self.labels = FIELDS[dataset]
        for key in row:
            if key not in self.labels:
                self.fail(key, "定義されていない項目です。", item=key)

    def fail(self, key: str, reason: str, item: str | None = None) -> None:
        self.violations.append(
            Violation(self.dataset, self.row_no, item or self.labels[key], reason, "value")
        )

    def text(self, key: str, required: bool, min_len: int, max_len: int, pattern=None,
             pattern_reason: str = "", strip: bool = True) -> str | None:
        value = self.row.get(key)
        if value is None:
            if required:
                self.fail(key, "必須項目が指定されていません。")
            return None
        if not isinstance(value, str):
            self.fail(key, "文字列で指定してください。")
            return None
        if strip:
            value = strip_ws(value)
        if value == "" and required and min_len > 0:
            self.fail(key, "必須項目が指定されていません。")
            return None
        if len(value) < min_len or len(value) > max_len:
            self.fail(key, f"{min_len}文字以上{max_len}文字以下で指定してください。")
            return None
        if pattern is not None and not pattern.fullmatch(value):
            self.fail(key, pattern_reason)
            return None
        return value

    def integer(
        self, key: str, required: bool, minimum: int, maximum: int, default: int | None = None
    ) -> int | None:
        value = self.row.get(key)
        if value is None or (isinstance(value, str) and strip_ws(value) == ""):
            if required:
                self.fail(key, "必須項目が指定されていません。")
            return default
        number = parse_int(value)
        if number is None:
            self.fail(key, "整数として解釈できません。")
            return None
        if number < minimum or number > maximum:
            self.fail(key, f"{minimum:,}以上{maximum:,}以下の整数で指定してください。")
            return None
        return number

    def choice(self, key: str, required: bool, choices: dict, default=None):
        value = self.row.get(key)
        if value is None or (isinstance(value, str) and strip_ws(value) == ""):
            if required:
                self.fail(key, "必須項目が指定されていません。")
            return default
        if not isinstance(value, str) or strip_ws(value) not in choices:
            self.fail(key, "指定できる値（" + "・".join(choices) + "）のいずれでもありません。")
            return None
        return choices[strip_ws(value)]

    def datetime(self, key: str, required: bool, default=None):
        value = self.row.get(key)
        if value is None or (isinstance(value, str) and strip_ws(value) == ""):
            if required:
                self.fail(key, "必須項目が指定されていません。")
            return default
        parsed = clock.parse_datetime_jst(strip_ws(value)) if isinstance(value, str) else None
        if parsed is None:
            self.fail(key, "日時として解釈できません（例：2027-04-01T10:00:00+09:00）。")
            return None
        return parsed.replace(microsecond=0)


# trace: FR-060, NFR-SC-15
class InitialDataLoader:
    def __init__(self, document: dict, reset: bool, loaded_at=None):
        self.document = document
        self.reset = reset
        self.loaded_at = loaded_at or clock.now()
        self.violations: list[Violation] = []
        self.rows: dict[str, list[dict | None]] = {}

    # -- Step 5: value ranges
    # -------------------------------------------------
    def _check_values(self) -> None:
        v = self.violations
        users = []
        for no, row in enumerate(self.document["users"], 1):
            r = _RowReader("users", no, row, v)
            email = None
            raw_email = row.get("email")
            if raw_email is None:
                r.fail("email", "必須項目が指定されていません。")
            elif not isinstance(raw_email, str):
                r.fail("email", "文字列で指定してください。")
            else:
                email = normalize_email(raw_email)
                reason = email_error(email)
                if reason:
                    r.fail("email", reason)
                    email = None
            password = row.get("password")
            if password is None:
                r.fail("password", "必須項目が指定されていません。")
                password = None
            elif not isinstance(password, str):
                r.fail("password", "文字列で指定してください。")
                password = None
            else:
                reason = password_error(
                    password, normalize_email(raw_email) if isinstance(raw_email, str) else None
                )
                if reason:
                    r.fail("password", reason)
                    password = None
            name = None
            raw_name = row.get("name")
            if raw_name is None:
                r.fail("name", "必須項目が指定されていません。")
            elif not isinstance(raw_name, str):
                r.fail("name", "文字列で指定してください。")
            else:
                name = strip_ws(raw_name)
                reason = name_error(name)
                if reason:
                    r.fail("name", reason)
                    name = None
            role = r.choice("role", True, {"buyer": Role.BUYER, "admin": Role.ADMIN})
            users.append({"email": email, "password": password, "name": name, "role": role})
        self.rows["users"] = users

        suppliers = []
        for no, row in enumerate(self.document["suppliers"], 1):
            r = _RowReader("suppliers", no, row, v)
            suppliers.append(
                {
                    "code": r.text(
                        "code",
                        True,
                        1,
                        20,
                        UPPER_CODE,
                        "英大文字・数字・ハイフンのみで指定してください。",
                    ),
                    "name": r.text("name", True, 1, 100),
                }
            )
        self.rows["suppliers"] = suppliers

        categories = []
        for no, row in enumerate(self.document["categories"], 1):
            r = _RowReader("categories", no, row, v)
            parent = r.text("parent_code", False, 0, 30)
            categories.append(
                {
                    "code": r.text(
                        "code",
                        True,
                        1,
                        30,
                        LOWER_CODE,
                        "英小文字・数字・ハイフンのみで指定してください。",
                    ),
                    "name": r.text("name", True, 1, 50),
                    "parent_code": parent or None,
                    "parent_invalid": "parent_code" in row
                    and row.get("parent_code") is not None
                    and parent is None,
                    "display_order": r.integer("display_order", False, 0, 999, default=0),
                }
            )
        self.rows["categories"] = categories

        products = []
        for no, row in enumerate(self.document["products"], 1):
            r = _RowReader("products", no, row, v)
            raw_codes = row.get("category_codes")
            codes: list[str] | None = []
            if raw_codes is not None:
                if not isinstance(raw_codes, list) or not all(
                    isinstance(c, str) for c in raw_codes
                ):
                    r.fail("category_codes", "分類コードの配列で指定してください。")
                    codes = None
                else:
                    codes = [strip_ws(c) for c in raw_codes]
            description = r.text("description", False, 0, 2000)
            products.append(
                {
                    "code": r.text(
                        "code",
                        True,
                        1,
                        20,
                        UPPER_CODE,
                        "英大文字・数字・ハイフンのみで指定してください。",
                    ),
                    "name": r.text("name", True, 1, 100),
                    "description": description
                    if description is not None
                    else ("" if row.get("description") is None else None),
                    "is_published": r.choice(
                        "visibility", False, {"public": True, "private": False}, default=True
                    ),
                    "category_codes": codes,
                    "registered_at": r.datetime("registered_at", False, default=self.loaded_at),
                }
            )
        self.rows["products"] = products

        skus = []
        for no, row in enumerate(self.document["skus"], 1):
            r = _RowReader("skus", no, row, v)
            skus.append(
                {
                    "sku": r.text(
                        "sku",
                        True,
                        1,
                        32,
                        UPPER_CODE,
                        "英大文字・数字・ハイフンのみで指定してください。",
                    ),
                    "product_code": r.text("product_code", True, 1, 20),
                    "supplier_code": r.text("supplier_code", True, 1, 20),
                    "spec_name": r.text("spec_name", True, 1, 50),
                    "price": r.integer("price", True, 0, 9_999_999),
                    "stock_quantity": r.integer("stock_quantity", True, 0, 99_999),
                }
            )
        self.rows["skus"] = skus

        coupons = []
        for no, row in enumerate(self.document["coupons"], 1):
            r = _RowReader("coupons", no, row, v)
            discount_type = r.choice(
                "discount_type",
                True,
                {"fixed": DiscountType.FIXED, "percent": DiscountType.PERCENT},
            )
            value = None
            if discount_type == DiscountType.FIXED:
                value = r.integer("discount_value", True, 1, 9_999_999)
            elif discount_type == DiscountType.PERCENT:
                value = r.integer("discount_value", True, 1, 100)
            else:
                value = r.integer("discount_value", True, 1, 9_999_999)
            valid_from = r.datetime("valid_from", True)
            valid_to = r.datetime("valid_to", True)
            if valid_from is not None and valid_to is not None and valid_from > valid_to:
                r.fail("valid_from", "有効開始日時は有効終了日時以前の日時を指定してください。")
            coupons.append(
                {
                    "code": r.text(
                        "code",
                        True,
                        1,
                        20,
                        UPPER_CODE,
                        "英大文字・数字・ハイフンのみで指定してください。",
                    ),
                    "name": r.text("name", True, 1, 50),
                    "discount_type": discount_type,
                    "discount_value": value,
                    "min_purchase_amount": r.integer(
                        "min_purchase_amount", False, 0, 9_999_999, default=0
                    ),
                    "valid_from": valid_from,
                    "valid_to": valid_to,
                }
            )
        self.rows["coupons"] = coupons

    # -- Step 6/7: uniqueness, references and hierarchy
    # -----------------------
    def _integrity(self, dataset: str, row: int, key: str, reason: str) -> None:
        self.violations.append(Violation(dataset, row, FIELDS[dataset][key], reason, "integrity"))

    def _unique(self, dataset: str, key: str, existing: set[str]) -> set[str]:
        seen: set[str] = set()
        for no, row in enumerate(self.rows[dataset], 1):
            value = row.get(key)
            if value is None:
                continue
            if value in seen:
                self._integrity(dataset, no, key, "定義ファイル内で重複しています。")
            elif value in existing:
                self._integrity(dataset, no, key, "登録済みのデータと重複しています。")
            seen.add(value)
        return seen

    def _check_integrity(self) -> None:
        keep_existing = not self.reset

        def existing(model, field_name):
            return (
                set(model.objects.values_list(field_name, flat=True)) if keep_existing else set()
            )

        self._unique("users", "email", existing(User, "email"))
        supplier_codes = self._unique("suppliers", "code", existing(Supplier, "code"))
        db_categories = {c.code: c for c in Category.objects.all()} if keep_existing else {}
        category_codes = self._unique("categories", "code", set(db_categories))
        product_codes = self._unique("products", "code", existing(Product, "code"))
        self._unique("skus", "sku", existing(Sku, "sku"))
        self._unique("coupons", "code", existing(Coupon, "code"))
        db_supplier_codes = existing(Supplier, "code")
        db_product_codes = existing(Product, "code")

        # Category parents, hierarchy depth and cycles.
        file_categories = {}
        for row in self.rows["categories"]:
            if row["code"] is not None and row["code"] not in file_categories:
                file_categories[row["code"]] = row
        for no, row in enumerate(self.rows["categories"], 1):
            parent = row["parent_code"]
            if row["parent_invalid"] or parent is None:
                continue
            if parent not in file_categories and parent not in db_categories:
                self._integrity(
                    "categories", no, "parent_code", "参照先の分類コードが存在しません。"
                )
        depth_cache: dict[str, int | None] = {}

        def depth_of(code: str, trail: tuple[str, ...]) -> int | None:
            if code in depth_cache:
                return depth_cache[code]
            if code in trail:
                return None  # cycle
            if code in file_categories:
                parent = file_categories[code]["parent_code"]
                if parent is None:
                    result = 1
                elif parent not in file_categories and parent not in db_categories:
                    result = -1  # missing parent, already reported
                else:
                    parent_depth = depth_of(parent, trail + (code,))
                    result = (
                        None
                        if parent_depth is None
                        else (-1 if parent_depth == -1 else parent_depth + 1)
                    )
            elif code in db_categories:
                result = db_categories[code].depth
            else:
                result = -1
            depth_cache[code] = result
            return result

        for no, row in enumerate(self.rows["categories"], 1):
            if row["code"] is None or file_categories.get(row["code"]) is not row:
                continue
            depth = depth_of(row["code"], ())
            if depth is None:
                self._integrity(
                    "categories",
                    no,
                    "parent_code",
                    "親分類をたどって最上位の分類に到達しません（循環しています）。",
                )
            elif depth > MAX_DEPTH:
                self._integrity(
                    "categories",
                    no,
                    "parent_code",
                    "商品分類の階層が4階層目以降になります（最大3階層）。",
                )
            row["depth"] = depth

        # Category name unique within the same parent (file + registered
        # data).
        db_names: set[tuple[str | None, str]] = set()
        if keep_existing:
            for cat in db_categories.values():
                parent_code = cat.parent.code if cat.parent_id else None
                db_names.add((parent_code, cat.name))
        seen_names: set[tuple[str | None, str]] = set()
        for no, row in enumerate(self.rows["categories"], 1):
            if row["name"] is None or row["parent_invalid"]:
                continue
            key = (row["parent_code"], row["name"])
            if key in seen_names:
                self._integrity(
                    "categories", no, "name", "同じ親分類の中で分類名が重複しています。"
                )
            elif key in db_names:
                self._integrity(
                    "categories",
                    no,
                    "name",
                    "同じ親分類を持つ登録済みの分類と分類名が重複しています。",
                )
            seen_names.add(key)

        # Product category memberships.
        for no, row in enumerate(self.rows["products"], 1):
            codes = row["category_codes"]
            if not codes:
                continue
            seen: set[str] = set()
            for code in codes:
                if code in seen:
                    self._integrity(
                        "products",
                        no,
                        "category_codes",
                        "同じ分類コードが重複して指定されています。",
                    )
                    continue
                seen.add(code)
                if code not in category_codes and code not in db_categories:
                    self._integrity(
                        "products", no, "category_codes", "参照先の分類コードが存在しません。"
                    )

        # SKU references.
        for no, row in enumerate(self.rows["skus"], 1):
            if row["product_code"] is not None and row["product_code"] not in product_codes \
                    and row["product_code"] not in db_product_codes:
                self._integrity("skus", no, "product_code", "参照先の商品コードが存在しません。")
            if row["supplier_code"] is not None and row["supplier_code"] not in supplier_codes \
                    and row["supplier_code"] not in db_supplier_codes:
                self._integrity(
                    "skus", no, "supplier_code", "参照先の仕入先コードが存在しません。"
                )

    def validate(self) -> None:
        self._check_values()
        self._check_integrity()
        if self.violations:
            value_errors = any(item.kind == "value" for item in self.violations)
            integrity_errors = any(item.kind == "integrity" for item in self.violations)
            kinds = []
            if value_errors:
                kinds.append("値域の違反")
            if integrity_errors:
                kinds.append("一意性・参照整合性の違反")
            raise LoadError(
                "violations",
                "定義ファイルに" + "と".join(kinds) + "があります。",
                list(self.violations),
            )

    # -- Step 9/10: delete and register
    # --------------------------------------
    def _delete_all(self) -> None:
        for model in (
            OrderStatusHistory,
            PaymentRecord,
            ShippingAddress,
            OrderItem,
            Order,
            CartItem,
            Cart,
            ApiToken,
            Session,
            ProductCategory,
            Sku,
            Product,
        ):
            model.objects.all().delete()
        for depth in (3, 2, 1):
            Category.objects.filter(depth=depth).delete()
        for model in (Supplier, Coupon, User):
            model.objects.all().delete()

    def _register(self) -> dict:
        counts = empty_counts()
        now = self.loaded_at
        for row in self.rows["users"]:
            User.objects.create_user(
                row["email"], row["password"], row["name"], row["role"], registered_at=now
            )
            counts["users"] += 1
        suppliers = {}
        for row in self.rows["suppliers"]:
            suppliers[row["code"]] = Supplier.objects.create(code=row["code"], name=row["name"])
            counts["suppliers"] += 1
        categories = {c.code: c for c in Category.objects.all()}
        pending = list(self.rows["categories"])
        while (
            pending
        ):  # parents before children; the file order is kept among the rows that can be created
            remaining = []
            for row in pending:
                parent = categories.get(row["parent_code"]) if row["parent_code"] else None
                if row["parent_code"] and parent is None:
                    remaining.append(row)
                    continue
                categories[row["code"]] = Category.objects.create(
                    code=row["code"],
                    name=row["name"],
                    parent=parent,
                    depth=1 if parent is None else parent.depth + 1,
                    display_order=row["display_order"],
                )
                counts["categories"] += 1
            if len(remaining) == len(pending):
                raise RuntimeError("category hierarchy could not be resolved")
            pending = remaining
        products = {}
        for row in self.rows["products"]:
            product = Product.objects.create(
                code=row["code"],
                name=row["name"],
                description=row["description"],
                is_published=row["is_published"],
                registered_at=row["registered_at"],
            )
            products[row["code"]] = product
            counts["products"] += 1
            for code in row["category_codes"] or []:
                ProductCategory.objects.create(product=product, category=categories[code])
                counts["product_categories"] += 1
        for row in self.rows["skus"]:
            product = products.get(row["product_code"]) or Product.objects.get(
                code=row["product_code"]
            )
            supplier = suppliers.get(row["supplier_code"]) or Supplier.objects.get(
                code=row["supplier_code"]
            )
            Sku.objects.create(
                sku=row["sku"],
                product=product,
                supplier=supplier,
                spec_name=row["spec_name"],
                price=row["price"],
                stock_quantity=row["stock_quantity"],
                updated_at=now,
            )
            counts["skus"] += 1
        for row in self.rows["coupons"]:
            Coupon.objects.create(
                code=row["code"],
                name=row["name"],
                discount_type=row["discount_type"],
                discount_value=row["discount_value"],
                min_purchase_amount=row["min_purchase_amount"],
                valid_from=row["valid_from"],
                valid_to=row["valid_to"],
            )
            counts["coupons"] += 1
        return counts

    def load(self, on_success) -> dict:
        """Validate and load in one transaction; on_success(counts)
        writes the success audit entry.
        """
        with transaction.atomic():
            if connection.vendor == "postgresql":
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_advisory_xact_lock(%s)", [ADVISORY_LOCK_KEY])
            self.validate()
            if self.reset:
                self._delete_all()
            counts = self._register()
            on_success(counts)
        return counts


# trace: FR-060
def counts_detail(counts: dict) -> str:
    return json.dumps(counts, ensure_ascii=False, separators=(",", ":"))
