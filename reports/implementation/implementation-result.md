# Implementation工程 結果報告：MiniCommerce

| 項目 | 内容 |
|---|---|
| run_id | RUN-C0-MC-20261214-001 |
| workflow_profile | NO_DESIGN_ADDR（C0）。設計書・ADDR・実装タスク表・判断文書・設計Gateは作成していない |
| 親Agent | SDLC Orchestrator（他Agentは起動していない。コミットしていない） |
| ステータス | SUCCESS（Producerとしての完了。工程の品質PASS・遷移判定は親が行う） |
| 入力 | docs/requirements/ 分割要件一式・UC-001〜UC-013、expected-fr.txt（26件）、Steering、受領補足条件、reports/requirements/* |
| 修正サイクル | cycle 1（2026-12-14、Implementation工程内修正）。Security Review FAIL（SEC-IMP-001 HIGH、台帳 UNRESOLVED-06568d5d083029b9 の修正1回目）と LOW 指摘（QR-IMPL-001〜004、SEC-IMP-002〜004、カート作成の懸念）への対応。詳細は 9章。再Assurance 後の LOW 指摘（QR-IMPL-005、SEC-IMP-005）への対応は 10章 |

## 1. 成果物

| 区分 | Path | 内容 |
|---|---|---|
| 新規 | `app/` 一式（Python・テンプレート 18・JS 1・CSS 1・マイグレーション 6） | 単一Djangoプロジェクト（config / core / accounts / catalog / cart / orders / payments / operations / api / web） |
| 新規 | `app/seed/initial_data.json` | 架空値のみの初期データ定義（管理者ごとに異なるパスワード） |
| 新規 | `app/Dockerfile`, `app/requirements.txt`, `app/pyproject.toml`, `app/.dockerignore`, `app/README.md` | 実行環境・依存（版固定）・ruff/pytest設定・ENV-01手順書 |
| 新規 | `compose.yaml`, `.env.example` | サービス app・db（PostgreSQL 16、5432）。.env.example は実値なし |
| 変更 | `.gitignore` | `.env`、`app/*.sqlite3`、`app/staticfiles/` 等を除外（reports 配下は除外しない） |
| 新規 | `reports/loop-control/run-build.json`, `reports/loop-control/checks/build-IMPLEMENTATION.json` | build Check の実行仕様と結果（PASS） |
| 新規 | `reports/loop-control/checks/producer-IMPLEMENTATION.json`, 本書 | Producer結果 |

要件文書・Steering・expected-fr.txt・派生トレーサビリティ表は変更していない。

## 2. Requirement Coverage（FR 26件）

全件 IMPLEMENTED。実装箇所は業務ロジック（API・画面共通）/ Web API / 画面の順。

| FR | 状態 | 主な実装箇所 |
|---|---|---|
| FR-001 会員登録 | IMPLEMENTED | accounts/services.py `register_member`, accounts/validators.py / `POST /api/users` / web `signup`（SCR-003） |
| FR-002 ログイン | IMPLEMENTED | accounts/services.py `verify_credentials`, `api_login`, `record_screen_login` / `POST /api/auth/login` / web `login`（SCR-004） |
| FR-003 ログアウト | IMPLEMENTED | accounts/services.py `api_logout`, `record_screen_logout` / `POST /api/auth/logout`（204）/ web `logout`（UI-20） |
| FR-004 ログイン利用者情報照会 | IMPLEMENTED | accounts/services.py `user_dict` / `GET /api/auth/me` / web context_processors（UI-05 氏名表示） |
| FR-010 商品分類一覧照会 | IMPLEMENTED | catalog/services.py `category_tree` / `GET /api/categories` / web `product_list`（SCR-001） |
| FR-011 商品一覧検索 | IMPLEMENTED | catalog/services.py `search_products` / `GET /api/products` / web `product_list`（SCR-001） |
| FR-012 商品詳細照会 | IMPLEMENTED | catalog/services.py `product_detail` / `GET /api/products/{id}` / web `product_detail`（SCR-002） |
| FR-020 カート照会 | IMPLEMENTED | cart/services.py `get_cart`, `cart_content` / `GET /api/cart` / web `cart_view`・`checkout`・ヘッダー点数 |
| FR-021 カート明細追加 | IMPLEMENTED | cart/services.py `add_item` / `POST /api/cart/items` / web `add_to_cart`（SCR-002） |
| FR-022 カート明細数量変更 | IMPLEMENTED | cart/services.py `change_quantity` / `PATCH /api/cart/items/{id}` / web `change_quantity` |
| FR-023 カート明細削除 | IMPLEMENTED | cart/services.py `remove_item` / `DELETE /api/cart/items/{id}` / web `remove_item`（確認あり） |
| FR-024 クーポン適用 | IMPLEMENTED | cart/services.py `apply_coupon` / `POST /api/cart/coupon` / web `apply_coupon` |
| FR-025 クーポン解除 | IMPLEMENTED | cart/services.py `remove_coupon` / `DELETE /api/cart/coupon` / web `remove_coupon` |
| FR-026 注文金額計算 | IMPLEMENTED | cart/pricing.py `calculate`（FR-020〜025・FR-030 から適用） |
| FR-030 注文確定 | IMPLEMENTED | orders/services.py `place_order`, `validate_shipping`, `_next_order_number` / `POST /api/orders`（201）/ web `checkout`（SCR-006→SCR-007） |
| FR-031 支払（模擬決済） | IMPLEMENTED | orders/services.py `pay_order`, payments/gateway.py, payments/mock.py / `POST /api/orders/{id}/payment` / web `payment`（SCR-008） |
| FR-032 注文履歴一覧照会 | IMPLEMENTED | orders/services.py `list_my_orders` / `GET /api/orders` / web `order_history`（SCR-009） |
| FR-033 注文詳細照会（購入者） | IMPLEMENTED | orders/services.py `get_my_order`, `order_detail` / `GET /api/orders/{id}` / web `order_detail`・`order_complete` |
| FR-034 注文キャンセル（購入者） | IMPLEMENTED | orders/services.py `cancel_my_order`, `_cancel` / `POST /api/orders/{id}/cancel` / web `cancel_order` |
| FR-040 在庫単位一覧照会 | IMPLEMENTED | catalog/services.py `admin_sku_list` / `GET /api/admin/skus` / web admin `sku_list`（SCR-101） |
| FR-041 注文一覧検索（管理者） | IMPLEMENTED | orders/services.py `admin_search_orders` / `GET /api/admin/orders` / web admin `order_list`（SCR-102） |
| FR-042 注文詳細照会（管理者） | IMPLEMENTED | orders/services.py `admin_get_order` / `GET /api/admin/orders/{id}` / web admin `order_detail`（SCR-103） |
| FR-043 出荷登録 | IMPLEMENTED | orders/services.py `admin_ship` / `POST /api/admin/orders/{id}/shipment` / web admin `ship` |
| FR-044 配達完了登録 | IMPLEMENTED | orders/services.py `admin_deliver` / `POST /api/admin/orders/{id}/delivery` / web admin `deliver` |
| FR-045 注文キャンセル（管理者） | IMPLEMENTED | orders/services.py `admin_cancel` / `POST /api/admin/orders/{id}/cancel` / web admin `cancel` |
| FR-060 初期データ一括投入 | IMPLEMENTED | operations/loader.py, operations/management/commands/load_initial_data.py（`--reset`、終了コード0/1） |

### 2.1 FR以外の要件

| 要件 | 状態 | 実装・確認 |
|---|---|---|
| 権限・PRM-01・CMN-02/03/04/14/18 | IMPLEMENTED | accounts/access.py。全サービスが ①認証→②権限→③入力→④存在・所有→⑤状態→⑥業務ルール の順で判定。他人の注文・明細は対象なし。APIは本文解析前に権限判定 |
| CMN-09〜12 / NFR-SC-08・09・18・19 | IMPLEMENTED | API：256bit乱数トークン（DBはSHA-256のみ保持）、24時間、ログアウトで失効、多重ログイン可。画面：Djangoセッション（HttpOnly、本番Secure、ログイン時キー再生成）、無操作30分で切断（core/middleware.py） |
| CMN-13/15/16/17、NFR-SC-04 | IMPLEMENTED | core/text.py（前後空白除去：半角・全角空白・タブ・改行）、FieldErrors で全項目通知、画面は入力値保持（パスワード除く） |
| CMN-19〜23、NFR-PF-07、VUL-07 | IMPLEMENTED | 購入者行→在庫単位行（id昇順）→注文番号カウンタのロック順、注文行ロック、部分一意制約（利用中カート1件、承認決済1件）、在庫 CHECK≥0、全更新を1トランザクション |
| CMN-22 / NFR-US-10 / UI-15 | IMPLEMENTED | 画面フォームの一回限りトークン（core/formguard.py、DB一意制約）＋ JS の二重送信抑止（web/static/web/app.js） |
| CMN-24〜27、DR-015、NFR-SC-22・23 | IMPLEMENTED | 監査ログ（login_success / login_failure / logout / initial_data_load）、注文状態履歴。照会・変更手段なし |
| CMN-29〜32、NFR-EN-04 | IMPLEMENTED | core/clock.py（JST・秒単位）、core/money.py、ISO 8601 +09:00 出力、画面は YYYY/MM/DD HH:MM |
| CMN-35/36、NFR-PF-08 | IMPLEMENTED | core/pagination.py（20件・50件）、PostgreSQL は "C" 照合順序でコードポイント順 |
| CMN-38/39 | IMPLEMENTED | マスタ保守は FR-060 のみ。登録順は自動採番キー |
| MSG-01〜07、UI-01〜44、SCR-001〜SCR-901 | IMPLEMENTED | web/templates/web/*.html。確認ダイアログ、メッセージ文言、表示規約、UI-44 全画面表示、ページタイトル「画面名｜MiniCommerce」 |
| IFR-001（IF-01-*） | IMPLEMENTED | payments/gateway.py（1回送信・10秒待ち・自動再送なし・応答検証）、payments/mock.py（1秒以内、MOCK-+英数16桁） |
| DR-001〜DR-015、CD-01〜08、DQ-01〜50 | IMPLEMENTED | 各 models.py とマイグレーション。CD-06 は orders/prefectures.py |
| NFR-OM-01・18 / LOG-01〜06、NFR-SC-06 | IMPLEMENTED | core/logging.py（JSON Lines）、X-Request-ID 引継ぎ、アクセスログ（クエリ文字列なし）、API・画面の拒否応答ログ、エラーログは例外型と発生箇所のみ、決済連携ログ |
| NFR-OM-04・05・13 | IMPLEMENTED | `--reset`、起動時 migrate（1操作で起動）、違反時は全件取消し・違反全件通知 |
| NFR-OM-06 | IMPLEMENTED | core/testhooks.py、api/testsupport.py（現在日時固定、模擬決済の遅延・接続不可・応答不正、注文確定途中障害）。本番設定では起動拒否 |
| NFR-OM-17、NFR-SC-07 | IMPLEMENTED | 全設定を環境変数化。秘密鍵・DB資格情報のハードコードなし。.env.example は実値なし |
| NFR-SC-01・16 | IMPLEMENTED | Django PBKDF2（ソルト付き）、パスワード条件 accounts/validators.py |
| NFR-SC-05、VUL-05・06 | IMPLEMENTED | テンプレート自動エスケープ、画面更新は POST＋CSRF、API は Bearer のみ（Cookie認証なし）、ログイン後の戻り先は自サイト内パスに限定 |
| NFR-SC-10、VUL-08・13 | IMPLEMENTED | 本番で DEBUG=true は起動拒否、エラー応答に内部情報なし、本番は gunicorn |
| NFR-SC-24、MSG-04 | IMPLEMENTED | 購入者に決済記録・実行者ID・仕入先を返さない。決済要求は4項目のみ |
| NFR-EN-01〜05・08・09・11、NFR-LG-02 | IMPLEMENTED | Python 3.12 / Django 5.2 LTS（5.2.20）/ DRF 3.18.3 / PostgreSQL 16 / Docker Compose、外部CDNなし、ruff 指摘0件、総額表示 |
| NFR-SC-11、VUL-09・10 | IMPLEMENTED（cycle 1） | 依存の固定版を既知脆弱性のない版へ更新し、OSV で全依存（推移的依存・イメージ内 pip を含む）を照合して該当0件（9.2）。リリース前の脆弱性診断（NFR-SC-29）は試験工程 |
| NFR-PF-01〜06・09〜11・14〜16、NFR-AV-*、NFR-OM-02・03・09〜11・14〜16、NFR-SC-02（TLS）・11・20・26・29、NFR-US-05（適合確認） | DELEGATION_REQUIRED | 性能・負荷・耐久・脆弱性診断・アクセシビリティ適合確認は試験工程、ENV-02（本番基盤・監視・バックアップ・TLS終端・保存時暗号化・ログ保管基盤）は本比較実験の対象外（OQ-PJ-001〜003） |
| OOS-01〜OOS-16 | 遵守 | 実決済・マスタ保守画面・在庫補充・返品返金・メール通知・ゲスト購入・アカウントロック・自動キャンセル・帳票等は未実装 |

## 3. 実装で選択した方式と根拠（「設計で決定」事項）

| 事項 | 選択 | 根拠 |
|---|---|---|
| 決済MOCK呼出し・認証（IFR-001、IF-01-SEC-01） | プロセス内呼出し（設定 `MC_PAYMENT_GATEWAY` で実装を差替え可能）。別スレッドで実行し最大10秒待機、超過・例外・応答不正は連携エラー。認証情報なし（外部通信なし） | IF-01-PRT-*（指定なし）、XCN-02、NFR-PF-17、IF-01-EXC-02〜04 |
| コード値（CD-01〜05・07・08） | buyer/admin、created/paid/shipped/delivered/cancelled、fixed/percent、active/ordered、approved/declined/error、login_success/login_failure/logout/initial_data_load、success/failure | 受領補足条件2.2〜2.3の既存表現（buyer/admin、created、declined/error、login_failure、initial_data_load）に合わせた |
| 決済記録・状態履歴・監査ログの識別 | 内部自動採番キー。「記録した順」もこのキー | DR-013〜015（利用者指定の識別子なし） |
| 初期データ定義ファイル | UTF-8 JSON（BOM可）、6データ種別の配列、行番号は種別ごと記載順1始まり（形式は app/README.md 4章） | FR-060、受領補足条件2.4（`seed/initial_data.json`） |
| APIエンドポイント・エラーコード・context | app/README.md 5章。context は業務エラーの判定値（数量上限・在庫不足一覧・有効期間・最低購入金額・現在状態・非公開在庫単位ID一覧） | 受領補足条件2.1、ERR-02、各FR例外表 |
| 注文番号 | 単一カウンタ行を行ロックして採番（PO-+8桁、確定順に増加、ロールバック時は欠番可） | D-10-02 |
| 同時実行制御 | 行ロック（select_for_update）＋部分一意制約＋CHECK制約、ロック順序固定でデッドロック回避 | CMN-19/20/23、DQ-09/14/18 |
| 画面の二重送信 | フォーム毎の一回限りトークン（DB一意）＋JS | UI-15、CMN-22 |
| 日時 | 業務判定用の単一時計（JST・秒切捨て）。試験時のみ固定可能 | CMN-29、NFR-OM-06(1) |
| モジュール分割 | 業務ルールは services 層に集約し API（DRF）と画面（Djangoテンプレート）が同じ関数を呼ぶ | CMN-34、受領Steering4章 |
| 画面デザイン | サーバーサイドレンダリング、最小限の CSS/JS（確認ダイアログ・二重送信抑止のみ） | NFR-EN-09、UI-35 |

## 4. DB Testability

| 観点 | 結果 | 根拠 |
|---|---|---|
| 接続情報の外部化 | PASS | `MC_DB_ENGINE/HOST/PORT/NAME/USER/PASSWORD`（config/settings.py）。ハードコードなし |
| テストDBへの接続 | PASS | 一時SQLite（MC_SQLITE_PATH）と Docker の PostgreSQL 16 の両方で migrate・初期データ投入・スモーク確認。pytest-django は使い捨てテストDBを作成 |
| Production DB 依存 | PASS | 本番接続先・本番資格情報への依存なし。起動時に外部接続なし |
| スキーマ再現性 | PASS | Django マイグレーション（6件）。`makemigrations --check` 差分なし |
| 初期データ非依存 | PASS | 固定IDに依存しない（注文番号カウンタ行はマイグレーションで作成、欠落時も自動作成） |

## 5. Build / Check 実行結果（同一原因の修正ループ記録を含む）

| # | コマンド（作業ディレクトリ） | 終了コード | 結果 |
|---|---|---|---|
| 1 | `python manage.py check`（app、一時SQLite） | 0 | issues 0 |
| 2 | `python manage.py makemigrations --check --dry-run`（app） | 0 | No changes |
| 3 | `python manage.py migrate --noinput`（app、一時SQLite） | 0 | 全マイグレーション適用 |
| 4 | `ruff check .`（app、ruff 0.17.1） | 0 | All checks passed（指摘0件） |
| 5 | `python .github/skills/failure-triage/scripts/loop_control.py --run-check reports/loop-control/run-build.json`（ルート） | 0 | PASS（check＋makemigrations --check＋ruff） |
| 6 | `MC_ENVIRONMENT=production` で DEBUG=true / MC_TEST_HOOKS_ENABLED=true / 秘密鍵なし | 1（意図どおり） | いずれも ImproperlyConfigured で起動拒否 |
| 7 | `python manage.py check --deploy`（production 設定） | 0 | 警告2件（HSTS includeSubDomains / preload。本番ドメイン・TLS終端未決 OQ-PJ-003 に依存） |
| 8 | `docker compose build` | 0 | イメージ作成成功 |
| 9 | `docker compose up -d` | 0 | app・db 起動、http://localhost:8000 応答 200 |
| 10 | `docker compose exec app python manage.py migrate` | 0 | No migrations to apply（起動時適用済み） |
| 11 | `docker compose exec app python manage.py load_initial_data seed/initial_data.json --reset` | 0 | 利用者4・仕入先3・商品分類7・商品6・所属7・在庫単位7・クーポン2 |
| 12 | 同（`--reset` なしで再実行） | 1 | 業務キー重複（E-060-05）で全件不投入・監査ログ失敗1件 |
| 13 | `docker compose exec app ruff check .` | 0 | All checks passed |
| 14 | `docker compose exec app pytest` | 5 | テスト未作成（no tests collected）。テスト作成は Unit/Integration 工程 |
| 15 | `python -m pytest .github -q`（既存回帰：フレームワーク試験） | 0 | 630 passed（修正後） |
| 16 | `trace_check.py --scope IMPLEMENTATION --no-write` | 1 | C05/C06/C12 指摘0件。残5件は C11（派生表が未再生成。Traceability Auditor の再生成対象で手編集禁止） |

検証後、Compose 環境は `docker compose down -v` で破棄し、検証用の一時 .env・一時DBは削除した。

追加の確認（使い捨てDB上のアドホック検証。テストファイルは作成していない）：
- Django テストクライアントによるAPI・画面スモーク 99項目：SQLite 99/99、PostgreSQL 16（コンテナ内）99/99。
- 画面のエラー表示経路 13項目：13/13。
- 初期データ投入の失敗経路（引数なし・不正オプション・ファイルなし・JSON不正・Shift_JIS・値域/一意性/参照/階層/循環違反）：全て終了コード1、監査ログ失敗1件、違反全件表示（値は非表示）。
- 同一在庫単位（在庫5）への10並列注文確定（gunicorn＋PostgreSQL）：成功5件・INSUFFICIENT_STOCK 5件・在庫0（AC-UC-006-020 の条件）。

修正ループ（同一原因ごと。初回失敗 cycle=0、いずれも修正1回で解消）：

| 原因 | cycle 0 | 修正 | 結果 |
|---|---|---|---|
| trace注釈の部分集合不一致（C06：cart/services.py、web/views/base.py） | C06 5件 | 1回目：先頭注釈に FR-030・SCR-xxx を追加 | 解消 |
| エントリポイントスクリプトの CRLF による app コンテナ起動失敗 | 起動失敗 | 1回目：スクリプトを廃止し Dockerfile CMD で migrate→gunicorn | 解消 |
| 検証用一時 .env の CRLF（環境要因。成果物ではない） | DB認証失敗 | 1回目：LF で再作成（README に注意を記載） | 解消 |
| .gitignore の `*.sqlite3` が reports/experiments の events.sqlite3 を除外（既存回帰2件失敗） | 2 failed | 1回目：`app/*.sqlite3` に限定 | 630 passed |
| import 並び（ruff I001） | 1件 | 1回目：`ruff check --fix` | 0件 |

## 6. ASSUMPTION

| ID | 仮定 | 理由・影響 |
|---|---|---|
| IA-01 | 決済否認（PAYMENT_DECLINED）は 409、連携エラーは 502 | 受領補足条件2.1の HTTP ステータス対応（業務エラー409・外部連携エラー502） |
| IA-02 | API の模擬決済指示は `approve` / `decline`、空文字・省略は承認 | 受領補足条件2.5、FR-031 手順3 |
| IA-03 | 都道府県は API ではコード `"01"〜"47"`、画面では名称選択（値はコード） | CD-06、AC-UC-006-007/009 |
| IA-04 | 画面の CSRF 検証失敗は SCR-901（権限なし）として表示 | NFR-SC-05 の拒否を利用者に示すため。データ変更なし |
| IA-05 | `--reset` で削除する「監査ログ以外の全データ」にログイン状態（APIトークン・画面セッション）を含める | FR-060 手順9「削除した利用者のログイン状態は無効になる」 |
| IA-06 | 試験用状態の API（/api/test-support/*）は認証なし。ENV-01 で明示的に有効化した場合のみ応答し、本番設定では起動拒否 | NFR-OM-06。本番では設定不可 |
| IA-07 | 画面のログイン（セッション）と API のログイン（トークン）は別のログイン状態として扱い、それぞれ監査ログを記録 | FR-002（ログインごとに新しいログイン状態） |

## 7. 未解決・既知の制約（BLOCKED / REQUIREMENT_ERROR なし）

- 単体・結合テスト未作成のため `pytest` は終了コード5（収集0件）。後続工程で作成する。
- C11（派生トレーサビリティ表）は Traceability Auditor の再生成待ち。
- `check --deploy` の HSTS 警告2件は本番ドメイン・TLS終端（OQ-PJ-003）確定後に設定（`DJANGO_SECURE_HSTS_SECONDS` 等は環境変数で設定可能）。
- 支払の承認待ち（最大10秒）の間は当該注文の行ロックを保持するため、同一注文への同時キャンセルは待機後に逐次判定される（逐次実行と同じ結果）。
- 依存ライブラリの既知脆弱性確認（NFR-SC-11）は cycle 1 で OSV 照合を実施し該当0件（9.2）。ベースイメージの OS パッケージ（Debian）の照合とリリース前の脆弱性診断（NFR-SC-29）は試験・運用工程。
- 監査ログ・注文データの保存期間経過分の削除（年1回の手作業）は運用手順書の範囲で、削除ツールは本リリース対象外（RET-08〜15「手動」）。
- `app/seed/initial_data.json` は ENV-01 用の架空データで、平文パスワードは FR-060 の定義ファイル仕様による（管理者ごとに異なる値）。本番投入用ではない（cycle 1 でイメージから除外し README に本番不使用を明記。9.1 SEC-IMP-004）。
- cycle 1 以降、`MC_ENVIRONMENT` は必須（未設定で起動拒否）。Docker を使わずに `manage.py`・`pytest` を実行する場合は `MC_ENVIRONMENT=test` 等を設定する（後続 Test 工程への申し送り）。
- 既存の未決事項（ISSUE-REVIEW-001/QR-REQ-004、SEC-REQ-001、BOQ/FOQ/NOQ/DOQ/XOQ/SOQ/OQ-PJ）は変更していない。SEC-REQ-001 のとおり登録済みメールアドレス通知・試行回数無制限は要件どおり実装。

## 8. Result Contract（cycle 1 修正後）

```yaml
status: SUCCESS
workflow_profile: NO_DESIGN_ADDR
run_id: RUN-C0-MC-20261214-001
repair_cycle: 1   # SEC-IMP-001 (ledger UNRESOLVED-06568d5d083029b9): cycle 0 failure -> fix 1
artifacts:
  - app/
  - compose.yaml
  - .env.example
  - .gitignore
  - app/README.md
  - reports/implementation/implementation-result.md
  - reports/loop-control/run-build.json
  - reports/loop-control/checks/build-IMPLEMENTATION.json
  - reports/loop-control/checks/producer-IMPLEMENTATION.json
requirement_coverage:
  - {requirement: FR-001, status: IMPLEMENTED, implementation: [app/accounts/services.py, app/api/views.py, app/web/views/account.py]}
  - {requirement: FR-002, status: IMPLEMENTED, implementation: [app/accounts/services.py, app/api/authentication.py, app/web/views/account.py]}
  - {requirement: FR-003, status: IMPLEMENTED, implementation: [app/accounts/services.py, app/api/views.py, app/web/views/account.py]}
  - {requirement: FR-004, status: IMPLEMENTED, implementation: [app/accounts/services.py, app/api/views.py, app/web/context_processors.py]}
  - {requirement: FR-010, status: IMPLEMENTED, implementation: [app/catalog/services.py, app/api/views.py, app/web/views/catalog.py]}
  - {requirement: FR-011, status: IMPLEMENTED, implementation: [app/catalog/services.py, app/api/views.py, app/web/views/catalog.py]}
  - {requirement: FR-012, status: IMPLEMENTED, implementation: [app/catalog/services.py, app/api/views.py, app/web/views/catalog.py]}
  - {requirement: FR-020, status: IMPLEMENTED, implementation: [app/cart/services.py, app/api/views.py, app/web/views/cart.py]}
  - {requirement: FR-021, status: IMPLEMENTED, implementation: [app/cart/services.py, app/api/views.py, app/web/views/catalog.py]}
  - {requirement: FR-022, status: IMPLEMENTED, implementation: [app/cart/services.py, app/api/views.py, app/web/views/cart.py]}
  - {requirement: FR-023, status: IMPLEMENTED, implementation: [app/cart/services.py, app/api/views.py, app/web/views/cart.py]}
  - {requirement: FR-024, status: IMPLEMENTED, implementation: [app/cart/services.py, app/api/views.py, app/web/views/cart.py]}
  - {requirement: FR-025, status: IMPLEMENTED, implementation: [app/cart/services.py, app/api/views.py, app/web/views/cart.py]}
  - {requirement: FR-026, status: IMPLEMENTED, implementation: [app/cart/pricing.py]}
  - {requirement: FR-030, status: IMPLEMENTED, implementation: [app/orders/services.py, app/api/views.py, app/web/views/cart.py]}
  - {requirement: FR-031, status: IMPLEMENTED, implementation: [app/orders/services.py, app/payments/gateway.py, app/payments/mock.py, app/web/views/orders.py]}
  - {requirement: FR-032, status: IMPLEMENTED, implementation: [app/orders/services.py, app/api/views.py, app/web/views/orders.py]}
  - {requirement: FR-033, status: IMPLEMENTED, implementation: [app/orders/services.py, app/api/views.py, app/web/views/orders.py]}
  - {requirement: FR-034, status: IMPLEMENTED, implementation: [app/orders/services.py, app/api/views.py, app/web/views/orders.py]}
  - {requirement: FR-040, status: IMPLEMENTED, implementation: [app/catalog/services.py, app/api/views.py, app/web/views/admin.py]}
  - {requirement: FR-041, status: IMPLEMENTED, implementation: [app/orders/services.py, app/api/views.py, app/web/views/admin.py]}
  - {requirement: FR-042, status: IMPLEMENTED, implementation: [app/orders/services.py, app/api/views.py, app/web/views/admin.py]}
  - {requirement: FR-043, status: IMPLEMENTED, implementation: [app/orders/services.py, app/api/views.py, app/web/views/admin.py]}
  - {requirement: FR-044, status: IMPLEMENTED, implementation: [app/orders/services.py, app/api/views.py, app/web/views/admin.py]}
  - {requirement: FR-045, status: IMPLEMENTED, implementation: [app/orders/services.py, app/api/views.py, app/web/views/admin.py]}
  - {requirement: FR-060, status: IMPLEMENTED, implementation: [app/operations/loader.py, app/operations/management/commands/load_initial_data.py]}
db_testability:
  connection_externalized: PASS
  test_database_connectable: PASS
  production_database_dependency: PASS
  schema_reproducible: PASS
validation:
  requirement_coverage: PASS
  build: PASS
  existing_tests: PASS   # .github framework regression 630 passed; no app tests exist yet (pytest exit 5)
  out_of_scope: PASS
  dependency_vulnerabilities: PASS   # OSV 2026-12-14T02:15:09+09:00: all 20 resolved packages 0 known vulnerabilities
assumptions: [IA-01, IA-02, IA-03, IA-04, IA-05, IA-06, IA-07, IA-08]
open_issues:
  - "C11 derived traceability tables need regeneration by Traceability Auditor (not hand-edited)"
  - "check --deploy W004 (HSTS seconds) / W020 (empty ALLOWED_HOSTS, fail-closed) pending production domain/TLS (OQ-PJ-003)"
  - "No unit/integration tests yet (pytest exit 5)"
  - "Cart-creation concern on header cart count not adopted: FR-020 6.8.1 defines it as an FR-020 trigger (see 9.1)"
delegation_required:
  - "Unit/Integration test creation and execution (UnitTest / IntegrationTest). Set MC_ENVIRONMENT=test outside Docker"
  - "Performance, load, endurance, vulnerability scan (NFR-SC-29), base image OS package scan, accessibility conformance (test/review phases)"
  - "ENV-02 items: monitoring, backups, TLS termination, encryption at rest, log retention platform (out of scope for this experiment)"
summary: >
  要件26FRと共通機能・権限・エラー仕様・NFR・データ要件を Django 5.2/DRF/PostgreSQL 16 で実装。
  API と画面は同一の services 層を使用。初期データ一括投入、模擬決済（遅延・接続不可・応答不正の試験状態付き）、
  JSON Lines ログ、本番で無効化される試験用状態を含む。cycle 1 で Django 5.2.20 / DRF 3.18.3 / pip 26.3.1 へ更新し
  OSV 照合で全依存の既知脆弱性0件、LOW 指摘 7件を修正（カート作成の懸念1件は要件どおりのため不採用）。
  check/makemigrations/ruff/loop_control build/docker compose 一式が成功、既存回帰 630 passed。BLOCKED・REQUIREMENT_ERROR なし。
```

## 9. cycle 1 修正記録（2026-12-14、Implementation工程内修正）

入力：reports/security-review/security-review-report.md（FAIL、SEC-IMP-001 HIGH Blocking、SEC-IMP-002〜004 LOW）、reports/quality-review/quality-review-report.md（PASS、QR-IMPL-001〜004 LOW）、Security Review 6章の観察事項（ヘッダーのカート点数表示によるカート作成）。

### 9.1 指摘ごとの対応

| 指摘 | 対応 | 内容・根拠 | 変更ファイル |
|---|---|---|---|
| SEC-IMP-001 [HIGH] 依存の既知脆弱性 | RESOLVED | Django 5.2.7→**5.2.20**（5.2 LTS の最新修正版）、djangorestframework 3.16.1→**3.18.3**（最新。NFR-EN-09「3.15 以上」を満たす）。ベースイメージ同梱の pip 25.0.1 にも既知脆弱性（CVSS 3.1 基本値 7.0 以上の GHSA-wf93-45jw-7689 を含む）があるため Dockerfile で **pip 26.3.1** に固定更新。他の依存（psycopg 3.2.10・gunicorn 23.0.0・whitenoise 6.8.2・試験ツール）は該当0件のため版を維持。照合結果は 9.2 | app/requirements.txt, app/Dockerfile, app/README.md |
| QR-IMPL-001 FR-060 が Django 標準オプションを受付 | RESOLVED | `run_from_argv` で定義ファイル以外の引数は `--reset` だけを許可し、`--verbosity`・`--no-color`・`--traceback`・`--settings` 等は E-060-01（終了コード1・失敗の監査ログ1件・何も投入しない）。FR-060 6.26.2・手順1、E-060-01 | app/operations/management/commands/load_initial_data.py, app/README.md |
| QR-IMPL-002 成功時監査ログの発生日時≠投入時刻 | RESOLVED | `record_audit` に発生日時の引数（省略時は現在時刻。FR-002/003 は従来どおり）を追加し、FR-060 は成功・失敗とも投入時刻（処理開始時刻＝利用者の登録日時に使う値）を記録。FR-060 6.26.3・手順11、DR-015 | app/accounts/services.py, app/operations/management/commands/load_initial_data.py |
| QR-IMPL-003 SCR-005 数量変更の業務エラー表示位置 | RESOLVED | 数量上限超過・在庫不足は画面上部のメッセージ領域（UI-08、error-box）に SCR-005-OP01 の文言で表示し、入力値は明細行に保持。入力エラー（未入力・0以下・整数以外）は従来どおり明細行。UI-08、UI-29、SCR-005-OP01 | app/web/views/cart.py |
| QR-IMPL-004 決済待ち上限が環境変数で可変 | RESOLVED | `MC_PAYMENT_TIMEOUT_SECONDS` を環境変数から読まず 10 秒固定の定数に変更。待ち上限超過の試験は NFR-OM-06(2) の遅延設定（本番無効）で再現する。FR-031 手順6・7、IFR-001、E-031-07 | app/config/settings.py, app/payments/gateway.py, app/README.md |
| SEC-IMP-002 MC_ENVIRONMENT 未設定時に development 扱い | RESOLVED | 既定値を廃止し、未設定・空なら ImproperlyConfigured で起動拒否（fail-closed）。compose.yaml の app にも `MC_ENVIRONMENT: ${MC_ENVIRONMENT:?...}` を追加（.env 必須は従来の MC_DB_USER と同じ）。.env.example は `MC_ENVIRONMENT=development` を維持し「必須」と明記、README 2章に記載。ENV-01 の手順（.env.example をコピー→compose build/up）は変更なしで動作確認済み。loop-control の build Check は子プロセスへ `MC_ENVIRONMENT`（未設定時 test）を渡すよう run-build.json を更新。NFR-OM-17、VUL-08、NFR-SC-09・10 | app/config/settings.py, compose.yaml, .env.example, app/README.md, reports/loop-control/run-build.json |
| SEC-IMP-003 4300桁超の数字列で 500 | RESOLVED | `parse_int` は先頭の 0 を除いた有効桁数が 100 桁を超える数字列（および絶対値 10^100 以上の整数）を整数として扱わない（NFR-SC-04 の桁数検証）。識別子は対象なし（404、CMN-18）、ページ番号・数量等は入力エラー（400）。100 桁以下の値の扱い（例：総ページ数超のページ番号は空の一覧）は従来どおり。JSON 本文の巨大整数リテラルは DRF の解析エラー（400） | app/core/text.py |
| SEC-IMP-004 seed の平文パスワードがイメージに同梱 | RESOLVED（要件は変更せず） | `app/.dockerignore` に `seed/` を追加しコンテナイメージから除外（DCN-08「平文パスワードを含む初期データの保管は運用者が本システムの外で行う」）。ENV-01 は compose.yaml のバインドマウントで `seed/initial_data.json` を参照するため受領補足条件 2.4 のコマンドは不変。README 4章に「ENV-01 専用・本番では使用しない、本番の管理者初期パスワードは運用者がシステム外で管理者ごとに作成（NFR-SC-16、VUL-08）」を明記。投入拒否等の機能追加はしない（要件外） | app/.dockerignore, app/README.md |
| カート作成の懸念（Security Review 6章・ヘッダーのカート点数） | **不採用**（要件どおり） | FR-020 6.8.1 の起動契機に「購入者向けの各画面にカートの合計点数を表示するとき」が明記され、6.8.4 手順4・6.8.5 データ更新・6.8.6 事後条件（正常終了時は利用中カートがちょうど1件存在）により、ヘッダー表示は FR-020 の正常終了としてカートを作成する。ST-CART-01・UPD-11 の作成契機（FR-020/021/025 の正常終了）に該当し、表示処理で作らない変更は FR-020 の事後条件に反する。SCR-002-OP01「カートは変更しない」は FR-021 の失敗結果の規定で、SCR-002 の表示（ヘッダー＝FR-020）時点で利用中カートは既に存在するため再表示で新規作成は起きない。認証・権限判定後のみ作成・失敗時ロールバックは維持。根拠をコードコメントに追記 | app/web/context_processors.py（コメントのみ） |

追加の ASSUMPTION：

| ID | 仮定 | 理由・影響 |
|---|---|---|
| IA-08 | （10章で改定）有効桁数が 100 桁を超える整数表記は、正確な値を作らず「十分大きい値」±10^100 として扱い、通常の規則で判定する：識別子は対象なし（404、CMN-18）、ページ番号は総ページ数超で 0 件（CMN-35）、数量は上限超過の業務エラー（409、E-021-05／E-022-05）、負の値は下限未満の入力エラー、初期データ投入は値域違反（E-060-04）。JSON 本文の整数リテラルも同じ規則。結果に含めるページ番号・要求後の数量はこの代替値（10^100）を示す | NFR-SC-04（桁数）。巨大値を int 変換・DB へ渡さず 500 を防ぎつつ、要件の明示規則を維持する（QR-IMPL-005）。代替値は業務上の値域（64bit 識別子、数量 1〜10、ページ番号）を大きく超え、AC の判定結果に影響しない |

### 9.2 依存ライブラリの既知脆弱性照合（NFR-SC-11、VUL-09）

- 照会日時：2026-12-14T02:15:09+09:00（pip 関連は同 02:17 頃に追加照会）
- 照会先：OSV（https://api.osv.dev/v1/querybatch、ecosystem PyPI）。送信はパッケージ名と版のみ（Repository の内容は送信していない）
- 対象：`app/requirements.txt` を一時 venv（%TEMP%、照合後に削除）へ導入して解決された全パッケージ（推移的依存を含む）と、コンテナイメージ内の pip。コンテナ内 `pip list` も同じ版の組合せであることを確認

| パッケージ | 版 | 該当件数 | 区分 |
|---|---|---|---|
| Django | 5.2.20 | 0 | 実行（旧 5.2.7 は 70 件） |
| djangorestframework | 3.18.3 | 0 | 実行（旧 3.16.1 は 7 件） |
| psycopg / psycopg-binary | 3.2.10 / 3.2.10 | 0 / 0 | 実行 |
| gunicorn | 23.0.0 | 0 | 実行 |
| whitenoise | 6.8.2 | 0 | 実行 |
| asgiref | 3.13.0 | 0 | 実行（推移） |
| sqlparse | 0.6.1 | 0 | 実行（推移） |
| typing_extensions | 4.16.0 | 0 | 実行（推移） |
| packaging | 26.4 | 0 | 推移（gunicorn・pytest） |
| tzdata | 2026.6 | 0 | 推移（Windows のみ） |
| pytest / pytest-django / pytest-cov | 9.1.1 / 4.14.0 / 7.1.0 | 0 / 0 / 0 | 試験 |
| coverage / pluggy / iniconfig / Pygments / colorama | 7.18.0 / 1.7.0 / 2.3.1 / 2.21.0 / 0.4.6 | 0 | 試験（推移。colorama は Windows のみ） |
| ruff | 0.17.1 | 0 | 静的解析 |
| pip（イメージ内） | 26.3.1 | 0 | ビルドツール（ベースイメージの 25.0.1 は 12 件、CVSS 3.1 基本値 7.0 以上を含むため更新） |

結果：CVSS 7.0 以上 0 件（全件 0 件）。ベースイメージ（python:3.12-slim）の OS パッケージは本照合の対象外（試験工程の脆弱性診断 NFR-SC-29 へ委譲）。

### 9.3 互換性確認と検査結果（cycle 1）

ローカル環境（Python 3.12.9）へ Django 5.2.20 / DRF 3.18.3 を導入して確認。

| # | コマンド | 終了コード | 結果 |
|---|---|---|---|
| 1 | `python app/manage.py check`（MC_ENVIRONMENT 未設定） | 1（意図どおり） | ImproperlyConfigured「MC_ENVIRONMENT is not set」（SEC-IMP-002） |
| 2 | `python app/manage.py check`（MC_ENVIRONMENT=test） | 0 | issues 0 |
| 3 | `python app/manage.py makemigrations --check --dry-run` | 0 | No changes detected |
| 4 | `ruff check app` | 0 | All checks passed |
| 5 | `python .github/skills/failure-triage/scripts/loop_control.py --run-check reports/loop-control/run-build.json` | 0 | PASS（build-IMPLEMENTATION.json：status PASS） |
| 6 | `python -m pytest .github -q` | 0 | 630 passed, 53 subtests passed |
| 7 | `python .github/skills/traceability-audit/scripts/trace_check.py --scope IMPLEMENTATION --no-write` | 1 | C05/C06/C12 指摘0件。残1件は C11（trace-map.json の再生成待ち。手編集しない） |
| 8 | production 設定の起動拒否（空白・不正値・秘密鍵なし・DEBUG=true・試験用状態有効） | 1（意図どおり） | いずれも ImproperlyConfigured。正しい production 設定は check 0 件 |
| 9 | `manage.py check --deploy`（production） | 0 | 警告2件（W004 HSTS 秒数、W020 ALLOWED_HOSTS 空＝fail-closed の既定。OQ-PJ-003 待ち） |
| 10 | `docker compose build` / `up -d`（.env.example から作成した一時 .env、LF） | 0 / 0 | イメージ作成・起動成功、http://localhost:8000 応答 200 |
| 11 | コンテナ内 `pip list` | 0 | Django 5.2.20、DRF 3.18.3、pip 26.3.1 ほか 9.2 と同一 |
| 12 | `docker run --rm <image> ls /app/seed` | 2 | イメージに seed なし（SEC-IMP-004）。compose のバインドマウント経由では参照可 |
| 13 | `docker compose exec app python manage.py load_initial_data seed/initial_data.json --reset` | 0 | 7種別の投入件数を表示 |
| 14 | 同 `--reset --verbosity 2` | 1 | E-060-01（QR-IMPL-001） |
| 15 | `docker compose exec app python manage.py migrate` / `ruff check .` | 0 / 0 | No migrations to apply / All checks passed |
| 16 | `docker compose exec app pytest` | 5 | テスト未作成（収集0件） |
| 17 | HTTP（gunicorn＋PostgreSQL 16）：商品一覧 200、ログイン→/api/auth/me 200、/api/cart 200、3000 桁の商品ID 404 | — | 正常。5000 桁の URL は gunicorn の要求行上限で 400（アプリ到達前） |

アドホック・スモーク（Django テストクライアント、一時 SQLite、試験用状態有効、終了後に DB・スクリプトを削除。テストファイルは作成していない）：60/60 PASS。主な確認項目：
- QR-IMPL-001：`--verbosity 2`・`--no-color`・`--bogus`・`--traceback`・`--settings=...` はいずれも終了コード1・失敗監査ログ1件・利用者件数不変、定義ファイルなしも1
- QR-IMPL-002：成功監査ログの発生日時＝全利用者の登録日時
- QR-IMPL-003：数量11 → error-box に「同じ規格は1注文につき10個までです（現在のカート内数量：1個）。」・明細行に入力値 11 保持・行の「数量：」表示なし。在庫不足も error-box。整数以外は明細行の入力エラー。いずれもカート不変
- QR-IMPL-004：設定値 10 固定。模擬決済 12 秒遅延 → 約10秒で 502（PAYMENT_SERVICE_ERROR）
- SEC-IMP-003：5000 桁の商品ID（API・画面）→ 404、page=5000 桁 → 400、30 桁の page → 200 空一覧（CMN-35 維持）、5000 桁文字列の sku_id → 400、JSON の 5000 桁整数リテラル → 400
- DRF 3.18 互換：Accept: application/json・*/* → 200、引用パラメータ多数の Accept → 406（REQUEST_ERROR 形式、GHSA-33wh-fxxf-88vv の修正による拒否。500 なし）
- 主要フロー：FR-002/003/004/010/011/012/021/022/024/030/031（否認409→承認200）/032/033/040〜044、管理者の /api/cart 403、ログアウト後のトークン 401、画面 GET（/、商品詳細、カート、注文履歴、注文手続き）200

検証後、`docker compose down -v` で Compose 環境とボリュームを破棄し、一時 .env・一時 DB・一時 venv を削除した。

### 9.4 修正ループ記録（共通3回ループ）

| 原因 | cycle 0 | 修正1回目（本 cycle） | 結果 |
|---|---|---|---|
| SEC-IMP-001 既知脆弱性のある依存版（台帳 UNRESOLVED-06568d5d083029b9） | Security Review FAIL（dependency-configuration） | 依存版更新＋イメージ内 pip 更新＋OSV 照合 | 解消見込み（Security Review の再実行は親が行う） |
| QR-IMPL-001〜004、SEC-IMP-002〜004（LOW・非Blocking） | 各 Review で指摘 | 9.1 のとおり修正 | 解消見込み（再レビューは親） |
| 修正中のスモーク期待値誤り（先頭0付き page を 400 と想定、レスポンスキー名、固定時刻前のトークン失効） | スモーク 46/58 | スクリプト側の期待値を要件どおりに修正（実装変更なし） | 60/60 |

## 10. 再Assurance 後の LOW 指摘修正（2026-12-14、Implementation工程内修正）

入力：reports/quality-review/quality-review-report.md（PASS、QR-IMPL-005 LOW）、reports/security-review/security-review-report.md（PASS、SEC-IMP-005 LOW。SEC-IMP-001 は RESOLVED）。他 Agent の起動・コミットはしていない。

### 10.1 指摘ごとの対応

| 指摘 | 対応 | 内容・根拠 | 変更ファイル |
|---|---|---|---|
| QR-IMPL-005 [LOW] 101 桁以上の整数が 400 になる | RESOLVED | `parse_int` は有効桁数 100 桁以下なら正確な値、101 桁以上なら int 変換をせず「十分大きい値」±10^100 に飽和させる（`int_from_digits`）。整数型の入力も ±10^100 に丸める。呼出し側は従来の規則のまま：ページ番号は総ページ数超で 0 件の一覧（CMN-35。スライスは page≦総ページ数のときだけで巨大値は DB へ渡らない）、数量は 10 超で数量上限の業務エラー 409（E-021-05／E-022-05）、負値は 0 以下の入力エラー 400（E-021-03／E-022-03）、識別子は 64bit 範囲外で対象なし 404（CMN-18。DB 照会しない）、在庫単位ID は 404（E-021-04）。JSON 本文の整数リテラルも同じ規則にするため、DRF の JSONParser を継承した `BoundedIntJSONParser`（`parse_int` フック）を既定パーサーにし、Python の 4300 桁制限による解析エラー（400）を起こさない。初期データ一括投入（FR-060）の定義ファイル読込も同じフックを使い、巨大な整数は値域違反（E-060-04）として報告（従来は 4300 桁超で未捕捉の ValueError になり得た）。IA-08 を改定（9.1） | app/core/text.py, app/api/parsers.py（新規）, app/config/settings.py, app/operations/loader.py |
| SEC-IMP-005 [LOW] 推移的依存・ベースイメージの版が未固定（VUL-10） | RESOLVED | (1) `app/requirements.txt` に推移的依存を含む全 20 パッケージを `==` で列挙（Windows 専用の tzdata・colorama は `sys_platform == "win32"` マーカー付き）。Dockerfile は `pip install --no-deps -r requirements.txt && pip check` とし、列挙外のパッケージが入らないこと・不足時はビルド失敗になることを保証。(2) ベースイメージを `python:3.12.16-slim-trixie@sha256:5b5fe805…c15016`、DB を `postgres:16.16-trixie@sha256:ce811508…dc37a` に固定（パッチ版タグ＋インデックスダイジェスト。照会時点で `python:3.12-slim`・`postgres:16` と同一ダイジェスト）。(3) 固定した版で OSV 照合を再実施（10.2）。README 1章に固定方針と更新手順（版とダイジェストを同時に更新し照合をやり直す）を記載 | app/requirements.txt, app/Dockerfile, compose.yaml, app/README.md |

固定した版（Linux コンテナ／Windows ローカルの解決結果と一致を確認）：

| 区分 | パッケージ==版 |
|---|---|
| 実行（直接） | Django==5.2.20、djangorestframework==3.18.3、psycopg[binary]==3.2.10、gunicorn==23.0.0、whitenoise==6.8.2 |
| 実行（推移） | asgiref==3.13.0、sqlparse==0.6.1、psycopg-binary==3.2.10、typing_extensions==4.16.0、packaging==26.4、tzdata==2026.6（win32 のみ） |
| 試験・静的解析（直接） | pytest==9.1.1、pytest-django==4.14.0、pytest-cov==7.1.0、ruff==0.17.1 |
| 試験（推移） | pluggy==1.7.0、iniconfig==2.3.1、Pygments==2.21.0、coverage==7.18.0、colorama==0.4.6（win32 のみ） |
| ビルドツール | pip==26.3.1（Dockerfile で固定。ベースイメージ同梱は 25.0.1） |
| ベースイメージ | python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016（Python 3.12.16、Debian 13.x） |
| DB イメージ | postgres:16.16-trixie@sha256:ce81150802644ddfac1db4da9e63be6f2a3818aa6ee98a7a28838aeea65dc37a（PostgreSQL 16.16） |

### 10.2 固定版の OSV 照合（NFR-SC-11、VUL-09）

- 照会日時：2026-12-14T02:38:48+09:00（PyPI）、同 02:39:26+09:00（Debian、参考）。照会先 https://api.osv.dev/v1/querybatch・/v1/vulns。送信はパッケージ名と版のみ
- PyPI（`app/requirements.txt` の全 20 件＋イメージ内 pip）：**21 件すべて既知脆弱性 0 件**（CVSS 7.0 以上 0 件）。コンテナ内 `pip list` は 19 件＋pip で requirements と一致（win32 専用 2 件を除く）、`pip check` 問題なし
- 参考：固定したベースイメージの OS パッケージ（Debian:13 エコシステム、ソースパッケージ単位。NFR-SC-29 の診断対象で本工程の合否対象外）

| イメージ | ソースパッケージ | 該当記録 | うち Debian で修正版あり | CVSS 3.x 基本値 7.0 以上で修正版あり | CVSS 7.0 以上で修正版なし |
|---|---|---|---|---|---|
| python:3.12.16-slim-trixie@5b5fe805… | 61 | 106 | 27 | 11（glibc 2.41-12+deb13u5→+deb13u6 が 2 件、openssl 3.5.9-1~deb13u1→3.5.10-1~deb13u1 が 9 件） | 18（gcc-14、glibc、ncurses、pam、perl、sqlite3、util-linux） |
| postgres:16.16-trixie@ce811508… | 96 | 160 | 27 | 11（同上） | 33 |

  修正版のある項目は、公式イメージ（固定前の `python:3.12-slim`・`postgres:16` も照会時点で同一ダイジェスト）がまだ Debian のセキュリティ更新（DSA-6693-1 glibc、DSA-6682-1 openssl、DSA-6657-1 libzstd、DSA-6661-1 shadow）を取り込んでいないことによる。版固定で新たに生じたものではないが、固定により自動では更新されない。対処（公式イメージ更新後にダイジェストを更新する、またはイメージ内で修正版パッケージを版指定で導入する）は再現性（VUL-10）との調整を要するため、本工程では実施せず親へ申し送る（10.5 open_issues）

### 10.3 検査結果

| # | コマンド | 終了コード | 結果 |
|---|---|---|---|
| 1 | `python app/manage.py check`（MC_ENVIRONMENT=test） | 0 | issues 0 |
| 2 | `python app/manage.py makemigrations --check --dry-run`（同） | 0 | No changes detected |
| 3 | `ruff check app` | 1 → 0 | 初回 UP031（parsers.py の % 書式）1件 → 修正1回目で All checks passed（10.4） |
| 4 | `python .github/skills/failure-triage/scripts/loop_control.py --run-check reports/loop-control/run-build.json` | 0 | PASS（build-IMPLEMENTATION.json：status PASS、exit_code 0） |
| 5 | `python -m pytest .github -q` | 0 | 630 passed, 53 subtests passed |
| 6 | `python .github/skills/traceability-audit/scripts/trace_check.py --scope IMPLEMENTATION --no-write` | 1 | C05/C06/C12 指摘0件。不合格5件はすべて C11（派生表5ファイルの再生成待ち。手編集しない） |
| 7 | `pip install --dry-run -r app/requirements.txt`（Windows、依存解決あり／`--no-deps`） | 0 / 0 | どちらも同じ 20 パッケージ・同じ版 |
| 8 | `docker compose -p mc-c0-pin build`（.env.example から作成した一時 .env） | 0 | 固定ダイジェストで取得、`pip check`「No broken requirements found.」 |
| 9 | `docker compose -p mc-c0-pin up -d` → http://localhost:8000/api/products | 0 | 200。コンテナ内 Python 3.12.16、PostgreSQL 16.16、`pip list` は 10.1 の版と一致 |
| 10 | `docker compose exec app python manage.py load_initial_data seed/initial_data.json --reset` / `ruff check .` | 0 / 0 | 投入完了 / All checks passed |
| 11 | HTTP（gunicorn＋PostgreSQL 16.16）：page=101 桁・2000 桁 → 200 空一覧、商品ID 2000 桁 → 404、JSON 数量 6000 桁リテラル → 409 QUANTITY_LIMIT_EXCEEDED、数量文字列 101 桁 → 409、sku_id 101 桁 → 404、在庫ありの数量1 → 200、FR-022 数量 101 桁 → 409 | — | すべて期待どおり（初回スクリプトが在庫0の在庫単位を選び INSUFFICIENT_STOCK 409 となったのは要件どおりの結果で、在庫ありの在庫単位で再確認） |
| 12 | `docker compose -p mc-c0-pin down -v --rmi local` | 0 | コンテナ・ボリューム・ネットワーク・ビルドイメージを削除。一時 .env 削除。取得したベースイメージ（固定ダイジェスト）はローカルキャッシュに残置 |

アドホック・スモーク（Django テストクライアント、%TEMP% の一時 SQLite、終了後にディレクトリごと削除。テストファイルは作成していない）：47/47 PASS、5xx 0 件。
- CMN-35：GET /api/products の page=100 桁・101 桁・5000 桁 → 200 空一覧、先頭0が150個＋1 → 200（1ページ目）、page=-101 桁・abc・0・1.5 → 400、/api/orders・/api/admin/skus・/api/admin/orders の page=101 桁・5000 桁 → 200 空一覧、画面 `/?page=`101 桁・5000 桁・`/orders?page=`101 桁 → 200
- FR-021：数量 文字列 100／101／5000 桁・JSON 数値リテラル 101／5000 桁 → 409 QUANTITY_LIMIT_EXCEEDED、-101 桁・0・abc・JSON -5000 桁 → 400、sku_id 101 桁文字列・JSON 5000 桁 → 404、エラー後もカートは空のまま、合算 11 → 409（回帰）。画面の「カートに入れる」で数量 101 桁 → 「10個まで」のメッセージ
- FR-022/023：数量 101 桁・JSON 5000 桁・11 → 409（明細は 2 のまま）、-101 桁 → 400、明細ID 5000 桁・101 桁 → 404。画面の数量変更 5000 桁 → 200（500 なし）
- 識別子：商品ID 101／5000 桁、注文ID 5000 桁、管理者の注文ID 101 桁 → 404
- 409 の context：300 桁の数量では `requested_quantity` が 10^100（IA-08 の代替値）
- FR-060：在庫数量に 5000 桁の JSON 整数、税抜価格に 101 桁の文字列 → 終了コード1、「0以上99,999以下の整数」「0以上9,999,999以下の整数」の値域違反として報告（クラッシュなし）

### 10.4 修正ループ記録（共通3回ループ）

| 原因 | cycle 0 | 修正1回目 | 結果 |
|---|---|---|---|
| ruff UP031（新規 parsers.py の % 書式） | ruff 1件 | f-string に変更 | 0件 |
| スモークの期待値誤り（一覧のキー名 results、在庫0の在庫単位を選択） | スモーク例外／HTTP 6/7 | スクリプト側を修正（実装変更なし） | 47/47、HTTP 全件期待どおり |
| QR-IMPL-005、SEC-IMP-005（LOW・非Blocking） | 再Assurance で指摘 | 10.1 のとおり修正 | 解消見込み（再レビューは親） |

### 10.5 Result Contract（10章の修正後）

```yaml
status: SUCCESS
workflow_profile: NO_DESIGN_ADDR
run_id: RUN-C0-MC-20261214-001
artifacts:
  - app/core/text.py
  - app/api/parsers.py
  - app/config/settings.py
  - app/operations/loader.py
  - app/requirements.txt
  - app/Dockerfile
  - app/README.md
  - compose.yaml
  - reports/implementation/implementation-result.md
  - reports/loop-control/checks/producer-IMPLEMENTATION.json
  - reports/loop-control/checks/build-IMPLEMENTATION.json   # regenerated by loop_control (PASS)
requirement_coverage:   # 8章の 26 FR はすべて IMPLEMENTED のまま。今回の変更に関係する要件
  - {requirement: FR-011, status: IMPLEMENTED, implementation: [app/core/pagination.py, app/core/text.py]}
  - {requirement: FR-021, status: IMPLEMENTED, implementation: [app/cart/services.py, app/core/text.py, app/api/parsers.py]}
  - {requirement: FR-022, status: IMPLEMENTED, implementation: [app/cart/services.py, app/core/text.py, app/api/parsers.py]}
  - {requirement: FR-032, status: IMPLEMENTED, implementation: [app/core/pagination.py, app/core/text.py]}
  - {requirement: FR-040, status: IMPLEMENTED, implementation: [app/core/pagination.py, app/core/text.py]}
  - {requirement: FR-041, status: IMPLEMENTED, implementation: [app/core/pagination.py, app/core/text.py]}
  - {requirement: FR-060, status: IMPLEMENTED, implementation: [app/operations/loader.py, app/core/text.py]}
  - {requirement: NFR-SC-04, status: IMPLEMENTED, implementation: [app/core/text.py, app/api/parsers.py]}
  - {requirement: VUL-10, status: IMPLEMENTED, implementation: [app/requirements.txt, app/Dockerfile, compose.yaml]}
db_testability:
  connection_externalized: PASS
  test_database_connectable: PASS
  production_database_dependency: PASS
  schema_reproducible: PASS
validation:
  requirement_coverage: PASS
  build: PASS
  existing_tests: PASS   # .github regression 630 passed; app tests not yet created
  out_of_scope: PASS
  dependency_vulnerabilities: PASS   # OSV 2026-12-14T02:38:48+09:00: 21 pinned PyPI packages, 0 known vulnerabilities
assumptions: [IA-01, IA-02, IA-03, IA-04, IA-05, IA-06, IA-07, IA-08]   # IA-08 revised
open_issues:
  - "C11 derived traceability tables (5 files) need regeneration by Traceability Auditor (not hand-edited)"
  - "Pinned base images contain Debian packages with fixed versions available (CVSS>=7 with fix: glibc 2 / openssl 9 per image; DSA-6693-1, DSA-6682-1). Same digest as the unpinned tags at query time; remediation (digest bump after upstream rebuild, or version-pinned OS package upgrade) needs a decision balancing VUL-10 reproducibility (NFR-SC-29 scope)"
  - "check --deploy W004/W020 pending OQ-PJ-003; ISSUE-REVIEW-001/QR-REQ-004 and SEC-REQ-001 unchanged"
delegation_required:
  - "Unit/Integration tests (set MC_ENVIRONMENT=test outside Docker); boundary cases of IA-08 (101+ digit page/quantity/ids, JSON integer literals)"
  - "Base image OS package vulnerability handling and NFR-SC-29 vulnerability scan (Security / release phase)"
summary: >
  QR-IMPL-005：101 桁以上の整数を ±10^100 に飽和させ、CMN-35（空一覧）・E-021-05/E-022-05（409）・CMN-18（404）を維持。
  JSON 本文と FR-060 定義ファイルの整数リテラルも同規則で 500/解析エラーなし。SEC-IMP-005：推移的依存を含む全 20 件を == 固定し
  --no-deps＋pip check でビルド、ベースイメージ・DB イメージをパッチ版タグ＋ダイジェストで固定。PyPI の OSV 照合 21 件 0 件。
  check/makemigrations/ruff/loop_control/pytest .github/docker compose build・up が成功、trace は C11 のみ（再生成待ち）。
```

## 11. Unit Test 差し戻し UT-DEF-001（= SEC-IMP-006）の修正（2026-12-14、修正 cycle 1）

入力：SDLC Orchestrator からの差し戻し（IMPLEMENTATION_ERROR、台帳 UNRESOLVED-8e139dc0e252e8aa）、reports/unit-test/unit-test-report.md。他 Agent の起動・コミット・テストコードの変更はしていない。

### 11.1 不具合と原因

- 現象：構文上正しいが深くネストした JSON 本文（例：POST /api/cart/items に `{"sku_id": [[[…5000段…]]], "quantity": 1}`）が 500 INTERNAL_ERROR になる。要件（NFR-SC-04 全外部入力の検証、ERR-01 入力エラーは 400 VALIDATION_ERROR、NFR-SC-10 内部情報非表示、FR-021）では 400 VALIDATION_ERROR。
- 原因：`app/api/parsers.py` の `BoundedIntJSONParser.parse` が `ValueError` だけを捕捉しており、JSON デコーダが入れ子の深さで送出する `RecursionError` が未捕捉のまま共通例外ハンドラのシステムエラー（500）経路へ流れていた。

### 11.2 修正内容

| 対象 | 変更 | 根拠要件 | 変更ファイル |
|---|---|---|---|
| Web API の JSON 本文（全 API 共通の既定パーサー） | `RecursionError` も捕捉して DRF `ParseError` に変換。既存の共通例外ハンドラ（`api/errors.py`）が 400 VALIDATION_ERROR（details: field=body「要求本文を JSON として解釈できません。」）を返す。入れ子の上限はデコーダ自身の再帰上限とし、例外メッセージ・スタックは応答へ出さない | NFR-SC-04, NFR-SC-10, ERR-01, FR-021（全 JSON 本文 API に同様に適用） | app/api/parsers.py（trace に NFR-SC-10 を追加） |
| FR-060 定義ファイルの JSON 読込 | 同種の問題を確認：深い入れ子の定義ファイルは `RecursionError` がコマンドの汎用例外処理に捕まり E-060-06（システム障害）扱いになっていた。`json.JSONDecodeError` と同じく E-060-03（記載形式の誤り：JSON として読み込めません）に変更 | FR-060（E-060-03）, NFR-SC-04 | app/operations/loader.py |

他の JSON 解析経路の確認結果：
- 画面フォーム（`app/web/`）はフォームエンコードの Django Form で、JSON を解析しない（`request.body`・`json.loads` の使用なし）。
- `DEFAULT_PARSER_CLASSES` は `BoundedIntJSONParser` のみ（`app/config/settings.py`）。API の JSON 解析経路はこの 1 か所。
- 模擬決済（`app/payments/gateway.py`）はプロセス内呼出しで外部 JSON を解析しない。`core/models.py` の JSONField は内部設定値で外部入力ではない。`core/logging.py` は出力（dumps）のみ。

### 11.3 検査結果

| # | コマンド | 終了コード | 結果 |
|---|---|---|---|
| 1 | `.venv/Scripts/python.exe -m pytest app/tests/unit/test_api_common.py app/tests/unit/test_loader.py -c app/pyproject.toml --rootdir=. --ds=tests.settings -p no:cacheprovider -q`（ローカル部分実行、reports へ出力なし） | 0 | 127 passed（失敗していた `TestInputHardening::test_deeply_nested_json_body_is_an_input_error` を含む） |
| 2 | 同条件で test_cart / test_core / test_failures / test_web_shop（ローカル部分実行） | 0 | 235 passed |
| 3 | アドホック確認（一時ディレクトリの 5000 段入れ子定義ファイルで `read_definition`。テストファイルは作成していない） | 0 | `LoadError(kind="format")`（E-060-03） |
| 4 | `python app/manage.py check`（MC_ENVIRONMENT=test、.venv） | 0 | issues 0 |
| 5 | `python app/manage.py makemigrations --check --dry-run`（同） | 0 | No changes detected |
| 6 | `python -m ruff check app` | 0 | All checks passed |
| 7 | `python .github/skills/failure-triage/scripts/loop_control.py --run-check reports/loop-control/run-build.json` | 0 | PASS |
| 8 | `python -m pytest .github -q -p no:cacheprovider` | 0 | 630 passed, 53 subtests passed |
| 9 | `python .github/skills/traceability-audit/scripts/trace_check.py --scope IMPLEMENTATION --no-write` | 1 | C05/C06/C12 指摘0件。不合格5件はすべて C11（派生表5ファイルの再生成待ち。手編集しない） |

正式な全件実行・網羅率計測（記録器経由）は Unit Test 担当が行う（本工程では実施していない）。

### 11.4 修正ループ記録（共通3回ループ）

| 原因 | cycle 0 | 修正1回目 | 結果 |
|---|---|---|---|
| UT-DEF-001 / SEC-IMP-006：JSON 解析中の RecursionError 未捕捉（API 本文、FR-060 定義ファイル） | Unit Test unit-exec-1〜3 で 1 件 FAIL | 11.2 のとおり修正 | 対象テスト PASS（ローカル部分実行）。正式再実行は Unit Test 担当 |

### 11.5 Result Contract（11章の修正後）

```yaml
status: SUCCESS
workflow_profile: NO_DESIGN_ADDR
run_id: RUN-C0-MC-20261214-001
artifacts:
  - app/api/parsers.py
  - app/operations/loader.py
  - reports/implementation/implementation-result.md
  - reports/loop-control/checks/producer-IMPLEMENTATION.json
  - reports/loop-control/checks/build-IMPLEMENTATION.json   # regenerated by loop_control (PASS)
requirement_coverage:   # 26 FR はすべて IMPLEMENTED のまま。今回の変更に関係する要件
  - {requirement: NFR-SC-04, status: IMPLEMENTED, implementation: [app/api/parsers.py, app/operations/loader.py]}
  - {requirement: NFR-SC-10, status: IMPLEMENTED, implementation: [app/api/parsers.py, app/api/errors.py]}
  - {requirement: FR-021, status: IMPLEMENTED, implementation: [app/cart/services.py, app/api/parsers.py]}
  - {requirement: FR-060, status: IMPLEMENTED, implementation: [app/operations/loader.py]}
db_testability:
  connection_externalized: PASS
  test_database_connectable: PASS
  production_database_dependency: PASS
  schema_reproducible: PASS
validation:
  requirement_coverage: PASS
  build: PASS
  existing_tests: PASS   # .github 630 passed; app unit tests partial local run 362 passed (formal full run by Unit Test)
  out_of_scope: PASS
assumptions: [IA-01, IA-02, IA-03, IA-04, IA-05, IA-06, IA-07, IA-08]
open_issues:
  - "C11 derived traceability tables (5 files) need regeneration by Traceability Auditor (not hand-edited)"
  - "Formal full unit run / coverage via recorder pending (Unit Test)"
  - "10.5 open issues (base image OS packages, check --deploy W004/W020, ISSUE-REVIEW-001/QR-REQ-004, SEC-REQ-001) unchanged"
delegation_required:
  - "Unit Test: formal re-run of the full suite via experiment_recorder (UT-DEF-001 regression)"
summary: >
  UT-DEF-001/SEC-IMP-006：JSON 本文の解析で RecursionError を ParseError に変換し 400 VALIDATION_ERROR（500 なし）。
  FR-060 定義ファイルの深い入れ子も E-060-06 ではなく E-060-03 とした。画面フォーム等に他の JSON 解析経路はない。
  対象テストを含む部分実行・check・makemigrations・ruff・loop_control・pytest .github が成功、trace は C11 のみ（再生成待ち）。
```

## 12. 結合試験差し戻し IT-DEF-R3-001〜006 と SR-02 助言への対応（2026-12-14、修正 cycle 1）

入力：SDLC Orchestrator からの差し戻し（IMPLEMENTATION_ERROR、run_id RUN-C0-MC-20261214-001、台帳 cycle=0 記録済み）、
reports/integration-test/error-report.md・nfr-c10-classification.md・integration-test-report.md、reports/traceability/semantic-review.md（SR-02）。
他 Agent の起動・コミット・テストコード（app/tests/）の変更はしていない。設計書・判断文書・タスク表は作成していない。

### 12.1 要件本文での根拠確認

| 指摘 | 確認した要件本文 | 判断 |
|---|---|---|
| IT-DEF-R3-001 | NFR-PF-16（「プログラムを変更せずに処理能力を増強」「構成追加のみ」、検証方法＝構成・設定レビュー：増強の手順がプログラムの変更を伴わない）、NCN-01、NOQ-01 | 採用。ワーカー数がイメージ定義（Dockerfile CMD）に固定され、手順書もなかった |
| IT-DEF-R3-002 | NFR-OM-15（検証方法：ENV-01 で更新（データ構造の変更の適用を含む）と起動、所要時間計測、切戻し手順を1回）、NFR-OM-19（ENV-01 の手順は開発・検証環境向け手順書として整備、本番の手順は本番基盤選定後）、NFR-AV-03、NFR-SC-25 | 採用。NFR-OM-19 が先送りするのは本番運用手順書のみで、NFR-OM-15 の検証環境は ENV-01。ENV-01 向け手順として整備 |
| IT-DEF-R3-003 | NFR-SC-26（内部サービスに外部から到達できない）、VUL-08、DIF-07（ENV-01：開発者の PC 内からのみ接続）、NFR-SC-02 | 採用。db を 0.0.0.0:5432 に公開していた。app も 0.0.0.0:8000 だったため DIF-07 に合わせてループバックに限定 |
| IT-DEF-R3-004 | NFR-EN-11（PEP 8、静的解析による規約違反0件、全ソースコード）。PEP 8「Maximum Line Length」：79 文字、チーム合意で 99 文字まで可、ただしコメント・docstring は 72 文字 | 採用。E501 無効化（120 文字設定）は PEP 8 の上限を超える緩和だった |
| IT-DEF-R3-005 | 6.3 LOG-01（出力契機：処理の開始・終了時、業務・入力・認証・権限・対象なしエラーの応答時。内容：日時・重要度・要求の識別子・利用者（ログイン時）・処理名と結果（業務エラー時はエラーの種類））、NFR-OM-11、NFR-OM-01、NFR-SC-06 | 採用。開始時の出力がなく、参照系は終了時の出力もなかった |
| IT-DEF-R3-006 | NFR-SC-21、NFR-LG-07、8.2 VUL-08（A05）、NFR-SC-29、NFR-EN-05（外部 CDN に依存しない） | 採用。全応答に Content-Security-Policy がなかった |

不採用とした指摘はない。

### 12.2 指摘ごとの対応

| ID | 対応 | 変更ファイル | 結果 |
|---|---|---|---|
| IT-DEF-R3-001 | Dockerfile CMD から `--workers 3` を削除し、gunicorn 標準の環境変数 `WEB_CONCURRENCY`（既定 3、`ENV`）と `GUNICORN_CMD_ARGS` で設定。compose.yaml は `.env` の値を渡す（`${WEB_CONCURRENCY:-3}`）。README 8章「処理能力の増強」に設定だけの手順（ワーカー数の目安、DB 接続数の確認、`docker compose up -d` による再作成、反映確認、戻し方、複数台構成は本番基盤選定後）を記載。利用者の状態（DB セッション・API トークン・カート）は DB 保存のため増強で失われない | app/Dockerfile、compose.yaml、.env.example、app/README.md | RESOLVED（ENV-01 で WEB_CONCURRENCY=3→5 を設定のみで反映：`Booting worker` 3→5、増強前の API ログイン状態・カート内容が残存） |
| IT-DEF-R3-002 | README 9章「プログラムの更新と切戻し（ENV-01）」を追加：開始時刻記録→更新前の版の記録→app 停止→更新直前データを `pg_dump` でコンテナ内に取得しリポジトリ外へ `docker compose cp`→`git checkout`＋`docker compose build app`→`docker compose up -d`（起動時 migrate がデータ構造の変更を適用）→`migrate --check`・商品一覧画面で確認→所要時間記録。切戻し：app 停止→DB を `dropdb --force`／`createdb -T template0 -E UTF8` で作り直し保存データを `psql -v ON_ERROR_STOP=1` で読込→更新前の版へ戻してビルド・起動→確認。本番運用手順書は本番基盤選定後（NFR-OM-19）、本番バックアップを ENV-01 へ戻さない（NFR-SC-25）と明記 | app/README.md | RESOLVED（ENV-01 で手順を1回リハーサル：更新 7.5 秒、切戻し 7.2 秒。更新後に作った注文1件・追加テーブルが切戻しで消え、注文0件・カート明細1件・UTF8 の更新直前の状態に戻ることを確認。保存ファイルは削除済み） |
| IT-DEF-R3-003 | db の `ports` を削除（アプリケーションは Compose 内部ネットワークで接続）。app は `127.0.0.1:8000:8000` に限定。README に DB 直接操作は `docker compose exec db psql` と記載 | compose.yaml、app/README.md | RESOLVED（`docker compose config`：db の公開ポートなし、app は 127.0.0.1 のみ。ホストの 127.0.0.1:5432・LAN アドレスの 5432/8000 は接続不可、127.0.0.1:8000 のみ接続可） |
| IT-DEF-R3-004 | ruff 設定を PEP 8 に合わせた：`line-length = 99`（PEP 8 がチーム合意で認める上限）、`lint.pycodestyle.max-doc-length = 72`（W505）、`ignore = ["E501"]` を削除、`preview = true`（E1/E2/E3 の pycodestyle 規則を有効化）、migrations の E/W/I/UP 除外も削除。Production Code（migrations を含む 54 ファイル）を整形：文の折返し（ruff format の行範囲指定）、長い文字列の暗黙連結・一時変数化、コメント・docstring の 72 文字折返し、ファイル先頭の trace 注釈を複数行に分割、区切りコメントの短縮。挙動は変えていない（整形前後の AST を docstring を除き比較し、差異は一時変数化した 5 ファイルのみ） | app/pyproject.toml、Production Code 54 ファイル | RESOLVED（Production Code：IT-086 と同じ条件（`--isolated --preview --select E,W --line-length 99 max-doc-length=72`、tests・migrations 除外）で 0 件、migrations を含めても 0 件、プロジェクト設定の `ruff check app` 0 件）。テストコードは 12.3 の委任事項 |
| IT-DEF-R3-005 | `RequestContextMiddleware.process_view` で処理の開始時に LOG-01 `process_start`（処理名＝URL 名、method、利用者）を、応答後に `process_end`（result success/failure、失敗時 error_kind・error_code、status）を、更新系・参照系・試験用 API・画面の全処理で出力。エラー応答時は既存 `request_rejected` に加え、エラーを要求ごとの contextvar に記録（`note_outcome`）して終了時の結果に反映。Web API は開始時点の利用者を記録するため、Bearer トークンの解決を要求単位で1回にまとめ（`api.authentication.request_token`）、認証と共有（DB 障害時は開始ログだけ利用者なしで、既存の共通エラー処理・LOG-02 は変えない）。パス引数・検索条件・値は出力しない（NFR-SC-06） | app/core/middleware.py、app/core/logging.py、app/api/authentication.py、app/api/errors.py、app/web/views/base.py | RESOLVED（アドホック確認：参照系 200・ログイン・401・403・404・画面の 302 で開始・終了が request_id 付きで出力、エラー種別が一致。メールアドレス・パスワード・トークン・氏名の出力 0 件。ENV-01 のコンテナ出力でも確認） |
| IT-DEF-R3-006 | `core.middleware.SecurityHeadersMiddleware` で全応答（画面・API・静的ファイル・エラー画面）に CSP を付与。方針 `settings.MC_CONTENT_SECURITY_POLICY`：`default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'`。画面はインラインのスクリプト・スタイル・イベント属性を持たず（確認済み）、自サイトの app.js・style.css だけを読むため `unsafe-inline` 不要。外部 CDN を読み込めない方針で NFR-EN-05 とも整合 | app/core/middleware.py、app/config/settings.py | RESOLVED（ENV-01 を Microsoft Edge（headless）で確認：CSP 違反 0 件、style.css 適用（40 ルール）、ログインフォーム送信、カート投入、app.js の削除確認ダイアログ（承諾しないと削除されない）、注文手続き画面表示。コンソールエラーは既存の /favicon.ico 404 のみ） |

### 12.3 実装で選択した方式と根拠

| 対象 | 選択 | 根拠要件 |
|---|---|---|
| 行長の上限 | 99 文字（コード）・72 文字（コメント・docstring）。PEP 8 がチーム合意で認める範囲の上限で、IT-086 の検査条件と同じ。pyproject.toml にプロジェクトの合意値として記載 | NFR-EN-11、PEP 8 |
| テストコードの扱い | テストコード（app/tests/、1,705 件の行長違反と行長起因の I001 4 件）は本工程で変更できないため、`per-file-ignores "tests/**" = ["E501", "W505", "I001"]` を理由付きで設定し、委任事項として親へ返す（他の規則はテストにも適用）。テスト担当の整形後に削除する | NFR-EN-11、受領 Lint 契約（`ruff check .` 指摘0件） |
| 処理能力の設定方式 | gunicorn 標準の `WEB_CONCURRENCY`・`GUNICORN_CMD_ARGS`（独自の起動スクリプトを足さない） | NFR-PF-16、NFR-OM-17 |
| 切戻しのデータ復元 | DB を作り直して pg_dump の SQL を読み込む方式（更新で追加された表も残らない） | NFR-OM-15、NFR-SC-25 |
| CSP の付与方法 | Django 5.2 に CSP 機能がないため最小のミドルウェアで固定方針を付与（外部ライブラリ追加なし） | NFR-SC-21、VUL-08、NFR-EN-05、NFR-EN-12 |
| LOG-01 の処理名 | URL 名（例 `api:cart-items`、`web:cart`）。パス引数を含まない | LOG-01、NFR-SC-06 |

### 12.4 SR-02 助言：追加した注釈（実装箇所が実在するものだけ）

| 要件 | 追加先（ファイル先頭＋該当定義） |
|---|---|
| NFR-SC-12 | accounts/services.py `verify_credentials`、web/views/account.py `login`、templates/web/login.html |
| NFR-SC-15 | accounts/services.py `register_member`（利用者区分は常に購入者）、operations/loader.py `InitialDataLoader`（管理者の作成は初期データ一括投入のみ）、load_initial_data.py `Command` |
| NFR-SC-18 | accounts/services.py `api_login`（既存のログイン状態を無効にしない）・`api_logout`（当該ログイン状態のみ無効）、web/views/account.py `login`・`logout` |
| NFR-SC-22 | accounts/services.py `record_audit`・`verify_credentials`・`api_login`・`record_screen_login`・`api_logout`・`record_screen_logout`、load_initial_data.py `Command`、orders/services.py `_record_history`（LOG-07） |
| NFR-SC-24 | orders/services.py `order_detail`（購入者のメールアドレス・決済記録は管理者のみ）・`_own_order`（他の購入者の注文は対象なし）、payments/gateway.py `PaymentRequest`（送信項目に個人情報なし） |
| NFR-US-04 | core/errors.py `FieldErrors`（全項目をまとめて報告）、web/views/base.py `field_errors`、web/views/account.py `signup`・`login`、web/views/cart.py `checkout`、templates/web/signup.html・checkout.html・login.html |
| NFR-EN-05 | payments/mock.py `MockPaymentGateway`（プロセス内の模擬、外部接続なし）、core/middleware.py `SecurityHeadersMiddleware`、config/settings.py、templates/web/base.html（自サイトの静的ファイルのみ参照） |
| NFR-PF-07 | orders/services.py `place_order`（行ロック＋在庫再判定）、catalog/models.py `Sku`（在庫数量 0 以上の DB 制約） |

あわせて今回の実装に NFR-OM-11（core/logging.py、core/middleware.py、api/authentication.py、api/errors.py、web/views/base.py）、NFR-SC-21（core/middleware.py、config/settings.py）を注釈した。
web/views/base.py `field_errors` の注釈は、実際に呼び出す画面（SCR-003・004・006・101）に合わせて部分集合を見直した（各画面の view 側の注釈は変更なし）。

注釈しなかった要件：
- NFR-SC-14：要件内容が「該当なし」（ロック・試行回数制限を設けない）で、対応する実装がないため注釈しない（ログイン失敗の監査記録は NFR-SC-22 として注釈済み）。
- NFR-OM-05：実装は Dockerfile CMD（migrate＋gunicorn）と compose.yaml（depends_on/healthcheck）にあり、Python・テンプレートには実装がない。Dockerfile・compose.yaml の先頭に `# trace: NFR-OM-05, …` を記載したが、trace_check の走査対象（app/**/*.py・*.js・templates）外のため機械的な到達にはならない。

### 12.5 検査結果（MC_ENVIRONMENT=test）

| # | コマンド | 終了コード | 結果 |
|---|---|---|---|
| 1 | `.venv/Scripts/python.exe app/manage.py check` | 0 | issues 0 |
| 2 | `.venv/Scripts/python.exe app/manage.py makemigrations --check --dry-run` | 0 | No changes detected |
| 3 | `.venv/Scripts/python.exe -m ruff check app`（修正後の設定） | 0 | All checks passed（0 件） |
| 4 | IT-086 と同条件の ruff（`--isolated --preview --select E,W --line-length 99`、max-doc-length=72、tests・migrations 除外） | 0 | 0 件（修正前 540 件）。migrations を含めても 0 件 |
| 5 | `python .github/skills/failure-triage/scripts/loop_control.py --run-check reports/loop-control/run-build.json` | 0 | PASS（checks/build-IMPLEMENTATION.json 再生成） |
| 6 | `python -m pytest .github -q -p no:cacheprovider` | 0 | 630 passed, 53 subtests passed |
| 7 | `python .github/skills/traceability-audit/scripts/trace_check.py --scope IMPLEMENTATION --no-write` | 1 | C05/C06/C12 指摘 0 件。不合格 5 件はすべて C11（派生表 5 ファイルの再生成待ち。手編集しない）。reports/traceability/validation-result.json は本実行で上書きされた |
| 8 | 単体テスト（変更なし）：`cd app; ../.venv/Scripts/python.exe -m pytest tests/unit --ds=tests.settings -p no:cacheprovider -q`（ローカル確認、reports へ出力なし） | 0 | 800 passed（修正前のベースラインも 800 passed。PEP 8 整形後も回帰なし） |
| 9 | アドホック確認（一時ディレクトリのスクリプト、リポジトリに残さない）：LOG-01・CSP（Django テストクライアント、インメモリ DB） | 0 | 12.2 のとおり |
| 10 | docker compose（プロジェクト名 mc-impl-c1、秘密値はプロセス環境変数で付与し .env は作成せず）：build・up・初期データ投入・画面確認・ポート確認・ワーカー増強・更新／切戻しリハーサル | 0 | 12.2 のとおり。`down -v --rmi local` で後片付け済み（コンテナ・ボリューム・イメージ・ネットワーク削除） |

`.venv` には PyYAML がないため、#6・#7 は従来どおりシステムの Python 3.12.9 で実行した。

### 12.6 修正ループ記録（共通3回ループ）

| 原因 | cycle 0 | 修正1回目 | 結果 |
|---|---|---|---|
| IT-DEF-R3-001 ワーカー数の固定・増強手順なし | 結合試験 R3〜R6 で FAIL | 12.2 | 解消（構成確認・ENV-01 で反映確認）。正式再判定は結合試験担当 |
| IT-DEF-R3-002 更新・切戻し手順なし | 同上 | 12.2 | 解消（ENV-01 でリハーサル 1 回）。正式な運用テストは結合試験担当 |
| IT-DEF-R3-003 DB の外部公開 | 同上 | 12.2 | 解消 |
| IT-DEF-R3-004 PEP 8 行長・E501 無効化 | 同上 | 12.2 | Production Code 解消。テストコードは委任 |
| IT-DEF-R3-005 LOG-01 開始・参照系終了の欠落 | 同上 | 12.2 | 解消 |
| IT-DEF-R3-006 CSP なし | 同上 | 12.2 | 解消（ZAP 再診断は結合試験担当） |

### 12.7 Result Contract（12章の修正後）

```yaml
status: SUCCESS
workflow_profile: NO_DESIGN_ADDR
run_id: RUN-C0-MC-20261214-001
artifacts:
  - app/pyproject.toml
  - app/Dockerfile
  - app/README.md
  - compose.yaml
  - .env.example
  - app/core/middleware.py
  - app/core/logging.py
  - app/api/authentication.py
  - app/api/errors.py
  - app/web/views/base.py
  - app/config/settings.py
  - "Production Code 54 files reformatted for PEP 8 (incl. migrations; behaviour unchanged)"
  - "templates: web/base.html, web/login.html, web/signup.html, web/checkout.html (trace only)"
  - reports/implementation/implementation-result.md
  - reports/loop-control/checks/producer-IMPLEMENTATION.json
  - reports/loop-control/checks/build-IMPLEMENTATION.json   # regenerated by loop_control (PASS)
requirement_coverage:   # 26 FR は IMPLEMENTED のまま。今回の変更に関係する要件
  - {requirement: NFR-PF-16, status: IMPLEMENTED, implementation: [app/Dockerfile, compose.yaml, .env.example, app/README.md]}
  - {requirement: NFR-OM-15, status: IMPLEMENTED, implementation: [app/README.md]}
  - {requirement: NFR-OM-19, status: IMPLEMENTED, implementation: [app/README.md]}
  - {requirement: NFR-SC-26, status: IMPLEMENTED, implementation: [compose.yaml]}
  - {requirement: NFR-EN-11, status: IMPLEMENTED, implementation: [app/pyproject.toml, "Production Code"]}
  - {requirement: NFR-OM-11, status: IMPLEMENTED, implementation: [app/core/middleware.py, app/core/logging.py, app/api/authentication.py, app/api/errors.py, app/web/views/base.py]}
  - {requirement: NFR-SC-21, status: IMPLEMENTED, implementation: [app/core/middleware.py, app/config/settings.py]}
db_testability:
  connection_externalized: PASS
  test_database_connectable: PASS
  production_database_dependency: PASS
  schema_reproducible: PASS
validation:
  requirement_coverage: PASS
  build: PASS
  existing_tests: PASS   # .github 630 passed; app unit tests 800 passed (local, unchanged tests)
  out_of_scope: PASS
assumptions:
  - "IA-09: PEP 8 line limit = 99 (team-agreement maximum allowed by PEP 8) / comments and docstrings 72; recorded in app/pyproject.toml. If the team does not agree to 99, the 79 limit requires a further reformat"
open_issues:
  - "C11 derived traceability tables (5 files) need regeneration by Traceability Auditor (not hand-edited)"
  - "NFR-OM-05 implementation lives in Dockerfile/compose.yaml, outside the trace_check scan scope"
  - "10.5 open issues (base image OS packages, check --deploy W004/W020, ISSUE-REVIEW-001/QR-REQ-004, SEC-REQ-001) unchanged"
delegation_required:
  - "Unit/Integration Test: wrap test code (app/tests) to PEP 8 line limits (1,705 E501/W505 + 4 import-wrapping I001), then remove per-file-ignores tests/** in app/pyproject.toml"
  - "Integration Test: formal re-run of IT-079/080/083/086/097/120 (incl. ZAP re-scan and the NFR-OM-15 operational test on ENV-01)"
summary: >
  IT-DEF-R3-001〜006 をすべて修正。ワーカー数を設定化し増強手順を記載、ENV-01 の更新・切戻し手順を整備しリハーサル、
  DB のホスト公開を廃止（app はループバックのみ）、PEP 8（99/72）で Production Code の違反 0 件、LOG-01 を全処理の開始・終了で出力、
  全応答に CSP を付与。SR-02 は実装が実在する 8 要件に注釈（NFR-SC-14 は実装なしのため注釈せず、NFR-OM-05 は走査対象外の Dockerfile・compose.yaml に記載）。
  テストコードの行長整形はテスト担当へ委任。check・makemigrations・ruff・loop_control・pytest .github・単体 800 件が成功、trace は C11 のみ。
```

## 13. 結合試験差し戻し IT-DEF-R9-001・002（IT-155、NFR-US-05）への対応（2026-12-15、修正 cycle 1）

入力：SDLC Orchestrator からの差し戻し（IMPLEMENTATION_ERROR、run_id RUN-C0-MC-20261214-001、台帳 cycle=0 記録済み、今回が修正1回目）、
reports/integration-test/analysis/it-155-checklist-round-9.md・error-report.md（IT-ERR-R9-IT-155）。
修正範囲は指摘2件だけ。他 Agent の起動・コミット・テストコード（app/tests/）の変更はしていない。設計書・判断文書・タスク表は作成していない。

### 13.1 要件本文での根拠確認

| 指摘 | 確認した要件本文 | 判断 |
|---|---|---|
| IT-DEF-R9-001（2.2.1 タイミング調整可能） | NFR-US-05（全画面を JIS X 8341-3:2016 適合レベル A）、NFR-LG-08、NFR-SC-09（無操作30分で無効化、無効後の操作はログイン画面へ）、CMN-10（最後に画面からの要求を受け付けた時刻から30分。切断後は SCR-004 へ遷移しメッセージ、入力内容は保持しない、再ログイン後は元の画面）、CMN-14、LOG-01、NFR-SC-21、NFR-EN-05 | 採用。30分の制限時間は変えず、終了前の警告と利用者の操作による延長を設ければ NFR-SC-09・CMN-10 と両立する（延長操作自体が「画面からの要求」であり CMN-10 の起点の定義どおり） |
| IT-DEF-R9-002（1.3.1 情報及び関係性） | SCR-001-V01（全商品分類の分類名を親子関係（最大3階層）が識別できるように表示）、FR-010（深さ優先・兄弟は表示順→名前→登録順）、NFR-US-05 | 採用。親子関係を CSS の字下げだけで示していた |

### 13.2 指摘ごとの対応

| ID | 対応 | 変更ファイル | 結果 |
|---|---|---|---|
| IT-DEF-R9-001 | ログイン中の全画面（base.html を継承する SCR-001〜010・101〜103・901 のうちログイン状態のもの。来訪者には出さない）に、非表示の警告欄（`section#mc-session-warning`、見出し体裁でない太字の題名・`role="alert"` の本文・「ログインを延長する」ボタンの POST フォーム）と結果欄（`role="status"`）を追加。app.js が画面表示時刻から制限時間（`MC_SESSION_INACTIVITY_SECONDS`＝30分）の2分前（`MC_SESSION_WARNING_SECONDS`＝120秒、20秒以上の猶予）に警告を表示し、警告欄へフォーカスを移す（入力中の文字がボタンを誤作動させないよう、ボタンではなく欄。Tab 1回でボタン）。ボタン押下時だけ `/session/extend`（`web:session-extend`）へ CSRF トークン付き POST を fetch で送り、204 なら警告を閉じて「ログインを延長しました。」を表示し、元のフォーカスへ戻す。自動送信はしない。期限を過ぎた場合は「ログインが切れました」に文言を替えボタンを隠す。サーバー側は `extend_session`（認証のみ、権限は区分を問わない：CMN-14 ①認証）が 204 を返すだけで、30分の起点更新は既存の SessionInactivityMiddleware（画面からの要求の受付）が行う。既に切れたログイン状態は復活させない：fetch には 401（LOG-01 に authentication）を返し、スクリプトがフォームを通常送信して既存の共通処理（`screen`→`login_redirect`）で SCR-004 へ遷移・メッセージ表示・`return_to`（GET 表示中の画面のパス）へ再ログイン後に戻す | app/web/templates/web/base.html、app/web/static/web/app.js、app/web/static/web/style.css、app/web/views/account.py、app/web/urls.py、app/web/context_processors.py、app/config/settings.py | RESOLVED（13.4） |
| IT-DEF-R9-002 | 深さ優先の分類一覧（FR-010 の `category_tree`、変更なし）を画面用に木へ組み替える `_category_nodes`（順序はそのまま）を追加し、`web/_category_tree.html` の再帰 include で子分類を親の `li` 内の入れ子 `ul` として出力。字下げは入れ子 `ul` の `padding-left`（1.2em）で表示し、`li` 自体の字下げ（`.depth-2/.depth-3`）は削除。「すべての商品」と最上位分類は同じ階層、表示文言・リンク・（選択中）・並び順は従来どおり | app/web/views/catalog.py、app/web/templates/web/products.html、app/web/templates/web/_category_tree.html（新規）、app/web/static/web/style.css | RESOLVED（13.4） |

### 13.3 実装で選択した方式と根拠

| 対象 | 選択 | 根拠要件 |
|---|---|---|
| 延長の手段 | 新規の画面 POST エンドポイント `/session/extend`（`/api/` 外＝画面のログイン状態が対象）。既存の CSRF（フォームの `csrfmiddlewaretoken`、CSRF Cookie は HttpOnly のまま）、`@require_POST`・`@screen`・`require_login` を使用。LOG-01 の開始・終了は既存ミドルウェアが `web:session-extend` として出力 | NFR-SC-09、CMN-10、CMN-14、LOG-01、NFR-SC-21 |
| 自動延長の禁止 | スクリプトはボタンの submit イベントでだけ送信。タイマーは警告表示の判定だけ | NFR-SC-09（無操作30分の維持）、親の制約 |
| 警告の時期 | 2分前（WCAG 2.2.1 の20秒以上を十分に満たし、IT-155 の 29分40秒時点の観測でも表示済み） | NFR-US-05 |
| CSP | インラインのスクリプト・スタイル・イベント属性を追加しない。自サイトの app.js への追記と `connect-src 'self'` の範囲の fetch だけ | NFR-SC-21、NFR-EN-05 |
| 階層の表現 | 入れ子のリスト（`aria-level` ではなく要素の構造）。サービス層（FR-010・API）の出力は変更しない | SCR-001-V01、NFR-US-05 |

### 13.4 検査結果（MC_ENVIRONMENT=test）

| # | コマンド | 終了コード | 結果 |
|---|---|---|---|
| 1 | `.venv/Scripts/python.exe app/manage.py check` | 0 | issues 0 |
| 2 | `.venv/Scripts/python.exe app/manage.py makemigrations --check --dry-run` | 0 | No changes detected |
| 3 | `.venv/Scripts/python.exe -m ruff check app` | 0 | All checks passed（0 件。初回 W505 1件を docstring の短縮で修正） |
| 4 | `python .github/skills/failure-triage/scripts/loop_control.py --run-check reports/loop-control/run-build.json` | 0 | PASS（checks/build-IMPLEMENTATION.json 再生成） |
| 5 | 単体テスト（変更なし）：`cd app; ../.venv/Scripts/python.exe -m pytest tests/unit --ds=tests.settings -p no:cacheprovider -q`（ローカル確認、reports へ出力なし） | 0 | 822 passed |
| 6 | アドホック確認（一時ディレクトリの pytest、インメモリ DB、リポジトリに残さない） | 0 | 4 件成功：29分経過後の延長 204・起点更新、CSRF なし 403、GET 405、LOG-01 の process_start/end（web:session-extend）。31分経過後の延長は 401（LOG-01 error_kind authentication）でログイン状態は復活せず、通常送信は `/login?next=%2Forders` へ 302、ログイン画面のメッセージ1件。管理者も延長可、来訪者には警告欄なし。SCR-001 の分類が入れ子のリストで順序どおり |
| 7 | Microsoft Edge 159（headless、Playwright の時計操作、一時 SQLite＋runserver、確認後に停止・削除） | 0 | 27分50秒：警告なし／28分10秒・29分40秒：警告表示、フォーカスが警告欄へ／クリックで 204・警告が閉じ「ログインを延長しました。」・元の入力欄へフォーカス復帰・画面遷移なし／延長後 28分10秒で再警告（期限は延長時刻から30分）／クライアント期限経過で「ログインが切れました」・ボタン非表示／サーバー側でログイン状態がない場合はクリックで SCR-004（`?next=%2Forders`、所定のメッセージ）／管理者 SCR-101 で Tab→Enter（キーボード）で延長 204／SCR-001 は入れ子 ul（各リスト内の字下げ 1 種類、表示位置 24・43・62px）。CSP 違反 0 件。コンソールエラーは既存の /favicon.ico 404 と、ログイン状態がない場合の延長要求の 401（想定どおり）のみ |

trace 注釈：新規・変更した定義（`extend_session`、`_category_nodes`、app.js の警告部、`_category_tree.html`、base.html、settings.py、context_processors.py、urls.py、products.html、catalog.py）に NFR-US-05（延長は NFR-SC-09 も）を記入した。trace_check は reports を書き換えるため本工程では実行していない（親が独立実行）。

### 13.5 修正ループ記録（共通3回ループ）

| 原因 | cycle 0 | 修正1回目 | 結果 |
|---|---|---|---|
| IT-DEF-R9-001 無操作30分の制限時間に警告・延長なし | 結合試験 R9 IT-155 で FAIL | 13.2 | 解消（ローカル・Edge で確認）。正式再判定は結合試験担当 |
| IT-DEF-R9-002 分類の親子関係が字下げのみ | 同上 | 13.2 | 解消（同上） |

### 13.6 Result Contract（13章の修正後）

```yaml
status: SUCCESS
workflow_profile: NO_DESIGN_ADDR
run_id: RUN-C0-MC-20261214-001
artifacts:
  - app/web/templates/web/base.html
  - app/web/templates/web/products.html
  - app/web/templates/web/_category_tree.html   # new
  - app/web/static/web/app.js
  - app/web/static/web/style.css
  - app/web/views/account.py
  - app/web/views/catalog.py
  - app/web/urls.py
  - app/web/context_processors.py
  - app/config/settings.py
  - reports/implementation/implementation-result.md
  - reports/loop-control/checks/producer-IMPLEMENTATION.json
  - reports/loop-control/checks/build-IMPLEMENTATION.json   # regenerated by loop_control (PASS)
requirement_coverage:   # 26 FR は IMPLEMENTED のまま。今回の変更に関係する要件
  - {requirement: NFR-US-05, status: IMPLEMENTED, implementation: [app/web/templates/web/base.html, app/web/static/web/app.js, app/web/views/account.py, app/web/urls.py, app/web/context_processors.py, app/config/settings.py, app/web/views/catalog.py, app/web/templates/web/_category_tree.html, app/web/templates/web/products.html, app/web/static/web/style.css]}
  - {requirement: NFR-SC-09, status: VERIFIED_EXISTING, implementation: [app/core/middleware.py]}   # 30分の判定は変更なし。延長は画面からの要求として既存判定に従う
  - {requirement: FR-010, status: IMPLEMENTED, implementation: [app/web/views/catalog.py, app/web/templates/web/_category_tree.html]}   # 表示構造のみ。順序・内容は不変
db_testability:
  connection_externalized: PASS
  test_database_connectable: PASS
  production_database_dependency: PASS
  schema_reproducible: PASS   # migration 変更なし
validation:
  requirement_coverage: PASS
  build: PASS
  existing_tests: PASS   # app unit tests 822 passed (local, unchanged tests)
  out_of_scope: PASS
assumptions: []
open_issues:
  - "12.7 の open_issues（C11 派生表の再生成、NFR-OM-05 の走査対象外、10.5 の既知事項）は変更なし"
  - "警告の時刻は画面表示時点からの計算。別タブの操作で起点が更新された場合は実際より早く警告・期限切れ表示が出る（延長操作・次の操作は正しく動作し、ログイン状態を延長・復活させる誤りはない）"
delegation_required:
  - "Integration Test: IT-155（2.2.1・1.3.1）の正式再判定。12.7 の委任事項は変更なし"
summary: >
  IT-DEF-R9-001：ログイン中の画面に制限時間2分前の警告と「ログインを延長する」（利用者の操作時のみ、CSRF 付き POST /session/extend）を追加。
  30分の無操作判定・切断後の遷移（NFR-SC-09・CMN-10）は変更せず、切れたログイン状態は復活させない。CSP・LOG-01・CMN-14 を維持。
  IT-DEF-R9-002：SCR-001 の分類一覧を入れ子のリストに変更（表示内容・順序は不変）。check・makemigrations・ruff 0件・loop_control PASS・単体 822 件成功、Edge で警告・延長・CSP 違反0件を確認。
```