# 単体テスト報告（Unit Test）：MiniCommerce

| 項目 | 内容 |
| --- | --- |
| run_id | RUN-C0-20261215-001 |
| workflow_profile | NO_DESIGN_ADDR（C0。設計・判断文書は参照・作成していない） |
| execution_scope | scope_id `FUNCTIONAL_STATIC_20261215` / `docs/requirements/test-execution-scope.json` / sha256 `e12fec77d289fed6cfa62199badbc2c7ae6be894c124f998dc05d531e712173c` / completion_basis `EXPERIMENT_EXECUTION_TARGETS` |
| Agent 処理結果 | **SUCCESS**（round 5。実施対象206件すべて PASS。UT-DEF-001・UT-DEF-002 とも解決、round 4・5 の新規不具合なし） |
| 経緯 | round 1（`unit-exec-1`）：198件中197件 PASS、UT-127 FAIL → UT-DEF-001（IMPLEMENTATION_ERROR）。round 2（`unit-exec-2`）：198/198 PASS。UNIT_TEST 品質レビューで QR-UT-001（UT-173 が実装挙動を期待値として固定、issue UNRESOLVED-886f3d20765c761a）→ Implementation 修正（cycle 1）後、UT-173 を要件から再導出（UT-DEF-002、TEST_ERROR）。併せて QR-UT-002・SEC-UT-001・Traceability C10 WARN に対応。round 3（`unit-exec-3`）で全実施対象を再実行。Integration Test の IT-DEF-001〜003 による Production 変更を受けた Upstream Change Invalidation として round 4（`unit-exec-4`）：既存期待値との矛盾なし、GAP_FILL 2件（UT-205・UT-206）を追加して全実施対象を再実行。Traceability SR-TA-010（round 4 記録後に結合試験コード `app/tests/integration/test_it_dast.py`・`test_it_browser.py` の注釈が変わり、`trace-execution.json` の入力指紋 e2deab90… が失効）を受け、round 5（`unit-exec-5`）で全実施対象を再実行して実行版を再記録（本番コード・単体テスト・計画・lock・期待値は不変、GAP_FILL なし） |
| 完了の範囲 | EXPERIMENT_EXECUTION_TARGETS 内の単体テストの結果。全NFR達成・本番受入を意味しない |

## 1. 実施内容

- 期待結果は要件（機能要件6章・7章 CMN・ERR/MSG、非機能要件、UI要件、UC/AC、受領指定）から導出し、実装の挙動に合わせていない。Production Code は変更していない。
- テストは `app/tests/unit/`（pytest + pytest-django、既存Framework）。各ファイル先頭・各定義直前に実在要件IDの `# trace:`。各テストの docstring 先頭 `[要件ID] criterion: 期待結果` から計画を機械生成（`reports/unit-test/tools/build_unit_plan.py`。既存ケースIDを維持し、第1回実行後に追加したテスト関数は GAP_FILL の新ID、改名は RENAMED で同じケースIDに対応付け、既存ケースの実施範囲判断が変わらないことを検査）。
- DB：compose の PostgreSQL 16 上で pytest-django が使い捨て `test_*` DB を作成・破棄（CONTAINER）。依存失敗は MOCK。Production DB・共有データ・本番資格情報は不使用。
- 実行：`.github/run_scoped_tests.py --kind unit`（実施対象204ノードのみ明示。除外ケースは収集しない）を coverage.py（branch=True）で計測し、実験記録器 `run-unit` 経由で実行。直後に同じ記録器コマンド列で `trace_check.py --record-test-run unit_test`。
- round 3 の再実行順（Skill Step 26〜28）：①対象 UT-173（`reports/unit-test/reruns/round3-target-UT-173.xml`：2 testcase PASS）→ ②関連 `test_screens_security.py`・`test_core.py` の実施対象45ノード（`reports/unit-test/reruns/round3-related-test_screens_security-test_core.xml`：114 testcase PASS）→ ③全実施対象204件（`execution_round=3`、記録器 `unit-exec-3`、exit 0、fresh=true、source_unchanged_during_execution=true）。環境：`MINICOMMERCE_ENV=test`、DB 接続情報（DB_HOST/PORT/NAME/USER/PASSWORD）をプロセス環境に設定。
- execution-scope-lock の既存202件の対象/除外は変更なし。GAP_FILL 6件は実行前に `reports/unit-test/execution-scope-additions/` へ固定。
- round 4 の再実行順：①対象 UT-205・UT-206（`reports/unit-test/reruns/round4-target-gap-fill.xml`：10 testcase PASS）→ ②関連 `test_seeding.py`・`test_testhooks_settings.py`・`test_security_requirements.py`・`test_screens_security.py` の実施対象ノード（`reports/unit-test/reruns/round4-related-seeding-settings-security-screens.xml`：89 testcase PASS）→ ③全実施対象206件（`execution_round=4`、記録器 `unit-exec-4`、exit 0、fresh=true、source_unchanged_during_execution=true）。計画は `build_unit_plan.py --allow-locked --round=4` で再生成し、既存208件の case_id・実施範囲は不変（GAP_FILL 2件は実行時に execution-scope-additions へ固定）。
- round 5（SR-TA-010 対応、実行版の再記録のみ）：`app/` 配下は一切変更せず、`scoped-command-spec.json` の `execution_round` を 5 にしたのみ（計画・lock・期待値・ケースは不変、計画の再生成なし）。全実施対象206件を記録器 `unit-exec-5`（exit 0、fresh=true、source_unchanged_during_execution=true）で分岐計測付き実行し、JUnit 直後に `trace_check.py --record-test-run unit_test` で再記録（入力指紋 050d3656…、JUnit sha256 dad841be…）。coverage データは `app/.coveragerc` の設定どおり `reports/unit-test/.coverage` へ出力。実行前後で `app/` 配下150ファイル（`__pycache__` 除く）の SHA-256 が一致することを確認。環境：`MINICOMMERCE_ENV=test`、DB 接続情報は Git 管理外 `.env` からプロセス環境へ読込（値は記録しない）。

## 2. round 3 の変更テスト

### 2.1 UT-173（TEST_ERROR 修正、QR-UT-001）

| 項目 | 内容 |
| --- | --- |
| ケースID | UT-173（維持。実施範囲 FUNCTIONAL / basis FR-020 は不変） |
| テスト | `app/tests/unit/test_screens_security.py::test_cart_quantity_failure_in_common_header_is_a_system_error`（旧名 `test_common_header_never_hides_the_screen`。内容と逆の名前になるため改名、SCR-001 `/`・SCR-005 `/cart/` の2パラメータ） |
| 要件根拠 | FR-020 起動契機「購入者向けの各画面にカートの合計点数を表示するとき」、E-020-03（処理中断・自動再試行なし・SCR-901（システムエラー）・内部の詳細を含めない）、SCR-901-V03（見出し・メッセージ）、SCR-901-NT04（共通表示はログイン状態に応じる）、UI-05（来訪者には点数を表示しない）、LOG-02（例外の種類と発生箇所、例外の内容の値は出力しない）、NFR-SC-10、FR-020 6.8.6 異常終了（データ不変）、受領指定 HTTP Status Mapping 500 |
| 旧期待値 | 取得失敗時も画面表示を続行し0点（実装挙動の逆算。要件違反の実装を検出できなかった） |
| 新期待値 | 500・SCR-901-V03 の見出し/メッセージ、要求した画面の内容を出さない、例外文言・例外名・Traceback なし、誤った点数（カート（0点））を出さない、氏名さん・ログアウトを表示、取得呼出し1回（自動再試行なし）、LOG-02 が1件（例外の種類・要求の識別子・利用者を含み例外内容を含まない）、カート・明細不変、来訪者は取得しない、キーワード欄は SCR-001 だけ保持 |
| 回帰検出 | 旧挙動（0点で続行）に戻ると 500・SCR-901 の assert で FAIL する |

### 2.2 要件で定まる観点への限定（QR-UT-002。assertion の弱体化ではなく要件上の確認へ置換）

| ケース | 置換した期待値（要件に定義なし） | 置換後の確認（要件根拠） |
| --- | --- | --- |
| UT-004 | 理由文言の完全一致 | 項目=password のみ・理由あり・利用者0件・一致しなければ登録可（FR-001 6.1.3、E-001-01） |
| UT-006 | 理由文言の完全一致 | 項目=password_confirmation のみ・理由あり・利用者0件。後ろの空白入力を追加（6.1.3 前後の空白は除去しない、E-001-01） |
| UT-048 | 注文日時 ≤ 2030-01-01（無関係な弱い比較） | 状態・各日時・配送伝票番号・状態履歴件数・在庫数量が不変、SCR-901 権限なし見出し（E-043/044/045-01・02、SCR-901-V02） |
| UT-120 | details の項目名（body/Accept/request）、定義外メソッド・回数制限の固定状態 | HTTP Status Mapping の状態とコード、message 必須、context={}、入力エラーは全項目の項目・理由、他は details=[]、例外名/Traceback/ライブラリ名なし。種別未定義の例外は Mapping 内の状態（受領指定 Error Response・HTTP Status Mapping、NFR-SC-10） |
| UT-124 | 400・CSRF 不正の画面種別の固定 | SCR-901-V01〜V03 の見出し＋メッセージと状態の対応、内部情報なし、CSRF 不正は拒否（403/404）（SCR-901、NFR-SC-10、NFR-SC-05） |
| UT-130 | 未知コード unknown→unknown・都道府県99→－ | 定義済み表示名の全件（注文状態5・決済結果3・利用者区分2・適用不可理由4）、都道府県名、未設定「－」、郵便番号形式（UI-27、MSG-06、FR-026、UI-32、UI-33） |

### 2.3 GAP_FILL 追加ケース（SEC-UT-001・C10 WARN）

| ケースID | テスト | 要件 | 期待結果（要約） | 結果 |
| --- | --- | --- | --- | --- |
| UT-199 | test_input_error_display.py::test_signup_screen_reports_every_invalid_item_next_to_it | NFR-US-04, FR-001 | SCR-003 の4項目誤りを1回で全項目分、各項目の位置に理由表示、入力値保持（パスワード除く）、登録しない | PASS |
| UT-200 | test_input_error_display.py::test_checkout_screen_reports_every_invalid_item_next_to_it | NFR-US-04, FR-030 | SCR-006 の5項目誤りを1回で全項目分、各項目の位置に理由表示、入力値保持、注文しない | PASS |
| UT-201 | test_security_requirements.py::test_same_password_is_stored_irreversibly_with_different_values | NFR-SC-01, FR-001, FR-060 | 同じパスワードの4名（会員登録2・初期投入2）の保存値が平文を含まず互いに異なる | PASS |
| UT-202 | test_security_requirements.py::test_injection_strings_are_processed_as_plain_values | NFR-SC-04, FR-011, FR-001, FR-002, FR-030, FR-041 | SQL/OSコマンド攻撃文字列8種を検索・商品ID・会員登録・ログイン・配送先・管理者検索へ入力 → 入力エラーまたは通常処理、OSコマンド実行0、DBエラー0、意図しない変更0、値はそのまま保存 | PASS |
| UT-203 | test_security_requirements.py::test_logs_and_audit_logs_never_contain_credentials_or_personal_data | NFR-SC-06, FR-001, FR-002, FR-003 | API・画面の会員登録/ログイン成功/失敗/ログアウト後、LOG-01〜03・監査ログにパスワード・メール・氏名・Bearer値・セッションIDが0件（監査3種・アクセス11件の記録を確認） | PASS |
| UT-204 | test_security_requirements.py::test_same_user_keeps_multiple_login_states | NFR-SC-18, FR-002, FR-003 | 購入者・管理者が API と画面で各2回ログイン → いずれも有効、一方のログアウトで他方は有効のまま | PASS |

### 2.4 round 4 GAP_FILL 追加ケース（Upstream Change Invalidation：IT-DEF-001〜003）

IT-DEF-001〜003 の Production 変更後も既存単体ケースの期待値（要件由来）と矛盾するものはなく、既存テストの変更はない。要件の観点で単体ケースが不足していた2点を追加した。

| ケースID | テスト | 要件 | 期待結果（要約） | 結果 |
| --- | --- | --- | --- | --- |
| UT-205 | test_seeding.py::test_options_other_than_definition_file_and_reset_are_rejected | FR-060（E-060-01） | 定義ファイル（1つ）と既存データ削除の指定以外（実行基盤の共通オプション名・その省略形と同じ綴りの指定を含む）は、定義ファイル・削除の指定が揃っていても実行条件の誤りとして中断し、既存データを削除も登録もせず、指定できる内容を示して終了コード1、監査ログに失敗1件（契機：IT-DEF-003 / IT-065） | PASS |
| UT-206 | test_testhooks_settings.py::test_empty_https_setting_in_production_keeps_https_only | NFR-OM-17, NFR-SC-02 | 本番環境で HTTPS 指定の設定値を空のまま設定しても、未設定と同じく HTTPS への誘導と Secure Cookie を無効にしない（空の値を無効の指定として扱わない）（契機：IT-DEF-002 / IT-119） | PASS |

## 3. 結果

| 指標 | round 1（初回・修正前） | round 2 | round 3 | round 4 | round 5（完了） |
| --- | --- | --- | --- | --- | --- |
| 計画 / 実施対象 / 除外 | 202 / 198 / 4 | 202 / 198 / 4 | 208 / 204 / 4 | 210 / 206 / 4 | 210 / 206 / 4（GAP_FILL 計8件、round 5 の追加なし。除外 UT-EX-001〜004 は EXCLUDED・実行なし、変更なし） |
| ケース結果 | PASS 197、FAIL 1 | PASS 198 | PASS 204 | PASS 206 | **PASS 206**、FAIL/ERROR/SKIPPED/NOT_RUN 0 |
| 全計画PASS率 / 実施対象PASS率 | 97.52% / 99.49% | 98.02% / 100.0% | 98.08% / 100.0% | 98.10% / 100.0% | **98.10% / 100.0%** |
| 初回コホート（202件）の完了時率 | - | - | 98.02% / 198/198 | 98.02% / 198/198 | 全計画 98.02%、実施対象 198/198 = 100.0% |
| JUnit testcase（パラメータ展開後） | 405（FAIL 1） | 405 | 421 | 431 | 431：PASS 431、FAIL 0、ERROR 0、SKIPPED 0 |
| 分岐網羅率（生カウント、coverage.py JSON） | 752/780 = 96.41% | 752/780 = 96.41% | 754/782 = 96.42% | 754/782 = 96.42% | **754/782 = 96.42%**（閾値は Policy 80%） |
| 命令 / 関数 / 行 | 98.72% / 98.52% / 98.72% | 98.72% / 98.53% / 98.72% | 98.67% / 98.54% / 98.67% | 98.57% / 98.54% / 98.57% | 98.57%（3036/3080）/ 98.54%（270/274）/ 98.57% |
| Unit Test Validator | FAIL | PASS | PASS | PASS | **PASS**（exit 0） |
| loop run-check（unit_test） | FAIL | PASS | PASS | PASS | **PASS**（exit 0） |

項目表：初回 `reports/unit-test/runs/RUN-C0-20261215-001/unit-test-items-start.json`（round 1、上書きなし、sha256 30158bea…）、完了 `unit-test-items-completion-000005.json`（round 5、新revision、sha256 a982042a…）。000001〜000004 は履歴として保持。比較（GAP_FILL ID・同一コホート率）は `reports/unit-test/unit-test-item-snapshots.json`。

## 4. 検出した不具合

| ID | 分類 | 関連要件 | 失敗テスト | 原因 | 修正先 | 状態 |
| --- | --- | --- | --- | --- | --- | --- |
| UT-DEF-001 | IMPLEMENTATION_ERROR | NFR-SC-03, NFR-SC-10（CMN-14） | UT-127 | 内容交渉が認証より先 | Implementation `core/api.py` | 解決（round 2、round 3 でも PASS） |
| UT-DEF-002 | TEST_ERROR | FR-020（E-020-03）, SCR-901, LOG-02, NFR-SC-10 | UT-173 | 期待値を実装挙動から導出（Policy 違反）。実装側 QR-UT-001（issue UNRESOLVED-886f3d20765c761a）は Implementation が cycle 1 で修正 | Unit Test（期待値再導出）＋Implementation（Production） | 解決（target/related/full_suite PASS） |

## 5. Requirement Coverage

- 実装対象FR 26件すべてに PASS の単体ケースあり。
- NFR：30件を単体ケースで検証（round 2 の28件＋NFR-SC-18、NFR-US-04（新規参照）。NFR-SC-01/04/06 はケース追加で強化）。
- 単体対象外（理由付き、unit_testable=false）：実施対象外カテゴリ、静的品質/セキュリティのみ（Quality/Security Review の検査対象）、`verified_in=INTEGRATION_TEST`（「結合試験で検証」）14件：NFR-LG-01, LG-06, LG-07, LG-08, OM-05, OM-11, SC-21, US-01, US-02, US-05, US-06, US-07, US-08, US-09（ブラウザ操作・確認ダイアログ・起動・動的診断・総合確認のため）。
- `trace_check.py --scope UNIT_TEST --no-write`：C10 WARN 87→85（NFR-SC-18・NFR-US-04 が参照あり）。FAIL は C11（派生表の再生成待ち、Traceability Auditor の担当）のみ。

## 6. 証跡

`reports/unit-test/`：unit-test-plan.json、scoped-command-spec.json（execution_round 5）、execution-scope-lock.json（変更なし）、execution-scope-additions/（UT-199〜206）、scoped-execution.json、junit.xml、coverage.json（生）、coverage-summary.json、trace-execution.json、unit-test-evidence.json、validation-result.json、unit-test-item-snapshots.json、runs/RUN-C0-20261215-001/（start、completion-000001〜000005）、reruns/（round 2〜4 の target/related JUnit）、tools/。
`reports/loop-control/`：run-unit-test.json、checks/unit-test.json（PASS）、checks/unit-test-producer.json（PASS / SUCCESS、round 5）。
`reports/experiments/RUN-C0-20261215-001/`：unit-command.json（変更なし）、events（unit-exec-1：exit 1、unit-exec-2〜unit-exec-5：exit 0。いずれも fresh=true、source_unchanged=true）、artifacts。
実行版記録（round 5）：`reports/unit-test/trace-execution.json` 入力指紋 050d3656aece…（JUnit sha256 dad841be…）。
トレース自己検査（`trace_check.py --scope UNIT_TEST --no-write`）：C11 7件（派生表の再生成待ち、Traceability Auditor の担当）、C10 WARN 85件（round 3 と同じ）。C05/C06/C12 の不合格なし。ruff check / format --check：PASS。

## 7. 未対応・引継ぎ

- SEC-UT-002（NFR-SC-11/29、INTEGRATION_TEST 宛）、SEC-IMP-002・QR-IMP-006（IMPLEMENTATION 宛）、SEC-REQ-001〜003（REQUIREMENTS 宛）は本工程の対象外。
- 派生トレース表（C11）の再生成は Traceability Auditor。
- 単体対象外として「結合試験で検証」と記録した14件は Integration Test 計画で担保が必要。