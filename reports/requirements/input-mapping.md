# Requirements 入力対応表（MiniCommerce）

- 実行日時: 2026-11-13
- Profile: NO_DESIGN_ADDR（条件 C0。ARCHITECTURE / ADDR 工程なし）
- 対象範囲: 準備済み要件定義成果物の棚卸しと、構造Validator FAIL 3件の修正
- 方針: 確定済み内容の再生成・章構成変更・Requirement ID の付け替えは行わない

## 1. 棚卸し結果（正本テンプレート → 出力先）

| 入力Path・版・箇所 | 入力IDまたは要点 | 出力Path・章・ID | 処理 | 根拠・理由 |
| --- | --- | --- | --- | --- |
| `.github/skills/requirements/templates/business_requirements.md` | 業務要件の構造 | `docs/requirements/business_requirements.md`（BR-01〜BR-19、BP-xx、BEX-xx、BCN-xx、BOQ-01〜07） | 既存参照 | 準備済み。構造Validator PASS。内容変更なし |
| 同 `functional_requirements.md` | 機能要件の構造 | `docs/requirements/functional_requirements.md`（FR 26件：FR-001〜FR-060、CMN-xx、PRM-01、ERR-01〜ERR-08、FR-OUT-01〜16、FOQ-01） | 既存参照 | 準備済み。機能一覧／6章詳細／5.1権限のID一致を検証済み |
| 同 `non_functional_requirements.md` | 非機能要件の構造 | `docs/requirements/non_functional_requirements.md`（NFR 115件、MON-xx、LOG-xx、VUL-xx、VDC-xx、NCN-xx、NOQ-01〜07） | 既存参照 | 準備済み。代表項目の欠落なし |
| 同 `data_requirements.md` | データ要件の構造 | `docs/requirements/data_requirements.md`（D-01〜D-15、CD-01〜CD-08、RET-xx、PI-xx、DQ-xx、DOQ-01〜03） | 既存参照 | 準備済み。コード値の物理値は「設計で決定」= C0では実装引継ぎ |
| 同 `external_interface_requirements.md` | 外部IF要件の構造 | `docs/requirements/external_interface_requirements.md`（EXT-01、IF-01 と IF-01-xxx-nn、XCN-xx、XOQ-01〜06） | 既存参照 | 準備済み。本リリースは模擬決済のみ |
| 同 `ui_report_requirements.md` | 画面・帳票要件の構造 | `docs/requirements/ui_report_requirements.md`（SCR-xxx、UI-xx、MSG-xx、SOQ-01〜05） | 既存参照 | 準備済み。帳票は該当なし |
| 同 `use_case_user_story_list.md` | Actor/US/UC一覧 | `docs/requirements/use-case-user-story-index.md`（ACT-001〜005、US-001〜020、UC-001〜013） | 既存参照 | 「未決」セルなし。7章 未決事項は「該当なし」 |
| 同 `use_case_detail.md` | UC詳細（ACの正本） | `docs/requirements/use-cases/UC-001.md`〜`UC-013.md` | 既存参照 | 13ファイル。AC-UC-xxx-nnn の重複なし。一覧との相互参照一致 |
| 同 `glossary.md` | 用語集 | `docs/requirements/glossary.md`（TERM-001〜TERM-057、TERM-RULE-001〜006、TCH-01〜06） | 重複整理 | 本実行で1件修正（下表 FIX-01） |
| 同 `requirements_quality_checklist.md` | 人レビュー記録 | `docs/requirements/requirements_quality_checklist.md` | 既存参照 | REVIEW-MINICOMMERCE-PENDING（実施日 未実施、総合判定 BLOCKED）を保持。PASS化しない |
| `.github/project-context/templates/project-ai-steering.md` | PJ固有の事実・制約 | `.github/project-context/project-ai-steering.md` | 既存参照 | 技術スタック・配置・コマンド・禁止事項・OQ-PJ-001〜003 を保持 |
| （派生索引） | 全文書・全FR/NFR IDの索引 | `docs/requirements/requirements.md` | 再配置 | 本実行で Steering へのリンクを追加（FIX-03） |

## 2. 本実行で行った修正（構造Validator FAIL の是正）

| 入力（FAIL内容） | 出力Path・箇所 | 処理 | 根拠・理由 |
| --- | --- | --- | --- |
| FIX-01: `glossary.md: undefined reference CMN-25 in 関連Requirement ID` | `docs/requirements/glossary.md` 3章 TERM-056 行 | 重複整理 | CMN-25 は機能要件定義書7章の共通機能ルールIDであり FR/NFR の Requirement ID ではない。本列の他の全行は FR/NFR のみを記載する運用。CMN-25 自身が関連機能として FR-002, FR-003, FR-060 を保持し、TERM-056↔CMN-25 の対応は5章 TCH-05 に記録済みのため、当該セルから CMN-25 のみを除去（FR-002, FR-003, NFR-SC-06, NFR-SC-19 は保持）。意味・IDの変更なし |
| FIX-02: `UC-007.md: undefined reference IF-01-PRF-04 in 関連Requirement ID`（2件） | `docs/requirements/use-cases/UC-007.md` 2章 基本情報、9.16 AC-UC-007-016 | 重複整理 | IF-01-PRF-04 は外部インターフェース要件（`external_interface_requirements.md` 5.1.8）のIDで FR/NFR ではない。他UC・他文書の「関連Requirement ID」列に外部IF IDを記載した例はない。1秒以内の条件は AC-UC-007-016 の Then・測定条件の本文と10章「関連情報（Requirement）」に IF-01-PRF-04 として残るためトレースは失われない。NFR-PF-02（支払の応答時間に模擬決済1秒を含めて計測）も基本情報に保持 |
| FIX-03: `requirements.md: missing artifact link .github/project-context/project-ai-steering.md` | `docs/requirements/requirements.md` 「## 成果物」末尾 | 再配置 | Skill 手順4が索引に全文書＋Steeringのリンクを求めるため、`../../.github/project-context/project-ai-steering.md` への相対リンクを1行追加。要求本文の二重管理は行わない |

## 3. 実装引継ぎ（C0：設計工程がないため実装担当が方式を選定する）

| 出典 | 対象 | 引継ぎ内容 |
| --- | --- | --- |
| `data_requirements.md` 4章 CD-01〜CD-05, CD-07, CD-08 | コード値の「値（外部に出る場合）」=「設計で決定」 | 表示名・意味・有効/廃止は確定済み。外部に出す値（API/JSONのコード文字列）は実装が決める。Steering 6章・10章に提示済みの値（例 `approve`/`decline`、`approved`/`declined`）と矛盾させない |
| `data_requirements.md` 6章（3箇所） | 「1件ごとの識別方法は設計で決定する」 | 利用者が指定する識別子を持たないデータの内部識別方法は実装が決める。業務上の書式（例：取引参照番号 `MOCK-`＋英数字16文字）は維持 |
| `external_interface_requirements.md` 4章 IF-01「方式」 | 模擬決済の呼び出し方式 =「設計で決定」 | 同期・1要求1件・外部ネットワーク非接続・1秒以内応答・上限10秒・自動再送なしの条件内で実装が決める |
| `external_interface_requirements.md` 5.1.7 IF-01-SEC-01 | 認証方式 =「設計で決定」 | 本リリースは連携先指定なし（本システム内模擬機能）。実決済サービス分は XOQ-04 として後続フェーズ |
| `project-ai-steering.md` 4.1 / 4.2 | `app/` 内部のモジュール分割・モジュール間アクセス規則 | 本書では定めない。実装が決める（業務ルールを画面側へ重複実装しない制約は遵守） |

## 4. 対象外・未決（本リリースの実装に影響しないと各文書が明記）

| 区分 | ID | 確認先 |
| --- | --- | --- |
| 業務 | BOQ-01〜BOQ-04, BOQ-06, BOQ-07 | EC事業責任者（取締役）／EC運営担当 |
| 機能 | FOQ-01 | EC事業責任者（取締役） |
| データ | DOQ-01〜DOQ-03 | EC運営担当／システム運用担当 |
| 外部IF | XOQ-01〜XOQ-06 | EC事業責任者（取締役）／システム運用担当 |
| 非機能 | NOQ-01〜NOQ-07 | システム運用担当（情報システム課）ほか |
| 画面 | SOQ-01〜SOQ-05 | EC運営担当（EC事業部） |
| PJ共通 | OQ-PJ-001〜OQ-PJ-003（Steering 12章） | 本番基盤・実決済・HTTPS終端。C0では「ADR」ではなくOwner／後続フェーズで解決 |
| Scope外 | FR-OUT-01〜FR-OUT-16、BEX-xx、XCN-09 | 実装しない（Steering 11章の禁止事項と一致） |

## 5. 矛盾・要確認（本実行では変更せず報告）

| ID | 内容 | 影響 | 確認先 |
| --- | --- | --- | --- |
| RQ-OBS-01 | Steering 2.2・5.2・6章・7.1 が正本として参照する `docs/specifications/api-contract.md`（6.1 エンドポイント一覧、6.2 エラーコード、6.3 context）がリポジトリに存在しない。要件定義成果物側にURLパス・エラーコード文字列の定義はない | 実装がAPIエンドポイントパスとエラーコード名を確定できない | SDLC Orchestrator → 資料提供元／実装工程 |
| RQ-OBS-02 | Steering 2.2 の Glossary 備考が「TERM-001〜TERM-053」だが実体は TERM-057 まで。ADR 行は `docs/addr/`（C0では未使用・未作成）を指す | 参照の記述のみ。要求内容への影響なし | SDLC Orchestrator（Steering更新の要否判断） |
| RQ-OBS-03 | `requirements_quality_checklist.md` の人レビューは未実施（Review ID: REVIEW-MINICOMMERCE-PENDING、総合判定 BLOCKED） | 人承認Gateの扱いは親の判断事項。Agent作業は停止しない | SDLC Orchestrator |

## 6. 検証

```text
python .github/skills/requirements/scripts/validate_requirements_structure.py --root .
```

- cycle 0（初回）: exit 1 / FAIL 4件（CMN-25、IF-01-PRF-04 ×2、Steeringリンク欠落）
- cycle 1（修正後の再検査）: exit 0 / `[PASS] Requirements structure is valid (semantic review is separate).`
