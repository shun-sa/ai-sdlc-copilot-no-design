# 実験測定結果 RUN-C0-20261215-001

- 試験範囲: FUNCTIONAL_STATIC_20261215 / EXPERIMENT_EXECUTION_TARGETS
- 全計画PASS率: 56.96%
- 実施対象PASS率: 100.0%
- 全計画／実施対象／対象外: 230 / 131 / 99
- 対象外は未検証。全NFR達成／本番受入を意味しない。

- Run状態: COMPLETE
- 実装開始→最後の結合試験終了（秒）: 22306.118753
- 結合試験の終了状態: PASS
- 手戻り総数: 5
- 分岐網羅率: 96.42 / MEASURED
- 受入テスト合格率: None / NOT_YET_IMPORTED
- トークン数: VSCodeで取得（未入力を0とみなさない）

## 工程別（待機・同一工程内の修正を含む。子活動は二重加算しない）

- REQUIREMENTS: None 秒 / 0 visits / NOT_ENTERED
- ARCHITECTURE: None 秒 / 0 visits / EXCLUDED_BY_PROFILE
- ADDR: None 秒 / 0 visits / EXCLUDED_BY_PROFILE
- IMPLEMENTATION: 6359.099922 秒 / 4 visits / MEASURED
- UNIT_TEST: 5373.908805 秒 / 5 visits / MEASURED
- INTEGRATION_TEST: 10573.110026 秒 / 4 visits / MEASURED
- FULL: 284.049002 秒 / 1 visits / MEASURED

## 実装開始→最後の結合試験終了の区間内だけの工程時間

- REQUIREMENTS: None 秒 / NOT_ENTERED
- ARCHITECTURE: None 秒 / EXCLUDED_BY_PROFILE
- ADDR: None 秒 / EXCLUDED_BY_PROFILE
- IMPLEMENTATION: 6359.099922 秒 / MEASURED
- UNIT_TEST: 5373.908805 秒 / MEASURED
- INTEGRATION_TEST: 10573.110026 秒 / MEASURED
- FULL: None 秒 / NOT_ENTERED

## 子活動（親工程へ加算しない）

- IMPLEMENTATION Scope Assurance: 732.618986 秒 / 1 visits
- IMPLEMENTATION Scope Assurance after IT-DEF fixes: 196.744507 秒 / 1 visits
- IMPLEMENTATION Scope Assurance after QR-UT-001 fix: 179.239972 秒 / 1 visits
- IMPLEMENTATION Scope Assurance after UT-DEF-001 fix: 131.931413 秒 / 1 visits
- IMPLEMENTATION Scope Assurance re-check cycle1: 290.298412 秒 / 1 visits
- INTEGRATION_TEST Scope Assurance: 431.138138 秒 / 1 visits
- INTEGRATION_TEST Scope Assurance after QR-IT-002 fix: 271.378587 秒 / 1 visits
- INTEGRATION_TEST Scope Assurance after round7: 282.412281 秒 / 1 visits
- INTEGRATION_TEST Scope Validation and Assurance: 44.605228 秒 / 1 visits
- UNIT_TEST Scope Assurance: 295.422205 秒 / 1 visits
- UNIT_TEST Scope Assurance after round3: 255.909905 秒 / 1 visits
- UNIT_TEST Scope Assurance after round4: 105.20275 秒 / 1 visits
- UNIT_TEST_EXECUTION: 742.505679 秒 / 5 visits

## 手戻り：実際に戻した工程別

- INTEGRATION_TEST → IMPLEMENTATION: 1
- INTEGRATION_TEST → UNIT_TEST: 2
- UNIT_TEST → IMPLEMENTATION: 2

## 注意

nullは未取得・未確認・非該当。0や100%に補完しない。
計測は開発Gateや品質合格を代替しない。
