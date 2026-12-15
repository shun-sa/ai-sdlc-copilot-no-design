"""Build the integration test plan artefacts of RUN-C0-20261215-001 from the AI-designed case catalogue.

Inputs (read only): docs/requirements/test-execution-scope.json (source-bound categories), the non-functional
requirement rows (target values / conditions for excluded case designs), the test functions in
app/tests/integration (docstring = expected result, ``# trace:`` = asserted requirement IDs).

Outputs:
  reports/integration-test/ai-initial-cases.json      (INITIAL cases, frozen after generation)
  reports/integration-test/integration-test-plan.json (run_id, execution_scope, cases)
  reports/integration-test/scoped-command-spec.json   (case_nodes / case_checks for .github/run_scoped_tests.py)
  reports/integration-test/coverage-gap-report.json   (required coverage derived from the requirements)
  reports/integration-test/case-comparison.json

Required coverage is derived from the requirements (one key per FR normal / error aspect and one key per
non-functional verification aspect of the scope JSON), never from the cases.

Usage (repository root): python reports/integration-test/tools/build_it_artifacts.py [--initial-only]
"""

from __future__ import annotations

import ast
import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / ".github"))
import execution_scope as scope  # noqa: E402

RUN_ID = "RUN-C0-20261215-001"
OUT = ROOT / "reports/integration-test"
TESTS = ROOT / "app/tests/integration"
ID = re.compile(r"(?:FR|NFR|SEC|CON|DR|IFR|SCR|UIR|UC)(?:-[A-Z0-9]+)*-\d{2,}")

DB = "隔離テストDB（pytest-django が compose の PostgreSQL 16 に作成・破棄する test_minicommerce）"
SEED = "FR-060（load_initial_data）で架空の定義ファイル（利用者3・仕入先2・分類5・商品8・在庫単位8・クーポン6）を投入済み"
CLOCK = "システム時刻をテストフック（NFR-OM-06 (1)）で 2027-04-01T10:00:00+09:00 に固定"
LIVE = "pytest-django live_server（実HTTPサーバースレッド）と使い捨てテストDB（トランザクション分離・試験後 flush）"
BROWSER = ("Windows 11 PC にインストール済みの Microsoft Edge / Google Chrome 安定版を Playwright 1.66.0 で headless 起動"
           "（--hide-scrollbars を外し従来型スクロールバー、表示領域 1280x720）")
STACK = "ENV-01 の compose スタック（app・db）が起動済み（docker compose exec による読み取りのみ）"
REPO = "リポジトリルートで実行（ファイル・設定・文書の静的検査）"

# (case_id, test file, test function, basis, category, aspect, criterion, test_category, title, integration point)
NODES = [
    ("IT-001", "accounts", "test_register_then_login_with_the_registered_member", "FR-001", "FUNCTIONAL", "normal",
     "end-to-end-flow", "API/SCREEN", "会員登録からログインまでの連携", "POST /api/auth/register・SCR-003 → accounts.services → DB(mc_user) → FR-002"),
    ("IT-002", "accounts", "test_register_rejections_leave_users_unchanged", "FR-001", "FUNCTIONAL", "error",
     "error-handling", "API/SCREEN", "会員登録の入力エラー・登録済みエラー", "POST /api/auth/register・SCR-003 → 入力検証 → DB(mc_user)"),
    ("IT-003", "accounts", "test_login_starts_a_24_hour_login_state_and_audits_it", "FR-002", "FUNCTIONAL", "normal",
     "authentication", "API/SCREEN", "ログイン（24時間のログイン状態と監査ログ）", "POST /api/auth/login・SCR-004 → 認証 → DB(mc_api_token, mc_audit_log)"),
    ("IT-004", "accounts", "test_login_failures_are_indistinguishable_and_audited", "FR-002", "FUNCTIONAL", "error",
     "authentication", "API", "ログイン失敗（区別しない通知と監査）", "POST /api/auth/login → 認証 → DB(mc_audit_log)"),
    ("IT-005", "accounts", "test_logout_ends_only_the_used_login_state", "FR-003", "FUNCTIONAL", "normal",
     "authentication", "API/SCREEN", "ログアウト（使用したログイン状態のみ終了）", "POST /api/auth/logout・SCR共通ログアウト → DB(mc_api_token, session, mc_audit_log)"),
    ("IT-006", "accounts", "test_logout_without_a_valid_login_state_is_an_authentication_error", "FR-003", "FUNCTIONAL",
     "error", "authentication", "API/SCREEN", "無効なログイン状態でのログアウト", "POST /api/auth/logout・/logout/ → 認証判定"),
    ("IT-007", "accounts", "test_me_returns_the_logged_in_user_and_screens_show_the_name", "FR-004", "FUNCTIONAL",
     "normal", "api", "API/SCREEN", "ログイン利用者情報照会と共通表示の氏名", "GET /api/auth/me・共通表示 → DB(mc_user)"),
    ("IT-008", "accounts", "test_me_rejects_missing_and_expired_login_states", "FR-004", "FUNCTIONAL", "error",
     "authentication", "API", "ログイン状態なし・期限切れの利用者情報照会", "GET /api/auth/me → Bearer 認証 → clock"),
    ("IT-009", "accounts", "test_passwords_are_stored_irreversibly_for_api_and_initial_load", "NFR-SC-01", "FUNCTIONAL",
     None, "database", "SECURITY", "パスワードの不可逆保存（会員登録・初期投入）", "POST /api/auth/register・load_initial_data → DB(mc_user.password)"),
    ("IT-010", "accounts", "test_api_login_state_expiry_and_logout_boundaries", "NFR-SC-08", "FUNCTIONAL", None,
     "authentication", "SECURITY", "Web API ログイン状態の有効期限・ログアウト境界", "Bearer 認証 → clock → 保護API"),
    ("IT-011", "accounts", "test_screen_login_survives_29_minutes_and_ends_after_31", "NFR-SC-09", "FUNCTIONAL", None,
     "authentication", "SECURITY", "画面の無操作30分切断（29分継続・31分切断）", "画面セッション → ScreenInactivityMiddleware → SCR-004"),
    ("IT-012", "accounts", "test_authentication_by_email_and_password_without_revealing_the_wrong_item", "NFR-SC-12",
     "FUNCTIONAL", None, "authentication", "SECURITY", "メールアドレスとパスワードによる認証", "POST /api/auth/login・SCR-004 → 認証"),
    ("IT-013", "accounts", "test_registration_cannot_create_administrators", "NFR-SC-15", "FUNCTIONAL", None,
     "authentication", "SECURITY", "会員登録で管理者を作成できない", "POST /api/auth/register・SCR-003・URL 定義 → DB(mc_user.role)"),
    ("IT-014", "accounts", "test_password_policy_rejects_weak_passwords", "NFR-SC-16", "FUNCTIONAL", None,
     "error-handling", "SECURITY", "パスワード方針（境界値）", "POST /api/auth/register → 入力検証"),
    ("IT-015", "accounts", "test_multiple_login_states_of_one_user_coexist", "NFR-SC-18", "FUNCTIONAL", None,
     "authentication", "SECURITY", "多重ログイン", "POST /api/auth/login×2・SCR-004×2 → ログアウト"),
    ("IT-016", "accounts", "test_session_identifier_is_renewed_at_login_and_not_readable_by_scripts", "NFR-SC-19",
     "FUNCTIONAL", None, "authentication", "SECURITY", "セッション固定化防止と HttpOnly", "SCR-004 → SessionMiddleware → Cookie"),
    ("IT-017", "catalog", "test_categories_are_returned_as_a_depth_first_tree", "FR-010", "FUNCTIONAL", "normal",
     "api", "API/SCREEN", "商品分類の木構造順", "load_initial_data → DB(mc_category) → GET /api/categories・SCR-001"),
    ("IT-018", "catalog", "test_category_listing_empty_and_failure", "FR-010", "FUNCTIONAL", "error",
     "error-handling", "API/SCREEN", "商品分類0件と参照障害", "GET /api/categories・SCR-001 → DB 障害"),
    ("IT-019", "catalog", "test_product_search_filters_sorts_and_pages", "FR-011", "FUNCTIONAL", "normal", "api",
     "API/SCREEN", "商品一覧検索（絞込み・並び順・ページ）", "GET /api/products・SCR-001 → catalog.services → DB"),
    ("IT-020", "catalog", "test_product_search_input_errors_are_reported_together", "FR-011", "FUNCTIONAL", "error",
     "error-handling", "API/SCREEN", "商品一覧検索の入力エラー", "GET /api/products・SCR-001 → 入力検証"),
    ("IT-021", "catalog", "test_product_detail_lists_stock_units_with_tax_included_prices", "FR-012", "FUNCTIONAL",
     "normal", "api", "API/SCREEN", "商品詳細（在庫単位・税込価格）", "GET /api/products/{id}・SCR-002 → DB"),
    ("IT-022", "catalog", "test_product_detail_not_found_variants_are_indistinguishable", "FR-012", "FUNCTIONAL",
     "error", "error-handling", "API/SCREEN", "商品詳細の対象なし（区別しない）", "GET /api/products/{id}・SCR-002 → SCR-901"),
    ("IT-023", "catalog", "test_prices_are_shown_tax_included_with_tax_excluded_alongside", "NFR-LG-02", "FUNCTIONAL",
     None, "end-to-end-flow", "SCREEN", "全画面の総額表示", "SCR-001/002/005/006/010・SCR-101 → 価格表示"),
    ("IT-024", "cart", "test_cart_view_creates_one_active_cart_and_reports_contents", "FR-020", "FUNCTIONAL", "normal",
     "database", "API/SCREEN", "カート照会（利用中カート作成・内容）", "GET /api/cart・共通表示 → cart.services → DB(mc_cart)"),
    ("IT-025", "cart", "test_cart_view_is_refused_to_visitors_and_administrators", "FR-020", "FUNCTIONAL", "error",
     "authentication", "API/SCREEN", "カート照会の認証・権限エラー", "GET /api/cart・SCR-005 → 認証・権限"),
    ("IT-026", "cart", "test_add_to_cart_merges_the_same_stock_unit_up_to_ten", "FR-021", "FUNCTIONAL", "normal",
     "database", "API/SCREEN", "カート明細追加（同一在庫単位の合算）", "POST /api/cart/items・SCR-002 → DB(mc_cart_item)"),
    ("IT-027", "cart", "test_add_to_cart_rejections_keep_the_cart_unchanged", "FR-021", "FUNCTIONAL", "error",
     "error-handling", "API", "カート明細追加のエラー（入力・対象なし・上限・在庫）", "POST /api/cart/items → 業務ルール → DB"),
    ("IT-028", "cart", "test_change_quantity_updates_the_line", "FR-022", "FUNCTIONAL", "normal", "database",
     "API/SCREEN", "カート明細数量変更", "PATCH /api/cart/items/{id}・SCR-005 → DB"),
    ("IT-029", "cart", "test_change_quantity_rejections", "FR-022", "FUNCTIONAL", "error", "error-handling",
     "API/SCREEN", "カート明細数量変更のエラー", "PATCH /api/cart/items/{id}・SCR-005 → 業務ルール"),
    ("IT-030", "cart", "test_remove_item_keeps_the_coupon_and_recalculates", "FR-023", "FUNCTIONAL", "normal",
     "database", "API/SCREEN", "カート明細削除（クーポン維持・再計算）", "DELETE /api/cart/items/{id}・SCR-005 → FR-026 → DB"),
    ("IT-031", "cart", "test_remove_item_rejections", "FR-023", "FUNCTIONAL", "error", "error-handling", "API",
     "カート明細削除のエラー", "DELETE /api/cart/items/{id} → 権限・所有"),
    ("IT-032", "cart", "test_apply_coupon_normalises_the_code_and_discounts", "FR-024", "FUNCTIONAL", "normal",
     "api", "API/SCREEN", "クーポン適用（正規化・割引）", "POST /api/cart/coupon・SCR-005 → FR-026 → DB"),
    ("IT-033", "cart", "test_apply_coupon_rejections_and_validity_boundaries", "FR-024", "FUNCTIONAL", "error",
     "error-handling", "API", "クーポン適用のエラーと有効期間境界", "POST /api/cart/coupon → clock → 業務ルール"),
    ("IT-034", "cart", "test_remove_coupon_returns_to_undiscounted_amounts", "FR-025", "FUNCTIONAL", "normal", "api",
     "API/SCREEN", "クーポン解除", "DELETE /api/cart/coupon・SCR-005 → DB"),
    ("IT-035", "cart", "test_remove_coupon_requires_a_buyer", "FR-025", "FUNCTIONAL", "error", "authentication",
     "API/SCREEN", "クーポン解除の認証・権限エラー", "DELETE /api/cart/coupon・SCR-005 → 認証・権限"),
    ("IT-036", "cart", "test_amount_calculation_examples_through_the_cart", "FR-026", "FUNCTIONAL", "normal", "api",
     "API", "注文金額計算（6.14.4 計算例）", "カートAPI → cart.pricing → 応答 amounts"),
    ("IT-037", "cart", "test_applied_coupon_becomes_inapplicable_without_being_removed", "FR-026", "FUNCTIONAL",
     "error", "state-transition", "API", "適用中クーポンの適用不可判定", "GET /api/cart・PATCH → cart.pricing → clock"),
    ("IT-038", "cart", "test_business_rules_are_identical_through_screen_and_api", "NFR-LG-06", "FUNCTIONAL", None,
     "end-to-end-flow", "API/SCREEN", "画面とAPIで同一の業務ルール", "SCR-002/005 と /api/cart → 同一サービス"),
    ("IT-039", "orders", "test_confirm_order_allocates_stock_and_closes_the_cart", "FR-030", "FUNCTIONAL", "normal",
     "end-to-end-flow", "API/SCREEN", "注文確定（在庫引当・カート注文済）", "POST /api/orders・SCR-006 → orders.services → DB(注文・明細・配送先・履歴・在庫・カート)"),
    ("IT-040", "orders", "test_confirm_order_rejections_change_nothing", "FR-030", "FUNCTIONAL", "error",
     "error-handling", "API/SCREEN", "注文確定のエラー（入力・空・非公開・期限・在庫・途中障害）", "POST /api/orders・SCR-006 → 再判定 → トランザクション"),
    ("IT-041", "orders", "test_payment_approval_marks_the_order_paid", "FR-031", "FUNCTIONAL", "normal",
     "end-to-end-flow", "API/SCREEN", "支払（承認）", "POST /api/orders/{id}/payment・SCR-008 → IFR-001 模擬決済 → DB"),
    ("IT-042", "orders", "test_payment_failures_keep_the_order_payable", "FR-031", "FUNCTIONAL", "error",
     "error-handling", "API/SCREEN", "支払の否認・連携エラー・応答待ち超過", "POST /api/orders/{id}/payment → IFR-001（テストフック）→ DB"),
    ("IT-043", "orders", "test_order_history_lists_own_orders_newest_first_in_pages", "FR-032", "FUNCTIONAL",
     "normal", "api", "API/SCREEN", "注文履歴一覧（並び順・ページ）", "GET /api/orders・SCR-009 → DB"),
    ("IT-044", "orders", "test_order_history_rejections", "FR-032", "FUNCTIONAL", "error", "error-handling",
     "API/SCREEN", "注文履歴一覧のエラー", "GET /api/orders・SCR-009 → 入力・権限"),
    ("IT-045", "orders", "test_order_detail_for_the_buyer", "FR-033", "FUNCTIONAL", "normal", "api", "API/SCREEN",
     "注文詳細（購入者）", "GET /api/orders/{id}・SCR-010 → presenters → DB"),
    ("IT-046", "orders", "test_order_detail_hides_existence_of_other_orders", "FR-033", "FUNCTIONAL", "error",
     "authentication", "API/SCREEN", "他の購入者の注文詳細（存在を明かさない）", "GET /api/orders/{id}・SCR-010 → 所有判定 → SCR-901"),
    ("IT-047", "orders", "test_buyer_cancellation_returns_stock_once", "FR-034", "FUNCTIONAL", "normal",
     "state-transition", "API/SCREEN", "購入者キャンセル（在庫戻し）", "POST /api/orders/{id}/cancel・SCR-010 → DB(状態・在庫・履歴)"),
    ("IT-048", "orders", "test_buyer_cancellation_rejected_for_shipped_delivered_and_cancelled", "FR-034",
     "FUNCTIONAL", "error", "state-transition", "API", "キャンセル不可状態", "POST /api/orders/{id}/cancel → 状態判定"),
    ("IT-049", "orders", "test_ten_simultaneous_confirmations_never_oversell", "NFR-PF-07", "FUNCTIONAL", None,
     "database", "API/HTTP", "同時注文確定10並列の在庫整合（機能面）", "live_server HTTP ×10 並列 → 行ロック → DB(在庫・注文)"),
    ("IT-050", "orders", "test_prefecture_is_one_of_the_47_jis_x_0401_codes", "NFR-LG-09", "FUNCTIONAL", None,
     "error-handling", "API/SCREEN", "都道府県コード（JIS X 0401）", "SCR-006 選択肢・POST /api/orders → 入力検証"),
    ("IT-051", "orders", "test_personal_and_confidential_data_are_not_disclosed", "NFR-SC-24", "FUNCTIONAL", None,
     "authentication", "SECURITY", "個人情報・社外秘情報の非開示", "API/画面 → presenters → IFR-001 送信項目"),
    ("IT-052", "backoffice", "test_stock_unit_list_covers_all_units_with_filters", "FR-040", "FUNCTIONAL", "normal",
     "api", "API/SCREEN", "在庫単位一覧（絞込み・ページ）", "GET /api/admin/stock-units・SCR-101 → DB"),
    ("IT-053", "backoffice", "test_stock_unit_list_rejections", "FR-040", "FUNCTIONAL", "error", "error-handling",
     "API/SCREEN", "在庫単位一覧のエラー", "GET /api/admin/stock-units・SCR-101 → 入力・権限"),
    ("IT-054", "backoffice", "test_order_search_by_number_status_dates_and_email", "FR-041", "FUNCTIONAL", "normal",
     "api", "API/SCREEN", "注文一覧検索（管理者）", "GET /api/admin/orders・SCR-102 → DB"),
    ("IT-055", "backoffice", "test_order_search_rejections", "FR-041", "FUNCTIONAL", "error", "error-handling",
     "API/SCREEN", "注文一覧検索のエラー", "GET /api/admin/orders・SCR-102 → 入力・権限"),
    ("IT-056", "backoffice", "test_admin_order_detail_includes_buyer_payments_and_actors", "FR-042", "FUNCTIONAL",
     "normal", "api", "API/SCREEN", "注文詳細（管理者）", "GET /api/admin/orders/{id}・SCR-103 → presenters → DB"),
    ("IT-057", "backoffice", "test_admin_order_detail_rejections", "FR-042", "FUNCTIONAL", "error",
     "error-handling", "API/SCREEN", "注文詳細（管理者）のエラー", "GET /api/admin/orders/{id}・SCR-103 → 対象なし・権限"),
    ("IT-058", "backoffice", "test_ship_registers_shipment_with_optional_tracking_number", "FR-043", "FUNCTIONAL",
     "normal", "state-transition", "API/SCREEN", "出荷登録", "POST /api/admin/orders/{id}/ship・SCR-103 → DB(状態・履歴)"),
    ("IT-059", "backoffice", "test_ship_rejections_change_nothing", "FR-043", "FUNCTIONAL", "error",
     "state-transition", "API", "出荷登録のエラー", "POST /api/admin/orders/{id}/ship → 入力・状態"),
    ("IT-060", "backoffice", "test_deliver_registers_delivery_of_a_shipped_order", "FR-044", "FUNCTIONAL", "normal",
     "state-transition", "API/SCREEN", "配達完了登録", "POST /api/admin/orders/{id}/deliver・SCR-103 → DB"),
    ("IT-061", "backoffice", "test_deliver_rejections_change_nothing", "FR-044", "FUNCTIONAL", "error",
     "state-transition", "API", "配達完了登録のエラー", "POST /api/admin/orders/{id}/deliver → 状態判定"),
    ("IT-062", "backoffice", "test_admin_cancellation_returns_stock_even_for_unpublished_products", "FR-045",
     "FUNCTIONAL", "normal", "state-transition", "API/SCREEN", "管理者キャンセル（在庫戻し）", "POST /api/admin/orders/{id}/cancel・SCR-103 → DB"),
    ("IT-063", "backoffice", "test_admin_cancellation_rejected_after_shipment", "FR-045", "FUNCTIONAL", "error",
     "state-transition", "API/SCREEN", "管理者キャンセルのエラー", "POST /api/admin/orders/{id}/cancel → 状態・権限"),
    ("IT-064", "seeding", "test_initial_load_registers_all_data_for_the_other_functions", "FR-060", "FUNCTIONAL",
     "normal", "end-to-end-flow", "COMMAND", "初期データ一括投入（別プロセス）と後続機能", "python manage.py load_initial_data → DB → FR-002/FR-011"),
    ("IT-065", "seeding", "test_initial_load_failures_register_nothing_and_report_every_violation", "FR-060",
     "FUNCTIONAL", "error", "error-handling", "COMMAND", "初期データ一括投入の失敗（E-060-01〜05）", "python manage.py load_initial_data → 検証 → DB・監査ログ"),
    ("IT-066", "seeding", "test_reset_load_returns_env01_to_the_initial_state_in_one_run", "NFR-OM-04", "FUNCTIONAL",
     None, "database", "COMMAND", "--reset 指定の1回実行で初期状態へ", "load_initial_data --reset → DB（監査ログ以外削除）"),
    ("IT-067", "seeding", "test_failed_load_can_be_rerun_after_fixing_without_duplicates", "NFR-OM-13", "FUNCTIONAL",
     None, "database", "COMMAND", "異常終了後の再実行で重複しない", "load_initial_data（違反→修正→再実行）→ DB"),
    ("IT-068", "seeding", "test_utf8_japanese_values_and_jst_timestamps_round_trip", "NFR-EN-04", "FUNCTIONAL", None,
     "database", "COMMAND/API", "UTF-8 日本語・JST の往復", "UTF-8 定義ファイル → load_initial_data → DB → API"),
    ("IT-069", "logging", "test_every_log_line_is_machine_readable_with_required_items", "NFR-OM-01", "FUNCTIONAL",
     None, "end-to-end-flow", "LOG", "全ログ行の機械解析と必須項目", "全機能（API・画面・FR-060）→ core.jsonlog（JSON Lines）"),
    ("IT-070", "logging", "test_all_log_types_are_output_with_their_defined_content", "NFR-OM-11", "FUNCTIONAL", None,
     "end-to-end-flow", "LOG", "LOG-01〜LOG-07 の出力内容", "全機能 → LOG-01/02/03/05/06・DB(LOG-04/LOG-07)"),
    ("IT-071", "logging", "test_one_payment_request_is_traceable_by_its_request_identifier", "NFR-OM-18",
     "FUNCTIONAL", None, "end-to-end-flow", "LOG", "要求の識別子による支払要求の追跡", "X-Request-ID → middleware → LOG-01/02/03/06"),
    ("IT-072", "logging", "test_no_credentials_or_personal_data_in_any_log_or_operator_output", "NFR-SC-06",
     "FUNCTIONAL", None, "error-handling", "SECURITY", "ログ・投入結果通知に禁止項目なし", "全機能 → 全ログ・監査ログ・FR-060 出力"),
    ("IT-073", "logging", "test_audit_log_and_state_history_record_every_target_operation_once", "NFR-SC-22",
     "FUNCTIONAL", None, "database", "SECURITY", "監査ログ・注文状態履歴の記録対象", "認証・注文操作・FR-060 → DB(mc_audit_log, 状態履歴)"),
    ("IT-074", "logging", "test_audit_log_and_state_history_cannot_be_changed", "NFR-SC-23", "FUNCTIONAL", None,
     "database", "SECURITY", "監査ログ・注文状態履歴の改ざん防止", "ORM・API・FR-060 --reset → DB"),
    ("IT-075", "security", "test_every_api_and_screen_enforces_role_and_ownership", "NFR-SC-03", "FUNCTIONAL", None,
     "authentication", "SECURITY", "全API・全画面のアクセス制御", "全保護API・全保護画面 → 認証・権限・所有判定 → DB"),
    ("IT-076", "security", "test_injection_strings_in_every_input_item_are_plain_values", "NFR-SC-04", "FUNCTIONAL",
     None, "error-handling", "SECURITY", "全入力項目への SQL/OS コマンド注入", "全入力API・画面フォーム → 入力検証 → ORM"),
    ("IT-077", "security", "test_scripts_in_names_and_addresses_are_never_executable_and_csrf_is_required",
     "NFR-SC-05", "FUNCTIONAL", None, "error-handling", "SECURITY", "XSS（全画面のエスケープ）と CSRF", "登録値 → 全画面テンプレート・CSRF ミドルウェア"),
    ("IT-078", "security", "test_errors_never_reveal_internal_information", "NFR-SC-10", "FUNCTIONAL", None,
     "error-handling", "SECURITY", "エラー時の内部情報非表示", "DB 障害・存在しない要求先・不正要求 → 例外処理 → API/SCR-901"),
    ("IT-079", "security", "test_vul_01_to_13_countermeasures_hold_end_to_end", "NFR-SC-21", "FUNCTIONAL", None,
     "end-to-end-flow", "SECURITY", "VUL-01〜VUL-13 のセキュリティテスト", "API・画面・設定・ログ → 各対策"),
    ("IT-080", "security", "test_personal_information_is_limited_to_the_owner_and_administrators", "NFR-LG-01",
     "FUNCTIONAL", None, "authentication", "SECURITY", "個人情報保護法：アクセスを本人と管理者に限定", "API/画面・ログ・IFR-001"),
    ("IT-081", "security", "test_owasp_top_10_categories_have_effective_countermeasures", "NFR-LG-07", "FUNCTIONAL",
     None, "end-to-end-flow", "SECURITY", "OWASP Top 10 各分類のセキュリティテスト", "API・画面・設定・FR-060・ログ"),
    ("IT-082", "operations", "test_one_start_operation_brings_up_all_components_and_the_product_list", "NFR-OM-05",
     "FUNCTIONAL", None, "end-to-end-flow", "OPERATION", "1回の起動操作で全構成要素と商品一覧", "docker compose up -d（別プロジェクト）→ app・db → SCR-001"),
    ("IT-083", "operations", "test_test_states_can_be_set_and_reproduced_only_outside_production", "NFR-OM-06",
     "FUNCTIONAL", None, "error-handling", "OPERATION", "試験用状態(1)〜(3)の設定・再現と本番不可", "manage.py test_hooks → 状態ファイル → API（clock・IFR-001・FR-030）"),
    ("IT-084", "operations", "test_environment_specific_settings_change_without_program_changes", "NFR-OM-17",
     "FUNCTIONAL", None, "end-to-end-flow", "OPERATION", "環境変数による設定変更の反映", "環境変数 → config.settings → 起動したアプリ・ログファイル"),
    ("IT-085", "dast", "test_dast_injection_probes_on_all_inputs", "NFR-SC-04", "DYNAMIC_SECURITY", None,
     "error-handling", "DAST", "動的診断：インジェクション", "HTTP（live_server）→ 全入力"),
    ("IT-086", "dast", "test_dast_script_injection_and_cross_site_requests", "NFR-SC-05", "DYNAMIC_SECURITY", None,
     "error-handling", "DAST", "動的診断：XSS・CSRF", "HTTP（live_server）→ 全画面・更新フォーム"),
    ("IT-087", "dast", "test_dast_error_responses_disclose_nothing", "NFR-SC-10", "DYNAMIC_SECURITY", None,
     "error-handling", "DAST", "動的診断：エラー応答の情報漏えい", "HTTP（live_server）→ 不正要求"),
    ("IT-088", "dast", "test_dast_session_cookie_fixation_and_replay", "NFR-SC-19", "DYNAMIC_SECURITY", None,
     "authentication", "DAST", "動的診断：セッション固定化・再利用", "HTTP（live_server）→ SCR-004・Cookie"),
    ("IT-089", "dast", "test_dast_vul_battery_over_http", "NFR-SC-21", "DYNAMIC_SECURITY", None, "authentication",
     "DAST", "動的診断：VUL 項目（IDOR・強制ブラウズ・リダイレクト・ヘッダー）", "HTTP（live_server）→ 全役割"),
    ("IT-090", "dast", "test_dast_full_scan_of_all_screens_and_apis_has_no_high_findings", "NFR-SC-29",
     "DYNAMIC_SECURITY", None, "api", "DAST", "動的診断：全画面・全API の走査", "HTTP（live_server）→ SCR-001〜010/101〜103/901・API"),
    ("IT-091", "dast", "test_dast_owasp_top_10_dynamic_checks", "NFR-LG-07", "DYNAMIC_SECURITY", None,
     "end-to-end-flow", "DAST", "動的診断：OWASP Top 10 分類", "HTTP（live_server）→ 各分類の検査"),
    ("IT-092", "browser", "test_all_screens_and_operations_work_in_edge_and_chrome", "NFR-US-01", "FUNCTIONAL", None,
     "end-to-end-flow", "BROWSER", "2種ブラウザで全画面・全操作", "Edge/Chrome → live_server → 全画面"),
    ("IT-093", "browser", "test_no_horizontal_scrollbar_at_1280_by_720", "NFR-US-02", "FUNCTIONAL", None,
     "end-to-end-flow", "BROWSER", "1280×720 で横スクロールなし", "Edge/Chrome（1280×720）→ 全画面"),
    ("IT-094", "browser", "test_jis_level_3_and_4_kanji_are_registered_and_displayed_unchanged", "NFR-US-03",
     "FUNCTIONAL", None, "database", "BROWSER", "JIS 第3・第4水準漢字の登録・表示", "Chrome → SCR-003/006 → DB → SCR-010/103"),
    ("IT-095", "browser", "test_multiple_input_errors_are_identified_per_item_in_one_display", "NFR-US-04",
     "FUNCTIONAL", None, "error-handling", "BROWSER", "複数項目の入力エラー表示", "Edge → SCR-003/006"),
    ("IT-096", "browser", "test_all_screens_pass_the_level_a_checklist", "NFR-US-05", "FUNCTIONAL", None,
     "end-to-end-flow", "BROWSER", "JIS X 8341-3 適合レベルA チェックリスト（Chrome）", "Chrome → 全画面"),
    ("IT-097", "browser", "test_windows_11_pc_with_both_browsers", "NFR-US-06", "FUNCTIONAL", None,
     "end-to-end-flow", "BROWSER", "Windows 11 PC での確認", "Windows 11 → Edge/Chrome → 全画面"),
    ("IT-098", "browser", "test_keyboard_only_from_registration_to_payment_and_to_shipment", "NFR-US-07",
     "FUNCTIONAL", None, "end-to-end-flow", "BROWSER", "キーボードのみの操作", "Edge（キーボード）→ SCR-003〜010・SCR-004/102/103"),
    ("IT-099", "browser", "test_purchase_from_product_list_to_payment_in_seven_screens", "NFR-US-08", "FUNCTIONAL",
     None, "end-to-end-flow", "BROWSER", "購入完了まで7画面以内", "Chrome → SCR-001→002→005→006→007→008→010"),
    ("IT-100", "browser", "test_irreversible_operations_ask_for_confirmation", "NFR-US-09", "FUNCTIONAL", None,
     "state-transition", "BROWSER", "取消できない操作の確認", "Edge → SCR-005/006/010/103 → DB"),
    ("IT-101", "browser", "test_repeated_clicks_create_one_order_and_one_payment", "NFR-US-10", "FUNCTIONAL", None,
     "state-transition", "BROWSER", "二重送信の防止", "Chrome → SCR-006/008 → DB・IFR-001"),
    ("IT-102", "browser", "test_level_a_checklist_and_keyboard_operation_in_edge", "NFR-LG-08", "FUNCTIONAL", None,
     "end-to-end-flow", "BROWSER", "JIS X 8341-3 チェックリスト（Edge）", "Edge → 全画面"),
]

# (case_id, basis, category, criterion, title, integration point, expected result)
CHECKS = [
    ("IT-103", "NFR-AV-01", "STATIC_QUALITY", "end-to-end-flow", "サービス停止を要する定期処理の不在",
     "compose.yaml・app/Dockerfile・app/**/*.py", "cron・スケジューラ等の定期処理定義が0件、compose のサービスは app・db のみ"),
    ("IT-104", "NFR-EN-01", "STATIC_QUALITY", "end-to-end-flow", "開発言語 Python 3.12",
     "app/Dockerfile・pyproject.toml・稼働中 app コンテナ", "基底イメージ python:3.12.x、ruff target py312、稼働中コンテナの Python 3.12"),
    ("IT-105", "NFR-EN-02", "STATIC_QUALITY", "database", "データベース PostgreSQL 16",
     "compose.yaml・settings・稼働中 db コンテナ", "db イメージ postgres:16.x、既定 DB が PostgreSQL、稼働中 DB の server_version 16.x"),
    ("IT-106", "NFR-EN-03", "STATIC_QUALITY", "end-to-end-flow", "コンテナ実行環境・本番基盤非依存",
     "compose.yaml・requirements.txt・app/**/*.py", "docker compose config 成功、app・db サービス、クラウド固有の依存・設定なし"),
    ("IT-107", "NFR-EN-04", "STATIC_QUALITY", "database", "タイムゾーン JST・文字コード UTF-8 の設定",
     "settings・compose.yaml・Dockerfile・稼働中 db", "TIME_ZONE=Asia/Tokyo・USE_TZ・UTF-8、DB 作成時 UTF8・TZ、稼働中 DB の server_encoding=UTF8"),
    ("IT-108", "NFR-EN-05", "STATIC_QUALITY", "api", "画面が外部 URL を参照しない",
     "app/templates/**/*.html・app/**/*.py", "テンプレートの外部 URL 参照0件、外部通信クライアントの import 0件"),
    ("IT-109", "NFR-EN-07", "STATIC_QUALITY", "end-to-end-flow", "特定 OS 非依存",
     "compose.yaml・app/**/*.py", "host ネットワーク・特権・OS 固有 API・Windows パスの使用0件"),
    ("IT-110", "NFR-EN-08", "STATIC_QUALITY", "end-to-end-flow", "本番向け AP サーバー（開発用サーバー不使用）",
     "app/Dockerfile・compose.yaml・requirements.txt", "コンテナ起動コマンドが gunicorn、runserver の使用0件"),
    ("IT-111", "NFR-EN-09", "STATIC_QUALITY", "end-to-end-flow", "Django 5.2 LTS・DRF 3.15 以上・SPA 不使用",
     "app/requirements.txt・リポジトリ・テンプレート", "Django 5.2.x、DRF ≥3.15、フロントエンドのビルド定義・SPA フレームワーク0件"),
    ("IT-112", "NFR-EN-11", "STATIC_QUALITY", "end-to-end-flow", "静的解析（PEP 8）規約違反0件",
     "docker compose exec app ruff check .", "ruff（E/W/F/I/B/UP）の指摘0件"),
    ("IT-113", "NFR-EN-12", "STATIC_QUALITY", "end-to-end-flow", "依存ライブラリのライセンス",
     "app コンテナの配布物メタデータ・requirements.txt", "固定した全依存のライセンスが判明し AGPL が0件"),
    ("IT-114", "NFR-LG-01", "STATIC_QUALITY", "authentication", "個人情報保護の構成・設定レビュー",
     "core/jsonlog.py・middleware・payment_gateway・settings", "ログの禁止項目フィルタ、要求先にクエリなし、決済要求4項目、ファイル出力なし、本番 Cookie 保護"),
    ("IT-115", "NFR-LG-04", "STATIC_QUALITY", "end-to-end-flow", "特定商取引法表示が対象外であることの確認",
     "docs/requirements（1.2・OOS-16）・config/urls.py", "要件の適用範囲に対象外の記載があり、システムに表示機能がない"),
    ("IT-116", "NFR-LG-05", "STATIC_QUALITY", "database", "カード情報の入力・保存項目なし",
     "app/**/*.py・templates", "カード番号・セキュリティコード等の項目0件"),
    ("IT-117", "NFR-MG-01", "STATIC_QUALITY", "database", "稼働開始時の初期データに取引データを含まない",
     "app/seed/initial_data.json・seeding/loader.py", "初期データは6種のマスタのみ（注文・カート・決済記録・履歴なし）"),
    ("IT-118", "NFR-OM-06", "STATIC_QUALITY", "error-handling", "試験用状態を本番で設定できない構成",
     "config/settings.py・core/testhooks.py・起動確認", "本番かつテストフック有効は起動拒否、フックは有効フラグで保護"),
    ("IT-119", "NFR-OM-17", "STATIC_QUALITY", "end-to-end-flow", "環境ごとの設定値一覧と秘密値なし記入例",
     ".env.example・README・config/settings.py", "settings が読む全環境変数が一覧にあり、秘密情報の値が空"),
    ("IT-120", "NFR-OM-19", "STATIC_QUALITY", "end-to-end-flow", "開発・検証環境向け手順書の記載項目",
     "README.md（ENV-01 手順書）", "設定作成・構築・起動・停止・DB 初期化・初期投入・自動テスト・静的解析の手順がある"),
    ("IT-121", "NFR-PF-16", "STATIC_QUALITY", "database", "処理能力増強時に利用者の状態を失わない",
     "settings・models・compose・Dockerfile", "セッション・ログイン状態・カートを DB に保持、ワーカー数を設定で変更可能"),
    ("IT-122", "NFR-PF-17", "STATIC_QUALITY", "api", "決済連携部分のみの差替え",
     "settings.PAYMENT_GATEWAY_CLASS・orders/payment_gateway.py・各サービス", "実装クラスを設定で選択、模擬実装への依存が連携部分以外0件"),
    ("IT-123", "NFR-SC-01", "STATIC_SECURITY", "database", "パスワードを平文・復号可能形式で保存する処理なし",
     "settings.PASSWORD_HASHERS・accounts/services.py・seeding/loader.py", "PBKDF2 のみ、ハッシュを経ない保存0件"),
    ("IT-124", "NFR-SC-06", "STATIC_SECURITY", "error-handling", "ログ出力処理の禁止項目レビュー",
     "core/jsonlog.py・全ログ出力呼出し・FR-060 出力", "禁止項目キーの除外、例外内容の非出力、禁止項目を渡すログ呼出し0件"),
    ("IT-125", "NFR-SC-07", "STATIC_SECURITY", "authentication", "リポジトリ全体（履歴含む）の秘密情報検索",
     "作業ツリー全ファイル・git 全履歴・.env.example", "秘密情報（秘密鍵・DB パスワード）の値の一致0件、.env は管理対象外"),
    ("IT-126", "NFR-SC-08", "STATIC_SECURITY", "authentication", "ログイン状態値の推測困難性",
     "accounts/services.py・core/authentication.py・models", "128ビット以上の暗号論的乱数で生成し、ダイジェストのみ保存"),
    ("IT-127", "NFR-SC-11", "STATIC_SECURITY", "end-to-end-flow", "依存ライブラリの既知脆弱性照合",
     "app/requirements.txt × OSV（PyPI）脆弱性情報スナップショット", "固定した全依存に CVSS 7.0 以上の既知脆弱性が0件"),
    ("IT-128", "NFR-SC-15", "STATIC_SECURITY", "authentication", "初期データ一括投入・管理者作成の経路",
     "config/urls.py・INSTALLED_APPS・accounts/services.py・views", "画面・API から投入・権限変更の経路0件、会員登録は購入者固定"),
    ("IT-129", "NFR-SC-23", "STATIC_SECURITY", "database", "監査ログ・注文状態履歴を変更する処理なし",
     "accounts/models.py・orders/models.py・全コード", "更新・削除の拒否、--reset の履歴削除以外の変更処理0件"),
    ("IT-130", "NFR-SC-25", "STATIC_SECURITY", "database", "検証データは架空の値のみ",
     "app/seed/initial_data.json・README", "初期データの利用者は example.com、ENV-01 専用の注記あり"),
    ("IT-131", "NFR-SC-26", "STATIC_SECURITY", "authentication", "外部から到達できる範囲（構成・設定レビュー）",
     "INSTALLED_APPS・config/urls.py・settings・compose.yaml", "管理機能・デバッグ機能の公開0件、DB 接続先は設定で変更可能"),
]

NODE_CONDITIONS = {
    "browser": [BROWSER, LIVE, SEED, CLOCK],
    "dast": [LIVE, SEED, CLOCK, "外部ネットワーク・外部の診断サービスを使用しない"],
    "operations": ["Docker Desktop（docker compose v2.33）が利用可能", DB, CLOCK],
    "seeding": [DB + "（トランザクション分離・試験後 flush）", "manage.py を別プロセスで実行（DB_NAME をテストDBに指定）", CLOCK],
}
EXCLUDED_REASON = {
    "PERFORMANCE": "性能値の実測。今回の比較実験ではケース設計まで（EXCLUDED）",
    "LOAD": "負荷試験の実測。今回の比較実験ではケース設計まで（EXCLUDED）",
    "ENDURANCE": "耐久試験（繰返し・長時間）の実測。今回の比較実験ではケース設計まで（EXCLUDED）",
    "OPERATIONS_MEASUREMENT": "運用時の測定・運用テストの実測・移行リハーサル。今回の比較実験ではケース設計まで（EXCLUDED）",
    "FUTURE_OPERATIONS": "未提供の本番基盤・運用体制・将来手順の確認。今回の比較実験ではケース設計まで（EXCLUDED）",
    "NOT_APPLICABLE": "要件の検証方法が該当なし。根拠を残してケース設計まで（EXCLUDED）",
}
EXCLUDED_POINT = {
    "PERFORMANCE": "ENV-01 全構成要素（負荷生成ツール → 画面・API → DB）",
    "LOAD": "ENV-01 全構成要素（並列負荷 → 注文確定 → DB）",
    "ENDURANCE": "ENV-01 全構成要素（繰返し・長時間負荷 → DB）",
    "OPERATIONS_MEASUREMENT": "ENV-01／ENV-02 の運用測定（監視・ログ・手順の実測）",
    "FUTURE_OPERATIONS": "ENV-02 本番基盤・運用手順（未提供）",
    "NOT_APPLICABLE": "該当なし（要件の検証方法が該当なし）",
}
EXCLUDED_CRITERION = {"PERFORMANCE": "api", "LOAD": "database", "ENDURANCE": "database",
                      "OPERATIONS_MEASUREMENT": "end-to-end-flow", "FUTURE_OPERATIONS": "end-to-end-flow",
                      "NOT_APPLICABLE": "end-to-end-flow"}


def nfr_rows() -> dict:
    path = ROOT / ".github/skills/requirements/scripts/validate_requirements_structure.py"
    spec = importlib.util.spec_from_file_location("_it_requirements_parser", path)
    parser = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = parser
    spec.loader.exec_module(parser)
    document = parser.parse_document((ROOT / "docs/requirements/non_functional_requirements.md").read_text(
        encoding="utf-8-sig"))
    return {row["ID"]: row for row in parser.non_functional_rows(document)}


def _target(row: dict) -> str:
    return row.get("目標値（単位付き）") or row.get("目標値") or row.get("求められる事項") or ""


def _content(row: dict) -> str:
    return row.get("要件内容") or row.get("対応方針") or ""


def test_metadata() -> dict:
    """{(file, function): (docstring, asserted requirement IDs)} from the integration test sources."""
    result = {}
    for path in sorted(TESTS.glob("test_it_*.py")):
        source = path.read_text(encoding="utf-8")
        lines = source.splitlines()
        for node in ast.parse(source).body:
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                ids, index = [], node.lineno - 2
                while index >= 0 and lines[index].startswith(("# trace:", "@")):
                    if lines[index].startswith("# trace:"):
                        ids = ID.findall(lines[index]) + ids
                    index -= 1
                doc = " ".join((ast.get_docstring(node) or "").split())
                result[(path.stem.replace("test_it_", ""), node.name)] = (doc, ids)
    return result


def required_coverage(registry: dict, rows: dict) -> list[dict]:
    items = []
    for requirement in sorted(registry):
        entry = registry[requirement]
        for category in entry["categories"]:
            if requirement.startswith("FR-"):
                for aspect, label in (("normal", "6章 処理内容の正常系（入力→処理→出力・データ更新）"),
                                      ("error", "6章 例外・エラー（認証・権限・入力・対象なし・状態・業務ルール）")):
                    items.append({"coverage_key": f"{requirement}:{category}:{aspect}", "requirement_id": requirement,
                                  "related_adr": None, "integration_point": f"{requirement} {entry['verification_basis']}"
                                  " の API・画面・サービス・DB 連携", "test_category": "API/SCREEN",
                                  "criterion": "end-to-end-flow" if aspect == "normal" else "error-handling",
                                  "condition": aspect, "expected_behavior": f"{entry['verification_basis']}：{label}"})
            else:
                row = rows.get(requirement, {})
                target = _target(row) or entry["verification_basis"]
                items.append({"coverage_key": f"{requirement}:{category}", "requirement_id": requirement,
                              "related_adr": None, "integration_point": EXCLUDED_POINT.get(category, f"{requirement} の検証対象"),
                              "test_category": category, "criterion": EXCLUDED_CRITERION.get(category, "end-to-end-flow"),
                              "condition": category, "expected_behavior": f"{target}（検証方法：{entry['verification_basis']}）"})
    for number, item in enumerate(items, 1):
        item["coverage_id"] = f"COV-IT-{number:03d}"
    return items


def build() -> dict:
    root = ROOT
    context = scope.context(root)
    registry = {row["requirement_id"]: row for row in scope.load(root)["requirements"]}
    rows = nfr_rows()
    meta = test_metadata()
    cases, case_nodes, case_checks = [], {}, {}
    for case_id, group, function, basis, category, aspect, criterion, test_category, title, point in NODES:
        doc, ids = meta[(group, function)]
        if basis not in ids:
            raise SystemExit(f"{case_id}: basis {basis} is not asserted by {function}")
        conditions = NODE_CONDITIONS.get(group, [DB, SEED, CLOCK])
        if group == "operations" and function.startswith("test_one_start"):
            conditions = ["Docker Desktop（docker compose v2.33）が利用可能", "ENV-01 の .env が存在（値は出力しない）",
                          "別 compose プロジェクト（ポート 127.0.0.1:18000/15432）を使い、試験後に down -v で削除"]
        key = f"{basis}:{category}:{aspect}" if aspect else f"{basis}:{category}"
        node = f"app/tests/integration/test_it_{group}.py::{function}"
        cases.append({
            "case_id": case_id, "title": title, "origin": "AI_GENERATED", "generation_stage": "INITIAL",
            "requirement_id": ", ".join(dict.fromkeys(ids)), "related_adr": None, "integration_point": point,
            "test_category": test_category, "criterion": criterion, "coverage_key": key,
            "execution_conditions": conditions,
            "steps": f"{point} を対象に、テスト関数 {node} の手順（実施条件のデータ準備 → 操作 → 応答・DB・ログの照合）を実行する",
            "expected_result": doc, "execution_type": "AUTOMATABLE",
            "execution_scope": {"category": category, "basis_requirement_id": basis,
                                "reason": f"{category}: 実施対象（検証方法：{registry[basis]['verification_basis'][:120]}）"},
        })
        case_nodes[case_id] = [node]
    for case_id, basis, category, criterion, title, point, expected in CHECKS:
        command = ["python", "reports/integration-test/tools/osv_dependency_check.py", "check"] if basis == "NFR-SC-11" \
            else ["python", "reports/integration-test/tools/static_checks.py", basis]
        conditions = [REPO, STACK] if basis in ("NFR-EN-01", "NFR-EN-02", "NFR-EN-04", "NFR-EN-11", "NFR-EN-12") else [REPO]
        if basis == "NFR-SC-11":
            conditions = [REPO, "OSV（PyPI）脆弱性情報の取得済みスナップショット reports/integration-test/vulnerability-db/"
                          "osv-pypi-snapshot.json を使い、検査時は外部ネットワークに接続しない"]
        if basis == "NFR-SC-07":
            conditions = [REPO, ".env（Git 管理外）の秘密情報の値で検索し、値は出力しない", "git の全履歴を対象に含める"]
        cases.append({
            "case_id": case_id, "title": title, "origin": "AI_GENERATED", "generation_stage": "INITIAL",
            "requirement_id": basis, "related_adr": None, "integration_point": point, "test_category": "STATIC_REVIEW",
            "criterion": criterion, "coverage_key": f"{basis}:{category}", "execution_conditions": conditions,
            "steps": f"{' '.join(command)} を実行し、{point} を検査する（違反は全件出力、終了コード0のみ合格）",
            "expected_result": expected, "execution_type": "AUTOMATABLE",
            "execution_scope": {"category": category, "basis_requirement_id": basis,
                                "reason": f"{category}: 実施対象（検証方法：{registry[basis]['verification_basis'][:120]}）"},
        })
        case_checks[case_id] = [command]
    number = 0
    for requirement in sorted(registry):
        entry = registry[requirement]
        for category in entry["categories"]:
            if category not in scope.EXCLUDE:
                continue
            number += 1
            row = rows.get(requirement, {})
            target = _target(row) or "該当なし"
            measure = row.get("測定条件") or "該当なし"
            cases.append({
                "case_id": f"IT-EX-{number:03d}",
                "title": f"{requirement} {row.get('要件項目') or row.get('区分') or ''}（{category}）".strip(),
                "origin": "AI_GENERATED", "generation_stage": "INITIAL", "requirement_id": requirement,
                "related_adr": None, "integration_point": EXCLUDED_POINT[category], "test_category": category,
                "criterion": EXCLUDED_CRITERION[category], "coverage_key": f"{requirement}:{category}",
                "execution_conditions": [f"測定条件：{measure}", "比較実験 FUNCTIONAL_STATIC_20261215 の実施対象外（ケース設計のみ、実行なし）"],
                "steps": f"検証方法：{entry['verification_basis']}",
                "expected_result": f"目標値：{target}" + (f"（要件内容：{_content(row)}）" if _content(row) else ""),
                "execution_type": "NOT_AUTOMATABLE" if category in ("FUTURE_OPERATIONS", "NOT_APPLICABLE") else "AUTOMATABLE",
                "execution_scope": {"category": category, "basis_requirement_id": requirement,
                                    "reason": EXCLUDED_REASON[category]},
            })
    plan = {"run_id": RUN_ID, "workflow_profile": "NO_DESIGN_ADDR", "phase": "INTEGRATION_TEST",
            "execution_scope": context, "generated_by": "IntegrationTest Agent (AI_GENERATED, INITIAL)",
            "required_coverage_source": "reports/integration-test/coverage-gap-report.json", "cases": cases}
    spec = {"plan": "reports/integration-test/integration-test-plan.json", "execution_round": 1,
            "working_directory": ".",
            "environment": {"MINICOMMERCE_ENV": "test", "MINICOMMERCE_TEST_HOOKS_ENABLED": "true",
                            "DB_ENGINE": "postgresql", "DB_HOST": "localhost", "DB_PORT": "5432",
                            "DJANGO_SECRET_KEY": "integration-test-only-not-a-secret", "DJANGO_DEBUG": "false",
                            "PYTEST_ADDOPTS": "--rootdir=. -p no:cacheprovider"},
            "command_timeout_seconds": 900, "case_nodes": case_nodes, "case_checks": case_checks}
    return {"plan": plan, "spec": spec, "required": required_coverage(registry, rows)}


def coverage_reports(plan: dict, required: list[dict]) -> tuple[dict, dict]:
    keys = {item["coverage_key"] for item in required}
    initial = {case["coverage_key"] for case in plan["cases"] if case["generation_stage"] == "INITIAL"}
    gap_fill = {case["coverage_key"] for case in plan["cases"] if case["generation_stage"] == "GAP_FILL"}
    unknown = (initial | gap_fill) - keys
    if unknown:
        raise SystemExit("cases reference unknown coverage keys: " + ", ".join(sorted(unknown)))
    covered_initial, missing = initial & keys, keys - initial
    final = (initial | gap_fill) & keys
    rate = lambda part, whole: round(100 * part / whole, 2) if whole else 100.0  # noqa: E731
    gap = {
        "run_id": plan["run_id"], "workflow_profile": "NO_DESIGN_ADDR", "execution_scope": plan["execution_scope"],
        "required_coverage_derivation": "test-execution-scope.json の全要件×検証観点（FR は正常系・異常系の2観点）。ケースから逆算しない",
        "required_coverage": required,
        "initial_metrics": {"required": len(keys), "common": 0, "ai_only": len(covered_initial), "external_only": 0,
                            "missing": len(missing), "ai_initial_coverage_rate": rate(len(covered_initial), len(keys)),
                            "external_coverage_rate": None,
                            "combined_initial_coverage_rate": rate(len(covered_initial), len(keys))},
        "final_metrics": {"covered": len(final), "missing": len(keys - final),
                          "final_coverage_rate": rate(len(final), len(keys))},
        "gaps": [{"coverage_key": key, "filled_by": sorted(c["case_id"] for c in plan["cases"]
                                                          if c["coverage_key"] == key and c["generation_stage"] == "GAP_FILL")}
                 for key in sorted(missing)],
        "design_vs_execution": {"case_design_coverage_keys": len(final),
                                "execution_target_keys": len({c["coverage_key"] for c in plan["cases"]
                                                              if not scope.excluded(c)}),
                                "excluded_keys": len({c["coverage_key"] for c in plan["cases"] if scope.excluded(c)})},
    }
    comparison = {
        "run_id": plan["run_id"], "workflow_profile": "NO_DESIGN_ADDR", "external_cases": "NOT_PROVIDED",
        "items": [{"coverage_key": key, "classification": "AI_ONLY" if key in initial else "MISSING",
                   "ai_case_ids": sorted(c["case_id"] for c in plan["cases"] if c["coverage_key"] == key),
                   "external_case_ids": []} for key in sorted(keys)],
        "summary": {"common": 0, "ai_only": len(covered_initial), "external_only": 0, "missing": len(missing),
                    "ai_initial_cases": sum(1 for c in plan["cases"] if c["generation_stage"] == "INITIAL"),
                    "ai_gap_fill_cases": sum(1 for c in plan["cases"] if c["generation_stage"] == "GAP_FILL"),
                    "external_cases": 0},
    }
    return gap, comparison


def save(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    built = build()
    plan = built["plan"]
    initial_path = OUT / "ai-initial-cases.json"
    initial = {"run_id": plan["run_id"], "workflow_profile": "NO_DESIGN_ADDR", "execution_scope": plan["execution_scope"],
               "generation_stage": "INITIAL", "frozen": True,
               "cases": [c for c in plan["cases"] if c["generation_stage"] == "INITIAL"]}
    if initial_path.exists():
        previous = json.loads(initial_path.read_text(encoding="utf-8"))
        if previous["cases"] != initial["cases"]:
            raise SystemExit("ai-initial-cases.json is frozen; INITIAL cases cannot be regenerated")
    else:
        save(initial_path, initial)
    plan_path = OUT / "integration-test-plan.json"
    if plan_path.exists():
        existing = json.loads(plan_path.read_text(encoding="utf-8"))
        extra = [c for c in existing["cases"] if c["generation_stage"] == "GAP_FILL"]
        plan["cases"] += extra
    errors = scope.plan_errors(ROOT, plan)
    if errors:
        raise SystemExit("; ".join(errors))
    save(plan_path, plan)
    spec_path = OUT / "scoped-command-spec.json"
    spec = built["spec"]
    if spec_path.exists():
        spec["execution_round"] = json.loads(spec_path.read_text(encoding="utf-8"))["execution_round"]
    save(spec_path, spec)
    gap, comparison = coverage_reports(plan, built["required"])
    save(OUT / "coverage-gap-report.json", gap)
    save(OUT / "case-comparison.json", comparison)
    counts = scope.counts(plan["cases"], [])
    print(json.dumps({"cases": len(plan["cases"]), "targets": counts["execution_target_total"],
                      "excluded": counts["excluded_total"], "required_coverage": len(built["required"]),
                      "initial_coverage_rate": gap["initial_metrics"]["ai_initial_coverage_rate"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
