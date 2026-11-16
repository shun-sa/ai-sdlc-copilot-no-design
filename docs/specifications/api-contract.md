---
document_type: "API 物理仕様（実装決定）"
system_name: "MiniCommerce"
version: "1.0"
status: "実装決定（提供された仕様書ではない）"
created: "2026-11-13"
author: "Implementation（RUN-C0-20261113-01）"
---

# MiniCommerce Web API 物理仕様（実装決定版）

> **本書の位置づけ（重要）**
> 本書は**提供済みのAPI仕様書ではありません**。Project AI Steering 2.2・5.2・6章・7.1 が正本として参照する
> `docs/specifications/api-contract.md`（6.1 エンドポイント一覧／6.2 エラーコード／6.3 context）は
> リポジトリに存在せず（要件工程の報告 RQ-OBS-01）、要件定義成果物にも URL パス・エラーコード文字列の定義はありません。
> そのため **実装担当（Implementation）が Steering 6章の規約の範囲内で物理マッピングを決定し**、その結果を本書に記録しました。
> 正式なAPI契約が後から提供された場合は、本書と次の2つのモジュールだけを差し替えれば再整合できます。
>
> - URL パス：`app/api/urls.py`（API）／`app/web/urls.py`（画面）／`app/config/urls.py`（ルート）
> - エラーコード文字列・HTTPステータス対応・利用者向け文言：`app/core/errors.py`
>
> 業務ロジック（`app/core/services/`）には URL 文字列・エラーコード文字列のリテラルを置いていません。

## 1. 共通事項

| 項目 | 内容 | 根拠 |
|---|---|---|
| 形式 | REST／JSON（UTF-8）。ベースパス `/api`、管理者用は `/api/admin` | Steering 6 |
| URL 表記 | 小文字・ハイフン区切り | Steering 5.2 |
| JSON 項目名 | snake_case。税抜は `price`／`unit_price`／`min_price`、税込は `price_incl_tax`／`min_price_incl_tax`／`unit_price_incl_tax` | Steering 5.2, 6 |
| 日時 | ISO 8601・`+09:00` 付き（例 `2027-04-01T10:00:00+09:00`）。未発生の日時は `null` | Steering 6, CMN-29 |
| 金額 | 整数の円（JSON number） | CMN-30 |
| 認証 | `Authorization: Bearer <token>`。FR-002 で発行、24時間有効、FR-003 で無効化 | NFR-SC-08 |
| 認証不要 | FR-001, FR-002, FR-010, FR-011, FR-012 | Steering 6 |
| 相関ID | 要求ヘッダー `X-Request-ID` を引き継ぎ、無ければ生成。応答ヘッダーに付与しログの `request_id` に出力 | Steering 6, 7.2 |
| ページング | クエリ `page`（1以上の整数、既定1）。応答は `{"results": [...], "page", "page_size", "total_count", "total_pages"}`。総ページ数超過は空配列（エラーにしない） | CMN-35, NFR-PF-08 |
| 成功時ステータス | 登録系（FR-001, FR-030）201、ログアウト（FR-003）204、その他 200 | Steering 6 |

## 2. エンドポイント一覧（実装決定）

| FR | 機能 | メソッド | パス | 認証 | 権限 | 成功 | 応答 |
|---|---|---|---|---|---|---|---|
| FR-001 | 会員登録 | POST | `/api/members` | 不要 | 全員 | 201 | 利用者 |
| FR-002 | ログイン | POST | `/api/auth/login` | 不要 | 全員 | 200 | `token`, `expires_at`, `user` |
| FR-003 | ログアウト | POST | `/api/auth/logout` | 要 | 購入者・管理者 | 204 | 本文なし |
| FR-004 | ログイン利用者情報照会 | GET | `/api/me` | 要 | 購入者・管理者 | 200 | 利用者 |
| FR-010 | 商品分類一覧照会 | GET | `/api/categories` | 不要 | 全員 | 200 | 商品分類の配列（ページングなし） |
| FR-011 | 商品一覧検索 | GET | `/api/products` | 不要 | 全員 | 200 | ページ（20件） |
| FR-012 | 商品詳細照会 | GET | `/api/products/{product_id}` | 不要 | 全員 | 200 | 商品詳細 |
| FR-020 | カート照会 | GET | `/api/cart` | 要 | 購入者 | 200 | カート |
| FR-021 | カート明細追加 | POST | `/api/cart/items` | 要 | 購入者 | 200 | カート |
| FR-022 | カート明細数量変更 | PATCH | `/api/cart/items/{cart_item_id}` | 要 | 購入者 | 200 | カート |
| FR-023 | カート明細削除 | DELETE | `/api/cart/items/{cart_item_id}` | 要 | 購入者 | 200 | カート |
| FR-024 | クーポン適用 | POST | `/api/cart/coupon` | 要 | 購入者 | 200 | カート |
| FR-025 | クーポン解除 | DELETE | `/api/cart/coupon` | 要 | 購入者 | 200 | カート |
| FR-026 | 注文金額計算 | （単独エンドポイントなし） | － | － | － | － | FR-020〜FR-025・FR-030 の応答に含む |
| FR-030 | 注文確定 | POST | `/api/orders` | 要 | 購入者 | 201 | 注文詳細（購入者） |
| FR-031 | 支払（模擬決済） | POST | `/api/orders/{order_id}/payment` | 要 | 購入者（本人の注文） | 200 | 注文詳細（購入者） |
| FR-032 | 注文履歴一覧照会 | GET | `/api/orders` | 要 | 購入者 | 200 | ページ（20件） |
| FR-033 | 注文詳細照会（購入者） | GET | `/api/orders/{order_id}` | 要 | 購入者（本人の注文） | 200 | 注文詳細（購入者） |
| FR-034 | 注文キャンセル（購入者） | POST | `/api/orders/{order_id}/cancellation` | 要 | 購入者（本人の注文） | 200 | 注文詳細（購入者） |
| FR-040 | 在庫単位一覧照会 | GET | `/api/admin/skus` | 要 | 管理者 | 200 | ページ（50件） |
| FR-041 | 注文一覧検索（管理者） | GET | `/api/admin/orders` | 要 | 管理者 | 200 | ページ（20件） |
| FR-042 | 注文詳細照会（管理者） | GET | `/api/admin/orders/{order_id}` | 要 | 管理者 | 200 | 注文詳細（管理者） |
| FR-043 | 出荷登録 | POST | `/api/admin/orders/{order_id}/shipment` | 要 | 管理者 | 200 | 注文詳細（管理者） |
| FR-044 | 配達完了登録 | POST | `/api/admin/orders/{order_id}/delivery` | 要 | 管理者 | 200 | 注文詳細（管理者） |
| FR-045 | 注文キャンセル（管理者） | POST | `/api/admin/orders/{order_id}/cancellation` | 要 | 管理者 | 200 | 注文詳細（管理者） |
| FR-060 | 初期データ一括投入 | （API提供なし） | `python manage.py load_initial_data <file> [--reset]` | － | 運用者 | 終了コード0 | 標準出力 |

`{product_id}` / `{cart_item_id}` / `{order_id}` は文字列として受け取り、整数として解釈できない値も
「対象なし（404）」として扱います（CMN-18）。

### 2.1 主な要求本文

| FR | 要求本文の項目 |
|---|---|
| FR-001 | `email`, `password`, `password_confirm`, `name` |
| FR-002 | `email`, `password` |
| FR-011（クエリ） | `category_id`, `keyword`, `sort`（`newest` / `price_asc` / `price_desc` / `name`）, `page` |
| FR-021 | `sku_id`, `quantity` |
| FR-022 | `quantity` |
| FR-024 | `coupon_code` |
| FR-030 | `recipient_name`, `postal_code`, `prefecture_code`, `address1`, `address2`(任意), `phone_number` |
| FR-031 | `instruction`（`approve` / `decline`、省略時 `approve`） |
| FR-040（クエリ） | `sku`, `product_name`, `supplier_id`, `low_stock_only`, `page` |
| FR-041（クエリ） | `order_number`, `status`（複数指定可）, `ordered_from`, `ordered_to`（`YYYY-MM-DD`）, `buyer_email`, `page` |
| FR-043 | `tracking_number`（任意） |

### 2.2 コード値（CD-01〜CD-08 の外部表現／実装決定）

| コード | 値 |
|---|---|
| CD-01 利用者区分 | `buyer`, `admin` |
| CD-02 注文状態 | `created`, `paid`, `shipped`, `delivered`, `cancelled` |
| CD-03 割引方式 | `fixed`, `rate` |
| CD-04 カート状態 | `active`, `ordered` |
| CD-05 決済結果 | `approved`, `declined`, `error` |
| CD-06 都道府県 | `01`〜`47`（JIS X 0401。要件で確定済み） |
| CD-07 監査イベント種別 | `login_success`, `login_failure`, `logout`, `initial_data_load` |
| CD-08 監査ログの結果 | `success`, `failure` |
| IF-01 模擬決済指示 | `approve`, `decline` |
| FR-026 クーポン適用不可理由 | `cart_empty`, `before_valid_period`, `after_valid_period`, `min_purchase_not_met` |

## 3. エラー応答

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "入力内容に誤りがあります。項目ごとの理由を確認して修正してください。",
    "details": [{"field": "email", "reason": "メールアドレスの形式で入力してください。"}],
    "context": {}
  }
}
```

- `details` は入力エラーの項目別内容。該当なしは空配列。`VALIDATION_ERROR` は不備のある全項目を列挙します（CMN-16）。
- `context` は業務エラーの機械判読用情報。該当なしは空オブジェクト。
- スタックトレース・SQL など内部情報は返しません（NFR-SC-10）。

### 3.1 エラーコードとHTTPステータス（実装決定）

| エラーコード | HTTP | エラー種別 | 主な発生機能 |
|---|---|---|---|
| `VALIDATION_ERROR` | 400 | ERR-01 入力エラー | 全機能 |
| `AUTHENTICATION_REQUIRED` | 401 | ERR-04 認証エラー | 認証要の全API |
| `INVALID_CREDENTIALS` | 401 | ERR-05 認証失敗 | FR-002 |
| `PERMISSION_DENIED` | 403 | ERR-03 権限エラー | FR-020〜FR-026, FR-030〜FR-034（管理者）／FR-040〜FR-045（購入者） |
| `NOT_FOUND` | 404 | ERR-06 対象なし | FR-012, FR-022, FR-023, FR-031, FR-033, FR-034, FR-042〜FR-045 |
| `EMAIL_ALREADY_REGISTERED` | 409 | ERR-02 業務エラー | FR-001 |
| `QUANTITY_LIMIT_EXCEEDED` | 409 | ERR-02 | FR-021, FR-022, FR-030 |
| `OUT_OF_STOCK` | 409 | ERR-02 | FR-021, FR-022, FR-030 |
| `PRODUCT_UNAVAILABLE` | 409 | ERR-02 | FR-030 |
| `CART_EMPTY` | 409 | ERR-02 | FR-024, FR-030 |
| `COUPON_ALREADY_APPLIED` | 409 | ERR-02 | FR-024 |
| `COUPON_NOT_FOUND` | 409 | ERR-02 | FR-024 |
| `COUPON_NOT_STARTED` | 409 | ERR-02 | FR-024, FR-030 |
| `COUPON_EXPIRED` | 409 | ERR-02 | FR-024, FR-030 |
| `COUPON_MIN_PURCHASE_NOT_MET` | 409 | ERR-02 | FR-024, FR-030 |
| `ORDER_STATE_INVALID` | 409 | ERR-02（状態不正） | FR-031, FR-034, FR-043, FR-044, FR-045 |
| `PAYMENT_DECLINED` | 409 | ERR-02（決済否認） | FR-031 |
| `PAYMENT_SERVICE_ERROR` | 502 | ERR-07 外部連携エラー | FR-031 |
| `INTERNAL_SERVER_ERROR` | 500 | ERR-08 システムエラー | 全機能 |

### 3.2 `context`（業務エラーの機械判読用情報）

| エラーコード | context |
|---|---|
| `QUANTITY_LIMIT_EXCEEDED` | `{"sku_id": int, "max_quantity": 10, "current_quantity": int, "requested_quantity": int}` |
| `OUT_OF_STOCK` | `{"shortages": [{"sku_id": int, "sku": str, "requested_quantity": int, "stock_quantity": int}]}`（カートへ追加した順） |
| `PRODUCT_UNAVAILABLE` | `{"sku_ids": [int]}`（カートへ追加した順） |
| `COUPON_ALREADY_APPLIED` | `{"coupon_code": str}` |
| `COUPON_NOT_STARTED` / `COUPON_EXPIRED` | `{"valid_from": iso8601, "valid_to": iso8601}` |
| `COUPON_MIN_PURCHASE_NOT_MET` | `{"min_purchase_amount": int, "subtotal": int}` |
| `ORDER_STATE_INVALID` | `{"order_status": CD-02 の値}` |
| `EMAIL_ALREADY_REGISTERED` / `CART_EMPTY` / `PAYMENT_DECLINED` / `PAYMENT_SERVICE_ERROR` | `{}`（判定に用いた値を通知しない機能のため） |
| 上記以外 | `{}` |

## 4. 代表的な応答本文の形

### 4.1 利用者（FR-001, FR-002 の `user`, FR-004）

```json
{"user_id": 1, "email": "buyer@example.com", "name": "見本 購入子", "role": "buyer",
 "created_at": "2027-04-01T10:00:00+09:00"}
```

### 4.2 カート（FR-020〜FR-025 共通）

```json
{
  "items": [{"cart_item_id": 1, "sku_id": 1, "sku": "KC-0101-18", "product_id": 1,
             "product_name": "ステンレス片手鍋", "variant_name": "18cm",
             "unit_price": 3200, "unit_price_incl_tax": 3520, "quantity": 2,
             "line_amount": 6400, "stock_quantity": 25}],
  "total_quantity": 2,
  "coupon": {"coupon_code": "WELCOME10", "coupon_name": "はじめての方10%引き",
             "discount_type": "rate", "discount_value": 10, "min_purchase_amount": 3000,
             "valid_from": "2027-04-01T00:00:00+09:00", "valid_to": "2027-12-31T23:59:59+09:00",
             "applicable": true, "unavailable_reason": null},
  "amounts": {"subtotal": 6400, "discount_amount": 640, "discounted_subtotal": 5760,
              "shipping_fee": 0, "tax_amount": 576, "total_amount": 6336}
}
```

### 4.3 注文詳細（購入者：FR-030, FR-031, FR-033, FR-034 共通）

`order_id`, `order_number`, `status`, `ordered_at`, `paid_at`, `shipped_at`, `delivered_at`,
`cancelled_at`, `tracking_number`, `items[]`（`sku_id`, `sku`, `product_name`, `variant_name`,
`unit_price`, `quantity`, `line_amount`）, `coupon`（`coupon_code`, `discount_type`, `discount_value`）,
`amounts`, `shipping_address`（`recipient_name`, `postal_code`, `prefecture_code`, `prefecture_name`,
`address1`, `address2`, `phone_number`）, `status_history[]`（`from_status`, `to_status`, `changed_at`,
`actor_role`）, `can_pay`, `can_cancel`。
決済記録と実行者の利用者IDは購入者には返しません（MSG-04）。

### 4.4 注文詳細（管理者：FR-042〜FR-045 共通）

4.3 に加えて `buyer`（`user_id`, `email`, `name`）, `payments[]`（`result`, `amount`,
`transaction_reference`, `processed_at`）, `status_history[].actor_user_id`, `can_ship`, `can_deliver`。

## 5. 画面側の物理パス（参考・実装決定）

| 画面 | パス |
|---|---|
| SCR-001 商品一覧 | `/` |
| SCR-002 商品詳細 | `/products/{product_id}` |
| SCR-003 会員登録 | `/register` |
| SCR-004 ログイン | `/login` |
| SCR-005 カート | `/cart` |
| SCR-006 注文手続き | `/checkout` |
| SCR-007 注文完了 | `/orders/{order_id}/complete` |
| SCR-008 支払（模擬決済） | `/orders/{order_id}/payment` |
| SCR-009 注文履歴一覧 | `/orders` |
| SCR-010 注文詳細 | `/orders/{order_id}` |
| SCR-101 在庫単位一覧（管理） | `/manage/skus` |
| SCR-102 注文一覧（管理） | `/manage/orders` |
| SCR-103 注文詳細（管理） | `/manage/orders/{order_id}` |
| SCR-901 エラー | 各画面からのレンダリング（403／404／500） |

更新操作の画面POST先：`/cart/items`, `/cart/items/{id}/quantity`, `/cart/items/{id}/delete`,
`/cart/coupon`, `/cart/coupon/clear`, `/checkout`, `/orders/{id}/payment`, `/orders/{id}/cancel`,
`/manage/orders/{id}/shipment`, `/manage/orders/{id}/delivery`, `/manage/orders/{id}/cancellation`,
`/login`, `/logout`, `/register`。すべて CSRF トークンを伴います（NFR-SC-05）。
