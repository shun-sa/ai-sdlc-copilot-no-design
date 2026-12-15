# trace: DR-001, DR-007, DR-008, DR-010, DR-012, DR-013, DR-014, DR-015, NFR-LG-09
"""Code values (data requirements CD-01 .. CD-08) and their display names.

Physical values follow the received project constraints where given (buyer/admin, approved/declined/error,
login_failure, initial_data_load, created, approve/decline); the others are chosen here (IH-03).
"""

# CD-01 利用者区分 (DR-001, DR-014)
ROLE_BUYER = "buyer"
ROLE_ADMIN = "admin"
ROLE_LABELS = {ROLE_BUYER: "購入者", ROLE_ADMIN: "管理者"}

# CD-02 注文状態 (DR-010, DR-014)
ORDER_CREATED = "created"
ORDER_PAID = "paid"
ORDER_SHIPPED = "shipped"
ORDER_DELIVERED = "delivered"
ORDER_CANCELLED = "cancelled"
ORDER_STATUS_LABELS = {
    ORDER_CREATED: "注文受付",
    ORDER_PAID: "支払済",
    ORDER_SHIPPED: "出荷済",
    ORDER_DELIVERED: "配達完了",
    ORDER_CANCELLED: "キャンセル済",
}
ORDER_STATUSES = tuple(ORDER_STATUS_LABELS)

# CD-03 割引方式 (DR-007, DR-010)
DISCOUNT_FIXED = "fixed"
DISCOUNT_PERCENTAGE = "percentage"
DISCOUNT_LABELS = {DISCOUNT_FIXED: "定額", DISCOUNT_PERCENTAGE: "定率"}

# CD-04 カート状態 (DR-008)
CART_ACTIVE = "active"
CART_ORDERED = "ordered"
CART_STATUS_LABELS = {CART_ACTIVE: "利用中", CART_ORDERED: "注文済"}

# CD-05 決済結果 (DR-013)
PAYMENT_APPROVED = "approved"
PAYMENT_DECLINED = "declined"
PAYMENT_ERROR = "error"
PAYMENT_RESULT_LABELS = {PAYMENT_APPROVED: "承認", PAYMENT_DECLINED: "否認", PAYMENT_ERROR: "連携エラー"}

# 模擬決済指示 (IFR-001 IF-01-DAT-04)
INSTRUCTION_APPROVE = "approve"
INSTRUCTION_DECLINE = "decline"
INSTRUCTION_LABELS = {INSTRUCTION_APPROVE: "承認", INSTRUCTION_DECLINE: "否認"}

# CD-07 監査イベント種別 / CD-08 結果 (DR-015)
AUDIT_LOGIN_SUCCESS = "login_success"
AUDIT_LOGIN_FAILURE = "login_failure"
AUDIT_LOGOUT = "logout"
AUDIT_INITIAL_DATA_LOAD = "initial_data_load"
AUDIT_EVENT_LABELS = {
    AUDIT_LOGIN_SUCCESS: "ログイン成功",
    AUDIT_LOGIN_FAILURE: "ログイン失敗",
    AUDIT_LOGOUT: "ログアウト",
    AUDIT_INITIAL_DATA_LOAD: "初期データ一括投入",
}
AUDIT_SUCCESS = "success"
AUDIT_FAILURE = "failure"
AUDIT_RESULT_LABELS = {AUDIT_SUCCESS: "成功", AUDIT_FAILURE: "失敗"}

# FR-026 適用不可理由 (coupon not applicable reasons)
COUPON_REASON_CART_EMPTY = "CART_EMPTY"
COUPON_REASON_NOT_YET_VALID = "NOT_YET_VALID"
COUPON_REASON_EXPIRED = "EXPIRED"
COUPON_REASON_BELOW_MINIMUM = "BELOW_MIN_PURCHASE"
COUPON_REASON_LABELS = {
    COUPON_REASON_CART_EMPTY: "カート明細0件",
    COUPON_REASON_NOT_YET_VALID: "有効期間前",
    COUPON_REASON_EXPIRED: "有効期間終了",
    COUPON_REASON_BELOW_MINIMUM: "最低購入金額未満",
}

# trace: DR-012, NFR-LG-09
# CD-06 都道府県 (DR-012, JIS X 0401)
PREFECTURES = {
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
