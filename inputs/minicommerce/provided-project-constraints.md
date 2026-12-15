# MiniCommerce：受領済みプロジェクト指定・補足条件

## 1. 文書の位置付け・出典

- 本書は開発開始前の入力資料です。要件定義Agentが作成する入力対応記録や、設計・実装の実行結果ではありません。
- 出典は、受領した `no-design.zip` 内の `project-ai-steering.md`（文書ID DOC-PROJECT-AI-STEERING-001、版1.0）に既に記載されていたAPI表現・実行条件等です。外部の追加資料は必要ありません。
- 2026-12-12に入力対応記録へ移した既存記載を、2026-12-13に本書へ移しました。数値・優先度・UC/ACの既存判定は維持しています。2026-12-14にカート生成条件の矛盾を解消し、模擬決済を実出荷なしの稼働確認に限定し、対象外機能IDをOOS系列へ整理しました。旧データ主IDと旧外部IF主IDの参照は現行のDR/IFRへ整合済みです。
- 要求内容の正本は [要件索引](../../docs/requirements/requirements.md) から参照する分割要件・全UCです。[Project AI Steering](../../.github/project-context/project-ai-steering.md) は事前前提・制約の索引です。本書の既存表現で正本が後続工程へ委ねた事項を新たに確定したことにはしません。
- 存在しないAPI別資料には依存しません。未記載のエンドポイント・APIエラーコード・context詳細は、正本の要求・UC/ACの範囲で後続工程にて具体化します。将来の設計書・判断ID・実装・テスト結果は含めていません。

業務要件BCN-02が今回の利用範囲の正本です。本番相当の環境を含め実金銭取引・実出荷は行いません。模擬決済の支払済・出荷済・配達完了は架空注文の検証状態です。全画面にUI-44の検証用途表示を適用します。

## 2. 受領済みのプロジェクト指定


### 2.1 API・日時・金額の既存指定

| 項目 | PJ固有ルール | 関連要件・引継ぎ根拠 |
| --- | --- | --- |
| API Style | REST／JSON。ベースパス `/api`（管理者用は `/api/admin`）。要求本文・応答本文は JSON（UTF-8）。エンドポイントの具体化は `docs/requirements/functional_requirements.md` 6章の機能を根拠に後続工程の担当者へ引き継ぐ | FR-001〜FR-045 |
| Request Correlation | 要求ヘッダー `X-Request-ID` を受け取った場合はその値を引き継ぎ、無い場合は生成する。応答ヘッダー `X-Request-ID` に付与し、ログの `request_id` に出力する | 本書2.2のログ指定 |
| Date / Time | ISO 8601、`+09:00` 付き（例 `2027-04-01T10:00:00+09:00`）。基準タイムゾーンは JST（Asia/Tokyo）。日付のみの入力（FR-041 の `ordered_from`／`ordered_to`）は `YYYY-MM-DD`（JST、両端の日を含む） | NFR-EN-04 |
| Error Response | `{"error": {"code": "ERROR_CODE", "message": "利用者向け文言", "details": [{"field": "項目名", "reason": "理由"}], "context": {}}}`。`details`（入力エラーの項目別内容）は無い場合空配列。`VALIDATION_ERROR` は不備のある全項目を列挙する。`context` は業務エラーの機械判読用情報で、該当なしは空オブジェクト。contextの未記載の詳細は `docs/requirements/functional_requirements.md` 6章・10章と各UCの合否条件に基づき後続工程の担当者が具体化する。スタックトレース・SQL を含む内部情報は返さない | 機能要件10章、NFR-SC-10 |
| Pagination | クエリ `page`（1以上の整数、既定1。整数でない・1未満は `VALIDATION_ERROR`）。応答形式 `{"results": [...], "page": 1, "page_size": 20, "total_count": 0, "total_pages": 0}`。`page_size` は FR-011・FR-032・FR-041 が20件、FR-040 が50件。総ページ数を超える `page` は `results` を空配列で返す（エラーにしない）。FR-010 はページング形式を用いず全件を配列で返す（0件は空配列） | FR-010, FR-011, FR-032, FR-040, FR-041, NFR-PF-08 |
| Authentication Header | `Authorization: Bearer <token>`。トークンは FR-002 で発行し、有効期間は発行から24時間、FR-003 で無効化する。認証不要の API は FR-001, FR-002, FR-010, FR-011, FR-012。認証要の API でトークンが無い・無効・期限切れの場合は `AUTHENTICATION_REQUIRED`（401） | FR-002, FR-003, NFR-SC-08 |
| Amount | 金額は整数の円（JSON number）。端数は各計算段階で1円未満切り捨て。通貨は日本円のみ。税抜価格（`price`, `unit_price`, `min_price`）と税込価格（`price_incl_tax`, `min_price_incl_tax`）を項目名で区別する | BR-06〜BR-09, BR-17, FR-026 |
| Success Status | 登録系（FR-001, FR-030）は 201、ログアウト（FR-003）は 204（本文なし）、その他は 200。カート系（FR-021〜FR-025）は更新後のカート表現（FR-020 と同じ形）を返す。購入者の注文更新系（FR-030, FR-031, FR-034）は注文詳細表現（FR-033 と同じ形）、管理者の注文更新系（FR-043, FR-044, FR-045）は管理者向け注文詳細表現（FR-042 と同じ形）を返す | FR-020, FR-033, FR-042 |
| HTTP Status Mapping | 400 入力エラー（ERR-01）、401 認証エラー（ERR-04）・認証失敗（ERR-05）、403 権限エラー（ERR-03）、404 対象なしエラー（ERR-06）、409 業務エラー（ERR-02）、500 システムエラー（ERR-08）、502 外部連携エラー（ERR-07）。個別エラーの意味と判定順序は `docs/requirements/functional_requirements.md` 6章・10章と各UCを参照し、未記載のAPIコード対応は後続工程の担当者が具体化する | functional_requirements.md（ERR-01〜ERR-08） |


別のAPI仕様書は入力に含まれない。エンドポイント・未記載のエラーコード・context詳細は、既存の機能・非機能・データ要件とUC/ACを変更せずに後続工程の担当者が具体化する。

### 2.2 エラー・ログ・監視の既存指定

#### 2.2.1 Error Handling

- 利用者向けエラーの意味・通知条件は `docs/requirements/functional_requirements.md` 10章と各機能・UCに従い、日本語の `message` で返す。個別のAPIエラーコードは未提供資料から補完せず、記載済み要求に基づいて具体化する。画面では入力エラーを該当項目の近傍に、業務エラーを画面上部のメッセージ領域に表示する（`docs/requirements/ui_report_requirements.md`）。
- 複数のエラーに該当する場合の判定順序：①認証（401）→②権限（403）→③入力形式（400）→④対象の存在・所有（404）→⑤状態（409）→⑥業務ルール（409）。先に該当したエラーを返す。各機能内の判定順は `docs/requirements/functional_requirements.md` の各 FR に従う。
- エラー時は、その操作によるデータ変更を残さない。ただし FR-031 の否認（`PAYMENT_DECLINED`）・外部連携エラー（`PAYMENT_SERVICE_ERROR`）では決済記録（結果 `declined`／`error`）を登録し、注文は `created` のままとする（IFR-001）。FR-002 のログイン失敗（`INVALID_CREDENTIALS`）では監査ログ（`login_failure`）を記録する。
- 決済サービス（模擬）への要求は応答待ち最大10秒とし、自動再送しない（二重決済防止）。再実行は購入者の操作で行う。
- 同時実行の結果は逐次実行した結果と同じになること（在庫数量は0未満にならない、承認済み決済は1注文につき最大1件、同一カートの二重送信で作成される注文は1件）。

#### 2.2.2 Logging

- Required Fields: `timestamp`, `level`, `request_id`, `method`, `path`, `status`, `user_id`（ログイン時）, `duration_ms`
- Prohibited Fields: パスワード、認証トークン、メールアドレス、氏名、住所、電話番号（NFR-SC-06）
- Log Format: JSON Lines（1行1イベント、UTF-8）（NFR-OM-01）。アプリケーションログの保管は90日（NFR-OM-02）
- Masking: 禁止項目はマスキングではなく出力しない。`Authorization` ヘッダーと要求本文をそのままログに出力しない
- 監査ログ（DR-015）：ログイン成功・失敗、ログアウト、初期データ一括投入をアプリケーションログとは別に DB へ記録する（event_type は CD-07。保管1年、NFR-OM-03）

#### 2.2.3 Monitoring

- Required Metrics: 死活監視（1分間隔）、5xx 応答率、応答時間の95パーセンタイル（照会系 API 1.0秒以内：NFR-PF-01、更新系 API 2.0秒以内：NFR-PF-02、画面表示 2.0秒以内：NFR-PF-03）、ディスク使用率（80% 超で異常）。本番環境は運用時に設定し、検証環境は対象外
- Alert / SLO Reference: `docs/requirements/non_functional_requirements.md`（NFR-AV-02 月間稼働率 99.0%以上、NFR-PF-01〜NFR-PF-04、監視要件）

### 2.3 セキュリティ・データの既存指定

#### 2.3.1 Security

- Authentication: メールアドレス＋パスワード。API は認証トークン（Bearer、推測困難な乱数 128ビット以上相当、有効期間24時間、ログアウトで無効化、多重ログイン可）。画面はログインセッション（無操作30分で切断、Cookie に HttpOnly 属性、本番は Secure 属性も付与）。パスワードはソルト付き一方向ハッシュで保存する。アカウントロック・試行回数制限は行わない（OOS-11）。NFR-SC-01, NFR-SC-08, NFR-SC-09
- Authorization: ロール（`buyer`／`admin`）と対象データの所有者を、全 API・全画面でサーバー側で判定する（NFR-SC-03）。admin は購入機能（カート・注文確定・支払）を利用できない。buyer は自分の注文に限り参照・支払・キャンセルできる（PRM-01）。全入力をサーバー側で検証する（NFR-SC-04）。画面出力のエスケープと画面からの更新操作の CSRF 対策を行う（NFR-SC-05）
- Network Constraint: 外部インターネットに接続せずに起動・動作すること（コンテナイメージ・依存パッケージの取得時を除く）。外部 CDN を使わない（NFR-EN-05）。本番環境は HTTPS（TLS 1.2以上）のみ、検証環境は HTTP を許容（NFR-SC-02）
- Secret Management: 秘密鍵・DB パスワードは環境変数で与え、ソースコード・リポジトリに含めない。`.env` はリポジトリに含めず、`.env.example`（実値なし）を置く（NFR-SC-07）

#### 2.3.2 Data

- Primary Data Store: PostgreSQL 16（Docker Compose の `db` サービス、ポート 5432）
- Transaction Boundary: 注文確定（FR-030）、支払結果の反映（FR-031）、キャンセル（FR-034, FR-045）、出荷登録（FR-043）、配達完了登録（FR-044）、初期データ一括投入（FR-060）は、それぞれ全成功か無変更のどちらかになること
- Sensitive Data Classification: CLS-01 公開、CLS-02 社外秘、CLS-03 機密（個人情報：利用者のメールアドレス・氏名、配送先の全項目）、CLS-04 厳秘（パスワードハッシュ）（`docs/requirements/data_requirements.md`）
- Retention / Deletion Reference: `docs/requirements/data_requirements.md`（保存期間：注文関連データは注文日から7年）、`docs/requirements/non_functional_requirements.md`（NFR-OM-02, NFR-OM-03, NFR-LG-03）

### 2.4 実行・試験コマンドの既存指定

受領済みの起動・投入・静的解析の指定を維持する。試験コマンドは2026-12-15の比較実験範囲に合わせ、実施対象ノードを固定するRunnerに更新する。
作業ディレクトリはリポジトリルート、appコンテナ内の作業先はリポジトリのapp/に対応します。
既存の要件数量・条件・終了コードを維持する。試験の対象／対象外、実行環境のマウント、証跡は `docs/ai-sdlc/experiment-execution-scope.md` に従う。大規模データや長時間測定を機能検証の開始条件にしない。

| Purpose | Command | Working Directory | Notes |
| --- | --- | --- | --- |
| Dependency Install | `docker compose build` | リポジトリルート（`compose.yaml` のある場所） | 依存パッケージをコンテナイメージに取り込む（外部接続を許容するのはこの時のみ） |
| Build | `docker compose build` | リポジトリルート（`compose.yaml` のある場所） | フロントエンドのビルド工程はない |
| Start | `docker compose up -d` | リポジトリルート（`compose.yaml` のある場所） | app は http://localhost:8000 、db は 5432。コマンド1回で全サービスが起動する（NFR-OM-05） |
| Migrate | `docker compose exec app python manage.py migrate` | リポジトリルート（`compose.yaml` のある場所） | `app` コンテナの作業ディレクトリで実行される |
| Seed | `docker compose exec app python manage.py load_initial_data seed/initial_data.json --reset` | リポジトリルート（`compose.yaml` のある場所） | FR-060。`--reset` 指定時は監査ログ以外の全データ（注文・カート・決済記録・状態履歴を含む）を削除してから投入。定義ファイルに違反がある場合は削除も投入も行わない。成功・失敗とも監査ログ（`initial_data_load`、`user_id` は空）を1件記録する。終了コードは成功時0、失敗時0以外。指定しない場合は既存データに追加（NFR-OM-04） |
| Lint / Static Check | `docker compose exec app ruff check .` | リポジトリルート（`compose.yaml` のある場所） | 指摘0件（NFR-EN-11） |
| Unit Test | `python .github/run_scoped_tests.py --repo-root . --kind unit --spec reports/unit-test/scoped-command-spec.json` | リポジトリルートを参照できる実行環境 | 実施対象だけを実行。分岐coverageは同じ実行から出力 |
| Integration Test | `python .github/run_scoped_tests.py --repo-root . --kind integration --spec reports/integration-test/scoped-command-spec.json` | リポジトリルートを参照できる実行環境 | 全実施対象を実行。対象外はEXCLUDEDで記録 |

### 2.5 外部連携・環境の既存指定

| System / Constraint | 内容 | Mock / Real | 指定元・根拠 |
| --- | --- | --- | --- |
| 決済サービス（EXT-01、IFR-001 決済要求（売上確定）） | 支払（FR-031）で注文番号・決済金額（注文の合計金額、整数円）・通貨 `JPY`・模擬決済指示（`approve`／`decline`、既定 `approve`）を渡し、結果（`approved`／`declined`）・取引参照番号（`approved` 時 `MOCK-`＋英数字16桁）・否認理由コード（`declined` 時 `DECLINED`）・処理日時を受け取る。本システム内の模擬機能として実装し、外部ネットワークに接続しない。1秒以内に応答し、`approve`→承認、`decline`→否認を返す。応答待ち最大10秒、自動再送なし 模擬承認は実入金を意味せず、本番相当の環境でも実出荷を伴わない稼働確認に限る（業務要件BCN-02）。 | MOCK | `docs/requirements/external_interface_requirements.md`（IFR-001）、FR-031 |
| Network | 外部インターネットに接続せずに起動・動作すること（コンテナイメージ・依存パッケージの取得時を除く）。外部 CDN を使わない | N/A | NFR-EN-05 |
| その他の外部システム | メール送信・配送業者・会計システムとは連携しない | N/A | `docs/requirements/external_interface_requirements.md`（1.3） |
