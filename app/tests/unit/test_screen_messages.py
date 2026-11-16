# trace: FR-001, FR-002, FR-011, FR-020, FR-021, FR-022, FR-024, FR-030, FR-031, FR-032, FR-033
# trace: FR-034, FR-041, FR-043
"""画面の表示文言と表示形式（web.messages, web.templatetags.format_ja）.

Wording and formats come from 画面要件: UI-13（ページ移動）, UI-23（日時）,
UI-24（金額）, UI-27（注文状態の表示名）, UI-32（未設定の表示）, UI-33（郵便番号）,
SCR-002-OP01, SCR-005-OP03, SCR-006-OP01/V04, SCR-008-OP01, MSG-06, MSG-07.
"""

from datetime import datetime

import pytest

from core import constants, errors
from core.errors import AppError
from core.services.common import Page
from web import messages as screen_messages
from web.templatetags import format_ja


# trace: FR-021
def business(code, **context):
    """業務エラー（判定に用いた値つき）を作る."""
    return AppError.business(code, context=context)


# trace: FR-011
def page(results, number=1, size=20, total=0, pages=0):
    """一覧のページ（NFR-PF-08 の応答形式）."""
    return Page(results=results, page=number, page_size=size, total_count=total, total_pages=pages)


# trace: FR-020
@pytest.mark.parametrize(
    ("value", "expected"),
    [(0, "0円"), (1234, "1,234円"), (6048, "6,048円"), (None, "－"), ("", "－"), ("abc", "－")],
)
def test_amounts_are_shown_with_thousand_separators(value, expected):
    """UI-24 / UI-32: 金額は3桁区切りと「円」、未設定は「－」で表示する."""
    assert format_ja.yen(value) == expected
    assert screen_messages.yen(value) == expected or value in (None, "")


# trace: FR-033
@pytest.mark.parametrize(("value", "expected"), [("", "－"), (None, "－"), ("ABC", "ABC")])
def test_unset_values_are_shown_as_a_dash(value, expected):
    """UI-32 / AC-UC-008-009: 未設定の値は「－」で表示する."""
    assert format_ja.dash(value) == expected


# trace: FR-033
def test_order_status_is_shown_with_its_display_name():
    """UI-27 / MSG-06: 注文状態は表示名で表示する."""
    assert format_ja.order_status_label(constants.OrderStatus.CREATED) == "注文受付"
    assert format_ja.order_status_label(constants.OrderStatus.CANCELLED) == "キャンセル済"
    assert format_ja.order_status_label("unknown") == "unknown"


# trace: FR-031
def test_payment_result_and_role_labels():
    """UI-27 / CD-05 / CD-01: 決済結果・利用者区分も表示名で示す."""
    assert format_ja.payment_result_label(constants.PaymentResult.APPROVED) == "承認"
    assert format_ja.payment_result_label(constants.PaymentResult.ERROR) == "連携エラー"
    assert format_ja.role_label(constants.UserRole.ADMIN) == "管理者"


# trace: FR-020, FR-024
def test_coupon_labels_follow_the_unavailable_reason():
    """MSG-07 / FR-026: 適用不可理由の表示名と文を示す."""
    assert (
        format_ja.coupon_reason_label(constants.CouponUnavailableReason.AFTER_PERIOD)
        == "有効期間終了"
    )
    assert (
        format_ja.coupon_reason_sentence(constants.CouponUnavailableReason.MIN_PURCHASE)
        == "小計が最低購入金額に達していません"
    )
    assert format_ja.discount_type_label(constants.DiscountType.RATE) == "定率"


# trace: FR-033
@pytest.mark.parametrize(
    ("value", "expected"), [("1234567", "123-4567"), ("", "－"), (None, "－")]
)
def test_postal_code_display(value, expected):
    """UI-33: 郵便番号は「123-4567」の形式で表示する."""
    assert format_ja.postal_code_display(value) == expected


# trace: FR-024
def test_moments_are_shown_to_the_minute():
    """UI-23: 日時は「YYYY/MM/DD HH:MM」で表示する."""
    assert screen_messages.moment("2027-04-30T23:59:59+09:00") == "2027/04/30 23:59"
    assert screen_messages.moment(datetime(2027, 4, 1, 9, 5)) == "2027/04/01 09:05"
    assert screen_messages.moment(None) == "－"
    assert screen_messages.moment("not a date") == "－"


# trace: FR-011, FR-032, FR-041
def test_pager_offers_the_first_last_and_neighbouring_pages():
    """UI-13: 先頭・末尾と現在ページの±2を重複なく昇順で示す."""
    assert format_ja.pager_numbers(page([1], number=5, total=200, pages=10)) == [1, 3, 4, 5, 6, 7, 10]
    assert format_ja.pager_numbers(page([], pages=0)) == []
    assert format_ja.pager_numbers(page([1], number=1, total=1, pages=1)) == [1]


# trace: FR-011, FR-032
def test_displayed_row_numbers_of_the_current_page():
    """UI-13: 「a〜b件目」の範囲を算出する."""
    current = page(list(range(20)), number=2, total=25, pages=2)
    assert format_ja.display_from(current) == 21
    assert format_ja.display_to(current) == 40
    empty = page([], number=3, total=25, pages=2)
    assert (format_ja.display_from(empty), format_ja.display_to(empty)) == (0, 0)


# trace: FR-011
def test_page_url_keeps_every_other_search_condition():
    """UI-13: ページ移動で検索条件・並び順を保持する."""
    from django.test import RequestFactory

    request = RequestFactory().get("/manage/orders", {"status": ["created", "paid"], "page": "1"})
    url = format_ja.page_url({"request": request}, 3)
    assert url.startswith("/manage/orders?")
    assert "status=created" in url and "status=paid" in url
    assert "page=3" in url and "page=1" not in url


# trace: FR-021, FR-022
def test_add_to_cart_messages_use_the_judgement_values():
    """SCR-002-OP01 / SCR-005-OP01: 数量上限・在庫不足・入力エラーの文言."""
    assert (
        screen_messages.add_to_cart_error(
            business(errors.QUANTITY_LIMIT_EXCEEDED, max_quantity=10, current_quantity=8)
        )
        == "同じ規格は1注文につき10個までです（現在のカート内数量：8個）。"
    )
    assert (
        screen_messages.add_to_cart_error(
            business(errors.OUT_OF_STOCK, shortages=[{"stock_quantity": 2}])
        )
        == "在庫が不足しています（現在の在庫数量：2個）。"
    )
    assert (
        screen_messages.change_quantity_error(AppError.validation([]))
        == "数量は1以上の整数で入力してください。"  # SCR-002-OP01 / SCR-005-OP01 の文言
    )


# trace: FR-024
def test_coupon_messages_cover_every_business_error():
    """SCR-005-OP03: クーポンの各業務エラーの文言（判定に用いた値を含む）."""
    assert "1注文につき1枚" in screen_messages.coupon_error(
        business(errors.COUPON_ALREADY_APPLIED, coupon_code="FIRST")
    )
    assert screen_messages.coupon_error(business(errors.COUPON_NOT_FOUND)).startswith(
        "入力したクーポンコード"
    )
    assert "有効期間の開始前" in screen_messages.coupon_error(
        business(errors.COUPON_NOT_STARTED, valid_from="2027-05-01T00:00:00+09:00", valid_to=None)
    )
    assert "有効期間が終了" in screen_messages.coupon_error(
        business(errors.COUPON_EXPIRED, valid_from=None, valid_to="2027-04-30T23:59:59+09:00")
    )
    assert "最低購入金額：3,000円" in screen_messages.coupon_error(
        business(errors.COUPON_MIN_PURCHASE_NOT_MET, min_purchase_amount=3000, subtotal=2999)
    )
    assert screen_messages.coupon_error(AppError.validation([])) == (
        # SCR-005-OP03 の文言
        "クーポンコードは英字・数字・ハイフンの20文字以内で入力してください。"
    )
    assert "カートに商品がない" in screen_messages.coupon_error(business(errors.CART_EMPTY))


# trace: FR-030
def test_order_confirmation_messages_name_the_affected_lines():
    """SCR-006-OP01: 販売終了・数量上限・在庫不足の対象を文言に含める."""
    lines = {7: ("ほうろう鍋", "24cm", 2)}
    assert "ほうろう鍋（24cm）" in screen_messages.place_order_error(
        business(errors.PRODUCT_UNAVAILABLE, sku_ids=[7]), lines
    )
    assert "対象：ほうろう鍋（24cm）" in screen_messages.place_order_error(
        business(errors.QUANTITY_LIMIT_EXCEEDED, sku_id=7, max_quantity=10, current_quantity=11),
        lines,
    )
    assert "SKU-0001（現在の在庫数量：1個）" in screen_messages.place_order_error(
        business(errors.OUT_OF_STOCK, shortages=[{"sku": "SKU-0001", "stock_quantity": 1}]),
        lines,
    )
    assert "適用中のクーポンは利用できません" in screen_messages.place_order_error(
        business(errors.COUPON_EXPIRED, valid_from=None, valid_to=None), lines
    )
    assert "最低購入金額" in screen_messages.place_order_error(
        business(errors.COUPON_MIN_PURCHASE_NOT_MET, min_purchase_amount=3000, subtotal=10),
        lines,
    )


# trace: FR-021, FR-024, FR-030, FR-031
def test_screen_messages_fall_back_to_the_standard_message_for_other_errors():
    """MSG-03 / 各画面の OP 表: 表に定めのないエラーは共通の文言で通知する."""
    other = AppError.not_found()
    assert screen_messages.add_to_cart_error(other) == other.message
    assert screen_messages.change_quantity_error(other) == other.message
    assert screen_messages.coupon_error(other) == other.message
    assert screen_messages.place_order_error(other, {}) == other.message
    assert screen_messages.payment_error(other) == other.message


# trace: FR-030
def test_order_confirmation_input_error_keeps_the_standard_message():
    """SCR-006-OP01: 入力エラーは項目別の理由を表示し、文言は共通のものを使う."""
    error = AppError.validation([AppError.field("postal_code", "郵便番号を入力してください。")])
    assert screen_messages.place_order_error(error, {}) == error.message


# trace: FR-030
def test_coupon_notice_of_the_checkout_screen():
    """SCR-006-V04 / MSG-07: 適用条件を満たさないクーポンの警告文."""
    notice = screen_messages.coupon_unavailable_notice(
        constants.CouponUnavailableReason.BEFORE_PERIOD
    )
    assert "有効期間の開始前です" in notice


# trace: FR-031, FR-034, FR-043
def test_state_error_messages_name_the_action_and_the_current_state():
    """SCR-008-OP01 / SCR-010-OP02 / SCR-103-OP01: 操作と現在の状態を示す."""
    error = business(errors.ORDER_STATE_INVALID, order_status=constants.OrderStatus.SHIPPED)
    assert screen_messages.order_state_error(error, "キャンセル") == (
        "この注文はキャンセルできません（現在の状態：出荷済）。"
    )
    assert screen_messages.order_state_message(constants.OrderStatus.PAID, "支払") == (
        "この注文は支払できません（現在の状態：支払済）。"
    )
    other = AppError.validation([])
    assert screen_messages.order_state_error(other, "支払") == other.message


# trace: FR-031
def test_payment_messages_distinguish_decline_and_interface_error():
    """SCR-008-OP01: 否認と外部連携エラーで異なる文言を表示する（画面要件の文言）."""
    assert screen_messages.payment_error(business(errors.PAYMENT_DECLINED)) == (
        "決済が承認されませんでした。お支払いは完了していません。再度お支払いください。"
    )
    assert screen_messages.payment_error(business(errors.PAYMENT_SERVICE_ERROR)) == (
        "決済サービスとの通信でエラーが発生しました。お支払いは完了していません。"
        "時間をおいて再度お支払いください。"
    )


# trace: FR-001, FR-002
def test_registration_and_login_messages():
    """SCR-003-OP01 / SCR-004-OP01: 登録済みと認証失敗の文言（画面要件の文言）."""
    assert screen_messages.register_error(business(errors.EMAIL_ALREADY_REGISTERED)) == (
        "このメールアドレスは既に登録されています。"
    )
    assert screen_messages.login_error(AppError(errors.INVALID_CREDENTIALS)) == (
        "メールアドレスまたはパスワードが正しくありません。"
    )
    other = AppError.validation([])
    assert screen_messages.register_error(other) == other.message


# trace: FR-011, FR-041
def test_search_failure_shows_the_sentence_only_for_the_listed_fields():
    """SCR-001 5.1.2 / SCR-102 5.12.2: 定型文は所定の項目のときだけ表示する."""
    error = AppError.validation(
        [
            AppError.field("page", "ページ番号は1以上の整数で指定してください。"),
            AppError.field("keyword", "キーワードは50文字以下で入力してください。"),
        ]
    )
    failure = screen_messages.search_failure(error, sentence_fields={"page"})
    assert failure["sentence"] == "検索条件に誤りがあります。条件を指定し直してください。"
    assert ("ページ", "ページ番号は1以上の整数で指定してください。") in failure["items"]

    keyword_only = AppError.validation(
        [AppError.field("keyword", "キーワードは50文字以下で入力してください。")]
    )
    quiet = screen_messages.search_failure(
        keyword_only,
        sentence_fields={"page"},
        overrides={"keyword": screen_messages.KEYWORD_LENGTH_MESSAGE},
    )
    assert quiet["sentence"] == ""
    # SCR-001-OP01 失敗時の文言
    assert quiet["field_errors"]["keyword"] == ["キーワードは50文字以内で入力してください。"]
