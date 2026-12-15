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
5. 人手の結合項目表は入力しません。初回実施後/完了時の項目表と実測PASS率を保存し、Hidden Acceptanceは開発中に置きません。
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
| IntegrationTest | INITIAL固定、GAP_FILL、実結合試験、初回実施後/完了時JSONとPASS率比較 |
| QualityReview | 対象工程の品質・要求/コード/テスト整合性 |
| SecurityReview | 共通の安全性・認証認可・秘密管理等の検査 |
| TraceabilityAuditor | 固定FR全件のC12・直接要件注釈、派生物生成・独立再計算 |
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
- [今回の12項目・適用手順](docs/ai-sdlc/c0-latest-update.md)
- [FR全件トレーサビリティ](docs/ai-sdlc/traceability-fr-runbook.md)
- [初回実施後/完了時の項目表とPASS率](docs/ai-sdlc/integration-test-snapshots.md)
- [実験記録の共通契約](docs/ai-sdlc/experiment-measurement.md)
- [共通3回修正ループ](docs/ai-sdlc/bounded-repair-loop.md)
- [実験結果のGit管理](docs/ai-sdlc/experiment-git-workflow.md)

このREADMEとC0ガイドが本環境の工程契約です。
設計あり環境のガイドは互換検証・履歴参照用であり、C0へ工程を追加する指示ではありません。

## MiniCommerce アプリケーション（ENV-01 開発・検証環境手順書）

C0 比較実験で実装した MiniCommerce（`app/`）の開発・検証環境向け手順です（NFR-OM-19）。本番環境の運用手順書は本番基盤の選定後に作成します（本比較実験の対象外）。

### 1. 環境ごとの設定（秘密情報を含む）の作成

1. リポジトリルートで `.env.example` を `.env` にコピーする（`.env` は Git 管理外。NFR-SC-07）。
2. `DJANGO_SECRET_KEY`・`DB_PASSWORD` に環境ごとの十分に長いランダム値を設定する。
3. 結合試験で時刻固定・模擬決済の遅延/障害・注文確定途中の障害を再現する場合だけ `MINICOMMERCE_TEST_HOOKS_ENABLED=true` にする（`MINICOMMERCE_ENV=production` では起動時に拒否される。NFR-OM-06）。
4. `MINICOMMERCE_ENV` は `development` / `test` / `production` のいずれか。**未設定・空の場合は本番相当の保護（Secure Cookie、HTTPS へのリダイレクト、DEBUG・試験用の状態設定・SQLite の拒否）で起動する**ため、ENV-01（自動テストの実行環境を含む）では `development` または `test` を明示する（VUL-08、NFR-OM-17）。それ以外の値は起動時に拒否される。

#### 環境ごとに異なる設定値の一覧（NFR-OM-17）

`app/config/settings.py` が読む環境変数の全件と、`app/Dockerfile` の起動コマンドが読む環境変数です（`.env.example` に同じ項目を値なし・秘密情報なしで記載）。プログラムを変更せずに環境ごとの値へ切り替える。

| 環境変数 | 必須 | 既定値（未設定・空の場合） | 内容 |
| --- | --- | --- | --- |
| `MINICOMMERCE_ENV` | ○（ENV-01） | `production` | 環境種別（`development` / `test` / `production`）。それ以外は起動時に拒否 |
| `DJANGO_SECRET_KEY` | ○ | なし（未設定は起動時に拒否） | 秘密鍵（秘密情報。環境ごとに十分に長いランダム値） |
| `DJANGO_DEBUG` | | `false` | デバッグ表示。`production` で `true` は起動時に拒否（NFR-SC-10） |
| `DJANGO_ALLOWED_HOSTS` | | `localhost,127.0.0.1` | 受け付けるホスト名（カンマ区切り） |
| `DB_ENGINE` | | `postgresql` | `postgresql`、または `production` 以外でだけ使える `sqlite` |
| `DB_HOST` / `DB_PORT` | | `localhost` / `5432` | DB 接続先（compose では `db` / `5432` に上書き） |
| `DB_NAME` | | `minicommerce` | DB 名（`DB_ENGINE=sqlite` の場合はファイルのパス） |
| `DB_USER` | | `minicommerce` | DB 利用者 |
| `DB_PASSWORD` | ○ | なし | DB パスワード（秘密情報） |
| `DB_TEST_NAME` | | `test_<DB_NAME>` | 自動テスト（pytest-django）が作成・破棄する使い捨て DB の名前。本番 DB を指定しない |
| `MINICOMMERCE_TEST_HOOKS_ENABLED` | | `false` | 試験用の状態設定（ENV-01 のみ。`production` で `true` は起動時に拒否。NFR-OM-06） |
| `MINICOMMERCE_TEST_HOOKS_FILE` | | `<app>/.test-hooks.json` | 試験用の状態を保存するファイル |
| `LOG_FILE` | | なし（標準出力のみ） | JSON Lines ログの追加出力先ファイル |
| `DJANGO_SECURE_SSL_REDIRECT` | | `true` | HTTP から HTTPS へのリダイレクト（`production` のときだけ有効。NFR-SC-02） |
| `DJANGO_SECURE_HSTS_SECONDS` | | `0`（HSTS ヘッダーなし） | HSTS の max-age 秒数（整数。`production` のときだけ有効） |
| `DJANGO_SECURE_PROXY_SSL_HEADER` | | なし（信頼しない） | 空でない値を設定すると、TLS を終端する信頼済みプロキシの `X-Forwarded-Proto: https` を HTTPS とみなす（`production` のときだけ有効） |
| `GUNICORN_WORKERS` / `GUNICORN_TIMEOUT` | | `3` / `60` | アプリケーションサーバーのワーカー数・タイムアウト秒数 |

#### 依存ライブラリ・実行環境の版（VUL-10、NFR-SC-11）

- Python 依存は `app/requirements.txt` に直接・間接依存の全件を `==` で固定し、PyPI（https://pypi.org/simple）配布物の SHA-256 ハッシュを記載している。`docker compose build` は `pip install --require-hashes --no-deps` で記載どおりの版だけを導入し、`pip check` で依存の欠落がないことを確認する。
- 実行環境のイメージは Docker Hub 公式イメージをタグとダイジェストで固定する（`app/Dockerfile`：`python:3.12.16-slim-trixie@sha256:…`、`compose.yaml`：`postgres:16.16-trixie@sha256:…`）。
- 版を更新する場合（NFR-OM-14 の脆弱性修正等）は、新しい版を解決した環境の `pip freeze` と PyPI の配布物ハッシュで `app/requirements.txt` を、`docker image inspect` の RepoDigests でイメージのダイジェストを置き換え、リリース前に全依存を脆弱性情報と照合する（NFR-SC-11）。

### 2. 構築・起動・停止

| 目的 | コマンド（リポジトリルート） |
| --- | --- |
| 依存取得・ビルド | `docker compose build` |
| 起動（app・db を1回で起動。起動時にマイグレーションも適用） | `docker compose up -d` → http://localhost:8000 |
| マイグレーション（明示実行） | `docker compose exec app python manage.py migrate` |
| 停止 | `docker compose down`（DB も破棄する場合は `docker compose down -v`） |

### 3. データベースの初期化・初期データ一括投入（FR-060）

```text
docker compose exec app python manage.py load_initial_data seed/initial_data.json --reset
```

- `--reset` は監査ログ以外の全データを削除してから投入する（検証環境専用。本番環境では使用しない）。
- 定義ファイルは UTF-8 の JSON（`users` / `suppliers` / `categories` / `products` / `stock_units` / `coupons` の配列）。`app/seed/initial_data.json` は架空の値だけで作成した例。
- **`app/seed/initial_data.json` は ENV-01 専用です。本番環境・本番相当の環境・移行リハーサル（NFR-MG-08）では使用しないでください。** 含まれるパスワード等はリポジトリで公開されている試験用の値です。本番・リハーサル用の定義ファイルはリポジトリに含めず、管理者ごとに NFR-SC-16 を満たす異なるパスワードで運用者が作成します（VUL-08、NFR-SC-07。詳細は `app/seed/README.md`）。
- 終了コードは成功時 0、失敗時 1。失敗時は違反の全件（データ名・行番号・項目名・理由）を表示し、何も投入しない。
- 指定できるのは定義ファイル（1件）と `--reset` だけ。それ以外のオプション（省略形 `--res`、Django 共通の `--verbosity`・`--settings`・`--force-color` 等を含む）は E-060-01（終了コード 1）となる。

### 4. 試験用の状態設定（ENV-01 のみ、NFR-OM-06）

```text
docker compose exec app python manage.py test_hooks --now 2027-04-30T23:59:59.900+09:00   # 現在日時の固定
docker compose exec app python manage.py test_hooks --payment-delay 11                    # 模擬決済の応答遅延（秒）
docker compose exec app python manage.py test_hooks --payment-fault connection_error      # 接続不可・応答不正
docker compose exec app python manage.py test_hooks --fail-order-confirmation             # 注文確定途中の障害
docker compose exec app python manage.py test_hooks --clear                               # すべて解除
```

`--payment-fault` の値: `connection_error`, `invalid_result`, `approved_missing_reference`, `approved_invalid_reference`, `missing_result`, `missing_processed_at`, `declined_missing_reason`。

### 5. 自動テスト・静的解析

| 目的 | コマンド |
| --- | --- |
| 静的解析（PEP 8、指摘0件。NFR-EN-11） | `docker compose exec app ruff check .` |
| 単体試験（実施対象のみ） | `python .github/run_scoped_tests.py --repo-root . --kind unit --spec reports/unit-test/scoped-command-spec.json` |
| 結合試験（実施対象のみ） | `python .github/run_scoped_tests.py --repo-root . --kind integration --spec reports/integration-test/scoped-command-spec.json` |

テスト用 DB は使い捨てとし、`DB_HOST`・`DB_PORT`・`DB_NAME`・`DB_USER`・`DB_PASSWORD` を一時コンテナへ向ける（pytest-django はテスト用データベースを作成・破棄する）。本番 DB・本番の資格情報・本番データは使用しない。テスト実行環境では `MINICOMMERCE_ENV=test`（または `development`）と `DJANGO_SECRET_KEY`（試験用の任意値）を設定する（未設定の場合は本番相当として起動し、`DB_ENGINE=sqlite` 等は拒否される）。

### 6. ログ

アプリケーションログ（アクセス・アプリケーション・エラー・外部連携・ジョブ）は JSON Lines で標準出力へ出力する（`LOG_FILE` 指定時はファイルにも出力）。パスワード・ログイン状態を示す情報・メールアドレス・氏名・住所・電話番号は出力しない。応答ヘッダー `X-Request-ID` の値でログを追跡できる。
