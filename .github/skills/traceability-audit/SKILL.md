---
name: traceability-audit
description: >
  成果物内のID参照とtrace注釈を正本としてC01〜C12を機械検査し、
  Trace Mapと3種の表を再生成する。元成果物は修正せず原因工程へ返す。
user-invocable: false
disable-model-invocation: false
---

## 比較実験の試験実施範囲（優先適用）

`docs/requirements/test-execution-scope-policy.json` で本モードを指定した場合、`docs/ai-sdlc/experiment-execution-scope.md` の契約を優先する。性能・耐久・負荷・運用系の実測は全要件のケース設計・トレースを残して実施対象外とし、結果はEXCLUDED（実行なし）で記録する。機能・静的品質／セキュリティ・トレーサビリティを維持する。NFR分類名による一括除外をしない。本文・例の全件実施／全スイート／full_suiteは「全実施対象」を意味し、対象外の長時間fixture・大規模データ準備を開始条件にしない。

プロジェクト用policyと生成scope JSONがない他実験では除外モードを有効にしない。今回の業務要件・Steering・個別NFR IDを共通Agentへ持ち込まない。Requirementsはプロジェクト用policyと要件からscopeを生成・検証し、Unit／Integrationは計画の各ケースにcategory・basis_requirement_id・reasonを追加する。実施対象だけを `.github/run_scoped_tests.py` の明示ノード／実検査コマンドで実行する。除外ケースを収集するpytest全体実行は禁止。修正前の初回round=1後と完了時の項目表JSONに全計画PASS率・実施対象PASS率・除外数を記録する。途中の除外変更・初回結果の上書きは禁止。

品質／セキュリティ報告・試験証跡・Agent返却には共通のexecution_scope参照を含める。Integration証跡はRunnerのcase_results・execution_summaryをそのまま保持する。対象外をAUTOMATION_BLOCKEDや修正失敗にせず、対象内の不合格・未実施は既存のGateと原因別3回修正を継続する。完了はEXPERIMENT_EXECUTION_TARGETS内の完了と明示し、全NFR達成としない。既存の工程条件・ID・参照表・親子Agent返却・人レビュー記録・受入データ隔離は維持する。



# Traceability Audit Skill

## C0の正本と境界

正本は分割要件本文・UC/AC・CRのID参照と、コード・テストのtrace注釈です。
requirements.mdは派生索引、Steeringはプロジェクト文脈でありID定義に数えません。
Requirements → Implementation → Unit Test → Integration Testで進め、設計/ADDRの成果物・Gateは作りません。
詳細はdocs/ai-sdlc/no-design-comparison.md、固定条件は.github/workflow-profile.jsonです。
実効Policyはworkflow_profile.effective_policyが適用します。共通Policyや閾値は変更しません。
元成果物はProducerが修正し、Auditorはoutputs.dir内の派生物だけを再生成します。
AST/FQN・意味推論で根拠を補わず、既存IDを改番しません。

## 作成時の参照

- Production/Testの先頭へ `# trace: FR-001` 等の実在要件IDを記入します。Djangoは同じtraceのテンプレートコメントです。
- ACは要件IDと併記します。ACだけではテストの要件参照を満たしません。
- Python先頭IDが2つ以上かつトップレベルclass/defが2つ以上なら、private/helperを含む全定義直前（decoratorより前）へ先頭の部分集合を記入します。
- 架空の設計・判断・Task IDを作りません。依頼されたコミットだけ、実在要件/CRを件名の接頭辞にします。

## 実行

Python 3.10以上とPyYAMLを使います。ScopeはREQUIREMENTS / IMPLEMENTATION / UNIT_TEST / INTEGRATION_TEST / FULLです。
設計/ADDR Scopeは拒否します。古い設計成果物のある作業先も拒否します。

```text
python .github/skills/traceability-audit/scripts/trace_check.py --scope IMPLEMENTATION
python .github/skills/traceability-audit/scripts/trace_check.py --scope IMPLEMENTATION --no-write
```

生成後、同一Scope・Policy・コミット範囲の--no-writeで独立再計算します。
--no-writeはvalidation-result.json以外を修復しません。
--commits main..HEADは任意C08入力です。未指定は未監査であり合格の証拠ではありません。
終了値0=PASS、1=FAIL、2=入力/設定エラーです。継続には別途共通3回ループの判定が必要です。

| 検査 | C0での扱い |
| --- | --- |
| C01 | ID実在・重複。設計Gateは要求しない |
| C02/C03/C04/C09 | EXCLUDED_BY_PROFILE：設計/判断/Task工程が存在しない |
| C05 | 先頭注釈、許可種別は実在要件/AC |
| C06 | 定義注釈と先頭の整合 |
| C07 | テストの要件参照 |
| C08 | コミットの実在要件/CR接頭辞（警告） |
| C10 | FR/NFR/SECのテスト漏れ。元のScope別強度を維持 |
| C11 | 保存済み派生物と再計算の一致 |
| C12 | 固定した実装対象FR全件のコード到達・コードから要件への逆引き。実装以降はFAIL検査 |

## テスト結果と実行版

JUnit XMLは各テスト担当が実際にテストを実行して生成します。
直後、成果物を変更する前に次でその入力とJUnitのSHA-256を結び付けます。
このコマンド自体はテストを実行しません。過去のJUnitを現在の実行結果として登録してはいけません。

```text
python .github/skills/traceability-audit/scripts/trace_check.py --record-test-run unit_test
python .github/skills/traceability-audit/scripts/trace_check.py --record-test-run integration_test
```

結果は各reports/<test>/trace-execution.jsonです。
確認表は記録された実行版のみを使用し、現在HEADをテスト実行版として代入しません。
実行記録なし・入力/JUnitハッシュ不一致・未実行・skipは充足にしません。
JUnitは役割と正確なモジュール名・テスト名で照合し、同名別ファイルのPASSを流用しません。
Integration Planのrequirement_id/related_adrは既存契約名を維持し、実在要件IDを使い、related_adrはnullとします。
人手の結合項目表は入力しません。初回実施後/完了時JSONと比較indexを保存し、計画だけを実行成功と見なしません。

## 派生成果物

reports/traceability/以下に生成します。

- trace-map.json: version=3、elements/sources/integration_test_casesと入力ハッシュ。implementation_scope、sources[].resolved_requirements/resolved_frも記録する
- traceability-report.json/.md: 機械検査の結果・Issue・Coverage・注釈量
- requirements-traceability-matrix.md/.csv: 要件→判断/設計/実装/テスト/AC
- requirements-traceability-check.md/.csv: UNIT_TEST以降、実行版・JUnit結果・確認判定
- addr-index.md/.csv: 判断別の参照一覧
- validation-result.json: 既存Assurance契約のstatus/audit_scope/errors/warnings、
  source_baseline_sha256（C0はnull）、issues、workflow_profile、excluded_checks

Semantic Reviewは任意の別文書semantic-review.mdに助言として記録します。
traceability-reportの機械statusやvalidation-resultを意味判断で上書きしません。
Trace PASSは仕様の意味的充足・品質・安全性やテスト成功を保証しません。
独立したQuality/Security/Test ValidatorのGateは従来どおり必須です。

## 差戻し・完了

validation-resultのissues[].routeとclassification/locationを親へ返します。
REQUIREMENTS、IMPLEMENTATION、UNIT_TEST、INTEGRATION_TESTの原因工程が修正します。
要求の不備はRequirements、実装選択/コードの不備はImplementationへ親が振り分けます。
変更後は影響する検査と下流を再検証します。ADDR別一覧は互換出力として空であり、判断を捏造しません。
TRACEABILITY_REGENERATEはAuditorが現在の正本から派生物のみを再生成します。

同じ原因を3回修正しても残れば、共通ループ台帳の未解決結果を親へ返し、継続判定で次工程へ進みます。
検査PASSは生成・独立検証とも成功した場合のみです。工程継続と区別します。
台帳のUNRESOLVEDを機械Reportと確認表へ投影し、該当要件の判定は「未解決あり」にします。
OBSERVEによる履歴更新だけでC11を再び古くしないよう、派生Mapには安定した未解決状態を記録します。

## 実装対象FRとC12

Requirementsが承認済みの機能要件正本からexpected-fr.txtを固定し、全FRを対象またはEXCLUDE FR-nnn: 承認理由へ分類します。
監査結果やコード注釈から分母を作りません。未分類・未定義・重複・空の対象はFAILです。
DR/IFR/SCR/UIRから親FRを明示参照で辿り、単なる語句一致やFR同士の言及を到達根拠にしません。
C0ではProduction Codeも要件へ直接注釈します。C12を設計/ADDR除外に含めません。
coverage.expected_fr_to_implementationで対象件数・到達率・未到達FRを出力します。
最終的に対象FRのコード到達100%を要求しますが、意味的な実装/assertの妥当性は独立レビューで確認します。
対象ソース・テストの言語/配置をPolicyで照合し、対象外ファイルを網羅済み扱いしません。
JS/TS/Java等の新しい対象も注釈方式で扱い、Python以外の定義別解析を実装済みと見なしません。
運用はdocs/ai-sdlc/traceability-fr-runbook.mdを参照します。


## 共通DAST契約

`docs/ai-sdlc/unified-dynamic-security.md` を優先適用する。新しい比較条件のTool/Setting/Target/Rerun契約、native再認証、同一Runの実診断／証跡再利用の区別、両PASS率と親返却を維持する。詳細は同文書と共通Runner/Validatorを使用し、独自の診断経路へ置換しない。


## 共通の試験基盤と監査入力

`docs/ai-sdlc/common-test-foundation.md` を優先適用する。実行入力・原本JUnit・機械事実・Agent判断・現在の全正本packetを束縛し、独立検査と研究対象の生成能力・工程差を維持する。
