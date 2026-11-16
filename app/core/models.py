# trace: FR-001, FR-002, FR-003, FR-010, FR-011, FR-012, FR-020, FR-021, FR-022, FR-023, FR-024
# trace: FR-030, FR-031, FR-040, FR-041, FR-043, FR-060, NFR-SC-01, NFR-SC-08, NFR-SC-22
"""Persistent data model (D-01..D-15).

Field names follow the data requirements; English names are chosen by the
implementation because the requirement documents only define Japanese names.
Amounts are integer yen, timestamps are stored with time zone and handled in
JST (CMN-29, CMN-30).
"""

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models

from core import constants


# trace: FR-001, FR-002, FR-060
class UserManager(BaseUserManager):
    """Manager for D-01 利用者 (email is the natural key).

    Deliberately without ``create_user`` / ``create_superuser``: 利用者 is
    created in exactly two places in this release — FR-001 会員登録
    (``core.services.accounts.register_member``, 購入者のみ) and FR-060 初期
    データ一括投入 (``core.services.seed_loader.load``). Both normalise the
    whole address to lower case (CMN-01) and set 登録日時 (D-01), and
    administrators are provisioned only by FR-060 (NFR-SC-15); Django's
    generic creation helpers would bypass those rules, so they are not
    offered. ``use_in_migrations`` keeps the manager serialisable for the
    migration that defines the custom user model.
    """

    use_in_migrations = True

    def get_by_natural_key(self, username: str | None) -> "User":
        return self.get(email=username)


# trace: FR-001, FR-002, FR-060, NFR-SC-01
class User(AbstractBaseUser):
    """D-01 利用者.

    The password is stored as a salted one-way hash only (D-01-03, NFR-SC-01);
    the plain value is never persisted, returned or logged.
    """

    email = models.EmailField("メールアドレス", max_length=254, unique=True)
    name = models.CharField("氏名", max_length=50)
    role = models.CharField("利用者区分", max_length=16, choices=constants.UserRole.choices)
    created_at = models.DateTimeField("登録日時")

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    objects = UserManager()

    class Meta:
        db_table = "app_user"
        verbose_name = "利用者"

    def __str__(self) -> str:  # pragma: no cover - debugging helper
        return f"user:{self.pk}"

    @property
    def is_buyer(self) -> bool:
        return self.role == constants.UserRole.BUYER

    @property
    def is_admin_user(self) -> bool:
        return self.role == constants.UserRole.ADMIN


# trace: FR-002, FR-003, NFR-SC-08
class ApiToken(models.Model):
    """Web API login state (NFR-SC-08).

    Only the hash of the token is stored, so a database dump does not disclose
    usable login state. The raw value is returned once, at login time.
    """

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="api_tokens")
    token_hash = models.CharField(max_length=64, unique=True)
    issued_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "app_api_token"
        indexes = [models.Index(fields=["expires_at"])]


# trace: FR-040, FR-060
class Supplier(models.Model):
    """D-02 仕入先."""

    supplier_code = models.CharField("仕入先コード", max_length=20, unique=True)
    supplier_name = models.CharField("仕入先名", max_length=100)

    class Meta:
        db_table = "app_supplier"


# trace: FR-010, FR-060
class Category(models.Model):
    """D-03 商品分類 (tree of at most three levels)."""

    category_code = models.CharField("分類コード", max_length=30, unique=True)
    category_name = models.CharField("分類名", max_length=50)
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="children"
    )
    depth = models.PositiveSmallIntegerField("階層")
    sort_order = models.PositiveSmallIntegerField("表示順", default=0)

    class Meta:
        db_table = "app_category"
        constraints = [
            models.UniqueConstraint(
                fields=["parent", "category_name"], name="uniq_category_name_in_parent"
            ),
            models.UniqueConstraint(
                fields=["category_name"],
                condition=models.Q(parent__isnull=True),
                name="uniq_root_category_name",
            ),
            models.CheckConstraint(
                condition=models.Q(depth__gte=1) & models.Q(depth__lte=3),
                name="category_depth_between_1_and_3",
            ),
        ]


# trace: FR-011, FR-012, FR-060
class Product(models.Model):
    """D-04 商品."""

    product_code = models.CharField("商品コード", max_length=20, unique=True)
    product_name = models.CharField("商品名", max_length=100)
    description = models.TextField("商品説明", max_length=2000, blank=True, default="")
    is_published = models.BooleanField("公開状態", default=True)
    registered_at = models.DateTimeField("登録日時")
    categories = models.ManyToManyField(
        Category, through="ProductCategory", related_name="products"
    )

    class Meta:
        db_table = "app_product"
        indexes = [models.Index(fields=["registered_at"])]


# trace: FR-011, FR-060
class ProductCategory(models.Model):
    """D-05 商品分類所属."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="category_links")
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="product_links")

    class Meta:
        db_table = "app_product_category"
        constraints = [
            models.UniqueConstraint(
                fields=["product", "category"], name="uniq_product_category"
            )
        ]


# trace: FR-012, FR-040, FR-060
class Sku(models.Model):
    """D-06 在庫単位 (stock keeping unit)."""

    sku = models.CharField("SKU", max_length=32, unique=True)
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="skus")
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="skus")
    variant_name = models.CharField("規格名", max_length=50)
    price = models.PositiveIntegerField("税抜価格")
    stock_quantity = models.PositiveIntegerField("在庫数量")
    updated_at = models.DateTimeField("更新日時")

    class Meta:
        db_table = "app_sku"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(stock_quantity__gte=0), name="sku_stock_not_negative"
            ),
            models.CheckConstraint(
                condition=models.Q(price__gte=0) & models.Q(price__lte=9_999_999),
                name="sku_price_range",
            ),
        ]

    @property
    def is_low_stock(self) -> bool:
        return self.stock_quantity <= constants.LOW_STOCK_THRESHOLD


# trace: FR-024, FR-060
class Coupon(models.Model):
    """D-07 クーポン."""

    coupon_code = models.CharField("クーポンコード", max_length=20, unique=True)
    coupon_name = models.CharField("クーポン名", max_length=50)
    discount_type = models.CharField(
        "割引方式", max_length=8, choices=constants.DiscountType.choices
    )
    discount_value = models.PositiveIntegerField("割引値")
    min_purchase_amount = models.PositiveIntegerField("最低購入金額", default=0)
    valid_from = models.DateTimeField("有効開始日時")
    valid_to = models.DateTimeField("有効終了日時")

    class Meta:
        db_table = "app_coupon"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(valid_from__lte=models.F("valid_to")),
                name="coupon_valid_period_order",
            )
        ]


# trace: FR-020, FR-030
class Cart(models.Model):
    """D-08 カート (at most one active cart per buyer, DQ-09)."""

    buyer = models.ForeignKey(User, on_delete=models.CASCADE, related_name="carts")
    coupon = models.ForeignKey(
        Coupon, null=True, blank=True, on_delete=models.PROTECT, related_name="carts"
    )
    status = models.CharField(
        "カート状態",
        max_length=16,
        choices=constants.CartStatus.choices,
        default=constants.CartStatus.ACTIVE,
    )
    created_at = models.DateTimeField("作成日時")
    updated_at = models.DateTimeField("更新日時")
    ordered_at = models.DateTimeField("注文済日時", null=True, blank=True)

    class Meta:
        db_table = "app_cart"
        constraints = [
            models.UniqueConstraint(
                fields=["buyer"],
                condition=models.Q(status=constants.CartStatus.ACTIVE),
                name="uniq_active_cart_per_buyer",
            )
        ]


# trace: FR-021, FR-022, FR-023
class CartItem(models.Model):
    """D-09 カート明細 (one row per SKU, DQ-10)."""

    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    sku = models.ForeignKey(Sku, on_delete=models.PROTECT, related_name="cart_items")
    quantity = models.PositiveSmallIntegerField("数量")
    added_at = models.DateTimeField("追加日時")

    class Meta:
        db_table = "app_cart_item"
        ordering = ["added_at", "id"]
        constraints = [
            models.UniqueConstraint(fields=["cart", "sku"], name="uniq_cart_item_sku"),
            models.CheckConstraint(
                condition=models.Q(quantity__gte=1)
                & models.Q(quantity__lte=constants.MAX_QUANTITY_PER_SKU),
                name="cart_item_quantity_range",
            ),
        ]


# trace: FR-030
class OrderNumberSequence(models.Model):
    """Allocator for 注文番号 (D-10-02): PO- + zero padded 8 digits, increasing."""

    next_value = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "app_order_number_sequence"


# trace: FR-030, FR-031, FR-041
class Order(models.Model):
    """D-10 注文 (amounts are fixed at confirmation time, BR-19)."""

    order_number = models.CharField("注文番号", max_length=11, unique=True)
    buyer = models.ForeignKey(User, on_delete=models.PROTECT, related_name="orders")
    status = models.CharField(
        "注文状態", max_length=16, choices=constants.OrderStatus.choices
    )
    coupon = models.ForeignKey(
        Coupon, null=True, blank=True, on_delete=models.PROTECT, related_name="orders"
    )
    coupon_code = models.CharField("クーポンコード", max_length=20, blank=True, default="")
    discount_type = models.CharField(
        "割引方式", max_length=8, choices=constants.DiscountType.choices, blank=True, default=""
    )
    discount_value = models.PositiveIntegerField("割引値", null=True, blank=True)
    subtotal = models.PositiveIntegerField("小計")
    discount_amount = models.PositiveIntegerField("割引額", default=0)
    discounted_subtotal = models.PositiveIntegerField("割引後小計")
    shipping_fee = models.PositiveIntegerField("送料")
    tax_amount = models.PositiveIntegerField("消費税額")
    total_amount = models.PositiveIntegerField("合計金額")
    ordered_at = models.DateTimeField("注文日時")
    paid_at = models.DateTimeField("支払日時", null=True, blank=True)
    shipped_at = models.DateTimeField("出荷日時", null=True, blank=True)
    delivered_at = models.DateTimeField("配達完了日時", null=True, blank=True)
    cancelled_at = models.DateTimeField("キャンセル日時", null=True, blank=True)
    tracking_number = models.CharField("配送伝票番号", max_length=30, blank=True, default="")

    class Meta:
        db_table = "app_order"
        indexes = [
            models.Index(fields=["ordered_at"]),
            models.Index(fields=["status"]),
        ]

    @property
    def total_quantity(self) -> int:
        return sum(item.quantity for item in self.items.all())

    @property
    def can_pay(self) -> bool:
        return self.status == constants.OrderStatus.CREATED

    @property
    def can_cancel(self) -> bool:
        return self.status in (constants.OrderStatus.CREATED, constants.OrderStatus.PAID)

    @property
    def can_ship(self) -> bool:
        return self.status == constants.OrderStatus.PAID

    @property
    def can_deliver(self) -> bool:
        return self.status == constants.OrderStatus.SHIPPED


# trace: FR-030
class OrderItem(models.Model):
    """D-11 注文明細 (values copied at confirmation time, DQ-38)."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    sku = models.ForeignKey(Sku, on_delete=models.PROTECT, related_name="order_items")
    position = models.PositiveSmallIntegerField("並び順")
    sku_code = models.CharField("SKU", max_length=32)
    product_name = models.CharField("商品名", max_length=100)
    variant_name = models.CharField("規格名", max_length=50)
    unit_price = models.PositiveIntegerField("税抜単価")
    quantity = models.PositiveSmallIntegerField("数量")
    line_amount = models.PositiveIntegerField("明細金額")

    class Meta:
        db_table = "app_order_item"
        ordering = ["position", "id"]
        constraints = [
            models.UniqueConstraint(fields=["order", "sku"], name="uniq_order_item_sku"),
            models.CheckConstraint(
                condition=models.Q(quantity__gte=1)
                & models.Q(quantity__lte=constants.MAX_QUANTITY_PER_SKU),
                name="order_item_quantity_range",
            ),
        ]


# trace: FR-030
class ShippingAddress(models.Model):
    """D-12 配送先 (personal data, CLS-03)."""

    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name="shipping_address")
    recipient_name = models.CharField("受取人氏名", max_length=50)
    postal_code = models.CharField("郵便番号", max_length=7)
    prefecture_code = models.CharField("都道府県コード", max_length=2)
    address1 = models.CharField("市区町村・番地", max_length=100)
    address2 = models.CharField("建物名・部屋番号", max_length=100, blank=True, default="")
    phone_number = models.CharField("電話番号", max_length=11)

    class Meta:
        db_table = "app_shipping_address"

    @property
    def prefecture_name(self) -> str:
        return constants.PREFECTURES.get(self.prefecture_code, "")


# trace: FR-031
class PaymentRecord(models.Model):
    """D-13 決済記録 (one row per payment attempt, never updated)."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="payments")
    result = models.CharField("決済結果", max_length=16, choices=constants.PaymentResult.choices)
    amount = models.PositiveIntegerField("決済金額")
    transaction_reference = models.CharField("取引参照番号", max_length=21, blank=True, default="")
    processed_at = models.DateTimeField("処理日時")

    class Meta:
        db_table = "app_payment_record"
        ordering = ["processed_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["order"],
                condition=models.Q(result=constants.PaymentResult.APPROVED),
                name="uniq_approved_payment_per_order",
            )
        ]


# trace: FR-030, FR-031, FR-043, NFR-SC-22
class OrderStatusHistory(models.Model):
    """D-14 注文状態履歴 (one row per transition, CMN-26)."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="status_history")
    from_status = models.CharField(
        "変更前状態", max_length=16, choices=constants.OrderStatus.choices, blank=True, default=""
    )
    to_status = models.CharField(
        "変更後状態", max_length=16, choices=constants.OrderStatus.choices
    )
    changed_at = models.DateTimeField("変更日時")
    actor = models.ForeignKey(User, on_delete=models.PROTECT, related_name="status_changes")
    actor_role = models.CharField(
        "実行者の利用者区分", max_length=16, choices=constants.UserRole.choices
    )

    class Meta:
        db_table = "app_order_status_history"
        ordering = ["changed_at", "id"]


# trace: FR-002, FR-003, FR-060, NFR-SC-22
class AuditLog(models.Model):
    """D-15 監査ログ.

    Never contains personal data, passwords or login state (CMN-25, NFR-SC-06).
    """

    occurred_at = models.DateTimeField("発生日時")
    event_type = models.CharField(
        "イベント種別", max_length=32, choices=constants.AuditEventType.choices
    )
    user = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="audit_logs"
    )
    result = models.CharField("結果", max_length=16, choices=constants.AuditResult.choices)
    detail = models.CharField("詳細", max_length=1000, blank=True, default="")

    class Meta:
        db_table = "app_audit_log"
        ordering = ["occurred_at", "id"]
