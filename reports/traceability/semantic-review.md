# Semantic Review（助言・機械判定を上書きしない）

- run_id: RUN-C0-20261215-001
- audit_scope: UNIT_TEST（初出 IMPLEMENTATION 2026-12-15T23:41、UNIT_TEST で 2026-12-15T23:55 に引継ぎ確認・追記）
- 作成: Traceability Auditor
- 機械判定: traceability-report.json / validation-result.json の status=PASS（FAIL 0・WARN 87〔C10〕）をそのまま維持する
- execution_scope: FUNCTIONAL_STATIC_20261215 / e12fec77d289fed6cfa62199badbc2c7ae6be894c124f998dc05d531e712173c / EXPERIMENT_EXECUTION_TARGETS

## SR-TA-001 単体テスト用 conftest.py が Production Code として集計される（助言・継続）

- UNIT_TEST 再確認: trace-map で role=code のまま（code 84 / unit_test 10）。conftest.py だけで到達する要件は引き続き 0 件

- location: `app/tests/unit/conftest.py`（先頭 `# trace: NFR-OM-06, FR-001, FR-002, FR-010, FR-011, FR-021, FR-024, FR-030, FR-031`）
- 事実: Policy の `code.include` の `app/**/*.py` に一致し、`unit_test.exclude` の `**/conftest.py` で Unit Test から外れるため、trace-map の sources に role=code として登録される（code 83→84 ファイル）
- 影響確認: conftest.py を除いても expected FR 26/26 のコード到達は維持され、conftest.py だけで到達している FR/要件は 0 件。C12 到達率の水増しは発生していない
- 扱い: Policy・閾値は共通設定のため Auditor は変更しない。機械 FAIL/WARN にはしない。Policy の code.exclude に `**/tests/**` を加えるかは親（共通Policy管理）の判断事項。テスト支援コードの注釈が Production の要件到達として読まれないよう、Unit Test Validator は参考情報として扱うこと

## SR-TA-002 NFR-LG-09 がテスト合格だが Production Code の注釈がない（助言・新規）

- location: requirements-traceability-check.md の NFR-LG-09 行（合否=合格、判定=未確認、未対応事項=実装へのリンクなし）。テスト側は `app/tests/unit/test_orders.py:107`（UT-136 `test_shipping_address_boundaries`、`# trace: FR-030, NFR-LG-09`）
- 事実: Production Code の sources に NFR-LG-09 を解決するものが 0 件。都道府県コード検証を実装しているコードに要件IDの直接注釈がない
- 扱い: C12 は FR のみが対象のため機械 FAIL にならない。判定「未確認」は確認表のまま。注釈の追加要否は Implementation（親の振分け）。Auditor はコードを編集しない

## SR-TA-003 実施対象 NFR の単体テスト未参照（C10 WARN 87件の内訳・助言）

- C10 WARN 87件 = test-execution-scope の実施対象外 50件（ケース設計・統合段階で扱う前提、確認表は「実施対象外／本実験では未検証」）+ 実施対象（FUNCTIONAL 等）でテスト参照 0 の 37件
- 実施対象 37件のうち Production 注釈があるのにテスト参照がない 11件: NFR-EN-01, NFR-EN-02, NFR-EN-05, NFR-EN-08, NFR-EN-09, NFR-OM-11, NFR-PF-17, NFR-SC-07, NFR-SC-18, NFR-US-04, NFR-US-09。単体テスト計画（unit-test-plan.json）にもケースがない
- 特に NFR-SC-18（多重ログイン）・NFR-US-04（入力エラー表示）は scope の verification_basis が具体的な振る舞い確認であり、統合テストで担保されない場合は FULL の C10（FAIL）で不合格になる
- 扱い: UNIT_TEST Scope の C10 は WARN。統合テスト計画で担保するか単体テストへ追加するかは親の判断（route=UNIT_TEST、統合で扱う場合は INTEGRATION_TEST）

## 2026-12-16T00:03 IMPLEMENTATION 再監査での更新（QR-UT-001 修正後）

- SR-TA-001: 継続（助言）。conftest.py は role=code のまま。conftest.py だけで到達する要件 0 件
- SR-TA-002: 実装側で解消。NFR-LG-09 が `app/core/codes.py:1,76`、`app/orders/services.py:2,35` に直接注釈され、Production Code から到達（requirement_to_implementation 96→97/184）。確認表（requirements-traceability-check.*）の NFR-LG-09 判定は UNIT_TEST Scope の再監査で再生成・確認する
- SR-TA-004（新規・助言）: requirements-traceability-check.md/.csv は IMPLEMENTATION Scope では生成されず、2026-12-15T23:51 の UNIT_TEST 監査時点の内容のまま残る。現在の Source・JUnit（UT-173 は旧期待値）とは一致しない可能性があるため参照しないこと。次回 UNIT_TEST Scope の生成で再生成する（TRACEABILITY_REGENERATE）
- 参考: `app/core/context_processors.py` の CartCountUnavailable（17行）・_cart_count（43行）は FR-020 / SCR-901 に注釈され、E-020-03（FR-020 の例外、画面は SCR-901）と ID 上は対応する。LOG-02 出力の妥当性・再取得抑止・情報露出は意味判断のため Quality/Security Review の対象

## 2026-12-16T00:29 UNIT_TEST 再監査（round3 後）での更新

- 機械判定: PASS（FAIL 0・WARN 85〔C10〕）。実行版 WORKTREE:e9d86cb8…a51e（git 4803ff0）、JUnit SHA-256 は trace-execution.json と一致
- SR-TA-001: 継続（助言）。conftest.py は role=code（code 84 / unit_test 12）。conftest.py だけで到達する要件 0 件
- SR-TA-002: 解消確認。確認表の NFR-LG-09 は リンクあり・テストあり・合格・充足
- SR-TA-003: 一部解消。NFR-SC-18（UT-204）・NFR-US-04（UT-199/200）が充足。C10 WARN 87→85。残る実施対象の未参照 35件は unit-test-evidence.json で 14件 verified_in=INTEGRATION_TEST（NFR-LG-01/06/07/08、OM-05、OM-11、SC-21、US-01/02/05/06/07/08/09）、21件 Quality/Security Review の静的検査対象（NFR-AV-01、EN-01/02/03/05/07/08/09/11/12、LG-04/05、MG-01、OM-19、PF-16/17、SC-07/11/25/26/29）
- SR-TA-004: 解消。requirements-traceability-check.* を現在の Source・実行版で再生成済み
- SR-TA-005（新規・助言）: FULL Scope では C10 が FAIL 強度になる。実施対象外 50件と静的検査のみの 21件はテスト注釈を持たないため、Integration Plan に case 設計（requirement_id）を残さない限り FULL で C10 FAIL となる見込み。INTEGRATION_TEST 工程での case 設計・参照の網羅を親が確認すること（実行は execution_scope どおり EXCLUDED でよい）
- SR-TA-006（新規・情報）: UT-173 等は docstring で SCR-901（V03）を検証対象として記述しているが、`# trace:` 注釈に SCR-901 がなく、確認表の SCR-901 は「テストなし・未確認」。SCR は C10 の必須対象外のため機械指摘なし。実際に assert している場合の注釈追加要否は UNIT_TEST 工程の判断

## 2026-12-16T02:32 IMPLEMENTATION 再監査（IT-DEF-001〜003 修正後）での更新

- 機械判定: PASS（FAIL 0・WARN 0）。expected FR 26/26（100%）、requirement_to_implementation 97→99/184、code 84→86 ファイル
- 変更ファイルの注釈: `app/templates/base.html`（NFR-US-02 を含む）、`app/config/settings.py:1-2`（NFR-OM-17、NFR-SC-02 等）、`app/seeding/management/commands/load_initial_data.py`（FR-060、NFR-OM-04）。IT-DEF-001〜003 の対象要件と ID 上は対応する。settings の本番安全性・Django共通オプション拒否と FR-060/E-060-01/NFR-OM-04 の意味的整合は Quality/Security Review の判定対象
- SR-TA-001: 拡大（助言・重大度 低）。`app/tests/integration/conftest.py`・`app/tests/integration/_helpers.py` も Policy の `code.include`（`app/**/*.py`）に一致し、integration_test の exclude（conftest/_helpers）で role=code として集計される（+2 ファイル）。NFR-SC-29 は `_helpers.py` だけで到達しており、requirement_to_implementation が 1 件水増しされている（Production Code 由来は 98/184）。expected FR 26件は試験支援コードを除いても全到達で C12 への影響なし。Policy の code.exclude に `**/tests/**` を加えるかは親（共通Policy管理）の判断

## 2026-12-16T03:05 UNIT_TEST 再監査（round4 後）での更新

- 機械判定: PASS（FAIL 0・WARN 85〔C10〕、前回と同数）。実行版 WORKTREE:e2deab90…34ac（git 4803ff0）、JUnit SHA-256 一致
- UT-205（FR-060、`test_seeding.py` 定義直前 `# trace: FR-060`）・UT-206（NFR-OM-17/NFR-SC-02、`# trace: NFR-OM-17, NFR-SC-02`）の注釈は計画の requirement_id と一致。FR-060・NFR-OM-04・NFR-OM-17 は充足
- NFR-SC-02 は UT-206 で参照されるが execution_scope 上は実施対象外のため確認表は「実施対象外／本実験では未検証」のまま（scope の分類を変更しない）
- NFR-US-02（IT-DEF-001）は単体テスト参照なし（evidence で verified_in=INTEGRATION_TEST）。確認は INTEGRATION_TEST Scope
- SR-TA-001: 継続（試験支援コード 3 ファイルが role=code、NFR-SC-29 の要件→実装 1 件水増し）。SR-TA-005・SR-TA-006: 継続

## 2026-12-16T03:07 INTEGRATION_TEST 監査での更新

- 機械判定: PASS（FAIL 0・WARN 0）。expected FR 26/26、requirement_to_integration_test 156/184（未参照は DR-001〜015・UC-001〜013 のみ。C10 対象外）。SR-TA-005 は解消（C10 WARN 0）
- 構造確認（機械的事実）: Integration Plan 230件の related_adr は全件 null。除外99件の category は全件 test-execution-scope.json の excluded_categories かつ basis_requirement_id の categories と一致（FUNCTIONAL/STATIC_*/DYNAMIC_SECURITY の除外 0 件）。初回項目表 integration-test-items-start.json の SHA-256 は integration-test-item-snapshots.json の start.sha256（e9045ddf…）と一致
- SR-TA-007（新規・重大度 高・完了判定上 blocking）: 結合試験の実行版記録が現在入力と不一致。reports/integration-test/trace-execution.json の input_fingerprint 179399bb… ≠ 現在 70863eec…（JUnit SHA-256 は一致）。記録 02:48:54 の後に Unit Test round4 が app/tests/unit/test_testhooks_settings.py（02:55）・test_seeding.py（02:57）を変更し、Policy の code.include（app/**/*.py）が tests を含むため integration_test の入力指紋に含まれる。Production Code の最終変更（02:23）は記録前。結果として確認表の integration 連携要件はすべて「実行版未確認／再実行が必要・未確認」（FR 26件含む、充足 0 件）。SKILL により過去 JUnit の再登録は不可。現在入力で実施対象ケースを再実行し `--record-test-run integration_test` で記録すること（route=INTEGRATION_TEST）
- SR-TA-008（新規・重大度 中）: `app/tests/integration/test_it_dast.py:371-372` の2行注釈は直前1行だけが定義注釈として解釈され、test_dast_full_scan_of_all_screens_and_apis_has_no_high_findings の trace は SCR-101/102/103/901 のみ（NFR-SC-29・SCR-001〜010 が欠落）。NFR-SC-29 を参照するテスト関数が 0 件となり、確認表は合否「－」。1行注釈へ修正（route=INTEGRATION_TEST）。同形の `test_it_browser.py:127-128`（helper _full_operation_flow、FR-043/044/045 のみ有効）は情報
- SR-TA-001: 拡大継続。NFR-SC-29 の「実装リンクあり」は `app/tests/integration/_helpers.py` のみ由来。加えて SR-TA-007 の原因（tests が code 入力指紋に含まれる）にもなっている。Policy の code.exclude に `**/tests/**` を加えるかは親の判断
- SR-TA-009（新規・情報）: STATIC_QUALITY/STATIC_SECURITY の IT-103〜131 は JUnit suite=scope_checks に case_id 名で記録され、テスト関数注釈を持たないため確認表へ結果が投影されない（NFR-AV-01、EN-01/02/03/05/07/08/09/11/12、LG-04/05、MG-01、OM-19、PF-16/17、SC-07/11/25/26 が合否「－」）。実行結果の確認は integration-test-evidence.json の case_results による。NFR-SC-11 は Production Code 注釈なし（依存定義ファイルは code 対象外）

## 2026-12-16T03:35 INTEGRATION_TEST 再監査（round7 後）での更新

- 機械判定: PASS（FAIL 0・WARN 0）。expected FR 26/26
- SR-TA-007: 結合側は解消。integration_test の input_fingerprint 37832791… は現在値と一致、JUnit SHA-256 一致。初回項目表の SHA-256 も index と一致（上書きなし）
- SR-TA-008: 解消。`test_it_dast.py:376` の定義注釈が NFR-SC-29・SCR-001〜010・SCR-101〜103・SCR-901 を全件保持し、確認表 NFR-SC-29・SCR 14件が充足。`test_it_browser.py:127` も全15 ID 有効。複数行の定義注釈は 0 件
- `#trace:ID,...`（空白なし）形式: パーサ HASH_TRACE（`^\s*#\s*trace\s*:\s*`）が受理し、ID 分割も正常。SKILL 例 `# trace: ` とは表記揺れだが機械上有効
- SR-TA-010（新規・重大度 高・完了判定上 blocking）: 単体試験の実行版記録が現在入力と不一致に転じた。reports/unit-test/trace-execution.json の input_fingerprint e2deab90… ≠ 現在値（JUnit SHA-256 は一致）。原因は 03:24:48 の `app/tests/integration/test_it_dast.py`・`test_it_browser.py` 変更が code.include（app/**/*.py）経由で unit_test の入力指紋に含まれるため（SR-TA-001 と同根。Production Code・単体テストは 03:02 の記録以降不変）。確認表で unit と integration の双方に紐づく要件（FR 26件全件・IFR-001・NFR 多数）が「実行版未確認／再実行が必要・未確認」。現在入力で単体テスト実施対象を再実行し `--record-test-run unit_test` で記録する（route=UNIT_TEST）。再発防止として、全試験コードの変更を終えてから単体→結合の順に再実行・記録するか、Policy の code.exclude に `**/tests/**` を加えるかを親が判断する

## 2026-12-16T03:54 INTEGRATION_TEST 再監査（Unit round5・QR-IT-002 対応後）での更新

- 機械判定: PASS（FAIL 0・WARN 0）。expected FR 26/26
- SR-TA-010: 解消。unit_test の input_fingerprint 050d3656… と integration_test の 37832791… がともに現在値と一致し、JUnit SHA-256 も一致。確認表で「実行版未確認／再実行が必要」は 0 件。FR 26件・IFR-001・SCR 14件・NFR 33件が充足
- 初回項目表 integration-test-items-start.json の SHA-256 は index と一致（上書きなし）
- SR-TA-011（新規・情報）: 結合テストで合格しているが Production Code 注釈がないため「未確認」の NFR 11件（NFR-LG-01/06/07/08、OM-05、SC-21、US-01/05/06/07/08）。法令・互換性・運用など横断要件で、コードへの直接注釈の要否は Implementation／親の判断。C12（FR のみ）には影響しない
- SR-TA-001（継続・中）・SR-TA-009（継続・情報）: 変更なし

## 2026-12-16T03:59 FULL 最終監査での更新

- 機械判定: PASS（FAIL 0・WARN 0）。FULL の fail 対象 C01/C05/C06/C07/C10/C11/C12、warn 対象 C08。C02/C03/C04/C09 は EXCLUDED_BY_PROFILE
- FULL でのみ FAIL 化する C10: 0 件（FR/NFR/SEC 全件にテスト参照またはケース設計あり）。expected FR 26/26（100%）
- 実行版: unit_test（050d3656…）・integration_test（37832791…）とも入力指紋・JUnit SHA-256 が現在値と一致。確認表で実行版未確認 0、不合格 0、未解決あり 0
- 確認表: 充足 FR 26/26・IFR 1・SCR 14・NFR 33。実施対象外 NFR 51。未確認 NFR 31（SR-TA-011 の 11件、SR-TA-009 の 20件）・DR 15・UC 13（DR/UC は C10 の必須対象外）
- 初回項目表: unit（unit-test-items-start.json）・integration（integration-test-items-start.json）とも SHA-256 が index と一致（上書きなし）
- loop-control: retry-ledger 11件すべて RESOLVED、unresolved-results は CLEAR（0件）。親報告の「10件」と件数が異なるため親で照合すること
- C08: `--commits` 未指定のため未監査（合格の証拠ではない）。main..HEAD は 4803ff0「要件定義書の反映」1件で要件/CR 接頭辞なし（指定すれば WARN 相当）。実装・試験成果物は未コミット
- SR-TA-001（継続・中・非 blocking）: 試験支援コード 3 ファイルが role=code。NFR-SC-29 の要件→実装は _helpers.py のみ由来。SR-TA-007/010 の原因でもあった。Policy 修正は親の判断
- SR-TA-009（継続・情報）・SR-TA-011（継続・情報）: 変更なし。完了は EXPERIMENT_EXECUTION_TARGETS 内であり、実施対象外 51件を含む全 NFR の達成を意味しない
