# AI SDLC Copilot — C0比較実験環境

## この環境の工程

**Requirements → Implementation → Unit Test → Integration Test → Final Assurance**

固定Profileは `NO_DESIGN_ADDR`（条件ID C0）です。
設計（Architecture）とADDRの2工程だけを除いた比較条件です。
設計あり環境の上書き版ではなく、別の空ディレクトリへ展開してください。

- 要件テンプレート・Project AI Steering・要件IDは現行と同じです。
- Implementationは要件・制約から直接実装します。設計書・実装タスク一覧・判断文書・引渡しGateは作りません。
- Unit/IntegrationのPolicy・Criterion・Validator、独立Quality/Securityレビューを維持します。
- 初回失敗＋最大3回の修正・再検査後、未解決を記録して次へ進む規則を維持します。
- 工程時間・手戻り・分岐網羅・結合項目・受入合格率の記録、reportsのGit管理を維持します。
- 受入試験の外部シート準備・人の承認・凍結・実行は開発終了後だけです。

## 開始方法

1. Agent環境一式を新しい空の作業先へ展開し、Agent資産を確認・確定します。
2. 実験用ブランチを作った後、既存の `02-minicommerce-requirements.zip` を展開します。
3. 要件確認を終えた新しい開発チャットで `SDLCOrchestrator` にImplementationからの開始を依頼します。
4. Architecture Agent / ADDR Agentは起動しません。入口はこの配布物から除いています。
5. 外部結合ケースの有無は人が選択し、Hidden Acceptance入力は開発中に置きません。
6. reportsは実験ブランチに保存し、実験データをmainへマージしません。

```text
python .github/workflow_profile.py --repo-root .
```

実要件・アプリ・実験結果・外部評価シートはこのAgent配布物に含みません。
以前の実装、設計、判断、reports、DBを持ち込んで比較条件を混在させないでください。

## Agent Roles

| Agent | C0での責務 |
| --- | --- |
| SDLCOrchestrator | 工程制御、検査、3回ループ、工程記録 |
| Requirements | 準備済み入力を既存の分割テンプレートへ再構成 |
| Implementation | 要件・制約内の方式選択とProduction Code実装 |
| UnitTest | 要件から単体試験、実JUnit・分岐計測 |
| IntegrationTest | 独立INITIAL、外部ケース照合、GAP_FILL、実結合試験 |
| QualityReview | 対象工程の品質・要求/コード/テスト整合性 |
| SecurityReview | 共通の安全性・認証認可・秘密管理等の検査 |
| TraceabilityAuditor | 実在要件→コード→テストの注釈検査、派生物生成・独立再計算 |
| FailureTriage | 3回修正後の原因分析と助言。修正回数を追加しない |
| AcceptanceTestExecutor / AcceptanceTestPrepare | 開発後の外部受入表準備、人の承認・凍結、実行 |
| Evaluation | 開発終了後の独立評価 |

専門AgentのSUCCESSは工程全体の品質PASSではありません。
設計・ADDRに対応する検査だけを対象外とし、残るGateや人の判断を省略しません。
内部の旧互換ライブラリ/テンプレートは共通回帰試験用に残りますが、実施工程ではありません。

## 記録と比較

C0は「実装開始→最後の有効な結合試験終了」を測ります。
設計あり条件は「設計開始→結合終了」であり、共通名は「要件確定後→結合終了」として開始工程を併記します。
除外工程は `null / EXCLUDED_BY_PROFILE`。0秒の実施済み工程と混同しません。
トークンはVSCode側で取得し、両条件とも要件確認後から揃えて測定してください。
計測のSTALE/INVALIDをC0だけで修正していないため、未確認値は確定値として比較しません。

## ガイド

- [C0比較条件・変更範囲・起動例](docs/ai-sdlc/no-design-comparison.md)
- [実験記録の共通契約](docs/ai-sdlc/experiment-measurement.md)
- [共通3回修正ループ](docs/ai-sdlc/bounded-repair-loop.md)
- [実験結果のGit管理](docs/ai-sdlc/experiment-git-workflow.md)

このREADMEとC0ガイドが本環境の工程契約です。
設計あり環境のガイドは互換検証・履歴参照用であり、C0へ工程を追加する指示ではありません。

---

# MiniCommerce（アプリケーション）起動・実行手順

本リポジトリの `app/` は MiniCommerce（Django 5.2 LTS / Django REST Framework / PostgreSQL 16）の実装です。
画面（Djangoテンプレート）と Web API（JSON/REST）は同一の業務ロジック（`app/core/services/`）を呼び出します。

## 1. 前提

- Docker Compose（サービスは `app` と `db` の2つ）。タイムゾーン Asia/Tokyo、文字コード UTF-8。
- 外部インターネット接続は、コンテナイメージ・依存パッケージの取得時のみ（NFR-EN-05）。

## 2. 環境変数（秘密情報）

```text
cp .env.example .env      # Windows: Copy-Item .env.example .env
```

`.env` に `DJANGO_SECRET_KEY` と `POSTGRES_PASSWORD` を設定します。
`.env` はリポジトリに含めません（`.gitignore` 済み、NFR-SC-07）。`.env.example` には実値を書きません。
Docker Compose は `.env` の値の `$` を展開するため、`$` を含まない値を推奨します。

## 3. 起動

| 目的 | コマンド（リポジトリルートで実行） |
|---|---|
| ビルド | `docker compose build` |
| 起動 | `docker compose up -d` （app: http://localhost:8000 、db: 5432） |
| マイグレーション | `docker compose exec app python manage.py migrate` |
| 初期データ投入（FR-060） | `docker compose exec app python manage.py load_initial_data seed/initial_data.json --reset` |
| 静的解析 | `docker compose exec app ruff check .` |
| テスト | `docker compose exec app pytest` |
| 停止 | `docker compose down`（データも消す場合は `docker compose down -v`） |

`--reset` は監査ログ以外の全データを削除してから投入します。**検証環境の初期化専用**で、本番環境では使いません。
定義ファイルに違反が1件でもある場合は、削除も投入も行わず、違反（データ名・行番号・項目・理由）を一覧表示して終了コード 1 で終わります。

`app/seed/initial_data.json` は FR-060 の定義ファイルの例です。記載しているメールアドレス・氏名・パスワードは
**検証環境用の架空の値**であり、本番相当の個人情報は含みません（DCN-15、Steering 11章）。
本番の初期データは運用者が本システムの外で作成・保管します。

## 4. 主な入口

- 画面：`/`（商品一覧）、`/login`、`/cart`、`/checkout`、`/orders`、管理者は `/manage/orders`、`/manage/skus`
- Web API：`/api`（管理者用は `/api/admin`）。エンドポイント一覧・エラーコード・`context` は
  [`docs/specifications/api-contract.md`](docs/specifications/api-contract.md)（**実装決定**）を参照。

## 5. テスト用データベース

データベース接続は環境変数（`DB_HOST` / `DB_PORT` / `DB_NAME` / `DB_USER` / `DB_PASSWORD` / `DB_ENGINE`）で
外部化しており、本番データベース・本番の資格情報に固定されていません。
`pytest-django` は使い捨てのテスト用データベース（`test_<DB_NAME>`）を自動生成・破棄します。
テストに本番データベース・本番データ・本番の資格情報は使いません（NFR-SC-25）。

## 6. 実装のソース構成（`app/` 内部の分割は実装判断）
```text
app/
├─ config/   # Django プロジェクト設定・ルートURLConf
├─ core/     # 業務ロジック（models / pricing / services / 管理コマンド / ログ）
├─ api/      # Web API（URLConf・認証・例外→JSON変換・JSON表現）
├─ web/      # 画面（URLConf・ビュー・テンプレート・静的ファイル）
└─ seed/     # 初期データ定義ファイル（FR-060）
```

## 7. ログ（非機能要件 6.3 LOG-01〜LOG-07）

アプリケーションのログは標準出力に **JSON Lines**（1行1イベント・UTF-8）で出力します。
各行の `log` 項目がログ種類（`LOG-01` / `LOG-02` / `LOG-03` / `LOG-05` / `LOG-06`）、
`request_id` が要求の識別子で、**1件の要求に関する全ログを `request_id` で追跡**できます（NFR-OM-18）。
`request_id` は要求の `X-Request-ID` ヘッダ、無い場合は自動採番で、応答にも同じヘッダで返します。

| ログ | 出力元 | logger | 主な項目 |
|---|---|---|---|
| LOG-01 アプリケーションログ | `core/middleware.py` | `minicommerce.app` | `event`（start / end）・`operation`（処理名）・`result`・`status`・`user_id`・`duration_ms`・`error_code`（業務エラー時） |
| LOG-02 エラーログ | `core/middleware.py`（画面）／`api/exception_handler.py`（API）／`core/services/payment_gateway.py`（外部連携） | `minicommerce.app` / `minicommerce.api` / `minicommerce.payment` | `error_code`・`error_type`・`error_location`・`user_id`・`exception`（例外の種類と発生箇所のみ） |
| LOG-03 アクセスログ | `core/middleware.py` | `minicommerce.access` | `method`・`path`（検索条件を含めない）・`status`・`user_id`・`duration_ms` |
| LOG-04 監査ログ | `core/services/audit.py` | （業務データ：`app_audit_log`） | 発生日時・イベント種別・対象の利用者・結果・詳細 |
| LOG-05 ジョブ実行ログ | `core/management/commands/load_initial_data.py` | `minicommerce.job` | `result`・`counts`（データ別投入件数）・`violations`（データ名・行番号・項目・理由） |
| LOG-06 外部連携ログ | `core/services/payment_gateway.py` | `minicommerce.payment` | `event`（payment_request_sent / payment_response_received）・`order_number`・`amount`・`currency`・`result`・`transaction_reference`（承認時）・`elapsed_ms` |
| LOG-07 注文状態履歴 | `core/services/orders.py` / `admin_orders.py` | （業務データ：`app_order_status_history`） | 変更前後の状態・変更日時・実行者 |

- NFR-SC-06 の禁止項目（パスワード、ログイン状態を示す情報、メールアドレス、氏名、住所、電話番号）は
  どのログにも出力しません。例外の文言・SQL のパラメータ値も出力しません（例外は種類と発生箇所のみ）。
- `django.server`（開発用サーバーの要求行）は要求の問い合わせ文字列を含むため抑止しています。
  要求の記録は LOG-03 が担います。
- 保管期間（LOG-01〜LOG-03・LOG-05・LOG-06＝90日、LOG-04＝1年、LOG-07＝7年）は
  標準出力を収集する運用基盤側の設定です。

## 8. 検証環境と本番環境の区別（既知の制約）

- `compose.yaml` / `Dockerfile` は **検証環境（ENV-01）向け**の定義です。
  - 既定の起動コマンドは Django 付属の開発用サーバーで、**本番では使用しません**。
  - 依存は実行用（`requirements.txt`）と検証用（`requirements-dev.txt`：pytest・ruff）に分離しています。
    本番相当のイメージは `docker compose build --build-arg INSTALL_DEV_TOOLS=false` で検証用ツールなしに作成できます。
- 本番の Web/AP サーバー構成・HTTPS 終端は、本番基盤の選定（Project AI Steering 12章 OQ-PJ-001 / OQ-PJ-003）に依存するため、
  本リリースの実装範囲外です（検証環境は HTTP を許容：NFR-SC-02）。
