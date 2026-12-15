# 結合試験報告（RUN-C0-20261215-001 / INTEGRATION_TEST）

- workflow_profile: NO_DESIGN_ADDR（C0）／ completion_basis: EXPERIMENT_EXECUTION_TARGETS（全NFR達成ではない）
- execution_scope: FUNCTIONAL_STATIC_20261215（docs/requirements/test-execution-scope.json, sha256 e12fec77d289fed6cfa62199badbc2c7ae6be894c124f998dc05d531e712173c）
- 判定: **PASS**（最終 execution_round=7）

## 件数・PASS率

| 区分 | 計画 | 実施対象 | 除外 | PASS | FAIL | ERROR | BLOCKED | NOT_RUN |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| AI INITIAL | 230 | 131 | 99 | 131 | 0 | 0 | 0 | 0 |
| AI GAP_FILL | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 合計 | 230 | 131 | 99 | 131 | 0 | 0 | 0 | 0 |

- 全計画PASS率（PASS÷全計画230件）: 56.96%
- 実施対象PASS率（PASS÷実施対象131件）: 100.0%
- 除外（EXCLUDED、実行なし）: 99件

## 初回（round 1）と完了時の比較

- 初回: 全計画 47.83% ／ 実施対象 83.97%
- 完了時: 全計画 56.96% ／ 実施対象 100.0%
- 差分: 全計画 9.13pt ／ 実施対象 16.03pt
- 追加項目: []

## ラウンド別

| round | 実施対象PASS率 | 全計画PASS率 | PASS | 非PASS |
| --- | --- | --- | --- | --- |
| 1 | 83.97% | 47.83% | 110 | IT-033, IT-037, IT-038, IT-040, IT-043, IT-054, IT-060, IT-065, IT-068, IT-069, IT-070, IT-076, IT-085, IT-093, IT-096, IT-098, IT-099, IT-102, IT-103, IT-119, IT-128 |
| 2 | 96.95% | 55.22% | 127 | IT-065, IT-093, IT-099, IT-119 |
| 3 | 97.71% | 55.65% | 128 | IT-065, IT-093, IT-119 |
| 4 | 97.71% | 55.65% | 128 | IT-065, IT-093, IT-119 |
| 5 | 100.0% | 56.96% | 131 | - |
| 6 | 98.47% | 56.09% | 129 | IT-085, IT-112 |
| 7 | 100.0% | 56.96% | 131 | - |

## Coverage

- Required Coverage: 230 キー（全要件×検証観点、FR は正常系・異常系）
- AI INITIAL Coverage: 100.0%（MISSING 0）／ 最終: 100.0%
- ケース設計の網羅: 230 キー ／ 実施対象キー 131 ／ 除外キー 99
- External: NOT_PROVIDED（件数0、率 null）

## 不具合（Unique Defect）

- IT-DEF-001 [IMPLEMENTATION_ERROR / MEDIUM / 解決] NFR-US-02, UI-03: 共通テンプレートで body の最小幅を表示領域の幅（1280px）に固定したため、縦スクロールバー分（約15px）だけ内容が表示領域を超え横スクロールが発生する（箇所: {'file': 'app/templates/base.html', 'detail': '<style> body{...;min-width:1280px}'}、対応先: IMPLEMENTATION）
- IT-DEF-002 [IMPLEMENTATION_ERROR / LOW / 解決] NFR-OM-17: 本番用の設定値（HTTPS リダイレクト・HSTS・プロキシの HTTPS ヘッダー）と試験用 DB 名の環境変数が設定値一覧（.env.example／README）に記載されていない（箇所: {'file': '.env.example, README.md', 'detail': 'app/config/settings.py が os.environ から読む DJANGO_SECURE_SSL_REDIRECT, DJANGO_SECURE_HSTS_SECONDS, DJANGO_SECURE_PROXY_SSL_HEADER, DB_TEST_NAME'}、対応先: IMPLEMENTATION）
- IT-DEF-003 [IMPLEMENTATION_ERROR / LOW / 解決] FR-060 (E-060-01): コマンドの引数解析が省略形（allow_abbrev）を許すため、定義外の実行条件 --force が Django 共通オプション --force-color として受理される（箇所: {'file': 'app/seeding/management/commands/load_initial_data.py', 'detail': 'Command.create_parser（argparse allow_abbrev 既定値）'}、対応先: IMPLEMENTATION）

## エラー（ケース失敗）の原因別集計

- {'TEST_ERROR': 20, 'IMPLEMENTATION_ERROR': 3}（詳細は error-report.md）

## 引継ぎ事項への対応

- SEC-UT-002 [ADDRESSED_IN_INTEGRATION_TEST]: NFR-SC-11 は IT-127（OSV スナップショットによる依存ライブラリ既知脆弱性照合、オフライン実行）、NFR-SC-29 は IT-090 ほか DYNAMIC_SECURITY IT-085..IT-091（AI 作成のブラックボックス動的診断、テスト用 live server 対象）で実測。round 2・3 とも PASS（制約: OSV 照合は Python 依存のみでベースイメージ OS パッケージは対象外。スナップショットはリリース前に再取得が必要。動的診断は第三者ツールではなく、本番前診断の代替ではない）
- SR-TA-005 [ADDRESSED_IN_INTEGRATION_TEST]: scope JSON の全 141 要件・204 (要件, category) 組に requirement_id 付き結合ケースを設計（実施対象 131、対象外 99 は手順・期待結果・実施条件付きで EXCLUDED）。静的検査のみの要件は STATIC_QUALITY/STATIC_SECURITY の case_checks（実検査コマンド）として実施
- SR-TA-006 [ADDRESSED_IN_INTEGRATION_TEST]: SCR-901 などの画面 ID を assert するテストの # trace: 注釈に記載
- NOQ-09 / SEC-IMP-002 / NOQ-08 / DOQ-04 / FOQ-02 / FOQ-03 [OPEN_NOT_ACCEPTED]: 未決のまま受容扱いせず、NOQ-09 関連の期待値は実装選択ではなく NFR-SC-04/06・NFR-OM-01/18 の不変条件で検証（IT-090 ほか）。未決事項自体の解消は本工程の範囲外
- SR-TA-007 [ADDRESSED_IN_INTEGRATION_TEST]: Unit Test round4 による app/tests/unit の変更後の現在入力で、実施対象131件を Runner で再実行（round 6: 129/131、round 7: 131/131）し、実行直後の JUnit で --record-test-run integration_test を記録（過去の JUnit の再登録はしていない）
- SR-TA-008 [ADDRESSED_IN_INTEGRATION_TEST]: test_it_dast.py の test_dast_full_scan_of_all_screens_and_apis_has_no_high_findings と test_it_browser.py の _full_operation_flow の2行注釈を1行の定義注釈に修正し、NFR-SC-29・SCR-001..010・SCR-101..103・SCR-901 / NFR-US-01・FR-001..045 の各 ID が定義注釈として有効になった（テストの手順・期待値と Production Code は変更なし）（制約: E501（120文字）を超えないよう、#trace: 注釈は空白なしの1行表記とした）

## 観察事項（不合格ではない）

- OBS-01 [INFO]: compose.yaml が db ポート 5432 を 0.0.0.0 に公開。NFR-SC-26 検査は PASS だが NOTE を出力（本番ネットワークは FUTURE_OPERATIONS 範囲）
- OBS-02 [INFO]: 動的診断は AI 作成スキャナ、OSV 照合は Python 依存のみ（SEC-UT-002 の limits 参照）
- OBS-03 [IMPLEMENTATION]: argparse の省略形解釈（allow_abbrev）は他の管理コマンドにも同様に作用しうる（IT-DEF-003 の修正時に横展開確認を推奨）。Implementation は test_hooks（NFR-OM-06、ENV-01 専用の試験用状態設定）を、誤ったオプションの扱いを定める要件・エラー仕様がないため変更していない（implementation-report.md 14章）
- OBS-04 [INFO]: テストコードの ruff 検査は作成時（round 1 前）に実施し違反 0。IT-099 修正後も違反 0
- OBS-05 [INFO]: IT-065 は round 1〜4 では IT-DEF-003 の assert（--force が失敗にならない）で停止し、E-060-02..05 の assert に未到達だった。round 5 で E-060-01（指定なし・--force）、E-060-02（存在しない定義ファイル）、E-060-03（JSON として解釈できない／Shift_JIS の定義ファイル）、値域・一意性・参照の違反（--reset 付き）の全件報告と値の非出力、何も投入されないこと、監査ログ failure 6 件の各 assert が PASS
