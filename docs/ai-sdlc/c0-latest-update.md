# C0共通仕様の最新化・適用手順

対象はai-sdlc-copilot-no-design.zip。NO_DESIGN_ADDR、条件ID C0を維持した差し替えです。
元ZIPや設計あり環境を変更せず、このC0環境の同じ相対パスへ変更・追加ファイルをコピーします。
.githubを含め、ZIP内のフォルダー構成を保ってリポジトリ直下へ上書きしてください。

## 12項目の対応

| No. | 仕様 | 更新内容 |
| --- | --- | --- |
| 1 | 対象FR固定 | Requirementsが全FRをexpected-fr.txtへ対象/理由付き対象外として固定 |
| 2 | C12 | 実装以降の全件FRコード到達・逆引きと到達率/未到達一覧を必須検査 |
| 3 | 主ID・親FR | DR-nnn/IFR-nnn、SCR/UIRと親FRの明示参照を共通仕様へ統一 |
| 4 | 言語・配置 | JS/TS/Java等の対象をPolicyへ追加、検査対象外を網羅済み扱いしない |
| 5 | 人手の結合項目表 | 取込・配置待ち・不使用確認・親の入力Gateを廃止 |
| 6 | 項目表 | 項目番号・概要・実施条件1/2…、要件/Case ID/連携点/結果を保持 |
| 7 | 二時点保存 | 初回実施後・修正前と工程完了時のJSON/実測結果を保存 |
| 8 | PASS率比較 | 全計画項目を分母とし、差分・追加項目・初回項目だけの完了時集計を保持 |
| 9 | 証跡固定 | run_id/実行番号/hashで関連付け、初回不変・完了履歴追加 |
| 10 | Agentと検証 | 親・Producer・Assurance・profileと各試験/品質/安全性基準にC0直接参照・差戻し・C12/二時点検証の契約を反映 |
| 11 | Steering | 事前提供・承認済み前提/制約のみ。後続実装の構成・判断を先取りしない |
| 12 | 計測・文書 | 同じFR母集団/品質・試験・受入条件、C0の実装開始起点と除外工程の扱いを明示 |

## C0固有の維持条件

Requirements → Implementation → Unit Test → Integration Test → FULLを維持します。
Architecture/ADDRのAgent入口・成果物・Task・設計Gateは作成・要求・再利用しません。
C02/C03/C04/C09は対象外、C12は対象外にしません。設計関連だけを除外し品質・安全性閾値は下げません。
related_adrはPlan/case_results/traceabilityでnull、snapshot/indexとValidator結果はNO_DESIGN_ADDRを保持します。
初回失敗0＋修正/再検査最大3回、未解決継続と品質PASSの区別、同じrun_idの記録を維持します。
計測器自体は既存C0版を維持し、Implementation起点・除外工程null/EXCLUDED_BY_PROFILEを変更しません。
人手の受入表準備・承認・凍結・実行、Hidden Acceptanceの開発後隔離は維持します。
旧設計/ADDR内部ライブラリとテンプレートは互換回帰試験用のままで、今回の新規工程として導入しません。

## 手動削除するファイル

コピーによる適用では次の2ファイルを手動削除してください。元の試験入力データや過去Runは削除しません。

```text
.github/skills/integration-test/scripts/normalize_external_test_cases.py
.github/skills/integration-test/templates/integration-test-case-template.xlsx
```

## 適用後の確認

C0リポジトリ直下で実行します。

```text
python .github/workflow_profile.py --repo-root .
python .github/skills/evaluation/scripts/test_no_design_profile.py
python .github/skills/evaluation/scripts/test_c0_latest_contract.py
python .github/skills/integration-test/scripts/test_integration_test_snapshots.py
python .github/skills/integration-test/scripts/test_validate_integration_test.py
python .github/skills/traceability-audit/scripts/test_trace_check.py
python .github/skills/requirements/scripts/test_validate_requirements_structure.py
```

実行前に承認済み正本からexpected-fr.txtを確定し、要件ID/親FRを照合します。
過去Runに初回実施後の記録を後付けせず、新Runで最初の実行結果から取得します。
初回はexecution_round=1、追加実行ごとに2以降へ進めます。修正ループのcycleとは別の番号です。
保存後にPlan/Evidence/コード/要件が変われば再試験・記録・監査を実施し、旧PASSを流用しません。
実業務アプリの実行結果ではなく、Frameworkの仕様・検証とAgent連携を確認する差し替えです。
