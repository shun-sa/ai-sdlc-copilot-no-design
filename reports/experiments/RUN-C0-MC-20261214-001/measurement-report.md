# 実験測定結果 RUN-C0-MC-20261214-001

- Run状態: COMPLETE_WITH_UNRESOLVED
- 実装開始→最後の結合試験終了（秒）: None
- 結合試験の終了状態: CONTINUE_WITH_UNRESOLVED
- 手戻り総数: 4
- 分岐網羅率: 97.7 / MEASURED
- 受入テスト合格率: None / NOT_YET_IMPORTED
- トークン数: VSCodeで取得（未入力を0とみなさない）

## 工程別（待機・同一工程内の修正を含む。子活動は二重加算しない）

- REQUIREMENTS: None 秒 / 0 visits / NOT_ENTERED
- ARCHITECTURE: None 秒 / 0 visits / EXCLUDED_BY_PROFILE
- ADDR: None 秒 / 0 visits / EXCLUDED_BY_PROFILE
- IMPLEMENTATION: None 秒 / 4 visits / INCOMPLETE
- UNIT_TEST: None 秒 / 5 visits / INCOMPLETE
- INTEGRATION_TEST: None 秒 / 5 visits / INCOMPLETE
- FULL: None 秒 / 1 visits / INCOMPLETE

## 実装開始→最後の結合試験終了の区間内だけの工程時間

- REQUIREMENTS: None 秒 / NOT_ENTERED
- ARCHITECTURE: None 秒 / EXCLUDED_BY_PROFILE
- ADDR: None 秒 / EXCLUDED_BY_PROFILE
- IMPLEMENTATION: None 秒 / INCOMPLETE
- UNIT_TEST: None 秒 / INCOMPLETE
- INTEGRATION_TEST: None 秒 / INCOMPLETE
- FULL: None 秒 / NOT_ENTERED

## 子活動（親工程へ加算しない）

- UNIT_TEST_EXECUTION: None 秒 / 9 visits

## 手戻り：実際に戻した工程別

- INTEGRATION_TEST → IMPLEMENTATION: 2
- INTEGRATION_TEST → UNIT_TEST: 1
- UNIT_TEST → IMPLEMENTATION: 1

## 注意

nullは未取得・未確認・非該当。0や100%に補完しない。
計測は開発Gateや品質合格を代替しない。
Unclosed/interrupted spans exist; missing phase/activity ends are not inferred
Clock adjustment/reboot detected; timing requires human review
