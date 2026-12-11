# 結合試験項目表のJSON保存

結合試験項目は要件・明示制約からAIが生成します。人手の結合試験項目表入力、
外部ケースの配置待ち、不使用確認、Excel/CSV取込は廃止しました。
独立した人の受入試験入力・Hidden Acceptanceの隔離規則は従来どおりです。

## 保存時点とPASS率

| 時点 | 保存内容 | PASS率 |
| --- | --- | --- |
| 初回テスト実施後・修正/再試験前 | 初回計画の全項目と実際の結果 | 初回PASS件数 / 初回全計画項目数 × 100 |
| 工程完了候補の最終実行後 | 最終計画の全項目と実際の結果。未解決継続の場合も保存 | PASS件数 / 全計画項目数 × 100 |

PASS率は小数第2位に丸めます。FAIL・ERROR・BLOCKED・SKIPPED・NOT_RUNも分母に含みます。
未実施や実行不能を除いて率を上げません。空のSuiteは保存時にエラーとします。
開始時は「初回テスト実施後」です。初回の実測PASS率を保存し、0%へ固定しません。
初回結果を固定した後で修正・再試験を行い、初回実施後と工程完了時を比較します。

## 入力と出力

親が一意のrun_idを割り当て、Plan/Evidenceのrun_idに同じ値を記録します。
各caseには既存属性に加えintegration_pointと順序付きexecution_conditionsを指定します。

```json
{
  "run_id": "RUN-001",
  "cases": [{
    "case_id": "AI-IT-001",
    "title": "注文APIとDBの登録連携",
    "origin": "AI_GENERATED",
    "generation_stage": "INITIAL",
    "requirement_id": "FR-001",
    "related_adr": null,
    "integration_point": "POST /orders -> OrderService -> DB",
    "test_category": "API",
    "criterion": "api",
    "coverage_key": "FR-001:order:create:normal",
    "execution_conditions": ["隔離テストDBが起動済み", "有効な顧客IDを使用する"],
    "steps": "注文APIへ有効な注文を送信し、DBを照会する",
    "expected_result": "201応答、注文が1件登録される",
    "execution_type": "AUTOMATABLE"
  }]
}
```

項目表のitemsには次の形で保存されます。追加属性は省略して示します。

```json
{
  "テスト項目番号": "AI-IT-001",
  "テスト項目概要": "注文APIとDBの登録連携",
  "実施条件1": "隔離テストDBが起動済み",
  "実施条件2": "有効な顧客IDを使用する",
  "case_id": "AI-IT-001",
  "requirement_id": "FR-001",
  "related_adr": null,
  "integration_point": "POST /orders -> OrderService -> DB",
  "origin": "AI_GENERATED",
  "generation_stage": "INITIAL",
  "result": "FAIL"
}
```

case_definitionへ元のケース定義、execution_evidenceへ実行証跡を保持します。
summaryにはtotal、passed、pass_rate、状態別件数を保存します。
番号は既存case_idと同一です。手順・期待値・要件/統合点とのつながりを保持し、related_adrはnullとします。

## 実行手順

初回テストを実施し、JUnit生成と実行版hash記録を済ませ、Evidenceに初回の実測結果を記録します。
Evidenceには親と同じrun_id、execution_round: 1、case_resultsが必要です。

```json
{
  "run_id": "RUN-001",
  "execution_round": 1,
  "case_results": [{
    "case_id": "AI-IT-001",
    "origin": "AI_GENERATED",
    "generation_stage": "INITIAL",
    "result": "FAIL",
    "classification": "IMPLEMENTATION_ERROR"
  }]
}
```

これは結果の抜粋です。実運用では既存Validatorに必要なtraceability等の証跡も記録します。
初回実施後、修正・再試験へ入る前に次を実行します。

```text
python .github/skills/integration-test/scripts/integration_test_snapshots.py --run-id RUN-001 --phase start
```

開始JSONには初回Plan/Evidenceの内容も固定します。再試験で通常のEvidenceを更新しても初回記録は残ります。
後続実行ごとにexecution_roundを2、3…と増やします。共通修正ループのcycleとは別の番号です。
工程完了候補の最終実行、JUnit生成、実行版hash記録、Evidence確定後に次を実行します。
再試験が不要なら、初回と同じexecution_round=1の実測結果を完了時にも使用できます。

```text
python .github/skills/integration-test/scripts/integration_test_snapshots.py --run-id RUN-001 --phase completion
python .github/skills/integration-test/scripts/validate_integration_test.py
```

標準入力はreports/integration-test/integration-test-plan.jsonとintegration-test-evidence.jsonです。
--plan、--evidence、--reports-dirで変更できます。通常のValidatorの各引数も同じ入力・出力先へ合わせます。

```text
reports/integration-test/
  integration-test-item-snapshots.json
  runs/RUN-001/
    integration-test-items-start.json
    integration-test-items-completion-000001.json
    integration-test-items-completion-000002.json
```

indexは現在のRunの開始版・最新完了版の相対パス、SHA-256、summaryを保持します。
comparisonにはfirst_execution_pass_rate、completion_pass_rate、pass_rate_change_points、
両時点の項目数、added_case_ids、first_execution_cases_at_completionを保存します。
例えば初回が2項目中1件PASSなら50%、完了時が3項目中3件PASSなら100%、差は+50ポイントです。
初回2項目だけの完了時集計も確認できるため、追加項目による分母の変化を区別できます。
実ファイルはRunごとに保持し、新Runが開始しても過去Runを削除・上書きしません。
完了候補の内容が変われば通番を追加します。同一内容の再実行は同じファイルを再利用します。
開始版は上書き禁止です。同じRunでのケース追加はGAP_FILL、開始項目の削除・定義変更はエラーとします。
正本変更で定義を変える必要がある場合は親が新Runを割り当て、旧Runの結果を保存します。

完了版は開始版と最終Plan/Evidenceのhashを参照します。保存後に入力が変わると検証はFAILとなり、
再実行と新しい完了版の取得が必要です。FAILのまま工程を閉じる場合も完了版を保存します。
この保存処理自体はテストを実行せず、結果・時刻を実測の代わりに捏造しません。
schema_versionは2です。旧版の実行前・NOT_RUNの開始JSONを初回実施後の記録へ流用しません。
旧版を実行済みの場合は旧Runのファイルを保持し、新Runまたは別のreports-dirで実際の初回結果から取得します。

## 既存工程との接続

- 親のOrchestratorだけが工程遷移・再委譲・未解決継続を判断します。
- 実装不具合はImplementation、実装方式の不備はImplementation、要件問題はRequirementsへ戻します。
- 初期ケース生成能力とGap補完を区別し、Required Coverageをケースから逆算しません。
- 既存Plan/Evidenceのパス・ID、Inline trace、trace-execution.json、派生Map・表を維持します。
- 実行直後・入力変更前のtrace_check.py --record-test-run integration_testを維持します。
- Quality/Security/TraceabilityのINTEGRATION_TEST Scopeと最終FULL Scopeを省略しません。
- 共通3回ループ・未解決引継ぎ・失敗をPASSへ変えない規則を維持します。
- experiment_recorder.pyのAI_INITIAL/INTEGRATION_PLAN/INTEGRATION_RESULTも継続します。

旧External関連の集計キーは既存評価側・過去Runとの互換性のため保持します。
新Runでは件数0・率nullです。外部結合項目の入力機能は持たず、人の受入試験とは分離します。

## C0での適用

NO_DESIGN_ADDRを維持し、Architecture/ADDRのAgent、設計書、Task、設計Gateを導入しません。
related_adrはPlan/Evidence/traceabilityでnullに統一します。実行コマンドはC0リポジトリ直下で実施します。
項目表の保存・Validatorの--repo-rootはC0リポジトリのルートです。省略時は現在ディレクトリです。
C12とC0 profile検証は設計関連チェックの除外によって無効化しません。
