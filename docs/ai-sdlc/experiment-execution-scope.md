# 比較実験の試験実施範囲（2026-12-15）

この規約は、プロジェクト入力 `docs/requirements/test-execution-scope-policy.json` を配置してこの実験モードを指定した場合に適用する。`test-execution-scope.json` はその入力と要件から生成する正本である。C0・AI駆動・従来型の共通条件であり、工程の有無、ID体系、設計・ADDRの参照関係、既存の品質／セキュリティ基準を変更しない。本文・例の「全件実施」「全スイート」「full_suite」は、以下の**実施対象全件**を意味する。これら2つのプロジェクト用JSONを置かない実験では従来動作を維持し、自動的に実測を除外しない。AgentやValidatorの共通配布物には実際の要件ID・Steering・適用範囲JSONを含めない。

## 実施範囲と要件

- 実施：機能検証、認証・認可・入力検証・データ整合性、静的品質・静的セキュリティ、機能としてのセキュリティ検証と脆弱性診断、トレーサビリティ。
- ケースを作成して実施対象外：性能、負荷、耐久、運用系の実測（移行リハーサルを含む）。大規模データ生成、長時間稼働、監視期間の待機、運用測定器・負荷ツールの実装もこの実験の実行準備に含めない。
- 未提供の本番基盤・運用体制・将来手順の確認は `FUTURE_OPERATIONS`、要件の検証方法が明示的に該当なしのものは `NOT_APPLICABLE` として、根拠を残す。当該プロジェクトの検証環境のコード・設定・文書で検査できる静的品質／セキュリティ項目は維持する。これらを本番で検証済みとは扱わない。
- 要件のID・目標値・測定条件・優先度は維持する。除外は達成済みや要件削除を意味しない。将来の本番受入・運用開始には、今回除外した検証が別途必要になる。
- NFRの分類名だけで一括除外しない。たとえば負荷試験に含まれる同時更新の整合性は短い機能検証として実施し、性能値の実測とはケースを分ける。初期投入・リセット・ログ秘匿・起動・権限の機能確認も維持する。

正本JSONは当該プロジェクトのFR／NFRの検証方法、原文と入力policyのSHA-256を持つ。件数や個別の要件IDは共通コードへ固定しない。各検証観点の `categories` ごとに結合試験ケースを最低1件設計する。対象外でも手順、期待結果、実施条件、要件参照を省略しない。目標値を緩和して短時間の測定をPASSとする代替は認めない。

## 共通プロセスとプロジェクト入力の分離

共通プロセスは `.github/agents`、`.github/skills`、共通スクリプト、`copilot-instructions.md` と、この `docs/ai-sdlc` の規約である。`.github/project-context/project-ai-steering.md` はプロジェクト入力であり、テンプレートとは区別する。共通プロセスだけを別実験へ適用しても、今回の業務要件や実施除外条件は持ち込まれない。

本モードを使う新プロジェクトでは `.github/skills/requirements/templates/test-execution-scope-policy.json` を `docs/requirements/test-execution-scope-policy.json` にコピーし、scope_idと正本要件のパスを指定する。これは設定テンプレートであり、人が結合試験項目表を入力するものではない。本モードの指定がない実験にはこの入力を自動作成しない。要件定義Agentが実験の明示条件に従って作成でき、追加の承認待ちを設けない。

`verification_overrides` は、原文に混在する機能／実測／将来運用の観点を分ける必要がある場合だけ、実在するNFR IDをキーに指定する。各指定には原文と完全一致するverification_basis、理由reason、次のbooleanのいずれかを持たせる。共通コードにはプロジェクト固有IDを持たせない。

- add_functional：実測方法に含まれる整合性・同時送信・運用操作等を独立した機能確認として維持する。
- defer_static_to_future：静的検証方法のうち、原文上の未提供本番基盤・将来運用だけに依存する確認を将来確認とする。現在のコード・設定の静的検査を一括除外しない。
- add_future_operations：現在の確認を維持しながら、原文に含まれる将来本番／運用の確認を別観点にする。

原文と一致しない指定、存在しないNFR、根拠のない将来確認、機能セキュリティを静的除外にする指定は拒否する。個別のIDを変更するときはこのプロジェクト入力を更新し、実験開始前に正本JSONを再生成する。他プロジェクトのpolicy・正本JSONをそのまま流用しない。既存の要件テンプレート・ID体系は継続する。

## 要件定義から各Agentへの引継ぎ

この実験モードを指定した場合、Requirements Agentは要件定義の構造確認に加えて下記を実行する。配布済みJSONはそのまま検証できる。要件文面や入力policyを編集した場合、実験開始前に再生成する。再生成や適用判断のために人の新たな承認待ちを設けない。既存の人レビュー未実施記録をPASSに変えない。

```text
python .github/execution_scope.py build --repo-root .
python .github/execution_scope.py validate --repo-root .
```

Steering、要件定義インデックス、Agent返却・レビューJSONには正本の参照を引き継ぐ。成果物に記録する `execution_scope` は `.github/execution_scope.py` の `context(repo_root)` が返す値（scope_id、path、sha256、completion_basis）を使う。手でハッシュや適用判定を創作しない。要件→設計／ADDR（存在する環境のみ）→TASK→コード→ケースの既存のID予約、hash、Gate、親Agentの返却契約は継続する。C0へ設計・ADDR工程を追加しない。従来型へADDR工程を追加しない。

Implementation Agentは除外NFRも要求として保持し、実装可能な静的設定・セキュリティ対策を省略しない。除外ケースのためだけの測定ハーネスやデータ作成をUnit／Integrationの前提にしない。トレーサビリティのC10は全要件に対する**ケース設計**の網羅、C12は従来どおり実装対象FR全件→コードの到達を確認する。ケース設計の網羅と実施済みの網羅を区別する。

## ケースと実行仕様

Unit／Integration AgentがAI生成する計画を、それぞれ `reports/unit-test/unit-test-plan.json`、`reports/integration-test/integration-test-plan.json` に置く。共通の親 `run_id`、上記 `execution_scope` と `cases` を持つ。結合試験の既存必須フィールド、AI_GENERATED・INITIAL／GAP_FILL、実施条件の配列、要件・ADDR／設計の参照契約は維持する。Unit計画では全NFRのケース設計を必須にせず、工程に必要な観点を割り当てる。

各ケースには次の3フィールドを追加する。`basis_requirement_id` は当該ケースの `requirement_id` に明記されたFR／NFRで、正本JSONの同じ要件が持つcategoryだけを使用できる。複数観点を1ケースに混ぜず分割する。

```json
{"execution_scope": {"category": "PERFORMANCE", "basis_requirement_id": "NFR-PERF-001", "reason": "応答時間の性能実測。今回の比較実験ではケース設計まで"}}
```

対象外ケースでも `execution_type` は自動化可能性の意味を保つ。自動化可能なのに `NOT_AUTOMATABLE` とする必要はない。対象外の結果は次のように記録する。JUnit・test_nodes・command_evidenceを付けない。`PASS`、`SKIPPED`、`NOT_RUN`、`BLOCKED`、`AUTOMATION_BLOCKED` に置き換えない。

```json
{"case_id": "AI-IT-001", "origin": "AI_GENERATED", "generation_stage": "INITIAL", "result": "EXCLUDED", "executed": false, "classification": "EXECUTION_EXCLUDED", "execution_scope": {"category": "PERFORMANCE", "basis_requirement_id": "NFR-PERF-001", "reason": "応答時間の性能実測。今回の比較実験ではケース設計まで"}}
```

実施対象は必ず実際に実行する。Agentは `reports/{kind}-test/scoped-command-spec.json` を生成する（kindはunitまたはintegration）。人に項目表を入力させない。例の `case_nodes` は実施対象case_id→pytestの関数ノードの配列、`case_checks` は静的検査等の実施対象case_id→実コマンドの引数配列の配列である。両者の和集合は実施対象ID全件に一致させ、対象外IDを含めない。

```json
{
  "plan": "reports/integration-test/integration-test-plan.json",
  "execution_round": 1,
  "working_directory": "app",
  "environment": {"DJANGO_SETTINGS_MODULE": "config.settings"},
  "case_nodes": {"AI-IT-002": ["tests/test_orders.py::test_place_order"]},
  "case_checks": {"AI-IT-003": [["ruff", "check", "."]]}
}
```

これは構造例であり、実際の計画の全実施対象を列挙する。`case_checks` はSTATIC_QUALITY／STATIC_SECURITY／DYNAMIC_SECURITY／TRACEABILITYの実検査だけに使用できる。FUNCTIONALは実際のテスト関数を割り当てる。単なる成功終了コマンドを検証の代わりにしない。ノードにはディレクトリやモジュール全体、glob、`-k` を使わない。依存関係のない対象外のテストを収集しない。対象テストの共通fixtureに性能・大規模データ・長時間待機がある場合はfixtureを分離する。機能検証が必要とする小規模の独立データは作成する。

```text
python .github/run_scoped_tests.py --repo-root . --kind integration --spec reports/integration-test/scoped-command-spec.json
python .github/run_scoped_tests.py --repo-root . --kind unit --spec reports/unit-test/scoped-command-spec.json
```

上記はリポジトリ全体を参照でき、pytest・アプリ依存・必要なDBを使える実行環境で実行する。コンテナを使う場合はリポジトリルート（.github、app、reports）を同じ構造でマウントし、依存を揃えて同じコマンドを実行する。appだけのマウントでは動作しない。Unitの分岐カバレッジは既存の計測・レポート出力を継続し、必要なら `coverage run --branch .github/run_scoped_tests.py ...` でこの実行を計測する。カバレッジ閾値、対象プロダクトコード、欠陥・flaky・DB隔離基準は変更しない。

Runnerは実行前に `reports/{kind}-test/execution-scope-lock.json` を固定する。既存ケースの対象／対象外・理由・根拠を途中変更・削除できない。追加はGAP_FILLのみ。結果を見てから除外することは禁止する。正本変更・既存run_idの流用は新しい実験コピーで行う。過去の実測結果やretry-ledgerを今回の除外条件で書き換えない。

実JUnitとコマンドの終了コード／ログSHA-256から `scoped-execution.json` を出力する。従来の豊富な証跡JSONを自動生成するものではない。Integration Agentはここから `execution_scope`、`case_results`、`execution_summary` を**そのまま**integration-test-evidence.jsonに転記し、既存のcriteria・traceability・defect等を補う。Unit Agentはunit-test-evidence.jsonにscope参照を付け、別ファイルの計画・Runner証跡・JUnitもValidatorへ残す。除外だけの計画、JUnitのないPASS、対象外・未割当のJUnit、偽の実施済み、出典変更は不合格になる。

## 初回／完了JSONとPASS率

初回は**最初の実施対象テストを実行したround=1の後、修正前**に従来のsnapshotコマンドで固定する。実行前の計画保存を初回実施と数えない。初回失敗時もJUnit・実行証跡を保存し、初回JSONを固定してから修正する。完了時は現行の全ケース表と実結果を保存し、変更時は従来どおりrevisionを追加する。日本語列「テスト項目番号、テスト項目概要、実施条件1、実施条件2…」と要件・設計参照を保つ。初回の実JUnitもJSONに固定する。

- 従来の `summary.pass_rate`／`all_planned_pass_rate`：実施対象PASS数÷**対象外を含む全計画ケース数**×100。意味を変更しない。
- `execution_summary.execution_pass_rate`：実施対象PASS数÷**全実施対象数**×100。実施対象のFAIL／ERROR／BLOCKED／SKIPPED／NOT_RUNも母数に含める。
- `execution_summary` にplanned_total、execution_target_total、excluded_total、excluded_case_ids、by_resultも保存する。対象外はPASSに数えない。実施対象0件はPASS不可。
- 初回／完了比較に従来率、実施対象率、両時点の母数・除外数、GAP_FILL追加IDを併記する。同じ初回コホートの完了時率も残す。ケース追加があれば単純な率の増減だけで評価しない。

## レビュー・完了・評価

Quality／Security Review Agentはscope参照をレビューJSONへ記録し、既存の静的検査を実行する。性能実測だけが対象外だからといって品質・セキュリティcriterion全体をNOT_APPLICABLEにしない。実施対象の検査証跡は従来どおり必須。除外だけの観点は対応ケースIDと除外理由を明記して実施結果と区別する。未提供の本番手順は将来確認として記録し、今回のBLOCKEDや修正依頼にしない。

対象外ケースはerror-report・defect・Failure Triage・修正回数の対象にしない。実施対象のエラー、品質・セキュリティ・トレーサビリティの不合格は従来の原因別3回修正と未解決記録を継続する。未解決継続をPASSに変えない。完了条件は実施対象100%PASSかつ既存Gate合格であり、`completion_basis=EXPERIMENT_EXECUTION_TARGETS` を明記する。全NFR達成／本番受入済みとは記載しない。

実験Recorderは開始時のscope参照を固定し、途中変更を拒否する。Evaluationは実施対象率・全計画率・除外数を記録する。環境比較では同一scope_id／JSON SHA-256と測定区間、実施対象数、GAP_FILL数を確認する。隠し受入データの隔離と公開タイミングは従来どおり維持する。今回の除外条件へ隠し受入テストを混ぜたり、合格条件を変更したりしない。
