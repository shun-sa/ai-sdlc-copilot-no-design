---
name: security-review
description: >
  Requirements、要件・AC、Production Code、
  Unit Test、Integration Testを対象として、
  Authentication、Authorization、Secret管理、
  Input Validation、Injection、Data Protection、
  Error/Logging、Configuration、Security Testの
  意味的Security品質を独立監査するSkill。
user-invocable: false
disable-model-invocation: false
---

## 比較実験の試験実施範囲（優先適用）

`docs/requirements/test-execution-scope-policy.json` で本モードを指定した場合、`docs/ai-sdlc/experiment-execution-scope.md` の契約を優先する。性能・耐久・負荷・運用系の実測は全要件のケース設計・トレースを残して実施対象外とし、結果はEXCLUDED（実行なし）で記録する。機能・静的品質／セキュリティ・トレーサビリティを維持する。NFR分類名による一括除外をしない。本文・例の全件実施／全スイート／full_suiteは「全実施対象」を意味し、対象外の長時間fixture・大規模データ準備を開始条件にしない。

プロジェクト用policyと生成scope JSONがない他実験では除外モードを有効にしない。今回の業務要件・Steering・個別NFR IDを共通Agentへ持ち込まない。Requirementsはプロジェクト用policyと要件からscopeを生成・検証し、Unit／Integrationは計画の各ケースにcategory・basis_requirement_id・reasonを追加する。実施対象だけを `.github/run_scoped_tests.py` の明示ノード／実検査コマンドで実行する。除外ケースを収集するpytest全体実行は禁止。修正前の初回round=1後と完了時の項目表JSONに全計画PASS率・実施対象PASS率・除外数を記録する。途中の除外変更・初回結果の上書きは禁止。

品質／セキュリティ報告・試験証跡・Agent返却には共通のexecution_scope参照を含める。Integration証跡はRunnerのcase_results・execution_summaryをそのまま保持する。対象外をAUTOMATION_BLOCKEDや修正失敗にせず、対象内の不合格・未実施は既存のGateと原因別3回修正を継続する。完了はEXPERIMENT_EXECUTION_TARGETS内の完了と明示し、全NFR達成としない。既存の工程条件・ID・参照表・親子Agent返却・人レビュー記録・受入データ隔離は維持する。



# C0比較条件

`.github/workflow-profile.json` の `NO_DESIGN_ADDR` を変更しません。
Requirements → Implementation → Unit Test → Integration Test → FULLの順に親が制御します。
設計・ADDR工程、設計書、実装タスク表、判断文書、設計/実装引渡しGateを作成・要求・再利用しません。
詳細は `docs/ai-sdlc/no-design-comparison.md` を正とします。
共通Criterion内の設計/判断文書だけに関する項目は対象外です。コードの構造・品質・安全性検査は残します。

実効Policyはworkflow_profile.effective_policyで適用します。
Report JSONには `workflow_profile: NO_DESIGN_ADDR` を必ず記入します。


# Purpose

このSkillは、
SDLC成果物のSecurity品質を
独立監査するために使用します。

成果物を修正するSkillではありません。


# Policy

以下を唯一の合否基準として使用してください。

`.github/skills/security-review/policy/security-review-policy.yaml`


# Criteria

以下のDirectoryから
Policyで指定されたCriterionをすべて読み込んでください。

`.github/skills/security-review/criteria/`


# Output

以下を生成してください。

`reports/security-review/security-review-report.json`

`reports/security-review/security-review-report.md`


# Procedure

## Step 1. Audit Scopeを確認する

以下のいずれかを取得してください。

- REQUIREMENTS
- IMPLEMENTATION
- UNIT_TEST
- INTEGRATION_TEST
- FULL


## Step 2. Policyを読み込む

以下を読み込んでください。

`.github/skills/security-review/policy/security-review-policy.yaml`


## Step 3. Criteriaを読み込む

PolicyのPatternに一致する
すべてのCriterionを読み込んでください。


## Step 4. Requirementsを読み込む

以下を確認してください。

`docs/requirements/requirements.md`

`docs/requirements/features/`

特にSecurityに関係する、

- 認証・認可
- エラー仕様
- NFR
- Data Model
- FR
- Constraint

を確認してください。


## Step 5. Security Requirement Qualityを確認する

Security上重要なBehaviorについて、
Requirementが矛盾・不足していないか確認してください。

Requirement自体のSecurity問題を検出した場合は、

`SECURITY_REQUIREMENT_ISSUE`

としてください。


## Step 7. 実装構造の安全性を確認する

要件のセキュリティ制約と実コードの境界・外部接続を検査します。設計文書は要求しません。

## Step 8. Production Codeを確認する

ScopeがIMPLEMENTATION以上の場合、
Production CodeおよびConfigurationを確認してください。


## Step 9. Authentication / Authorizationを確認する

Applicableな場合、
AuthenticationとAuthorizationを個別に確認してください。


## Step 10. Secret / Credentialを確認する

Source Code、
Configuration、
Test Code、
Logging等に
SecretやCredentialが露出していないか確認してください。

Secretの実値をReportへ出力してはいけません。


## Step 11. Input Validationを確認する

External InputのTrust Boundaryを確認してください。


## Step 12. Injection Riskを確認する

DB、
Command、
Path、
Template等への入力利用方法を確認してください。


## Step 13. Data Protectionを確認する

Sensitive Dataの
取得、返却、保存、Log、Test利用を確認してください。


## Step 14. Error / Loggingを確認する

Security上危険な情報公開や
Security Eventの誤処理がないか確認してください。


## Step 15. Dependency / Configurationを確認する

Security Controlを弱める設定、
Debug Bypass、
危険なEnvironment依存等を確認してください。


## Step 16. Unit Testを確認する

ScopeがUNIT_TEST以上の場合、
Security BehaviorのUnit Testを確認してください。


## Step 17. Integration Testを確認する

ScopeがINTEGRATION_TEST以上の場合、
Authentication、
Authorization、
Error、
Invalid Input、
Data Access等のIntegration Behaviorを確認してください。


## Step 18. Expected ResultのSourceを確認する

Security TestのExpected Resultは
Production Codeの現在動作ではなく、

Requirements
および
要件の明示的な制約

から導出してください。


## Step 19. Cross Phase Security Consistencyを確認する

以下を意味的に比較してください。

Requirements
→ 要件の明示的な制約
→ Implementation
→ Unit Test
→ Integration Test


## Step 20. Criteriaを評価する

各Criterionを以下で評価します。

- PASS
- NOT_APPLICABLE
- FAIL

NOT_APPLICABLEの場合は
理由を必須としてください。


## Step 21. Security Issueを作成する

Security問題を検出した場合、
Issueを作成してください。


## Step 22. SecretをEvidenceへ記録しない

Evidenceには、

- File
- LineまたはSymbol
- 問題の種類

を記録できます。

Secret値そのものを
Reportへ記録してはいけません。


## Step 23. Severityを決定する

Security Impactに基づいて、

- CRITICAL
- HIGH
- MEDIUM
- LOW

を指定してください。


## Step 24. Root Causeを特定する

問題を検出した工程ではなく、
問題を最初に作った工程を特定してください。


## Step 25. Recommended Routeを決定する

以下から指定してください。

- REQUIREMENTS
- IMPLEMENTATION
- UNIT_TEST
- INTEGRATION_TEST


## Step 26. 同一Root Causeを集約する

同一Security Root CauseによるIssueは
必要に応じて集約してください。

ただし影響Artifactを失わないでください。


## Step 27. JSON Reportを生成する

以下へ生成してください。

`reports/security-review/security-review-report.json`


## Step 28. Markdown Reportを生成する

以下へ生成してください。

`reports/security-review/security-review-report.md`

最低限以下を含めてください。

- Audit Scope
- Criteria Results
- Security Summary
- Issues
- Evidence
- Severity
- Recommended Route


## Step 29. Final判定

Policyを使用して判定してください。

Applicable CriterionがFAIL、
または未解決Blocking Issueが存在する場合は
PASSとしてはいけません。


# Do Not Leak Secrets

Secretを検出した場合でも
値をReportへコピーしてはいけません。

例えば、

悪い例:

`API_KEY=abcd1234...`

良い例:

`src/config.py:12 にHard-coded API Credentialを検出`


# Do Not Fix

Security Issueを検出しても、
このSkill内で成果物を修正してはいけません。

SDLC Orchestratorへ返却してください。


# Completion

以下が完了するまで終了してはいけません。

- Policy読込
- Criteria読込
- Scope Artifact確認
- Authentication / Authorization確認
- Secret / Credential確認
- Input / Injection確認
- Data Protection確認
- Error / Logging確認
- Configuration確認
- Security Test確認
- Cross Phase確認
- Issue分類
- Severity判定
- Recommended Route決定
- JSON Report生成
- Markdown Report生成


## 共通DAST契約

`docs/ai-sdlc/unified-dynamic-security.md` を優先適用する。新しい比較条件のTool/Setting/Target/Rerun契約、native再認証、同一Runの実診断／証跡再利用の区別、両PASS率と親返却を維持する。詳細は同文書と共通Runner/Validatorを使用し、独自の診断経路へ置換しない。


## 共通の試験基盤と監査入力

`docs/ai-sdlc/common-test-foundation.md` を優先適用する。実行入力・原本JUnit・機械事実・Agent判断・現在の全正本packetを束縛し、独立検査と研究対象の生成能力・工程差を維持する。
