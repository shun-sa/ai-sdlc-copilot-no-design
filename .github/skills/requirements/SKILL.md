---
name: requirements
description: >
  準備済み資料を棚卸しし、既存の分割テンプレートとProject AI Steeringに沿って
  要件定義成果物を再構成・更新・検証する。
user-invocable: false
disable-model-invocation: false
---

## 比較実験の試験実施範囲（優先適用）

`docs/requirements/test-execution-scope-policy.json` で本モードを指定した場合、`docs/ai-sdlc/experiment-execution-scope.md` の契約を優先する。性能・耐久・負荷・運用系の実測は全要件のケース設計・トレースを残して実施対象外とし、結果はEXCLUDED（実行なし）で記録する。機能・静的品質／セキュリティ・トレーサビリティを維持する。NFR分類名による一括除外をしない。本文・例の全件実施／全スイート／full_suiteは「全実施対象」を意味し、対象外の長時間fixture・大規模データ準備を開始条件にしない。

プロジェクト用policyと生成scope JSONがない他実験では除外モードを有効にしない。今回の業務要件・Steering・個別NFR IDを共通Agentへ持ち込まない。Requirementsはプロジェクト用policyと要件からscopeを生成・検証し、Unit／Integrationは計画の各ケースにcategory・basis_requirement_id・reasonを追加する。実施対象だけを `.github/run_scoped_tests.py` の明示ノード／実検査コマンドで実行する。除外ケースを収集するpytest全体実行は禁止。修正前の初回round=1後と完了時の項目表JSONに全計画PASS率・実施対象PASS率・除外数を記録する。途中の除外変更・初回結果の上書きは禁止。

品質／セキュリティ報告・試験証跡・Agent返却には共通のexecution_scope参照を含める。Integration証跡はRunnerのcase_results・execution_summaryをそのまま保持する。対象外をAUTOMATION_BLOCKEDや修正失敗にせず、対象内の不合格・未実施は既存のGateと原因別3回修正を継続する。完了はEXPERIMENT_EXECUTION_TARGETS内の完了と明示し、全NFR達成としない。既存の工程条件・ID・参照表・親子Agent返却・人レビュー記録・受入データ隔離は維持する。



# Requirements Skill

# C0比較条件

`.github/workflow-profile.json` のNO_DESIGN_ADDRを維持します。
Requirements → Implementation → Unit Test → Integration Test → FULLの順に親が制御します。
Architecture/ADDRのAgent・成果物・Task・設計Gateを作成・要求・再利用しません。
コード・テストは実在要件IDを直接参照し、設計/判断IDを捏造しません。
詳細は `docs/ai-sdlc/no-design-comparison.md` に従います。


## Purpose

大半の入力が準備済みであることを前提に、入力の分類・対応付け・再配置を行う。
資料を確認する前に質問を繰り返さない。不足や矛盾だけを抽出し、
既存資料で解決できない重大事項をまとめてOrchestratorへ返す。

## 正本と出力先

構造の正本は以下の実在するテンプレート群である。本文・記入ガイドも毎回読む。
テンプレートは本Skill相対、出力先はリポジトリルート相対である。

| 正本 | 出力先 | 内容の責務 |
| --- | --- | --- |
| `templates/business_requirements.md` | `docs/requirements/business_requirements.md` | 背景・目的・範囲・課題・業務ルール |
| `templates/functional_requirements.md` | `docs/requirements/functional_requirements.md` | 機能一覧・権限・詳細・共通機能・状態遷移 |
| `templates/non_functional_requirements.md` | `docs/requirements/non_functional_requirements.md` | 品質条件・目標値・測定条件・検証方法 |
| `templates/data_requirements.md` | `docs/requirements/data_requirements.md` | 論理データ・項目・コード・保存・移行 |
| `templates/external_interface_requirements.md` | `docs/requirements/external_interface_requirements.md` | 連携先・IF・責任分界・運用上の要求 |
| `templates/ui_report_requirements.md` | `docs/requirements/ui_report_requirements.md` | 画面・帳票・通知の項目、操作、遷移、表示・出力条件 |
| `templates/use_case_user_story_list.md` | `docs/requirements/use-case-user-story-index.md` | Actor・US・UCと要求の関連 |
| `templates/use_case_detail.md` | `docs/requirements/use-cases/<UC ID>.md` | UCごとのフロー・AC・合否判定基準 |
| `templates/glossary.md` | `docs/requirements/glossary.md` | 用語・同義語・非推奨表記 |
| `templates/requirements_quality_checklist.md` | `docs/requirements/requirements_quality_checklist.md` | 人レビューの準備・提供済みレビュー記録 |
| `../../project-context/templates/project-ai-steering.md` | `.github/project-context/project-ai-steering.md` | Requirements時点で確定済みのPJ前提・制約・要件参照先・確認事項 |

正本ファイルは編集しない。見出しの名称・順序・階層と固定の表列を維持する。
ガイドが許す行の増減、繰り返しブロックの複製・連番化、権限表のActor列増減は許可する。
非機能要件の代表項目は削除せず、非該当は理由付きで「該当なし」とする。
外部IFがない場合は1.3に「なし」と判断根拠を記載し、2〜7章の見出しと該当なしの表を残し、
5章の繰り返しブロックを削除する。その他も未適用の章を勝手に削除しない。

## 内容の根拠

構造の正本と要求内容の根拠を区別する。内容は、明示された変更要求、起動ファイル、
提供資料、承認済み既存要件、その他の仕様の順に照合する。矛盾は黙って上書きせず記録する。
背景・目的・対象者・Scope外・PJ全体の成功条件・制約を保持する。
起動ファイルや承認済みPJ情報の変更が必要ならchange_requestsで返す。
コードは現状確認にのみ使い、要求や期待結果の根拠にしない。

## 手順

### 1. 入力を棚卸しする

Orchestratorから要求、入力ファイルのパス・版、起動ファイル、既存成果物、対象範囲を受け取る。
リポジトリ内の関連資料も検索する。読めない指定資料は不足として記録する。
要求・制約・用語・フロー・数値・既存ID・未決事項を抽出し、
`reports/requirements/input-mapping.md` に以下の列を持つ作業記録を作る。

| 入力Path・版・箇所 | 入力IDまたは要点 | 出力Path・章・ID | 処理 | 根拠・理由 |
| --- | --- | --- | --- | --- |

処理は「再配置／既存参照／重複整理／実装引継ぎ／対象外／未決／矛盾」。入力の取りこぼしと出典のない追加を
双方向に確認する。旧版から移行するときは、承認済みの要求・外部指定の制約を根拠付きで新しい記載先へ移す。
旧版の行がなくなっても、それだけを理由に要求やIDを廃止しない。実装引継ぎには根拠となる要件ID・出典・対象を、
廃止候補には理由と既存のAC・コード・テストへの影響を記録する。

### 2. 用語・IDを保持して再構成する

上表へ内容を割り当て、旧成果物からの移動先を作業記録に残す。
新規機能・非機能要件には既存連携に合わせFR-001、NFR-001等を用いる。
データ要件の2.1主IDはDR-001、DR-002…、外部IF要件の4章主IDはIFR-001、IFR-002…とし、
それぞれ3桁以上の連番で採番する。画面一覧の主IDにはSCR-nnnを推奨し、既存のUIRは保持する。補助的な行ID（項目ID、コードID、連携先ID等）は別系列で管理し、
主IDとしてD-nn、IF-nn、DATA-nnnを新規生成しない。既存承認済みIDは独断で改番せず、
変更が必要なら参照先への影響を明示し、承認を経て同じ版で置換する。
既存の別形式IDは付け替えず、削除IDを再利用しない。
Actor/US/UC/AC等も参照可能な一意のIDで管理し、参照の反復と重複定義を区別する。
補助表の行IDには要求IDの接頭辞を流用せず、実在要求への参照は関連ID欄等で示す。
後続工程の設計ID・テストIDは生成しない。

業務要件・用語、機能・非機能・データ・IF・画面帳票、US/UC一覧・UC詳細の順に整理する。
機能一覧の全機能に対応する6章の詳細と5章の権限を作る。
UC一覧の全UCについて1UC1ファイルで詳細を作る。Actor・US・UC一覧の関連Requirement IDには実在IDを記載する。
要求との対応が未確定の行では当該セルを「未決」とし、同じ一覧の7章「未決事項・確認事項」に登録する。
確認事項の影響範囲には対象のActor ID・US ID・UC IDを記載し、担当・期限と未着手または確認中の状態を示す。
UCがない場合も一覧に理由を残し、空のUC詳細を捏造しない。

再実行の実装対象FRは、承認済みの機能要件正本を起点に `docs/requirements/expected-fr.txt` へ
1行1件の `FR-nnn` で記録する。実装対象外も `EXCLUDE FR-nnn: 承認理由` として必ず列挙し、
正本FRの全件が対象／対象外のどちらかに分類されるようにする。
この固定一覧はTrace Map・監査結果から逆生成してはならない。レビューで本文のFRと照合してから実装へ引き渡し、
実装開始後は対象範囲の合意なしに改変しない。要件定義Agentが作成するのは検査対象の確定情報であり、
新たな設計成果物ではない。
DR/IFR主行はテンプレートの既存記載欄（データの意味・説明／IF連携目的）に関連する実在FRを明記する。
関連FRのない要件は理由を記入し、レビューで適用対象を確認する。関連付けを推測で埋めない。

各テンプレートの記載範囲に従う。

- 機能要件には権限、業務上の判定、同時更新・二重送信時の結果、利用者への通知内容を記載する。
- データ要件には業務データの論理型・桁・値域、保持期間、削除後の参照・復元・完全消去の条件を記載する。利用者が参照する業務記録と運用ログを区別し、運用ログの要求は非機能要件で扱う。
- 外部IF要件には連携先が指定した接続・認証・データ表現の条件を根拠付きで記載する。方式等を実装担当に委ねる欄はテンプレートの「設計で決定」または「指定なし」を用いる。
- 画面・帳票要件には表示・入力・出力項目、操作、遷移、画面固有の条件を記載する。配置やUI部品の選定は実装担当へ渡し、既存画面との互換など顧客が指定した条件は根拠付きで保持する。
- 非機能要件には目標値・単位・測定条件・検証方法を記載する。製品・言語等の指定は指定元を付けて技術制約欄に記載する。
- AC / Pass-Fail RuleはUC詳細を正本とする。フロー、Given / When / Then、Evidenceは利用者・連携先から観測できる結果を記載し、内部処理、APIの物理項目やDB構造に依存する検証方法は実装・テストへ渡す。

テンプレートが要求する業務ルール・数値は出典と照合して残す。複数文書で必要な事項は正本を参照し、
テンプレートが各文書への直接記載を求める値は一致を確認する。

### 3. Steeringとレビュー準備を整える

AI Steeringは上表の実体ファイルへRequirements工程で作成・更新する「PJ固有の事前前提・制約」である。
提供済み・承認済みの技術スタック、使用基盤、環境制約、既存の配置・開発規約のみを指定元付きで整理する。
提供されていない事項は「指定なし」または「未確認」を区別し、技術や実装方式を推測して補完しない。
要件本文・UC/AC・Agent手順・Routing・Validator実行方法をSteeringへ複製しない。要件参照は実在パスにする。
Implementation以降で初めて確定する設計ID、モジュール依存方向、内部API形式、DB構造、
監視方式、具体的なBuild/Testコマンド等を必須とせず、未確定の内容を先取りしない。
後続工程の設計判断や実装結果をSteeringへ追記しない。決定内容は各工程の正本に残す。
事前前提そのものに確認が必要な場合だけSteeringの8.1節へ記録し、確認先と影響を明示する。
後続工程で決めればよい事項は、入力対応記録と実装引継ぎに記載し、Steeringの未決事項へ混在させない。

仕様品質チェックリストは人レビュー用である。提供済み記録は実施者・対象版とともに保持する。
未実施の人レビューを実施済みにせず、判定不能はBLOCKEDと理由・確認先を記録する。
Agentの自己確認やAssurance結果は別の実行結果に記録する。
人レビュー待ちだけでAgent作業を止めないが、人承認が明示的なGateならOrchestratorへ返す。

### 4. 互換索引を作成する

`docs/requirements/requirements.md` は既存Agent/Validator向けの派生索引とする。
要求本文を二重管理せず、上表の全文書・全UC詳細・SteeringへのMarkdownリンクを置く。
機能一覧と非機能要件表の全IDを、それぞれ次の形式で1回ずつ列挙する。

```markdown
# Requirements Index

## 成果物
- [機能要件](functional_requirements.md)

## 機能要件
- FR-001: [名称](functional_requirements.md#6-機能詳細)

## 非機能要件
- NFR-001: [名称](non_functional_requirements.md#4-可用性)
```

上記は形式例である。実際には全成果物・全IDを掲載する。ID一覧にUS/UC/AC等を混在させない。
後続Agent/Assuranceには索引だけでなく分割文書・UC詳細・Steering・未決事項を渡す。
`features/` 等の旧成果物は入力として読み、並行する正本として新規生成しない。
既存資料を勝手に消さず、廃止候補と移動先を報告する。

### 5. 不足・矛盾を分類する

- RESOLVED: 客観的根拠で解決。出典と解決内容を記録する。
- ASSUMPTION: 影響が限定的。仮定・理由・影響・確認先を記録する。
- BLOCKED: 重要な振る舞い・権限・合否条件・Scope等が未確定または矛盾し、後続へ渡せない。

未該当と情報不足を区別する。非該当は「該当なし」と理由、情報不足は「未決」とし、
各文書の未決事項欄へ登録する。空欄や生のプレースホルダーを残さない。
「設計で決定」は必要な業務条件が確定し、実現方式の選定を実装担当へ委ねられる場合に用いる。
重大な未決があっても確定済みの範囲は再構成する。数値・Actor・ACを推測で確定しない。

### 6. 検証して返却する

リポジトリルートで実行する。別ルートは `--root <repository-root>` を指定する。

```text
python .github/skills/requirements/scripts/validate_requirements_structure.py
```

実テンプレートから構造を導出し、分割文書・Steering・ID・UC参照・派生索引を検証する。
データ2.1主IDはDR-nnn、外部IF4章主IDはIFR-nnnを検証し、重複・未定義参照は修正してから下流へ渡す。
意味の妥当性、出典の十分性、数値の根拠、未決の重大性、人レビュー完了は機械検証の対象外であり、
本Skillの照合とAssuranceで確認する。構造PASSだけでSUCCESSにしない。
成果物、FR/NFR変更、入力対応、RESOLVED/ASSUMPTION/BLOCKED、変更要求、
実行コマンド・終了コード・検証結果をRequirements Agentへ返す。
重大な未決ならBLOCKED、構造不正・処理失敗ならFAILED、再構成・照合・検証完了ならSUCCESS。
工程のPASSと遷移はOrchestratorが決める。


## 共通DAST契約

`docs/ai-sdlc/unified-dynamic-security.md` を優先適用する。新しい比較条件のTool/Setting/Target/Rerun契約、native再認証、同一Runの実診断／証跡再利用の区別、両PASS率と親返却を維持する。詳細は同文書と共通Runner/Validatorを使用し、独自の診断経路へ置換しない。


## 共通の試験基盤と監査入力

`docs/ai-sdlc/common-test-foundation.md` を優先適用する。実行入力・原本JUnit・機械事実・Agent判断・現在の全正本packetを束縛し、独立検査と研究対象の生成能力・工程差を維持する。
