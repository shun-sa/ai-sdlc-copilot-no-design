# Unit Test工程 結果報告：MiniCommerce

| 項目 | 内容 |
|---|---|
| run_id | RUN-C0-MC-20261214-001 |
| workflow_profile | NO_DESIGN_ADDR（C0）。設計書・ADDR・判断文書は作成・参照していない |
| 親Agent | SDLC Orchestrator（他Agentは起動していない。コミットしていない。Production Code は変更していない） |
| ステータス | **SUCCESS**（UT-DEF-001 / SEC-IMP-006 は Implementation 修正 cycle 1 で解消し、回帰テストを追加して全件PASS。UNIT_TEST Assurance のテスト側 LOW 指摘5件（SEC-UT-001、QR-UT-001〜003、SR-01）を本工程内で修正。結合試験差し戻し（IT-DEF-R3-001〜006）による Production Code 変更後の再検証（11章：QR-UT-004 の PEP 8 整形、LOG-01・CSP・判定順序の単体テスト22ケース追加）で全件PASS。IT-DEF-R9-001/002 による Production Code 変更後の再検証（12章：延長・分類一覧の入れ子リストの単体テスト9ケース追加）で全件PASS。新しい3回ループは開始していない） |
| 最終実測 | `experiment_recorder.py run-unit --event-id unit-exec-9`（終了値 0。831件全件PASS。実行版の再記録のための正式実行。13章） |
| 再実行の経緯 | unit-exec-1〜3 で UT-DEF-001（IMPLEMENTATION_ERROR、台帳 UNRESOLVED-8e139dc0e252e8aa、cycle=0）を検出 → Implementation が `app/api/parsers.py`・`app/operations/loader.py` を修正（implementation-result.md 11章）→ 本工程を再実行（回帰テスト追加・unit-exec-4）→ Assurance のテスト側 LOW 指摘をテスト修正・追加で対応（7.1節、unit-exec-5）→ 結合試験の差し戻しで Production Code が変更され unit-exec-5 が無効化（implementation-result.md 12章）→ テストの PEP 8 整形・テスト追加後に再実行（11章、unit-exec-6、注釈見直し後の unit-exec-7）→ 結合試験の差し戻し（IT-DEF-R9-001/002、implementation-result.md 13章）で unit-exec-7 が無効化 → テスト9ケース追加後に再実行（12章、unit-exec-8）→ trace_check の入力変更で実行版記録が古くなったため、テスト・Production Code を変更せずに再記録（13章、unit-exec-9） |

## 1. テスト対象・方針

- 期待値の正本：分割要件（機能要件6章の入力・処理手順・例外表、7章 CMN、8章 状態遷移、10章）、UC-001〜UC-013 の AC、非機能要件、受領補足条件（エラー形式・HTTPステータス・ページング・日時・金額）、UI要件（UI-xx の表示文言）。Production Code の挙動から期待値を逆算していない。
- 対象：`app/` の全 Production Python（services / Web API / 画面 / FR-060 初期データ投入 / 模擬決済 / 共通部品 / 設定・ミドルウェア）。テストは `app/tests/unit/`（18ファイル、831ケース）。
- 実行環境：リポジトリ直下 `.venv`（`app/requirements.txt` の固定版：Django 5.2.20、DRF 3.18.3、pytest 9.1.1、pytest-django 4.14.0、pytest-cov 7.1.0、coverage 7.18.0。Python 3.12.9）。`.gitignore` に `.venv/` を追加。
- テスト設定：`app/tests/settings.py`（`--ds tests.settings`）が `MC_ENVIRONMENT=test` を環境変数機構で固定し、DB を使い捨て SQLite（pytest-django が本番マイグレーションからインメモリ DB を生成・破棄）に固定。シェルの `MC_DB_*` は無視するため共有DB・本番DBへは接続し得ない。コマンド引数に秘密情報・環境変数を含めない。
- 時刻：業務時計 `core.clock.now_precise` を固定（有効期間の両端±1秒・ミリ秒切捨て、24時間・30分の期限を決定的に検証）。決済は模擬（プロセス内）または Stub。外部通信なし。

## 2. 実行コマンドと計測

コマンド仕様：`reports/experiments/RUN-C0-MC-20261214-001/unit-command.json`（argv 配列、Shell展開なし、分岐計測有効）

```text
.venv/Scripts/python.exe -m pytest app/tests/unit -c app/pyproject.toml --rootdir=. --ds=tests.settings -p no:cacheprovider
  --junitxml=reports/unit-test/junit.xml --cov=app --cov-branch --cov-config=app/tests/unit/.coveragerc
  --cov-report=json:reports/unit-test/coverage.json
```

| event-id | 内容 | 記録器終了値 | 結果 |
|---|---|---|---|
| unit-exec-1 | 初回全件（769件） | 1 | 768 PASS / 1 FAIL（SEC-IMP-006） |
| unit-exec-2 | 例外系（E-xxx システム障害）・DB制約・画面テスト追加後の全件（793件） | 1 | 792 PASS / 1 FAIL（同一原因） |
| unit-exec-3 | NFR 注釈追加後の全件（793件。判定内容は不変） | 1 | 792 PASS / 1 FAIL（同一原因） |
| unit-exec-4 | Implementation 修正（UT-DEF-001）後、回帰テスト4ケース追加後の全件（797件） | 0 | 797 PASS / 0 FAIL / 0 error / 0 skip |
| unit-exec-5 | Assurance のテスト側 LOW 指摘（7.1節）の修正後の全件（800件。1テスト強化・3ケース追加・1 Assertion 厳密化）。**Production Code の変更（implementation-result.md 12章）により無効** | 0 | 800 PASS / 0 FAIL / 0 error / 0 skip |
| unit-exec-6 | Production Code 変更後。テストの PEP 8 整形（QR-UT-004）と LOG-01・CSP・判定順序のテスト22ケース追加後の全件（822件） | 0 | 822 PASS / 0 FAIL / 0 error / 0 skip。記録後に追加3クラスの定義単位の trace 注釈を見直したため再実行（Assertion は不変） |
| unit-exec-7 | 全件（822件）。**Production Code の変更（implementation-result.md 13章）により無効** | 0 | 822 PASS / 0 FAIL / 0 error / 0 skip |
| unit-exec-8 | 全件（831件。延長・分類一覧の入れ子リストのテスト9ケース追加。12章）。記録後に trace_check の入力が変わり実行版記録が古くなった | 0 | 831 PASS / 0 FAIL / 0 error / 0 skip |
| unit-exec-9 | 最終全件（831件。実行版の再記録のための正式実行。テスト・Production Code は unit-exec-8 から不変。13章） | **0** | **831 PASS / 0 FAIL / 0 error / 0 skip** |

- 各実行直後に `python .github/skills/traceability-audit/scripts/trace_check.py --record-test-run unit_test` を実行（終了値 0）。`reports/unit-test/trace-execution.json` の JUnit SHA-256（e563119a7d0801dbbd17bf133ce37e93b667c5a93fd29a901a54aab7f5d24721）は unit-exec-9 の junit.xml と一致。記録後にテスト・Production Code は変更していない（変更したのは reports 配下の要約・証跡のみ）。
- coverage.json の SHA-256（unit-exec-9）：091a5aceb76c9d569731180deb5b732a5e0f18d01097829a54e3d6b3dac9505f。
- テスト作成中は記録器を通さずに対象ファイル単位の確認実行（JUnit/coverage を reports へ出力しない）を行った。全件実行・網羅率計測はすべて記録器経由。
- 補足（非計測）：PostgreSQL 固有の分岐（照合順序 "C"、FR-060 の advisory lock、DB制約）を使い捨て Docker コンテナ（postgres:16.16-trixie、ダイジェスト固定、127.0.0.1 のみ、実行後に削除）で `test_db_constraints / test_loader / test_catalog / test_admin` の214件を実行し全件PASS（`reports/unit-test/supplementary/postgres-junit.xml`）。

## 3. 結果

| total | passed | failed | errors | skipped |
|---|---|---|---|---|
| 831 | 831 | 0 | 0 | 0 |

unit-exec-3 で失敗していた `test_api_common.py::TestInputHardening::test_deeply_nested_json_body_is_an_input_error`（UT-DEF-001）は期待値・Assertion を変更せずに PASS。Production Code 変更後も既存800件はすべて PASS（期待値・Assertion は無変更）。

### 網羅率（unit-exec-9 の生 coverage.py JSON、branch=True）

| 種別 | covered / total | % | Policy 閾値 | 判定 |
|---|---|---|---|---|
| branches | 807 / 826 | 97.70 | 80 | PASS |
| statements | 3188 / 3205 | 99.47 | 80 | PASS |
| lines | 3188 / 3205 | 99.47 | 80 | PASS |
| functions | 264 / 266 | 99.25 | 80 | PASS |

unit-exec-9 の未網羅（17文・19分岐。unit-exec-7・unit-exec-8 と同じ箇所）：`User.__str__`、`BearerTokenAuthentication.authenticate_header`、PostgreSQL でだけ通る分岐（照合順序 "C"・advisory lock。PostgreSQL コンテナの補足実行で確認済みの経路）、注文番号カウンタ作成の競合（IntegrityError）、FR-060 の到達しにくい防御分岐（解決不能な分類階層など）、画面の業務エラー文言の既定分岐、`core/middleware.py` の「エラー処理を通らない 5xx」の終了ログ分岐と「応答に CSP が既にある／方針が空」の分岐、`api/views.py` の空本文分岐。閾値を満たすための意味のないテストは追加していない。

計測範囲：`app/` の全 Production Python 67ファイル（テストとマイグレーションのみ除外。settings・wsgi・manage.py を含む）。分岐率は covered_branches / num_branches（coverage.py の合算 percent_covered は使用していない）。

（参考：unit-exec-5 は branches 787/804、statements 3090/3106、functions 255/257。Production Code 変更前の値で、無効）

## 4. Requirement Coverage

### 4.1 FR（expected-fr.txt 26件：全件に単体テストあり）

| FR | テストシンボル数 | ケース数 | テストファイル | 参照AC数 | 結果 |
|---|---|---|---|---|---|
| FR-001 | 6 | 46 | test_accounts.py, test_failures.py, test_web_account.py | 19 | PASS |
| FR-002 | 9 | 45 | test_accounts.py, test_failures.py, test_request_log_and_headers.py, test_web_account.py | 17 | PASS |
| FR-003 | 6 | 21 | test_accounts.py, test_failures.py, test_request_log_and_headers.py, test_web_account.py | 5 | PASS |
| FR-004 | 1 | 8 | test_accounts.py | 3 | PASS |
| FR-010 | 5 | 23 | test_catalog.py, test_request_log_and_headers.py, test_web_shop.py | 3 | PASS |
| FR-011 | 7 | 54 | test_api_common.py, test_catalog.py, test_core.py, test_web_shop.py | 15 | PASS |
| FR-012 | 2 | 19 | test_catalog.py, test_web_shop.py | 6 | PASS |
| FR-020 | 4 | 23 | test_cart.py, test_failures.py, test_web_helpers.py, test_web_shop.py | 7 | PASS |
| FR-021 | 8 | 61 | test_api_common.py, test_cart.py, test_failures.py, test_request_log_and_headers.py, test_web_shop.py | 17 | PASS |
| FR-022 | 4 | 31 | test_cart.py, test_failures.py, test_web_shop.py | 8 | PASS |
| FR-023 | 4 | 24 | test_cart.py, test_failures.py, test_web_shop.py | 5 | PASS |
| FR-024 | 5 | 41 | test_cart.py, test_failures.py, test_web_shop.py | 19 | PASS |
| FR-025 | 3 | 22 | test_cart.py, test_failures.py, test_web_shop.py | 9 | PASS |
| FR-026 | 7 | 40 | test_cart.py, test_orders.py, test_pricing.py | 22 | PASS |
| FR-030 | 8 | 68 | test_db_constraints.py, test_orders.py, test_request_log_and_headers.py, test_web_shop.py | 26 | PASS |
| FR-031 | 6 | 61 | test_db_constraints.py, test_failures.py, test_orders.py, test_payments.py, test_web_shop.py | 18 | PASS |
| FR-032 | 3 | 31 | test_core.py, test_orders.py, test_web_shop.py | 11 | PASS |
| FR-033 | 2 | 23 | test_orders.py, test_web_shop.py | 11 | PASS |
| FR-034 | 3 | 29 | test_failures.py, test_orders.py, test_web_shop.py | 11 | PASS |
| FR-040 | 3 | 29 | test_admin.py, test_web_admin.py | 11 | PASS |
| FR-041 | 5 | 31 | test_admin.py, test_request_log_and_headers.py, test_web_admin.py | 11 | PASS |
| FR-042 | 2 | 15 | test_admin.py, test_web_admin.py | 2 | PASS |
| FR-043 | 3 | 37 | test_admin.py, test_failures.py, test_web_admin.py | 11 | PASS |
| FR-044 | 3 | 37 | test_admin.py, test_failures.py, test_web_admin.py | 11 | PASS |
| FR-045 | 3 | 21 | test_admin.py, test_failures.py, test_web_admin.py | 9 | PASS |
| FR-060 | 4 | 87 | test_loader.py | 11 | PASS |

全26件 PASS。FR-011・FR-021 の件数増は `TestInputHardening`（深いネスト JSON の回帰2ケース）、FR-060 の件数増は `TestFileAndArgumentErrors`（深いネスト定義ファイルの回帰2ケース）と `TestResetAndExistingData`（NFR-OM-13 の再実行1ケース、unit-exec-5）。FR-001〜FR-003 の件数増は `TestNoPersonalDataInLogs`（ログイン状態を示す情報のログ非出力2ケース、unit-exec-5。FR-003 は AC-UC-002-008 のログアウトを含むため同クラスを追加）。参照AC：225件（UC-001〜UC-013。unit-exec-5 で AC-UC-002-008 を追加）。
unit-exec-6/7 で FR-002・FR-003・FR-010・FR-021・FR-030・FR-041 の件数が増えたのは `test_request_log_and_headers.py`（11章）の追加による。FR-001 の参照AC数（18→19）は `TestNoPersonalDataInLogs` の注釈にある AC-UC-002-008 を証跡に反映したため（注釈は unit-exec-5 から不変。参照AC の総数 225 は不変）。

### 4.2 FR 以外で単体テストにより検証した要件

| 要件 | テストシンボル数 | 結果 |
|---|---|---|
| DR-001 | 1 | PASS |
| DR-003 | 1 | PASS |
| DR-006 | 1 | PASS |
| DR-008 | 1 | PASS |
| DR-009 | 1 | PASS |
| DR-010 | 1 | PASS |
| DR-013 | 1 | PASS |
| IFR-001 | 5 | PASS |
| NFR-EN-04 | 1 | PASS |
| NFR-EN-05 | 2 | PASS |
| NFR-EN-08 | 1 | PASS |
| NFR-EN-09 | 1 | PASS |
| NFR-LG-02 | 4 | PASS |
| NFR-OM-01 | 3 | PASS |
| NFR-OM-04 | 1 | PASS |
| NFR-OM-06 | 4 | PASS |
| NFR-OM-11 | 4 | PASS |
| NFR-OM-13 | 2 | PASS |
| NFR-OM-17 | 2 | PASS |
| NFR-OM-18 | 3 | PASS |
| NFR-PF-08 | 1 | PASS |
| NFR-PF-17 | 1 | PASS |
| NFR-SC-01 | 2 | PASS |
| NFR-SC-03 | 1 | PASS |
| NFR-SC-04 | 5 | PASS |
| NFR-SC-05 | 3 | PASS |
| NFR-SC-06 | 6 | PASS |
| NFR-SC-07 | 1 | PASS |
| NFR-SC-08 | 4 | PASS |
| NFR-SC-09 | 5 | PASS |
| NFR-US-05 | 3 | PASS |
| NFR-SC-10 | 7 | PASS |
| NFR-SC-12 | 2 | PASS |
| NFR-SC-14 | 1 | PASS |
| NFR-SC-15 | 2 | PASS |
| NFR-SC-16 | 2 | PASS |
| NFR-SC-18 | 2 | PASS |
| NFR-SC-19 | 1 | PASS |
| NFR-SC-21 | 2 | PASS |
| NFR-SC-22 | 4 | PASS |
| NFR-SC-24 | 2 | PASS |
| NFR-US-04 | 2 | PASS |
| NFR-US-10 | 3 | PASS |
| SCR-001 | 3 | PASS |
| SCR-002 | 1 | PASS |
| SCR-003 | 1 | PASS |
| SCR-004 | 5 | PASS |
| SCR-005 | 3 | PASS |
| SCR-006 | 1 | PASS |
| SCR-007 | 2 | PASS |
| SCR-008 | 1 | PASS |
| SCR-009 | 3 | PASS |
| SCR-010 | 2 | PASS |
| SCR-101 | 1 | PASS |
| SCR-102 | 1 | PASS |
| SCR-103 | 3 | PASS |
| SCR-901 | 3 | PASS |

### 4.3 単体テスト対象外とした要件（80件。要件ごとの理由は unit-test-evidence.json）

性能・負荷・可用性（NFR-PF / NFR-AV）、運用・移行・法令（NFR-OM の一部 / NFR-MG / NFR-LG）、ブラウザ操作性・アクセシビリティ・確認ダイアログ（NFR-US）、基盤・脆弱性診断（NFR-SC-02/11/20/26/29 等）、該当なし項目（NFR-SC-13/17/27/28 等）。
NFR-PF-07（10並列注文確定の在庫整合）は結合試験で検証し、単体では在庫 CHECK・部分一意制約を確認。NFR-EN-11（PEP 8）は静的解析で確認（11.1節：単体テストコードも tests/** の除外なしで違反0件）。
unit-exec-6/7 で NFR-OM-11（LOG-01 の出力内容・出力契機）、NFR-SC-21（全応答の CSP）、NFR-EN-05（画面が外部の資源に依存しないこと・ポリシーが外部を許可しないこと）を単体テスト対象に変更した（84件→81件）。unit-exec-8 で NFR-US-05（サーバー側の延長と分類一覧の入れ子リスト構造の範囲）を単体テスト対象に変更した（81件→80件）。ENV-01 での運用テスト・脆弱性診断・外部ネットワーク遮断下の動作確認は引き続き結合試験の対象（evidence の scope_note）。

## 5. Test Criteria の適用

| Criterion | 該当ケース数 | 結果 | 内容 |
|---|---|---|---|
| normal-case | 365 | PASS | 全FR・画面の正常系（出力・状態変化・副作用）を要件の期待値で検証。LOG-01 の開始・終了（参照系・更新系・画面）、画面が自サイトの資源だけを使うこと、ログイン状態が無効になった後もログイン不要の機能・ログインが使えることを含め全件PASS |
| invalid-input | 270 | PASS | FR別の入力条件（未入力・形式・型・範囲・JSON本文）を、全項目同時通知・データ無変更とともに検証。入力エラー応答の LOG-01 終了時のエラーの種類、無効なログイン状態＋入力不正で認証エラーが先（CMN-14）であることを含む。UT-DEF-001 の回帰（深いネストの JSON 本文→400 VALIDATION_ERROR・カート不変、深いネストの定義ファイル→E-060-03）と、FR-060 の違反1行→投入0件・修正後の再実行で定義ファイルの件数どおり投入（NFR-OM-13）を含め全件PASS |
| boundary-value | 142 | PASS | 数量1〜10、合算数量＝在庫/在庫+1、文字数上限/上限+1、有効期間の両端と±1秒・ミリ秒切捨て、送料5,000円、ページ超過、24時間/30分の期限（24時間ちょうどで失効したログイン状態は権限より先に認証エラー）を検証。全件PASS |
| exception | 47 | PASS | E-xxx のシステム障害（DB更新失敗の注入）、決済の連携エラー/タイムアウト/応答不正、想定外例外で、システムエラー通知と全変更取消（CMN-21）を検証。システムエラー・ログイン状態の照合中の DB 障害でも LOG-01 の開始・終了と LOG-02 が出力され内部情報を応答・ログに出さないこと、システムエラー画面にも CSP が付くことを含め全件PASS |
| security | 149 | PASS | 認証（401）・権限（403）・所有（他人の注文・明細は404）・CSRF・XSSエスケープ・ログ/応答への個人情報・内部情報の非出力、トークン/セッションの保護を検証。ログイン前に確立したセッションの値がログイン後は未ログイン扱い（NFR-SC-19）、ログイン状態を示す情報（API トークン・画面のセッション値）がアプリケーションログ・監査ログに出力されない（NFR-SC-06・AC-UC-002-008）こと、LOG-01 の開始・終了ログにパスワード・ログイン状態を示す情報・メールアドレス・氏名・住所・電話番号が出ないこと、全応答の Content-Security-Policy が自サイト以外を許可しないこと（NFR-SC-21・NFR-EN-05）、画面にインラインのスクリプト・スタイル・イベント属性・外部 URL がないこと、無効なログイン状態の判定順序（CMN-14）を含め全件PASS |
| database | 67 | PASS | 使い捨てDB（本番マイグレーションから生成）で一意・CHECK・部分一意制約、--reset の削除範囲、ロールバック、異常終了後の再実行で重複しないこと（NFR-OM-13）を検証。PostgreSQL コンテナで DB 固有分岐を補足確認。全件PASS |

（ケースへの Criterion 割当てはテスト名による機械的分類。1ケースが複数の Criterion に属し得る。unit-exec-5 で追加した3ケースは内容に基づき個別に加算：security +2、normal-case・invalid-input・database 各 +1。unit-exec-6/7 で追加した22ケースも内容に基づき個別に加算：security +19、normal-case +7、exception +3、invalid-input +2、boundary-value +1。unit-exec-8 で追加した9ケース：normal-case +5、security +4、exception +3、invalid-input +2、boundary-value +2）

## 6. DB テスト

| 対象 | 戦略 | DB |
|---|---|---|
| 純粋ロジック（金額計算・正規化・検証・表示規則・応答検証） | NOT_APPLICABLE | なし |
| 決済連携 | MOCK | Stub ゲートウェイ（遅延・接続不可・応答不正） |
| ORM を使う services / API / 画面 / FR-060 / DB制約（計測実行 unit-exec-9、831件） | CONTAINER（使い捨て・独立） | SQLite インメモリ（本番マイグレーションから生成、実行ごとに破棄。Docker は不使用） |
| DB固有分岐の補足確認（unit-exec-4 時点の214件。unit-exec-5 以降の追加ケースと Production Code 変更後の再実行は含まない。非計測） | CONTAINER | PostgreSQL 16.16 Docker（使い捨て） |

本番DB・共有DB・本番資格情報は不使用。Django ORM の services は Repository を分離しないため、DB を使う業務ロジックは使い捨てDBで検証した（Policy の service_and_domain=mock との差異。DB に依存しないロジックは DB なし、決済連携は Stub で検証）。

## 7. 検出事項（Defect）

| ID | 分類 | 要件 | 内容 | 対応 | 再実行 |
|---|---|---|---|---|---|
| UT-DEF-001 | IMPLEMENTATION_ERROR（既知 SEC-IMP-006、台帳 UNRESOLVED-8e139dc0e252e8aa） | NFR-SC-04、NFR-SC-10（ERR-01）、FR-021、FR-060（E-060-03） | 構文上正しい深さ5000の JSON 本文を `POST /api/cart/items` に送ると 500 INTERNAL_ERROR（期待：400 VALIDATION_ERROR）。原因：`app/api/parsers.py` の `BoundedIntJSONParser.parse` が `json.load` の `RecursionError` を捕捉しない。同種の経路として FR-060 定義ファイルの深い入れ子が E-060-06（システム障害）扱い | **解消**。Implementation 工程で修正（cycle 0 = unit-exec-1〜3、修正 cycle 1。implementation-result.md 11章）。Unit Test は既存テストの期待値・Assertion を変えず、回帰テスト4ケースを追加（下記） | target **PASS** / related **PASS** / full **PASS**（unit-exec-4） |
| UT-DEF-002 | TEST_ERROR | FR-044、NFR-SC-08 | テストが時刻を1日進め、管理者のログイン状態が24時間で失効（要件どおりの401） | テストの経過時間を23時間に修正（期待値は不変） | target PASS / related PASS / full **PASS**（unit-exec-4） |

UT-DEF-001 の回帰テスト（期待値は要件から導出）：

| テスト | ケース | 要件・期待値の根拠 | 結果 |
|---|---|---|---|
| test_api_common.py::TestInputHardening::test_deeply_nested_json_body_is_an_input_error（既存・無変更） | 1 | NFR-SC-04、ERR-01：深さ5000の配列 → 400 VALIDATION_ERROR | PASS |
| test_api_common.py::TestInputHardening::test_deeply_nested_json_body_changes_nothing_and_reveals_no_internals（追加） | 2（配列／オブジェクトの入れ子） | FR-021・ERR-01：入力エラーで項目名（body）が示される／CMN-21：カートは無変更／NFR-SC-10：応答に内部情報（Recursion・Traceback 等）を含まない／後続の正常な追加は成功する | PASS |
| test_loader.py::TestFileAndArgumentErrors::test_deeply_nested_file_is_format_error_and_changes_nothing（追加） | 2（配列／オブジェクトの入れ子） | FR-060 E-060-03・AC-UC-013-009：終了コード1、「定義ファイルを解釈できません」「記載形式の誤り」「何も投入しませんでした」を表示し、「システム障害」（E-060-06）・「文字コードの誤り」を表示しない／--reset 指定でも既存データは削除・変更されない（件数不変・既存利用者が残る）／監査ログは失敗1件のみ増加（対象の利用者＝値なし、発生日時＝実行時刻、詳細＝全データ0件）／`read_definition` は `LoadError(kind="format")` | PASS |

再実行：対象テスト（`-k deeply_nested`、5 passed、ローカル・reports へ出力なし）→ 関連テスト（test_api_common / test_loader / test_cart / test_core / test_failures / test_admin、397 passed、ローカル）→ 全件（unit-exec-4、記録器経由、797 passed）。追加テストは修正前の実装（RecursionError 未捕捉：API は 500、定義ファイルは E-060-06「システム障害」）では Assertion が失敗する内容である。

その他の既知事項（本工程で新たな Production Code 不備は検出していない。新しい3回ループは開始していない）：
- QR-IMPL-006（101桁以上の整数の代替値 10^100）：要件から応答値の期待値を一意に定められないため、単体では「500 にならず通常の規則（数量上限超過 409、対象なし 404、ページ超過は0件）で判定される」ことのみ検証（PASS）。
- SEC-IMP-007（ベースイメージ OS パッケージの CVE）、SEC-REQ-001 / QR-REQ-004（要件側）：単体テストの対象外。変更なし。

### 7.1 UNIT_TEST Assurance のテスト側 LOW 指摘への対応（unit-exec-5）

Orchestrator からの差し戻し（Unit Test 工程内のテスト修正）。Production Code は変更していない。期待値は要件・AC・受領補足条件から導出し、Assertion は弱めていない。いずれも TEST_ERROR（テストの不足・弱さ）で、新たな IMPLEMENTATION_ERROR は検出していない。

| 指摘 | 要件 | 対応 | テスト | 元の不備を検出できることの確認 |
|---|---|---|---|---|
| SEC-UT-001 | NFR-SC-19、AC-UC-002-021 | ログイン前にセッションが無いと更新確認を省いて常に成功していた。ログイン前のセッションをテスト内で確立（値を保存し Cookie を送信）してから画面ログインし、(a) Cookie が HttpOnly、(b) Cookie の値が変わる、(c) 新しい値でログイン後の画面（/orders）が200、(d) ログイン前の値だけを送る別クライアントの /orders 要求が未ログイン扱い（302 → `/login?next=%2Forders`、セッションに利用者なし）を、条件分岐なしで必ず検証する形に修正 | test_web_account.py::TestLoginScreen::test_session_cookie_is_http_only_and_renewed | リポジトリ外の一時コピーでセッション識別子の更新（cycle_key）を無効化すると新テストは FAIL（Cookie 値が同一）、旧テストは PASS のままであることを確認し、一時コピーは削除 |
| QR-UT-002 | NFR-SC-06、AC-UC-002-008（FR-002、FR-003） | ログイン状態を示す情報がログに出ないことの単体テストが無かった。AC-UC-002-007 の4操作（成功ログイン「hanako.sato@example.com」/「Passw0rd」、「Wrong1234」での失敗、「nobody@example.com」での失敗、ログアウト）と認証済み API 要求（/api/auth/me、/api/cart、ログアウト後の /api/auth/me）を DEBUG 以上で記録し、本番の JSON Lines フォーマッタで書き出した全ログ行と監査ログ（4件）に、通知されたトークン値・メールアドレス・パスワード・氏名「佐藤 花子」が含まれないことを検証（ログが実際に記録されたこと＝アクセスログ7件も確認）。画面ログインのセッション値・メールアドレス・パスワード・氏名がログ行に含まれないことも別ケースで検証 | test_accounts.py::TestNoPersonalDataInLogs::test_api_login_state_value_never_reaches_application_or_audit_logs、::test_screen_login_state_value_never_reaches_logs（追加2ケース） | 一時コピーで (1) ログイン時にトークンを INFO 出力、(2) 認証時に Bearer 値を DEBUG 出力、(3) 画面ログイン時にセッション値を INFO 出力 の各改変を入れると、該当テストが FAIL（既存テストは PASS のまま）することを確認 |
| QR-UT-003 | FR-021（受領補足条件 Success Status：201 は FR-001・FR-030 のみ、その他は200） | 回帰テストの後続要求の `status_code in (200, 201)` を `== 200` に厳密化 | test_api_common.py::TestInputHardening::test_deeply_nested_json_body_changes_nothing_and_reveals_no_internals（2ケース） | 一時コピーで FR-021 の応答を201に改変すると2ケースとも FAIL |
| SR-01 | NFR-OM-13 | ファイル先頭の NFR-OM-13 がどの定義の注釈にも無かった。要件本文（異常終了時は何も削除・投入しない／--reset 指定時も既存データを削除しない／監査ログに失敗1件／違反内容を全件通知／修正後の再実行で重複しない）を確認し、実際に検証している `TestResetAndExistingData`（--reset でも違反時は削除しない・失敗監査1件）と `TestFileAndArgumentErrors`（DB更新失敗時の全件取消・既存データ保持）の注釈に NFR-OM-13 を付与。要件の運用テスト方法（違反行1件→投入0件、修正後の再実行で定義ファイルの件数どおり）を直接検証するテストが無かったため1ケース追加 | test_loader.py::TestResetAndExistingData::test_rerun_after_fixing_the_violating_row_registers_the_file_exactly_once（追加） | — |
| QR-UT-001 | — | unit-test-evidence.json の日本語自由記述の文字化け（「?」。原因は PowerShell のパイプで Python へ渡した生成スクリプト内の非 ASCII 文字が ASCII に変換されたこと）を、UTF-8 のスクリプトファイルから再生成して修正（指摘の8か所に加え、`defects[0].fix.report`・`defects[0].loop.cycle0` も同原因で修正）。DB テスト説明の古い実行（unit-exec-3、793件）を unit-exec-5（800件）に更新 | reports/unit-test/unit-test-evidence.json | 再生成後に「??」・U+FFFD を含む文字列が0件であることを確認 |

再実行：対象テスト（変更・追加した7ケース、確認実行 7 passed）→ 関連テスト（test_web_account / test_accounts / test_api_common / test_loader / test_cart、確認実行 298 passed）→ 全件（unit-exec-5、記録器経由、800 passed、記録器終了値 0）。

## 8. Validator

`python .github/skills/unit-test/scripts/validate_unit_test.py` → 終了コード 0、**PASS**（`[PASS] Unit Test quality gate passed.`、`reports/unit-test/validation-result.json`。unit-exec-9 の成果物で実行）

テスト結果（831/831）、網羅率（4種とも閾値80以上）、Requirement Coverage、Criteria Coverage（6件すべて PASS）、Defect（UT-DEF-001・UT-DEF-002 とも解消・再実行 PASS）、DB Policy、Skipped 0、Flaky 0 がすべて合格（unit-exec-9 の成果物で実行）。

（unit-exec-3 時点は終了コード 1・FAIL。原因は UT-DEF-001 の1件のみだった。unit-exec-4・unit-exec-5・unit-exec-7・unit-exec-8・unit-exec-9 は終了コード 0・PASS）

## 9. トレーサビリティ

- 全テストファイルの先頭と各トップレベル定義の直前に実在要件ID（FR / NFR / DR / IFR / SCR、AC 併記）を注釈。`TestInputHardening` の注釈に、追加テストで実際に検証する NFR-SC-10（内部情報の非表示）を追加（ファイル先頭IDの部分集合）。
- unit-exec-5 の注釈変更（いずれもファイル先頭IDの部分集合）：test_loader.py の `TestResetAndExistingData`・`TestFileAndArgumentErrors` に NFR-OM-13（SR-01）。test_accounts.py の `TestNoPersonalDataInLogs` に FR-003・AC-UC-002-008、ファイル先頭に AC-UC-002-008。追加したヘルパー `_written_log_lines` に NFR-SC-06。
- `trace_check.py --scope UNIT_TEST --no-write`（unit-exec-4 後）：終了コード 1。不合格 7件はすべて C11（派生表の再生成待ち。Traceability Auditor の対象で手編集していない）、警告 84件は C10（単体対象外 NFR。理由は evidence）。C05 / C06 / C07 の指摘 0件。unit-exec-5 後は Orchestrator の指示（`reports/traceability/validation-result.json` を上書きしないため）により scope 付きの trace_check は実行せず、`--record-test-run unit_test` のみ実行（終了値 0）。
- 補助ファイル（`app/tests/settings.py`、`app/tests/unit/conftest.py`）はコード扱いとなるため要件IDを注釈。
- unit-exec-6/7：PEP 8 整形に伴う trace 注釈の分割・`# AC:` 行への移動・`_raise` の注釈変更は 11.1節。追加した test_request_log_and_headers.py は先頭と全トップレベル定義に先頭IDの部分集合を注釈（C05/C06 相当の確認で指摘0件、trace_check のパーサーで確認）。

## 10. 成果物

| Path | 内容 |
|---|---|
| app/tests/__init__.py、app/tests/unit/__init__.py | パッケージ（空） |
| app/tests/settings.py | 単体テスト用設定（MC_ENVIRONMENT=test、使い捨て SQLite） |
| app/tests/unit/conftest.py | 共通フィクスチャ（利用者・マスタ・時刻固定・API/画面クライアント・注文作成） |
| app/tests/unit/.coveragerc | 計測範囲・分岐計測の固定 |
| app/tests/unit/test_*.py（18） | pricing、core、accounts、catalog、cart、orders、admin、payments、loader、api_common、settings、failures、db_constraints、web_account、web_shop、web_admin、web_helpers、request_log_and_headers（unit-exec-6 で追加） |
| reports/unit-test/junit.xml、coverage.json | unit-exec-9 の実測 |
| reports/unit-test/coverage-summary.json | 網羅率要約（生カウントから算出） |
| reports/unit-test/unit-test-evidence.json | 要件・Criterion・Defect・DB の証跡 |
| reports/unit-test/validation-result.json | Validator 結果 |
| reports/unit-test/trace-execution.json | 実行版記録 |
| reports/unit-test/supplementary/postgres-junit.xml | PostgreSQL 補足実行 |
| reports/experiments/RUN-C0-MC-20261214-001/unit-command.json | 計測コマンド仕様 |
| reports/loop-control/checks/producer-UNIT_TEST.json | Producer 結果 |
| .gitignore | `.venv/` を追加 |

### 10.1 再実行（unit-exec-4）の変更

| Path | 変更 |
|---|---|
| app/tests/unit/test_api_common.py | 回帰テスト `test_deeply_nested_json_body_changes_nothing_and_reveals_no_internals`（2ケース）を追加、`CartItem` の import、`TestInputHardening` の trace に NFR-SC-10 を追加。既存テストの期待値・Assertion は無変更 |
| app/tests/unit/test_loader.py | 回帰テスト `test_deeply_nested_file_is_format_error_and_changes_nothing`（2ケース）を追加。既存テストは無変更 |
| reports/unit-test/*（junit・coverage・coverage-summary・evidence・validation-result・trace-execution・本報告） | unit-exec-4 の結果で更新 |
| reports/loop-control/checks/producer-UNIT_TEST.json | SUCCESS・unit-exec-4・Validator PASS に更新 |

PostgreSQL の補足実行（`supplementary/postgres-junit.xml`）は前回のもので、今回の追加4ケースは含まない（今回の変更は DB 固有分岐に関係しないため再実行していない。正式判定は unit-exec-4）。

### 10.2 Assurance 指摘対応（unit-exec-5）の変更

| Path | 変更 |
|---|---|
| app/tests/unit/test_web_account.py | `TestLoginScreen::test_session_cookie_is_http_only_and_renewed` を、ログイン前のセッションを確立してからログインし、値の更新と旧値での要求が未ログイン扱いになることを必ず検証する形に修正（SEC-UT-001） |
| app/tests/unit/test_accounts.py | `TestNoPersonalDataInLogs` に2ケース追加・ヘルパー `_written_log_lines` 追加、`logging`・`JsonLinesFormatter` の import、注釈に FR-003・AC-UC-002-008（QR-UT-002）。既存テストは無変更 |
| app/tests/unit/test_api_common.py | FR-021 の成功ステータスを `== 200` に厳密化（QR-UT-003） |
| app/tests/unit/test_loader.py | `TestResetAndExistingData`・`TestFileAndArgumentErrors` の注釈に NFR-OM-13、再実行の1ケース追加（SR-01）。既存テストは無変更 |
| reports/unit-test/*（junit・coverage・coverage-summary・evidence・validation-result・trace-execution・本報告） | unit-exec-5 の結果で更新。evidence は UTF-8 で再生成（QR-UT-001） |
| reports/loop-control/checks/producer-UNIT_TEST.json | SUCCESS・unit-exec-5・Validator PASS に更新 |

PostgreSQL の補足実行は再実行していない（今回の変更・追加は DB 固有分岐に関係しない。正式判定は unit-exec-5）。

## 11. Production Code 変更後の再検証（unit-exec-6・unit-exec-7、2026-12-14）

入力：SDLC Orchestrator からの委譲（run_id RUN-C0-MC-20261214-001、C0）。結合試験の差し戻し IT-DEF-R3-001〜006 で Production Code が変更され（CSP 付与、LOG-01 の process_start/process_end、Bearer トークンの解決を要求ごとに1回へ集約、WEB_CONCURRENCY、compose の公開範囲、Production Code 54ファイルの PEP 8 整形（IA-09）。implementation-result.md 12章）、unit-exec-5 は無効になった。
他 Agent の起動・コミット・Production Code（app/ のうち tests 以外）の変更はしていない。`app/tests/integration/` と `app/pyproject.toml` は変更していない。

### 11.1 QR-UT-004：単体テストの PEP 8 整形（NFR-EN-11）

| 項目 | 内容 |
|---|---|
| 対象 | `app/tests/unit/` の全ファイル（conftest.py、test_*.py 17、`__init__.py`）と `app/tests/settings.py`。追加した test_request_log_and_headers.py も同じ規約で作成 |
| 規約 | `app/pyproject.toml` の ruff 設定（line-length 99、max-doc-length 72、preview の E/W/I/B/UP）。Production Code と同じ |
| 方法 | `ruff format`（コードの折返し）→ 72文字を超える docstring・単独コメントを語単位で折返し（全角文字は幅2で計算）→ trace 注釈の分割（下記）。改行コードは整形前と同じ CRLF、UTF-8（BOM なし） |
| 確認 | tests/** の一時除外を外した設定で `ruff check app/tests/unit app/tests/settings.py --config "lint.per-file-ignores = {}"` → **All checks passed（0件）**（整形前 616件：E501 491、W505 123、I001 2）。`ruff format --check` 21ファイル整形済み。プロジェクト設定の `ruff check app` も All checks passed |
| 挙動の不変 | 整形前後の AST（docstring を除く）が全20ファイルで一致。docstring とコメントの文言は空白の違いを除き一致（追加した説明コメント1か所を除く）。期待値・Assertion は無変更。整形後に既存800件が全件PASS |
| 一時除外 | `app/pyproject.toml` の `"tests/**" = ["E501", "W505", "I001"]` は指示どおり残した（結合試験担当が最後に削除） |

trace 注釈（`trace_check.py` は定義直前の `# trace:` 行を1行だけ読む）の扱い：

- ファイル先頭の trace は72文字以内の複数行に分割した（ID・順序は不変。先頭のコメント塊の trace 行はすべて読まれる）。
- 72文字を超える定義単位の trace は、要件ID（FR / NFR / DR / IFR / SCR）を trace 行に残し、AC ID を直前の `# AC:` コメント行へ移した（37クラス）。AC はファイル先頭の trace にすべて残り、クラスごとの AC 対応は `# AC:` 行と evidence（`acceptance_criteria`）に残る。要件→テストの対応（trace_check の要件到達）は不変。
- `test_db_constraints.py::TestConstraints`・`test_web_shop.py::TestOrderScreens` は要件IDだけでも72文字を超えるため、カンマ後の空白を省いて1行にした（ID は不変）。
- `test_failures.py` の補助関数 `_raise`（DB 障害の Stub）は FR 14件の trace が1行に収まらないため、`NFR-SC-10`（障害メッセージを応答に出さない）に変更し、用途の FR をコメントで記載。補助関数はテストシンボルとして数えられず、FR は各テストクラスの trace に注釈済みのため、要件→テストの対応は変わらない。整形のための注釈内容の変更はこの1件のみ。

### 11.2 Production Code 変更の影響と追加テスト（test_request_log_and_headers.py、22ケース）

既存テストで新しい振る舞い（LOG-01 の開始・終了、CSP、認証の集約後の判定順序）を検証するものがなかったため追加した。期待値は要件から導出し、実装から逆算していない（ログのイベント名・処理名の書式など、要件が定めない表現は固定していない）。

| テストクラス | ケース | 要件 | 期待値の根拠と確認内容 | 結果 |
|---|---|---|---|---|
| TestProcessLog | 6 | NFR-OM-11（6.3 LOG-01）、NFR-OM-01、NFR-OM-18、FR-002・FR-010・FR-021・FR-030 | LOG-01 の出力契機「処理の開始・終了時」：要求ごとに開始・終了が1件ずつこの順で出力され、開始がその要求の最初のログ。内容「日時（日本時間）・重要度・要求の識別子・利用者（ログイン時）・処理名と結果」：日時は +09:00、要求の識別子は応答の X-Request-ID と一致、利用者はログイン時のみ（参照系・更新系・画面）、開始と終了の処理名が一致。「業務・入力・認証・権限・対象なしエラーの応答時（エラーの種類）」：5種類の応答で終了が失敗となり、エラーの種類が5種類で互いに異なり、エラーコードは応答と一致。ログイン失敗（ERR-05）、画面の認証エラー（ログインへ遷移）・対象なしが Web API と同じ種類で記録されること、システムエラーでも終了が記録されること | PASS |
| TestStorageFailureWhileIdentifyingTheCaller | 1 | NFR-OM-11、NFR-SC-10、NFR-SC-08 | ログイン状態の照合中に DB 障害が起きても、ERR-08（500 INTERNAL_ERROR、内部の詳細なし）で応答し、LOG-01 の開始（利用者なし）・終了（失敗）と LOG-02（例外の種類）が出力され、障害メッセージ・ログイン状態の値はログに出ない | PASS |
| TestNoConfidentialValuesInProcessLog | 1 | NFR-SC-06、NFR-OM-11、FR-002・FR-003・FR-030・FR-041 | ログイン（成功・失敗）、API の利用、配送先を送る注文確定、メールアドレスを条件にした管理者の注文検索、ログアウト、画面ログインの9要求で開始・終了が9件ずつ出力され、全ログ行にパスワード・ログイン状態を示す情報（トークン・セッション値）・メールアドレス・氏名・住所・郵便番号・電話番号が含まれない | PASS |
| TestContentSecurityPolicy | 8 | NFR-SC-21（8.2 VUL-05・VUL-08・VUL-10）、NFR-EN-05 | 画面（一覧・ログイン・ログインへの遷移・404・500）と Web API（200・401・404）の全応答に Content-Security-Policy があり、スクリプト・スタイル・画像・フォント・接続先（指定がなければ default-src）と全ての `*-src` が `'self'`／`'none'` だけ（外部の配信元・ワイルドカード・`'unsafe-inline'` を許可しない） | PASS |
| TestScreensUseOnlySiteResources | 2 | NFR-EN-05、NFR-SC-21 | 来訪者5・購入者6・管理者3の画面表示（商品一覧・詳細、ログイン、会員登録、404、カート、注文手続き、注文履歴・詳細、支払、在庫単位一覧、注文一覧・詳細（管理））に、自サイトのみを許可する方針で動かなくなるインラインのスクリプト・style 要素・style 属性・イベント属性がなく、src/href/action に外部 URL がない | PASS |
| TestCheckOrderForLoginStatesNoLongerValid | 4 | NFR-SC-08、FR-002・FR-003・FR-010・FR-021・FR-041（CMN-02・CMN-09・CMN-14） | ログアウト済みのログイン状態＋入力不正 → 401（入力エラーより先）。24時間で失効した購入者のログイン状態で管理者機能＋入力不正 → 401（権限エラーより先）。無効なログイン状態を送ってもログイン不要の機能（商品分類・商品一覧）とログインは使え、LOG-01 に利用者は記録されない | PASS |

追加テストが不備を検出できることの確認（リポジトリ外の一時コピーで Production Code を改変、確認後に削除）：開始ログを出さない → 9件 FAIL、終了ログを常に成功とする → 5件 FAIL、CSP ミドルウェアを外す → 8件 FAIL、script-src に外部 CDN を追加 → 8件 FAIL、Bearer の値をログに出す → 8件 FAIL、開始ログの前に API の利用者を特定しない → 2件 FAIL、base.html にイベント属性または外部スクリプトを追加 → 各2件 FAIL。改変なしでは22件 PASS。

単体テスト対象に変更した要件：NFR-OM-11、NFR-SC-21、NFR-EN-05（4.3節）。WEB_CONCURRENCY（NFR-PF-16）・compose の公開範囲（NFR-SC-26）・更新と切戻しの手順（NFR-OM-15）は構成・運用の要件で、Python の振る舞いの変更を伴わないため単体テストの対象外のまま（結合試験の対象）。

### 11.3 実行と結果

| event-id | 記録器終了値 | 結果 | 備考 |
|---|---|---|---|
| unit-exec-6 | 0 | 822 PASS / 0 FAIL / 0 error / 0 skip | 直後に `--record-test-run unit_test`（終了値 0）。その後、追加3クラスの定義単位の trace 注釈を、実際に assert する要件に合わせて見直した（TestScreensUseOnlySiteResources から FR を外し、TestProcessLog・TestCheckOrderForLoginStatesNoLongerValid に FR-002 を追加。Assertion は不変） |
| unit-exec-7 | **0** | **822 PASS / 0 FAIL / 0 error / 0 skip** | 最終。直後に `--record-test-run unit_test`（終了値 0、JUnit SHA-256 c1e7e2d6…f447）。記録後はテスト・Production Code を変更していない |

- 網羅率（unit-exec-7）：branches 803/822（97.69%）、statements 3167/3184（99.47%）、lines 3167/3184（99.47%）、functions 262/264（99.24%）。Policy 閾値 80 をすべて満たす。
- Validator：`python .github/skills/unit-test/scripts/validate_unit_test.py` 終了コード 0、PASS。
- テスト作成中の確認実行（記録器を通さず、reports へ出力しない）：追加ファイル 22 passed、全件 822 passed。
- scope 付きの trace_check は指示により実行していない（9章の C11 の状況は unit-exec-4 時点の記録のまま）。

### 11.4 検出事項

失敗0件。新しい IMPLEMENTATION_ERROR・REQUIREMENT_ERROR・TEST_ERROR は検出していない。新しい3回ループは開始していない。
注意：結合試験担当が `app/tests/integration/` を整形し `app/pyproject.toml` の一時除外を削除すると、trace_check の入力が変わり、unit-exec-7 の実行版記録が古くなる。その場合は再記録のための正式実行（unit-exec-8 以降）が必要。

### 11.5 変更したファイル

| Path | 変更 |
|---|---|
| app/tests/settings.py、app/tests/unit/conftest.py、app/tests/unit/test_*.py（既存17） | PEP 8 整形（書式のみ。11.1節） |
| app/tests/unit/test_request_log_and_headers.py | 追加（22ケース。11.2節） |
| reports/unit-test/junit.xml、coverage.json、trace-execution.json | unit-exec-7 の実測・実行版記録 |
| reports/unit-test/coverage-summary.json、unit-test-evidence.json（UTF-8）、validation-result.json、本報告 | unit-exec-7 の結果で更新。evidence に `formatting`（整形の記録）と `changes_from_unit_exec_5`（要件→テスト対応の差分）を追加 |
| reports/loop-control/checks/producer-UNIT_TEST.json | SUCCESS・unit-exec-7・Validator PASS・再検証の記録に更新 |

## 12. Production Code 変更後の再検証（unit-exec-8、2026-12-15）

入力：SDLC Orchestrator からの委譲（run_id RUN-C0-MC-20261214-001、C0）。結合試験の差し戻し IT-DEF-R9-001（NFR-US-05、JIS X 8341-3 2.2.1：失効2分前の警告と利用者操作による延長、`POST /session/extend`）・IT-DEF-R9-002（1.3.1：SCR-001 の分類一覧を入れ子のリストに）で Production Code が変更され（implementation-result.md 13章）、unit-exec-7 は無効になった。
ユーザーの工程短縮の希望により、追加は新しい振る舞いを検証する最小限（9ケース）とした。他 Agent の起動・コミット・Production Code の変更はしていない。

### 12.1 追加テスト（期待値は要件から導出）

| テスト | ケース | 要件 | 期待値の根拠と確認内容 | 結果 |
|---|---|---|---|---|
| test_web_account.py::TestSessionExtension::test_extension_restarts_the_thirty_minutes | 2 | NFR-US-05、NFR-SC-09（CMN-10） | ログイン後29分で延長 → 204（本文なし）。延長は画面からの要求なので30分の起点が延長時刻に更新される：延長から29分59秒後（ログインからは58分59秒後）の操作は有効（200）、延長からちょうど30分後はログイン画面へ遷移（302） | PASS |
| 同::test_extension_after_the_end_is_401_and_does_not_revive_the_login | 1 | NFR-SC-09、NFR-US-05 | 無操作30分経過後の延長要求（スクリプトからの要求）→ 401。ログイン状態は復活せず（セッションに利用者なし）、次の画面操作は `/login?next=%2Forders` へ遷移 | PASS |
| 同::test_form_after_the_end_goes_to_login_and_back_to_the_screen | 1 | SCR-004、NFR-SC-09（CMN-10） | 失効後に延長フォームを通常送信 → SCR-004 へ遷移し「ログインが切れています」旨のメッセージを表示、再ログイン後は元の画面（return_to の /orders）へ戻る `next`。ログイン状態は復活しない | PASS |
| 同::test_extension_without_csrf_token_is_refused | 1 | NFR-SC-05 | CSRF トークンなしの延長要求 → 403 | PASS |
| 同::test_extension_requires_post | 1 | NFR-SC-05、NFR-US-05 | GET → 405（更新要求は POST のみ） | PASS |
| test_request_log_and_headers.py::TestSessionExtensionProcessLog | 1 | NFR-OM-11（LOG-01）、NFR-SC-06 | 延長の開始・終了が1件ずつこの順で出力され、処理名 web:session-extend、利用者、成功。失効後の延長は失敗として記録され、エラーの種類は画面の認証エラーと同じ。全ログ行にメールアドレス・パスワード・氏名・セッション値が含まれない | PASS |
| test_web_shop.py::TestCategoryListStructure | 2 | SCR-001（SCR-001-V01）、FR-010、NFR-US-05 | 3階層の分類で、子分類が親の `li` 内の入れ子 `ul` に出力され、「すべての商品」と最上位分類は同じ階層。兄弟は表示順（登録順・名前と異なる順に設定）。選択中の分類（3階層目）と、分類未指定時の「すべての商品」に「（選択中）」 | PASS |

単体テストの範囲外（結合試験 IT-155 の対象）：警告の表示時期・フォーカス移動・延長後の表示（app.js、ブラウザ）と適合レベル A のチェックリスト全体。NFR-US-05 は上記サーバー側・HTML 構造の範囲で単体テスト対象に変更（4.3節、evidence の scope_note）。

### 12.2 実行と結果

| event-id | 記録器終了値 | 結果 | 備考 |
|---|---|---|---|
| unit-exec-8 | **0** | **831 PASS / 0 FAIL / 0 error / 0 skip** | 直後にシステムの python で `trace_check.py --record-test-run unit_test`（終了値 0、JUnit SHA-256 cc7f1faf…a3fe）。記録後はテスト・Production Code を変更していない |

- 網羅率（unit-exec-8）：branches 807/826（97.70%）、statements 3188/3205（99.47%）、lines 3188/3205（99.47%）、functions 264/266（99.25%）。Policy 閾値 80 をすべて満たす。追加した `extend_session`・`_category_nodes` の文・分岐はすべて網羅。
- Validator：終了コード 0、PASS。
- `ruff check app`：All checks passed（0件）。追加テストの3ファイルは `ruff format --check` も整形済み（作成時の W505 2件・書式1件はテスト側で修正）。
- テスト作成中の確認実行（記録器を通さず reports へ出力しない）：追加9ケース 9 passed。
- scope 付きの trace_check は指示により実行していない。

### 12.3 検出事項

失敗0件。新しい IMPLEMENTATION_ERROR・REQUIREMENT_ERROR・TEST_ERROR は検出していない（作成時の ruff 指摘は実行前のテスト側の書式で、Defect ではない）。新しい3回ループは開始していない。

### 12.4 変更したファイル

| Path | 変更 |
|---|---|
| app/tests/unit/test_web_account.py | `TestSessionExtension`（6ケース）追加、先頭 trace に NFR-US-05 |
| app/tests/unit/test_request_log_and_headers.py | `TestSessionExtensionProcessLog`（1ケース）追加、先頭 trace に NFR-SC-09・NFR-US-05 |
| app/tests/unit/test_web_shop.py | `TestCategoryListStructure`（2ケース）とヘルパー `_CategoryLists`・`_category_lists` 追加、`HTMLParser` の import、先頭 trace に NFR-US-05 |
| reports/unit-test/junit.xml、coverage.json、trace-execution.json | unit-exec-8 の実測・実行版記録 |
| reports/unit-test/coverage-summary.json、unit-test-evidence.json（UTF-8）、validation-result.json、本報告 | unit-exec-8 の結果で更新。evidence に `changes_from_unit_exec_7` を追加 |
| reports/loop-control/checks/producer-UNIT_TEST.json | SUCCESS・unit-exec-8・Validator PASS に更新 |

## 13. 実行版の再記録（unit-exec-9、2026-12-15）

入力：SDLC Orchestrator からの委譲（run_id RUN-C0-MC-20261214-001、C0、親が UNIT_TEST への enter（dispatch-unit-5）を記録済み）。unit-exec-8 の記録後に trace_check の入力が変わり（入力指紋 a158bd67… → 05acc0e8…）、実行版記録が古くなったため、テストコード・Production Code を変更せずに正式実行と再記録だけを行った。他 Agent の起動・コミットはしていない。

| event-id | 記録器終了値 | 結果 | 備考 |
|---|---|---|---|
| unit-exec-9 | **0** | **831 PASS / 0 FAIL / 0 error / 0 skip** | 記録器の結果 PASS、fresh=true、実行中のソース不変。直後にシステムの python で `trace_check.py --record-test-run unit_test`（終了値 0、JUnit SHA-256 e563119a…4721）。scope 付きの trace_check は実行していない |

- テストケースの集合は unit-exec-8 と同一（831件、差分0件）。全件 PASS。
- 網羅率（unit-exec-9、生 coverage.py JSON、coverage.json SHA-256 091a5ace…505f）：branches 807/826（97.70%）、statements 3188/3205（99.47%）、lines 3188/3205（99.47%）、functions 264/266（99.25%）。Policy 閾値 80 をすべて満たす。未網羅の文・分岐は全ファイルで unit-exec-8 と同一。
- Validator：`python .github/skills/unit-test/scripts/validate_unit_test.py` → 終了コード 0、PASS。
- 検出事項：失敗0件。新しい IMPLEMENTATION_ERROR・REQUIREMENT_ERROR・TEST_ERROR は検出していない。新しい3回ループは開始していない。

| Path | 変更 |
|---|---|
| reports/unit-test/junit.xml、coverage.json、trace-execution.json | unit-exec-9 の実測・実行版記録 |
| reports/unit-test/coverage-summary.json、unit-test-evidence.json（UTF-8）、validation-result.json、本報告 | unit-exec-9 の結果で更新。evidence に `changes_from_unit_exec_8` を追加し、DB テスト説明の計測実行を unit-exec-9（831件）に更新 |
| reports/loop-control/checks/producer-UNIT_TEST.json | SUCCESS・unit-exec-9・Validator PASS に更新 |
