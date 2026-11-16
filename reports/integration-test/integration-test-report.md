# 結合試験レポート（RUN-C0-20261113-01 / NO_DESIGN_ADDR）

生成日時: 2026-11-13T23:18:54+09:00　状態: **SUCCESS**

## 1. Test Summary

| 区分 | 総数 | PASS | FAIL | BLOCKED |
| --- | ---: | ---: | ---: | ---: |
| AI_GENERATED / INITIAL | 74 | 74 | 0 | 0 |
| AI_GENERATED / GAP_FILL | 4 | 4 | 0 | 0 |
| EXTERNAL | 0 | 0 | 0 | 0 |
| 合計 | 78 | 78 | 0 | 0 |

## 2. AI / External ケース数

- AI INITIAL: 74 件（外部ケース確認前に固定・記録済み）
- AI GAP_FILL: 4 件（Coverage Gap 分析後に追加）
- EXTERNAL: 0 件（利用者が外部ケースなしで続行することを明示的に選択）

## 3. Coverage 比較

| 指標 | 値 |
| --- | ---: |
| Required Coverage | 80 |
| COMMON | 0 |
| AI_ONLY | 76 |
| EXTERNAL_ONLY | 0 |
| MISSING（初期） | 4 |
| AI INITIAL Coverage Rate | 95.0% |
| External Coverage Rate | 比較対象なし（null） |
| Combined Initial Coverage Rate | 95.0% |
| Final Coverage Rate（GAP_FILL 後） | 100.0% |

> 外部ケースが存在しないため、AI ケースのCoverageは独立した第三者のケース集合では裏付けられていない。
> ケースの抜け漏れ確認は Required Coverage との差分のみに依存する。

## 4. Coverage Gap

| Gap ID | Coverage | 要件 | 内容 | 補完した GAP_FILL |
| --- | --- | --- | --- | --- |
| GAP-001 | COV-CART-01 | FR-022, FR-023, FR-026, AC-UC-004-015, AC-UC-004-016 | カート明細の数量変更・削除を行い、全明細を削除した状態でクーポンの扱いを確認する / 数量変更・削除のたびに金額内訳を再… | ITC-GAP-002 |
| GAP-002 | COV-CART-02 | FR-024, FR-025, FR-026, AC-UC-005-018, AC-UC-005-020, AC-UC-005-021 | 適用中のクーポンの条件を下回る数量変更・再度満たす数量変更・クーポン解除・未適用時の解除を行う / 条件を下回るとクーポ… | ITC-GAP-003 |
| GAP-003 | COV-CON-14 | FR-030, NFR-PF-07, NFR-LG-06 | 在庫数量5の同一在庫単位への10並列の注文確定を10回繰り返す（NFR-PF-07 の測定条件） / 10回の試行のすべ… | ITC-GAP-001 |
| GAP-004 | COV-LOG-06 | NFR-SC-06, NFR-OM-11, NFR-SC-10, LOG-01, LOG-03 | 禁止項目を出力し得る経路（SQL文を出力するデータベースログ、検索条件を含む要求行を出力する開発サーバーログ）が有効にな… | ITC-GAP-004 |

## 5〜8. Error 件数・原因別・AI/External 別

- 検出 Error 合計: 4 件（すべて TEST_ERROR、結合試験工程内で修正）
- 最終実行の Failed Case: 0 件
- Unique Defect（本番コード）: 0 件
- AI 由来 Error: 4 件 / EXTERNAL 由来: 0 件

## 9〜11. Defect 検出元の比較

- COMMON_DEFECT: 0（比較対象なし）
- AI_ONLY_DEFECT: 0
- EXTERNAL_ONLY_DEFECT: 0（外部ケースなし）

## 12. Error 箇所

本番コード側の Error 箇所は検出されていない。試験側の Error 箇所は error-report.md の第3章に記載。

## 13〜14. 修正結果・再試験結果

4件の TEST_ERROR を修正し、対象ケース単独 → 関連モジュール → 結合試験全体の順に再実行してすべて PASS。

## 15. Criterion 判定

| Criterion | 判定 |
| --- | --- |
| api | PASS |
| authentication | PASS |
| database | PASS |
| end-to-end-flow | PASS |
| error-handling | PASS |
| state-transition | PASS |

## 16. 結合試験の対象外とした要件

| 要件 | 対象外の理由 | 要件が定める検証方法 |
| --- | --- | --- |
| NFR-SC-02 | 本番環境の TLS 1.2 以上の通信を対象とする要件であり、検証方法が『構成・設定レビュー／運用時に測定』と要件側で定められている（DIF-08：ENV-01 は HTTP）。結合試験の自動実行で代替しない。 | 構成・設定レビュー（本番環境構築時） |
| NFR-SC-25 | 本番以外の環境で本番データを使用しないことの確認であり、検証方法が構成・設定レビュー。ただし結合試験が使い捨て試験データベース・架空データのみを使用している事実は ITC-DB-007 で記録した。 | 構成・設定レビュー（ITC-DB-007 が補助的証跡） |
| NFR-PF-01 | ピーク同時利用者150人・3年後データ量での応答時間測定であり、負荷試験の測定条件を満たす環境が必要。結合試験の単発要求では目標値を判定できない。 | 性能テスト（負荷環境） |
| NFR-EN-01, NFR-EN-03, NFR-EN-09 | 開発言語・実行基盤・フレームワークの指定であり、検証方法は構成・設定レビュー。結合試験は当該構成（Python/Django/Docker Compose）上で実行しており、実行環境としての事実のみ記録した。 | 構成・設定レビュー |

## 17. 補足（単体試験からの引継ぎ事項）

- NFR-EN-02, NFR-EN-04: データベース製品・版・タイムゾーン・文字コードは実行中の接続から確認できるため、結合試験（ITC-DB-007）で検証対象とした。
- NFR-PF-07: 整合性側（在庫数量が0未満にならない／引当合計が初期在庫以下／成功5件・在庫不足5件）はITC-CONC-002 と ITC-GAP-001（10並列×10回）で検証した。応答時間の目標値は性能テストの範囲。
- NFR-SC-12, NFR-SC-18: 本工程までコードにもテストにも要件ID注釈がなかったため、結合試験で明示的に検証対象とした（ITC-AUTH-001：メールアドレス＋パスワードによる認証、ITC-AUTH-003：多重ログインとログアウト範囲）。test_auth_session.py の注釈に NFR-SC-12 / NFR-SC-18 を記載している。

## 18. ケース別結果

| Case ID | Origin / Stage | Criterion | 結果 | 秒 |
| --- | --- | --- | --- | ---: |
| ITC-E2E-001 | AI_GENERATED / INITIAL | end-to-end-flow | PASS | 0.543 |
| ITC-E2E-002 | AI_GENERATED / INITIAL | end-to-end-flow | PASS | 0.336 |
| ITC-E2E-003 | AI_GENERATED / INITIAL | end-to-end-flow | PASS | 0.277 |
| ITC-E2E-004 | AI_GENERATED / INITIAL | end-to-end-flow | PASS | 0.515 |
| ITC-E2E-005 | AI_GENERATED / INITIAL | end-to-end-flow | PASS | 0.518 |
| ITC-E2E-006 | AI_GENERATED / INITIAL | end-to-end-flow | PASS | 1.033 |
| ITC-E2E-007 | AI_GENERATED / INITIAL | end-to-end-flow | PASS | 0.511 |
| ITC-E2E-008 | AI_GENERATED / INITIAL | end-to-end-flow | PASS | 0.273 |
| ITC-E2E-009 | AI_GENERATED / INITIAL | end-to-end-flow | PASS | 0.403 |
| ITC-API-001 | AI_GENERATED / INITIAL | api | PASS | 0.607 |
| ITC-API-002 | AI_GENERATED / INITIAL | api | PASS | 0.265 |
| ITC-API-003 | AI_GENERATED / INITIAL | api | PASS | 0.483 |
| ITC-API-004 | AI_GENERATED / INITIAL | api | PASS | 0.015 |
| ITC-API-005 | AI_GENERATED / INITIAL | api | PASS | 0.354 |
| ITC-API-006 | AI_GENERATED / INITIAL | api | PASS | 0.375 |
| ITC-API-007 | AI_GENERATED / INITIAL | api | PASS | 0.01 |
| ITC-API-008 | AI_GENERATED / INITIAL | api | PASS | 0.546 |
| ITC-API-009 | AI_GENERATED / INITIAL | api | PASS | 0.769 |
| ITC-API-010 | AI_GENERATED / INITIAL | api | PASS | 0.004 |
| ITC-API-011 | AI_GENERATED / INITIAL | api | PASS | 0.036 |
| ITC-API-012 | AI_GENERATED / INITIAL | api | PASS | 0.019 |
| ITC-API-013 | AI_GENERATED / INITIAL | api | PASS | 0.502 |
| ITC-API-014 | AI_GENERATED / INITIAL | api | PASS | 0.255 |
| ITC-API-015 | AI_GENERATED / INITIAL | api | PASS | 0.382 |
| ITC-AUTH-001 | AI_GENERATED / INITIAL | authentication | PASS | 0.489 |
| ITC-AUTH-002 | AI_GENERATED / INITIAL | authentication | PASS | 0.241 |
| ITC-AUTH-003 | AI_GENERATED / INITIAL | authentication | PASS | 0.366 |
| ITC-AUTH-004 | AI_GENERATED / INITIAL | authentication | PASS | 0.431 |
| ITC-AUTH-005 | AI_GENERATED / INITIAL | authentication | PASS | 0.244 |
| ITC-AUTH-006 | AI_GENERATED / INITIAL | authentication | PASS | 0.246 |
| ITC-AUTH-007 | AI_GENERATED / INITIAL | authentication | PASS | 0.37 |
| ITC-AUTH-008 | AI_GENERATED / INITIAL | authentication | PASS | 0.503 |
| ITC-AUTH-009 | AI_GENERATED / INITIAL | authentication | PASS | 0.843 |
| ITC-PAY-001 | AI_GENERATED / INITIAL | error-handling | PASS | 0.249 |
| ITC-PAY-002 | AI_GENERATED / INITIAL | error-handling | PASS | 0.251 |
| ITC-PAY-003 | AI_GENERATED / INITIAL | error-handling | PASS | 10.3 |
| ITC-PAY-004 | AI_GENERATED / INITIAL | error-handling | PASS | 0.26 |
| ITC-PAY-005 | AI_GENERATED / INITIAL | error-handling | PASS | 0.261 |
| ITC-PAY-006 | AI_GENERATED / INITIAL | error-handling | PASS | 0.613 |
| ITC-ERR-001 | AI_GENERATED / INITIAL | error-handling | PASS | 0.433 |
| ITC-ERR-002 | AI_GENERATED / INITIAL | error-handling | PASS | 0.014 |
| ITC-ERR-003 | AI_GENERATED / INITIAL | error-handling | PASS | 0.608 |
| ITC-STATE-001 | AI_GENERATED / INITIAL | state-transition | PASS | 0.533 |
| ITC-STATE-002 | AI_GENERATED / INITIAL | state-transition | PASS | 0.268 |
| ITC-STATE-003 | AI_GENERATED / INITIAL | state-transition | PASS | 0.407 |
| ITC-STATE-004 | AI_GENERATED / INITIAL | state-transition | PASS | 0.278 |
| ITC-STATE-005 | AI_GENERATED / INITIAL | state-transition | PASS | 0.277 |
| ITC-STATE-006 | AI_GENERATED / INITIAL | state-transition | PASS | 0.279 |
| ITC-LOG-001 | AI_GENERATED / INITIAL | end-to-end-flow | PASS | 0.244 |
| ITC-LOG-002 | AI_GENERATED / INITIAL | error-handling | PASS | 0.631 |
| ITC-LOG-003 | AI_GENERATED / INITIAL | authentication | PASS | 0.499 |
| ITC-LOG-004 | AI_GENERATED / INITIAL | api | PASS | 0.366 |
| ITC-LOG-005 | AI_GENERATED / INITIAL | database | PASS | 0.012 |
| ITC-DB-001 | AI_GENERATED / INITIAL | database | PASS | 0.524 |
| ITC-DB-002 | AI_GENERATED / INITIAL | database | PASS | 0.519 |
| ITC-DB-003 | AI_GENERATED / INITIAL | database | PASS | 0.286 |
| ITC-DB-004 | AI_GENERATED / INITIAL | database | PASS | 0.277 |
| ITC-DB-005 | AI_GENERATED / INITIAL | database | PASS | 0.124 |
| ITC-DB-006 | AI_GENERATED / INITIAL | database | PASS | 0.263 |
| ITC-DB-007 | AI_GENERATED / INITIAL | database | PASS | 0.124 |
| ITC-DB-008 | AI_GENERATED / INITIAL | database | PASS | 0.518 |
| ITC-CONC-001 | AI_GENERATED / INITIAL | database | PASS | 0.626 |
| ITC-CONC-002 | AI_GENERATED / INITIAL | database | PASS | 2.638 |
| ITC-CONC-003 | AI_GENERATED / INITIAL | state-transition | PASS | 0.402 |
| ITC-CONC-004 | AI_GENERATED / INITIAL | end-to-end-flow | PASS | 0.406 |
| ITC-CONC-005 | AI_GENERATED / INITIAL | state-transition | PASS | 0.444 |
| ITC-CONC-006 | AI_GENERATED / INITIAL | end-to-end-flow | PASS | 0.409 |
| ITC-CONC-007 | AI_GENERATED / INITIAL | state-transition | PASS | 0.397 |
| ITC-CONC-008 | AI_GENERATED / INITIAL | database | PASS | 0.401 |
| ITC-CONC-009 | AI_GENERATED / INITIAL | state-transition | PASS | 0.761 |
| ITC-CONC-010 | AI_GENERATED / INITIAL | state-transition | PASS | 0.659 |
| ITC-CONC-011 | AI_GENERATED / INITIAL | database | PASS | 0.419 |
| ITC-CONC-012 | AI_GENERATED / INITIAL | database | PASS | 0.277 |
| ITC-CONC-013 | AI_GENERATED / INITIAL | database | PASS | 1.904 |
| ITC-GAP-001 | AI_GENERATED / GAP_FILL | database | PASS | 3.938 |
| ITC-GAP-002 | AI_GENERATED / GAP_FILL | api | PASS | 0.268 |
| ITC-GAP-003 | AI_GENERATED / GAP_FILL | api | PASS | 0.284 |
| ITC-GAP-004 | AI_GENERATED / GAP_FILL | error-handling | PASS | 0.363 |
