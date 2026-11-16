# trace: FR-021, FR-022, FR-024, FR-030, FR-011, FR-032, FR-040, FR-041
# trace: FR-001, FR-002, FR-031, FR-034, FR-043, FR-044, FR-045
"""Screen message texts (SCR-001..SCR-103).

Presentation only: the business judgement is made by ``core.services`` and is
delivered as an error code plus its machine readable ``context``; this module
turns that into the exact wording required by
``docs/requirements/ui_report_requirements.md`` (SCR-002-OP01, SCR-005-OP01/OP03,
SCR-006-OP01/V04, SCR-003-OP01, SCR-004-OP01, SCR-008-OP01, SCR-010-OP02,
SCR-103-OP01/OP02/OP03). No business rule is evaluated here (FCN-09, FR-026).
"""

from datetime import datetime

from core import constants, errors
from core.errors import AppError

QUANTITY_INPUT_MESSAGE = "数量は1以上の整数で入力してください。"
COUPON_CODE_INPUT_MESSAGE = "クーポンコードは英字・数字・ハイフンの20文字以内で入力してください。"
CART_EMPTY_MESSAGE = "カートに商品がありません。"

# SCR-003-OP01 失敗時（メールアドレスが登録済み）
EMAIL_ALREADY_REGISTERED_MESSAGE = "このメールアドレスは既に登録されています。"

# SCR-004-OP01 失敗時（認証失敗。どちらが誤りかを区別しない）
INVALID_CREDENTIALS_MESSAGE = "メールアドレスまたはパスワードが正しくありません。"

# SCR-008-OP01 失敗時
PAYMENT_DECLINED_MESSAGE = (
    "決済が承認されませんでした。お支払いは完了していません。再度お支払いください。"
)
PAYMENT_SERVICE_ERROR_MESSAGE = (
    "決済サービスとの通信でエラーが発生しました。お支払いは完了していません。"
    "時間をおいて再度お支払いください。"
)
PAYMENT_INSTRUCTION_MESSAGE = "模擬決済の結果を選択してください。"

# SCR-010-V14 / SCR-010-OP02（購入者向け）、SCR-103-V12 / SCR-103-OP03（管理者向け）
REFUND_NOTICE_BUYER = "返金は当社が5営業日以内に行います。"
REFUND_NOTICE_ADMIN = "返金は本システム外で5営業日以内に行ってください。"

# SCR-901-V01/V02/V03 の見出しとメッセージ
ERROR_SCREEN_NOT_FOUND = (
    "お探しのページ・データが見つかりません",
    "指定されたページまたはデータは存在しないか、表示できません。一覧から選び直してください。",
)
ERROR_SCREEN_FORBIDDEN = (
    "この画面・操作を利用する権限がありません",
    "権限のある利用者でログインしてください。",
)
ERROR_SCREEN_SYSTEM = (
    "システムエラーが発生しました",
    "時間をおいて再度操作してください。解消しない場合は当社までお問い合わせください。",
)

# 一覧画面（SCR-001 5.1.2 / SCR-009 5.9.2 / SCR-101 5.11.2 / SCR-102 5.12.2）が
# 定める検索条件誤りの文言。
SEARCH_CONDITION_ERROR = "検索条件に誤りがあります。条件を指定し直してください。"

# SCR-001-OP01 失敗時の文言（キーワードの文字数超過）
KEYWORD_LENGTH_MESSAGE = "キーワードは50文字以内で入力してください。"

# 条件を満たさない項目の「項目名」（画面要件の表記）
SEARCH_FIELD_LABELS = {
    "category_id": "商品分類",
    "sort": "並び順",
    "keyword": "キーワード",
    "page": "ページ",
    "supplier_id": "仕入先",
    "sku": "SKU",
    "product_name": "商品名",
    "low_stock_only": "低在庫のみ",
    "order_number": "注文番号",
    "status": "注文状態",
    "ordered_from": "注文日（開始）",
    "ordered_to": "注文日（終了）",
    "buyer_email": "購入者のメールアドレス",
}

# SCR-005-V15 / SCR-006-V04 の理由（FR-026 の適用不可理由に対応する表示名）
COUPON_REASON_TEXT = {
    constants.CouponUnavailableReason.BEFORE_PERIOD: "有効期間の開始前です",
    constants.CouponUnavailableReason.AFTER_PERIOD: "有効期間が終了しています",
    constants.CouponUnavailableReason.MIN_PURCHASE: "小計が最低購入金額に達していません",
    constants.CouponUnavailableReason.CART_EMPTY: "カートに商品がありません",
}


# trace: FR-024
def yen(value) -> str:
    """UI-24: 3桁区切り＋「円」."""
    try:
        return f"{int(value):,}円"
    except (TypeError, ValueError):
        return "－"


# trace: FR-024
def moment(value) -> str:
    """UI-23: 「YYYY/MM/DD HH:MM」. ``value`` is an ISO 8601 string or datetime."""
    if value is None:
        return "－"
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return "－"
    return value.strftime("%Y/%m/%d %H:%M")


# trace: FR-024
def coupon_period(context: dict) -> str:
    """「有効期間：YYYY/MM/DD HH:MM〜YYYY/MM/DD HH:MM」."""
    return f"有効期間：{moment(context.get('valid_from'))}〜{moment(context.get('valid_to'))}"


# trace: FR-011, FR-032, FR-040, FR-041
def search_failure(
    error: AppError,
    *,
    sentence_fields: set[str],
    overrides: dict[str, str] | None = None,
) -> dict:
    """検索条件の誤りを一覧画面の表示内容へ変換する.

    ``sentence_fields`` は、その画面の 5.x.2 が
    「検索条件に誤りがあります。条件を指定し直してください。」を求める項目
    （SCR-001＝商品分類・並び順・ページ、SCR-009／SCR-102＝ページ、
    SCR-101＝仕入先・ページ）。該当する項目が1つでもあるときだけ定型文を出し、
    あわせて条件を満たさない全項目の項目名と理由を示す。
    それ以外の項目だけが不備のときは、各画面の OP01 のとおり項目別の理由だけを
    表示する。いずれの場合も一覧は表示しない。
    """
    field_errors = error.field_reasons()
    if overrides:
        for field, reason in overrides.items():
            if field in field_errors:
                field_errors[field] = [reason]

    sentence = SEARCH_CONDITION_ERROR if sentence_fields & set(field_errors) else ""
    items: list[tuple[str, str]] = []
    if sentence:
        for field, reasons in field_errors.items():
            label = SEARCH_FIELD_LABELS.get(field, field)
            items.extend((label, reason) for reason in reasons)
    return {"sentence": sentence, "items": items, "field_errors": field_errors}


# trace: FR-021
def add_to_cart_error(error: AppError) -> str:
    """SCR-002-OP01 失敗時の表示文言."""
    context = error.context or {}
    if error.code == errors.VALIDATION_ERROR:
        return QUANTITY_INPUT_MESSAGE
    if error.code == errors.QUANTITY_LIMIT_EXCEEDED:
        return (
            f"同じ規格は1注文につき{context.get('max_quantity')}個までです"
            f"（現在のカート内数量：{context.get('current_quantity')}個）。"
        )
    if error.code == errors.OUT_OF_STOCK:
        shortages = context.get("shortages") or [{}]
        return f"在庫が不足しています（現在の在庫数量：{shortages[0].get('stock_quantity')}個）。"
    return error.message


# trace: FR-022
def change_quantity_error(error: AppError) -> str:
    """SCR-005-OP01 失敗時の表示文言（SCR-002-OP01 と同じ規則）."""
    return add_to_cart_error(error)


# trace: FR-024
def coupon_error(error: AppError) -> str:
    """SCR-005-OP03 失敗時の表示文言."""
    context = error.context or {}
    if error.code == errors.VALIDATION_ERROR:
        return COUPON_CODE_INPUT_MESSAGE
    if error.code == errors.CART_EMPTY:
        return "カートに商品がないため、クーポンを適用できません。"
    if error.code == errors.COUPON_ALREADY_APPLIED:
        return (
            f"クーポンは1注文につき1枚までです（適用中のクーポン：{context.get('coupon_code')}）。"
            "別のクーポンを使う場合は、適用中のクーポンを解除してください。"
        )
    if error.code == errors.COUPON_NOT_FOUND:
        return "入力したクーポンコードは存在しません。"
    if error.code == errors.COUPON_NOT_STARTED:
        return f"このクーポンは有効期間の開始前です（{coupon_period(context)}）。"
    if error.code == errors.COUPON_EXPIRED:
        return f"このクーポンは有効期間が終了しています（{coupon_period(context)}）。"
    if error.code == errors.COUPON_MIN_PURCHASE_NOT_MET:
        return (
            "小計が最低購入金額に達していません"
            f"（最低購入金額：{yen(context.get('min_purchase_amount'))}、"
            f"現在の小計：{yen(context.get('subtotal'))}）。"
        )
    return error.message


# trace: FR-030
def place_order_error(error: AppError, lines_by_sku: dict[int, tuple[str, str, int]]) -> str:
    """SCR-006-OP01 失敗時の表示文言.

    ``lines_by_sku`` maps 在庫単位ID to (商品名, 規格名, カート内数量) taken from
    the cart being displayed, so that the message can name the affected rows.
    """
    context = error.context or {}
    if error.code == errors.PRODUCT_UNAVAILABLE:
        names = [
            f"{lines_by_sku[sku_id][0]}（{lines_by_sku[sku_id][1]}）"
            for sku_id in context.get("sku_ids", [])
            if sku_id in lines_by_sku
        ]
        listed = "、".join(names) if names else "－"
        return (
            "販売を終了した商品がカートに含まれています。カートから削除してください。"
            f"（対象：{listed}）"
        )
    if error.code == errors.QUANTITY_LIMIT_EXCEEDED:
        sku_id = context.get("sku_id")
        line = lines_by_sku.get(sku_id)
        target = f"{line[0]}（{line[1]}）" if line else "－"
        return (
            f"同じ規格は1注文につき{context.get('max_quantity')}個までです"
            f"（対象：{target}、カート内数量：{context.get('current_quantity')}個）。"
            "カートで数量を変更してください。"
        )
    if error.code in (errors.COUPON_NOT_STARTED, errors.COUPON_EXPIRED):
        reason = (
            COUPON_REASON_TEXT[constants.CouponUnavailableReason.BEFORE_PERIOD]
            if error.code == errors.COUPON_NOT_STARTED
            else COUPON_REASON_TEXT[constants.CouponUnavailableReason.AFTER_PERIOD]
        )
        return (
            f"適用中のクーポンは利用できません（{reason}。{coupon_period(context)}）。"
            "カートでクーポンを解除するか、条件を満たしてから注文してください。"
        )
    if error.code == errors.COUPON_MIN_PURCHASE_NOT_MET:
        reason = COUPON_REASON_TEXT[constants.CouponUnavailableReason.MIN_PURCHASE]
        return (
            f"適用中のクーポンは利用できません（{reason}。"
            f"最低購入金額：{yen(context.get('min_purchase_amount'))}、"
            f"現在の小計：{yen(context.get('subtotal'))}）。"
            "カートでクーポンを解除するか、条件を満たしてから注文してください。"
        )
    if error.code == errors.OUT_OF_STOCK:
        shortages = "、".join(
            f"{item.get('sku')}（現在の在庫数量：{item.get('stock_quantity')}個）"
            for item in context.get("shortages", [])
        )
        return (
            "在庫が不足している商品があります。カートで数量を変更してください。"
            f"（対象：{shortages or '－'}）"
        )
    if error.code == errors.VALIDATION_ERROR:
        return error.message
    return error.message


# trace: FR-024, FR-030
def coupon_unavailable_notice(reason: str) -> str:
    """SCR-006-V04 クーポン条件不成立の警告."""
    return (
        f"適用中のクーポンは適用条件を満たしていません（{COUPON_REASON_TEXT.get(reason, '－')}）。"
        "カートでクーポンを解除するか、条件を満たしてから注文してください。"
    )


# trace: FR-001
def register_error(error: AppError) -> str:
    """SCR-003-OP01 失敗時の表示文言."""
    if error.code == errors.EMAIL_ALREADY_REGISTERED:
        return EMAIL_ALREADY_REGISTERED_MESSAGE
    return error.message


# trace: FR-002
def login_error(error: AppError) -> str:
    """SCR-004-OP01 失敗時の表示文言（どちらが誤りかを区別しない）."""
    if error.code == errors.INVALID_CREDENTIALS:
        return INVALID_CREDENTIALS_MESSAGE
    return error.message


# trace: FR-031
def payment_error(error: AppError) -> str:
    """SCR-008-OP01 失敗時の表示文言（否認・連携エラー）."""
    if error.code == errors.PAYMENT_DECLINED:
        return PAYMENT_DECLINED_MESSAGE
    if error.code == errors.PAYMENT_SERVICE_ERROR:
        return PAYMENT_SERVICE_ERROR_MESSAGE
    return error.message


# trace: FR-031, FR-034, FR-043, FR-044, FR-045
def order_state_message(status: str, action: str) -> str:
    """状態不正の表示文言（状態の表示名は UI-27）."""
    label = dict(constants.OrderStatus.choices).get(status, "－")
    return f"この注文は{action}できません（現在の状態：{label}）。"


# trace: FR-031, FR-034, FR-043, FR-044, FR-045
def order_state_error(error: AppError, action: str) -> str:
    """状態不正の表示文言.

    SCR-008-OP01「この注文は支払できません（現在の状態：…）。」、
    SCR-010-OP02 / SCR-103-OP03「…キャンセルできません…」、
    SCR-103-OP01「…出荷登録できません…」、SCR-103-OP02「…配達完了登録できません…」。
    """
    if error.code != errors.ORDER_STATE_INVALID:
        return error.message
    return order_state_message((error.context or {}).get("order_status", ""), action)
