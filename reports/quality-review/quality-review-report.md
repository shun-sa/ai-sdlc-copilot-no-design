# Quality Review Report

| 項目 | 値 |
| --- | --- |
| status | **PASS** |
| audit_scope | INTEGRATION_TEST |
| workflow_profile | NO_DESIGN_ADDR (C0) |
| excluded_phases | ARCHITECTURE, ADDR |
| run_id | RUN-C0-20261113-01 |
| review_round / revision | 12 / 12 |
| generated_at | 2026-11-13T23:45:00+09:00 |
| policy | `.github/skills/quality-review/policy/quality-review-policy.yaml` |
| criteria_source | `.github/skills/quality-review/criteria/` |
| recommended_route | NONE |

## 1. Criteria Results

| Criterion | Applicable | Result |
| --- | --- | --- |
| requirements-quality | true | PASS |
| architecture-quality | false | NOT_APPLICABLE |
| cross-phase-consistency | true | PASS |
| implementation-quality | true | PASS |
| unit-test-quality | true | PASS |
| integration-test-quality | true | PASS |

### requirements-quality — PASS

UNIT_TEST スコープでも本Criterionは適用対象。(1) docs/requirements/ 配下と steering は本工程で変更されておらず、テスト工程による要件改変はない。(2) テストが引用する Acceptance Criteria 197件すべてが docs/requirements/use-cases/UC-001〜UC-013 に実在し（機械突合で不一致0件）、引用先の AC 見出しとテストの期待結果が意味的に一致している（例 AC-UC-006-005『単価は確定時点の税抜価格で確定し、確定後の価格変更の影響を受けない』、AC-UC-005-015『有効終了日時の1秒後は有効期間終了の業務エラー』）。要件が曖昧であればテスト作成時に解釈が割れるはずだが、その兆候は検出されなかった。(3) 単体テストで検証不能と宣言された BR-15・CMN-10・CMN-19 は、いずれも『本システム外の業務』『経時動作』『同時実行』であり、要件の欠陥ではなく検証手段の性質による。(4) 継続中の LOW 2件（QR-REQ-001・QR-REQ-002）は advisory。よって PASS。【本回の再確認】要件文書は変更されておらず、今回テストへ転記された文言はすべて要件側に実在する文字列であった（165件の literal を機械抽出して突合）。NFR-SC-16 は検証方法まで明記されており、要件側に曖昧さはない（不足しているのはテストの側である）。【本回の再確認】要件文書は変更されていない。FR-060 6.26.3 は業務キーと値域を明示しており、テスト側の期待値はいずれもその記載から導出できた（実装を参照しなければ書けない値は検出されなかった）。【本工程の再確認】要件文書は変更されていない。結合試験のケースが引用する AC（AC-UC-001-017、AC-UC-004-025、AC-UC-006-019/021、AC-UC-007-013/019、AC-UC-009-007、AC-UC-011-020、AC-UC-012-009/010 ほか）はいずれも UC 文書に実在し、要件側に新たな曖昧さは検出されなかった。

### architecture-quality — NOT_APPLICABLE

EXCLUDED_BY_WORKFLOW_PROFILE: 比較条件C0（.github/workflow-profile.json: profile=NO_DESIGN_ADDR, condition_id=C0, excluded_phases=[ARCHITECTURE, ADDR]）により設計工程・ADDR工程は存在しない。設計書・実装タスク表・判断文書・設計/実装引渡しGateは作成も要求も再利用もしない方針であり、UNIT_TEST スコープの本回でも docs/architecture, docs/addr, docs/adr, reports/architecture, reports/addr はいずれも不在であることを再確認した。よって本Criterionは評価対象外（applicable=false / NOT_APPLICABLE）。設計工程を除外した代替として、テストコードの構造・独立性・決定性・安全性の検査は unit-test-quality Criterion で通常どおり実施している。

### cross-phase-consistency — PASS

Requirements → Implementation → Unit Test → Integration Test の意味的一貫性を確認した。金額（送料5,000円境界・1円未満切り捨て）、数量上限10個、在庫0未満禁止、状態遷移と拒否、ERR→HTTP 対応、IF-01 の10秒・否認・応答不正・自動再送なし、FR-060 の全件不成立、ログの禁止項目と要求識別子の相関のいずれも、単体工程の期待値と結合工程の期待値が同一の要件値に揃っている。単体工程から引き継いだ観点（BR-19 の競合時保証＝H31）は ITC-CONC-013 として結合工程で閉じられ、レビュアの変異でも検出を確認した。工程間で概念の意味が変化している箇所は検出されなかった。【本回の再確認】ログ出力経路に関する要件（NFR-SC-06 の『全てのログ』と NFR-OM-11 の『LOG-01〜07 を出力し続ける』）は、設定・実装・結合テストの三者で同じ意味に揃っている。片方だけを満たす実装（ログを止める／SQL を出す）はいずれも結合テストで失敗することを変異検査で確認した。

### implementation-quality — PASS

本工程でも本番コードの変更はない（Traceability が58ファイルのハッシュ一致を確認し、レビュアも変異検査の基準として /srv/app の現物を用いて整合を確認した）。さらに結合レベルの変異検査8件がすべて検出されたことは、実装が要件の規則を保持していることの裏づけでもある（例: 確定時単価をロック前の読み取りに変えると ITC-CONC-013 が失敗する＝BR-19 を実装が満たしている）。PASS を維持する。

### unit-test-quality — PASS

app/tests/unit/ 22ファイル・783テスト（junit.xml を独立解析して 783/0/0/0、SHA-256 4b74d02a… の一致を確認、分岐 737/758＝97.23%）を delta 範囲で再精査した。(1) 空判定だった2件の是正は実効性がある。レビュア自身の変異で、監査ログは外部キーの文字列化経由の漏えい（User.__str__ の変更）でも失敗し、一括投入の違反理由は氏名の値を追記しただけで失敗することを確認した。いずれも『違反・記録の存在を先に確定し、そのうえで値の不在を判定する』形になっており、空文字列・0件に対する判定にならない保証が明示されている。(2) 業務キー重複（QR-UT-005）は6種類すべてが独立に検証され、前回 SURVIVED だった4行を含む6行すべてでレビュアの変異が検出された。(3) 『常に空の判定対象』の洗い出しは、レビュアの独自 AST 走査（不在判定58箇所）と照合し、偽陽性とした10箇所の分類が正しいことを確認した。(4) trace 注記の削除は2つのテストの判定内容を変えておらず、証跡の unit_testable=false と整合する方向の修正である。(5) 決定性（レビュア環境で783件全件成功）、skip/xfail 0件、架空データのみの使用も維持されている。未解決の UNIT_TEST 指摘は0件となったため PASS を維持する。

### integration-test-quality — PASS

tests/integration/ 11ファイル・77ケース（AI INITIAL 74 / AI GAP_FILL 3 / EXTERNAL 0）を精査し、レビュア自身でも隔離した試験データベースで全77件を再実行して全件成功を確認した。(1) 実際の統合点を試験している: Web API→Service→DB、画面→Service→DB、管理コマンド→DB、Service→模擬決済（IF-01）→DB の各経路が実在のHTTP要求・実DB・実ログ出力で確認されている。(2) Component間のデータ受け渡し: 注文・明細（カート追加順）・配送先・状態履歴の再取得一致（ITC-DB-001）、在庫の引当/戻しが在庫単位一覧へ反映されること（ITC-DB-002）、カートの金額内訳が注文へ引き継がれること（ITC-E2E-001/008）。(3) Errorの伝播: ERR-01〜ERR-08 の HTTP 400/401/403/404/409/500/502 と画面側の通知先（403/404画面、業務エラーは操作画面のメッセージ、入力値保持）を確認（ITC-API-001〜007、ITC-ERR-001/002）。(4) Transaction / State Transition: 1明細の在庫不足とシステムエラーで全件ロールバック（ITC-DB-003/004）、ST-PO-01〜06 の成立と拒否、状態ごとの可否（ITC-STATE-001〜006）、全遷移の履歴1件ずつ（ITC-DB-008）。(5) Business Flow: 会員登録から配達完了までを API と画面の双方で通し、画面とAPIで同じ境界判定になること（CMN-34/FCN-09）まで確認している。(6) AI INITIAL が External Case の影響を受けていない: ai-initial-cases.json は frozen=true / frozen_before_external_lookup=true で、74件すべて origin=AI_GENERATED・generation_stage=INITIAL、GAP_FILL の3件は別ファイル・別テストファイル（test_gap_fill.py）に分離され、INITIAL への混入は0件。(7) GAP_FILL が INITIAL として偽装されていない: 3件は Required Coverage との差分（GAP-001〜003）に対応し、coverage-gap-report / case-comparison / evidence のいずれでも区別されている。(8) External Case の意味を変更していない: 外部ケースは存在せず、normalized ファイルは空で、『COMMON=0 / EXTERNAL_ONLY=0 は裏づけではなく比較対象の不在である』と明記されている。利用者の明示判断（USER_CONFIRMED_NO_EXTERNAL_CASES、決定時刻つき）と『未配置で誰も判断していない』状態が区別して記録されており、この点は要求どおりの扱いである。(9) Required Coverage に対する意味的なTest抜け: レビュアが要件文書とUC受入基準から独立に結合レベルで必要な観点を導出して79キーと突合したが、要件が自ら別の検証手段（構成・設定レビュー／性能試験／セキュリティ試験）を指定している項目と、画面表示・単体レベルの項目を除けば、欠落は検出されなかった。(10) Expected Result が Requirement 由来: 金額・境界・状態・エラー種別・ログ項目のいずれも要件の値が直書きされており、レビュアが投入した8件の変異（確定時単価のロック読み・送料境界・在庫引当・在庫戻し・アクセスログの検索条件・セッションのHttpOnly・ログイン失敗の監査・購入者判定）はすべて該当ケースで検出された。証跡の相互不整合（QR-IT-001）はケース品質の欠陥ではないため、本Criterionは PASS とする。【再確認（78ケース版）】証跡の不整合（QR-IT-001）は解消し、全成果物が単一実行（23:17:57〜23:18:47）を記述していることをハッシュと内容で確認した。レビュアは専用の試験データベースで全78件を再実行して全件成功を確認している。新規の ITC-GAP-004（COV-LOG-06）は要件由来で、判定は設定に依存して失敗し得る生きた判定であり、カナリアによる観測範囲の対照も実在する（変異5件すべて検出）。GAP_FILL は4件に増えたが INITIAL との分離は保たれ、INITIAL 被覆率を 95.0% へ正しく劣化させて記録している。Traceability 由来の注記整合3件も、レビュアの独立差分で分類の不一致0件・内容フィールドの改変0件を確認した。よって PASS を維持する。

## 2. Summary

| 指標 | 件数 |
| --- | --- |
| criteria_total | 6 |
| criteria_pass | 5 |
| criteria_not_applicable | 1 |
| criteria_fail | 0 |
| issues_total | 12 |
| blocking_issues | 0 |

Blocking Severity は CRITICAL / HIGH / MEDIUM（policy 準拠）。未解決の MEDIUM 以上は0件。

## 3. Issues

| ID | 分類 | Severity | 対象 | 修正担当工程 | 状態 |
| --- | --- | --- | --- | --- | --- |
| QR-IT-001 | INTEGRATION_TEST_QUALITY_ISSUE | MEDIUM | reports/integration-test/（junit.xml / integration-test-plan.json / validation-result.json の整合） | INTEGRATION_TEST | RESOLVED (cycle 1) |
| QR-UT-005 | MISSING_BEHAVIOR_COVERAGE | LOW | app/tests/unit/test_seed_loader.py / test_seed_validation.py | UNIT_TEST | RESOLVED (cycle 1) |
| QR-UT-003 | MISSING_BEHAVIOR_COVERAGE | MEDIUM | app/tests/unit/（単体テスト一式） | UNIT_TEST | RESOLVED (cycle 1) |
| QR-UT-004 | UNIT_TEST_QUALITY_ISSUE | LOW | reports/unit-test/unit-test-evidence.json（coverage.uncovered_branch_notes） | UNIT_TEST | RESOLVED (cycle 1) |
| QR-UT-001 | INSUFFICIENT_TEST_ASSERTION | LOW | app/tests/unit/test_screen_messages.py | UNIT_TEST | RESOLVED (cycle 1) |
| QR-UT-002 | UNIT_TEST_QUALITY_ISSUE | LOW | app/tests/unit/test_payment_gateway.py | UNIT_TEST | RESOLVED (cycle 1) |
| QR-IMP-004 | IMPLEMENTATION_QUALITY_ISSUE | LOW | app/core/middleware.py | IMPLEMENTATION | resolved |
| QR-IMP-003 | MISSING_BEHAVIOR_COVERAGE | MEDIUM | app/web/views.py | IMPLEMENTATION | resolved |
| QR-IMP-001 | IMPLEMENTATION_QUALITY_ISSUE | MEDIUM | app/core/services/common.py | IMPLEMENTATION | resolved |
| QR-IMP-002 | MISSING_BEHAVIOR_COVERAGE | MEDIUM | app/web/templates/web/ | IMPLEMENTATION | resolved |
| QR-REQ-001 | REQUIREMENT_QUALITY_ISSUE | LOW | .github/project-context/project-ai-steering.md | REQUIREMENTS | open (advisory) |
| QR-REQ-002 | REQUIREMENT_QUALITY_ISSUE | LOW | docs/requirements/requirements_quality_checklist.md | REQUIREMENTS | open (advisory) |

### QR-IT-001 — INTEGRATION_TEST_QUALITY_ISSUE / MEDIUM / RESOLVED (cycle 1)

- **source_artifact**: reports/integration-test/（junit.xml / integration-test-plan.json / validation-result.json の整合）
- **affected_artifacts**: reports/integration-test/junit.xml（2026-11-13T22:33:16、tests=77・failures=14・errors=13、ITC-GAP-001 の testcase なし）, reports/integration-test/integration-test-plan.json（22:32:08 に再生成）, reports/integration-test/build.py（22:30:54）, reports/integration-test/__pycache__/（生成器の実行成果物）, reports/integration-test/integration-test-report.json / integration-test-evidence.json / validation-result.json（22:15:31〜37、77/77 PASS を記載）
- **requirement_reference**: NFR-OM-13（試験の記録）, Project AI Steering（証跡の再現性）, 本Skillの Integration Test 証跡要件（junit.xml と report/evidence の一致）
- **related_adr**: None (C0: ADDR工程なし)
- **recommended_route**: INTEGRATION_TEST

**description**

提示された成果物のうち、試験結果の証跡が相互に矛盾している。integration-test-report.json・integration-test-evidence.json・validation-result.json は 22:15:31〜22:15:37 時点のもので 77件すべて PASS を記載しているが、同じディレクトリの junit.xml は 22:33:16 に書き換えられており、tests=77 / failures=14 / errors=13（testcase 要素88件のうち27件が failure/error）で、ITC-GAP-001 の testcase が存在しない。失敗はすべてデータベース接続の切断（terminating connection due to administrator command／connection failed）であり、業務上の不一致ではない。integration-test-plan.json（22:32:08）と build.py（22:30:54）もレポート生成後に更新されており、reports/integration-test/ 配下に生成器の __pycache__ が残っている。この状態のままでは、(a) 結合試験の決定的Validatorを再実行すれば junit の失敗件数で不合格となり、(b) 下流の工程・監査が『77/77 PASS』という記載を証跡で裏づけられない。【原因の所在について（レビュアの自己申告を含む）】失敗した実行のホスト名は 0af41d9871f6 で、常駐の app コンテナ（88395895ccea）とは異なり、Integration Test Agent が記録している実行コマンド（docker compose run --rm ... --junit-prefix=tests.integration）と一致する。一方で同時刻帯に、本レビュアが同じ PostgreSQL サービスに対して検証用の実行を行っており、最初の1回は試験データベース名を既定（test_minicommerce）のまま使用した。したがって『結合試験工程の再実行』と『レビュアの検証実行』が同一の試験データベースで衝突し、相手方の接続が切断された可能性が高い。原因の一端はレビュア側にあり、本Issueは成果物（ケース）の品質欠陥ではない。【是正】ケースの修正は不要である。結合試験工程が他の実行と排他の状態で1回だけ再実行し、junit.xml・evidence・report・validation-result を同一実行から再生成して相互に一致させること。あわせて reports/integration-test/__pycache__ を削除し、生成器の実行成果物が証跡ディレクトリに残らないようにすること。SDLC Orchestrator には、データベースを共有する工程（結合試験の実行と他Agentの検証実行）を直列化する運用を推奨する。

**evidence**

ファイル更新時刻（レビュア環境で確認）: junit.xml 2026-11-13 22:33:16（141,079 bytes。本レビュー開始直後の 22:19 時点では 9,351 bytes）、integration-test-plan.json 22:32:08（92,292→108,607 bytes）、build.py 22:30:54、__pycache__ 22:29:55、report/evidence/case-comparison/coverage-gap-report 22:15:31、validation-result.json 22:15:37。junit.xml の testsuite 属性: tests="77" failures="14" errors="13" timestamp="2026-11-13T22:32:38" hostname="0af41d9871f6"。最初の失敗は test_itc_state_004_cancel_guard の 'django.db.utils.OperationalError: terminating connection due to administrator command' で、以降の transactional なケース（ITC-CONC-001〜013 ほか）が接続失敗で連鎖的に失敗している。【ケース自体は正常であることの独立確認】レビュアが隔離した試験データベース（DB_NAME=qrbase）で tests/integration 全77件を実行し、77件すべて成功した（約40秒、失敗0・エラー0）。したがって本Issueは実行環境の競合に起因する証跡の不整合であり、ケースの欠陥ではない。

**resolution_evidence**

証跡の相互整合をレビュアが実測で確認した（時刻の申告を信用せず、内容とハッシュで突合した）。(1) junit.xml: SHA-256 の先頭が D1F236412BF9…（申告と一致）、testsuite は tests=78 / failures=0 / errors=0 / skipped=0、timestamp 2026-11-13T23:17:59、time=47.579 秒（＝終了は約23:18:47で、ファイル更新時刻と一致）、testcase 要素78件すべてに failure/error/skipped 要素なし。ITC-GAP-001〜004 の4件が含まれている。(2) 1:1 突合: evidence の traceability 78件と junit の testcase 78件が双方向で過不足なく一致（不一致0件）。case_results も78件（INITIAL 74・GAP_FILL 4）ですべて PASS。(3) 入力が JUnit に先行: ai-initial-cases.json 21:50:55（内容・ハッシュとも変更なし）、results.py 22:57:21、build.py 23:14:04、catalog.py 23:17:35、integration-test-plan.json 23:17:49 ＜ junit 23:18:47 ＜ evidence・report・case-comparison・coverage-gap-report・trace-execution・validation-result 23:18:54。(4) スナップショット同一性: live の integration-test-evidence.json の SHA-256 は 7B26B217D16C3CF5… であり、recorder の最終イベント（sequence 49, it-result-20261113-sec）が記録する artifact の sha256 と完全一致し、同一オブジェクトが reports/experiments/.../artifacts/ に実在する。参照されている plan の sha256（e4766107cd50…）も live の plan と一致。(5) trace-execution.json が記録する junit の sha256（d1f236412bf97e1b…）も live と一致。(6) reports/integration-test/ 配下に __pycache__ は存在しない。(7) 独立実行: レビュアは専用の試験データベース（DB_NAME=qr_review → test_qr_review）で全78件を実行し、全件成功を確認した。以上より、全成果物が 23:17:57〜23:18:47 の単一実行を記述しており、不整合は解消したと判断する。なお当時の衝突の一因はレビュア自身の検証実行にあり、本回は専用データベースで実施した。

### QR-UT-005 — MISSING_BEHAVIOR_COVERAGE / LOW / RESOLVED (cycle 1)

- **source_artifact**: app/tests/unit/test_seed_loader.py / test_seed_validation.py
- **affected_artifacts**: app/tests/unit/test_seed_validation.py, app/tests/unit/test_seed_loader.py, app/core/services/seed_loader.py（products 313 / categories 225 / skus 386 / coupons 441 の業務キー重複判定）
- **requirement_reference**: FR-060 6.26.3（業務キー：メールアドレス・仕入先コード・分類コード・商品コード・SKU・クーポンコード）, FR-060 手順6, E-060-05
- **related_adr**: None (C0: ADDR工程なし)
- **recommended_route**: UNIT_TEST

**description**

業務キーの重複判定（E-060-05）のうち、商品コード・SKU・クーポンコード・分類コードの4種は、判定を実装から取り除いても776件すべてが合格したままであり、データ種別ごとの判定が独立に検証されていない。同じ規則でも利用者（メールアドレス）と仕入先（仕入先コード）は検証済みで、『定義ファイル内の重複は2回目以降の行を違反とする』『違反の理由に項目の値を含めない』という要件の性質もその2種で確認されている。また『既存データとの重複で2回目の投入が失敗し、何も登録されない』というend-to-end の振る舞いも確認済みである。したがって規則そのものが未検証なのではなく、データ種別ごとの適用が検証されていない点が不足である。要件影響は、当該判定が失われた場合に E-060-05（入力エラー・全件の行番号と理由を提示）ではなくデータベースの一意制約による E-060-06（システム障害）となり、運用者への通知内容が要件と異なる点にある。金額・在庫・状態・セキュリティへの影響はなく、対象は運用者限定の保守機能であるため advisory（LOW）とする。是正は既存のパラメタライズに重複ケースを1件ずつ加えるだけで足り、実装の変更は不要である。

**evidence**

レビュアの変異検査（app のコピー、776件全件実行）: seed_loader.py 313（products: 商品コードが重複しています。）→ SURVIVED、386（skus: SKUが重複しています。）→ SURVIVED、441（coupons: クーポンコードが重複しています。）→ SURVIVED、225（categories: 分類コードが重複しています。）→ SURVIVED、160（users: メールアドレスが重複しています。）→ DETECTED（test_seed_loader.py::test_violations_never_contain_the_offending_value）。既存テストの内訳: test_duplicate_keys_inside_the_file_report_the_later_row は validate_suppliers のみを対象とし、test_without_reset_a_duplicate_business_key_is_a_violation は定義ファイル全体を2回投入するため、他の業務キーの違反で失敗が成立し、個々の判定の欠落を識別できない。分岐カバレッジは seed_loader 152/152 であり、分岐が実行されていても結果が検証されていないことを示す例でもある。

**resolution_evidence**

test_duplicate_keys_inside_the_file_report_the_later_row が6種類の業務キー（利用者＝メールアドレス、仕入先コード、分類コード、商品コード、SKU、クーポンコード）のパラメタライズに拡張され、各パラメタは補助関数 validate_rows がデータ種別ごとの検証関数（validate_users / validate_suppliers / validate_categories / validate_products / validate_skus / validate_coupons）へ振り分けるため、それぞれが自分の業務キーだけを対象にしていることを確認した。期待値は E-060-05 の記載どおりで、(1) 2回目の行だけが違反となること（assert [row for duplicates] == [2]）、(2) それ以外の違反が起きないこと（assert [row for violations] == [2]）を同時に求めている。『最初に現れた行は違反としない』は test_the_first_occurrence_of_a_business_key_is_never_a_violation が3行重複の場合に2行目・3行目のみを違反とすることで固定している。利用者のパラメタは 'dup.user@…' と 'DUP.user@…' を用い、正規化後の一致で重複となること（6.26.3 手順4）も含んでいる。レビュア自身の変異検査（app のコピー、783件全件実行）で、前回 SURVIVED だった4行を含む6行すべての検出を確認した: seed_loader.py 225（categories）→ [categories-category_code] が失敗、313（products）→ [products-product_code]、386（skus）→ [skus-sku]、441（coupons）→ [coupons-coupon_code]、160（users）→ [users-email] と test_violations_never_contain_the_offending_value の2件、184（suppliers）→ [suppliers-supplier_code] と test_the_first_occurrence_of_a_business_key_is_never_a_violation の2件。6/6 検出。分岐カバレッジは 152/152 のまま（97.23% も不変）であり、網羅率では検出できない欠落だったことが裏づけられた。

### QR-UT-003 — MISSING_BEHAVIOR_COVERAGE / MEDIUM / RESOLVED (cycle 1)

- **source_artifact**: app/tests/unit/（単体テスト一式）
- **affected_artifacts**: app/tests/unit/test_accounts.py::test_password_equal_to_the_email_is_rejected, app/tests/unit/test_carts.py（sku_id・数量の入力判定）, app/tests/unit/test_admin_orders.py（購入者メールアドレスの文字数）, app/tests/unit/test_api.py（注文詳細のクーポン情報）, reports/unit-test/unit-test-evidence.json（NFR-SC-16 の被覆主張）
- **requirement_reference**: NFR-SC-16（パスワード方針：英小文字に変換した値が正規化後のメールアドレスと一致しないこと。検証方法に『メールアドレスと同一・メールアドレスを英大文字に変換した文字列のパスワードで会員登録し、入力エラーとなることを確認する』と明記）, FR-001 手順2（入力エラー条件の列挙）, FR-021（在庫単位IDの条件）, FR-022（数量の条件）, FR-041（購入者のメールアドレスは0〜254文字）, FR-033 6.18.5 ⑩（クーポン情報）
- **related_adr**: None (C0: ADDR工程なし)
- **recommended_route**: UNIT_TEST

**description**

要件が明示している5つの規則について、違反しても単体テストが1件も失敗しない。いずれも実装は正しく動作することをレビュアが実機確認しているため、原因は実装ではなくテストの不足であり、差し戻し先は UNIT_TEST である。(1) 最も重いのは NFR-SC-16 の『パスワードがメールアドレスと同一であってはならない』規則で、この規則を検証する名前のテスト test_password_equal_to_the_email_is_rejected が、実際には別の規則で合格している。パラメタとして与える "buyer.new@example.test" と "BUYER.NEW@EXAMPLE.TEST" はいずれも数字を含まないため、『パスワードには数字を1文字以上含めてください。』で先に弾かれる。テストの判定は code==VALIDATION_ERROR と details に password が含まれることだけなので、メールアドレス一致の判定を実装から削除しても合格し続ける。証跡 unit-test-evidence.json は NFR-SC-16 の被覆根拠としてこのテストを挙げており、被覆主張が実態より強い。(2) FR-021 の在庫単位IDの整数条件（『在庫単位IDは整数で指定してください。』）を検証するテストがない。(3) FR-022 の数量の整数条件・1以上条件（change_quantity 経路）を検証するテストがない。(4) FR-041 の購入者メールアドレス254文字条件を検証するテストがない（会員登録側の254文字は検証済みだが別の規則）。(5) FR-033 6.18.5 ⑩ の注文のクーポン情報が、Web API の注文詳細では『クーポンなし（null）』の場合しか検証されていない。是正は該当規則のテスト追加（数字を含むメールアドレスでの一致ケースを含む）で足り、実装の変更は不要である。

**evidence**

【変異検査（レビュア環境、app のコピーに対して実施。リポジトリは未変更）】次の5つの変異はいずれも696件全件合格のまま生き残った。(a) accounts.py の `if password.lower() == normalized_email ...` 2行を削除 → 全件合格、(b) carts.add_item の sku_id 整数判定を削除 → 全件合格、(c) carts.change_quantity の『1以上』判定を削除 → 全件合格、(d) admin_orders の購入者メールアドレス254文字判定を削除 → 全件合格、(e) api/presenters.order_coupon_payload を常に None にする → 全件合格。【原因の特定】coverage.json の未到達分岐と一致する: accounts.py [63→64]、carts.py [140→141]/[206→207]/[208→209]、admin_orders.py [107→108]、api/presenters.py [195→197]。【実装は正しいことの確認（実機）】validate_password_value('buyer1.new@example.test', 'buyer1.new@example.test') は 『パスワードにメールアドレスと同じ値は使用できません。』を返す一方、テストが用いる 'buyer.new@example.test' と 'BUYER.NEW@EXAMPLE.TEST' はどちらも『パスワードには数字を1文字以上含めてください。』を返す（＝一致判定に到達しない）。add_item(sku_id='abc') は VALIDATION_ERROR『在庫単位IDは整数で指定してください。』、change_quantity(quantity='abc'/0) は『数量は整数で指定してください。』『数量は1以上で指定してください。』、search_orders(buyer_email=255文字) は『購入者のメールアドレスは254文字以下で入力してください。』を返す。

**resolution_evidence**

レビュア自身の変異検査（app のコピーに対して実施。リポジトリは未変更）で5件すべての是正を確認した。Q1 accounts.py 63（パスワード＝メールアドレス）→ test_accounts.py::test_password_equal_to_the_email_is_rejected[buyer1.new@example.test] が失敗、Q2 carts.py 140（sku_id 整数）→ test_carts.py::test_invalid_sku_identifier_is_an_input_error[abc] が失敗、Q3a carts.py 206（数量 整数）/ Q3b carts.py 208（数量 1以上）→ test_carts.py::test_invalid_quantity_of_a_change_is_an_input_error の該当パラメタが失敗、Q4 admin_orders.py 107（購入者メールアドレス254文字）→ test_admin_orders.py::test_buyer_email_condition_has_a_length_limit[255-False] が失敗、Q5 api/presenters.py 195（注文のクーポン情報）→ test_api.py::test_order_detail_payload_contains_the_applied_coupon が失敗。さらに Q1 の根本原因（与えるパスワードに数字がなく一致判定に到達していなかった）が解消したことを実機で確認した: validate_password_value('buyer1.new@example.test' および 'BUYER1.NEW@EXAMPLE.TEST', 正規化メールアドレス) はいずれも 『パスワードにメールアドレスと同じ値は使用できません。』を返し、テストはこの文言そのものを期待値としている。証跡 unit-test-evidence.json の NFR-SC-16 の項目も、従来の主張が実態より強かった理由を明記する形に訂正されていた。

### QR-UT-004 — UNIT_TEST_QUALITY_ISSUE / LOW / RESOLVED (cycle 1)

- **source_artifact**: reports/unit-test/unit-test-evidence.json（coverage.uncovered_branch_notes）
- **affected_artifacts**: reports/unit-test/unit-test-evidence.json, app/tests/unit/test_web.py（SCR-006-OP01 カートが空・SCR-008 5.8.2 の連続操作）, app/tests/unit/test_api_errors_and_settings.py::test_an_unknown_api_exception_without_a_response_is_a_system_error
- **requirement_reference**: SCR-006-OP01（カートが空：連続操作の2回目以降を含む）, SCR-008 5.8.2 / SCR-008-OP01（状態不正）, AC-UC-006-021, AC-UC-007-013, ERR-08
- **related_adr**: None (C0: ADDR工程なし)
- **recommended_route**: UNIT_TEST

**description**

未到達分岐を意図的に残した判断の記録に、不足と不正確がある。(a) 範囲の不足: coverage.json の未到達分岐は59件だが、uncovered_branch_notes が説明しているのは web/views.py（15）・api/exception_handler.py（1）・seed_loader.py（24）の40件のみで、carts.py 5・web/messages.py 4・api/presenters.py 2・api/views.py 1・core/logging.py 1・common.py 1・catalog.py 2・admin_orders.py 1・accounts.py 1・orders.py 1 の計19件は触れられていない。この19件の中に QR-UT-003 で指摘した要件規則が含まれている。(b) 不正確: 『同時実行でのみ到達』とされた4分岐のうち2分岐は、単一セッションの逐次操作で再現でき、しかも要件が表示まで定めている振る舞いである。SCR-006-OP01 は『カートが空（連続操作の2回目以降を含む）は SCR-005 へ遷移し「カートに商品がありません。」を表示する』、SCR-008 5.8.2 は注文受付以外の状態での支払を定めており、いずれも2回続けて同じ更新を送るだけで到達する。残る2分岐（表示から更新までの間にログイン状態が切れる場合）は同時実行・経時の要素があるため、整合テストに委ねる判断で妥当。(c) ERR-08 の変換を確認するテストの判定が緩い: status in (500, 503) かつ code in (VALIDATION_ERROR, INTERNAL_SERVER_ERROR) かつ『記録があるか、または status==500』という選言になっており、要件が定める1つの結果に固定されていない。(d) 軽微: CSRF の設定を確認するテストに PAGE_SIZE_DEFAULT の確認が混在している（検証対象の取り違えではないが凝集度の問題）。いずれも advisory。

**evidence**

【逐次再現（レビュア環境、app のコピーにプローブを置いて実行）】/checkout を続けて2回 POST すると、2回目は 302 で /cart へ遷移し messages に「カートに商品がありません。」が入る。/orders/1/payment を続けて2回 POST すると、2回目は 302 で /orders/1 へ遷移し 「この注文は支払できません（現在の状態：支払済）。」が入る。いずれも同時実行の仕掛けは不要。該当分岐は web/views.py [410→411]（CART_EMPTY）と [479→480]（ORDER_STATE_INVALID）。【妥当と判断した分岐】防御的な再送出9件（product_detail / cart_screen / cart_remove / cart_clear_coupon / checkout表示 / order_complete / payment_screen表示 / order_detail / admin_order_detail。呼び出すサービスは認証・認可・対象なしのみを送出し、いずれも _handle_common_error が処理する）、公開画面2件（product_list・register は認証・認可・対象なしが発生しない）、api/exception_handler の残1分岐（DRF が応答を組み立てられない場合でERR-08と同一結果）、seed_loader の24分岐（1行に複数種類の違反が同時成立する組合せ。違反種類ごとの判定と全件通知は個別に検証済み）。

**resolution_evidence**

(a) 範囲: coverage.json の未到達分岐は59→21件に減り、uncovered_branch_notes は21件すべてをファイル・行単位で分類している（web/views.py 15、api/exception_handler.py 1、api/presenters.py 1、core/logging.py 1、catalog.py 1、common.py 1、orders.py 1）。レビュアが coverage.json の missing_branches と突合し、記載漏れ・実態と異なる分類は検出されなかった。(b) 『同時実行でのみ到達』の2分岐について: 要件が定める利用者から見える振る舞いは、test_web.py::test_confirming_twice_from_the_screen_creates_one_order_and_returns_to_the_cart（2回目は /cart へ遷移し「カートに商品がありません。」。注文は1件、在庫の減少も1回だけ）と ::test_paying_twice_from_the_screen_is_refused_with_the_state_message（2回目は注文詳細へ戻り「この注文は支払できません（現在の状態：支払済）。」。承認の決済記録は1件）で固定されている。レビュアの変異検査でも、要件の結果を生む先行判定を無効化すると検出される一方（Q7 web/views.py 364 → test_checkout_screen_without_lines_returns_to_the_cart が失敗、Q8b web/views.py 456 → test_payment_screen_is_skipped_for_an_order_that_cannot_be_paid が失敗）、POST 側の二重の防御（Q6 web/views.py 410）だけを無効化しても失敗しないことを再現した。先行判定が常に先に成立するため当該分岐は同時実行時のみ到達する安全網であり、『実装内部の重複を検知するためのアサーション』を作らなかった判断は妥当と評価する（当該防御は、競合時に CART_EMPTY が未処理となり500になることを防ぐ正当な防御であって不要コードではない）。(c) ERR-08 の緩い判定は test_a_framework_error_keeps_the_fixed_body_and_its_status に置き換えられ、状態503の単一指定、本文のキー集合 {code, message, details, context} の固定、内部名の非開示、LOG-02 の記録が0件であることまで確認している。(d) PAGE_SIZE_DEFAULT の確認は test_common.py::test_the_page_sizes_of_each_list_are_the_required_ones へ移り、PAGE_SIZE_SKU=50 も併せて固定された。

### QR-UT-001 — INSUFFICIENT_TEST_ASSERTION / LOW / RESOLVED (cycle 1)

- **source_artifact**: app/tests/unit/test_screen_messages.py
- **affected_artifacts**: app/tests/unit/test_screen_messages.py, app/tests/unit/test_web.py, app/web/messages.py（検証対象の文言定数）, app/web/views.py（分岐56/96）, app/api/exception_handler.py（分岐8/18）
- **requirement_reference**: SCR-901-V01/V02/V03, SCR-002-V11, SCR-005-V22/V23, SCR-006-V06, SCR-007-V01/V05, SCR-103-V12, SCR-103-OP01（配送伝票番号の入力エラー）, SCR-001-V04（件数行）, UI-05（カート（n点））, ERR-03/ERR-04/ERR-06/ERR-08（API 例外ハンドラ経路）
- **related_adr**: None (C0: ADDR工程なし)
- **recommended_route**: UNIT_TEST

**description**

【再検証 cycle 1 の結果】主因（画面文言を本番定数との同一性で検証していたため文言の後退を検出できない）は解消した。新設 app/tests/unit/test_screen_texts.py（18テスト）と test_screen_messages.py / test_web.py の書き換えにより、指摘した8件の定数比較はすべて要件文字列との比較へ置き換わり、指摘した14件の未固定文言のうち12件が逐語で固定された。残存は次のとおりで、いずれも LOW（advisory）。(a) 指摘項目のうち2件が未固定: SCR-001-V04 ほかの件数行「全n件（a〜b件目を表示）」と、SCR-103-OP01 の配送伝票番号の入力エラー文「配送伝票番号は英数字とハイフンの30文字以内で入力してください。」（後者はサービス層の入力判定としては検証されているが、画面に出る文言としては固定されていない）。(b) 画面要件が literal で定める文言のうち、UI-30 の0件時メッセージ5種（SCR-001・SCR-009・SCR-101・SCR-102・SCR-103 決済記録）、UI-16 のログイン切れメッセージ、SCR-003-V01/V02、SCR-004-V03、SCR-005-V12/V13/V15/V16、UI-25 の税込・税抜の併記形式、SCR-005-OP02／SCR-006-OP01 の確定前確認文（確認文は属性としての安全性のみ検証）が、単体テストでは逐語固定されていない。(c) 分岐カバレッジの偏りは実質変化なし: web/views.py 58/96（前回56/96）、api/exception_handler.py 8/18（変化なし）、config/settings.py 2/6。API 例外ハンドラの Http404／権限なし／未認証／500 変換は依然として単体では未到達である。業務ルール・金額・状態・在庫・セキュリティの検証には影響しないため、引き続き advisory とする。

**evidence**

【逐語突合（要件→テストの向きで実施）】docs/requirements/ui_report_requirements.md から「…」literal 165件を機械抽出し、test_screen_texts.py の各期待値を要件の該当行と1文字単位で突合した。SCR-901-V01（L1265）／V02（L1266）／V03（L1267）、SCR-002-V11（L352）、SCR-005-V22（L578）／V23（L579）／V24（L580）、SCR-006-V06（L657）、SCR-007-V01（L729）／V05（L733）、SCR-010-V14（L950）、SCR-103-V12（L1197）、SCR-003-OP01（L436）、SCR-004-OP01（L503）、UI-20（L86）、SCR-005-OP03（L595）、SCR-008-OP01（L812）、5.1.2（L251）/5.9.2（L860）はいずれも完全一致。雛形を含む3件も要件の形どおりに具体化されている（UI-05 L66「カート（n点）」→「カート（3点）」、SCR-002-OP01 L365「カートに追加しました（規格名、n個）。」→「カートに追加しました（24cm、2個）。」、同 L365「同じ規格は1注文につき10個までです（現在のカート内数量：n個）。」→ 現在数量8で具体化）。SCR-005-V09（L565）は「n点」形式に対し「5点」を確認している。テストが実装側の文言を転記しただけではないことは、要件文書を基準に突合したこと、および下記の変異検査で確認した。【変異検査（レビュア環境、app のコピーに対して実施。リポジトリは変更していない）】(1) product_detail.html の SCR-002-V11 文言を短縮 → test_product_detail_shows_the_out_of_stock_notice が失敗、(2) base.html のカート点数を「カート(3点)」（半角括弧）へ変更 → test_header_shows_the_cart_item_count_in_the_required_form が失敗、(3) web/messages.py の否認文言から一文を削除 → test_screen_texts / test_screen_messages の2件が失敗。いずれも検出され、巻き添え失敗はなかった。【残存の確認】テスト全17ファイルへの逐語検索で不検出: 「件目を表示」「配送伝票番号は英数字とハイフンの30文字以内で入力してください。」「該当する商品はありません。」「注文履歴はありません。」「該当する在庫単位はありません。」「該当する注文はありません。」「決済記録はありません。」「ログインが必要です。…」「会員登録後、ログイン画面からログインしてください。」「会員でない方は会員登録してください。」「1,000円引き」「10%引き」「小計n円以上で利用可」「適用条件を満たしていません」「小計（税抜）」「（税抜）」。coverage.json 実測: web/views.py 58/96、api/exception_handler.py 8/18、config/settings.py 2/6。

**resolution_evidence**

test_screen_texts.py が18→26テスト（パラメタライズ込み27ケース）に拡張され、前回の残存項目がすべて逐語固定された。要件文書を基準に1文字単位で突合した結果（括弧内は ui_report_requirements.md の行）: 件数行「全n件（a〜b件目を表示）」SCR-001-V04 L260 / SCR-009-V01 L866 / SCR-101-V01 L1017 / SCR-102-V01 L1102 → 21件中の1ページ目「全21件（1〜20件目を表示）」と最終ページ「全21件（21〜21件目を表示）」で具体化、UI-30 L100 の0件時5種（「該当する商品はありません。」「注文履歴はありません。」「該当する在庫単位はありません。」「該当する注文はありません。」「決済記録はありません。」）完全一致、UI-16 L82 のログイン切れ文 完全一致、SCR-003-V01 L420 / V02 L421（全文）完全一致、SCR-004-V03 L490 完全一致、SCR-005-V12 L568（「1,000円引き」「10%引き」は要件の例示値そのもの）、V13 L569（「小計3,000円以上で利用可」「条件なし」）、V15 L571（「適用中」「小計が最低購入金額に達していません」「このままでは注文を確定できません。クーポンを解除するか、条件を満たしてください。」）、V16 L572「小計（税抜）」、UI-25 L95 の例「1,100円（税込）／1,000円（税抜）」（価格1,000円で具体化）、SCR-005-OP02 L594 と SCR-006-OP01 L674 の確定前確認文（金額5,500円は要件の計算規則から導出）、SCR-103-OP01 L1209 の配送伝票番号の入力エラー文。いずれも要件文書に存在する文字列であり、実装由来の文言を転記したものは検出されなかった。変異検査でも有効性を確認した（件数行「件目を表示」→「件目表示」で test_list_screens_show_the_result_count_in_the_required_form が失敗、SCR-101 の0件時文言の助詞変更で test_zero_result_messages_use_the_required_wording が失敗）。分岐カバレッジの偏りも解消した: api/exception_handler.py 8/18→17/18、config/settings.py 2/6→6/6、web/views.py 58/96→81/96、全体 87.34%→92.22%（699/758、coverage.json の生カウントで確認）。

### QR-UT-002 — UNIT_TEST_QUALITY_ISSUE / LOW / RESOLVED (cycle 1)

- **source_artifact**: app/tests/unit/test_payment_gateway.py
- **affected_artifacts**: app/tests/unit/test_payment_gateway.py::test_payment_logs_never_contain_forbidden_fields
- **requirement_reference**: NFR-SC-06（ログ出力禁止項目）, NFR-OM-06（コマンド1回で実行できること）
- **related_adr**: None (C0: ADDR工程なし)
- **recommended_route**: UNIT_TEST

**description**

ログレコードの属性を『許可リスト以外の追加属性が無いこと』で検証しているが、比較の基準を logging.LogRecord の新規インスタンスの属性集合から作っているため、実行環境のログ処理系が付加する属性に結果が左右される。pinned 環境（pytest 8.4.2、証跡の実行）では成立するが、レビュア環境の pytest 9.1.1 では ハンドラが整形時に付与する message 属性が余剰と判定され、この1件だけが失敗した（他616件は成功）。要件違反を見逃す向きの弱さではなく、環境依存で過検出する向きの脆さであるため Severity は LOW（advisory）。是正は、比較基準をレコードの固定属性名の定数集合にする、または許可リストに整形由来の属性を含める等で足りる。

**evidence**

レビュア環境での独立実行（Python 3.12 / pytest 9.1.1 / sqlite）: 617件中 test_payment_gateway.py::test_payment_logs_never_contain_forbidden_fields のみ失敗し 『Extra items in the left set: message』。当該テストを除外した再実行は2回とも全件成功・exit 0。証跡（pytest 8.4.2、PostgreSQL コンテナ）では 617/617 PASS で、junit.xml にも失敗・スキップは記録されていない。

**resolution_evidence**

test_payment_gateway.py::test_payment_logs_never_contain_forbidden_fields は、LogRecord の属性差分ではなく、本番の整形器 core.logging.JsonLinesFormatter で実際に出力される1行を生成し、(a) 改行を含まないこと（NFR-OM-01 1行1イベント）、(b) JSON のキー集合が LOG-06 の許可項目に収まること、(c) 禁止値が1行のどこにも現れないこと、を判定する形に書き換えられている。レビュア環境（Python 3.12 / pytest 9.1.1 / sqlite）で全654件を2回実行し、2回とも全件成功・exit 0。前回この1件だけが失敗した pytest バージョン依存は解消した。【弱体化していないことの確認】旧版が持っていた『本番コードが LogRecord へ禁止項目を付与しないこと』という観点は、test_logging.py::test_forbidden_fields_are_not_written_even_when_supplied が肩代わりしている。同テストは email・password・recipient_name・address1・phone_number・token を extra として与え、整形後の出力にいずれの値も現れないことを確認しており、整形器の許可リストによる遮断そのものを検証している。したがって制御の厳しさは失われていない。

### QR-IMP-004 — IMPLEMENTATION_QUALITY_ISSUE / LOW / RESOLVED

- **source_artifact**: app/core/middleware.py
- **affected_artifacts**: app/core/middleware.py (RequestLogMiddleware._log_end, UNRESOLVED_OPERATION)
- **requirement_reference**: non_functional_requirements 6.3 LOG-01（処理名と結果（業務エラー時はエラーの種類））, NFR-OM-11
- **related_adr**: None (C0: ADDR工程なし)
- **recommended_route**: IMPLEMENTATION

**description**

［修復サイクル1で解決・検証済み：FIXED］LOG-01 終了レコードの結果判定が HTTP ステータス依存であったため、画面層が PRG で返す入力・業務・認証エラーが result=success と記録されていた問題は解消。判定が「status>=400 または error_code_var に値がある」に変更され、重要度も同じ述語に従う（失敗かつ 5xx 未満は WARNING、それ以外は INFO）。あわせて SEC-OBS-007 の是正として、URL を解決できなかった要求でも LOG-01 の終了レコードが出力されるようになり（6.3 の「対象なしエラーの応答時」）、処理名には経路名を創作せず定数 (unresolved) を用い、要求先・検索条件は入れない（NFR-SC-06）。

**evidence**

［双方向の実測：21ケース］失敗側 — 画面GET入力エラー(200)=error/WARNING/VALIDATION_ERROR、画面POST入力エラー(302)=error/WARNING/VALIDATION_ERROR、画面POST業務エラー(302)=error/WARNING/QUANTITY_LIMIT_EXCEEDED、支払否認=error/WARNING/PAYMENT_DECLINED、未認証(302)=error/WARNING/AUTHENTICATION_REQUIRED、権限なし(403)、対象なし(404)、API 400/409 も error/WARNING。成功側 — 画面GET200・画面POST302（カート追加／クーポン適用／注文確定／支払承認）・API200 の計8件がすべて result=success・level=INFO で、error_code の混入は0件（誤検知なし）。5xx — LOG-01 は result=error・INFO、同一要求の LOG-02 が ERROR で出力され、MON-04（エラーログ LOG-02 を1件以上検知）に影響しない。［未解決URL］GET /no/such/path?buyer_email=…&keyword=秘密 → LOG-01 end {operation:'(unresolved)', result:'error', status:404, level:'WARNING', request_id 付与, user_id, duration_ms}。start イベントは0件（処理が開始されていないため）。当該レコードに buyer_email・検索条件値・パス文字列はいずれも含まれない（LOG-03 側は要求先として path のみを保持し、クエリ文字列は除外）。解決可能な経路では実際の経路名が記録される（例 web:order-detail / status=404 / error_code=NOT_FOUND）。

### QR-IMP-003 — MISSING_BEHAVIOR_COVERAGE / MEDIUM / RESOLVED

- **source_artifact**: app/web/views.py
- **affected_artifacts**: app/web/views.py, app/web/messages.py, app/web/templates/web/_condition_errors.html, app/web/templates/web/product_list.html, app/web/templates/web/order_history.html, app/web/templates/web/admin_sku_list.html, app/web/templates/web/admin_order_list.html
- **requirement_reference**: ui_report_requirements 5.1.2 (SCR-001), 5.9.2 (SCR-009), 5.11.2 (SCR-101), 5.12.2 (SCR-102), SCR-001-OP02, SCR-001-OP04, SCR-101-OP01, SCR-001-V11, SCR-009-V08, SCR-101-V12, SCR-102-V10, UI-30, UI-13
- **related_adr**: None (C0: ADDR工程なし。設計文書は要求しない)
- **recommended_route**: IMPLEMENTATION

**description**

［修復サイクル1で解決・検証済み：FIXED］一覧4画面の検索条件エラー時に規定文が表示されず、0件時専用文言が同時表示されていた問題は解消。規定文の表示、一覧非表示、0件文言の抑止、入力値保持、画面固有例外（キーワード超過＝SCR-001-OP01、SCR-102-OP01 の3文言）の扱いまで要件どおりに実装されたことを独立検証した。

**evidence**

実測（規定文, 0件文, 一覧テーブル）: SCR-001 page=0 (True, False, False) / category_id不正 (True, False, False) / sort不正 (True, False, False)、SCR-009 page=abc (True, False, False)、SCR-101 page=0 (True, False, False) かつ入力値保持 True、SCR-101 不正仕入先 (True, False)、SCR-102 page=-1 (True, False, False)。UI-30 の維持: 真の0件と総ページ数超過では各画面の0件文言のみ（規定文なし）— SCR-001/009/101/102 いずれも確認。SCR-001-OP01『キーワードは50文字以内で入力してください。』は規定文を伴わず単独表示（5.1.2 の除外どおり）。SCR-102-OP01 の3文言も規定文なしで表示。

### QR-IMP-001 — IMPLEMENTATION_QUALITY_ISSUE / MEDIUM / RESOLVED

- **source_artifact**: app/core/services/common.py
- **affected_artifacts**: app/core/services/common.py (ASCII_DIGITS, is_ascii_digits, in_numeric_range, MAX_NUMERIC_DIGITS, parse_int, parse_page), app/core/services/orders.py (_POSTAL_CODE), app/core/services/admin_orders.py (_ORDER_NUMBER, _ISO_DATE), app/core/services/seed_loader.py (parse_int_value), app/core/management/commands/load_initial_data.py, app/web/templatetags/format_ja.py (yen)
- **requirement_reference**: CMN-13, CMN-14, CMN-15, CMN-18, CMN-24, CMN-35, ERR-01, ERR-08, FR-011, FR-021, FR-022, FR-030, FR-040, FR-041, FR-060(E-060-03/04), D-12-02, UI-32, NFR-SC-04
- **related_adr**: None (C0: ADDR工程なし)
- **recommended_route**: IMPLEMENTATION

**description**

［修復サイクル1で解決・再検証済み：FIXED］数値入力の Unicode 数字依存に加え、再レビューで申し送った巨大数値（CPython の int⇔str 4300桁制限）による ERR-08 化も、common.MAX_NUMERIC_DIGITS=19 と in_numeric_range() により全呼び出し経路で解消された。文字列経路は is_ascii_digits() が有効桁数で、int 経路は in_numeric_range() が絶対値で判定し、seed_loader・load_initial_data（json.loads の ValueError 捕捉）・yen フィルタにも同じ考え方が適用されている。

**evidence**

本回の実行でも API/画面の不正数値入力は 400 VALIDATION_ERROR または 404、FR-060 は定義ファイル違反／E-060-03 と監査ログ、500 は0件。

### QR-IMP-002 — MISSING_BEHAVIOR_COVERAGE / MEDIUM / RESOLVED

- **source_artifact**: app/web/templates/web/
- **affected_artifacts**: app/web/templates/web/product_detail.html (SCR-002), app/web/templates/web/cart.html (SCR-005), app/web/templates/web/checkout.html (SCR-006), app/web/views.py, app/web/messages.py
- **requirement_reference**: SCR-002-V03/V11/IN01/IN02/OP01/NT02, SCR-005-V04/V08/V12/V13/V15/V16/V22/V23/OP01/OP03, SCR-006-V01〜V06/IN01/OP01, UI-12, UI-17, UC-006 Main Flow Step 2
- **related_adr**: None (C0: ADDR工程なし)
- **recommended_route**: IMPLEMENTATION

**description**

［修復サイクル1で解決・再検証済み：FIXED］SCR-002/005/006 の表示項目・操作条件・案内文を実装し、UC-006 Main Flow Step 2 も充足。ラウンド2・3の変更後も回帰していないことを再確認した。

**evidence**

本回の再検証でも SCR-005 の V04/V08/V12/V13/V15/V16/V22/V23、SCR-006 の V01〜V06/IN01/OP01、SCR-002 の V11/IN01/IN02/OP01・UI-17 の来訪者フローを再検出（文言は要件と逐語一致）。

### QR-REQ-001 — REQUIREMENT_QUALITY_ISSUE / LOW / OPEN (advisory)

- **source_artifact**: .github/project-context/project-ai-steering.md
- **affected_artifacts**: .github/project-context/project-ai-steering.md, docs/requirements/non_functional_requirements.md, docs/specifications/api-contract.md
- **requirement_reference**: FR-001〜FR-045, FR-060, ERR-01〜ERR-08, NFR-EN-11
- **related_adr**: None (C0: ADDR工程なし)
- **recommended_route**: REQUIREMENTS

**description**

継続中の LOW 指摘（未解決）。steering が正本として参照する提供済み docs/specifications/api-contract.md が存在せず、NFR-OM-07 も non_functional_requirements.md に存在しない。ラウンド2・3でも API のエンドポイント・エラーコード体系は変更されておらず、実装決定版 api-contract.md との乖離は生じていない。Blocking ではない。

**evidence**

api-contract.md の status は『実装決定（提供された仕様書ではない）』。core/errors.py・api/urls.py はラウンド2・3で未変更（最終更新 14:15／14:14）。non_functional_requirements.md に NFR-OM-07 の記載なし。

### QR-REQ-002 — REQUIREMENT_QUALITY_ISSUE / LOW / OPEN (advisory)

- **source_artifact**: docs/requirements/requirements_quality_checklist.md
- **affected_artifacts**: docs/requirements/requirements_quality_checklist.md
- **requirement_reference**: QC-001〜QC-024
- **related_adr**: None (C0: ADDR工程なし)
- **recommended_route**: REQUIREMENTS

**description**

継続中の LOW 指摘（未解決）。要件品質チェックリストの Reviewer/Result が BLOCKED（人手レビュー未了）のまま。Blocking ではない。

**evidence**

docs/requirements/requirements_quality_checklist.md: Reviewer: 未実施 / Result: BLOCKED。最終更新 2026-11-13 10:09:54（変更なし）。

## 4. Verification Commands

| 実施した検証 | 結果 |
| --- | --- |
| 証跡の相互突合（junit/evidence/plan/validation/trace-execution のハッシュと件数、recorder アーカイブとの同一性） | 全一致。junit D1F236412BF9…・evidence 7B26B217D16C…（アーカイブ実体と同一）、78 testcase ↔ 78 traceability が1:1 |
| 結合試験の独立再実行（専用DB: DB_NAME=qr_review → test_qr_review） | 78件すべて成功 |
| 変異検査5件（django.db.backends=DEBUG / django.server=INFO / minicommerce=ERROR / LogCapture を minicommerce 限定へ / SESSION_COOKIE_AGE 60分） | 5/5 検出（I13 は ITC-GAP-004 と ITC-LOG-001/002/004/005 が失敗） |
| COV-LOG-06 の要件由来性と INITIAL 見落としの実在確認 | NFR-SC-06『全てのログ』＋NFR-OM-11 から導出可能。INITIAL 集合は未改変で、追加は被覆率を下げる方向にのみ作用 |
| initial_case_amendments の独立差分検証（凍結74件 × requirement_id と内容11フィールド） | 差分43件＝申告と一致、分類の不一致0件、内容フィールドの改変0件、移設IDの notes 残存を確認 |
| python .github/skills/quality-review/scripts/validate_quality_review.py | exit 0（status PASS と整合） |

## 5. Observations（Issue ではない記録）

### QR-OBS-044 — EVIDENCE_INTEGRITY / VERIFIED

再生成された証跡を時刻の申告ではなく内容で検証した。junit（D1F236412BF9…、78/0/0/0）、evidence（7B26B217D16C…＝recorder のアーカイブ実体と一致）、plan（E4766107CD50…）、trace-execution が保持する junit ハッシュ、validation-result の件数、case-comparison と coverage-gap-report の80キー・missing 4・GAP 4件が相互に矛盾なく一致した。凍結済みの ai-initial-cases.json は内容・更新時刻とも変更されておらず（21:50:55、ハッシュ 380BCB6C4A34…）、INITIAL 集合を後から書き換えて被覆率を取り繕った形跡はない。

### QR-OBS-045 — EFFECTIVENESS_CHECK / VERIFIED

ITC-GAP-004 の有効性をレビュア自身の変異検査で確認した（専用データベース、/srv/app とテストのコピーに対して実施）。I8a: django.db.backends の水準を WARNING→DEBUG → ITC-GAP-004 が失敗。I8b: django.server の水準を CRITICAL→INFO → ITC-GAP-004 が失敗。I13: minicommerce の水準を INFO→ERROR（＝ログを止めて privacy を満たす抜け道）→ ITC-GAP-004 に加え ITC-LOG-001/002/004/005 が失敗。NFR-OM-11 側の釣り合いが効いている。T1（テスト側の変異）: LogCapture を minicommerce ツリーのみへ戻す → ITC-GAP-004 が失敗。すなわち『観測範囲が狭い』という SEC-ITG-001 の欠陥そのものを検知できる。カナリアの判定（propagate=False の django.request と伝播する third.party.library の2本で出力回数がちょうど2）は実在の対照である。I14: SESSION_COOKIE_AGE を30分→60分 → ITC-AUTH-004 が失敗（SEC-ITG-002 の固定が生きている）。5/5 検出。なお『Django は試験プロセスで settings.DEBUG を False に固定するため実行時の値だけでは設定の誤りを検知できない』という申告は正しく、置き換え後の判定（環境変数 DJANGO_DEBUG の入力値と、django.db.backends / django.server の isEnabledFor）はいずれも設定に依存して失敗し得る＝生きている判定である。assert settings.DEBUG is False のみは試験環境では常に成立する（不活性）が、コメントでその旨を明記したうえで生きた判定と併置されており、誤解を招く主張にはなっていない。

### QR-OBS-046 — COVERAGE_ACCOUNTING / ACCEPTED

INITIAL 被覆率が 96.2%（76/79）から 95.0%（76/80）へ下がった扱いは、誠実な会計として妥当と判断する。(1) 新キー COV-LOG-06『error-handling::NFR-SC-06::log-output-paths::not-enabled』は要件由来である。NFR-SC-06 は『全てのログ』で禁止項目0件を求めており、出力され得る経路（SQL文・開発サーバーの要求行）が有効であればその時点で要件を満たさない。釣り合いとして NFR-OM-11（LOG-01〜07 を出力し続けること）を併記している点も要件の構造に沿っている。(2) 後付けの正当化ではない。新キーの追加は INITIAL 被覆率を下げる方向にしか働かず、凍結済み INITIAL 集合は改変されておらず、GAP-004 は ai_initial=false として記録されている。(3) 実際に INITIAL の見落としである。INITIAL の ITC-LOG-002 は『出力された内容』を minicommerce ツリーに限って確認しており、出力経路そのものは誰も確認していなかった（Security が django.db.backends の DEBUG 出力でメールアドレス4回・氏名2回・パスワードハッシュを、django.server の INFO 出力で buyer_email を再現した）。被覆率を維持したまま GAP で埋める、あるいはキーを作らず黙って修正する選択に比べ、INITIAL の品質信号を正しく劣化させた本扱いの方が実験の観測値として正確である。

### QR-OBS-047 — TRACE_ALIGNMENT_REVIEW / VERIFIED

initial_case_amendments の分類をレビュアが独立に再計算した。凍結済み ai-initial-cases.json と integration-test-plan.json の全74件を requirement_id と内容フィールド（title/precondition/input/steps/expected_result/criterion/test_category/execution_type/coverage_keys/origin/generation_stage）で差分比較した結果、差分のあるケースは43件で申告の amended_case_count と一致し、分類の不一致は0件だった。内訳は、C01 由来の notes への移設が41件（移設された CMN/ERR/MSG/BR/AC の各IDが実際に notes に残存していることも確認）、requirement_id が空になるのを避けるための補填が2件（ITC-ERR-001: FR-021/030/033/041、ITC-ERR-003: FR-030/031）、正確性のための追記が3件（ITC-E2E-005: NFR-OM-04、ITC-API-008: NFR-PF-08、ITC-PAY-001: NFR-EN-05）。内容フィールドの変更は0件で、期待結果や手順が後から書き換えられた形跡はない。追記3件の妥当性: NFR-PF-08 は一覧の応答件数（20/20/50件）と応答形式を ITC-API-008 が実際に確認しており妥当。NFR-SC-03 の ITC-AUTH-008 への注記も、画面側の利用者区分判定とデータ不変を確認しているため妥当。NFR-EN-05 と NFR-OM-04 は要件の一部分（決済経路で外部へ接続しないこと／一括投入が1回の実行で完結すること）の確認であり、要件全体（起動時の外部通信・CDN非依存、削除指定時の初期状態復帰）を主張するものではない。対象外宣言でもこれらを『検証済み』とは書いていないため、過大主張には当たらないと判断する。

### QR-OBS-039 — EFFECTIVENESS_CHECK / VERIFIED

結合試験の有効性をレビュア自身の変異検査で確認した（コンテナ内に /srv/app のコピーを作り、隔離した試験データベースで全77件を実行。リポジトリと本番コードは変更していない）。8件すべて検出。M1 確定時単価をロック取得後の行からカート読み込み時の行に変更（単体工程で検出できなかった H31）→ ITC-CONC-013 のみが失敗、M2 送料の境界を >= から > に変更 → ITC-API-009 と ITC-GAP-002、M3 確定時の在庫引当を無効化 → ITC-E2E-001/002/003/004・ITC-DB-002・ITC-CONC-001/002/003 ほか、M4 キャンセル時の在庫戻しを無効化 → ITC-E2E-003/004・ITC-DB-002・ITC-STATE-004・ITC-CONC-007/008/010、M5 アクセスログの要求先を検索条件つきに変更 → ITC-LOG-002/004、M6 画面のログイン状態の HttpOnly を解除 → ITC-AUTH-005、M7 ログイン失敗の監査記録を削除 → ITC-API-005・ITC-AUTH-009・ITC-LOG-003、M8 購入者の利用者区分判定を無効化 → ITC-API-003・ITC-AUTH-008・ITC-ERR-003・ITC-PAY-006。『77件すべて成功・本番欠陥0件』という結果は、ケースが緩いためではなく実装が要件を満たしているためと判断してよい。

### QR-OBS-040 — COVERAGE_DERIVATION / VERIFIED

Required Coverage（79キー）の循環性に対する独立検証。レビュアが要件文書から ID を機械抽出し、キー集合が参照する134 ID との差分を取り、差分側を1件ずつ要件本文で判定した。結合レベルで必要にもかかわらずキー化されていない観点は検出されなかった。差分の内訳は、(a) 要件自身が別の検証手段を指定しているもの（NFR-SC-02/20/23/26/29＝構成・設定レビューや静的解析・セキュリティ試験、NFR-PF-01〜06/09〜17＝性能試験、NFR-AV/NFR-MG/NFR-OM の運用項目、VUL-01〜13＝セキュリティ試験）、(b) 要件が『該当なし』と明記しているもの（NFR-SC-13/17/27/28、CMN-28/33）、(c) 振る舞いはキー化されているが ID が併記されていないもの（BR-11＝在庫超過販売の禁止→COV-CON-01/02/14、BR-12＝状態の進行順→COV-ST-01〜05、BR-18＝確定時の再判定→COV-E2E-06/COV-DB-03、CMN-39＝登録順→COV-DB-01、LOG-01〜LOG-06＝COV-LOG-01/02/04/05 が NFR-OM-11/18 経由で参照）、(d) 画面表示・単体レベルの項目（CMN-32 総額表示、MSG-06/07、NFR-LG-09）である。FR-060 の『削除してから投入』で監査ログ以外が削除されること（6.26.6）はキーの条件文には現れないが、ITC-DB-006 の期待結果で実際に確認されている。

### QR-OBS-041 — SCOPE_DECLARATION_REVIEW / ACCEPTED

対象外宣言と scope_notes を要件の確認方法欄と突合した。いずれも安易な切り捨てではない。NFR-SC-02 は要件自身が『運用時に測定／構成・設定レビュー』とし、DIF-08 で ENV-01 は HTTP と定めているため結合試験で代替できない。NFR-SC-25 は構成・設定レビュー扱いで、ITC-DB-007 を補助的証跡と明記しており誠実。NFR-PF-01 は負荷条件（ピーク155利用者・3年分データ）が必要で性能試験の範囲。NFR-EN-01/03/09 は構成の指定であり、実行実績のみを記録する扱いで妥当。NFR-EN-02/04 を ITC-DB-007 で検証対象としている点は妥当で、実際に connection.vendor・server_version・server_encoding・current_database（test_ 接頭辞）・TIME_ZONE・UTC+9 を実測している。NFR-PF-07 は整合性側（在庫0未満禁止・成功5件/不足5件・10回反復）を ITC-CONC-002 と ITC-GAP-001 で確認し、応答時間側を性能試験に委ねる切り分けで、要件の目標値の構造とも一致している。

### QR-OBS-042 — TEST_ERROR_REVIEW / VERIFIED

申告された4件の TEST_ERROR の修正内容をコードで確認した。いずれも期待値を実装側へ寄せていない。(1) ITC-AUTH-002: 有効期限を秒単位（timezone.now().replace(microsecond=0)）で設定する形に修正。CMN-29（秒単位で判定）に合わせた試験データの修正であり、『有効期限ちょうど以降は認証エラー』という期待値と『24時間』の確認（expires_at - issued_at == 24h）は維持されている。(2) ITC-AUTH-005: ログイン前のセッションを SessionStore で明示的に作成する手順へ修正。固定化防止（値が変わる・旧値は未ログイン扱い）と HttpOnly の判定内容は不変。(3) ITC-ERR-001: 最後の判定を Order.objects.filter(buyer=buyer).count() == 0 に限定。前提データとして他の購入者の注文を作っているための計数誤りの修正で、期待値そのものは不変。(4) ITC-DB-003: カート追加後に在庫数量を1へ減らし、確定時点で不足する状態を作る手順へ修正。CMN-20（確定時点の在庫で判定）に沿った修正で、期待結果（OUT_OF_STOCK・注文0件・在庫不変・カートは利用中）は不変。

### QR-OBS-043 — MINOR_NOTE / NOTED

指摘には至らない軽微な点。(a) ITC-ERR-001 の業務エラー表示の判定が assert "10" in over.content.decode() と緩い（画面本文のどこかに '10' があれば成立する）。当該文言は単体工程で逐語固定されているため実質的な抜けはないが、結合側でも文言の一部を含めると強くなる。(b) ITC-AUTH-004 は無操作時間をセッション行の expire_date を書き換えて再現しており、『最後の要求を受け付けた時刻から計測し直す（スライドする）』ことそのものは確認していない。要件 NFR-SC-09 の確認方法は『29分後は継続・31分後はログイン画面』であり、それは満たしている。(c) reports/integration-test/ 配下に生成器（catalog.py / build.py / results.py）と __pycache__ が置かれている。証跡ディレクトリと生成器の分離は、工程の作業衛生として検討の余地がある（QR-IT-001 の是正に含めて差し支えない）。

### QR-OBS-034 — EFFECTIVENESS_CHECK / VERIFIED

空判定（vacuous assertion）の是正2件を、レビュア自身の変異検査で確認した（app のコピーに対して実施）。(1) core/models.py の User.__str__ を 'user:{pk}' からメールアドレスへ変更 → test_accounts.py::test_audit_log_never_stores_credentials_or_personal_data が失敗。監査ログの参照（外部キー）の文字列化という経路からの漏えいを検知できるようになっており、detail だけを見ていた旧版では検知できなかった種類の違反である。(2) seed_loader.py の氏名の違反理由に値を追記 → test_seed_loader.py::test_violations_never_contain_the_offending_value が失敗。いずれも『先に違反・記録の存在を確定し、そのうえで値の不在を判定する』形に改められており、空文字列・0件に対する判定にならない保証（assert text / assert stored.strip() / assert violation_lines / assert records[-1].violations）が明示されている。この順序は本レビューの観点からも妥当な型である。

### QR-OBS-035 — ANALYSIS_REVIEW / VERIFIED

『常に空の判定対象』の機械的洗い出し（85箇所中10箇所）について、レビュアが独自に AST 走査を行い、不在判定58箇所（assert X not in Y / assert not Y）を列挙して分類を照合した。真偽値・None を対象とする7箇所（hasattr 4件、re.search 2件、any(...) 1件）は、対象が反復可能な集合ではなく空集合になり得ない形であり、除外の判断は正しい（例 test_errors.py L118-120 は assert message で非空を確定したうえで固定の禁止語6件に対する判定を行っている）。表示メッセージの一覧に対する3箇所（test_web.py L243 / L251 / L256）は、空になり得る message_texts() に対する判定だが、同じ文字列について画面本文（content.decode()、空になり得ない）への判定が併置され、さらに search_failed・field_errors・項目別の理由文という積極的な確定が前置されているため、空判定にはならない。抽出した他の危険候補（test_seed_loader.py L536/537 の log.detail、L589 の violations）も、直前に『利用者=1 が含まれること』『violations[0] の data と row』という確定があり、空判定ではない。以上より、10箇所を計測器の偽陽性とした判断は妥当と評価する。

### QR-OBS-036 — TRACE_ANNOTATION / VERIFIED

test_api_errors_and_settings.py の trace 注記から NFR-SC-02 / NFR-SC-25 を外した変更は、2つのテストの判定内容を一切変えていないことを確認した。test_the_verification_environment_may_use_a_generated_key は DEBUG=true 時の起動・一時鍵の生成・鍵が毎回異なることを、test_cookies_are_marked_secure_when_the_site_is_served_over_https は SESSION_COOKIE_SECURE / CSRF_COOKIE_SECURE / SESSION_COOKIE_HTTPONLY / SESSION_COOKIE_AGE と検証環境（HTTP）での False を、いずれも従来どおり判定している。変更は注記と docstring の限定表現のみで、docstring には『通信そのものが HTTPS であること（NFR-SC-02）／本番で開発用設定を有効にしないこと（NFR-SC-25）は構成・設定レビューで確認する』旨が明記された。証跡で unit_testable=false としながら注記で tested と数えられていた不整合が解消されており、主張を実態に合わせる方向の修正として妥当である。NFR-SC-07 の注記は、設定モジュールの導出規則を実際に判定しているため保持されている。

### QR-OBS-037 — EVIDENCE_INTEGRITY / VERIFIED

delta の申告値を再計算した。junit.xml の SHA-256 は 4b74d02aafd4cc94509180425a4aa285ca901dbd1dc740065ecde85030d00e35（申告 4b74d02a… と一致）、tests=783 / failures=0 / errors=0 / skipped=0（testcase 要素も783）、branches 737/758 = 97.23%（前回から不変）、statements 2666/2702 = 98.67%、未到達分岐21件も不変、unit-test の validation-result.json は PASS、execution_event_id は unit-exec-11。レビュア環境（pytest 9.1.1 / sqlite）での独立実行も783件全件成功。カバレッジが横ばいであることは、追加分が既に到達済みの分岐に対する結果の検証であることと整合する。

### QR-OBS-038 — MINOR_NOTE / NOTED

軽微な気づき（指摘には至らない）。test_a_failed_load_reports_the_violation_without_the_personal_data の assert "1" in violation_lines[0] は行番号の確認としては緩い（当該行のどこかに '1' があれば成立する）。同テストは違反行の存在・result=error・3経路での値の不在を確定しているため検証の実質は損なわれていないが、行番号を要件どおりに固定するなら『行=1』等の表記に合わせた判定が望ましい。本レビューはテストコードを変更しないため、記録にとどめる。

### QR-OBS-030 — EFFECTIVENESS_CHECK / VERIFIED

レビュアが独自に36件の変異を作成して全件実行した（app のコピーに対して実施。リポジトリは未変更）。30件が検出され、生存は6件。内訳は次のとおり。検出: Q1〜Q5（指摘した5規則）、Q7・Q8b（二重操作の結果を生む先行判定）、B1 メールアドレスの小文字正規化（CMN-01）、B2 氏名50文字、B3 キーワード50文字、B4 注文日の前後関係、B5 配送伝票番号の文字種・桁、B6 キャンセル可能状態（BR-13/14）、B7 送料の境界（>= を > に変更）、B8 消費税の切り捨て（round 化）、B9 戻り先の内部パス限定（NFR-SC-04）、B10 LOG-01 の結果判定（QR-IMP-004 の回帰）、B11 決済応答待ち10秒（IF-01-PRF-05）、B12 注文番号の形式、H21 クーポンコードの英大文字化、H22 注文日のJST境界、H24 キャンセル時の在庫戻し、H25 公開中の商品のみ一覧、H26 管理者限定（CMN-03）、H27 数値の桁数上限、H30 アクセスログに検索条件を含めない（NFR-SC-06）、H32 確定時の在庫引当、H33 メールアドレスの空白禁止、H37 利用者の業務キー重複。生存: Q6（POST側の二重防御。QR-UT-004 参照）、H31（確定時単価をロック済み行から読む箇所を先読みした行からの読み出しに変更。単一スレッドでは同値であり同時実行時のみ差が出る等価変異）、H28・H34・H35・H36（QR-UT-005 の4件）。境界条件（送料の >= / >、切り捨て、10秒、254文字、50文字、1以上）のいずれも検出されており、期待値が要件の値に固定されていることを裏づける。

### QR-OBS-031 — SCOPE_NOTE / NOTED

変異 H31（orders.py の確定時単価を、ロック取得後の行ではなくカート読み込み時の行から取得するよう変更）は単体テストでは検出できない。単一スレッドでは両者が同値であり、差が出るのは『カート表示から注文確定までの間に他の要求が価格を変更した場合』に限られるためである。BR-19（価格は注文確定時点で確定）の同時実行下の保証は INTEGRATION_TEST 以降の対象であり、本観察は UNIT_TEST の欠陥ではない。整合テスト工程で、価格変更と注文確定が競合する場合の単価を確認する観点として引き継ぐことを推奨する。

### QR-OBS-032 — TEST_DESIGN_NOTE / NOTED

test_seed_validation.py（48テスト）は FR-060 6.26.3 の各条件と値域が一致していることを確認した（商品コード 英大文字・数字・ハイフン1〜20、商品名1〜100、商品説明0〜2000、SKU 1〜32、クーポン 定率1〜100・定額1〜9,999,999、最低購入金額0〜9,999,999、有効開始≦有効終了 など）。各データ種別に『条件を満たす行は違反としない』対照テストが併置されており、全件違反とする実装では通らない。一方で seed_loader の内部関数（validate_products / validate_skus / validate_coupons / validate_categories / validate_users / parse_bool_value / rows_of）を直接呼ぶ構成のため、検証の分割方法を変えるとテスト側の修正が必要になる。コマンド単位の振る舞い（1件でも違反があれば何も登録しない等）は test_seed_loader.py が担っており、全体としては要件の振る舞いを確認できている。

### QR-OBS-033 — EVIDENCE_INTEGRITY / VERIFIED

申告値をレビュア環境で再計算した。junit.xml の SHA-256 は d45b7134892c56ec9144d39ed581437d6c259f8e6ba6587839d4da1c6ed9d849 で申告（d45b7134…ed9d849）と一致。tests=776 / failures=0 / errors=0 / skipped=0（testcase 要素も776）。coverage.json: covered_branches=737 / num_branches=758 = 97.23%（申告と一致）、statements 2666/2702 = 98.67%。requirement_coverage は115件。NFR-SC-02 と NFR-SC-25 は unit_testable=false に改められ、『単体テストで確認できるのは設定モジュールの導出規則までで、稼働中の構成を保証するものではない』旨が明記されている。NFR-SC-07 も確認範囲を環境変数からの読み取りに限定している。いずれも実際のテスト内容と一致しており、過大な主張は検出されなかった。レビュア環境での独立実行は2回とも776件全件成功。

### QR-OBS-027 — EFFECTIVENESS_CHECK / VERIFIED

今回追加された画面文言テストの有効性を変異検査で確認した（app のコピーに対して実施）。件数行の「件目を表示」を「件目表示」に変えると test_list_screens_show_the_result_count_in_the_required_form が失敗し、SCR-101 の0件時文言を「該当する在庫単位がありません。」に変えると test_zero_result_messages_use_the_required_wording が失敗する。一方、QR-UT-003 で挙げた5つの要件規則を実装から削除しても全696件が合格したままであり、文言の固定は強いが入力判定の一部に空白があるという非対称が確認された。

### QR-OBS-028 — TEST_DESIGN_STRENGTH / NOTED

test_api_errors_and_settings.py の設定テストは、見かけ以上に強い。importlib で config/settings.py を別名モジュールとして読み込み直し、環境変数を与えた状態で評価するため、『既に読み込まれた設定値を読むだけ』ではなく設定モジュールの判定ロジック自体（秘密鍵の必須化、検証環境向けの一時鍵、ALLOWED_HOSTS の整形、HTTPS 時のクッキー属性、ハッシュ方式、ミドルウェア構成）を固定している。settings.py には読み込み時の副作用（logging の構成適用・環境変数の書き換え・django.setup 等）が無いことを確認しており、monkeypatch により環境変数も復元されるため、他のテストへの状態漏れは生じない。ERR-01〜ERR-08 の変換も状態コードと種類の両方を固定しており、内部詳細（IPアドレス・例外クラス名）を応答に含めないこと、LOG-02 に種類と発生箇所を記録することまで確認している（ERR-08 の1件のみ判定が緩い点は QR-UT-004 に記載）。

### QR-OBS-029 — EVIDENCE_INTEGRITY / VERIFIED

申告値を独立に再計算した。junit.xml: tests=696 / failures=0 / errors=0 / skipped=0（testcase 要素も696）。coverage.json: covered_branches=699 / num_branches=758 = 92.22%（申告と一致）、statements 2621/2702 = 97.00%。requirement_coverage は112件・183参照で、参照テストの不存在0件・PASS 以外0件。レビュア環境（Python 3.12 / pytest 9.1.1 / sqlite）での独立実行でも696件全件成功した。

### QR-OBS-023 — EFFECTIVENESS_CHECK / VERIFIED

新設・改訂テストの有効性を変異検査で確認した（app のコピーに対して実施し、リポジトリは一切変更していない）。6種の変異をすべて検出: (1) SCR-002-V11 の文言短縮 → test_product_detail_shows_the_out_of_stock_notice、(2) カート点数の括弧を半角化 → test_header_shows_the_cart_item_count_in_the_required_form、(3) 否認文言の一文削除 → test_payment_messages_use_the_required_wording / test_payment_messages_distinguish_decline_and_interface_error、(4) CsrfViewMiddleware の除去 → 来訪者・購入者・管理者のCSRF拒否テスト3件、(5) cart.html の {% csrf_token %} 削除 → test_every_updating_form_carries_a_token、(6) 商品名の出力に |safe を付与 → test_buyer_screens_escape_values_that_contain_a_script。巻き添えで落ちるテストはなく、検出漏れもなかった。

### QR-OBS-024 — SECURITY_TEST_QUALITY / NOTED

test_screen_security.py（19テスト）はテストとして妥当と判断する。(a) 期待結果は NFR-SC-05 の目標値と確認方法（氏名・商品名・配送先にスクリプトを含む値を登録して全画面で表示、他サイトからの更新要求が拒否される）をそのまま手順化しており、要件由来である。(b) 非トートロジー性: エスケープ判定は『攻撃値がタグ・イベントハンドラとして出ないこと』に加えて『&lt;script&gt; として表示されていること』を要求しているため、値を出力しなくなった実装では通らない。(c) 正常系対照が本物である: 画面が発行したトークン付きの更新が302で成立し、数量が実際に2→5へ変わることまで確認しており、『全更新を拒否する実装』では通らない。CSRF拒否側も在庫・注文状態・明細数量・注文件数の不変を併せて確認している。(d) 独立性・決定性: 各テストが自分でデータを作り、固定の攻撃値を用いるため順序依存や乱数依存はない。(e) 注記（指摘には至らない）: SameSite の値を "Lax" に、無操作30分を settings の値（SESSION_COOKIE_AGE / SESSION_SAVE_EVERY_REQUEST）に固定しているため、要件をより強く満たす設定（例 SameSite=Strict）へ変えるとテスト側の修正が必要になる。要件はいずれも実装手段を定めていないため、将来の改善を妨げない表現が望ましい。

### QR-OBS-025 — TEST_REACHABILITY / NOTED

test_payment_gateway.py の禁止値走査は、IF-01 の要求が注文番号・決済金額・通貨・模擬決済指示に限られる（NFR-SC-24）ため、当該ログの経路には個人情報がそもそも存在せず、構造上到達し得ない検査である。NFR-SC-06 の実効的な検証は test_logging.py（禁止項目を与えても出力されない・検索条件を含めない）と test_screen_security.py（API 応答の項目集合固定、決済要求の項目限定）が担っており、全体としては欠落していない。

### QR-OBS-026 — EVIDENCE_INTEGRITY / VERIFIED

今回分の証跡を独立に再計算した。junit.xml: tests=654 / failures=0 / errors=0 / skipped=0（testcase 要素も654）。coverage.json: covered_branches=662 / num_branches=758 = 87.34%（申告と一致、閾値80%）、statements 2555/2702 = 94.56%、functions 98.7%。unit-test の validation-result.json は PASS。requirement_coverage は108→112件へ増え、NFR-SC-05・NFR-SC-09・NFR-SC-19・NFR-SC-24 が新たに紐付いた。参照されている183件のテストはすべて実在し、結果はすべて PASS。レビュア環境（pytest 9.1.1 / sqlite）での独立実行は2回とも654件全件成功した。

### QR-OBS-019 — EVIDENCE_INTEGRITY / VERIFIED

reports/unit-test/junit.xml を独立に解析して tests=617 / failures=0 / errors=0 / skipped=0 と testcase 要素617件を確認し、coverage.json の生カウント（covered_branches=660 / num_branches=758＝87.07%、covered_lines=2553 / num_statements=2702＝94.49%）が coverage-summary.json と一致することを確認した。skip/xfail マーカーはテストコードに0件。

### QR-OBS-020 — TEST_DESIGN_STRENGTH / NOTED

秀逸と判断した設計: (a) IF-01 の応答不正を8形（取引参照番号の欠落・接頭辞違い・桁不足・記号混入・全角英数・否認理由欠落・未知の結果・処理日時欠落）で網羅し、10.0秒は受理／10.5秒・11.0秒は超過と境界を分離、自動再送なしを呼び出し回数で確認している。(b) ログの禁止項目検査を『許可リスト以外の属性が無いこと』で行い、新しい項目の混入も検出できる（ただし QR-UT-002 の脆さを伴う）。(c) 利用者作成の回帰テストが『メソッドが無いこと』だけでなく全4経路の要件性質（D-01・CMN-01・NFR-SC-15）を確認している。

### QR-OBS-021 — VERIFICATION_LIMIT / NOTED

『テスト側の誤り9件＋1件を修正した』という申告のうち、修正前後の差分は app/ が未コミットのため直接確認できない。代替として、現行の期待値が要件（AC・計算例・境界・エラー種別）と一致することを個別に突合し、実装の現在動作へ寄せた形跡（実装が算出した値の流用・定数の読み出し・境界の緩和）が無いことを確認した。

### QR-OBS-022 — FIXTURE_NOTE / ACCEPTED

conftest.Factory.order は注文行を直接作るため送料・消費税を自前で計算している（業務ルールの写し）。ただし金額を検証するテストはいずれも orders.place_order / carts.view_cart の実経路を通し、期待値は要件の数値を直書きしているため、フィクスチャの算術を期待値にしている箇所は無い（金額アサーション33件を全件確認）。

## 6. Reviewed Artifacts

- `app/tests/unit/conftest.py`
- `app/tests/unit/test_accounts.py`
- `app/tests/unit/test_admin_orders.py`
- `app/tests/unit/test_api.py`
- `app/tests/unit/test_authorization.py`
- `app/tests/unit/test_carts.py`
- `app/tests/unit/test_catalog.py`
- `app/tests/unit/test_common.py`
- `app/tests/unit/test_errors.py`
- `app/tests/unit/test_logging.py`
- `app/tests/unit/test_models.py`
- `app/tests/unit/test_orders.py`
- `app/tests/unit/test_payment_gateway.py`
- `app/tests/unit/test_pricing.py`
- `app/tests/unit/test_screen_messages.py`
- `app/tests/unit/test_seed_loader.py`
- `app/tests/unit/test_user_provisioning.py`
- `app/tests/unit/test_web.py`
- `reports/unit-test/junit.xml`
- `reports/unit-test/coverage.json`
- `reports/unit-test/coverage-summary.json`
- `reports/unit-test/unit-test-evidence.json`
- `reports/unit-test/validation-result.json`
- `reports/unit-test/trace-execution.json`
- `app/core/models.py（本工程の唯一の本番変更）`
- `app/pyproject.toml`
- `docs/requirements/functional_requirements.md`
- `docs/requirements/business_requirements.md`
- `docs/requirements/non_functional_requirements.md`
- `docs/requirements/external_interface_requirements.md`
- `docs/requirements/ui_report_requirements.md`
- `docs/requirements/use-cases/UC-001.md 〜 UC-013.md`

## 7. Summary Message

audit_scope=INTEGRATION_TEST / workflow_profile=NO_DESIGN_ADDR（C0）の再確認（revision 12）。status は PASS。QR-IT-001 はクローズする。時刻の申告ではなく内容とハッシュで突合した結果、junit（D1F236412BF9…、78/0/0/0、timestamp 23:17:59＋47.579秒）・evidence（7B26B217D16C…、recorder のアーカイブ実体と同一）・plan・trace-execution・validation-result が相互に矛盾なく単一実行を記述しており、78件の testcase と78件の traceability が1:1で対応し、入力はすべて JUnit に先行し、__pycache__ も残っていない。レビュアは専用の試験データベースで全78件を再実行し全件成功を確認した。ITC-GAP-004 は要件由来で、判定は生きている。変異5件（SQLログ有効化・開発サーバーログ有効化・アプリログ抑止・観測範囲を minicommerce 限定へ・無操作時間60分化）をすべて検出し、とくに『ログを止めて privacy を満たす』抜け道は NFR-OM-11 側の判定で塞がれている。カナリアによる観測範囲の対照も実在の対照であることを、テスト側の変異で確認した。INITIAL 被覆率を 96.2%→95.0% へ下げた記録は誠実な会計であり、新キーは要件（NFR-SC-06 の『全てのログ』）から導出できる。追加は被覆率を下げる方向にしか働かず、凍結済み INITIAL 集合も未改変である。注記整合3件と修正分類も、レビュアの独立差分で分類の不一致0件・内容フィールドの改変0件を確認した。NFR-EN-05 と NFR-OM-04 は要件の一部分の確認にとどまるが、全体の検証を主張してはいないため過大主張ではない。Applicable Criterion 5件すべて PASS、未解決 Blocking Issue 0件のため Quality Gate を PASS とする。

---

本レポートは Runtime Report であり、Requirements・要件制約の Source of Truth ではない。
Quality Review Agent は成果物（要件・本番コード・テストコード）を一切変更しておらず、reports/integration-test/ にも書き込んでいない。
再実行・変異検査は専用の試験データベース（test_qr_review ほか）とコンテナ内の複製に対してのみ実施し、作業ファイルはリポジトリ外（%TEMP%）に置いた。
