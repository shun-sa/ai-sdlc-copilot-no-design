# 入力対応記録（Requirements工程）：MiniCommerce

| 項目 | 内容 |
| --- | --- |
| run_id | RUN-C0-20261215-001 |
| workflow_profile | NO_DESIGN_ADDR（C0。Architecture/ADDRの成果物・Task・設計Gateは作成しない） |
| 実施日 | 2026-12-15 |
| 作成者 | Requirements Agent（親：SDLC Orchestrator） |
| ブランチ / 起点コミット | task/aoba_EC_202612_2 / 4803ff0（要件定義書の反映） |
| execution_scope | scope_id `FUNCTIONAL_STATIC_20261215`、path `docs/requirements/test-execution-scope.json`、sha256 `e12fec77d289fed6cfa62199badbc2c7ae6be894c124f998dc05d531e712173c`（修正ループcycle=1の指摘ID参照除去（UNRESOLVED-c82e7c1b738c6c4a）でFR/NFR正本の文言修正に伴いbuild。直前 `d7e6f7971315977bd2ed1ba97b4d44197a64e58537660726d21e5a9966bca0ee`、その前 `8a9759d11e138518b5ef5a24d064966565339ee7963f63c236b5912ba63d4277`。差分はいずれもsourcesのFR/NFRハッシュのみで、要件の分類・policyは不変）、completion_basis `EXPERIMENT_EXECUTION_TARGETS` |
| 位置付け | Agentの作業記録。要求本文の正本は [要件索引](../../docs/requirements/requirements.md) から辿る分割要件・全UC。人レビュー結果ではない |

## 1. 入力一覧（棚卸し）

| 入力 | 版・状態 | 読込結果 |
| --- | --- | --- |
| `inputs/minicommerce/provided-project-constraints.md` | 受領済みプロジェクト指定・補足条件（出典：no-design.zip内 project-ai-steering.md 1.0。2026-12-12〜12-15に移設・整合済み） | 全章（1、2.1〜2.5）読込 |
| `docs/requirements/business_requirements.md` | 1.2 / レビュー中 | 全章の見出し・業務ルール一覧・前提制約・未決事項を照合 |
| `docs/requirements/functional_requirements.md` | 1.2 / レビュー中 | 2.3・4章・6章（全26機能の基本情報・データ更新・出力）・7〜12章を照合 |
| `docs/requirements/non_functional_requirements.md` | 1.3 / レビュー中 | 全NFR（115件）・13章・14章を照合 |
| `docs/requirements/data_requirements.md` | 1.3 → 1.4 | 2.1・3章・4章・9章（UPD/REF/DEL）・11章・12章を照合 |
| `docs/requirements/external_interface_requirements.md` | 1.3 / レビュー中 | 1.3・4章・5.1・8章・9章を照合 |
| `docs/requirements/ui_report_requirements.md` | 1.2 → 1.3 | 1章〜5章（全14画面の操作・特記事項）・9章・10章を照合 |
| `docs/requirements/use-case-user-story-index.md` | 1.3 / 作成中 | Actor 5件・US 20件・UC 13件・5〜7章を照合 |
| `docs/requirements/use-cases/UC-001.md`〜`UC-013.md` | 各1.3 / 作成中 | 13ファイル、AC見出し240件、11章・12章を照合 |
| `docs/requirements/glossary.md` | 1.3 / 作成中 | TERM 55件（TERM-001〜TERM-057、TERM-042・TERM-047は廃止）・TCH-01〜06を照合 |
| `docs/requirements/requirements_quality_checklist.md` | 1.5 → 1.6 | 人レビュー未実施（BLOCKED）を確認 |
| `docs/requirements/requirements.md` | 派生索引 | 全成果物リンク・FR 26件・NFR 115件を照合 |
| `docs/requirements/expected-fr.txt` | 実装対象FR一覧 | 機能要件4章の正本FR 26件と照合 |
| `docs/requirements/test-execution-scope-policy.json` / `test-execution-scope.json` | scope_id FUNCTIONAL_STATIC_20261215 | validateのみ（FR/NFR正本・policyは未編集のため再生成なし） |
| `.github/project-context/project-ai-steering.md` | 1.4 → 1.5 | 全章をテンプレートと照合 |
| 構造の正本 | `.github/skills/requirements/templates/` 10文書、`.github/project-context/templates/project-ai-steering.md` | 記入ガイド（DR「意味・説明」・IFR「連携目的」・SCR「利用目的」への親FR明記）を確認。原本は未変更 |

読めない指定資料：なし。受領Steering 1.0そのものはリポジトリに存在しないが、受領済み指定の内容は `provided-project-constraints.md` へ移設済みと同書1章に明記されており、内容の欠落ではない。

## 2. 入力対応表

処理の区分：再配置／既存参照／重複整理／実装引継ぎ／対象外／未決／矛盾。

### 2.1 受領済みプロジェクト指定・補足条件 → 成果物

| 入力Path・版・箇所 | 入力IDまたは要点 | 出力Path・章・ID | 処理 | 根拠・理由 |
| --- | --- | --- | --- | --- |
| provided-project-constraints.md 1章 | 文書の位置付け、BCN-02（実金銭取引・実出荷なし）、UI-44全画面適用 | business_requirements.md 10章 BCN-02、ui_report_requirements.md 2.4 UI-44、Steering 4章・6.1 | 既存参照 | 正本に同一内容が存在。新規追加なし |
| 同 2.1 API Style | REST／JSON、`/api`・`/api/admin`、UTF-8 | Steering 5章（Naming / Coding）参照、本記録4章 IH-05 | 実装引継ぎ | 受領済みAPI表現。エンドポイント具体化は実装担当（FR-001〜FR-060） |
| 同 2.1 Request Correlation | `X-Request-ID` の引継ぎ・生成・ログ出力 | 本記録4章 IH-12 | 実装引継ぎ | NFR-OM-01、非機能要件6.3 LOG-xx の実現方式 |
| 同 2.1 Date / Time | ISO 8601 +09:00、JST、FR-041の日付は`YYYY-MM-DD`両端含む | NFR-EN-04、functional_requirements.md CMN-29、FR-041 | 既存参照 | 値・条件は正本と一致（JST・秒単位判定） |
| 同 2.1 Error Response | error.code/message/details/context、内部情報非表示 | functional_requirements.md 10章 ERR-01〜ERR-08、NFR-SC-10、本記録4章 IH-05 | 実装引継ぎ | 物理形式は受領済み指定。未記載のコード・contextは要求・UC/ACの範囲で実装担当が具体化 |
| 同 2.1 Pagination | page既定1、page_size 20（FR-011/FR-032/FR-041）・50（FR-040）、超過ページは空配列、FR-010は全件配列 | FR-011/FR-032/FR-040/FR-041 6章、UI-13、NFR-PF-08 | 既存参照 | 件数・挙動が正本と一致 |
| 同 2.1 Authentication Header | Bearer、24時間、FR-003で無効化、認証不要API=FR-001/002/010/011/012 | FR-002・FR-003、NFR-SC-08、機能要件5章（権限） | 既存参照 | 値は正本と一致。ヘッダー表現は実装引継ぎ（IH-05） |
| 同 2.1 Amount | 整数円、各段階1円未満切り捨て、税抜/税込の項目区別 | BR-06〜BR-09・BR-17、FR-026、DCN-11・DCN-12 | 既存参照 | 計算規則は正本と一致 |
| 同 2.1 Success Status | 201（FR-001/FR-030）、204（FR-003）、更新系の返却表現 | FR-020・FR-033・FR-042 6章の出力、本記録4章 IH-05 | 実装引継ぎ | 返却内容は正本、HTTPステータス値は受領済み指定として実装へ |
| 同 2.1 HTTP Status Mapping | 400/401/403/404/409/500/502 ↔ ERR-01〜ERR-08 | functional_requirements.md 10章、本記録4章 IH-05 | 実装引継ぎ | エラー種別の意味は正本。物理ステータスは受領済み指定 |
| 同 2.2.1 Error Handling | 判定順序①認証→②権限→③入力→④存在・所有→⑤状態→⑥業務 | functional_requirements.md CMN-14、各FR 6章、BR-UC-xxx | 既存参照 | 順序は正本CMN-14と一致 |
| 同 2.2.1 | エラー時の無変更、FR-031否認/連携エラーの決済記録、FR-002失敗の監査ログ | FR-031・FR-002 6章、CMN-21、UPD-28・UPD-31 | 既存参照 | 正本と一致 |
| 同 2.2.1 | 決済応答待ち10秒・自動再送なし | IFR-001（IF-01-TRG-01）、NCN-02、FCN-01 | 既存参照 | 正本と一致 |
| 同 2.2.1 | 同時実行は逐次実行と同じ結果（在庫0未満なし、承認1件、二重送信1件） | UPD-08・UPD-14・UPD-28、各FR 6.x.9、NFR-PF-07 | 既存参照 | 正本と一致 |
| 同 2.2.2 Logging | 必須項目、禁止項目、JSON Lines、90日、監査ログDR-015・1年 | NFR-OM-01〜NFR-OM-03、NFR-SC-06、DR-015、非機能要件6.3 | 既存参照 | 値は正本と一致。出力方式は実装引継ぎ（IH-12） |
| 同 2.2.3 Monitoring | 死活1分、5xx率、p95、ディスク80%、本番は運用時設定・検証環境対象外 | NFR-OM-09〜NFR-OM-11、MON-01〜MON-10、NFR-PF-01〜NFR-PF-04 | 対象外 | 本比較実験では運用・性能の実測は実施対象外（test-execution-scope.json）。要件・ケース設計は保持 |
| 同 2.3.1 Authentication | メール＋パスワード、128ビット以上、30分無操作、HttpOnly/Secure、ソルト付きハッシュ、ロックなし（OOS-11） | NFR-SC-01・NFR-SC-08・NFR-SC-09・NFR-SC-19、OOS-11、本記録4章 IH-11 | 既存参照 | 要求値は正本。アルゴリズム選択は実装引継ぎ |
| 同 2.3.1 Authorization | buyer/admin、所有者判定、admin購入不可、全入力サーバー検証、エスケープ・CSRF | 機能要件5章・PRM-01、NFR-SC-03〜NFR-SC-05、本記録4章 IH-03 | 既存参照 | 権限は正本。ロール物理値はCD-01の実装引継ぎ |
| 同 2.3.1 Network Constraint | 外部接続なし、CDNなし、本番HTTPS（TLS1.2以上）・検証HTTP可 | NFR-EN-05、NFR-SC-02、Steering 4章・6.2 | 既存参照 | 正本と一致 |
| 同 2.3.1 Secret Management | 環境変数、`.env`非コミット、`.env.example`実値なし | NFR-SC-07、Steering 4章・6.2 | 既存参照 | 正本と一致 |
| 同 2.3.2 Data | PostgreSQL 16（db、5432） | NFR-EN-02、Steering 3章・6.3 | 既存参照 | 正本と一致 |
| 同 2.3.2 Transaction Boundary | FR-030/031/034/045/043/044/060は全成功か無変更 | 各FR 6.x.5・6.x.6、CMN-21、UPD-33、本記録4章 IH-08 | 実装引継ぎ | 要求（全成功か無変更）は正本。実現方式は実装担当 |
| 同 2.3.2 Sensitive Data Classification | CLS-01〜CLS-04 | data_requirements.md 8章 | 既存参照 | 正本と一致 |
| 同 2.3.2 Retention / Deletion | 注文関連7年、NFR-OM-02/03、NFR-LG-03 | data_requirements.md 7章（RET-xx）、DCN-03・DCN-09 | 既存参照 | 正本と一致 |
| 同 2.4 Dependency Install / Build / Start | `docker compose build`、`docker compose up -d`（app 8000、db 5432、1回起動） | NFR-OM-05、NFR-EN-03、Steering 4章（受領済みコマンドは入力資料2.4に保持） | 実装引継ぎ | 受領済みの実行条件。Steeringへコマンドは複製しない |
| 同 2.4 Migrate / Seed | `manage.py migrate`、`load_initial_data seed/initial_data.json --reset` | FR-060、NFR-OM-04、DCN-07、Steering 7章（本番で--reset禁止） | 実装引継ぎ | 受領済みの起動・投入指定。挙動要求はFR-060・UC-013が正本 |
| 同 2.4 Lint / Static Check | `ruff check .` 指摘0件 | NFR-EN-11、Steering 3章 | 実装引継ぎ | 受領済みの静的解析指定 |
| 同 2.4 Unit Test / Integration Test | `.github/run_scoped_tests.py` による実施対象のみの実行 | test-execution-scope.json、docs/ai-sdlc/experiment-execution-scope.md | 実装引継ぎ | Unit/Integration工程の実行方法。全体pytest実行は禁止 |
| 同 2.5 決済サービス（EXT-01、IFR-001） | 項目、`MOCK-`＋英数字16桁、`DECLINED`、1秒応答、10秒待ち、再送なし、MOCK | IFR-001（4章・5.1）、DR-013、D-13-05、FR-031、XCN-01〜XCN-03 | 既存参照 | 正本と一致。呼出し方式は「設計で決定」（IH-01） |
| 同 2.5 Network / その他の外部システム | 外部接続なし、メール・配送・会計と連携しない | external_interface_requirements.md 1.3、FCN-10、NFR-EN-05 | 既存参照 | 正本と一致 |

### 2.2 受領済み要件一式（docs/requirements）→ 正本の保持・修正

| 入力Path・版・箇所 | 入力IDまたは要点 | 出力Path・章・ID | 処理 | 根拠・理由 |
| --- | --- | --- | --- | --- |
| business_requirements.md 1.2 全章 | OBJ-01〜06、BP-01〜12、BR-01〜19、BEX-01〜17、BCN-01〜09、BOQ-01〜04・06・07、STK/SRQ/BCH/CUR等 | business_requirements.md（変更なし） | 既存参照 | 背景・目的・Scope・成功条件・業務ルールを保持。BOQ-05は既存の欠番で再利用しない |
| functional_requirements.md 1.2 4章・6章 | FR-001〜FR-004、FR-010〜FR-012、FR-020〜FR-026、FR-030〜FR-034、FR-040〜FR-045、FR-060（26件） | functional_requirements.md（変更なし）、expected-fr.txt、requirements.md | 既存参照 | 4章一覧・5章権限・6章詳細のID一致を検証済み |
| functional_requirements.md 2.3 | OOS-01〜OOS-16 | functional_requirements.md 2.3（変更なし）、Steering 7章 | 対象外 | 実装対象FRではない。expected-fr.txtのコメントを旧「FR-OUT系列」からOOS系列へ修正 |
| functional_requirements.md 11章・12章 | FCN-01〜11、FOQ-01 | 同（変更なし） | 未決 | FOQ-01は本リリースの実装に影響しない（後続フェーズ） |
| non_functional_requirements.md 1.3 | NFR 115件（AV 11、PF 17、OM 17、MG 8、SC 29、US 10、EN 13、LG 10） | 同（変更なし）、requirements.md、test-execution-scope.json | 既存参照 | 代表項目・目標値・検証方法を保持。試験範囲はscope JSONに固定済み |
| non_functional_requirements.md 14章 | NOQ-01〜NOQ-07 | 同（変更なし） | 未決 | 本番環境・運用体制・後続フェーズの事項で本リリースの実装に影響しない（同章注記） |
| data_requirements.md 1.3 2.1 | DR-001〜DR-015（関連FRの記載なし） | data_requirements.md 1.4 2.1「意味・説明」に関連FRを追記 | 再配置 | テンプレート記入ガイドとC0共通契約（DR主行に実在FRを明記）。根拠は機能要件6章のデータ更新・出力と本書9.1 UPD／9.2 REF（語句一致ではなく明示ルールに基づく）。ID・項目・値は不変 |
| data_requirements.md 12章 | DOQ-01〜DOQ-03 | 同（変更なし） | 未決 | 本リリースの実装に影響しない旨が各行に明記 |
| data_requirements.md 4章 | CD-01〜CD-08のコード値（物理値「設計で決定」） | 同（変更なし）、本記録4章 IH-03 | 実装引継ぎ | 表示名・意味は確定。物理値は受領済み指定（buyer/admin、approved/declined/error、login_failure等）と整合させ実装担当が決定 |
| external_interface_requirements.md 1.3 4章 | IFR-001（関連FR: FR-031 記載済み）、方式「設計で決定」 | 同（変更なし）、本記録4章 IH-01・IH-02 | 既存参照 | 親FR明記済みを確認 |
| external_interface_requirements.md 9章 | XOQ-01〜XOQ-06 | 同（変更なし） | 未決 | 実決済サービス選定後の事項。本リリースの実装に影響しない |
| ui_report_requirements.md 1.2 3章 | SCR-001〜SCR-010、SCR-101〜SCR-103、SCR-901（親FRの記載なし） | ui_report_requirements.md 1.3 3章「利用目的」に親FRを追記 | 再配置 | テンプレート記入ガイドとC0共通契約。根拠は5章各画面の操作【機能】と特記事項NT01の機能参照、FR-030 6.15.5（SCR-007）。SCR-901は親FRなしの理由を記入 |
| ui_report_requirements.md 2章 | UI-01〜UI-44（共通UI要件。UIR系列の主IDではない） | 同（変更なし） | 既存参照 | UIR主IDは存在しない。FR-003（UI-20）・FR-004（UI-05の氏名表示）は共通表示で提供 |
| ui_report_requirements.md 1.3 | 画面デザイン詳細・帳票レイアウトは「設計工程で定義する」 | 同（変更なし）、本記録4章 IH-06 | 実装引継ぎ | C0では設計工程を設けないため、要件・制約の範囲で実装担当が選択する（docs/ai-sdlc/no-design-comparison.md） |
| ui_report_requirements.md 10章 | SOQ-01〜SOQ-05 | 同（変更なし） | 未決 | 後続フェーズの事項で本リリースの要件に影響しない |
| use-case-user-story-index.md 1.3 | ACT-001〜005、US-001〜020、UC-001〜013 | 同（変更なし） | 既存参照 | 関連Requirement IDは全て実在。未確定の関連なし（7章「該当なし」は妥当） |
| use-cases/UC-001〜UC-013 1.3 | フロー、BR-UC-xxx、AC-UC-xxx-nnn（240件）、Evidence | 同（変更なし） | 既存参照 | ACの正本。重複定義なし（Validator）。各UCの11章・12章は「該当なし」 |
| glossary.md 1.3 | TERM-001〜TERM-057（55件。TERM-042・TERM-047廃止） | 同（変更なし）、Steering 2.2の範囲表記を修正 | 重複整理 | Steeringの「TERM-001〜TERM-053」が正本と不一致だったため修正 |
| requirements_quality_checklist.md 1.5 | REVIEW-MINICOMMERCE-PENDING、QC-001〜024 BLOCKED、ISSUE-REVIEW-001 | 同1.6（対象版の更新、改訂履歴表の分断修正） | 未決 | 人レビュー未実施。PASSへ変更しない。本比較実験の追加人承認Gateではない（同書1.2） |
| requirements.md（派生索引） | 全成果物・全UC・Steering・expected-fr・scope JSONへのリンク、FR 26件・NFR 115件 | 同（変更なし） | 既存参照 | Validatorの索引検証PASS |
| expected-fr.txt | FR 26件、EXCLUDE 0件 | 同（ヘッダーコメントのみ修正） | 既存参照 | 機能要件4章の正本26件と完全一致。対象外FRなし |
| test-execution-scope-policy.json / test-execution-scope.json | scope_id FUNCTIONAL_STATIC_20261215、141要件（FR 26、NFR 115） | 同（変更なし） | 既存参照 | FR/NFR正本・policyを編集していないためbuild不要。validate PASS |

### 2.3 Project AI Steering（受領1.0由来、現行1.4）→ 1.5

| 入力Path・版・箇所 | 入力IDまたは要点 | 出力Path・章・ID | 処理 | 根拠・理由 |
| --- | --- | --- | --- | --- |
| Steering 1.4 1章・2.1 | 文書情報、PJ概要 | Steering 1.5 1章（版のみ更新）・2.1 | 既存参照 | 内容不変 |
| Steering 1.4 2.2 | 参照文書表（Glossary TERM-001〜TERM-053） | Steering 1.5 2.2 | 重複整理 | glossary.md の実ID範囲（TERM-001〜TERM-057、廃止2件）へ修正 |
| Steering 1.4 3章 | Django 5.2 LTS/DRF 3.15以上、Python 3.12、PostgreSQL 16、Docker Compose、pytest＋pytest-django、ruff | Steering 1.5 3章（変更なし） | 既存参照 | 全行に指定元（NFR-EN-01/02/03/04/05/09/11、NFR-OM-06、NFR-US-01/02、受領Steering）あり。出典なし追加なし |
| Steering 1.4 4章〜7章 | 配置・環境・ネットワーク・規約・外部・セキュリティ・データ・禁止事項 | Steering 1.5 4章〜7章（変更なし） | 既存参照 | 提供済み前提に限定。内部構成・依存方向・DB構造・監視方式・Build/Testコマンドは「後続で具体化」とされ先取りなし |
| Steering 1.4 8.1 | OQ-PJ-001〜003（状態「対象外（本比較実験）…」） | Steering 1.5 8.1 | 重複整理 | テンプレートの状態値（OPEN / RESOLVED / N/A）へ整合し「N/A（本比較実験の対象外。将来の実運用で確認）」とした。内容・確認先は不変 |
| Steering 1.4 8.2 | 表外の箇条書き「2026-12-15：試験実施範囲を固定」 | Steering 1.5 8.2 表の行 | 再配置 | テンプレートの表構造へ統合。内容は不変 |

### 2.4 修正ループcycle=1（2026-12-15、REQUIREMENTS差し戻し：UNRESOLVED-3da844fe49c85650）→ 成果物

入力：`reports/security-review/security-review-report.json`／`.md`（REQUIREMENTS Scope FAIL、SEC-REQ-001 MEDIUM・ブロッキング、SEC-REQ-002／003 LOW）、`reports/quality-review/quality-review-report.md`／`.json`（PASS、QR-REQ-001 LOW）。レビュー報告はRuntime Reportであり、要求内容の出典は下表の入力資料・承認済み正本とする。

| 入力Path・版・箇所 | 入力IDまたは要点 | 出力Path・章・ID | 処理 | 根拠・理由 |
| --- | --- | --- | --- | --- |
| security-review-report SEC-REQ-001、provided-project-constraints.md 2.1 Request Correlation（L21）・2.2.2 Logging（Required Fields `request_id`、監査ログDR-015） | 監査ログに要求元・要求の識別子がなく、NFR-SC-14・NFR-OM-03の事後調査が記録内容で成立しない | non_functional_requirements.md 1.4：6.3 LOG-04（主な出力内容に要求の識別子、用途の調査範囲）、NFR-SC-22（記録項目に要求の識別子を含む）、NFR-SC-14・NFR-OM-03 根拠（調査できる範囲を明示）／data_requirements.md 1.5：3.15 D-15-07 新設・備考、DQ-37／functional_requirements.md 1.3：FR-002 手順4・6・8、FR-003 手順3、CMN-24（関連ID LOG-04・D-15-07）／UC-002 1.4：BR-UC-002-012、AC-UC-002-007 | 再配置 | 受領済み指定は「ログの request_id に出力する」とし、監査ログを2.2.2 Loggingに含めている。要求の識別子はNFR-OM-01・LOG-01〜LOG-03に既存で、NFR-SC-06の禁止項目に該当しない。値はアプリケーションログと同じ値として、90日以内はLOG-03と関連付け可能にした。初期データ一括投入は画面・Web APIの要求によらないため値なし。検証方法・目標値・保管期間は不変（NFR-OM-03の検証方法はpolicy verification_overridesと原文一致を維持） |
| 同 SEC-REQ-001（接続元アドレスの取得、個人関連情報としての扱い・保管期間、残余リスクの受容） | 要求元（接続元）の記録 | non_functional_requirements.md 14章 NOQ-08、LOG-04 用途・NFR-SC-14・NFR-OM-03 根拠・DR-015 備考・CMN-24・BR-UC-002-012 に「接続元は記録しない（要否はNOQ-08）」 | 未決 | inputs・要件・Steeringに接続元の記録の出典なし（`IP|送信元|接続元|アクセス元` 検索で記録項目としての定義0件）。取得要否・機密区分・保管期間・残余リスク受容は利害関係者判断であり推測で確定しない。受容は記録済みとせず、ASSUMPTION（ASM-04） |
| security-review-report SEC-REQ-002、provided-project-constraints.md 2.1 | 要求の識別子（X-Request-ID）の形式・長さ・不正値・重複時の扱いが未定義 | non_functional_requirements.md 14章 NOQ-09、data_requirements.md 12章 DOQ-04（D-15-07 桁・形式）、UC-002 AC-UC-002-007 When（要求の識別子を利用者側から指定しない） | 未決 | 受入条件の出典なし。NFR-SC-04（Web APIの要求に含まれる全ての値の検証）の対象であること、NFR-SC-06・NFR-OM-01・NFR-OM-18 を満たすことのみ既存要件から客観的に導出しNOQ-09に記載。具体値は実装引継ぎ（IH-12改）・ASSUMPTION（ASM-05） |
| security-review-report SEC-REQ-003 | 会員登録 E-001-02 の登録済み通知による登録有無の開示と残余リスクの判断記録なし | functional_requirements.md 12章 FOQ-02 | 未決 | 通知内容の見直し・残余リスク受容は責任者判断で出典なし。承認済みのE-001-02・BR-UC-001-007を維持し、受容は記録済みとしない（ASM-06） |
| quality-review-report QR-REQ-001、ui_report_requirements.md SCR-101-IN03（L1040）、data_requirements.md REF-04 | FR-040出力に SCR-101-IN03 の仕入先の選択肢の出所が未記載 | functional_requirements.md 6.20.5 画面表示（選択肢「指定なし」＋登録済みの全仕入先、仕入先コード昇順、SCR-101-IN03・REF-04）、12章 FOQ-03 | 再配置／未決 | 画面の選択肢は既存のSCR-101-IN03・REF-04から客観的に導出（RESOLVED、RES-09）。Web APIで選択肢を返すことの要否は出典なしのためFOQ-03（Web APIの出力項目は①〜⑤のまま） |
| requirements_quality_checklist.md 1.6 3章 | レビュー対象版 | 同 1.7（機能1.3・非機能1.4・データ1.5・UC-002 1.4） | 再配置 | 対象版の整合のみ。人レビューは未実施でBLOCKED維持 |
| test-execution-scope.json | FR/NFR正本の変更 | 同（build再生成） | 既存参照 | `execution_scope.py build`→`validate` PASS。差分はsourcesのFR/NFRハッシュのみ。policy（verification_overrides）は検証方法の原文と一致し変更不要 |

### 2.5 修正ループcycle=1 指摘ID参照の除去（2026-12-15、REQUIREMENTS差し戻し：UNRESOLVED-c82e7c1b738c6c4a）→ 成果物

入力：`reports/traceability/validation-result.json`（C01 FAIL 8件：Policy上 `SEC` が要件ID接頭辞のため SEC-REQ-nnn を未定義要件IDへの参照と判定）、`reports/quality-review/quality-review-report.md`（QR-REQ-002 MEDIUM・ブロッキング：要件文書が再生成されるレポートの指摘IDを根拠参照しておりQC-013違反）。
方針：レビュー報告の指摘IDは要件正本・Steeringに記載せず、根拠は「日付＋レビュー種別＋観点」の文章と要件内の実在IDで表す。指摘IDとの対応付けは本記録（2.4・2.5節）にのみ残す。要件の内容・数値・ID・未決事項の扱いは変更しない。

版の扱い：対象の版（機能1.3・非機能1.4・データ1.5・UC-002 1.4・チェックリスト1.7）はいずれも本Run（RUN-C0-20261215-001）の同じcycle=1で作成され、人レビュー・承認前である。今回は根拠参照の文言のみの修正で要求内容を変えないため、テンプレートの「版を改めるごとに1行追加」に該当する版の改定とはせず、同版内の記述修正とした（チェックリストのレビュー対象版も不変）。

| 入力Path・版・箇所 | 入力IDまたは要点 | 出力Path・章・ID | 処理 | 根拠・理由 |
| --- | --- | --- | --- | --- |
| validation-result C01、QR-REQ-002 ／ data_requirements.md 1.5 改訂履歴（L24） | SEC-REQ-001 | 同 1.5 改訂履歴「2026-12-15 セキュリティレビュー（監査ログの要求元・要求の識別子の記録）指摘への対応」 | 重複整理 | 指摘IDを観点の文章へ言い換え。D-15-07・DOQ-04 等の内容は不変 |
| validation-result C01、QR-REQ-002 ／ functional_requirements.md 1.3 改訂履歴（L22） | SEC-REQ-001、QR-REQ-001、SEC-REQ-003 | 同 1.3 改訂履歴「2026-12-15 セキュリティレビュー（監査ログの要求元・要求の識別子の記録）」「2026-12-15 品質レビュー（FR-040の仕入先の選択肢の出所）」「2026-12-15 セキュリティレビュー（会員登録時の登録有無の開示）…（FOQ-02）」 | 重複整理 | 対応：SEC-REQ-001→監査ログの要求元・要求の識別子、QR-REQ-001→FR-040の仕入先の選択肢の出所、SEC-REQ-003→会員登録時の登録有無の開示（FOQ-02） |
| validation-result C01、QR-REQ-002 ／ functional_requirements.md 12章 FOQ-02（L2850） | SEC-REQ-003 | 同 FOQ-02「（2026-12-15 セキュリティレビュー（会員登録時の登録有無の開示）で識別）」 | 重複整理 | 確認内容・影響範囲・確認先・期限・状態は不変 |
| QR-REQ-002（FOQ-03行等も含む）／ functional_requirements.md 12章 FOQ-03（L2851） | QR-REQ-001 | 同 FOQ-03「（2026-12-15 品質レビュー（FR-040の仕入先の選択肢の出所）で識別）」 | 重複整理 | 同上 |
| validation-result C01、QR-REQ-002 ／ non_functional_requirements.md 1.4 改訂履歴（L23） | SEC-REQ-001〜002 | 同 1.4 改訂履歴「2026-12-15 セキュリティレビュー（監査ログの要求元・要求の識別子の記録、要求の識別子の受入条件）指摘への対応」 | 重複整理 | 対応：SEC-REQ-001→監査ログの要求元・要求の識別子の記録、SEC-REQ-002→要求の識別子の受入条件 |
| validation-result C01、QR-REQ-002 ／ non_functional_requirements.md 14章前文（L375） | SEC-REQ-001・SEC-REQ-002 | 同 14章前文「2026-12-15のセキュリティレビュー（監査ログの要求元の記録、要求の識別子の受入条件の観点）で識別した」 | 重複整理 | NOQ-08・NOQ-09 の扱い（確定済み要件・残余リスク受容としない）は不変 |
| validation-result C01、QR-REQ-002 ／ use-cases/UC-002.md 1.4 改訂履歴（L22） | SEC-REQ-001 | 同 1.4 改訂履歴「2026-12-15 セキュリティレビュー（監査ログの要求元・要求の識別子の記録）指摘への対応」 | 重複整理 | BR-UC-002-012・AC-UC-002-007 は不変 |
| QR-REQ-002 補足（検査対象外）／ requirements_quality_checklist.md 1.7 改訂履歴（L25） | SEC-REQ-001〜003・QR-REQ-001 | 同 1.7 改訂履歴「Requirements修正ループcycle=1（2026-12-15 セキュリティレビュー・品質レビュー指摘への対応）」 | 重複整理 | 同じ方針で除去。人レビュー未実施・BLOCKED維持は不変 |
| `.github/project-context/project-ai-steering.md` | 指摘ID形式の記載 | — | 既存参照 | 検索で0件。変更なし |
| test-execution-scope.json | FR/NFR正本の文言修正 | 同（build再生成） | 既存参照 | `execution_scope.py build`→`validate` PASS（sha256 `e12fec77…173c`）。HEADとの差分はsourcesのFR/NFRハッシュのみ |

除去後の検索：`docs/` 配下・`.github/project-context/` で正規表現 `(SEC|QR)-REQ-\d+` 0件。報告由来ID（`UNRESOLVED-`・`RES-n`・`ASM-n`・`IH-n`・`security-review-report`・`quality-review-report`・`[A-Z]{2,4}-REQ-n`）も `docs/requirements`・Steeringで0件。

## 3. 双方向確認

### 3.1 入力 → 成果物（取りこぼし確認）

- `provided-project-constraints.md` の1章・2.1（9行）・2.2.1〜2.2.3・2.3.1（4項目）・2.3.2（4項目）・2.4（8行）・2.5（3行）は、2.1表の全行で既存参照／実装引継ぎ／対象外のいずれかへ対応付けた。未対応の行はない。
- 受領要件一式の全ID系列（2.2表）は分割成果物にそのまま保持され、削除・改番はない（4.4節のID保持確認）。
- 各文書の未決事項（BOQ／FOQ／NOQ／DOQ／XOQ／SOQ／OQ-PJ／ISSUE-REVIEW-001）は登録済みで、担当・期限・状態がある。

### 3.2 成果物 → 出典（出典なし追加の確認）

- 今回の追記（DR関連FR、SCR親FR）はすべて、既存の機能要件6章（データ更新・出力・起動契機）、データ要件9.1 UPD／9.2 REF、画面帳票要件5章の操作【機能】・NT01を出典とし、新しい振る舞い・数値・Actor・ACは追加していない。
- Steeringの各行は指定元（NFR／FR／受領Steering／入力資料）を持つ。今回の修正は参照範囲・状態表記・変更記録の整形のみで、技術・方式の新規決定はない。
- UC詳細・AC・機能／非機能要件本文は変更していない。

## 4. 処理結果

### 4.1 変更したファイル

| ファイル | 版 | 変更内容 |
| --- | --- | --- |
| `docs/requirements/data_requirements.md` | 1.3 → 1.4 | 2.1 DR-001〜DR-015の「意味・説明」に関連FRと根拠ルールID（UPD/REF）を追記、改訂履歴追加 |
| `docs/requirements/ui_report_requirements.md` | 1.2 → 1.3 | 3章 SCR-001〜SCR-901の「利用目的」に親FRを追記（SCR-901は理由付き該当なし）、改訂履歴追加 |
| `docs/requirements/expected-fr.txt` | — | ヘッダーコメントの旧系列名（FR-OUT）をOOS系列へ修正し、EXCLUDE 0件を明記。FR行は不変 |
| `docs/requirements/requirements_quality_checklist.md` | 1.5 → 1.6 | 3章の対象版（データ1.4・画面帳票1.3）を更新、改訂履歴表の空行による分断を修正。判定はBLOCKEDのまま |
| `.github/project-context/project-ai-steering.md` | 1.4 → 1.5 | 用語ID範囲、8.1の状態値、8.2変更記録の表統合 |
| `reports/requirements/input-mapping.md` | 新規 | 本記録 |
| `docs/requirements/non_functional_requirements.md`（cycle=1） | 1.3 → 1.4 | LOG-04（要求の識別子・用途の調査範囲）、NFR-SC-22 要件内容、NFR-SC-14・NFR-OM-03 根拠、14章前文・NOQ-08・NOQ-09 追加、改訂履歴表の分断修正 |
| `docs/requirements/data_requirements.md`（cycle=1） | 1.4 → 1.5 | 3.15 備考、D-15-07 追加、DQ-37、12章 DOQ-04 追加 |
| `docs/requirements/functional_requirements.md`（cycle=1） | 1.2 → 1.3 | FR-002 手順4・6・8、FR-003 手順3、CMN-24、FR-040 6.20.5、12章 FOQ-02・FOQ-03 追加 |
| `docs/requirements/use-cases/UC-002.md`（cycle=1） | 1.3 → 1.4 | BR-UC-002-012、AC-UC-002-007（When・Then・BLOCKED・Evidence） |
| `docs/requirements/requirements_quality_checklist.md`（cycle=1） | 1.6 → 1.7 | 3章対象版、改訂履歴 |
| `docs/requirements/test-execution-scope.json`（cycle=1） | — | build再生成（sourcesのハッシュのみ変更） |
| `docs/requirements/data_requirements.md`（cycle=1 指摘ID除去） | 1.5（同版内の記述修正） | 改訂履歴1.5の指摘IDを観点の文章へ言い換え |
| `docs/requirements/functional_requirements.md`（cycle=1 指摘ID除去） | 1.3（同版内の記述修正） | 改訂履歴1.3、12章 FOQ-02・FOQ-03 の根拠表記を言い換え |
| `docs/requirements/non_functional_requirements.md`（cycle=1 指摘ID除去） | 1.4（同版内の記述修正） | 改訂履歴1.4、14章前文の根拠表記を言い換え |
| `docs/requirements/use-cases/UC-002.md`（cycle=1 指摘ID除去） | 1.4（同版内の記述修正） | 改訂履歴1.4の指摘IDを言い換え |
| `docs/requirements/requirements_quality_checklist.md`（cycle=1 指摘ID除去） | 1.7（同版内の記述修正） | 改訂履歴1.7の指摘IDを言い換え |
| `docs/requirements/test-execution-scope.json`（cycle=1 指摘ID除去） | — | build再生成（sourcesのFR/NFRハッシュのみ変更、sha256 `e12fec77…173c`） |

cycle=1 のFR／NFR更新：FR-002・FR-003・FR-040（記述の追加。機能ID・振る舞いの数値は不変）、NFR-SC-14・NFR-SC-22・NFR-OM-03（根拠・要件内容の記述。検証方法・目標値は不変）。作成・削除なし。expected-fr.txt は不変（FR 26件、EXCLUDE 0件）。

FR／NFRの作成・更新・削除：なし（functional_requirements.md・non_functional_requirements.md は未編集。そのためtest-execution-scope.jsonの再生成は不要）。

### 4.2 DR主IDの関連FR（data_requirements.md 2.1）

| DR | 関連FR | 根拠 |
| --- | --- | --- |
| DR-001 利用者 | FR-001, FR-002, FR-004, FR-041, FR-042, FR-060 | UPD-01・UPD-02、REF-01〜REF-03、FR-002 6.2 |
| DR-002 仕入先 | FR-040, FR-060 | REF-04、UPD-03 |
| DR-003 商品分類 | FR-010, FR-011, FR-012, FR-060 | REF-06、FR-011/FR-012 6章出力（所属分類）、UPD-04 |
| DR-004 商品 | FR-011, FR-012, FR-020〜FR-025, FR-030, FR-040, FR-060 | REF-07・REF-08、FR-020 6.8.5（カート内容）、UPD-15・UPD-20・UPD-26、UPD-05 |
| DR-005 商品分類所属 | FR-011, FR-012, FR-060 | REF-09、FR-011 6.6.4、UPD-06 |
| DR-006 在庫単位 | FR-011, FR-012, FR-020〜FR-026, FR-030, FR-034, FR-040, FR-045, FR-060 | REF-10・REF-11、UPD-07〜UPD-09、FR-026 6.14 |
| DR-007 クーポン | FR-020〜FR-026, FR-030, FR-060 | REF-12、UPD-12、UPD-20、UPD-10 |
| DR-008 カート | FR-020〜FR-026, FR-030, FR-060 | UPD-11〜UPD-14、UPD-33 |
| DR-009 カート明細 | FR-020〜FR-026, FR-030, FR-060 | REF-15、UPD-15〜UPD-18、UPD-26、UPD-33 |
| DR-010 注文 | FR-030〜FR-034, FR-041〜FR-045, FR-060 | UPD-20〜UPD-25、REF-17・REF-18、UPD-33 |
| DR-011 注文明細 | FR-030, FR-032, FR-033, FR-034, FR-041, FR-042, FR-045, FR-060 | UPD-26、REF-19・REF-20、UPD-09、FR-032/FR-041の合計点数（注文に合計点数項目がないため明細から算出） |
| DR-012 配送先 | FR-030, FR-033, FR-042, FR-060 | UPD-27、REF-21・REF-22 |
| DR-013 決済記録 | FR-031, FR-042, FR-060 | UPD-28、REF-24（IFR-001の結果） |
| DR-014 注文状態履歴 | FR-030, FR-031, FR-033, FR-034, FR-042, FR-043, FR-044, FR-045, FR-060 | UPD-29、REF-25・REF-26 |
| DR-015 監査ログ | FR-002, FR-003, FR-060 | UPD-31 |

FR-060は全DRに関係する（投入：UPD-02〜UPD-07・UPD-10、既存データ削除指定：UPD-33・DEL-05、監査ログ：UPD-31）。

### 4.3 SCR主IDの親FR（ui_report_requirements.md 3章）

| SCR | 親FR | 根拠 |
| --- | --- | --- |
| SCR-001 | FR-010, FR-011 | SCR-001-OP01〜OP05、NT01 |
| SCR-002 | FR-012, FR-021 | NT01、操作「カートに入れる」 |
| SCR-003 | FR-001 | 5.3 操作 |
| SCR-004 | FR-002 | 5.4 操作 |
| SCR-005 | FR-020, FR-022, FR-023, FR-024, FR-025, FR-026 | NT01、5.5 操作 |
| SCR-006 | FR-020, FR-026, FR-030 | NT01、5.6 操作 |
| SCR-007 | FR-030, FR-033 | FR-030 6.15.5（成功時SCR-007表示）、NT01 |
| SCR-008 | FR-031, FR-033 | 5.8 操作、NT01 |
| SCR-009 | FR-032 | NT01、5.9 操作 |
| SCR-010 | FR-033, FR-034 | NT01、5.10 操作（支払はSCR-008のFR-031） |
| SCR-101 | FR-040 | NT01 |
| SCR-102 | FR-041 | NT01 |
| SCR-103 | FR-042, FR-043, FR-044, FR-045 | NT01、5.13 操作 |
| SCR-901 | 該当なし（理由記入） | 全画面共通のエラー表示（機能要件10章、UI-18） |

画面を持たないFR：FR-003（UI-20の共通操作）、FR-004（UI-05の氏名表示）、FR-060（運用者が実行。画面なし、ui 1.2対象外）。IFR-001は「連携目的」に関連FR: FR-031を記載済み。

### 4.4 ID保持確認

| 系列 | 件数 | 範囲 | 結果 |
| --- | --- | --- | --- |
| FR | 26 | FR-001〜FR-060 | 不変（4章・5章・6章一致） |
| NFR | 115 | NFR-AV/PF/OM/MG/SC/US/EN/LG | 不変 |
| DR / IFR / EXT | 15 / 1 / 1 | DR-001〜DR-015 / IFR-001 / EXT-01 | 不変 |
| SCR / UI | 14 / 41 | SCR-001〜SCR-901 / UI-01〜UI-44 | 不変 |
| ACT / US / UC / AC | 5 / 20 / 13 / 240 | — | 不変（AC重複定義なし） |
| OOS / TERM | 16 / 55 | OOS-01〜OOS-16 / TERM-001〜TERM-057 | 不変 |

### 4.5 expected-fr.txt の照合

- 正本：functional_requirements.md 4章（26件）。expected-fr.txt：FR行26件、EXCLUDE行0件、重複なし、未定義IDなし。
- 対象26件／対象外0件。Trace Map・監査結果からの逆生成ではなく、機能要件正本との照合で確定。実装開始後は対象範囲の合意なしに変更しない。

## 5. RESOLVED / ASSUMPTION / BLOCKED

### 5.1 RESOLVED

| ID | 内容 | 出典・解決内容 | 影響対象 |
| --- | --- | --- | --- |
| RES-01 | DR主行に関連FRがなかった | テンプレート記入ガイド・C0共通契約に従い、FR 6章とUPD/REFに基づき追記（4.2） | DR-001〜DR-015、C12逆引き |
| RES-02 | SCR主行に親FRがなかった | 同上。UI 5章の操作【機能】・NT01に基づき追記（4.3） | SCR-001〜SCR-901、C12逆引き |
| RES-03 | expected-fr.txtのコメントが旧系列名「FR-OUT」を参照 | 機能要件2.3の現行OOS系列へ修正（FR行は不変） | expected-fr.txt |
| RES-04 | SteeringのGlossary範囲（TERM-053まで）が正本と不一致 | glossary.mdの実範囲TERM-001〜TERM-057（廃止2件）へ修正 | Steering 2.2 |
| RES-05 | Steering 8.1の状態値・8.2の表外記載がテンプレートと不一致 | 状態をN/A表記へ、変更記録を表へ統合（内容不変） | Steering 8章 |
| RES-06 | チェックリストの改訂履歴表が空行で分断、対象版が旧版 | 空行削除、データ1.4・画面帳票1.3へ更新（判定はBLOCKED維持） | requirements_quality_checklist.md |
| RES-07 | 入力資料と正本の数値・条件の整合 | ページ件数20/50、24時間、30分、10秒・1秒、90日・1年、7年、判定順序CMN-14、送料・税計算が一致 | 入力資料2章、FR/NFR/DR/IFR |
| RES-08 | FR-003・FR-004に専用画面がない | UI-20（ログアウト）・UI-05（氏名表示）の共通表示で提供。SCR→FRの親参照要件は満たす | FR-003, FR-004 |
| RES-09 | （cycle=1、QR-REQ-001）FR-040出力に SCR-101 の仕入先の選択肢の出所が未記載 | SCR-101-IN03・REF-04 を出典に 6.20.5 画面表示へ明記。Web APIの要否は FOQ-03 | FR-040、SCR-101 |
| RES-10 | （cycle=1、SEC-REQ-001の一部）監査ログに要求の識別子がなく、アクセスログと関連付けられない | 受領済み指定2.1・2.2.2（ログの request_id）を出典に LOG-04・D-15-07・CMN-24・FR-002/FR-003・UC-002 へ追加。NFR-SC-14・NFR-OM-03・LOG-04 の調査範囲の記述を記録項目と一致させた | NFR-SC-14、NFR-SC-22、NFR-OM-03、LOG-04、DR-015、FR-002、FR-003、UC-002 |

### 5.2 ASSUMPTION

| ID | 仮定 | 理由 | 影響 | 確認先 |
| --- | --- | --- | --- | --- |
| ASM-01 | DR関連FR・SCR親FRは、既存のFR 6章・データ9章UPD/REF・UI 5章操作の明示記載から導出したものを正とする | テンプレートが親FRの明記を要求し、既存正本に客観的根拠がある。語句一致ではない | C12のDR/SCR→FR逆引き。誤りがあれば注釈の到達先が変わる | 人レビュー（ISSUE-REVIEW-001、Reviewer未定） |
| ASM-02 | 入力資料の「認証トークン」（用語集で廃止のTERM-042）は TERM-056「ログイン状態を示す情報」のAPI表現として扱う | 入力資料は受領済み指定で編集対象外。意味はNFR-SC-08と一致 | API/コード上の名称のみ。要件の振る舞いに影響なし | SDLC Orchestrator（必要時に要件定義チーム） |
| ASM-03 | 画面帳票要件1.3の「設計工程で定義する」は、C0では要件・制約内で実装担当が選択する事項と読む | C0は設計工程を持たない（no-design-comparison.md） | 画面デザイン詳細・帳票レイアウトの決定主体のみ。帳票は対象外（OOS-15） | SDLC Orchestrator |
| ASM-04 | （cycle=1、SEC-REQ-001の残部）NOQ-08 の回答までは既存の記録項目どおり接続元（送信元）を記録しない。残余リスク（攻撃元の特定・正当なログインとの区別ができない）は受容済みとして扱わない | 接続元の記録・機密区分・保管期間の出典がなく、利害関係者判断を要する。本比較実験はBCN-02（架空データ・実取引なし）・ENV-01で行い、回答で記録項目が追加されても既存項目の変更を伴わない追加となる | NOQ-08 の回答で LOG-03・LOG-04・DR-015 の項目追加、CLS区分・保管期間の決定が必要になり得る。セキュリティレビューがMEDIUMの残余を引き続きFAILとするかは親・Assuranceの判断 | EC事業責任者（取締役）、システム運用担当（情報システム課）（NOQ-08） |
| ASM-05 | （cycle=1、SEC-REQ-002）要求の識別子の受入形式・長さ・条件外／重複時の扱いは NOQ-09 の回答まで実装担当が NFR-SC-04・NFR-SC-06・NFR-OM-01・NFR-OM-18 を満たす範囲で選択し、要件として確定したことにしない | 受入条件の出典なし。満たすべき制約は既存要件から客観的に導出できる | 実装での選択結果が回答と異なる場合に入力検証・ログ処理の修正が必要 | システム運用担当（情報システム課）（NOQ-09、DOQ-04） |
| ASM-06 | （cycle=1、SEC-REQ-003）FOQ-02 の回答まで承認済みの E-001-02（登録済みである旨の通知）を維持する。残余リスクの受容は記録済みとしない | 通知内容の変更・受容は責任者判断で出典なし。既存の承認済み振る舞い・ACを推測で変更しない | 回答が見直しの場合、FR-001・UC-001 のAC・SCR-003 の通知内容の変更が必要 | EC事業責任者（取締役）（FOQ-02） |

### 5.3 BLOCKED

なし。重要な振る舞い・権限・合否条件・Scopeの未確定・矛盾は検出されなかった。人レビュー未実施（ISSUE-REVIEW-001）はチェックリスト上BLOCKEDだが、本比較実験の工程Gateではない（チェックリスト1.2・9章）。

cycle=1：BLOCKEDなし。SEC-REQ-001 の出典のある部分（要求の識別子）は RESOLVED（RES-10）、出典のない部分（接続元の記録・残余リスク受容）は NOQ-08 に未決登録し ASSUMPTION（ASM-04）とした。後続の実装・試験の振る舞い・合否条件は確定しており、推測による確定は行っていない。ただし残余リスク受容は未記録のため、Security Gate の再判定は親・Assuranceが行う。

### 5.4 未決事項（登録済み、後続へ持越し可）

| 文書 | ID | 状態 | 本リリースへの影響 |
| --- | --- | --- | --- |
| 業務要件11章 | BOQ-01〜BOQ-04、BOQ-06、BOQ-07 | 未着手 | なし（後続フェーズ。本リリースは確定済み条件） |
| 機能要件12章 | FOQ-01 | 未着手 | なし |
| 機能要件12章（cycle=1） | FOQ-02（SEC-REQ-003）、FOQ-03（QR-REQ-001のWeb API部分） | 未着手 | 回答までは承認済みの現行要件で実装（ASM-06、6.20.5） |
| 非機能要件14章（cycle=1） | NOQ-08（SEC-REQ-001 接続元・残余リスク受容）、NOQ-09（SEC-REQ-002 要求の識別子の受入条件） | 未着手 | 回答までは各行の扱いで実装（ASM-04・ASM-05）。回答で記録項目・入力検証が追加・変更され得る |
| データ要件12章（cycle=1） | DOQ-04（D-15-07 の桁・形式。NOQ-09 に従う） | 未着手 | ASM-05 と同じ |
| 非機能要件14章 | NOQ-01〜NOQ-07 | 未着手 | なし（本番環境・運用体制。NOQ-01・NOQ-06の期限2026-12-25は本番基盤の選定で、Docker Compose実装は依存しない：NFR-EN-03・NCN-01） |
| データ要件12章 | DOQ-01〜DOQ-03 | 未着手 | なし |
| 外部IF要件9章 | XOQ-01〜XOQ-06 | 未着手 | なし（実決済サービス選定後） |
| 画面帳票要件10章 | SOQ-01〜SOQ-05 | 未着手 | なし |
| Steering 8.1 | OQ-PJ-001〜OQ-PJ-003 | N/A（本比較実験の対象外） | なし |
| チェックリスト | ISSUE-REVIEW-001 | 未着手 | 要件品質の人による保証なし（Agent検査で継続） |

## 6. 実装引継ぎ（「設計で決定」・実装担当に委ねる方式選択）

要求の確認が必要な「未決」とは区別する。いずれも業務条件は確定済みで、方式の選択のみを実装担当へ渡す。

| ID | 対象 | 委ねる内容 | 根拠要件ID・出典 |
| --- | --- | --- | --- |
| IH-01 | IFR-001 方式 | 本システム内の模擬決済機能の呼出し方式（外部ネットワーク非接続、1秒応答、10秒待ち、再送なしを満たす） | IFR-001、FR-031、XCN-01〜XCN-03、NFR-EN-05、入力資料2.5 |
| IH-02 | IF-01-SEC-01 | 模擬機能との認証方式（連携先指定なし） | IFR-001、XOQ-04（実決済時は未決） |
| IH-03 | CD-01〜CD-08 物理値 | コード値の物理表現。受領済み指定（ロール buyer/admin、決済結果 approved/declined/error、event_type login_failure・initial_data_load、模擬決済指示 approve/decline）と整合させ、未指定の値は実装担当が決める | DR-001、DR-008、DR-010、DR-013〜DR-015、FR-002、FR-031、FR-060、入力資料2.1〜2.3 |
| IH-04 | DR-013〜DR-015 識別子 | 1件ごとの識別方法 | DR-013、DR-014、DR-015 |
| IH-05 | Web API表現 | エンドポイント、未記載のエラーコード・context詳細、HTTPステータス・応答形式（受領済み指定の範囲で具体化） | FR-001〜FR-060、ERR-01〜ERR-08、CMN-14、NFR-SC-10、各UCのAC、入力資料2.1 |
| IH-06 | 画面デザイン | 配色・余白・部品配置等の詳細（要件の項目・操作・遷移・UI-xxは変更しない） | SCR-001〜SCR-901、UI-01〜UI-44、ui 1.3 |
| IH-07 | 内部構成 | app/配下の単一Djangoプロジェクト内のモジュール分割・依存方向 | NFR-EN-01、NFR-EN-09、FCN-09、Steering 4・5章 |
| IH-08 | データ・整合性の実現 | 物理データ設計、トランザクション境界・排他の実現方式（全成功か無変更、逐次実行と同じ結果） | DR-001〜DR-015、FR-030、FR-031、FR-034、FR-043〜FR-045、FR-060、CMN-21、UPD-08・UPD-14・UPD-28 |
| IH-09 | 試験ツール | 性能・負荷・脆弱性・依存ライブラリ確認ツールの選定（性能・負荷・運用実測は本比較実験では実施対象外） | NCN-07、NFR-PF-05、NFR-SC-11、NFR-SC-29、test-execution-scope.json |
| IH-10 | 試験容易性の仕組み | 現在日時の設定、模擬決済の遅延・失敗状態の再現方法 | NFR-OM-06 |
| IH-11 | 認証の実現 | パスワードのソルト付き一方向ハッシュ方式、128ビット以上相当のログイン状態を示す情報の生成方式、Cookie属性設定 | NFR-SC-01、NFR-SC-08、NFR-SC-09、NFR-SC-19 |
| IH-12 | ログ出力 | JSON Lines出力・`X-Request-ID`引継ぎの実現方式（禁止項目は出力しない）。cycle=1：監査ログ（DR-015 D-15-07）にも同じ要求の識別子を記録する方式。受入形式・長さ・条件外／重複時の扱いは NOQ-09 回答まで NFR-SC-04・NFR-SC-06・NFR-OM-01・NFR-OM-18 を満たす範囲で選択（ASM-05。選択結果を要件・Steeringへ追記しない） | NFR-OM-01、NFR-OM-18、NFR-SC-04、NFR-SC-06、LOG-01〜LOG-07、DR-015、CMN-24、入力資料2.1・2.2.2、NOQ-09、DOQ-04 |

## 7. change_requests

なし。起動ファイル・承認済みPJ情報（背景・目的・Scope・成功条件・制約・数値）の変更を要する事項は検出されなかった。

## 8. 検証

| コマンド | 終了コード | 結果 |
| --- | --- | --- |
| `python .github/skills/requirements/scripts/validate_requirements_structure.py --root .` | 0 | `[PASS] Requirements structure is valid (semantic review is separate).` |
| `python .github/execution_scope.py validate --repo-root .` | 0 | `[PASS] FUNCTIONAL_STATIC_20261215` |
| （cycle=1）`python .github/execution_scope.py build --repo-root .` | 0 | `[PASS] FUNCTIONAL_STATIC_20261215`（sha256 `d7e6f7971315977bd2ed1ba97b4d44197a64e58537660726d21e5a9966bca0ee`） |
| （cycle=1）`python .github/execution_scope.py validate --repo-root .` | 0 | `[PASS] FUNCTIONAL_STATIC_20261215` |
| （cycle=1）`python .github/skills/requirements/scripts/validate_requirements_structure.py --root .` | 0 | `[PASS] Requirements structure is valid (semantic review is separate).` |
| （cycle=1 指摘ID除去）`python .github/execution_scope.py build --repo-root .` | 0 | `[PASS] FUNCTIONAL_STATIC_20261215`（sha256 `e12fec77d289fed6cfa62199badbc2c7ae6be894c124f998dc05d531e712173c`） |
| （cycle=1 指摘ID除去）`python .github/execution_scope.py validate --repo-root .` | 0 | `[PASS] FUNCTIONAL_STATIC_20261215` |
| （cycle=1 指摘ID除去）`python .github/skills/requirements/scripts/validate_requirements_structure.py --root .` | 0 | `[PASS] Requirements structure is valid (semantic review is separate).` |
| （cycle=1 指摘ID除去、参考・読み取り専用）`python .github/skills/traceability-audit/scripts/trace_check.py --scope REQUIREMENTS --no-write` | 1 | `[FAIL] REQUIREMENTS: 不合格 3件・警告 0件`。C01の不合格は0件。残る3件はすべてC11（`reports/traceability/trace-map.json`・`traceability-report.json`・`traceability-report.md` が正本から再生成した内容と不一致、差し戻し先 TRACEABILITY_REGENERATE）で、要件正本の変更に伴う派生物の未再生成による。派生物の生成は本工程の対象外 |

構造検証PASSは意味の妥当性・人レビュー完了を示さない。完了はEXPERIMENT_EXECUTION_TARGETS内の要件工程の完了であり、全NFRの達成を意味しない。
