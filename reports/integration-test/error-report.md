# 結合試験 Error Report（RUN-C0-20261113-01）

生成日時: 2026-11-13T23:18:54+09:00

## 1. 集計

| 項目 | 件数 |
| --- | --- |
| 検出した Error（全期間） | 4 |
| 最終実行での Failed Case | 0 |
| Unique Defect（本番コード） | 0 |
| 未解決 Error | 0 |
| TEST_SPEC_CONFLICT | 0 |
| AUTOMATION_BLOCKED | 0 |

## 2. 原因別・Origin 別

| 区分 | 件数 |
| --- | --- |
| TEST_ERROR | 4 |
| origin=AI_GENERATED | 4 |
| origin=EXTERNAL | 0 |

## 3. Error 明細（すべて修正済み・再試験 PASS）

### ITC-AUTH-002（TEST_ERROR / AI_GENERATED / INITIAL）

- 原因: 試験データの誤り。有効期限日時をミリ秒付きの値で設定したため、CMN-29（処理時刻は秒単位で判定しミリ秒以下を切り捨てる）に従う実装では期限切れにならなかった。要件側の期待結果は正しい。
- 箇所: tests/integration/test_auth_session.py::test_itc_auth_002_token_expiry_boundary
- 期待: 有効期限日時ちょうど以降のログイン状態は認証エラー（AC-UC-002-011）
- 実際: HTTP 200（試験が設定した期限値が秒未満の精度を持っていたため）
- 修正: 有効期限日時を秒単位の値（ログイン時刻＋24時間と同じ精度）で設定するよう試験データを修正。期待結果・判定条件は変更していない。
- 再試験: ITC-AUTH-002 単独→PASS、test_auth_session.py 全体→PASS、結合試験全体→PASS
- 修正ループ: cycle 0 で検出し、1回の修正で解消（3回上限内）

### ITC-AUTH-005（TEST_ERROR / AI_GENERATED / INITIAL）

- 原因: 試験手順の誤り。未ログインの画面要求だけでは画面のログイン状態を示す値が発行されない（メッセージは Cookie 保存）ため、ログイン前の値を取得できなかった。
- 箇所: tests/integration/test_auth_session.py::test_itc_auth_005_session_fixation
- 期待: ログイン前の値はログイン後に未ログインとして扱われる（NFR-SC-19）
- 実際: KeyError: 'sessionid'（試験がログイン前の値を用意できていない）
- 修正: ログイン前のセッションを明示的に作成して値を保持させ、その値でログイン後に要求する手順へ修正。検証内容（固定化防止・HttpOnly）は変更していない。
- 再試験: ITC-AUTH-005 単独→PASS、test_auth_session.py 全体→PASS、結合試験全体→PASS
- 修正ループ: cycle 0 で検出し、1回の修正で解消（3回上限内）

### ITC-ERR-001（TEST_ERROR / AI_GENERATED / INITIAL）

- 原因: 検証条件の誤り。入力エラー後に『注文が作成されていないこと』を全注文件数で判定したため、前提データとして作成した他の購入者の注文1件を数えてしまった。
- 箇所: tests/integration/test_error_handling.py::test_itc_err_001_screen_error_propagation
- 期待: 入力エラーの操作では当該購入者の注文が作成されない（CMN-21）
- 実際: assert 1 == 0（前提データの他購入者の注文を計上）
- 修正: 判定対象を操作した購入者の注文件数に限定。期待結果は変更していない。
- 再試験: ITC-ERR-001 単独→PASS、test_error_handling.py 全体→PASS、結合試験全体→PASS
- 修正ループ: cycle 0 で検出し、1回の修正で解消（3回上限内）

### ITC-DB-003（TEST_ERROR / AI_GENERATED / INITIAL）

- 原因: 試験データの誤り。在庫不足の明細をカート追加の時点で在庫不足にしたため、FR-021 の在庫確認で追加自体が拒否され、注文確定時の在庫不足（CMN-20：確定時点の在庫で判定）を再現できなかった。
- 箇所: tests/integration/test_persistence_env.py::test_itc_db_003_partial_shortage_rollback
- 期待: 確定時点で1明細の在庫が不足すると注文は成立せず、どの明細の在庫も減らない（AC-UC-006-015）
- 実際: HTTP 201（カートに在庫不足の明細が入っておらず確定が成功した）
- 修正: カート追加後に当該在庫単位の在庫数量を減らし、確定時点で不足する状態を作る手順へ修正。期待結果・判定条件は変更していない。
- 再試験: ITC-DB-003 単独→PASS、test_persistence_env.py 全体→PASS、結合試験全体→PASS
- 修正ループ: cycle 0 で検出し、1回の修正で解消（3回上限内）

## 4. 本番コードの不具合

本結合試験で検出した本番コード起因の不具合（IMPLEMENTATION_ERROR）は0件である。
要件・AC から導出した期待結果に対し、実装の挙動を合わせる修正は行っていない。

## 5. AI / External 別

外部結合試験項目表は利用者の明示的な選択により提供されていないため、EXTERNAL 側の Error は存在しない。
COMMON_DEFECT / EXTERNAL_ONLY_DEFECT は比較対象がないため判定不能（0 は『裏付けがある』という意味ではない）。

