# Requirements工程 結果報告：MiniCommerce

| 項目 | 内容 |
|---|---|
| run_id | RUN-C0-MC-20261214-001（要件工程は計測対象外） |
| workflow_profile | NO_DESIGN_ADDR（C0）。設計・ADDR・Task・判断文書は作成していない |
| 親Agent | SDLC Orchestrator（他Agentは起動していない） |
| ステータス | SUCCESS（工程のPASS・遷移判定は親が行う） |
| 追補 | 2026-12-14 Quality Review（REQUIREMENTS Scope）のLOW指摘 QR-REQ-001〜003 に対応（C-05〜C-07）。QR-REQ-004（人レビュー未実施）は変更対象外 |

## 1. 成果物

| 区分 | Path | 版 | 内容 |
|---|---|---|---|
| 新規 | reports/requirements/input-mapping.md | - | 入力対応記録（SKILL規定の5列）。全26入力＋配布説明・manifestを対応付け。C-05〜C-07 を追記 |
| 新規 | reports/requirements/requirements-validation.md | - | 構造検証の実行記録（6回とも終了コード0）と意味照合の結果 |
| 新規 | reports/requirements/content-preservation.json | - | 入力ハッシュと出力ハッシュ、変更6件の内容、ID件数の保持記録 |
| 新規 | reports/requirements/requirements-result.md | - | 本書 |
| 変更 | docs/requirements/data_requirements.md | 1.3→1.4→1.5 | 2.1 DR-001〜DR-015 に関連FRを追記（C-01）。DR-008 発生源欄の作成条件を明確化（C-05）。DR-001〜DR-014 の関連FRを再照合して補記（C-06） |
| 変更 | docs/requirements/use-cases/UC-004.md | 1.3→1.4 | BR-UC-004-009 のカート作成条件の文言を確定仕様と同じ範囲へ明確化（C-05）。フロー・AC・関連ID不変 |
| 変更 | docs/requirements/ui_report_requirements.md | 1.2→1.3 | 3章 SCR 14件に親FRを追記（C-02） |
| 変更 | .github/project-context/project-ai-steering.md | 1.3→1.4→1.5 | 用語定義の参照範囲を訂正（C-03）。3章 Backend行の指定元を受領Steering4章へ訂正（C-07） |
| 変更 | docs/requirements/expected-fr.txt | - | コメント行の旧系列名をOOSへ訂正（C-04）。FR行は不変 |
| 変更 | docs/requirements/requirements_quality_checklist.md | 1.4→1.5→1.6 | 3章の対象版を整合（データ要件1.5・UC-004 1.4）。人レビュー未実施・BLOCKEDは保持 |

その他20ファイル（業務・機能・非機能・外部IF・用語・US/UC一覧・索引・UC-001〜UC-003・UC-005〜UC-013・受領済み補足条件）は無変更（SHA256がmanifestと一致）。

## 2. RESOLVED / ASSUMPTION / BLOCKED

### 2.1 RESOLVED

| ID | 内容 | 根拠 |
|---|---|---|
| C-01 | DR主行の関連FRがなかった → 15件に追記 | data_requirements テンプレート記入ガイド。根拠は機能要件6章「出力・結果」、データ要件9章 UPD/REF、CMN-24/CMN-26 |
| C-02 | SCR主行の親FRがなかった → 13画面に追記、SCR-901は理由付きで個別FRなし | ui_report_requirements テンプレート記入ガイド。根拠は機能要件6章の起動契機・画面表示、画面要件5章の参照 |
| C-03 | Steeringの用語参照範囲（TERM-001〜053）が実体（TERM-001〜057、欠番042・047）と不一致 → 訂正 | glossary.md 3章・5章 TCH-01/TCH-03 |
| C-04 | expected-fr.txt コメントに旧系列名 FR-OUT が残存 → OOS-01〜OOS-16 へ訂正 | REQUIREMENTS-SET-README.md（対象外IDをOOSへ統一） |
| R-05 | 2026-12-14改訂3点（カート生成、BCN-02、OOS）とUI-44 | 機能・データ・UC-004・全UC・全文書で整合を確認。確定仕様として扱い、人へ再選択を求めない |
| C-05 | QR-REQ-001：DR-008 発生源欄・UC-004 BR-UC-004-009 のカート作成条件の要約が確定仕様より広く読める → 確定仕様と同じ範囲へ明確化。A-04（読み替え仮定）を解消 | 機能要件 ST-CART-01・8.2補足・E-022-04/E-023-03/E-024-04、データ要件 UPD-11、CMN-21、REQUIREMENTS-SET-README.md「今回確定した仕様」1行目 |
| C-06 | QR-REQ-002：DR主行の関連FRの一部欠落 → A-02 の基準で DR-001〜DR-015 を再照合し DR-001〜DR-014 を補記（DR-015 は不足なし） | 機能要件 6.7.4 手順5、6.8.5、6.9.4 手順4、6.12.4 手順5・10、6.14.4 手順1、6.15.4 手順5・14、6.17.4 手順6、6.21.4 手順13、6.26.4 手順9。データ要件 UPD-20・UPD-26・UPD-33・DEL-05・REF-13 |
| C-07 | QR-REQ-003：Steering 3章 Backend行の「同一Djangoプロジェクト」の指定元が NFR-EN-01（Python 3.12）と誤記 → 受領Steering4章へ訂正 | project-ai-steering.md 5章 Repository Layout（受領Steering4章）、non_functional_requirements.md NFR-EN-01 |
| A-04 | （旧ASSUMPTION）BR-UC-004-009 の読み替え → C-05 で正本の文言を確定仕様と一致させたため RESOLVED | 同上（C-05） |

### 2.2 ASSUMPTION

| ID | 仮定 | 理由 | 影響 | 確認先 |
|---|---|---|---|---|
| A-01 | SCR-901（エラー）は個別の親FRを持たず、全機能共通のエラー表示先（ERR-03・ERR-06・ERR-08、MSG-03、UI-18）とする | 特定FRの起動契機・出力ではなく、CMN-03/CMN-18等の全機能共通の表示先として定義されているため | 画面→FRの逆引きでSCR-901はFRに紐付かない。実装は全FRの共通エラー表示として扱う | 人レビュー（ISSUE-REVIEW-001） |
| A-02 | DR・SCRの関連FRは、機能要件6章で当該データ／画面を登録・更新・参照・起動・表示すると明記されたFRに限定した | テンプレートが語句一致での関連付けを禁じているため | 関連FR欄は追跡用であり、要求内容・合否条件は変えない | 人レビュー（ISSUE-REVIEW-001） |
| A-03 | FR-003（ログアウト）・FR-004（ログイン利用者情報照会）は特定画面の親FRとせず、共通表示 UI-05・UI-06・UI-20 で提供する | 画面要件2章で全画面共通の表示・操作として定義されているため | 画面一覧の親FRに現れないが、UC-002 と AC で検証対象 | 人レビュー（ISSUE-REVIEW-001） |

A-04（BR-UC-004-009 の読み替え）は C-05 により RESOLVED とし、ASSUMPTION から除いた（2.1 参照）。
A-02 の基準は C-06 で「機能要件6章・データ要件9章で当該データを登録・更新・削除・参照・判定・表示すると明記されたFR」として全DRへ一律に適用した。各FRの認証・権限判定（全機能共通。PRM-01）と、注文への複写値の表示（FR-033・FR-042。REF-13）は関連FRに含めない。

### 2.3 BLOCKED

なし。重要な振る舞い・権限・合否条件・Scopeの未確定や矛盾は残っていない。
人レビュー未実施（requirements_quality_checklist.md 総合判定 BLOCKED）は記録として保持しており、本比較実験の追加人承認Gateではない（配布説明・チェックリスト1.2）。

## 3. Implementationへの引継ぎ

### 3.1 「設計で決定」（実装担当に委ねる方式選択。要求の確認は不要）

| 事項 | 確定済みの業務条件 | 影響対象 | 出典 |
|---|---|---|---|
| 決済MOCKの呼出し方式（IFR-001 方式）と認証方式（IF-01-SEC-01） | 本システム内の同期呼出し、1秒以内応答、応答待ち上限10秒、自動再送なし、外部接続なし、承認時 MOCK-＋英数字16桁 | FR-031、IFR-001、DR-013、NFR-PF-02、NFR-EN-05 | external_interface_requirements.md 4章・5.1、provided-project-constraints.md 2.5 |
| コード値の物理値（CD-01〜CD-05、CD-07、CD-08） | 表示名・意味・遷移は確定。受領済みの表現（buyer／admin、approved／declined／error、login_failure、initial_data_load 等）と整合させる | DR-001、DR-008、DR-010、DR-013、DR-015、FR-002、FR-031、FR-060 | data_requirements.md 4章、provided-project-constraints.md 2.2〜2.3 |
| 決済記録・注文状態履歴・監査ログの1件ごとの識別方法 | 利用者が指定する識別子を持たない | DR-013、DR-014、DR-015 | data_requirements.md 3.13〜3.15 |
| 初期データ定義ファイルの記載形式 | 文字コードは NFR-EN-04（UTF-8）、解釈不能は E-060-03、配置は app/seed/、実行コマンドは受領済み | FR-060、NFR-OM-04、UC-013 | functional_requirements.md 6.26、provided-project-constraints.md 2.4 |
| Web APIのエンドポイント、未記載のAPIエラーコード、エラー応答の context 詳細 | REST/JSON、/api・/api/admin、エラー応答形式、ページング形式、HTTPステータス対応、成功ステータスは受領済み | FR-001〜FR-060、ERR-01〜ERR-08、CMN-35 | provided-project-constraints.md 2.1 |
| 画面デザイン詳細・部品配置 | 表示項目・操作・遷移・メッセージ・UI-44 は確定 | SCR-001〜SCR-901 | ui_report_requirements.md 1.3 |
| app/ 内部のモジュール分割・依存方向 | 単一Djangoプロジェクト、画面とAPIは同一業務ルール | 全FR | project-ai-steering.md 4・5章 |

### 3.2 未決事項（いずれも非BLOCKED。今回の実装・試験の開始条件にしない）

| 未決ID | 内容 | 影響対象 | 確認先 |
|---|---|---|---|
| BOQ-01〜BOQ-04、BOQ-06、BOQ-07 | 実決済への切替、返金手順詳細、退会・個人情報削除、実店舗在庫連携、後続対象外事項の時期、在庫補充反映 | 後続フェーズ。本リリースの業務は確定済み | EC事業責任者（取締役）、EC運営担当 |
| FOQ-01 | 稼働後の在庫補充の反映手段 | OOS-03、FCN-04、FR-060（本リリースの実装に影響なし） | EC事業責任者（取締役） |
| NOQ-01〜NOQ-07、OQ-PJ-001〜OQ-PJ-003 | 本番基盤、監視ツール、時間外体制、証明書、実決済、大量アクセス対策、版更新、本番HTTPS終端 | ENV-02の運用時測定項目（本比較実験はENV-01） | システム運用担当、EC事業責任者 |
| DOQ-01〜DOQ-03 | 退会・削除請求時の個人情報、訂正手順、保存期間の起算日 | DR-001、DR-010〜DR-014（本リリースの実装に影響なし） | EC運営担当、システム運用担当 |
| XOQ-01〜XOQ-06 | 実決済サービス接続時の条件 | IFR-001（本リリースはMOCK） | EC事業責任者、システム運用担当 |
| SOQ-01〜SOQ-05 | スマートフォン画面、実決済後の支払画面、帳票、通知メール、会員情報変更画面 | 後続フェーズ（本リリースの要件に影響なし） | EC運営担当 |
| ISSUE-REVIEW-001 | 人レビュー未実施（A-01〜A-03 の確認を含む。Quality Review QR-REQ-004 と同一事項で、変更対象外・PASSにしない） | 全要件成果物の品質保証 | Reviewer未定（本比較実験の追加Gateではない） |

## 4. Result Contract

```yaml
status: SUCCESS
artifacts:
  - reports/requirements/input-mapping.md
  - reports/requirements/requirements-validation.md
  - reports/requirements/content-preservation.json
  - reports/requirements/requirements-result.md
  - docs/requirements/data_requirements.md
  - docs/requirements/use-cases/UC-004.md
  - docs/requirements/ui_report_requirements.md
  - docs/requirements/expected-fr.txt
  - docs/requirements/requirements_quality_checklist.md
  - .github/project-context/project-ai-steering.md
functional_requirements:
  created: []
  updated: []
  deleted: []
non_functional_requirements:
  created: []
  updated: []
  deleted: []
assumptions:
  - description: SCR-901は個別の親FRを持たない全機能共通のエラー表示先とする
    reason: ERR-03/ERR-06/ERR-08・MSG-03・UI-18で全機能共通として定義されている
    impact: 画面→FR逆引きでSCR-901はFRに紐付かない。要求・ACは不変
  - description: DR/SCRの関連FRは機能要件6章に登録・更新・参照・起動・表示が明記されたFRに限定した
    reason: テンプレートが語句一致による関連付けを禁じている
    impact: 追跡用の記載のみ。要求内容・合否条件は不変
  - description: FR-003/FR-004は共通表示UI-05/UI-06/UI-20で提供し、画面一覧の親FRとしない
    reason: 画面要件2章で全画面共通の操作・表示として定義されている
    impact: UC-002とACで検証される。画面一覧の親FRには現れない
open_issues:
  - description: BOQ-01〜04・06・07、FOQ-01、NOQ-01〜07、OQ-PJ-001〜003、DOQ-01〜03、XOQ-01〜06、SOQ-01〜05（後続フェーズ・本番運用の事項）
    impact: 本リリースの実装・試験には影響しない（各正本に明記）。非BLOCKED
  - description: ISSUE-REVIEW-001 人レビュー未実施（仕様品質チェックリストはBLOCKEDのまま保持。Quality Review QR-REQ-004と同一事項）
    impact: 人による品質保証は未実施。本比較実験の追加人承認Gateではない
change_requests:
  - target: .github/project-context/project-ai-steering.md 2.2 Glossary行（起動ファイル）
    current: 用語定義（TERM-001〜TERM-053）
    proposal: 用語定義（TERM-001〜TERM-057。TERM-042・TERM-047は廃止済みで欠番）
    reason: 用語集の実体と不一致の参照範囲を訂正（前提・制約の内容変更なし）。Steeringは本工程の出力先のため適用済み。親が不採用とする場合は当該1行と版を戻す
validation:
  structure: PASS
  consistency: PASS
  functional_requirements: PASS
  non_functional_requirements: PASS
summary: >
  入力26件を照合しinput-mapping.mdを生成。DR主行の関連FR、SCR主行の親FR、Steeringの用語範囲、
  expected-frコメントの旧IDの4件の不整合を最小修正した（数値・Actor・UC/AC・ID不変）。
  追補：Quality ReviewのLOW指摘QR-REQ-001〜003に対応し、DR-008発生源欄とBR-UC-004-009の
  カート作成条件を確定仕様と同じ範囲へ明確化（A-04をRESOLVED）、DR-001〜DR-014の関連FRを補記、
  Steering 3章Backend行の指定元を受領Steering4章へ訂正した。QR-REQ-004（人レビュー未実施）は変更せずBLOCKED保持。
  構造検証は6回とも終了コード0。BLOCKEDなし。
input_mapping: reports/requirements/input-mapping.md
requirements_index: docs/requirements/requirements.md
source_artifacts:
  - docs/requirements/requirements.md
  - docs/requirements/business_requirements.md
  - docs/requirements/functional_requirements.md
  - docs/requirements/non_functional_requirements.md
  - docs/requirements/data_requirements.md
  - docs/requirements/external_interface_requirements.md
  - docs/requirements/ui_report_requirements.md
  - docs/requirements/use-case-user-story-index.md
  - docs/requirements/use-cases/UC-001.md
  - docs/requirements/use-cases/UC-002.md
  - docs/requirements/use-cases/UC-003.md
  - docs/requirements/use-cases/UC-004.md
  - docs/requirements/use-cases/UC-005.md
  - docs/requirements/use-cases/UC-006.md
  - docs/requirements/use-cases/UC-007.md
  - docs/requirements/use-cases/UC-008.md
  - docs/requirements/use-cases/UC-009.md
  - docs/requirements/use-cases/UC-010.md
  - docs/requirements/use-cases/UC-011.md
  - docs/requirements/use-cases/UC-012.md
  - docs/requirements/use-cases/UC-013.md
  - docs/requirements/glossary.md
  - docs/requirements/requirements_quality_checklist.md
  - docs/requirements/expected-fr.txt
  - inputs/minicommerce/provided-project-constraints.md
project_ai_steering: .github/project-context/project-ai-steering.md
resolved:
  - C-01 DR-001〜DR-015の関連FRを追記
  - C-02 SCR-001〜SCR-901の親FRを追記（SCR-901は理由付きで個別FRなし）
  - C-03 Steeringの用語参照範囲を訂正
  - C-04 expected-fr.txtコメントの旧系列名FR-OUTをOOSへ訂正
  - R-05 2026-12-14改訂3点とUI-44の全文書整合を確認
  - C-05 QR-REQ-001 DR-008発生源欄・BR-UC-004-009のカート作成条件を確定仕様と一致（A-04をRESOLVED）
  - C-06 QR-REQ-002 DR-001〜DR-014の関連FRを再照合して補記
  - C-07 QR-REQ-003 Steering 3章Backend行の指定元を受領Steering4章へ訂正
validation_execution:
  command: python .github/skills/requirements/scripts/validate_requirements_structure.py
  exit_code: 0
  errors: []
expected_fr_file: docs/requirements/expected-fr.txt
expected_fr_target_count: 26
expected_fr_excluded_count: 0
```
