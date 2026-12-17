---
name: integration-test
description: >
  要件定義成果物、要件の明示的な制約、Production Codeを基に
  結合試験ケースを生成・実行するためのSkill。
  AI生成ケースと外部持込ケースを明確に区別し、
  Required Coverageとの差分からケースの抜け漏れを分析する。
  外部ケースは意味を変更せず取り込み、
  AIケース・外部ケースそれぞれの試験結果、
  不具合原因、不具合数、不具合箇所、Coverage差分を
  reports/integration-test配下へ出力する。
user-invocable: false
disable-model-invocation: false
---

## 比較実験の試験実施範囲（優先適用）

`docs/requirements/test-execution-scope-policy.json` で本モードを指定した場合、`docs/ai-sdlc/experiment-execution-scope.md` の契約を優先する。性能・耐久・負荷・運用系の実測は全要件のケース設計・トレースを残して実施対象外とし、結果はEXCLUDED（実行なし）で記録する。機能・静的品質／セキュリティ・トレーサビリティを維持する。NFR分類名による一括除外をしない。本文・例の全件実施／全スイート／full_suiteは「全実施対象」を意味し、対象外の長時間fixture・大規模データ準備を開始条件にしない。

プロジェクト用policyと生成scope JSONがない他実験では除外モードを有効にしない。今回の業務要件・Steering・個別NFR IDを共通Agentへ持ち込まない。Requirementsはプロジェクト用policyと要件からscopeを生成・検証し、Unit／Integrationは計画の各ケースにcategory・basis_requirement_id・reasonを追加する。実施対象だけを `.github/run_scoped_tests.py` の明示ノード／実検査コマンドで実行する。除外ケースを収集するpytest全体実行は禁止。修正前の初回round=1後と完了時の項目表JSONに全計画PASS率・実施対象PASS率・除外数を記録する。途中の除外変更・初回結果の上書きは禁止。

品質／セキュリティ報告・試験証跡・Agent返却には共通のexecution_scope参照を含める。Integration証跡はRunnerのcase_results・execution_summaryをそのまま保持する。対象外をAUTOMATION_BLOCKEDや修正失敗にせず、対象内の不合格・未実施は既存のGateと原因別3回修正を継続する。完了はEXPERIMENT_EXECUTION_TARGETS内の完了と明示し、全NFR達成としない。既存の工程条件・ID・参照表・親子Agent返却・人レビュー記録・受入データ隔離は維持する。



# Integration Test Skill

# C0比較条件

`.github/workflow-profile.json` のNO_DESIGN_ADDRを維持します。
Requirements → Implementation → Unit Test → Integration Test → FULLの順に親が制御します。
Architecture/ADDRのAgent・成果物・Task・設計Gateを作成・要求・再利用しません。
コード・テストは実在要件IDを直接参照し、設計/判断IDを捏造しません。
詳細は `docs/ai-sdlc/no-design-comparison.md` に従います。


## Purpose and Ownership

Integration Test Agent専用の生成・自動実行・証跡保存手順です。
親はSDLC Orchestrator。工程遷移・他Agent起動・全体品質判定は親の責務です。
Policyは `policy/integration-test-policy.yaml`、観点は `criteria/*.criterion.md` を全件読み込みます。
人手の結合試験項目表入力・正規化・配置待ち・不使用確認は廃止します。
要件・要件の明示的な制約・実装・Unit Testの証跡を入力とし、Hidden Acceptanceを参照しません。

## 1. Inputs and Required Coverage

親のrun_id、現在版の要件・要件の明示的な制約、Production Code、Implementation Coverage/Traceability、
Unit Test Evidence・結果、Instructions、ASSUMPTION、既知issueを受け取ります。
Unit Test工程の実際の品質結果・未解決継続判定を確認し、未実行依存をPASSとして扱いません。
Expected ResultとRequired Coverageは要件・要件の明示的な制約・制約から導出します。
Production Codeの現在の挙動や生成ケースから正解・Required Coverageを逆算しません。

Required Coverageはcoverage_key、requirement_id、related_adr、integration_point、test_category、
criterion、conditionを含めます。すべてのCriterionをPASS/FAIL/理由付きNOT_APPLICABLEで評価します。

## 2. AI INITIAL and Gap Fill

`schemas/integration-test-case.schema.json` に従いAI INITIALを生成します。
各ケースはcase_id、title、requirement_id、related_adr、integration_point、criterion、coverage_key(s)、
steps、expected_result、execution_typeと順序付きexecution_conditionsを持ちます。
originはAI_GENERATEDのみ、generation_stageはINITIALまたはGAP_FILLです。
実施条件なしのケースでも「追加条件なし」のように明記し、空配列で省略しません。

INITIALを `reports/integration-test/ai-initial-cases.json` へ固定し、後から再生成・水増ししません。
Required CoverageとINITIALを比較し、不足はGAP_FILLとして追加します。
初期Coverage指標は補完前に固定し、最終Coverageと区別してください。

既存Report/評価との互換性のため、case-comparisonとcoverage-gap-reportの形は維持します。
新RunではCOMMON=0、EXTERNAL_ONLY=0、External件数=0、External Coverage=null。
INITIALによるAI_ONLY/MISSINGを記録し、最終CoverageにはGAP_FILLを含めます。
Unique Defectは同一原因・箇所を集約し、ケース失敗数と区別します。
新Runの検出元はAI_ONLY_DEFECTとなり、INITIAL/GAP_FILLの内訳を保持します。

## 3. Plan and Test Environment

`reports/integration-test/integration-test-plan.json` にrun_idとcasesを保存します。
再現可能な隔離環境・一時DB・独立Test Dataを準備し、必要なテストを実装します。
本番環境・DB・認証情報・本番Data・手動共有Data・前回残Dataへ依存しません。
必要な外部サービスはLocal Container/Test Instance/Stub/Mockまたは専用試験環境を使用します。
実行不能もケースを残し、NOT_AUTOMATABLE/AUTOMATION_BLOCKEDとして理由を記録します。

## 4. Execute First Suite and Capture Actual Results

AUTOMATABLEなすべてのケースを実行し、Case ID、Origin/Stage、要件、ADR、期待値、実測、
結果、実行時間、Error Message、Error原因・箇所を記録します。
結果はPASS/FAIL/ERROR/BLOCKED/SKIPPED/NOT_RUN。取得不能をPASSへ変換しません。
Evidenceへ親のrun_idと初回execution_round: 1を記録します。後続実行ごとに番号を増やします。
execution_roundは共通修正ループのcycleと別であり、修正回数のリセットには使用しません。
`integration-test-evidence.json` に同じrun_id、case_results、criteria_coverage、traceability、
defects、flaky_tests、database/environment等、既存Validatorが要求する証跡を保存します。
external_inputとexternal_case_integrityは入力・生成・確認の対象から外します。

JUnitを実際の実行で生成し、実行直後・入力変更前に実行版を記録します。

```text
python .github/skills/traceability-audit/scripts/trace_check.py --record-test-run integration_test
```

この記録コマンド自体はテストを実行しません。古いJUnitの再登録は禁止します。
Plan/Evidenceのcase_id、要件、ADR、Integration Point、結果とInline traceを一致させます。
実在要件をテスト先頭へ記入し、先頭ID>=2かつトップレベル定義>=2なら、
private/helperを含め各定義直前・decoratorより前にも先頭の部分集合のtraceを付けます。
正本IDを変更せず、派生Map/表を手編集しません。AC/FILEのみで要件参照を代替しません。
各テストが実際にassertするFRだけを参照し、ADDR/設計IDだけでFRをテスト済みと見なしません。
固定済みdocs/requirements/expected-fr.txtの対象FRに対応漏れがあれば原因工程へ差し戻します。

## 5. Freeze Start After First Execution

初回テスト実施後、JUnit・実行版hash・初回Evidenceを確定し、修正・再試験へ入る前に次を実行します。
RUN-001は親の実際のrun_idに置き換えます。

```text
python .github/skills/integration-test/scripts/integration_test_snapshots.py --run-id RUN-001 --phase start
```

開始時JSONは初回の実測結果とPASS率を保持します。0%へ固定しません。
execution_round=1のEvidenceが必須で、未実施計画や再試験結果を初回結果として保存できません。
初回のPlan/Evidenceも開始JSON内へ固定し、再試験で通常のEvidenceが更新されても初回記録を検証できます。
開始版は同じRun内で上書きしません。開始後の追加はGAP_FILL、開始時のID・定義・期待値・実施条件は保持します。
要件変更などで定義の変更が必要な場合は親へ返し、新Runを割り当てて旧Runを保存します。
旧版の実行前JSON（schema_version=1）は初回実施後の記録に流用しません。

## 6. Classify, Route and Re-execute

TEST_ERRORは自工程のTest Code/Fixture/Dataを修正できます。
IMPLEMENTATION_ERRORはIMPLEMENTATION_FIX_REQUIREDとして親へ返し、Implementationが修正します。
REQUIREMENT_ERRORはBLOCKEDとしてRequirementsへ、ENVIRONMENT_ERRORは環境担当へ返します。
要件/ADRと期待値の矛盾はTEST_SPEC_CONFLICT、実行不能はAUTOMATION_BLOCKEDとして記録します。
Production Code、要件、要件の明示的な制約を自工程で直接修正しません。
修正後は失敗対象、関連ケース、全Suiteを再実行し、現在版JUnitと実行証跡を取り直します。

共通ループは `docs/ai-sdlc/bounded-repair-loop.md` とloop-policy.jsonに従います。
初回失敗0＋修正/再検査最大3回。担当変更で回数をリセットせず、4回目を自己開始しません。
3回後も残ればUNRESOLVED、根拠・影響・推奨担当を親へ返し、親が継続を判断します。
FAIL・未実行を維持し、期待値変更・削除・skip・仕様捏造で成功にしません。
後続へissue ID・履歴・影響を引き継ぎ、権限・承認制約は維持します。

## 7. Freeze Completion and PASS Rates

各工程終了候補の最終実行後、Plan/Evidence・Reportを確定して次を実行します。

```text
python .github/skills/integration-test/scripts/integration_test_snapshots.py --run-id RUN-001 --phase completion
```

未解決継続で工程を終了する場合も実施します。
PASS率=PASS件数/全計画項目数×100（小数第2位）。未実施・BLOCKED・SKIPPEDを分母に含めます。
結果証跡のない計画項目はNOT_RUN、全計画項目を実行していなければ品質GateはFAILです。
新しい完了候補ごとに履歴を追加保存し、開始版は保持します。
成果物はRunごとのJSONと `integration-test-item-snapshots.json` の最新参照です。
indexのcomparisonには初回・完了の実測PASS率と件数、差分（パーセントポイント）、追加項目IDを記録します。
項目追加による分母の変化を区別するため、初回項目だけの完了時集計も保持します。
列はテスト項目番号、テスト項目概要、実施条件1、実施条件2…。
case_id、requirement_id、related_adr、integration_point、Origin/Stage、実行証跡とケース定義も保持します。
完了版は開始版・最終Plan・最終EvidenceのSHA-256を記録します。
詳細は `docs/ai-sdlc/integration-test-snapshots.md` を参照してください。

## 8. Reports, Validation and Parent Handoff

reports/integration-testへ既存のintegration-test-plan.json、case-comparison.json、
coverage-gap-report.json、integration-test-evidence.json、error-report.json/md、
integration-test-report.json/md、junit.xmlを生成します。
Reportには両時点の件数・PASS率・index参照、初期/最終Coverage、Gap、Error原因/箇所、
Unique Defect、修正内容・再試験結果を記録し、INITIAL/GAP_FILL/TOTALを分離します。
旧EXTERNAL集計キーは既存利用側と過去Runのため件数0/率nullで保持します。

```text
python .github/skills/integration-test/scripts/validate_integration_test.py
```

validation-result.jsonを生成し、実際の品質結果を親へ返します。
親はQuality/Security/TraceabilityのINTEGRATION_TEST Scopeと最終FULL Scopeを実行します。
差し戻しで入力が変われば古いPASS・実行版・完了版を再利用せず、再実行・記録・追加保存します。
SUCCESSには全件実行/全PASS、Coverage充足、未解決0、必須Reportと両snapshotの整合が必要です。
未解決継続は品質SUCCESSではありません。AgentのResult Contractを使い既存親向けキーを維持します。

## Experiment Observation

親の実験run_idと既存観測記録を維持します。
INITIAL固定時にAI_INITIAL、計画確定時と各実行直前にINTEGRATION_PLAN、実行直後にINTEGRATION_RESULTを
`experiment_recorder.py snapshot` で取得します。再実行は新event-idで計画と結果を対応付けます。
開始/完了JSONはこの観測記録と併用し、観測のためにEvaluation AgentやHidden Acceptanceを開発中に起動しません。
主工程時間・実際の差し戻しは親が記録し、提案件数を手戻りへ加算しません。

# C0の入力・証跡契約

期待値は要件本文・UC/AC・明示制約から導出します。実装の現在の挙動を正解と仮定しません。
互換欄related_adrはPlan・case_results・traceabilityですべてnullとし、空配列や架空IDを渡しません。
親のrun_idを継承し、初回実施後のexecution_round=1を修正前に固定します。追加実行は2以降です。
--repo-rootはC0リポジトリのルートを指定します。省略時は現在ディレクトリです。
C0の実フォルダーに設計/判断成果物が存在すれば、保存・検証処理はそれらの混用を拒否します。
C12のFR全件検査と、実行直後のJUnit hash記録・同条件--no-write監査を省略しません。
Requirementsで承認・固定したexpected-fr.txtと注釈の対象を照合し、漏れは親へ返します。
初回/完了のsnapshotとindex、Validatorの結果はworkflow_profile=NO_DESIGN_ADDRを保持します。


## 共通DAST契約

`docs/ai-sdlc/unified-dynamic-security.md` を優先適用する。新しい比較条件のTool/Setting/Target/Rerun契約、native再認証、同一Runの実診断／証跡再利用の区別、両PASS率と親返却を維持する。詳細は同文書と共通Runner/Validatorを使用し、独自の診断経路へ置換しない。


## 共通の試験基盤と監査入力

`docs/ai-sdlc/common-test-foundation.md` を優先適用する。実行入力・原本JUnit・機械事実・Agent判断・現在の全正本packetを束縛し、独立検査と研究対象の生成能力・工程差を維持する。
