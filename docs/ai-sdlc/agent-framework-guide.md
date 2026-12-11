# C0 Agent Framework Guide

本環境はNO_DESIGN_ADDR、条件ID C0です。工程はRequirements → Implementation → Unit Test → Integration Test → FULLです。
設計・ADDRのAgent入口、成果物、Task、設計/実装引渡しGateを追加・生成・要求しません。

## 責務と連携

親SDLCOrchestratorだけが委譲・差し戻し・工程継続を制御します。専門Agentは他Agentを直接起動しません。
Requirementsは本文/UC/AC/制約、主ID/親FRとexpected-fr.txtを確定し、提供済み前提だけをSteeringへ記録します。
Implementationは要件内で方式を選びコードと既存報告へ根拠を残します。独立した設計代替文書を作りません。
Unit/Integrationは要件から期待値を導出し、実装の現在の挙動に期待値を合わせません。
要件不備はRequirements、実装方式/コード不備はImplementation、テスト不備は担当Test Agentへ親が返します。
Quality/Security/Traceabilityは独立検査です。architecture-qualityは理由付きNOT_APPLICABLE、他の閾値は共通仕様を維持します。

## 最新の共通仕様

- トレースは固定FR全件とC12、要件への直接注釈、実JUnitと実行版hash、派生物の生成/no-write検証です。
- 人手の結合項目表入力・外部入力待ち・不使用確認を廃止します。受入の人手入力は別工程として保持します。
- 結合試験は初回実施後・修正前と工程完了時のJSON項目表/実測PASS率を保存し、初回を上書きしません。
- 同じrun_id、execution_round、Plan/Evidence/hashで対応付け、全計画項目を分母として両時点と同一初回項目を比較します。
- C0のrelated_adrはnull、workflow_profileはNO_DESIGN_ADDRです。架空の設計/判断IDを作りません。

## Gate・未解決・計測

Producer→Validator→独立Assuranceの既存順序を維持し、全必須検査を残します。
同一原因は初回失敗cycle=0、修正/再検査1〜3。残ればFAIL/未実行を保持し、親が未解決継続を判断します。
継続許可を品質PASSへ変換せず、担当変更で回数をリセットせず、4回目を自己開始しません。
C0の実時間・トークン計測は要件確定後のImplementation起点、設計あり条件はArchitecture起点として条件を併記します。
除外工程はnull/EXCLUDED_BY_PROFILEです。実行結果・観測イベントを捏造・後付けしません。
Hidden AcceptanceとEvaluationは開発終了後に隔離入力で実施します。

## 参照文書

- no-design-comparison.md: C0条件・実効Policy・開始例
- c0-latest-update.md: 12項目の対応・適用・検証
- traceability-fr-runbook.md / inline-traceability.md: C12と注釈・実行版
- integration-test-snapshots.md: 二時点の項目表・PASS率
- bounded-repair-loop.md: 共通3回ループ
- experiment-measurement.md: 主工程・手戻り・分岐・受入の計測
