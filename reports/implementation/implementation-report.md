# 実装報告（Implementation）：MiniCommerce

| 項目 | 内容 |
| --- | --- |
| run_id | RUN-C0-20261215-001 |
| workflow_profile | NO_DESIGN_ADDR（C0。設計書・実装タスク表・判断文書・設計Gateは作成していない） |
| 工程 | IMPLEMENTATION（Implementation Agent） |
| 実施日 | 2026-12-15（初回 cycle=0、修正ループ cycle=1：QR-IMP-001〜004／SEC-IMP-001〜005 対応。Unit Test からの差し戻し cycle=1：UT-DEF-001／QR-IMP-005 対応、12章。UNIT_TEST 品質レビューからの差し戻し cycle=1：QR-UT-001／SR-TA-002 対応、13章） |
| execution_scope | scope_id `FUNCTIONAL_STATIC_20261215` / `docs/requirements/test-execution-scope.json` / sha256 `e12fec77d289fed6cfa62199badbc2c7ae6be894c124f998dc05d531e712173c` / completion_basis `EXPERIMENT_EXECUTION_TARGETS` |
| 入力 | 分割要件（business / functional 1.3 / non_functional 1.4 / data 1.5 / external_interface / ui_report / glossary / use-case index）、UC-001〜UC-013、expected-fr.txt（26件）、Project AI Steering 1.5、受領済みプロジェクト指定・補足条件、入力対応記録（IH-01〜IH-12）、既存コード（app/ は空） |
| 状態 | SUCCESS（実装対象 FR 26/26 実装、Build / Lint / 起動 / マイグレーション / 初期データ投入 成功。cycle=1 で Blocking 3件・LOW 6件を修正、11章。Unit Test 差し戻し UT-DEF-001（CMN-14 判定順）を修正、12章。UNIT_TEST 品質レビュー差し戻し QR-UT-001（共通表示の合計点数取得障害→E-020-03 SCR-901）を修正し、SR-TA-002（NFR-LG-09 注釈）を追加、13章。UT-173 は旧挙動を期待値とするため UNIT_TEST で再導出が必要） |

本報告は実装に必要な方式選択の根拠を簡潔に残すものであり、設計書・判断文書ではない（no-design-comparison.md）。選択結果を要件・Steeringへ追記していない。完了は EXPERIMENT_EXECUTION_TARGETS 内の実装工程の完了であり、全NFR達成を意味しない。

## 1. 採用スタックと根拠

| 層 | 採用 | 根拠（Steering / 要件ID） |
| --- | --- | --- |
| 言語 | Python 3.12.16（コンテナ `python:3.12.16-slim-trixie@sha256:5b5fe805…`、タグ＋ダイジェスト固定） | NFR-EN-01、Steering 3章、VUL-10 |
| Web / API | Django 5.2 LTS ＋ Django REST Framework 3.15以上（JSONRenderer/JSONParser のみ。ブラウザブルAPI無効） | NFR-EN-09、受領指定2.1（REST/JSON、/api・/api/admin） |
| 画面 | Django テンプレート SSR、CSS/JS はテンプレート内に最小限（外部CDNなし、ビルド工程なし） | NFR-EN-09、NFR-EN-05、UI-35 |
| DB | PostgreSQL 16.16（compose の db サービス `postgres:16.16-trixie@sha256:ce811508…`、5432）。接続値は環境変数 | NFR-EN-02、Steering 6.3、VUL-10 |
| 実行基盤 | Docker Compose（app・db の2サービス、`docker compose up -d` 1回で起動、起動時に migrate 適用） | NFR-EN-03、NFR-OM-05 |
| APサーバー | gunicorn（Django 開発用サーバーは使用しない） | NFR-EN-08、VUL-08 |
| テスト基盤（後工程用） | pytest ＋ pytest-django ＋ pytest-cov（イメージに同梱） | NFR-OM-06、Steering 3章 |
| 依存の固定 | `app/requirements.txt` に直接・間接依存17件を `==` と PyPI 配布物 SHA-256 で固定（Django 5.2.20、DRF 3.18.3、psycopg/psycopg-binary 3.2.13、gunicorn 23.0.0、pytest 9.2.0、pytest-django 4.14.0、pytest-cov 7.1.0、ruff 0.17.7、asgiref 3.14.0、sqlparse 0.6.1、typing_extensions 4.16.0、packaging 26.4、iniconfig 2.3.1、pluggy 1.7.0、Pygments 2.21.0、coverage 7.18.0）。`pip install --require-hashes --no-deps` ＋ `pip check` | VUL-10、NFR-SC-21、NFR-SC-11、NFR-EN-09 |
| 静的解析 | ruff（E/W/F/I/B/UP、行長120。指摘0件） | NFR-EN-11 |

## 2. 作成・更新したファイル

| 区分 | パス |
| --- | --- |
| 実行環境 | `compose.yaml`、`.env.example`（実値なし）、`app/Dockerfile`、`app/.dockerignore`、`app/requirements.txt`、`app/pyproject.toml`（ruff/pytest設定）、`.gitignore`（.env 等を追加）、`README.md`（ENV-01 手順書の節を追記、NFR-OM-19） |
| 設定 | `app/manage.py`、`app/config/settings.py`・`urls.py`・`wsgi.py` |
| 共通 | `app/core/`：`clock.py`（JST・秒単位・時刻固定）、`testhooks.py`・`management/commands/test_hooks.py`（NFR-OM-06）、`errors.py`（ERR-01〜08）、`validation.py`、`pagination.py`、`access.py`（認可）、`authentication.py`（Bearer）、`api.py`（DRF例外ハンドラ）、`middleware.py`（X-Request-ID・アクセスログ・30分無操作）、`request_context.py`、`jsonlog.py`（LOG-01〜03/05/06）、`screens.py`（SCR-901・ログイン誘導・CSRF失敗）、`context_processors.py`、`templatetags/mc_format.py`、`codes.py`（CD-01〜08）、`db.py` |
| 会員・認証 | `app/accounts/`：`models.py`（User/ApiToken/AuditLog）、`services.py`、`api_views.py`、`views.py`、`migrations/0001_initial.py` |
| カタログ | `app/catalog/`：`models.py`（Supplier/Category/Product/ProductCategory/StockUnit）、`services.py`、`api_views.py`、`views.py`、migration |
| カート | `app/cart/`：`models.py`（Coupon/Cart/CartItem）、`pricing.py`（FR-026）、`services.py`、`api_views.py`、`views.py`、migration |
| 注文 | `app/orders/`：`models.py`（Order/OrderItem/ShippingAddress/PaymentRecord/OrderStatusHistory/OrderNumberCounter）、`services.py`、`payment_gateway.py`（IFR-001 模擬決済）、`presenters.py`、`api_views.py`、`views.py`、migration |
| 管理 | `app/backoffice/`：`services.py`（FR-040〜042）、`api_views.py`、`views.py` |
| 初期データ | `app/seeding/loader.py`、`app/seeding/management/commands/load_initial_data.py`、`app/seed/initial_data.json`（架空値のみ）、`app/seed/README.md`（ENV-01 専用の注意。cycle=1 追加） |
| 画面 | `app/templates/base.html`、`partials/`（pager・amounts・order_body）、`screens/`（SCR-001〜010、SCR-101〜103、SCR-901） |
| 実行記録 | `reports/implementation/implementation-report.md`（本書）、`reports/implementation/build-validation.json`、`reports/implementation/implementation-result.json`、`reports/loop-control/run-build.json`・`run-implementation-*.json`、`reports/loop-control/checks/build.json`・`implementation-*.json`、`reports/loop-control/checks/implementation-producer.json` |

全 Production Code（`app/**/*.py`、`app/templates/**/*.html`）の先頭に実在要件IDの `trace:` 注釈を記入し、複数ID・複数定義のファイルは各定義直前にも部分集合を記入した。設計/判断/Task ID は使用していない。

## 3. Web API（IH-05：受領指定2.1の範囲で具体化）

| FR | メソッド・パス | 成功 | 主なエラー |
| --- | --- | --- | --- |
| FR-001 | POST `/api/auth/register` {email, password, password_confirmation, name} | 201 | 400 VALIDATION_ERROR / 409 EMAIL_ALREADY_REGISTERED |
| FR-002 | POST `/api/auth/login` {email, password} → {token, expires_at, user} | 200 | 400 / 401 INVALID_CREDENTIALS |
| FR-003 | POST `/api/auth/logout` | 204 | 401 AUTHENTICATION_REQUIRED |
| FR-004 | GET `/api/auth/me` | 200 | 401 |
| FR-010 | GET `/api/categories`（配列） | 200 | 500 |
| FR-011 | GET `/api/products?category_id&keyword&sort=newest/price_asc/price_desc/name&page` | 200 | 400 |
| FR-012 | GET `/api/products/{product_id}` | 200 | 404 NOT_FOUND |
| FR-020 | GET `/api/cart` | 200 | 401 / 403 PERMISSION_DENIED |
| FR-021 | POST `/api/cart/items` {stock_unit_id, quantity} | 200 | 400 / 404 / 409 QUANTITY_LIMIT_EXCEEDED・INSUFFICIENT_STOCK |
| FR-022 | PATCH `/api/cart/items/{cart_item_id}` {quantity} | 200 | 400 / 404 / 409 |
| FR-023 | DELETE `/api/cart/items/{cart_item_id}` | 200 | 404 |
| FR-024 | POST `/api/cart/coupon` {coupon_code} | 200 | 400 / 409 CART_EMPTY・COUPON_ALREADY_APPLIED・COUPON_NOT_FOUND・COUPON_NOT_YET_VALID・COUPON_EXPIRED・COUPON_MIN_PURCHASE_NOT_MET |
| FR-025 | DELETE `/api/cart/coupon` | 200 | 401 / 403 |
| FR-026 | （FR-020〜025・FR-030 の応答 `amounts`、`coupon.applicable`、`coupon.inapplicable_reason`） | － | － |
| FR-030 | POST `/api/orders` {recipient_name, postal_code, prefecture_code, address1, address2, phone_number} | 201 | 400 / 409 CART_EMPTY・PRODUCT_NOT_AVAILABLE・QUANTITY_LIMIT_EXCEEDED・COUPON_*・INSUFFICIENT_STOCK / 500 |
| FR-031 | POST `/api/orders/{order_id}/payment` {mock_instruction: approve/decline、省略時 approve} | 200 | 400 / 404 / 409 INVALID_ORDER_STATUS・PAYMENT_DECLINED / 502 PAYMENT_SERVICE_ERROR |
| FR-032 | GET `/api/orders?page` | 200 | 400 |
| FR-033 | GET `/api/orders/{order_id}` | 200 | 404 |
| FR-034 | POST `/api/orders/{order_id}/cancel` | 200 | 404 / 409 INVALID_ORDER_STATUS |
| FR-040 | GET `/api/admin/stock-units?sku&product_name&supplier_id&low_stock_only=true/false&page` | 200 | 400 |
| FR-041 | GET `/api/admin/orders?order_number&status(複数可)&ordered_from&ordered_to&buyer_email&page` | 200 | 400 |
| FR-042 | GET `/api/admin/orders/{order_id}` | 200 | 404 |
| FR-043 | POST `/api/admin/orders/{order_id}/ship` {tracking_number?} | 200 | 400 / 404 / 409 |
| FR-044 | POST `/api/admin/orders/{order_id}/deliver` | 200 | 404 / 409 |
| FR-045 | POST `/api/admin/orders/{order_id}/cancel` | 200 | 404 / 409 |
| FR-060 | （API・画面なし）`python manage.py load_initial_data <file> [--reset]`、終了コード 0/1 | － | E-060-01〜06 |

エラー応答は `{"error": {"code", "message", "details": [{"field","reason"}], "context": {}}}`。判定順は認証→権限→入力→存在・所有→状態→業務ルール（CMN-14）。他人の注文・解釈できない識別子は存在しない場合と同じ 404（CMN-04・CMN-18）。業務エラーの context は判定に用いた値（QUANTITY_LIMIT_EXCEEDED：stock_unit_id・limit・current_quantity・requested_quantity、INSUFFICIENT_STOCK：items[stock_unit_id・sku・requested_quantity・stock_quantity]、COUPON_NOT_YET_VALID/COUPON_EXPIRED：valid_from・valid_to、COUPON_MIN_PURCHASE_NOT_MET：min_purchase_amount・subtotal、INVALID_ORDER_STATUS：current_status、COUPON_ALREADY_APPLIED：coupon_code、PRODUCT_NOT_AVAILABLE：stock_unit_ids）。日時は ISO 8601 `+09:00` 秒精度、金額は整数円、一覧は `{results, page, page_size, total_count, total_pages}`（FR-010 のみ配列）。

## 4. Requirement Coverage

### 4.1 実装対象 FR（expected-fr.txt 26件、対象外0件）

| FR | 状態 | 実装箇所（主要） |
| --- | --- | --- |
| FR-001 | IMPLEMENTED | accounts/services.py `register_member`、accounts/api_views.py `RegisterApi`、accounts/views.py `signup`、screens/signup.html（SCR-003） |
| FR-002 | IMPLEMENTED | accounts/services.py `authenticate_member`・`login_api`・`record_screen_login`、core/authentication.py、accounts/views.py `login_view`（SCR-004） |
| FR-003 | IMPLEMENTED | accounts/services.py `logout_api`・`record_screen_logout`、`LogoutApi`、accounts/views.py `logout_view`、base.html 共通表示 |
| FR-004 | IMPLEMENTED | accounts/services.py `member_profile`、`MeApi`、core/context_processors.py（画面の氏名表示） |
| FR-010 | IMPLEMENTED | catalog/services.py `list_categories`、`CategoryListApi`、catalog/views.py `product_list`（SCR-001） |
| FR-011 | IMPLEMENTED | catalog/services.py `search_products`、`ProductListApi`、catalog/views.py `product_list` |
| FR-012 | IMPLEMENTED | catalog/services.py `product_detail`、`ProductDetailApi`、catalog/views.py `product_detail`（SCR-002） |
| FR-020 | IMPLEMENTED | cart/services.py `view_cart`・`cart_content`・`cart_total_quantity`、`CartApi`、cart/views.py `cart_view`（SCR-005）・`checkout`（SCR-006）、core/context_processors.py `common_header`・`_cart_count`（共通表示の合計点数。取得障害は E-020-03 で SCR-901、13章）、core/screens.py `error_page` |
| FR-021 | IMPLEMENTED | cart/services.py `add_item`、`CartItemCreateApi`、catalog/views.py `add_to_cart` |
| FR-022 | IMPLEMENTED | cart/services.py `change_quantity`、`CartItemApi.patch`、cart/views.py `change_quantity` |
| FR-023 | IMPLEMENTED | cart/services.py `remove_item`、`CartItemApi.delete`、cart/views.py `remove_item` |
| FR-024 | IMPLEMENTED | cart/services.py `apply_coupon`、`CartCouponApi.post`、cart/views.py `apply_coupon` |
| FR-025 | IMPLEMENTED | cart/services.py `remove_coupon`、`CartCouponApi.delete`、cart/views.py `remove_coupon` |
| FR-026 | IMPLEMENTED | cart/pricing.py `calculate`・`price_including_tax`、cart/services.py `cart_content`、orders/services.py `confirm_order` |
| FR-030 | IMPLEMENTED | orders/services.py `confirm_order`・`validate_shipping`・`_next_order_number`、`OrdersApi.post`、cart/views.py `checkout`、screens/order_complete.html（SCR-007） |
| FR-031 | IMPLEMENTED | orders/services.py `pay_order`、orders/payment_gateway.py、`OrderPaymentApi`、orders/views.py `payment`（SCR-008） |
| FR-032 | IMPLEMENTED | orders/services.py `list_buyer_orders`、`OrdersApi.get`、orders/views.py `order_history`（SCR-009） |
| FR-033 | IMPLEMENTED | orders/services.py `buyer_order_detail`、orders/presenters.py `buyer_order_detail`、`OrderDetailApi`、orders/views.py `order_detail`（SCR-010）・`order_complete` |
| FR-034 | IMPLEMENTED | orders/services.py `cancel_by_buyer`・`_cancel`、`OrderCancelApi`、orders/views.py `order_cancel` |
| FR-040 | IMPLEMENTED | backoffice/services.py `list_stock_units`・`supplier_choices`、`StockUnitListApi`、backoffice/views.py `stock_units`（SCR-101） |
| FR-041 | IMPLEMENTED | backoffice/services.py `search_orders`、`AdminOrderListApi`、backoffice/views.py `order_list`（SCR-102） |
| FR-042 | IMPLEMENTED | backoffice/services.py `order_detail`、orders/presenters.py `admin_order_detail`、`AdminOrderDetailApi`、backoffice/views.py `order_detail`（SCR-103） |
| FR-043 | IMPLEMENTED | orders/services.py `ship_order`、`AdminOrderShipApi`、backoffice/views.py `order_ship` |
| FR-044 | IMPLEMENTED | orders/services.py `deliver_order`、`AdminOrderDeliverApi`、backoffice/views.py `order_deliver` |
| FR-045 | IMPLEMENTED | orders/services.py `cancel_by_admin`・`_cancel`、`AdminOrderCancelApi`、backoffice/views.py `order_cancel` |
| FR-060 | IMPLEMENTED | seeding/loader.py、seeding/management/commands/load_initial_data.py、app/seed/initial_data.json |

C12 自己確認：一時コピー上で `trace_check.py --scope IMPLEMENTATION` を実行し `expected_fr_to_implementation` covered 26/26（100%）、unreachable なし（[PASS] 不合格0件）。作業ツリーでの `--no-write` は C11（派生表が古い）5件のみで、派生物の再生成は Traceability Auditor の担当（C05・C06・C12 は不合格0件）。

### 4.2 その他の要件区分

| 区分 | 状態 | 実装・扱い |
| --- | --- | --- |
| 共通機能 CMN-01〜CMN-39 | IMPLEMENTED | 判定順（CMN-14）、全項目通知（CMN-16）、前後空白除去（CMN-15）、識別子不正＝対象なし（CMN-18）、行ロックによる逐次実行同等（CMN-19/20/23）、全成功か無変更（CMN-21。否認/連携エラーの決済記録、認証失敗・投入失敗の監査ログは確定させる）、画面二重送信防止（CMN-22：JS＋サーバー側状態判定）、監査ログ（CMN-24〜27）、JST・秒単位・整数円・税10%（CMN-29〜32）、ページ分割（CMN-35）、コードポイント順（CMN-36：PostgreSQL は `COLLATE "C"`）、登録順＝ID昇順（CMN-39） |
| 認証・認可（5章、PRM-01、NFR-SC-03/08/09/12/15/18/19） | IMPLEMENTED | 全API・全画面でサーバー側判定（core/access.py、core/screens.py `screen`）。API は Bearer（256bit 乱数、SHA-256 ダイジェストのみ保存、24時間、ログアウトで削除、多重ログイン可）。画面はセッション（ログイン時にセッションID更新、HttpOnly、本番 Secure、無操作30分を clock で判定） |
| エラー仕様（ERR-01〜08、MSG-01〜07、NFR-SC-10） | IMPLEMENTED | core/errors.py・core/api.py・core/screens.py。内部情報を返さない（DEBUG=false、独自 400/403/404/500 ハンドラ、例外メッセージ非出力） |
| 論理データ DR-001〜DR-015、DQ-01〜DQ-50、CD-01〜08 | IMPLEMENTED | 各 models.py＋migrations。一意制約（メール・各業務キー・利用中カート1件・承認決済1件・注文明細）、CHECK（在庫数量≧0、深さ1〜3、有効期間、価格上限）。注文番号は内部カウンタ |
| IFR-001 | IMPLEMENTED | orders/payment_gateway.py（模擬、1秒以内応答、待ち上限10秒、自動再送なし、応答検証、個人情報を送らない。差替えは設定 `PAYMENT_GATEWAY_CLASS`：NFR-PF-17） |
| 画面 SCR-001〜010、SCR-101〜103、SCR-901、UI-01〜44 | IMPLEMENTED | templates/、各 views.py。UI-44 の検証用途表示を全画面に常時表示 |
| NFR-SC-01/04/05/06/07/10/15/16/22/23/24 | IMPLEMENTED | PBKDF2 ソルト付きハッシュ、全入力のサーバー検証・ORM のみ（OSコマンド実行なし）、自動エスケープ・CSRF、ログ禁止項目を出力しない（キー名フィルタ併用）、秘密値は環境変数のみ、管理者作成は FR-060 のみ、監査ログ・状態履歴の更新/削除をモデルで拒否、購入者へ決済記録・仕入先を返さない |
| NFR-OM-01/03/04/05/06/11/13/17/18/19 | IMPLEMENTED | JSON Lines ログ（timestamp・level・request_id・method・path（クエリ除外）・status・user_id・duration_ms）、X-Request-ID 引継ぎ・生成と応答ヘッダー付与、監査ログに要求の識別子、`--reset` 投入、1回起動、試験用状態（時刻固定・模擬決済遅延/接続不可/応答不正・注文確定途中障害。本番では設定不可）、環境変数による設定（settings が読む全環境変数を `.env.example`・README 1章の一覧に記載。IT差し戻し cycle=1、14章）、README の ENV-01 手順 |
| NFR-EN-01〜05/07/08/09/11/12 | IMPLEMENTED | 1章のとおり。外部 CDN・外部通信なし。依存は Django/DRF（BSD）、psycopg（LGPL-3.0）、gunicorn・pytest・ruff（MIT）等で AGPL・ライセンス不明なし |
| NFR-PF-08 | IMPLEMENTED | 1回の応答 20/50件以下 |
| NFR-PF-07・NFR-PF-11（整合性） | IMPLEMENTED（機能面） | 行ロックで在庫0未満なし・承認1件。性能値の実測は対象外（EXCLUDED） |
| NFR-US-01〜10 | IMPLEMENTED（静的に実現できる範囲） | 固定ページ幅なし（`main` 最大 1200px＋余白、表のセルは長い値を折返し。IT差し戻し cycle=1 で body の `min-width:1280px` を削除し、1280×720 で縦スクロールバーが出ても横スクロールしない：NFR-US-02／UI-03、14章）、ラベル付き入力、文字による状態表示、ページタイトル「画面名｜MiniCommerce」、確認ダイアログ（data-confirm）、二重送信防止（data-once）、入力エラーの項目別表示 |
| NFR-PF-01〜06/09/10/12〜17（実測）、NFR-AV-*、NFR-OM-02/08〜10/14〜16、NFR-MG-*（リハーサル）、NFR-SC-02（TLS）/20/26/27/29、NFR-EN-06/10 | DELEGATION_REQUIRED | 実測・本番基盤・運用は test-execution-scope の PERFORMANCE／LOAD／ENDURANCE／OPERATIONS_MEASUREMENT／FUTURE_OPERATIONS。実装可能な静的設定（本番時の Secure Cookie・SSL リダイレクト・HSTS 値の環境変数・DEBUG/テストフック禁止）は実装済み |
| Out of Scope OOS-01〜OOS-16 | 未実装（意図どおり） | 実決済接続・マスタ保守画面/API・Django admin・メール・パスワード再設定/退会・ロック・自動キャンセル・帳票・スマホ画面・特商法ページ等は作っていない。初期データ投入の画面/API 経路なし |

## 5. 要件内の実装選択（IH-01〜IH-12）

| ID | 選択 | 根拠 |
| --- | --- | --- |
| IH-01/02 | 同一プロセス内の呼出し（スレッドで実行し `future.result(timeout=10)`）。認証なし（内部呼出し） | IFR-001、NFR-EN-05。タイムアウト後の遅延応答は破棄 |
| IH-03 | ロール buyer/admin、注文 created/paid/shipped/delivered/cancelled、決済 approved/declined/error、割引 fixed/percentage、カート active/ordered、監査 login_success/login_failure/logout/initial_data_load、結果 success/failure、適用不可理由 CART_EMPTY/NOT_YET_VALID/EXPIRED/BELOW_MIN_PURCHASE、模擬決済指示 approve/decline | 受領指定2.1〜2.3、データ要件4章 |
| IH-04 | 決済記録・状態履歴・監査ログは代理キー（自動採番ID）。並びは日時昇順→ID昇順 | DR-013〜015 |
| IH-05 | 3章の API | 受領指定2.1 |
| IH-06 | テンプレート内 CSS の単純な配色・表組み | UI-01〜44 |
| IH-07 | app/ 配下の単一 Django プロジェクト。アプリ分割 core / accounts / catalog / cart / orders / backoffice / seeding。業務ルールは services.py に集約し API・画面の両方から呼ぶ | Steering 5章、CMN-34 |
| IH-08 | 1操作1トランザクション、`SELECT ... FOR UPDATE`（カート→在庫単位ID昇順→採番カウンタ／注文→在庫単位）、部分一意制約、FR-060 は PostgreSQL advisory lock で直列化 | CMN-19〜23、DQ-09/14/18 |
| IH-09 | 対象外（後工程・実測は除外） | test-execution-scope |
| IH-10 | テストフック（JSON 状態ファイル＋`manage.py test_hooks`）。`MINICOMMERCE_TEST_HOOKS_ENABLED=true` のときのみ有効、`MINICOMMERCE_ENV=production` では起動時に拒否 | NFR-OM-06 |
| IH-11 | PBKDF2-SHA256（Django 既定）、`secrets.token_urlsafe(32)`（256bit）、HttpOnly・SameSite=Lax・本番 Secure | NFR-SC-01/08/19 |
| IH-12 | JSON Lines（標準出力、任意で LOG_FILE）。X-Request-ID は正準 UUID 形式（8-4-4-4-12 の16進、36文字、大文字小文字可）で、かつ要求の Authorization／Cookie ヘッダー値に含まれない場合のみ引継ぎ。それ以外は受信値を破棄（ログに出さない）し UUID4（同じ正準形式）を生成（エラーにしない）。同じ値を監査ログ D-15-07 に記録。cycle=1 で `[A-Za-z0-9._-]{1,64}` から変更（SEC-IMP-002） | NOQ-09／DOQ-04 未決のための実装選択（要件確定ではない）。選択根拠：受領指定2.1 Request Correlation の「引継ぎ」を維持しつつ、NFR-SC-06 の禁止項目と形式上一致し得ない値だけを受け入れる。ログイン状態（API トークン＝43文字 URL-safe、セッションキー32文字・CSRF 値はハイフンなし）、メールアドレス（@ を含む）、電話番号（10〜11桁）、氏名・住所は正準 UUID の形にならない。全ログの request_id が1形式になり NFR-OM-01 の機械解析・NFR-OM-18 の追跡を維持。残余：利用者が自身のパスワード等を UUID 形式にして自ら送る場合は判定不能（ASM-IMP-01） |
| 画面のログイン後の戻り先 | 再ログイン後の戻り先は常に GET で表示できる画面。POST 専用の更新操作は所属画面を戻り先にする（カート操作→SCR-005 `/cart/`、購入者キャンセル→SCR-010 `/orders/{id}/`、出荷・配達完了・キャンセル（管理）→SCR-103 `/backoffice/orders/{id}/`、カートに入れる→SCR-002）。GET も受ける画面（SCR-003/006/008）は同じ画面へ戻る。更新操作は再実行しない | UI-16、UI-17、CMN-10、E-022〜025-01、E-031-01、E-034-01、E-043〜045-01（QR-IMP-001） |
| Web API の定義外メソッド・OPTIONS | 各 API に `access_rule`（login／buyer／admin／なし）を持たせ、`ApiView.initial()` で DRF の内容交渉より前に認証（401）・権限（403）を判定し、定義外メソッド・OPTIONS はその後 404 `NOT_FOUND`（存在しない API として ERR-06）。405 は受領指定の HTTP Status Mapping 外のため返さない。DRF の OPTIONS メタデータ（ビュー名・説明文）は無効化 | 受領指定2.1 HTTP Status Mapping、CMN-14、NFR-SC-10（QR-IMP-003） |
| Django 既定の 400（不正 Host 等） | API は `VALIDATION_ERROR`（details: request）で返す（定義外コード BAD_REQUEST を廃止） | ERR-01、受領指定2.1 Error Response（QR-IMP-003） |
| Accept が JSON 以外 | API は JSON だけを返すため 400 `VALIDATION_ERROR`（details: Accept）。LOG-01 のみ（LOG-02 に出さない）。その他の DRF 4xx も ERR-01 として扱う。③入力として扱い、認証・権限が必要な API では①認証（401）・②権限（403）の判定後に評価する（認証不要 API では最初に評価） | ERR-01、CMN-14、NFR-SC-03、NFR-SC-10、VUL-11、LOG-02（SEC-IMP-003、UT-DEF-001／QR-IMP-005） |
| 環境種別の既定値 | `MINICOMMERCE_ENV` 未設定・空は `production`（Secure Cookie・HTTPS リダイレクト・DEBUG／テストフック／SQLite の拒否）。ENV-01・自動テストは `development`／`test` を明示。定義外の値は起動時エラー | NFR-OM-17、VUL-08、NFR-OM-06、NFR-SC-02/10（SEC-IMP-004） |
| SCR-008 POST の判定順 | ①②（デコレーター）→③模擬決済の結果（E-031-03）→④存在・所有（E-031-04）→⑤状態（E-031-05）。入力エラー時に注文が存在しない／他人の注文の場合は注文情報を表示せず入力エラーのみ表示 | CMN-14、CMN-34、FR-031（QR-IMP-004） |
| FR-060 記載形式 | UTF-8 JSON（`users` `suppliers` `categories` `products` `stock_units` `coupons`）。users{email,password,name,role}、suppliers{code,name}、categories{code,name,parent_code,display_order}、products{code,name,description,is_published,category_codes,registered_at}、stock_units{sku,product_code,supplier_code,spec_name,price,stock_quantity}、coupons{code,name,discount_type,discount_value,min_purchase_amount,valid_from,valid_to}。日時は ISO 8601（オフセット省略時 JST） | FR-060 6.26.2「設計で定める記載形式」 |

## 6. DB Testability

| 観点 | 結果 | 内容 |
| --- | --- | --- |
| 接続情報の外部化 | PASS | `DB_ENGINE`・`DB_HOST`・`DB_PORT`・`DB_NAME`・`DB_USER`・`DB_PASSWORD`（任意 `DB_TEST_NAME`）を環境変数から取得。ハードコードなし |
| テストDBへの接続 | PASS | 使い捨て PostgreSQL コンテナ（compose の db、または任意ホスト/ポート）へ接続可。pytest-django はテストDBを作成・破棄。単体試験用に `DB_ENGINE=sqlite` も可（行ロックを伴う同時実行の検証は PostgreSQL を使用） |
| 本番DB依存 | PASS | 本番エンドポイント・資格情報なし。起動に本番接続不要 |
| スキーマ再現性 | PASS | Django migrations（accounts/catalog/cart/orders の 0001）。`migrate` で空DBに再現 |
| 初期データ非依存 | PASS | 固定ID依存なし。試験データは FR-060 またはテストで作成 |

## 7. 検証結果

| 目的 | コマンド | 終了コード | 結果 | 結果ファイル |
| --- | --- | --- | --- | --- |
| Build | `docker compose build` | 0 | PASS | reports/loop-control/checks/build.json |
| Compile | `docker compose exec -T app python -m compileall -q .` | 0 | PASS | reports/loop-control/checks/implementation-compile.json |
| Lint（NFR-EN-11） | `docker compose exec -T app ruff check .` | 0 | PASS（All checks passed!） | reports/loop-control/checks/implementation-lint.json |
| Django system check | `docker compose exec -T app python manage.py check` | 0 | PASS（no issues） | reports/loop-control/checks/implementation-django-check.json |
| Start（NFR-OM-05） | `docker compose up -d` | 0 | PASS（app・db 起動、GET / 200） | reports/implementation/build-validation.json |
| Migrate | `docker compose exec -T app python manage.py migrate` | 0 | PASS | reports/loop-control/checks/implementation-migrate.json |
| Seed（FR-060） | `docker compose exec -T app python manage.py load_initial_data seed/initial_data.json --reset` | 0 | PASS（利用者4・仕入先3・商品分類6・商品6・商品分類所属7・在庫単位8・クーポン2） | reports/loop-control/checks/implementation-seed.json |
| Trace 自己確認 | `python .github/skills/traceability-audit/scripts/trace_check.py --scope IMPLEMENTATION --no-write` | 1 | C05/C06/C12 不合格0。C11（派生表が古い）5件は Auditor の再生成対象 | reports/implementation/build-validation.json |
| C0 profile | `python .github/workflow_profile.py --repo-root .` | 0 | PASS（設計/ADDR成果物なし） | reports/implementation/build-validation.json |
| 既存テスト | － | － | NOT_EXECUTED（app に既存テストなし。.github の共通スクリプトは未変更） | － |
| スモーク確認（試験の作成ではない） | 一時スクリプトで API・画面・同時実行・テストフックを確認 | 0 | 主要経路が期待どおり（詳細 build-validation.json） | reports/implementation/build-validation.json |
| cycle=1 再検査（2026-12-15 22:48〜22:53 JST） | 上記 Build／Compile／Lint／check／起動／Migrate／Seed を `loop_control.py --run-check` で再実行 | すべて 0 | すべて PASS（ハッシュ固定の依存で再ビルド、`pip check` 欠落なし） | reports/loop-control/checks/*.json |
| cycle=1 スモーク | 一時 SQLite（/tmp、MINICOMMERCE_ENV=test、テストフック有効）＋ Django Test Client、稼働中 gunicorn への curl | 0 | 46/46 PASS（11章） | reports/implementation/build-validation.json |
| UT差し戻し cycle=1 再検査（2026-12-15 23:39〜23:40 JST） | Build／Lint／Compile／check を `loop_control.py --run-check reports/loop-control/run-{build,implementation-lint,implementation-compile,implementation-django-check}.json` で再実行 | すべて 0 | すべて PASS | reports/loop-control/checks/{build,implementation-lint,implementation-compile,implementation-django-check}.json |
| UT差し戻し cycle=1 スモーク（正式な単体試験再実行ではない） | compose の app コンテナで `MINICOMMERCE_ENV=test`、pytest-django の使い捨て test DB。UT-127 単独、test_core.py の実施対象34ノード、実施対象198ノード全件（明示ノード指定、除外ケース収集なし、reports/unit-test 無変更）、判定順の一時スモーク（/tmp、実行後削除） | すべて 0 | UT-127 1 passed、test_core 89 passed（34ノード）、198ノード 405 passed、判定順 21観点 PASS（12章） | 本報告 12章 |
| QR-UT-001 差し戻し cycle=1 再検査（2026-12-15 23:59〜12-16 00:01 JST） | Lint／Compile／check／Build を `loop_control.py --run-check reports/loop-control/run-{implementation-lint,implementation-compile,implementation-django-check,build}.json` で再実行 | すべて 0 | すべて PASS | reports/loop-control/checks/{implementation-lint,implementation-compile,implementation-django-check,build}.json |
| QR-UT-001 差し戻し cycle=1 スモーク（正式な単体試験ではない） | compose の app コンテナ、`MINICOMMERCE_ENV=test`、pytest-django 使い捨て test DB、一時ファイル /tmp/smoke（実行後削除）。`cart.services.cart_total_quantity` を RuntimeError／OperationalError に差替えて障害を再現 | 0 | 16/16 PASS（13章） | 本報告 13章 |
| QR-UT-001 差し戻し cycle=1 回帰（正式な単体試験再実行ではない） | 同コンテナで reports/unit-test/scoped-command-spec.json の実施対象198ノードを明示指定して pytest（除外ケース収集なし、junit は /tmp、reports/unit-test 無変更） | 1 | 197/198 ノード PASS（405 testcase 中 404 passed・1 failed）。失敗は UT-173 のみ（旧挙動「0点で続行」を期待値とするため。13章） | 本報告 13章 |
| IT差し戻し cycle=1 再検査（2026-12-16 02:27〜02:28 JST） | Build／Lint／Compile／check／Migrate／Seed を `loop_control.py --root . --run-check reports/loop-control/run-{build,implementation-lint,implementation-compile,implementation-django-check,implementation-migrate,implementation-seed}.json` で再実行 | すべて 0 | すべて PASS | reports/loop-control/checks/{build,implementation-lint,implementation-compile,implementation-django-check,implementation-migrate,implementation-seed}.json |
| IT差し戻し cycle=1 スモーク（正式な結合試験ではない） | CLI：使い捨て DB `smoke_imp_it_cycle1`（作成→migrate→実行→DROP）、`MINICOMMERCE_ENV=test`。画面：再起動した ENV-01 の app に Edge／Chrome（Playwright、headless、`--hide-scrollbars` なし）。設定一覧：IT 静的検査ツールを読取り専用で実行 | すべて 0 | CLI 17観点・画面 112 表示・設定一覧 PASS（14章） | 本報告 14章 |
| IT差し戻し cycle=1 回帰（正式な単体試験再実行ではない） | compose の app コンテナで reports/unit-test/scoped-command-spec.json の実施対象204ノードを明示指定して pytest（除外ケース収集なし、junit は /tmp/ut-regression-it-cycle1.xml、reports/unit-test 無変更） | 0 | 204/204 ノード PASS（421 testcase passed、failures 0・errors 0・skipped 0） | 本報告 14章 |

工程内で検出・修正した同一原因の失敗：(1) DRF 設定と core.api の循環 import で `manage.py check` 失敗 → 認証クラスを core/authentication.py へ分離し解消（cycle 1）。(2) ruff E501（全角文字幅）→ 文字列・注釈行の折返しで解消（cycle 1）。(3) trace C06（定義注釈のIDがファイル先頭注釈にない）→ 先頭注釈へ追加し解消（cycle 1）。いずれも RESOLVED、未解決なし。

## 8. ASSUMPTION

| ID | 内容 | 影響・確認先 |
| --- | --- | --- |
| ASM-IMP-01 | X-Request-ID の受入条件（IH-12：正準 UUID 形式かつ資格情報ヘッダー値に含まれないもの）は実装選択であり要件確定ではない（NOQ-09／DOQ-04 未決）。利用者が自身のパスワード・氏名等を UUID 形式にして自ら送信した場合は禁止項目と判定できない | 回答で入力検証・ログ処理の修正が必要になり得る（システム運用担当） |
| ASM-IMP-02 | 接続元（送信元）は記録しない（NOQ-08 未決。残余リスク受容は未承認） | 回答で LOG-03/LOG-04/DR-015 に項目追加の可能性 |
| ASM-IMP-03 | 会員登録の登録済み通知 E-001-02 は現行どおり（FOQ-02 未決） | 回答で FR-001/UC-001/SCR-003 の通知変更の可能性 |
| ASM-IMP-04 | FR-040 Web API は出力①〜⑤のみで仕入先の選択肢を返さない（FOQ-03 未決）。画面 SCR-101 は全仕入先を選択肢に表示 | 回答で API 出力追加の可能性 |
| ASM-IMP-05 | API の `mock_instruction` は省略・null・空白のみを「省略（承認）」とし、approve/decline 以外を入力エラー。画面は未選択を入力エラー（SCR-008-IN01 必須） | FR-031 手順3 の読み |
| ASM-IMP-06 | `page` の空文字は省略（1）として扱う。整数でない・1未満は入力エラー | CMN-35 |
| ASM-IMP-07 | 商品分類の兄弟名一意（DQ-04）は唯一の書込み経路である FR-060 の検証で担保し、DB 制約は設けない | 登録順（CMN-39）を維持しつつ親子を関連付けるため |
| ASM-IMP-08 | 注文番号は内部カウンタで採番し、`--reset` 後は PO-00000001 から再開（全注文を削除するため一意性は維持） | DQ-11、UPD-33 |
| ASM-IMP-09 | （IT差し戻し cycle=1 で改訂）`load_initial_data` が受け付けるのは定義ファイル（1件）と `--reset` だけ。省略形（`allow_abbrev=False`）も Django 共通オプション（--verbosity／--settings／--pythonpath／--traceback／--no-color／--force-color／--skip-checks／--version）も E-060-01。`-h/--help` は投入を行わない使い方表示のため残す | E-060-01（FR-060 手順1「指定できる実行条件は…削除してから投入する指定のみ」） |
| ASM-IMP-10 | 画面の「処理完了までの繰返し操作」は送信ボタンの多重送信防止（JS）で1回に制限し、完了後の再操作はサーバー側の状態判定で扱う | CMN-22、NFR-US-10 |
| ASM-IMP-11 | 画面セッションの Cookie 有効期限は 24 時間を上限とし、30 分無操作の切断はシステム時計で判定する | NFR-SC-09、NFR-OM-06 |

## 9. 未実装・制約・委譲

- 実装対象の未実装なし（BLOCKED／REQUIREMENT_ERROR なし）。要件不備の検出なし。
- DELEGATION_REQUIRED：性能・負荷・耐久・運用実測（EXCLUDED）、本番基盤（TLS 終端・監視・バックアップ・ログ保管・保存期間経過データ削除手順・本番運用手順書：FUTURE_OPERATIONS）、単体試験・結合試験の作成（UnitTest／IntegrationTest Agent）、Trace 派生表の再生成（Traceability Auditor）、品質・セキュリティの独立レビュー（親）。
- 人レビューは未実施（ISSUE-REVIEW-001、工程 Gate ではない）。
- `app/seed/initial_data.json` のパスワードは ENV-01 用の架空値（FR-060 は平文記載の定義ファイルを要求）。ENV-01 専用で本番・本番相当・移行リハーサル（NFR-MG-08）に使わない旨を `README.md` 3章と `app/seed/README.md` に明記（SEC-IMP-005。JSON 定義ファイル自体には注記できない：E-060-03）。アプリ秘密鍵・DB パスワードは `.env`（Git 管理外）にのみ存在する。

## 10. 後工程向け：試験の実行方法

1. `.env.example` から `.env` を作成（`MINICOMMERCE_TEST_HOOKS_ENABLED=true` を推奨）し、`docker compose up -d`。
2. テスト用DB：pytest-django が `test_<DB_NAME>` を作成・破棄する（compose の db の POSTGRES_USER はスーパーユーザーのため可）。別の使い捨てDBを使う場合は `DB_HOST`／`DB_PORT`／`DB_NAME`／`DB_USER`／`DB_PASSWORD` を上書きする。
3. 必須環境変数：`DJANGO_SECRET_KEY`（任意の試験値）、DB 接続値、**`MINICOMMERCE_ENV=test`（または `development`）**（cycle=1 以降、未設定は本番相当となり `DB_ENGINE=sqlite`・テストフックが拒否され、Cookie に Secure が付く）。`DJANGO_SETTINGS_MODULE=config.settings`（app/pyproject.toml に設定済み）。作業ディレクトリは `app/`。
4. 試験用状態：Python から `core.testhooks.set_state(fixed_now=..., payment_delay_seconds=..., payment_fault=..., fail_order_confirmation=True)`／`clear()`、または `python manage.py test_hooks ...`。模擬決済が受けた要求は `orders.payment_gateway.MockPaymentGateway.received_requests`（同一プロセス）と LOG-06（`log_type=external`）で確認できる。
5. 時刻依存の判定（クーポン有効期間、API ログイン状態の有効期限、画面30分無操作、注文日時）はすべて `core.clock` を経由する。
6. 実行は `.github/run_scoped_tests.py`（実施対象ノードのみ）。リポジトリルートを参照でき、pytest・Django・DB に接続できる環境で実行する。

## 11. 修正ループ cycle=1（IMPLEMENTATION Scope Assurance 指摘への対応）

原因別の初回失敗（cycle=0）は親が `reports/loop-control/events/imp-*-cycle0.json` に記録済み。本 cycle=1 は各原因に対する1回目の実修正であり、修正後の再検査はすべて PASS（未解決なし）。品質・セキュリティの合否判定は親が独立に再実行する。

| 指摘 | 重大度 | 対応 | 変更ファイル | 確認 |
| --- | --- | --- | --- | --- |
| QR-IMP-001（UNRESOLVED-42cf616f380898c9） | MEDIUM・Blocking | 修正。`login_redirect` は GET 以外で `next_path` 未指定の場合のみ `request.path` を使い、POST 専用の操作は `@screen(next_path=...)` で所属画面（GET）を戻り先に指定。`screen_path()` で URL 引数をエンコードして同一サイトのパスに限定。ビュー内で発生した認証エラーも同じ戻り先を使用 | app/core/screens.py、app/cart/views.py、app/orders/views.py、app/backoffice/views.py | 10操作×（30分無操作切れ・未ログイン）＝20件：POST→302 /login/→再ログイン→所属画面 302→GET 200、データ変更なし |
| QR-IMP-002（UNRESOLVED-c3037d3bce23f3d6） | MEDIUM・Blocking | 修正。SCR-008 の連携エラー（E-031-07）で LOG-01 に加え LOG-02（`error_type=payment_service_error`）を出力 | app/orders/views.py | テストフック `payment_fault=connection_error` で画面支払→LOG-02 1行（request_id・user_id 付き、禁止項目なし）、注文は注文受付のまま |
| SEC-IMP-001（UNRESOLVED-92ce469341ac0ef4） | MEDIUM・Blocking | 修正。直接・間接依存17件を実際に解決された版で `==`＋PyPI SHA-256（CPython 3.12 用配布物）固定、`--require-hashes --no-deps`＋`pip check`。基底イメージ `python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`、DB `postgres:16.16-trixie@sha256:ce81150802644ddfac1db4da9e63be6f2a3818aa6ee98a7a28838aeea65dc37a`（Docker Hub 公式。タグとダイジェストの対応を Docker Hub API で確認）。更新手順を README に記載 | app/requirements.txt、app/Dockerfile、compose.yaml、README.md | `docker compose build` 0、イメージ内 `pip freeze` が固定版と一致、`pip check` 欠落なし、Python 3.12.16 |
| QR-IMP-003 | LOW | 修正。(a) 定義外メソッドは認証・権限判定後に 404 `NOT_FOUND`（405 廃止）(b) DRF メタデータ無効化で OPTIONS に説明文を返さない (c) handler400 を `VALIDATION_ERROR` に統一 | app/core/api.py、app/core/screens.py、app/config/settings.py、app/*/api_views.py（access_rule） | OPTIONS 404（説明なし）、未ログイン PUT /api/cart 401、購入者 PUT /api/cart 404、購入者 PUT /api/admin/orders 403、不正 Host 400 VALIDATION_ERROR |
| QR-IMP-004 | LOW | 修正。SCR-008 POST は入力（E-031-03）→存在・所有（E-031-04）→状態の順。入力エラーかつ注文なしは注文情報を出さず入力エラーのみ | app/orders/views.py、app/templates/screens/payment.html | 不正指示＋存在しない注文→入力エラー 200、正しい指示＋存在しない注文→404、自注文で未選択→入力エラー（注文表示）、承認→SCR-010 |
| SEC-IMP-002 | LOW | 修正（5章 IH-12 に選択根拠）。正準 UUID 形式かつ資格情報ヘッダー値に含まれない値のみ引継ぎ、他は破棄して UUID4 生成 | app/core/request_context.py、app/core/middleware.py | UUID（大小文字）引継ぎ、電話番号形式・トークン・旧形式値・資格情報と同値は置換、ログに電話番号・トークン 0件 |
| SEC-IMP-003 | LOW | 修正。NotAcceptable を 400 VALIDATION_ERROR（LOG-01 のみ）、その他 DRF 4xx も ERR-01 | app/core/api.py | Accept: text/html → 400、LOG-02 なし。Accept JSON／省略 → 200 |
| SEC-IMP-004 | LOW | 修正。`MINICOMMERCE_ENV` 未設定は production、定義外の値は起動時エラー。`.env.example`・README に ENV-01 では明示指定する旨 | app/config/settings.py、.env.example、README.md | 未設定＋SQLite→拒否、未設定→IS_PRODUCTION=True・Secure Cookie、`prod`→拒否、`test`→起動 |
| SEC-IMP-005 | LOW | 修正（記載）。ENV-01 専用・本番／リハーサル不使用を明記。JSON 定義ファイルは注記不可（E-060-03）のため別ファイル。値は後工程の試験前提のため変更なし | README.md、app/seed/README.md | 文書確認 |

後工程への影響：テスト実行環境は `MINICOMMERCE_ENV=test`（または development）を明示すること（10章3）。X-Request-ID を指定する試験は正準 UUID 形式の値を使うこと。定義外メソッドの API 応答は 404（401/403 優先）。

参考（契約外）：`ruff format --check` は 10 ファイルで整形差分あり（NFR-EN-11 の契約は `ruff check` 指摘0件で PASS）。

## 12. Unit Test からの差し戻し cycle=1（UT-DEF-001／UNRESOLVED-01aa06fec78c6838、QR-IMP-005 と同一原因）

| 項目 | 内容 |
| --- | --- |
| 失敗 | UT-127 `app/tests/unit/test_core.py::test_unauthenticated_api_request_is_authentication_error_before_input_checks`：未ログイン `GET /api/cart`（`Accept: text/html`）が 401 ではなく 400 `VALIDATION_ERROR`（field=Accept） |
| 要件 | CMN-14（①認証→②権限→③入力→…、先に該当したエラーのみ通知）、NFR-SC-03、NFR-SC-10 |
| 原因（IMPLEMENTATION_ERROR） | DRF `APIView.initial()` は内容交渉（`perform_content_negotiation`）を認証・権限判定より先に実行する。`access_rule` の判定は定義外メソッドとハンドラー内でしか行っておらず、非JSONの Accept（③入力）が `NotAcceptable`→ERR-01 として①②より先に返っていた |
| 修正 | `app/core/api.py` の `ApiView.initial()` を上書きし、`perform_authentication()` と `access_rule`（login／buyer／admin）の判定を行ってから `super().initial()`（内容交渉・既存の認証・権限・スロットル）を呼ぶ。`http_method_not_allowed` は判定済みのため 404 `NOT_FOUND` を返すだけにした。認証・権限エラーの応答は DRF の `finalize_response` が強制交渉で JSON を選ぶため、`Accept: text/html` でも `application/json` の共通エラー形式で返る。Accept 非JSONの扱い（400 `VALIDATION_ERROR`、details=Accept、LOG-01 のみで LOG-02 なし）は変更なし。`# trace:` 注釈は既存の NFR-SC-10／NFR-SC-03 を維持 |
| 変更ファイル | app/core/api.py（`ApiView.initial` 追加、`http_method_not_allowed` 簡素化、docstring 更新）。テストコード（app/tests/）・reports/unit-test/ は無変更 |
| 影響範囲 | `access_rule` を持つ API 16本（auth logout/me＝login、cart 4本・orders 4本＝buyer、admin 6本＝admin）で、すべてのメソッドの判定順が「認証→権限→Accept（入力）→定義外メソッド（404）→本文・業務判定」になる。各ハンドラー内の `access.require_*` は残しており（同じ判定の再実行で副作用なし）、正常系・本文の入力判定・業務判定の順序は不変。`access_rule` なしの公開 API（register／login／categories／products）は従来どおり Accept 判定が最初。画面（Django ビュー）は ApiView を使わないため影響なし |

スモーク（2026-12-15 23:38 JST、compose の app コンテナ、`MINICOMMERCE_ENV=test`、pytest-django 使い捨て test DB）：

| 観点 | 結果 |
| --- | --- |
| 未ログイン `GET /api/cart` Accept text/html／省略 | 401 AUTHENTICATION_REQUIRED（Content-Type application/json）／401 |
| 未ログイン `POST /api/cart/items` 不正JSON本文＋Accept text/html | 401 |
| 未ログイン `GET /api/auth/me`・`GET /api/admin/orders` Accept text/html | 401／401 |
| 購入者 `GET /api/admin/orders`、管理者 `GET /api/cart`・`GET /api/orders`（Accept text/html） | 403 PERMISSION_DENIED |
| 購入者 `GET /api/cart`、管理者 `GET /api/admin/orders`（Accept text/html） | 400 VALIDATION_ERROR（details field=Accept） |
| 購入者 `GET /api/cart`（Accept 省略） | 200 |
| 未ログイン `GET /api/products` Accept text/html／省略 | 400 VALIDATION_ERROR／200 |
| 未ログイン OPTIONS `/api/cart`、OPTIONS `/api/auth/register` | 401／404 |
| 購入者 PUT `/api/cart`・PUT `/api/admin/orders`、未ログイン PUT `/api/admin/orders`（text/html）、管理者 PUT `/api/admin/orders`（text/html） | 404／403／401／400 |
| LOG-02（log_type=error）件数 | 0 |
| UT-127 単独 | 1 passed |
| test_core.py 実施対象34ノード（明示指定） | 89 passed（パラメータ展開込み） |
| 単体試験の実施対象198ノード全件（明示指定、除外ケース収集なし） | 405 passed |

再検査：`loop_control.py --run-check` で build／implementation_lint／implementation_compile／implementation_django_check を再実行し、すべて終了コード0・PASS（reports/loop-control/checks/ 更新）。migrate／seed はモデル・初期データに変更がないため再実行していない（既存結果 PASS のまま）。正式な単体試験の再実行・証跡更新、品質・セキュリティ・Trace の判定は後工程／親が行う。

## 13. UNIT_TEST 品質レビューからの差し戻し cycle=1（QR-UT-001／UNRESOLVED-886f3d20765c761a、併せて SR-TA-002）

初回失敗（cycle=0）は親が `reports/loop-control/events/ut-qr-001-cycle0.json` に記録済み。本 cycle=1 は同一原因に対する1回目の実修正。品質・セキュリティ・Trace の合否判定は親が独立に再実行する。

| 項目 | 内容 |
| --- | --- |
| 指摘 | QR-UT-001（MEDIUM・Blocking、Root Cause IMPLEMENTATION）：共通表示（UI-05）のカート合計点数の取得（FR-020 起動契機「購入者向けの各画面にカートの合計点数を表示するとき」）でシステム障害が起きても例外を握りつぶし「カート（0点）」で画面処理を続行していた。要件 E-020-03 は処理中断・自動再試行なし・SCR-901（システムエラー）、通知は ERR-08（MSG-03） |
| 要件 | FR-020 6.8.1／6.8.7 E-020-03、ERR-08、MSG-03、UI-05、UI-18、SCR-901-V03／NT04、LOG-02、NFR-SC-10 |
| 修正 | (1) `core/context_processors.py`：購入者の合計点数取得で例外が発生したら LOG-02（`error_type=system_error`、例外クラス名と発生箇所のみ。例外メッセージは出力しない）を1回出力し、要求に失敗済みの印を付けて `CartCountUnavailable`（`SystemFailure` の派生＝ERR-08）を送出する。印が付いた要求では再取得しない（E-020-03 自動再試行なし）。(2) `core/screens.py`：画面ビューは既存の `@screen` が `SystemFailure` を SCR-901（システムエラー、500）にする（ビュー内の `render` で共通表示が評価されるため捕捉される）。`error_page` は描画中に `CartCountUnavailable` が起きた場合（404／403／CSRF 等のエラー画面描画時に初めて障害が起きた場合）に SCR-901（システムエラー）へ切り替えて描画し直す。再描画では印により再取得しないため無限に失敗しない。(3) `templates/base.html`：合計点数が取得できなかった要求の SCR-901 では「カート」のみを表示し、誤った点数（0点）を表示しない |
| 実装選択と根拠 | 障害時の SCR-901 の共通表示は、正しい合計点数がないため点数を併記しない（UI-05 の「カート（n点）」は取得できた点数の表示であり、0点の表示は誤情報になるため。SCR-901-NT04 のログイン状態に応じた共通表示（氏名・ログアウト）は維持）。Web API（`GET /api/cart`）は `view_cart` を使い共通表示を経由しないため変更なし |
| SR-TA-002（助言） | NFR-LG-09（JIS X 0401 都道府県コード）を実装する本番コードへ実在ID注釈を追加：`core/codes.py` 先頭注釈と `PREFECTURES`（CD-06）直前に `# trace: DR-012, NFR-LG-09`、`orders/services.py` 先頭注釈と `validate_shipping` 直前（`# trace: FR-030, NFR-LG-09`）。挙動変更なし |
| 変更ファイル | app/core/context_processors.py、app/core/screens.py、app/templates/base.html、app/core/codes.py（注釈のみ）、app/orders/services.py（注釈のみ） |
| 未変更 | app/tests/（UT-173 の再導出は UNIT_TEST 工程）、reports/unit-test/、要件・Steering |

スモーク（2026-12-15 23:58 JST、compose の app コンテナ、`MINICOMMERCE_ENV=test`、pytest-django 使い捨て test DB、一時ファイル /tmp/smoke は実行後削除。正式な単体試験ではない）：16/16 PASS

| 観点 | 結果 |
| --- | --- |
| 正常時の表示不変：購入者（明細2＋1）の SCR-001／SCR-005／SCR-009／SCR-006 で「カート（3点）」、カートなし購入者は「カート（0点）」、来訪者・管理者は点数なし、購入者の SCR-901（対象なし、404）でも「カート（4点）」 | PASS（4件） |
| 障害再現（`cart_total_quantity` を RuntimeError／django.db.OperationalError に差替え）× SCR-001・SCR-005・SCR-009・SCR-006：500、SCR-901 見出し「システムエラーが発生しました」とメッセージ、「カート（」なし（「カート」は表示）、例外文言・Traceback なし、取得呼出し1回（再試行なし）、LOG-02 1行（system_error、例外クラス名、request_id・user_id 付き、例外メッセージなし） | PASS（8件） |
| 対象なしとなる画面（存在しない商品 SCR-002、未定義URL）の描画中に初めて障害：SCR-901（システムエラー）500、取得呼出し1回 | PASS |
| POST で画面を描画する操作（クーポン適用の入力エラー）でも障害時は SCR-901（システムエラー） | PASS |
| 来訪者・管理者は障害の影響なし（取得呼出し0回、200）、Web API `GET /api/cart` は影響なし（200、total_quantity=2） | PASS（2件） |
| 稼働中 ENV-01（再ビルド後 `docker compose up -d`）：`GET /` 200、来訪者は「カート」点数なし | PASS |

回帰（正式な単体試験再実行ではない。reports/unit-test/scoped-command-spec.json の実施対象198ノードを明示指定、除外ケース収集なし、junit は /tmp、reports/unit-test 無変更）：197/198 ノード PASS（405 testcase 中 404 passed、1 failed）。

| 失敗ノード | ケース | 理由 |
| --- | --- | --- |
| app/tests/unit/test_screens_security.py::test_common_header_never_hides_the_screen | UT-173 | 期待値が旧挙動（障害時 `mc_cart_count == 0` で続行）であり、E-020-03（SCR-901）と矛盾する（QR-UT-001 の指摘どおり）。修正後の実装は `CartCountUnavailable`（ERR-08）を送出する。UNIT_TEST で E-020-03 から期待結果を再導出する必要がある。実装側の不具合ではない |

再検査：`loop_control.py --run-check` で implementation_lint／implementation_compile／implementation_django_check／build を再実行し、すべて終了コード0・PASS（reports/loop-control/checks/ 更新）。migrate／seed はモデル・初期データ変更なしのため再実行していない。Trace 自己確認 `trace_check.py --scope IMPLEMENTATION --no-write` は C11（派生表が古い）5件のみ（C05／C06／C12 不合格0、派生物の再生成は Traceability Auditor）。`workflow_profile.py` PASS（NO_DESIGN_ADDR）、`execution_scope.py validate` PASS（FUNCTIONAL_STATIC_20261215）。完了は EXPERIMENT_EXECUTION_TARGETS 内の実装工程の完了であり、全NFR達成を意味しない。

## 14. Integration Test からの差し戻し cycle=1（IT-DEF-001／IT-DEF-002／IT-DEF-003）

初回失敗（cycle=0）は親が `reports/loop-control/events/it-def-00{1,2,3}-cycle0.json` に記録済み。本 cycle=1 は各原因に対する1回目の実修正。テストコード（app/tests/）・reports/integration-test/・reports/unit-test/ は無変更。正式な結合試験の再実行、品質・セキュリティ・Trace の合否判定は後工程／親が行う。

| 不具合 | 要件 | 原因（IMPLEMENTATION_ERROR） | 修正 | 変更ファイル |
| --- | --- | --- | --- | --- |
| IT-DEF-001（MEDIUM、UNRESOLVED-1ed89b9f42bc6d82、IT-093） | NFR-US-02、UI-03 | `base.html` の `body{min-width:1280px}`。表示領域 1280×720 で縦スクロールバー（約15px）が出る画面は内容幅が 1265px になり、scrollWidth 1280 ＞ clientWidth 1265 の横スクロールバーが出ていた | body の固定最小幅を削除。内容幅は既存の `main{max-width:1200px; padding 24px}`（最大 1248px）で決まるため 1265px に収まる。表のセル（th/td）と商品説明（.desc）に `overflow-wrap:anywhere` を追加し、空白のない長い値（メールアドレス等）でも表が内容幅を超えない。先頭の `{# trace: #}` に NFR-US-02 を追加 | app/templates/base.html |
| IT-DEF-002（LOW、UNRESOLVED-d6ace5d0e5e23506、IT-119） | NFR-OM-17 | settings が読む `DJANGO_SECURE_SSL_REDIRECT`・`DJANGO_SECURE_HSTS_SECONDS`・`DJANGO_SECURE_PROXY_SSL_HEADER`・`DB_TEST_NAME` が設定一覧になかった | settings.py の `os.environ.get` 全17件＋Dockerfile の `GUNICORN_WORKERS`／`GUNICORN_TIMEOUT` を網羅確認し、`.env.example` に不足4件（秘密値なし。説明コメント付き）を追加、README 1章に全件の一覧表（必須・既定値・内容）を追加。併せて `.env.example` の空値をそのまま本番へ写しても HTTPS リダイレクトが無効にならないよう、settings で `DJANGO_SECURE_SSL_REDIRECT` の空値を既定値 true として扱い、`DJANGO_SECURE_HSTS_SECONDS` の非整数は起動時に `ImproperlyConfigured`（いずれも production のときだけ読む。従来の未設定時の挙動は不変） | .env.example、README.md、app/config/settings.py |
| IT-DEF-003（LOW、UNRESOLVED-accf4b5b446f531a、IT-065） | FR-060（E-060-01） | argparse の `allow_abbrev`（既定 True）により、指定できない `--force` が Django 共通オプション `--force-color` の省略形と解釈され、投入が成功（終了コード0）していた | `Command.create_parser` を Django の `BaseCommand.create_parser` と同じ `CommandParser` 生成に置き換え、`allow_abbrev=False` とし、Django 共通オプション（--version／-v,--verbosity／--settings／--pythonpath／--traceback／--no-color／--force-color／--skip-checks）を登録しない（`BaseCommand.execute`／`call_command` が参照する値は Django の既定値に固定）。受け付けるのは定義ファイル（1件）と `--reset` だけで、それ以外は既存の E-060-01 処理（監査ログ失敗1件、指定できる内容を表示、終了コード1）。README 3章に記載、ASM-IMP-09 を改訂 | app/seeding/management/commands/load_initial_data.py、README.md |

他の管理コマンドの確認：本システムの独自管理コマンドは `load_initial_data` と `test_hooks`（core）の2つ。`test_hooks`（NFR-OM-06、ENV-01 専用の試験用状態設定）は誤ったオプションの扱いを定める要件・エラー仕様がないため変更していない（省略形は argparse の既定動作のまま。曖昧な省略形はエラー）。Django 標準コマンド（migrate 等）は対象外。

E-060-02〜05 の自己確認（IT-065 は E-060-01 で停止し未到達だったため）：下表のとおり要件どおり。挙動変更なし。

スモーク（2026-12-16 02:24〜02:26 JST、compose の app コンテナ、`MINICOMMERCE_ENV=test`、使い捨て DB `smoke_imp_it_cycle1` を作成→migrate→実行→DROP、一時ファイル /tmp/smoke_it は実行後削除。正式な結合試験ではない）：

| 観点 | 結果 |
| --- | --- |
| 指定なし／`--force`／`--res`／`--force-color`／`--verbosity 0`／`--skip-checks`／`--traceback`／定義ファイル2件 | すべて終了コード1、E-060-01、「指定できる内容: 定義ファイル（1件）と --reset」と「何も投入しませんでした」を表示 |
| 存在しない定義ファイル | 終了コード1、E-060-02 |
| JSON として解釈できない／Shift_JIS の定義ファイル | 終了コード1、E-060-03／E-060-03 |
| 値域違反（`--reset` 付き） | 終了コード1、E-060-04（削除なし） |
| 定義ファイル内の業務キー重複 | 終了コード1、E-060-05 |
| `{}` を `--reset` で投入 | 終了コード0、成功（投入件数0） |
| 監査ログ | 失敗の各実行で failure 1件ずつ、成功で success 1件 |
| `manage.py load_initial_data --help` | 使い方に `[-h] [--reset] [definition_file]` のみ表示 |
| IT-065 ノード（`app/tests/integration/test_it_seeding.py::test_initial_load_failures_register_nothing_and_report_every_violation`）を自己確認として実行（junit は /tmp） | 1 passed |

画面（2026-12-16 02:25〜02:27 JST、`docker compose restart app` 後の ENV-01 に Edge・Chrome、headless、`--hide-scrollbars` を外した通常のスクロールバー。購入者の注文1件・カート明細を API で作成。データは直後の Seed 再検査 `--reset` で初期状態に戻した）：

| 観点 | 結果 |
| --- | --- |
| 1280×720 × 2ブラウザ × 14画面（SCR-001／002／003／004／005／006／007／008／009／010／101／102／103／901） | 28表示中、縦スクロールバーが出る12表示（SCR-002／005／006／010／101／103 × 2ブラウザ：IT-093 の失敗件数と一致）を含め、scrollWidth ＞ clientWidth は0件（縦スクロールバーありは 1265＝1265） |
| 1366×768、1920×1080、1280×1024 × 2ブラウザ × 14画面 | 84表示で横スクロール0件 |
| IT-093 ノード（`app/tests/integration/test_it_browser.py::test_no_horizontal_scrollbar_at_1280_by_720`）をホストで自己確認として実行（junit は %TEMP%） | 1 passed |

設定一覧：`python reports/integration-test/tools/static_checks.py NFR-OM-17`（読取り専用）→ `[PASS] NFR-OM-17: 0 violation(s)`（終了コード0）、`NFR-OM-19` も PASS。

回帰（正式な単体試験再実行ではない）：reports/unit-test/scoped-command-spec.json の実施対象204ノード（case_checks 0件）を明示指定して compose の app コンテナで pytest（`MINICOMMERCE_ENV=test`、pytest-django 使い捨て test DB、除外ケース収集なし、junit は /tmp/ut-regression-it-cycle1.xml、reports/unit-test 無変更）→ 終了コード0、421 passed（failures 0、errors 0、skipped 0）。

影響範囲：(1) base.html は全画面共通。1265px 以上の表示幅ではレイアウト不変（main の最大幅で決まるため）、表のセルは長い値のみ折返し。(2) settings は production のときだけ読む HTTPS 関連値の空値・不正値の扱いのみ変更（未設定時の既定値は従来どおり：リダイレクト true、HSTS 0、プロキシヘッダー信頼なし）。ENV-01（development／test）の挙動は不変。(3) `load_initial_data` は定義ファイル＋`--reset` の正常系、E-060-02〜06、`call_command` 経由の呼出しは不変。Django 共通オプションを付けた実行は E-060-01 になる（運用手順・run-check 仕様では未使用）。

再検査：`loop_control.py --root . --run-check` で build／implementation_lint／implementation_compile／implementation_django_check／implementation_migrate／implementation_seed を再実行し、すべて終了コード0・PASS（reports/loop-control/checks/ 更新）。Trace 自己確認 `trace_check.py --scope IMPLEMENTATION --no-write` は C11（派生表が古い）5件のみ（C05／C06／C12 不合格0、派生物の再生成は Traceability Auditor）。`workflow_profile.py --repo-root .` 終了コード0（NO_DESIGN_ADDR）。execution_scope：FUNCTIONAL_STATIC_20261215（docs/requirements/test-execution-scope.json、sha256 e12fec77d289fed6cfa62199badbc2c7ae6be894c124f998dc05d531e712173c）。完了は EXPERIMENT_EXECUTION_TARGETS 内の実装工程の完了であり、全NFR達成を意味しない。