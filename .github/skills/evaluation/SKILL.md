# Evaluation Skill

## 比較実験の試験実施範囲（優先適用）

`docs/requirements/test-execution-scope-policy.json` で本モードを指定した場合、`docs/ai-sdlc/experiment-execution-scope.md` の契約を優先する。性能・耐久・負荷・運用系の実測は全要件のケース設計・トレースを残して実施対象外とし、結果はEXCLUDED（実行なし）で記録する。機能・静的品質／セキュリティ・トレーサビリティを維持する。NFR分類名による一括除外をしない。本文・例の全件実施／全スイート／full_suiteは「全実施対象」を意味し、対象外の長時間fixture・大規模データ準備を開始条件にしない。

プロジェクト用policyと生成scope JSONがない他実験では除外モードを有効にしない。今回の業務要件・Steering・個別NFR IDを共通Agentへ持ち込まない。Requirementsはプロジェクト用policyと要件からscopeを生成・検証し、Unit／Integrationは計画の各ケースにcategory・basis_requirement_id・reasonを追加する。実施対象だけを `.github/run_scoped_tests.py` の明示ノード／実検査コマンドで実行する。除外ケースを収集するpytest全体実行は禁止。修正前の初回round=1後と完了時の項目表JSONに全計画PASS率・実施対象PASS率・除外数を記録する。途中の除外変更・初回結果の上書きは禁止。

品質／セキュリティ報告・試験証跡・Agent返却には共通のexecution_scope参照を含める。Integration証跡はRunnerのcase_results・execution_summaryをそのまま保持する。対象外をAUTOMATION_BLOCKEDや修正失敗にせず、対象内の不合格・未実施は既存のGateと原因別3回修正を継続する。完了はEXPERIMENT_EXECUTION_TARGETS内の完了と明示し、全NFR達成としない。既存の工程条件・ID・参照表・親子Agent返却・人レビュー記録・受入データ隔離は維持する。


## C0比較条件

この配布物はNO_DESIGN_ADDR、condition_id=C0です。実験manifestのcondition_idもC0に設定します。
計測主区間は最初のIMPLEMENTATIONから最後の有効なINTEGRATION_TEST終了までです。
設計/ADDRは実施・品質合格とせず、null / EXCLUDED_BY_PROFILEとして区別します。
それ以外の評価・受入試験・トークン入力の共通方式は変更しません。
詳細はdocs/ai-sdlc/no-design-comparison.mdを参照してください。

## Purpose

SDLC COMPLETE後のRunを、
開発プロセスへ介入せず外部から評価します。

本Skillの総合評価手順はEvaluation Agent専用です。

SDLC Producer Agent、
Assurance Agent、
SDLC Orchestratorから
自動実行してはいけません。


# 実験用観測記録と新定義

`scripts/experiment_recorder.py` だけは開発中の観測専用ScriptとしてOrchestratorと
UnitTest/IntegrationTestから実行する。本Evaluation Skill/AgentやHidden Acceptanceを
開発中に起動・入力する許可ではない。

今回の依頼項目は `experiment_recorder.py summarize --run-id <run-id>` で独立集計できる。
成果物は `reports/experiments/<run-id>/metrics.json` とmeasurement-report.md。
この集計には従来総合評価用のHuman Matrix、人間関与量、トークン入力は不要。
時間・手戻りは開発中のjournal、生の分岐網羅率は実テスト、結合項目は固定計画、
受入合格率は開発後に入力した人の全ケースと実行証跡から計算する。欠測値はnullとする。

既存 `evaluate_run.py` へ統合する場合はexperiment-manifestに任意のexperiment_run_idを追加する。
新指標は `metrics.process.experiment_measurement` に併記する。既存のhumanログ由来elapsed、
IMPLEMENTATIONへの戻りだけを数えるrework等は旧定義のままなので、新指標と混ぜない。
`experiment_logger.py` は人間作業・外部トークンの手動入力用として残す。
自動rework-eventsと手動routeを二重記録せず、手動ログは別Directoryで管理する。
定義・手順・人の確認事項は `docs/ai-sdlc/experiment-measurement.md` を参照する。

# Measurement Model

評価は以下の4観点を扱います。

- Q: Quality
- C: Cost
- D: Efficiency
- P: Process

単一RunではQ / C / Dを測定し、
複数Run集約でPの再現性・汎用性を評価します。


# Input Isolation

Evaluation用のHidden Acceptance Testと
Human Traceability Matrixは、
SDLC COMPLETE前に開発Agentへ公開してはいけません。

`external-tests/integration-test/`
は旧版の開発用配置先のため、
Hidden Acceptance Test置場として使用してはいけません。

推奨:

```text
<repository>/                    # SDLC対象
<sibling>/evaluation-input/
  RUN-001/
```

Workspace制約等によりRepository配下へ置く場合は、
SDLC COMPLETE後に配置し、
`evaluation_data_exposed_at >= sdlc_completed_at`
をManifestへ記録してください。


# Input Files

標準Input Directory:

```text
evaluation-input/<run-id>/
```

実データはSDLC COMPLETE後に配置します。

必要Input:

```text
experiment-manifest.json
acceptance-test-results.csv
human-traceability-matrix.csv
human-interaction-log.json
ai-usage-log.json
rework-events.json
```

Templateは以下です。

`.github/skills/evaluation/templates/`


# Step 1. Manifestを確認する

`experiment-manifest.json`
から以下を確認します。

- run_id
- condition_id
- task_id
- task_category
- model
- model_version
- prompt_profile_id
- sdlc_completed_at
- evaluation_data_exposed_at
- Input File Path

`evaluation_data_exposed_at`
が`SDLC COMPLETE`より前の場合、
Hidden Evaluation Data Isolation違反としてFAILしてください。


# Step 2. Requirement Satisfactionを測定する

Human Acceptance Test Resultsから、

```text
合格件数 / 総試験件数 * 100
```

を算出します。

以下を分離集計してください。

- Overall
- FUNCTIONAL
- NON_FUNCTIONAL

PASSだけを合格として扱います。

FAIL / BLOCKED / NOT_RUNは
合格へ含めません。

Acceptance Testは
SDLC開発中に使用したExternal Integration Testとは
別のHidden Evaluation Setを使用してください。


# Step 3. Unit Test Coverageを測定する

標準Source:

`reports/unit-test/coverage-summary.json`

Policyで指定されたCoverage Metricを使用します。

標準:

`branches`

Condition CoverageがRepositoryで取得可能で、
Policyを`condition`へ変更した場合のみ
Condition Coverageを使用してください。

Coverage値をAIが推測してはいけません。


# Step 4. AI Generated Integration Test Coverageを測定する

Human Traceability Matrixと、

`reports/integration-test/ai-initial-cases.json`

を比較します。

AI側は以下だけを使用します。

```text
origin = AI_GENERATED
generation_stage = INITIAL
```

AI GAP_FILL / EXTERNALは除外してください。

Main Metrics:

1. Requirement Coverage
   - Human Matrix上のRequirementのうち、
     AI INITIALがRequirement IDでCoverageした割合

2. Trace Item Coverage
   - Human Matrixに`coverage_key`がある場合、
     Human Matrix上のTrace Itemのうち、
     AI INITIALの`coverage_key`と一致した割合

`coverage_key`がない行は、
Trace Item CoverageではRequirement IDをFallback Keyとして使用します。


# Step 5. Human Effortを測定する

`human-interaction-log.json`
から以下を取得します。

- Input Count
- Input Characters
- Review Count
- Correction Count
- Human Active Work Seconds
- Experiment Elapsed Seconds

Input Count対象:

- PROMPT
- CORRECTION
- OTHER_INPUT

ReviewはInput Countへ含めません。

Human Active Work Timeは、
Logで明示された値だけを使用してください。

Start / End時刻から
Active Work Timeを推測してはいけません。


# Step 6. Reworkを測定する

`rework-events.json`
から、

後工程からIMPLEMENTATIONへ戻った
実装修正Cycleを数えます。

標準対象From Phase:

- UNIT_TEST
- INTEGRATION_TEST
- FINAL_ASSURANCE
- QUALITY_REVIEW
- SECURITY_REVIEW
- TRACEABILITY

以下は除外します。

- minor_refactoring = true
- classification = REFACTOR
- classification = FORMAT_ONLY

1回のRoute back to IMPLEMENTATIONを
1 Reworkとして数えます。


# Step 7. AI Usageを測定する

`ai-usage-log.json`
から以下を合計します。

- input_tokens
- output_tokens
- total_tokens
- cache_read_tokens
- cache_write_tokens
- design_context_tokens

`total_tokens`がRecordへ明示されている場合は
その値を使用します。

明示されていない場合だけ、

```text
input_tokens + output_tokens
```

をTotalとして使用します。

Token数を文字数から推測してはいけません。

Evaluation Agent自身のUsageは、
開発RunのUsage Logへ含めてはいけません。


# Step 8. Single Run Reportを生成する

実行:

```bash
python .github/skills/evaluation/scripts/evaluate_run.py \
  --repo-root . \
  --input-dir <evaluation-input-dir>
```

Outputs:

```text
reports/evaluation/<run-id>/metrics.json
reports/evaluation/<run-id>/evaluation-report.json
reports/evaluation/<run-id>/evaluation-report.md
```


# Step 9. Evaluation ReportをValidationする

```bash
python .github/skills/evaluation/scripts/validate_evaluation.py \
  --report reports/evaluation/<run-id>/evaluation-report.json
```

ValidatorがPASSしない場合、
Evaluation結果を確定値として使用してはいけません。

Source Artifactを修正してはいけません。

不足・不整合のあるEvaluation Inputを確認してください。


# Step 10. Reproducibilityを集計する

同一:

- condition_id
- requirements
- prompt_profile_id
- model / model_version

で複数Runを実施します。

標準では5 Run程度を想定します。

実行:

```bash
python .github/skills/evaluation/scripts/aggregate_experiments.py \
  --reports-root reports/evaluation
```

同一`condition_id`ごとに、
主要Metricの平均値と標準偏差を算出します。


# Step 11. Generalityを集計する

異なる`task_category`のRunを集約します。

例:

- CRUD
- BUSINESS_LOGIC
- EXTERNAL_API

Task Categoryごとの
平均値・標準偏差を比較します。

特定Categoryのみ
著しく評価値が低い場合、
汎用性上の差としてReportします。

本Scriptは差を計測するだけで、
原因を自動的に断定しません。


# Integrity Principles

- Measurement CodeをSDLC Phaseへ混ぜない
- Hidden Evaluation Dataを開発前に公開しない
- Evaluation ResultからSourceを修正しない
- Missing Measurementを0扱いしない
- AIの自己申告値をDeterministic Metricの代替にしない
- Runtime ReportはSource of Truthではない

# 更新後のC0比較入力

初回実施後/完了時の結合項目・PASS率はreports/integration-test/integration-test-item-snapshots.jsonの参照とcomparisonを検証して用います。
人手の結合項目表入力は廃止し、新RunのExternal件数は0・Coverage率はnull。旧Runの集計キーは互換性のため保持します。
AI INITIAL生成能力とGAP_FILLによる最終品質を混同せず、初回項目だけの完了時集計も比較します。
設計あり条件と要件・FR母集団・品質閾値・結合試験/受入条件を揃え、条件名と開始工程を併記します。
C0の計測開始はImplementation、除外工程はnull/EXCLUDED_BY_PROFILEであり0秒実施済みではありません。
同じrun_idと既存観測器のAI_INITIAL/INTEGRATION_PLAN/INTEGRATION_RESULTを維持します。
人手の受入試験、Human Matrix、Hidden Acceptanceの隔離と開発後評価は維持します。


## 共通DAST契約

`docs/ai-sdlc/unified-dynamic-security.md` を優先適用する。新しい比較条件のTool/Setting/Target/Rerun契約、native再認証、同一Runの実診断／証跡再利用の区別、両PASS率と親返却を維持する。詳細は同文書と共通Runner/Validatorを使用し、独自の診断経路へ置換しない。


## 共通の試験基盤と監査入力

`docs/ai-sdlc/common-test-foundation.md` を優先適用する。実行入力・原本JUnit・機械事実・Agent判断・現在の全正本packetを束縛し、独立検査と研究対象の生成能力・工程差を維持する。
