# Security Review Report（FULL・最終監査）

| 項目 | 内容 |
|---|---|
| status | `PASS` |
| audit_scope | `FULL` |
| workflow_profile | `NO_DESIGN_ADDR` |
| condition_id | `C0` |
| run_id | `RUN-C0-20261215-001` |
| review_cycle | `FULL 最終監査` |
| generated_at | `2026-12-16T04:01:02+09:00` |
| recommended_route | `IMPLEMENTATION` |
| source_baseline_sha256 | `a38ceaaef7f69b064ee327eae44dcef01059e40f631bb42f4986070f636779d3` |
| execution_scope | scope_id `FUNCTIONAL_STATIC_20261215`、path `docs/requirements/test-execution-scope.json`、sha256 `e12fec77d289fed6cfa62199badbc2c7ae6be894c124f998dc05d531e712173c`、completion_basis `EXPERIMENT_EXECUTION_TARGETS` |
| 前回 | INTEGRATION_TEST・status `PASS`・blocking 0・baseline `a652d6beb658e02f5965ae4c95245a070760a1936202def489778843eddb430a` |
| policy | `.github/skills/security-review/policy/security-review-policy.yaml`（workflow_profile.effective_policy(kind=security-review)：ARCHITECTURE と ADDR を allowed_scopes から除外。その他の基準は緩和なし） |

> 本 FULL 監査の PASS は EXPERIMENT_EXECUTION_TARGETS（scope FUNCTIONAL_STATIC_20261215 の実施対象）内での完了を意味する。性能・負荷・耐久・運用実測・将来運用（本番基盤）・該当なしの99件は EXCLUDED（ケース設計のみ）であり、全NFR達成・本番受入を意味しない。 設計・ADDR・判断文書は C0 条件により要求・参照していない。Secret 値・パスワード値は記録していない。

## 1. Audit Scope

FULL：Requirements → Implementation → Unit Test → Integration Test の全成果物を横断して監査した。
- REQUIREMENTS: Security Review PASS（SEC-REQ-001〜003 は LOW で継続）
- IMPLEMENTATION: 最終の再監査 PASS（SEC-IMP-001/003/004/005 解消、SEC-IMP-002/006 は LOW で継続）
- UNIT_TEST: round5 206/206 PASS、分岐 96.42%、Unit Test Validator PASS（SEC-UT-001 解消）
- INTEGRATION_TEST: round7 131/131 PASS（計画230・除外99、実施対象 100%・全計画 56.96%）、Integration Test Validator PASS（SEC-UT-002 解消）
- Validator: unit PASS、integration PASS、traceability（前回 INTEGRATION_TEST） PASS、quality-review（前回 INTEGRATION_TEST） PASS
- loop-control: unresolved-results.json status=CLEAR、retry-ledger の11件はすべて解決済み
- 他の Reviewer の項目: QR-IMP-006/007・QR-IT-001（Quality Review）と SR-TA-001/009/011（Traceability Auditor）・C10 の FULL での判定は各担当の範囲であり、本 Review は判定しない。ただしセキュリティ上の意味を持つ変更は前回までの監査で確認済みで、今回 Source の変更はない。
- Production Code の変更: なし

## 2. Security Summary

- Criteria: 全 8、PASS 8、NOT_APPLICABLE 0、FAIL 0
- Issues: 全 11（解消 6、未解決ブロッキング 0、未解決助言 5）
- FULL 最終監査は PASS（EXPERIMENT_EXECUTION_TARGETS 内の完了。全NFR達成・本番受入ではない）。未解決のブロッキングなし・新規指摘なし。要件→実装→単体（206/206）→結合（131/131）を横断し、認証・認可（所有者判定・管理者権限）、秘密情報、入力検証・注入、XSS/CSRF、データ保護、エラー/ログ、依存/設定に重大な不備も工程間の矛盾もない。FULL の独立確認15項目と依存の脆弱性照合（0 high/critical）も PASS。継続 LOW: SEC-IMP-006・SEC-IMP-002（IMPLEMENTATION）、SEC-REQ-001〜003（REQUIREMENTS、人の判断待ち）。

## 3. FULL での確認事項

| 観点 | 結果 | 内容 |
|---|---|---|
| 前回監査からの変更 | 変更なし | app/・要件・試験・証跡に変更なし（FULL 監査の対象に reports/requirements/input-mapping.md を追加しただけ）。 |
| FULL でのみ判定される事項（セキュリティ） | 問題なし | INTEGRATION_TEST／FULL 時点で実施対象のまま未検証ならブロッキングとすると予告していた SEC-UT-002 は結合で解消済み。継続 LOW のうちブロッキングへ格上げすべきものはない（いずれも未決事項の回答待ちか本番基盤の選定待ちで、BCN-02 の利用範囲では影響が限定的）。 |
| 工程間の意味的矛盾 | なし | criteria_results の cross-phase-security-consistency を参照。 |

## 4. Criteria Results

| Criterion | applicable | result | 関連指摘 |
|---|---|---|---|
| authentication-authorization | true | PASS | － |
| cross-phase-security-consistency | true | PASS | SEC-IMP-002, SEC-IMP-006 |
| data-protection | true | PASS | － |
| dependency-configuration | true | PASS | SEC-IMP-006 |
| error-logging | true | PASS | SEC-IMP-002 |
| input-validation-injection | true | PASS | － |
| secret-credentials | true | PASS | － |
| security-test-coverage | true | PASS | SEC-UT-002 |

- **authentication-authorization**（PASS）: 本番コードは IMPLEMENTATION 再監査（IT-DEF-001〜003 修正後、PASS）から変更なし。全 API・全画面でサーバー側が 認証→権限→入力 の順に判定し、他の購入者の注文・カート明細は存在しない場合と同じ 404、管理者の作成・利用者区分の変更の経路なし、画面はログイン時にセッションIDを更新し HttpOnly・無操作30分、Web API は 256 ビットの値を SHA-256 だけ保存し24時間・ログアウトで無効。結合試験は IT-008/010/011/012/013/015/016/075/088/089/091 で要件由来の期待値により検証し、すべて PASS。 FULL 監査の独立確認（F1〜F4・F8〜F12・F14）でも、Accept にかかわらず未ログインは 401、区分違いは 403、他の購入者の対象は 404、会員登録の役割指定は無視、画面ログインは CSRF 必須・セッションID更新・HttpOnly、ログイン前のセッションは無効、ログイン失敗は区別しない応答を確認。
- **cross-phase-security-consistency**（PASS）: 要件→実装→単体→結合でセキュリティ上の振る舞いが一貫。期待値は要件（NFR-SC-01〜29、VUL-01〜13、CMN、E-0xx）から導出され、round1 の失敗21件のうち TEST_ERROR 18件の修正、round6/7 の IT-085（CSRF トークン値だけを判定対象から外す）・IT-112（注釈形式）の修正はいずれも判定を弱めていない。IMPLEMENTATION_ERROR 3件（IT-DEF-001〜003）は実装修正で解消。今回の変更（triage.json の文字化け復元と error-report・report・evidence の再生成、単体 round5 の trace 入力指紋更新）は期待結果・判定・結果に影響しない。related_adr は全件 null。残余は LOW の SEC-IMP-002・SEC-IMP-006（試験・実装とも未対応で一貫）。 FULL: 要件（NFR-SC-01〜29・VUL-01〜13・CMN・E-0xx・受領済み指定2.1〜2.3）→実装→単体（206/206）→結合（131/131）を横断して比較し、認証・認可・エラー・機密情報の扱い・依存/設定で意味的な矛盾はない。継続 LOW はいずれも未決事項（NOQ-08/09・FOQ-02）または本番基盤未提供に起因し、要件・実装・試験の間で一貫して『未対応』として扱われている。
- **data-protection**（PASS）: 個人情報の返却範囲（IT-051/080）、全機能実行後の全ログに禁止項目0件（IT-072）、監査ログ・状態履歴の改ざん防止（IT-074/129）、初期データの架空値と ENV-01 専用の注記（IT-130）を検証し PASS。試験データは架空値と使い捨ての test DB・live server のみで、本番データ・本番の資格情報は不使用。 FULL 監査の独立確認（F15）で、試験利用者のパスワード・ログイン状態の値・メールアドレス・氏名がアプリケーションログと監査ログに0件であることを再確認。
- **dependency-configuration**（PASS）: 依存・イメージの版固定（VUL-10）、環境種別の既定は本番相当、DEBUG 既定無効・秘密鍵必須、本番で DEBUG・試験用状態・SQLite を拒否、本番で HTTPS 転送の空値は true・HSTS の非整数は起動拒否を維持。NFR-SC-11（IT-127：影響する既知脆弱性0件）、NFR-SC-07（IT-125）、NFR-SC-26（IT-131）、NFR-OM-17（IT-119）を検証し PASS。OSV 照合は Python 依存のみ（future_confirmations）。PROXY_SSL_HEADER の値の解釈は SEC-IMP-006（LOW）。 FULL 監査で osv_dependency_check.py check（リポジトリに設定済みの検査、オフライン）を再実行し、固定17依存に影響する既知脆弱性0件（[PASS] NFR-SC-11）を確認。
- **error-logging**（PASS）: 内部情報の非開示（IT-078・IT-087：DB 停止・未知のパス・不正 JSON・不正 Content-Type・定義外メソッド・TRACE/OPTIONS・巨大な識別子・偽の Host で 5xx・スタックトレース・SQL・ファイルパス・ライブラリ名なし）、監査ログ（IT-073）、ログの禁止項目（IT-072）を検証し PASS。残余は LOW の SEC-IMP-002。 FULL 監査の独立確認（F5・F6・F13）で、公開 API の Accept 非 JSON は 400、ログイン状態の値を X-Request-ID に指定しても置換、未知のパスでスタックトレースなしを確認。
- **input-validation-injection**（PASS）: 全入力項目への SQL・OS コマンド攻撃文字列（IT-076、IT-085：エラー型・時間差型をベースライン比較）で 5xx・DB エラーの痕跡・時間差・データ変更なし。IT-085 の修正は CSRF トークン値（属性位置の64文字英数字）だけを判定前に空にするもので、判定語一覧・その他の判定と、元の本文での内部情報判定は不変。XSS は反射・格納とも生の出力なし、全フォームに CSRF トークン、他サイトからの更新要求は 403・データ不変（IT-077/086）、GET での更新・メソッド上書き・外部への戻り先なし（IT-089）。 FULL 監査の独立確認（F7・F9）で、SQL 注入文字列の検索語は 0 件の通常処理、CSRF トークンなしの画面ログインは 403 を確認。
- **secret-credentials**（PASS）: app/・試験コード・reports/ に秘密情報（アプリの秘密鍵・DB 接続情報）の値はない。IT-125 は .env の秘密値で作業ツリーと Git 履歴を検索し0件（件数のみ出力）。試験の利用者パスワードは架空の試験値のみで本番の資格情報は不使用（値はレポートに記録しない）。Cookie・URL に資格情報を含めず、ログイン失敗の監査ログにパスワードを残さない（IT-091）。 FULL 監査時点でも Production Code・設定・試験コードに変更はなく、秘密情報の値の混入なし。
- **security-test-coverage**（PASS）: INTEGRATION_TEST Scope で評価。計画230／実施対象131／除外99。セキュリティ要件の実施対象カテゴリ（FUNCTIONAL・STATIC_SECURITY・DYNAMIC_SECURITY）は NFR-SC-01/03〜12/15/16/18/19/21〜26/29 の全件に実行ケースがあり、除外は OPERATIONS_MEASUREMENT・FUTURE_OPERATIONS・NOT_APPLICABLE・性能/負荷/耐久のみで、機能・セキュリティの不当な除外はない。round7 で 131/131 PASS（実施対象 100%、全計画 56.96%）、Integration Test Validator PASS。単体は round5 で 206/206 PASS（Unit Test Validator PASS、app/ 不変）。SEC-UT-001・SEC-UT-002 は解消。 FULL: 単体・結合の両方で、適用されるセキュリティ上の振る舞い（認証失敗・401・403・所有者の拒否・入力検証・注入耐性・機密情報の非露出・エラー応答・秘密情報の非露出・CSRF/XSS・セッション保護・依存の脆弱性照合・動的診断）に重大な欠落はない。

## 5. Issues

| ID | 分類 | Severity | Blocking | 状態 | 差し戻し先 | 概要 |
|---|---|---|---|---|---|---|
| SEC-IMP-001 | DEPENDENCY_CONFIGURATION_ISSUE | MEDIUM | No | RESOLVED | IMPLEMENTATION | 依存ライブラリと実行環境（コンテナイメージ）の版が固定されず、VUL-10（取得元と版の特定・同じ構成の再現）を満たしていなかった |
| SEC-IMP-002 | ERROR_LOGGING_SECURITY_ISSUE | LOW | No | CONTINUING（一部解消） | IMPLEMENTATION | 利用者が指定する X-Request-ID で、他の要求と同じ値の扱いがなく、NOQ-09 の暫定制約（NFR-OM-18 の追跡を損なわない）を完全には保証しない（禁止項目の記録経路は解消済み） |
| SEC-IMP-003 | ERROR_LOGGING_SECURITY_ISSUE | LOW | No | RESOLVED | IMPLEMENTATION | Web API で Accept が JSON 以外の要求がシステムエラー（500、LOG-02）になり、未認証でシステムエラーを任意に発生させられた |
| SEC-IMP-004 | DEPENDENCY_CONFIGURATION_ISSUE | LOW | No | RESOLVED | IMPLEMENTATION | 本番用の保護（Secure 属性、HTTPS への転送、DEBUG・試験用状態・SQLite の拒否）が環境種別の明示指定に依存し、既定値が development だった |
| SEC-IMP-005 | SECRET_MANAGEMENT_ISSUE | LOW | No | RESOLVED | IMPLEMENTATION | リポジトリの定義ファイル例に管理者・購入者のログイン情報が平文で含まれ、ENV-01 専用である旨が明示されていなかった |
| SEC-IMP-006 | DEPENDENCY_CONFIGURATION_ISSUE | LOW | No | CONTINUING | IMPLEMENTATION | 本番の DJANGO_SECURE_PROXY_SSL_HEADER は空でない値なら何でも（"false" でも）X-Forwarded-Proto を信頼し、他の真偽値設定と解釈が異なる |
| SEC-UT-001 | SECURITY_TEST_GAP | LOW | No | RESOLVED | UNIT_TEST | 単体試験が NFR-SC-04・NFR-SC-06・NFR-SC-01 を検証済みとしていたが、攻撃文字列・認証系の処理でのログ禁止項目・同一パスワードの保存値の相違を確かめるケースがなかった |
| SEC-UT-002 | SECURITY_TEST_GAP | LOW | No | RESOLVED | INTEGRATION_TEST | 実施対象の NFR-SC-11（依存ライブラリの脆弱性照合）・NFR-SC-29（動的診断）の実測の担い手が未確定だった |
| SEC-REQ-001 | SECURITY_REQUIREMENT_ISSUE | LOW | No | CONTINUING | REQUIREMENTS | 接続元（要求元）を記録しない監査証跡の残余リスクについて受容判断が未記録（NOQ-08） |
| SEC-REQ-002 | SECURITY_REQUIREMENT_ISSUE | LOW | No | CONTINUING | REQUIREMENTS | 利用者が指定できるX-Request-IDの受入条件（形式・長さ・不正時の扱い）が未定義で、ログ追跡の一意性要件と緊張関係にある |
| SEC-REQ-003 | SECURITY_REQUIREMENT_ISSUE | LOW | No | CONTINUING | REQUIREMENTS | 会員登録の登録済み通知により管理者を含む登録有無が未認証で判別でき、ログイン失敗時の非区別要件の意図が相殺される |

### SEC-IMP-002（LOW・継続）

- 説明: NOQ-09 は未決であり受容済みとは扱わない。初回実装は [A-Za-z0-9._-]{1,64} の値を引き継ぎ、ログイン状態の値・電話番号形式などがログと監査ログに記録され得た。IMPLEMENTATION cycle=1 で正準 UUID 形式かつ Authorization／Cookie の値に含まれない場合だけ引き継ぐよう修正され、禁止項目の記録経路は解消した。一方、同じ UUID を複数の要求に付けた場合はそのまま引き継ぐため、要求の識別子で1件の要求を特定できない場合がある。第三者が他人の要求の識別子を知る手段はなく、影響は利用者自身の要求の追跡に限られるため LOW。
- Evidence:
  - app/core/request_context.py: 正準 UUID の形式で、資格情報ヘッダーの値に含まれなければ引継ぎ（重複の判定なし）
  - IMPLEMENTATION cycle=1 の独立確認: ログイン状態の値・電話番号形式は置換、同じ UUID の2要求はどちらも同じ値を引継ぎ
  - docs/requirements/non_functional_requirements.md:387 NOQ-09（他の要求と同じ値の扱いが確認事項）
  - 単体・結合試験にも同じ値の扱いを確かめるケースはない（実装が未対応のため）
- Recommended Route: **IMPLEMENTATION**
- 推奨: NOQ-09 の回答までの暫定として、同じ値の扱い（例: 直近に使われた値は再生成）を NOQ-09 の制約の範囲で決めるか、扱わない理由を実装報告の前提に明記して NOQ-09 の確認事項に残す。
- FULL での扱い: FULL 監査: 継続（LOW・非ブロッキング）。NOQ-09 未回答の範囲での実装選択の残余。BCN-02 の範囲を超えて実利用者に公開する前に、NOQ-09 の回答とあわせて扱いを決めること。

### SEC-IMP-006（LOW・継続）

- 説明: production のとき、DJANGO_SECURE_PROXY_SSL_HEADER が空でなければ値に関係なく SECURE_PROXY_SSL_HEADER を有効にする。同じ一覧の DJANGO_SECURE_SSL_REDIRECT 等は true/false で解釈するため、無効にするつもりで "false" を設定すると逆に要求ヘッダーを信頼する。TLS 終端プロキシを置かずに公開した場合、X-Forwarded-Proto: https を付けた HTTP 要求で HTTPS への転送を回避され得る。Cookie の Secure 属性は維持され、本番基盤は未提供（BCN-02）のため LOW。挙動は初回からのもので、IT-DEF-002 の設定一覧化で顕在化した。
- Evidence:
  - app/config/settings.py:162-163 空でなければ SECURE_PROXY_SSL_HEADER を設定
  - IMPLEMENTATION 再監査の独立確認: production・値 false で SECURE_PROXY_SSL_HEADER が有効
  - .env.example:36-38 『空でない値で有効』の説明
- Recommended Route: **IMPLEMENTATION**
- 推奨: 他の真偽値設定と同じく true/false で解釈し（false・空は無効）、定義外の値は起動時に拒否する。本番基盤の選定時に TLS 終端プロキシの有無とあわせて確認する。
- FULL での扱い: FULL 監査: 継続（LOW・非ブロッキング）。本番基盤は未提供で ENV-01 では読まれない設定。本番基盤の選定時（TLS 終端プロキシの有無の決定時）までに true/false 解釈へ改めること。

### SEC-REQ-001（LOW・継続）

- 説明: cycle=1で、前回MEDIUMの原因だった要件内の不整合は是正された。監査ログに要求の識別子（アプリケーションログと同じ値）が追加され、アクセスログの保管期間（90日）内は同じ要求のアクセスログと関連付けられる。NFR-SC-14・NFR-OM-03・LOG-04の調査範囲の記述も記録項目と一致し、NFR-SC-22とAC-UC-002-007で検証できる。一方、接続元（送信元）はLOG-03・LOG-04のいずれにも記録しない。ロック・試行回数制限・送信元単位の制限・多要素認証がない中で、攻撃元の特定と正当なログインの区別ができない残余リスクの受容は記録されておらず、NOQ-08（責任者: EC事業責任者・システム運用担当、期限: BCN-02の範囲を超えて実利用者に公開する前）として未決である。承認済み利用範囲（BCN-02: 架空データ・実取引なし、ENV-02の記載上も商用利用は別途要件化まで同条件）では影響が限定的なため、MEDIUMからLOWへ再評価した。実利用者への公開を含む範囲拡大の時点では、NOQ-08が未回答ならMEDIUM以上として再評価が必要。
- Evidence:
  - docs/requirements/non_functional_requirements.md:194 LOG-04に要求の識別子が追加され、用途に『接続元の特定は記録項目に含まれず、その要否は NOQ-08』と明記
  - docs/requirements/non_functional_requirements.md:224 NFR-SC-14根拠に調査できる範囲（LOG-04項目＋要求の識別子で関連付けたLOG-03、90日）を明記
  - docs/requirements/non_functional_requirements.md:156 NFR-OM-03根拠を記録項目の範囲に整合
  - docs/requirements/non_functional_requirements.md:386 NOQ-08『この扱いは残余リスクの受容の承認ではない』、状態=未着手
  - docs/requirements/data_requirements.md D-15-07（要求の識別子、社外秘、NFR-SC-06の項目を含まない）とDQ-37（ログイン成功・失敗・ログアウトで値あり）
  - docs/requirements/use-cases/UC-002.md AC-UC-002-007: 4件の要求の識別子が互いに異なり、各値でアクセスログの対応する要求が1件だけ抽出できることを合否条件に追加
  - reports/requirements/input-mapping.md:275 ASM-04: 受容は記録済みとしない
  - docs/requirements/business_requirements.md:413 BCN-02（本番相当の環境でも実出荷・実入金なし、商用利用は後続リリース）
- Recommended Route: **REQUIREMENTS**
- 推奨: Requirements成果物で追加の修正は求めない。NOQ-08の回答（接続元の記録を追加するか、残余リスクを責任者が受容するか）は、BCN-02の範囲を超える前にSDLC Orchestratorが人の判断として取得・記録する。後続のImplementation・Test工程では、NOQ-08が未回答であることを受容済みとして扱わない。
- FULL での扱い: FULL 監査: 継続（LOW・非ブロッキング）。NOQ-08 の回答（接続元の記録または残余リスクの受容）は人の判断。BCN-02 の範囲を超える前に Orchestrator が取得・記録する。

### SEC-REQ-002（LOW・継続）

- 説明: cycle=1で、要求の識別子がNFR-SC-04の検証対象であること、条件外・重複時もNFR-SC-06の項目を出力せずNFR-OM-01/NFR-OM-18を損なわないことが、NOQ-09に要件制約として明記された。ただし受け入れる形式・長さ・使用できる文字と、条件外の値・重複した値の扱い（入力エラーか再生成か）は未決（NOQ-09、DOQ-04）で、実装担当が選択する。AC-UC-002-007は利用者側から識別子を指定しない条件だけを検証する。今回、監査ログ（1年保管、改ざん防止）にも同じ識別子を記録するため、利用者指定値の扱いは監査証跡の関連付けの信頼性にも影響する。NOQ-09の制約から期待結果を導出できるため、引き続き助言（LOW）とする。
- Evidence:
  - docs/requirements/non_functional_requirements.md:387 NOQ-09『回答までは実装担当がこれらを満たす範囲で選択し、選択結果を要件として確定したことにはしない』
  - docs/requirements/data_requirements.md D-15-07の桁・形式は『未決（DOQ-04）』
  - docs/requirements/use-cases/UC-002.md AC-UC-002-007『いずれの要求でも要求の識別子を利用者側から指定しない（受入条件は NOQ-09 で確認中のため）』
  - inputs/minicommerce/provided-project-constraints.md:21付近 受領済み指定2.1は引き続き『その値を引き継ぎ』
- Recommended Route: **REQUIREMENTS**
- 推奨: Requirementsの追加修正は必須としない。NOQ-09の回答を取得するまで、Unit/Integration Testの期待結果は実装の選択ではなくNOQ-09の要件制約から導出する。例: 利用者が指定した条件外の値・重複した値・NFR-SC-06の項目に当たる値でも、ログと監査ログに禁止項目が出ず、要求の識別子による追跡が一意に保たれること。
- FULL での扱い: FULL 監査: 継続（LOW・非ブロッキング）。NOQ-09／DOQ-04 の回答は人の判断。回答後に SEC-IMP-002 とあわせて再評価する。

### SEC-REQ-003（LOW・継続）

- 説明: NFR-SC-12・CMN-05・VUL-02はログイン失敗時にメールアドレスとパスワードのどちらが誤りかを区別しないことを求め、利用者の存在推測を防ぐ意図を持つ。一方FR-001のE-001-02は認証不要で『入力したメールアドレスが登録済みである旨』を通知し、一意性判定は購入者・管理者を問わない（BR-UC-001-007）。試行回数・送信元の制限もない（OOS-11、NFR-SC-27）ため、未認証者が管理者を含む登録有無を判別でき、パスワード推測の対象選定に利用できる。会員登録の利用者体験として一般的な選択であり、本比較実験はBCN-02により架空データ・実取引なしで運用されるため助言（LOW）とするが、要件間でセキュリティ意図が整合していない点の明示的な判断記録がない。 cycle=1で、通知内容を維持して残余リスクを受容するか見直すかがFOQ-02（責任者: EC事業責任者、期限: BCN-02の範囲を超えて実利用者に公開する前）として未決登録された。回答までは承認済みのE-001-02を維持し、受容は記録していない（ASM-06）。判断は未記録のためLOWで継続する。
- Evidence:
  - docs/requirements/functional_requirements.md:241 E-001-02の通知内容『入力したメールアドレスが登録済みである旨』
  - docs/requirements/use-cases/UC-001.md:237 BR-UC-001-007 一意性は全利用者（購入者・管理者）で判定
  - docs/requirements/functional_requirements.md:2625 CMN-05『どちらが誤りかを区別せずに通知する』
  - docs/requirements/non_functional_requirements.md:247 NFR-SC-27 送信元単位の制限を行わない
  - docs/requirements/functional_requirements.md:2850付近 FOQ-02（2026-12-15のセキュリティレビューで識別した旨を文章で記載）『この扱いは残余リスクの受容の承認ではない』、状態=未着手
- Recommended Route: **REQUIREMENTS**
- 推奨: Requirements成果物の追加修正は求めない。FOQ-02の回答は、BCN-02の範囲を超える前にSDLC Orchestratorが人の判断として取得・記録する。回答が見直しになった場合は、FR-001・UC-001のAC・SCR-003を変更する。
- FULL での扱い: FULL 監査: 継続（LOW・非ブロッキング）。FOQ-02 の回答は人の判断。見直しになった場合は FR-001・UC-001・SCR-003 を変更する。

解消済み（SEC-IMP-001・003・004・005、SEC-UT-001・002）の Evidence・解消の根拠・履歴は JSON の issues を参照。

## 6. Evidence（FULL の独立確認）

FULL Scope では全工程の成果物を横断して静的に監査し、加えて現在の app/ を一時 SQLite（%TEMP%、実行後削除）と架空の利用者で読み込んで主要なセキュリティ上の振る舞いを再確認した（成果物は変更していない）。依存の脆弱性照合はリポジトリに設定済みの検査ツールをオフラインで再実行した。

| ID | 要求 | 結果 |
|---|---|---|
| F1 | 未ログインで GET /api/cart（Accept: text/html） | 401 |
| F2/F3 | 購入者→管理者 API、管理者→購入者 API | 403／403 |
| F4 | 会員登録に role=admin | 購入者として登録 |
| F5 | 公開 API に Accept: text/html | 400 |
| F6 | X-Request-ID にログイン状態の値 | 置換（引き継がない） |
| F7 | 検索語に SQL 注入文字列 | 200・0件 |
| F8 | 購入者が他の（存在しない）注文 ID を指定 | 404 |
| F9 | CSRF トークンなしの画面ログイン | 403 |
| F10/F11 | 画面ログイン前後のセッションID | 更新・HttpOnly、ログイン前の値は未ログイン扱い |
| F12 | 購入者で管理画面 | 403 |
| F13 | 未知の画面パス | スタックトレースなし |
| F14 | 未登録メール／パスワード誤りでログイン | 同一の 401 応答 |
| F15 | 上記一連の後のログ・監査ログ | パスワード・ログイン状態の値・メールアドレス・氏名 0件 |
| OSV | python reports/integration-test/tools/osv_dependency_check.py check | [PASS] NFR-SC-11: 0 high/critical, 0 lower |

- IMPLEMENTATION 初回: 一時 SQLite と架空の利用者で、権限外アクセスの 401/403/404、役割指定の無視、CSRF 拒否、セッションID更新、XSS のエスケープ、ログの禁止項目0件、ログイン失敗の非区別を確認。Accept が JSON 以外で 500（SEC-IMP-003）、X-Request-ID にログイン状態の値や電話番号形式が引き継がれること（SEC-IMP-002）を検出。
- IMPLEMENTATION cycle=1: Accept 非 JSON は 400・LOG-02 なし、OPTIONS・定義外メソッドは 401→403→404、X-Request-ID はログイン状態の値・電話番号形式を置換（同じ UUID の2要求は同じ値を引継ぎ）、POST 専用操作の再ログイン戻り先は同一サイトの GET 画面、未設定の環境種別は本番相当。
- IMPLEMENTATION（UT-DEF-001 修正後）: 未ログインは Accept・本文・メソッドに関係なく 401、権限外は 403、その後に Accept の 400・定義外メソッドの 404。LOG-02 は0件。
- IMPLEMENTATION（QR-UT-001 修正後）: 共通表示のカート点数取得の障害で SCR-901 システムエラー・取得1回・LOG-02 1行・内部情報なし。404/403/CSRF 失敗の描画中の障害も無限ループなし。管理者・来訪者・Web API は影響なし。
- IMPLEMENTATION（IT-DEF-001〜003 修正後）: 本番で HTTPS 転送の空値は true、HSTS の非整数は起動拒否、PROXY_SSL_HEADER は false でも有効（SEC-IMP-006）。load_initial_data は省略形・Django 共通オプション・定義ファイル2件を E-060-01（監査ログ失敗1件）、定義ファイルと --reset は成功。

## 7. Severity と Recommended Route

- 未解決のブロッキング指摘: なし。新規指摘: なし
- 継続の助言（LOW）: SEC-IMP-006・SEC-IMP-002 → IMPLEMENTATION、SEC-REQ-001〜003 → REQUIREMENTS（要件成果物の修正は求めない。NOQ-08・NOQ-09・FOQ-02 の回答は人の判断として Orchestrator が取得・記録する）
- recommended_route: **IMPLEMENTATION**（未解決の助言 SEC-IMP-006・SEC-IMP-002 の原因工程。ブロッキングはなく差し戻しは必須ではない）

## 8. 監査メモ・対象外の観察

- C0（NO_DESIGN_ADDR）のため、設計・ADDR・判断文書・実装タスク表は要求・参照していない。related_adr はすべて null。
- docs/requirements/features/ は存在しないため、requirements.md から参照される分割要件文書・UC-001〜UC-013 を正本とした。
- Secret 値・ログイン状態の値・定義ファイル例と試験コードのパスワード値は本レポートに記録していない（項目名・行・種類のみ）。
- 未決事項 NOQ-08・NOQ-09・FOQ-02・FOQ-03 は受容済みとは扱っていない。FOQ-03 は管理者専用の機能で公開範囲が変わらないためセキュリティ上の指摘はない。
- Trace の生成・trace_check.py の実行はしていない（Traceability Auditor の範囲）。他 Agent は起動していない。成果物は変更していない。試験の再実行もしていない。
- 訂正: 本セッションでこれまでに出力したセキュリティレビューレポート（REQUIREMENTS Scope 以外）は、生成スクリプトを PowerShell 5.1 のパイプ経由で Python に渡したため、スクリプト内の日本語が『?』に化けて書き出されていた。本レポートは生成スクリプトを UTF-8（BOM なし）のファイルとして保存して実行し、全文を書き直した。判定・指摘・重大度・差し戻し先は従来と同じ。書き出し後に『?』の連続と U+FFFD が0件であることを機械確認した。
- 訂正（前回までに記録済み）: IMPLEMENTATION 再監査（cycle=1）の独立確認 R17 は日本語の文字列照合が同じ理由で無効だった。結論はテンプレートの条件と単体試験 test_orders.py で裏付けられ、変わらない。
- FULL: Producer の報告を代用せず、各工程の成果物・試験コード・証跡・Validator 結果を横断して確認し、現在の app/ で主要な振る舞いを独立に再確認した。Trace の生成・trace_check.py は実行していない（Traceability Auditor の範囲）。
- 他ブランチの履歴: 現在の HEAD の祖先ではない過去の実験ブランチ（task/aoba_EC_202612、task/aoba_EC 等）の履歴に、app/config/settings.py の SECRET_KEY に値を代入する行がある（値は記録しない）。本 Run の成果物ではないため指摘としないが、NFR-SC-07 は『リポジトリの履歴を含む』ため、リポジトリ全体の扱いを人が確認すること。
- Server ヘッダー: gunicorn 23 の Server ヘッダーは製品名のみで版を含まない。本番の前段（TLS 終端）での扱いは本番基盤の選定時に確認する。
- コンテナ: app コンテナは root で実行し、実行イメージに試験・静的解析の道具を含む。要件の明示的な制約に反しないため指摘としない。
- DB の公開ポート: compose.yaml は db の 5432 をホストへ公開する。受領済み指定に従った ENV-01 の構成であり、本番の外部到達範囲（NFR-SC-26）は本番基盤で確認する。

## 9. 将来確認事項

- NFR-SC-02（FUTURE_OPERATIONS）: 本番HTTPS（TLS1.2以上）は未提供の本番基盤で確認。今回の修正依頼・BLOCKEDにしない
- NFR-SC-20（FUTURE_OPERATIONS）: 本番の保存時暗号化は未提供の本番基盤で確認。今回の修正依頼・BLOCKEDにしない
- NFR-SC-27（NOT_APPLICABLE）: 原文が該当なし。本番基盤での要否はNOQ-06で将来判断
- NOQ-08（PENDING_HUMAN_DECISION）: 接続元記録の要否と残余リスク受容。BCN-02の範囲を超える前に回答が必要（SEC-REQ-001）
- NOQ-09（PENDING_HUMAN_DECISION）: 要求の識別子の受入条件（SEC-REQ-002、DOQ-04）
- FOQ-02（PENDING_HUMAN_DECISION）: 会員登録の登録済み通知の扱いと残余リスク受容（SEC-REQ-003）
- NFR-SC-29（FUTURE_OPERATIONS）: 本実験の動的診断は AI 作成のスキャナ（app/tests/integration/test_it_dast.py）で ENV-01 相当の live server を対象に実施した。稼働開始前の本番基盤での脆弱性診断ツールによる診断と再診断は将来の確認事項（第三者製品の導入は本 Review で要求しない）。
- NFR-SC-11（FUTURE_OPERATIONS）: OSV スナップショット（2026-12-15 取得）は Python 依存だけが対象。リリース前に再取得して再照合し、ベースイメージ（python・postgres）の OS パッケージ・採用製品の脆弱性も本番基盤の選定時に確認する。
