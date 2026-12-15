# Project AI Steering

## 1. 文書情報

| 項目 | 内容 |
| --- | --- |
| 文書ID | `DOC-PROJECT-AI-STEERING-001` |
| 対象プロジェクト | MiniCommerce |
| バージョン | 1.5 |
| ステータス | DRAFT |
| Owner | MiniCommerce 要件定義チーム |
| 最終更新日 | 2026-12-15 |

## 2. Project Context

### 2.1 プロジェクト概要

- Project Name: MiniCommerce
- System / Product: MiniCommerce（株式会社あおば雑貨の会員向け自社ECサイト。購入者・管理者向けの Web 画面（PC ブラウザ）と、同じ機能を提供する Web API（JSON/REST）。画面と API は同一の業務ルールに従う）
- Purpose: 会員向けに WEB での注文受付（商品閲覧→カート→クーポン適用→注文確定→支払（模擬決済）→出荷→配達完了）を提供し、在庫と注文の整合、金額計算の自動化、注文状況の可視化を実現する。初期リリース（第1期）、稼働開始予定 2027-04-01。

### 2.2 参照すべき業務・要件文書

| 種別 | Path / Reference | 備考 |
| --- | --- | --- |
| Requirements | `docs/requirements/requirements.md` | 分割成果物・全UC・FR/NFRへの派生索引。本文は各正本参照 |
| Business Requirements | `docs/requirements/business_requirements.md` | 業務要件定義書。業務ルール（BR-xx）・業務量の Source of Truth |
| Functional Requirements | `docs/requirements/functional_requirements.md` | 機能要件定義書。機能（FR-xxx）・判定順序・エラー種別（ERR-01〜ERR-08）の Source of Truth |
| Non-functional Requirements | `docs/requirements/non_functional_requirements.md` | 非機能要件定義書。非機能要件（NFR-xx-xx）の Source of Truth |
| Data Requirements | `docs/requirements/data_requirements.md` | データ要件定義書。データ（DR-001〜DR-015）・論理項目・コード値（CD-xx）の正本。API物理項目の正本とする旧記載は適用しない |
| External Interface Requirements | `docs/requirements/external_interface_requirements.md` | 外部インターフェース要件一覧。IFR-001 決済要求（売上確定）の Source of Truth |
| UI Requirements | `docs/requirements/ui_report_requirements.md` | 画面・帳票要件レイアウト/一覧。画面（SCR-xxx）の Source of Truth（帳票は該当なし） |
| Use Case Index | `docs/requirements/use-case-user-story-index.md` | US/UC一覧（US-001〜US-020、UC-001〜UC-013） |
| Use Case Details | `docs/requirements/use-cases/` | Flow / Acceptance Criteria（UC-001〜UC-013） |
| Glossary | `docs/requirements/glossary.md` | 用語定義（TERM-001〜TERM-057。廃止済みのTERM-042・TERM-047は欠番） |
| Implementation FR Scope | `docs/requirements/expected-fr.txt` | 機能一覧にある26件を維持。優先度は機能要件正本を参照 |
| Provided Project Constraints | `inputs/minicommerce/provided-project-constraints.md` | 受領Steeringに既にあったAPI表現・実行条件等の入力。新たな設計結果・Agent作業記録ではない |

## 3. Technology Stack / Technical Constraints

| Layer / Purpose | 指定済みTechnology | Version / Policy | 指定元・根拠 | Notes |
| --- | --- | --- | --- | --- |
| Frontend | Django テンプレートによるサーバーサイドレンダリング（HTML＋CSS、JavaScript は最小限） | Backend と同じ Django 5.2 LTS のテンプレート機能を使う | NFR-EN-09、NFR-EN-05、NFR-US-01、NFR-US-02、受領Steering3章 | SPA フレームワーク・フロントエンドのビルド工程は使わない。外部 CDN に依存しない（NFR-EN-05）。対象ブラウザは Google Chrome・Microsoft Edge 最新版（PC）、画面幅 1280px 以上（NFR-US-01, NFR-US-02） |
| Backend | Python／Django／Django REST Framework | Python 3.12、Django 5.2 LTS、Django REST Framework 3.15 以上 | NFR-EN-01、NFR-EN-09 | API・画面・業務ロジックを同一 Django プロジェクトに置く（NFR-EN-01） |
| Database | PostgreSQL | 16 | NFR-EN-02 | 主データストア（NFR-EN-02） |
| Runtime | Docker Compose | サービスは app・db の2つ | NFR-EN-03、NFR-EN-04、受領Steering3章 | タイムゾーン Asia/Tokyo、文字コード UTF-8（NFR-EN-03, NFR-EN-04） |
| Test | pytest＋pytest-django | バージョン指定なし（Python 3.12・Django 5.2 で動作する版） | NFR-OM-06、受領Steering3章 | テストファイル名は `test_*.py` |
| Static Analysis | ruff | バージョン指定なし（Python 3.12 に対応する版） | NFR-EN-11、受領Steering3章 | 指摘0件とする（NFR-EN-11） |

今回の比較実験の試験範囲入力は `docs/requirements/test-execution-scope-policy.json`、生成した正本は `docs/requirements/test-execution-scope.json` とする。これらと本Steeringはプロジェクト固有入力として共通プロセスと分ける。性能・耐久・負荷・運用系の実測はケース作成までとし実施対象外、機能・静的品質／セキュリティ・トレーサビリティは実施する。要件IDと目標値は維持する。未提供の本番基盤・将来運用手順は今回の判断待ちにしない。手順・証跡・PASS率の契約は `docs/ai-sdlc/experiment-execution-scope.md` を参照する。

## 4. Development / Runtime Preconditions

| 項目 | 事前に確定した前提・制約 | 指定元・根拠 |
| --- | --- | --- |
| Repository / Workspaces | 要件は docs/requirements/、UC詳細は docs/requirements/use-cases/。受領済み配置指定は app/、app/seed/、compose.yaml、.env.example、README.md。内部のモジュール分割は後続工程で具体化する | 受領Steering4章、FR-060、NFR-SC-07 |
| Runtime / Deployment Environment | Docker Compose。受領済みサービス名はapp・db、appの作業ディレクトリはリポジトリのapp/に対応。本番基盤は未決であり、本リリースの実装を本番基盤に依存させない 本比較実験はENV-01の稼働確認専用。業務要件BCN-02に従い、本番相当の配置でも実金銭取引・実出荷なし。 | 受領Steering3/4章、NFR-EN-03、NOQ-01 |
| Network / Access | 起動・動作時の外部インターネット接続・外部CDN依存なし。実行環境・依存ライブラリ取得時だけ外部接続を許容。本番HTTPS、検証環境HTTP可 | NFR-EN-05、NFR-SC-02 |
| Development / CI Environment | Python 3.12で動作する既存指定ツールを使用。後続で未確定の構成・Build/Test手順はここで新規決定しない。受領済みコマンドの内容は受領済みプロジェクト指定・補足条件2.4へ保持 | NFR-EN-01、NFR-EN-09、NFR-EN-11、NFR-OM-06、受領Steering9章 |

## 5. Predefined Project-Specific Conventions

| 対象 | PJ固有の指定済み規約 | 指定元・根拠 |
| --- | --- | --- |
| Naming / Coding | 受領済みのAPI項目名snake_case、URLパス小文字・ハイフン区切り、用語は用語定義の正本に従う。具体的なAPI表現は受領済みプロジェクト指定・補足条件2.1の引継ぎ条件を要件と照合して具体化する | 受領Steering5/6章、glossary.md、NFR-EN-11 |
| Repository Layout | app/配下の単一Djangoプロジェクト。画面とAPIは同じ業務ルールに従い、業務ルールを画面側へ重複実装しない。内部の依存・分割は後続工程で決める | 受領Steering4章、FR-026、NFR-EN-09 |
| Build / Test Standards | テストはpytest＋pytest-django、ファイル名test_*.py。静的解析は受領済みのruff。品質条件は非機能要件を正とし、未実施結果を補完しない | 受領Steering3/5/9章、NFR-OM-06、NFR-EN-11 |
| External Interface Standards | 本システム内の決済MOCKだけを対象とする。外部連携の目的・項目・性能・エラー・責任分界は外部IF要件を正本とする | external_interface_requirements.md（IFR-001）、FR-031 |

## 6. External Systems / Security / Data Constraints

### 6.1 External Systems

| System / Constraint | 指定済みの内容・境界 | Mock / Real | 指定元・根拠 |
| --- | --- | --- | --- |
| 決済サービス（EXT-01、IFR-001） | 支払の承認/否認を本システム内の模擬機能で扱い、実在の決済サービスへ接続しない。要求・応答の意味、性能、応答待ち、自動再送なし等は外部IF要件に従う 本番相当の環境を含め実出荷を伴わない稼働確認に限り、模擬承認を実入金・実出荷の証拠として用いない（BCN-02）。 | MOCK | external_interface_requirements.md 4/5章、FR-031 |
| その他の外部システム | メール送信・配送業者・会計システムとは連携しない | N/A | external_interface_requirements.md 1.3、NFR-EN-05 |

### 6.2 Security / Operation Constraints

| 項目 | PJ開始前に指定された制約 | 指定元・根拠 |
| --- | --- | --- |
| Authentication / Authorization | 既存の利用者区分・機能権限・認証/セッション条件を維持する。要求本文は機能・非機能要件を参照し、追加の認証基盤は指定しない。受領済み表現は受領済みプロジェクト指定・補足条件2.3に引き継ぐ | 機能要件5/7章、NFR-SC-01、NFR-SC-03、NFR-SC-08、NFR-SC-09 |
| Network / Secret Handling | 個人情報・秘密情報の実値をコード/検証データへ入れない。.envはリポジトリへ含めず、.env.exampleは実値なし。本番HTTPS・検証HTTP可 | NFR-SC-02、NFR-SC-06、NFR-SC-07、NFR-EN-05 |
| Logging / Monitoring Restrictions | 記録禁止情報・ログ/監視の要求は非機能要件を正本とする。検証環境と本番環境の適用範囲を維持し、後続の監視方式を先取りしない | 非機能要件6章、NFR-OM-01、NFR-OM-02、NFR-OM-03、NFR-OM-09、NFR-OM-10、NFR-OM-11、NFR-SC-06 |

### 6.3 Data Constraints

| 項目 | PJ開始前に指定された制約 | 指定元・根拠 |
| --- | --- | --- |
| Required Data Platform | PostgreSQL 16。受領済みのdbサービス・ポート5432を保持する。データ構造や更新の実現方式は後続で具体化する | NFR-EN-02、受領Steering8章 |
| Sensitive Data Classification | 情報区分・個人情報の扱いはデータ要件8章を正本とし、技術的実現方法を本書で新規決定しない | data_requirements.md 8章 |
| Retention / Deletion Rules | 保存期間・起算点・削除後の参照/復元・消去条件はデータ要件7章と非機能要件を参照する | data_requirements.md 7章、NFR-OM-02、NFR-OM-03、NFR-LG-03 |

## 7. Project-Specific Prohibitions

- 実在の決済サービス・外部 API への接続処理を実装しない。
- 本番相当の個人情報を検証データ（`app/seed/` の定義ファイル、テストデータ）に使わない（架空の値のみ）。
- 要件に無い機能（OOS-01〜OOS-16 の事項）を実装しない。
- 本番環境で初期データ一括投入の `--reset`（監査ログ以外の全データ削除）を実行しない（検証環境の初期化専用）。

## 8. Open Preconditions / Change Notes

### 8.1 未確認のPJ前提・制約

| Question ID | 未確認事項 | 影響 | 確認先 | 状態 |
| --- | --- | --- | --- | --- |
| OQ-PJ-001 | 本番基盤の指定は未確定 | 本番の構成・監視・バックアップ方式。本リリースのDocker Compose実装には影響しない | 将来の商用運用の検討事項。今回の実験ではENV-01・MOCK・架空データ・実出荷なしを適用し、追加の決定待ちにしない | N/A（本比較実験の対象外。将来の実運用で確認） |
| OQ-PJ-002 | 将来の実決済サービスと接続条件は未確定 | 将来のREAL化。本リリースのMOCKは変更しない | 将来の商用運用の検討事項。今回の実験ではENV-01・MOCK・架空データ・実出荷なしを適用し、追加の決定待ちにしない | N/A（本比較実験の対象外。将来の実運用で確認） |
| OQ-PJ-003 | 本番のHTTPS終端条件は未確定 | 本番TLS 1.2以上の実現。検証環境でHTTP可という要求は維持 | 将来の商用運用の検討事項。今回の実験ではENV-01・MOCK・架空データ・実出荷なしを適用し、追加の決定待ちにしない | N/A（本比較実験の対象外。将来の実運用で確認） |

### 8.2 Change Notes

| Date | Change | Reason | Reference |
| --- | --- | --- | --- |
| 2026-10-09 | 初版作成 | MiniCommerceの要件定義開始 | 受領Steeringの履歴 |
| 2026-10-21 | 旧版の記載整理 | 本日受領版に残っていた履歴。旧工程・別資料への依存は今回解除 | 受領Steeringの履歴 |
| 2026-12-12 | 現行8章構成へ再配置。主ID・添付内参照を整合 | 業務上の要求を維持し、別資料に依存せず後続が具体化できる状態にする | docs/requirements/requirements.md、inputs/minicommerce/provided-project-constraints.md |
| 2026-12-13 | 比較用の共通入力に整理。受領済み補足条件の参照先を入力資料へ変更 | 要件定義Agentの作業記録を事前投入せず、既存情報を保持する | inputs/minicommerce/provided-project-constraints.md |
| 2026-12-14 | カート生成条件・検証用途・対象外IDを共通要件と整合 | 要件定義時の3点の判断待ちを解消し、全環境で同じ要件を使用する | docs/requirements/business_requirements.md、docs/requirements/data_requirements.md、docs/requirements/functional_requirements.md |
| 2026-12-15 | 3環境共通の試験実施範囲を固定。対象外はEXCLUDEDで記録し、実施対象100%PASSと全計画PASS率を区別する | 比較実験の試験範囲入力を事前前提として参照する | docs/requirements/test-execution-scope-policy.json、docs/requirements/test-execution-scope.json |
| 2026-12-15 | Requirements工程（RUN-C0-20261215-001）で照合。用語ID範囲を正本に合わせ、8.1の状態をテンプレートの値（N/A）へ整合、変更記録を表へ統合。前提・制約の内容は変更なし | 参照先と正本の不一致解消 | reports/requirements/input-mapping.md |
