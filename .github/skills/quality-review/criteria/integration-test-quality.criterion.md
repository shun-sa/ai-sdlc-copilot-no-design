# Integration Test Quality Criterion

## Purpose

Integration Testが、
実際のComponent間連携およびBusiness Behaviorを
Requirementに基づいて検証していることを確認する。

## Applies To

- INTEGRATION_TEST
- FULL

## Required Review

以下を確認する。

- 実際のIntegration PointをTestしている
- Component間のData伝播を確認している
- 必要なError Propagationを確認している
- 必要なTransactionを確認している
- 必要なState Transitionを確認している
- Business FlowがRequirementと一致する
- Expected ResultがRequirement / 明示制約由来
- AI INITIALが要件・要件の明示的な制約から生成され、固定されている
- GAP_FILLがINITIALと区別されている
- 開始時・完了時JSON項目表のID・要件・実施条件とrelated_adr: nullが一致する
- 開始版が初回テスト実施後のexecution_round=1の実測結果を保持している
- 両時点のPASS率が全計画項目を分母として再計算されている
- comparisonの差分と、追加項目/初回項目だけの完了時集計が両snapshotと一致する
- 未実施・BLOCKED・SKIPPEDがPASSへ変換されていない
- 人手の結合試験項目表を要求・参照していない
- 完了版の参照が最終Plan・EvidenceのSHA-256と一致する
- Required CoverageにMaterialな抜けがない

## Pass Conditions

Requirementで必要なIntegration Behaviorが
意味的に十分検証されている。

## Not Applicable

Integration Test対象外Requirementについては
理由付きNOT_APPLICABLE可。

## Failure Handling

Integration Test品質問題:

`INTEGRATION_TEST_QUALITY_ISSUE`

Behavior不足:

`MISSING_BEHAVIOR_COVERAGE`

Expected Result不一致:

`EXPECTED_BEHAVIOR_MISMATCH`

## Evidence

- Requirement
- Integration Point
- Case ID
- Origin
- Generation Stage
- Expected Result
- Missing Behavior
