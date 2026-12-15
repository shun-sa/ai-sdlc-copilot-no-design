# MiniCommerce アプリケーション（開発・検証環境 ENV-01 手順）

稼働確認用：決済・出荷は模擬です。実際の支払・商品発送は行いません（業務要件 BCN-02）。

## 1. 構成

| 項目 | 内容 |
| --- | --- |
| 言語・FW | Python 3.12 / Django 5.2 LTS（5.2.20）/ Django REST Framework 3.18（3.18.3） |
| DB | PostgreSQL 16（Docker Compose の `db` サービス。ホストへポートを公開しない。アプリケーションからは Compose の内部ネットワークで接続） |
| 実行 | Docker Compose（`app`・`db`）。`app` は gunicorn で http://localhost:8000（ループバックアドレスだけに公開） |
| 画面 | Django テンプレート（外部 CDN なし）。全画面に検証用途の表示（UI-44） |
| API | `/api`（管理者用は `/api/admin`）。JSON（UTF-8）、`Authorization: Bearer <token>` |
| 版の固定（VUL-10） | Python パッケージは推移的依存を含め全件を `app/requirements.txt` に `==` で固定（イメージでは `--no-deps` で導入し `pip check` で整合確認）。ベースイメージは `python:3.12.16-slim-trixie`・`postgres:16.16-trixie` をダイジェスト付きで固定。更新時は版とダイジェストを同時に変更し、脆弱性照合をやり直す |

## 2. 環境ごとの設定（秘密情報を含む）

1. リポジトリルートで `.env.example` を `.env` にコピーし、値を設定する（`.env` はコミットしない）。
   - `MC_ENVIRONMENT`：必須（既定値なし）。`development` / `test` / `production` のいずれか。未設定ではアプリケーションも
     `docker compose` も起動しない（本番で開発用設定のまま動くことを防ぐ）。ENV-01 は `development`
   - `DJANGO_SECRET_KEY`：長い乱数（例 `python -c "import secrets; print(secrets.token_urlsafe(50))"`）
   - `MC_DB_USER` / `MC_DB_PASSWORD`：検証用 DB の利用者名・パスワード（任意の値）
   - Windows で作成する場合は改行コードを LF にする
2. 本番相当（`MC_ENVIRONMENT=production`）では `DJANGO_DEBUG=true`・`MC_TEST_HOOKS_ENABLED=true`・秘密鍵未設定のいずれでも起動しない。
   Cookie の Secure 属性・HTTPS へのリダイレクトは production のときだけ有効になる。

DB 接続先は環境変数（`MC_DB_ENGINE` / `MC_DB_HOST` / `MC_DB_PORT` / `MC_DB_NAME` / `MC_DB_USER` / `MC_DB_PASSWORD`）で切り替える。
`MC_DB_HOST` 未設定時は SQLite（`MC_SQLITE_PATH`、既定 `app/db.sqlite3`）を使うため、Docker なしの一時 DB でも動作する。
Docker を使わずに `manage.py` や `pytest` を実行する場合も `MC_ENVIRONMENT`（例 `test`）を設定する。
pytest-django は接続先とは別の使い捨てテスト DB を作成する。

## 3. 構築・起動・停止・初期化（受領補足条件 2.4 のコマンド。作業ディレクトリはリポジトリルート）

```text
docker compose build                       # 依存取得・ビルド（外部接続はこの時のみ）
docker compose up -d                       # 起動（起動時に migrate も適用される）
docker compose exec app python manage.py migrate
docker compose exec app python manage.py load_initial_data seed/initial_data.json --reset
docker compose exec app ruff check .       # 静的解析（指摘0件）
docker compose exec app pytest             # 自動テスト（単体・結合を1コマンドで実行）
docker compose down                        # 停止（DB も破棄する場合は down -v）
```

ネットワーク（NFR-SC-26、DIF-07）：ENV-01 は開発者の PC 内からのみ接続する。`db` はホストへポートを公開せず、
`app` は `127.0.0.1:8000` だけに公開する。DB を直接操作する場合は `docker compose exec db psql -U <MC_DB_USER> -d minicommerce` を使う。

## 4. 初期データ一括投入（FR-060）

`python manage.py load_initial_data <定義ファイル> [--reset]`

- 終了コード：成功 0、失敗 1。成功・失敗とも監査ログ（`initial_data_load`、利用者なし、発生日時＝投入時刻）を1件記録する。
- 指定できるのは定義ファイル（1件）と `--reset` だけ。それ以外の指定（Django 標準の `--verbosity` 等を含む）は失敗（E-060-01）。
- `--reset`：監査ログ以外の全データを削除してから投入する（検証環境の初期化専用。本番では実行しない）。
- 違反が1件でもあれば何も削除・投入せず、違反の全件（データ名・行番号・項目名・理由。値は表示しない）を示す。
- 定義ファイル：UTF-8 の JSON。`app/seed/initial_data.json` は架空の値だけの **検証環境（ENV-01）専用サンプル** で、
  検証用アカウントの平文パスワードを含む。**本番環境では使用しない**。本番の初期データ（管理者の初期パスワードを含む）は
  運用者が本システムの外で管理者ごとに異なる値（NFR-SC-16 の条件）で作成・保管する（DCN-08、VUL-08）。
  `seed/` はコンテナイメージに含めない（`.dockerignore`）。ENV-01 では compose.yaml のバインドマウントで参照する。

| キー | 行の項目（? は任意） |
| --- | --- |
| `users` | `email`, `password`（平文。保存時は一方向ハッシュ）, `name`, `role`（`buyer` / `admin`） |
| `suppliers` | `code`, `name` |
| `categories` | `code`, `name`, `parent_code?`, `display_order?`（既定0） |
| `products` | `code`, `name`, `description?`, `visibility?`（`public` / `private`、既定 `public`）, `category_codes?`, `registered_at?`（ISO 8601。オフセットなしは JST） |
| `skus` | `sku`, `product_code`, `supplier_code`, `spec_name`, `price`, `stock_quantity` |
| `coupons` | `code`, `name`, `discount_type`（`fixed` / `percent`）, `discount_value`, `min_purchase_amount?`, `valid_from`, `valid_to` |

## 5. Web API

| 機能 | メソッド・パス | 成功 |
| --- | --- | --- |
| FR-001 会員登録 | `POST /api/users` | 201 |
| FR-002 ログイン | `POST /api/auth/login` | 200（`token`, `expires_at`, `user`） |
| FR-003 ログアウト | `POST /api/auth/logout` | 204 |
| FR-004 ログイン利用者情報 | `GET /api/auth/me` | 200 |
| FR-010 商品分類一覧 | `GET /api/categories` | 200（配列） |
| FR-011 商品一覧検索 | `GET /api/products?category_id=&keyword=&sort=newest\|price_asc\|price_desc\|name&page=` | 200 |
| FR-012 商品詳細 | `GET /api/products/{product_id}` | 200 |
| FR-020 カート照会 | `GET /api/cart` | 200 |
| FR-021 明細追加 | `POST /api/cart/items` `{"sku_id", "quantity"}` | 200 |
| FR-022 数量変更 | `PATCH /api/cart/items/{cart_item_id}` `{"quantity"}` | 200 |
| FR-023 明細削除 | `DELETE /api/cart/items/{cart_item_id}` | 200 |
| FR-024 クーポン適用 | `POST /api/cart/coupon` `{"coupon_code"}` | 200 |
| FR-025 クーポン解除 | `DELETE /api/cart/coupon` | 200 |
| FR-030 注文確定 | `POST /api/orders` `{"recipient_name", "postal_code", "prefecture_code"("01"〜"47"), "address1", "address2", "phone"}` | 201 |
| FR-031 支払 | `POST /api/orders/{order_id}/payment` `{"instruction": "approve"\|"decline"}`（省略時 approve） | 200 |
| FR-032 注文履歴 | `GET /api/orders?page=` | 200 |
| FR-033 注文詳細 | `GET /api/orders/{order_id}` | 200 |
| FR-034 キャンセル | `POST /api/orders/{order_id}/cancel` | 200 |
| FR-040 在庫単位一覧 | `GET /api/admin/skus?sku=&product_name=&supplier_id=&low_stock_only=true\|false&page=` | 200 |
| FR-041 注文一覧検索 | `GET /api/admin/orders?order_number=&status=..(複数可)&ordered_from=YYYY-MM-DD&ordered_to=&buyer_email=&page=` | 200 |
| FR-042 注文詳細（管理） | `GET /api/admin/orders/{order_id}` | 200 |
| FR-043 出荷登録 | `POST /api/admin/orders/{order_id}/shipment` `{"tracking_number"?}` | 200 |
| FR-044 配達完了登録 | `POST /api/admin/orders/{order_id}/delivery` | 200 |
| FR-045 キャンセル（管理） | `POST /api/admin/orders/{order_id}/cancel` | 200 |

エラー応答：`{"error": {"code", "message", "details": [{"field", "reason"}], "context": {}}}`。
主なコード：`VALIDATION_ERROR`(400)、`AUTHENTICATION_REQUIRED` / `INVALID_CREDENTIALS`(401)、`PERMISSION_DENIED`(403)、
`PRODUCT_NOT_FOUND` / `SKU_NOT_FOUND` / `CART_ITEM_NOT_FOUND` / `ORDER_NOT_FOUND` / `RESOURCE_NOT_FOUND`(404)、
`EMAIL_ALREADY_REGISTERED` / `QUANTITY_LIMIT_EXCEEDED` / `INSUFFICIENT_STOCK` / `PRODUCT_NOT_AVAILABLE` / `CART_EMPTY` /
`COUPON_ALREADY_APPLIED` / `COUPON_NOT_FOUND` / `COUPON_NOT_YET_VALID` / `COUPON_EXPIRED` / `COUPON_MINIMUM_NOT_MET` /
`INVALID_ORDER_STATUS` / `PAYMENT_DECLINED`(409)、`INTERNAL_ERROR`(500)、`PAYMENT_SERVICE_ERROR`(502)。

コード値：利用者区分 `buyer` / `admin`、注文状態 `created` / `paid` / `shipped` / `delivered` / `cancelled`、
割引方式 `fixed` / `percent`、カート状態 `active` / `ordered`、決済結果 `approved` / `declined` / `error`、
監査イベント `login_success` / `login_failure` / `logout` / `initial_data_load`、監査結果 `success` / `failure`、
クーポン適用不可理由 `not_yet_valid` / `expired` / `below_minimum` / `cart_empty`。

## 6. 試験用の状態（NFR-OM-06。ENV-01 専用）

`.env` で `MC_TEST_HOOKS_ENABLED=true`（`MC_ENVIRONMENT` が production 以外）のときだけ有効。無効時は 404。

| 状態 | API |
| --- | --- |
| (1) 現在日時の固定（秒未満可） | `PUT /api/test-support/clock` `{"now": "2027-04-30T23:59:59.900+09:00"}`／解除は `DELETE` |
| (2) 模擬決済の遅延・接続不可・応答不正 | `PUT /api/test-support/payment-mock` `{"mode": "normal\|unreachable\|invalid_result\|missing_result\|missing_reference\|malformed_reference\|missing_processed_at\|missing_decline_reason", "delay_seconds": 12}` |
| (3) 注文確定途中の更新障害 | `PUT /api/test-support/failures` `{"order_placement": true}` |
| 全状態の解除 | `DELETE /api/test-support/state` |

`missing_reference` / `malformed_reference` は承認、`missing_decline_reason` は否認の指示と組み合わせて使う。
模擬決済の応答待ち上限は 10 秒で固定（要件 FR-031・IFR-001。環境変数では変更できない）。待ち上限の超過は (2) の遅延（例 `delay_seconds: 12`）で再現する。

## 7. ログ

アプリケーションログは JSON Lines で標準出力へ出力する（`timestamp`, `level`, `request_id`, `method`, `path`, `status`,
`user_id`, `duration_ms` ほか）。要求ヘッダー `X-Request-ID` を引き継ぎ（無ければ生成）、応答ヘッダーにも付与する。
パスワード・トークン・メールアドレス・氏名・住所・電話番号、検索条件（クエリ文字列）は出力しない。監査ログは DB（`mc_audit_log`）。

アプリケーションログ（LOG-01）は、処理（URL ごとの機能）の開始時に `process_start`、終了時に `process_end`
（`result`：`success` / `failure`、失敗時は `error_kind`：`input` / `authentication` / `authentication_failure` /
`permission` / `not_found` / `business` / `external` / `system` と `error_code`）を出力する。処理名 `process` は URL 名
（例 `api:cart-items`、`web:cart`）で、パスパラメータ・検索条件は含めない。業務エラー・入力エラー・認証エラー・権限エラー・
対象なしエラーの応答時は `request_rejected`（`error_kind`・`error_code`）もあわせて出力する。

## 8. 処理能力の増強（NFR-PF-16。プログラムの変更なし）

利用者の状態（画面のログイン状態＝DB セッション、Web API のログイン状態、カートの内容）はすべてデータベースに保存し、
アプリケーションのプロセス内には持たない。このため、処理能力を増強（ワーカーの追加・再起動）しても失われない。

増強は設定の変更だけで行う（イメージ定義・ソースコードは変更しない）。作業ディレクトリはリポジトリルート。

1. `.env` の `WEB_CONCURRENCY`（gunicorn のワーカープロセス数。既定 3）を増やす。目安は「CPU コア数 × 2 ＋ 1」。
   現行想定の 2 倍の業務量（同時 310 利用者、注文確定 480 件/時）に対しては、既定値の 2 倍（6）を起点とする。
   1 ワーカーあたりの同時処理数を増やす場合は `GUNICORN_CMD_ARGS`（例 `--threads 2`）を設定する。
2. データベースの同時接続数を確認する。アプリケーションの最大同時接続数は「`WEB_CONCURRENCY` × スレッド数」で、
   PostgreSQL の既定の上限（100）未満に収める。
3. `docker compose up -d` を実行する（`app` コンテナが新しい設定で再作成される。イメージの再構築は不要）。
4. 反映を確認する：`docker compose logs app` に、設定したワーカー数ぶんの `Booting worker` が出力されていること。
   商品一覧画面（http://localhost:8000/）が表示され、増強前からのログイン状態・カートの内容が残っていること。
5. 元に戻す場合は、`.env` の値を戻して `docker compose up -d` を実行する。

複数のサーバー（コンテナ）への分散と負荷分散装置の追加は、本番基盤の選定（NOQ-01、NCN-01）後に構成として追加する。
利用者の状態をデータベースに保存するため、この場合もプログラムの変更は不要である。

## 9. プログラムの更新と切戻し（ENV-01。NFR-OM-15）

ENV-01（開発・検証環境）での手順。本番運用手順書（プログラムの更新と切戻しを含む）は本番基盤の選定後に作成する
（NFR-OM-19）。更新は計画停止の時間帯（NFR-AV-03）に行い、所要時間（更新と、失敗時の切戻しを含めて 120 分以内）を計測する。
作業ディレクトリはリポジトリルート。更新直前のデータの保存先はリポジトリの外のディレクトリとし（以下 `<保存先>`）、
作業の完了後に削除する。データは ENV-01 の架空のデータだけを扱い、本番環境のバックアップを ENV-01 へ戻さない（NFR-SC-25）。

### 9.1 更新（データ構造の変更の適用を含む）

```text
（1）開始時刻を記録する          PowerShell: Get-Date -Format o ／ sh: date -Iseconds
（2）更新前の版を記録する        git rev-parse HEAD                       # 以下 <更新前の版>
（3）アプリケーションを停止する  docker compose stop app                  # db は起動したまま
（4）更新直前のデータを保存する
     docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f /tmp/mc-before-update.sql'
     docker compose cp db:/tmp/mc-before-update.sql <保存先>/mc-before-update.sql
（5）プログラムを更新する        git checkout <更新後の版>
                                 docker compose build app                 # 依存ライブラリの変更を反映
（6）起動する                    docker compose up -d                     # 起動時に migrate がデータ構造の変更を適用
（7）確認する                    docker compose exec app python manage.py migrate --check   # 終了コード 0（未適用なし）
                                 商品一覧画面 http://localhost:8000/ が表示されること
（8）終了時刻を記録し、所要時間（終了時刻 − 開始時刻）を記録する
```

（6）（7）で起動・確認に失敗した場合は 9.2 の切戻しを行う。

### 9.2 切戻し（更新前のプログラムと更新直前のデータの状態へ戻す）

```text
（1）開始時刻を記録する
（2）アプリケーションを停止する  docker compose stop app
（3）データを更新直前の状態へ戻す（データベースを作り直し、9.1（4）で保存したデータを読み込む）
     docker compose cp <保存先>/mc-before-update.sql db:/tmp/mc-before-update.sql
     docker compose exec -T db sh -c 'dropdb -U "$POSTGRES_USER" --force "$POSTGRES_DB" && createdb -U "$POSTGRES_USER" -T template0 -E UTF8 "$POSTGRES_DB" && psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 -q -o /dev/null -f /tmp/mc-before-update.sql'
                                 # 終了コード 0 であること（誤りがあれば 0 以外で止まる）
（4）プログラムを更新前の版へ戻す  git checkout <更新前の版>
                                   docker compose build app
（5）起動する                    docker compose up -d                     # データ構造は更新前の版と一致するため migrate は変更なし
（6）確認する                    docker compose exec app python manage.py migrate --check   # 終了コード 0
                                 商品一覧画面が表示され、注文・カート・利用者が更新直前の状態であること
                                 （更新後に作成された注文・ログイン状態は残らない）
（7）終了時刻を記録し、所要時間を記録する
```

完了後の後片付け：`docker compose exec db rm -f /tmp/mc-before-update.sql`、`<保存先>/mc-before-update.sql` を削除する。
