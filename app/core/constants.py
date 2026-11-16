# trace: FR-001, FR-011, FR-026, FR-030, FR-031, FR-040, FR-060, NFR-PF-08, NFR-SC-08, NFR-SC-16
"""Code values, business limits and display names.

The requirement documents define the meaning of every code value (CD-01..CD-08)
and leave the external representation to the implementation. The values below
are the ones used in JSON payloads and in the database; they are kept
consistent with the examples given in Project AI Steering 6/10
(``buyer``/``admin``, ``created``, ``approved``/``declined``/``error``,
``login_failure``, ``initial_data_load``).
"""

from django.db import models


# trace: FR-001, FR-060
class UserRole(models.TextChoices):
    """CD-01 利用者区分."""

    BUYER = "buyer", "購入者"
    ADMIN = "admin", "管理者"


# trace: FR-030
class OrderStatus(models.TextChoices):
    """CD-02 注文状態."""

    CREATED = "created", "注文受付"
    PAID = "paid", "支払済"
    SHIPPED = "shipped", "出荷済"
    DELIVERED = "delivered", "配達完了"
    CANCELLED = "cancelled", "キャンセル済"


# trace: FR-026
class DiscountType(models.TextChoices):
    """CD-03 割引方式."""

    FIXED = "fixed", "定額"
    RATE = "rate", "定率"


# trace: FR-030
class CartStatus(models.TextChoices):
    """CD-04 カート状態."""

    ACTIVE = "active", "利用中"
    ORDERED = "ordered", "注文済"


# trace: FR-031
class PaymentResult(models.TextChoices):
    """CD-05 決済結果."""

    APPROVED = "approved", "承認"
    DECLINED = "declined", "否認"
    ERROR = "error", "連携エラー"


# trace: FR-060
class AuditEventType(models.TextChoices):
    """CD-07 監査イベント種別."""

    LOGIN_SUCCESS = "login_success", "ログイン成功"
    LOGIN_FAILURE = "login_failure", "ログイン失敗"
    LOGOUT = "logout", "ログアウト"
    INITIAL_DATA_LOAD = "initial_data_load", "初期データ一括投入"


# trace: FR-060
class AuditResult(models.TextChoices):
    """CD-08 監査ログの結果."""

    SUCCESS = "success", "成功"
    FAILURE = "failure", "失敗"


# trace: FR-031
class PaymentInstruction(models.TextChoices):
    """IF-01-DAT-04 模擬決済指示."""

    APPROVE = "approve", "承認"
    DECLINE = "decline", "否認"


# trace: FR-011
class ProductSort(models.TextChoices):
    """FR-011 並び順."""

    NEWEST = "newest", "新着順"
    PRICE_ASC = "price_asc", "価格の安い順"
    PRICE_DESC = "price_desc", "価格の高い順"
    NAME = "name", "商品名順"


# trace: FR-026
class CouponUnavailableReason(models.TextChoices):
    """FR-026 クーポンの適用不可理由."""

    CART_EMPTY = "cart_empty", "カート明細0件"
    BEFORE_PERIOD = "before_valid_period", "有効期間前"
    AFTER_PERIOD = "after_valid_period", "有効期間終了"
    MIN_PURCHASE = "min_purchase_not_met", "最低購入金額未満"


# --- business limits (BR-01, BR-07, BR-08, BR-17) ---
MAX_QUANTITY_PER_SKU = 10
FREE_SHIPPING_THRESHOLD = 5_000
SHIPPING_FEE = 500
CONSUMPTION_TAX_PERCENT = 10
LOW_STOCK_THRESHOLD = 5

# --- list sizes (NFR-PF-08) ---
PAGE_SIZE_DEFAULT = 20
PAGE_SIZE_SKU = 50

# --- login state (NFR-SC-08) ---
API_TOKEN_VALID_HOURS = 24
API_TOKEN_ENTROPY_BYTES = 32  # 256 bits, well above the required 128 bits

# --- password policy (NFR-SC-16) ---
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 64

# --- mock payment service (IF-01) ---
PAYMENT_RESPONSE_TIMEOUT_SECONDS = 10
PAYMENT_TRANSACTION_PREFIX = "MOCK-"
PAYMENT_TRANSACTION_RANDOM_LENGTH = 16
PAYMENT_CURRENCY = "JPY"
PAYMENT_DECLINE_REASON = "DECLINED"

ORDER_NUMBER_PREFIX = "PO-"
ORDER_NUMBER_DIGITS = 8

# --- CD-06 都道府県コード (JIS X 0401) ---
PREFECTURES: dict[str, str] = {
    "01": "北海道",
    "02": "青森県",
    "03": "岩手県",
    "04": "宮城県",
    "05": "秋田県",
    "06": "山形県",
    "07": "福島県",
    "08": "茨城県",
    "09": "栃木県",
    "10": "群馬県",
    "11": "埼玉県",
    "12": "千葉県",
    "13": "東京都",
    "14": "神奈川県",
    "15": "新潟県",
    "16": "富山県",
    "17": "石川県",
    "18": "福井県",
    "19": "山梨県",
    "20": "長野県",
    "21": "岐阜県",
    "22": "静岡県",
    "23": "愛知県",
    "24": "三重県",
    "25": "滋賀県",
    "26": "京都府",
    "27": "大阪府",
    "28": "兵庫県",
    "29": "奈良県",
    "30": "和歌山県",
    "31": "鳥取県",
    "32": "島根県",
    "33": "岡山県",
    "34": "広島県",
    "35": "山口県",
    "36": "徳島県",
    "37": "香川県",
    "38": "愛媛県",
    "39": "高知県",
    "40": "福岡県",
    "41": "佐賀県",
    "42": "長崎県",
    "43": "熊本県",
    "44": "大分県",
    "45": "宮崎県",
    "46": "鹿児島県",
    "47": "沖縄県",
}

PREFECTURE_CHOICES = tuple(PREFECTURES.items())
