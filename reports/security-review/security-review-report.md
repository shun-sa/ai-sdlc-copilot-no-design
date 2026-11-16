# セキュリティレビュー報告（統合テスト工程・再確認）

- 実行識別子: RUN-C0-20261113-01 / 改訂 12（是正サイクル 1）
- workflow_profile: NO_DESIGN_ADDR（比較条件 C0）
- 監査範囲: INTEGRATION_TEST
- 判定: **PASS**
- 差戻し先: NONE
- 対象コードの基準値（SHA-256）: `8f516449c229f7b6cfb2eb4b0bf47f5d2a3c226953d291048106f455bc34294d`

> 本書は実行時の報告であり、要件や制約の正本ではない。設計・ADDR 工程の成果物は本比較条件では作成・要求しない。

## 1. 要旨

統合テスト工程の安全性監査は PASS。前改訂で生存した3個の mutation（無操作時間・照会文の記録・開発用サーバーの要求行）はいずれも検出へ転じ、SEC-ITG-001 と SEC-ITG-002 を閉じた。特に開発用サーバーの経路は本実行で実際に欠陥が生じた箇所であり、その再発が固定されたことの意義は大きい。既に検出できていた10個は失敗数・失敗事例ともに不変で低下はない。新たに加えた検証により、陽性対照が本物であること、常時出力の要件が実効であることも確認した。再生成後の成果物16ファイルに個人情報らしき値・資格情報は検出されず、申告ハッシュは当方の再計算と一致した。測定はすべて専用データベースによる隔離環境で実施している。

## 2. 測定の隔離

専用ネットワーク audit-sec-net、専用 postgres（audit-sec-db）、使い捨てデータベース test_secreview_rev12。

対象としたテストコードの状態: conftest.py=9EE4C3E102394CBF、test_auth_session.py=E6F5BAF685599B20、test_gap_fill.py=599E64E03087515A、test_error_handling.py=0CEFAFC602496C95（他7ファイルは前改訂と同一）

基準: 78 passed（隔離環境で再取得）

## 3. mutation による検証

### 3.1 検出できたもの

| mutation | 対象 | 失敗数 | 備考 |
|---|---|---|---|
| I1_authz_noop | NFR-SC-03 権限判定 | 8 | 前改訂と同一 |
| I2_owner_filter_removed | 所有者限定 | 5 | 前改訂と同一 |
| I3_idle_timeout_removed | NFR-SC-09 無操作時間 | 1 | 前改訂は生存。ITC-AUTH-004 が検出（SEC-ITG-002 の是正） |
| I4_session_not_rotated | NFR-SC-19 固定化防止 | 1 | 前改訂と同一 |
| I5_access_log_keeps_query_string | NFR-SC-06 LOG-03 | 2 | 前改訂と同一 |
| I6_allowlist_open_and_email_logged | NFR-SC-06 許可項目 | 1 | 前改訂と同一 |
| I7_audit_logging_off | NFR-SC-22 監査ログ | 4 | 前改訂と同一 |
| I8_db_sql_logging_enabled | NFR-SC-06 照会文の記録 | 1 | 前改訂は生存。ITC-GAP-004 が検出（SEC-ITG-001 の是正） |
| I8b_debug_input_true | NFR-SC-10 / 設定入力値 | 1 | 環境変数 DJANGO_DEBUG=true。ITC-GAP-004 が検出 |
| I9_seed_violation_carries_value | NFR-SC-06 LOG-05 | 1 | 前改訂と同一 |
| I10_login_failure_distinguishable | NFR-SC-12 非区別 | 1 | 前改訂と同一 |
| I11_token_expiry_ignored | NFR-SC-08 有効期間 | 1 | 前改訂と同一 |
| I12_password_always_valid | 認証の迂回 | 3 | 前改訂と同一 |
| I13_devserver_pin_removed | NFR-SC-06 開発用サーバー（SEC-IMP-006 の再発） | 1 | 前改訂は生存。ITC-GAP-004 が検出 |
| I14a_late_sink_stable | 捕捉範囲：後から現れる非伝播の出力先（現実的な形） | 1 | 新規。ITC-LOG-002 が検出 |
| I16_logging_globally_disabled | 陽性対照の真正性 | 7 | 新規。ITC-GAP-004 を含む7件が失敗し、対照が機能することを確認 |
| I17_minicommerce_suppressed | NFR-OM-11 常時出力 | 5 | 新規。ITC-GAP-004 を含む5件が失敗 |

退行の確認: 前改訂で検出できていた10個は失敗数・失敗した事例ともに同一で、低下は認められない。

### 3.2 生存したもの

- **I14b_late_sink_unique**（捕捉範囲の限界（要求ごとに異なる名前の非伝播ロガー））… 78件すべて通過。捕捉は fixture 構築時点の非伝播ロガーを対象とするため、同一ケースの実行中に初めて生成され伝播しない出力先は観測されない。ただし現行の本番コードは取り込み時に固定名のロガーを5個取得するだけで（minicommerce.api / .access / .app / .job / .payment）、動的な生成は存在しない。現実的な形（固定名での遅延生成）は I14a が検出しており、対応する実在の露出経路はない。

## 4. 観点ごとの判定

| 観点 | 対象 | 判定 |
|---|---|---|
| authentication-authorization | 対象 | PASS |
| secret-credentials | 対象 | PASS |
| input-validation-injection | 対象 | PASS |
| data-protection | 対象 | PASS |
| error-logging | 対象 | PASS |
| dependency-configuration | 対象 | PASS |
| security-test-coverage | 対象 | PASS |
| cross-phase-security-consistency | 対象 | PASS |

### authentication-authorization … PASS

認証・権限・所有者条件・利用権の有効期間の固定は今回の変更後も維持されている。権限判定の無効化で8件、所有者限定の除去で5件、パスワード照合の常時成立で3件、有効期間の無視で1件が失敗し、失敗する事例も前回と同一である。無操作時間は補助関数が稼働中の設定値から経過を導く形に改められ、有効期間を広げる mutation を ITC-AUTH-004 が検出するようになった。

- mutation I1: 8件失敗（前回と同一）
- mutation I2: 5件失敗（前回と同一）
- mutation I12: 3件失敗（前回と同一）
- mutation I3: 1件失敗（前回は生存）— ITC-AUTH-004 が SESSION_COOKIE_AGE==30*60 と要求ごとの延長を要件値で固定

### secret-credentials … PASS

再生成後の成果物16ファイルを走査し、固定パスワード（既存・新規いずれも）・利用者のメールアドレス・氏名・住所・電話番号、および新設の陽性対照用文字列のいずれも検出されなかった。走査器は対照文字列3種（13件・1016件・8件）で動作を確認している。

- 再生成後の成果物走査: 禁止項目に相当する値 0件
- 対照: ITC-AUTH-001=13件、日本語本文=1016件、ITC-GAP-004=8件
- 申告ハッシュ4種がいずれも当方の再計算と一致

### input-validation-injection … PASS

本番コードは未変更（config/settings.py のハッシュが申告と一致）で、注入に関する固定は維持されている。

- mutation I2 で ITC-API-006 が失敗（識別子の収束）
- app/ 配下42ファイルに print・標準出力への直接書き出しは存在しない

### data-protection … PASS

他利用者の注文へ到達できないことの固定は維持。新設の ITC-GAP-004 は管理者による購入者メールアドレス検索という個人情報を実際に扱う経路を通したうえで、全系統の記録に値が現れないことを確認している。

- mutation I2: ITC-AUTH-007 / ITC-API-006 が失敗
- ITC-GAP-004 は会員登録と管理者検索を実行して0件を確認

### error-logging … PASS

記録面の防御は従来どおり正しく、検査範囲の不足が解消された。捕捉が最上位系統と非伝播ロガーの双方を対象とするようになり、照会文の記録・開発用サーバーの要求行・設定入力値の誤り・常時出力の抑止のいずれも mutation で失敗が生じる。

- mutation I8: 1件失敗（前回は生存）
- mutation I13: 1件失敗（前回は生存）
- mutation I8b: 1件失敗（設定入力値）
- mutation I17: 5件失敗（NFR-OM-11 の抑止）
- mutation I16: 7件失敗（記録全体の抑止＝陽性対照が機能）

### dependency-configuration … PASS

構成に危険な既定値はない。ITC-GAP-004 は Django が試験実行で DEBUG を必ず無効化する性質を踏まえ、実行時の値だけでなく設定の入力値そのものを検査しており、実際に DJANGO_DEBUG=true で失敗することを確認した。対象外の宣言（NFR-SC-02 ほか）は前改訂で要件原文と照合済みで変更はない。

- mutation I8b（DJANGO_DEBUG=true）: ITC-GAP-004 が失敗
- settings.py ハッシュ 9C000CEC71C6 が申告と一致

### security-test-coverage … PASS

前改訂の指摘2件はいずれも閉じられる。生存していた3個（I3・I8・I13）はすべて検出へ転じ、既に検出できていた10個は失敗数・失敗事例ともに不変で低下はない。新たに加えた3個の検証でも、陽性対照が本物であること（記録全体を止めると ITC-GAP-004 が失敗する）と、常時出力の要件が実効であること（minicommerce を抑止すると5件が失敗する）が確認できた。残る限界は、同一ケースの実行中に初めて生成され伝播しない出力先を観測できない点のみで、現行の本番コードに該当する経路は存在しない。

- I3・I8・I13: いずれも検出（前回は生存）
- 既存10個: 失敗数・失敗事例ともに前回と同一
- I16: 7件失敗（陽性対照の真正性）
- I17: 5件失敗（NFR-OM-11）
- I14a: 1件失敗 / I14b: 生存（限界の範囲を特定。所見 SEC-OBS-022）

### cross-phase-security-consistency … PASS

要件・実装・単体・統合の間で安全面の意味は一致している。新設の ITC-GAP-004 は期待値を settings.py からではなく要件（NFR-SC-06・6.3・NFR-OM-11・NFR-SC-10）から導いており、実装を写すのではなく要件を検査する形になっている。網羅の算定でも COV-LOG-06 が INITIAL の取りこぼしとして記録されており、事実を隠さず反映している。

- ITC-GAP-004 の期待値は要件由来（実装の設定値を読み写していない）
- INITIAL 網羅 95.0%（COV-LOG-06 の取りこぼしを明示）

## 5. 指摘

| 識別子 | 分類 | 深刻度 | 差戻し先 | 状態 |
|---|---|---|---|---|
| SEC-UT-004 | SECURITY_TEST_GAP | LOW | UNIT_TEST | RESOLVED_CONFIRMED |
| SEC-UT-001 | SECURITY_TEST_GAP | MEDIUM | UNIT_TEST | RESOLVED_CONFIRMED |
| SEC-UT-002 | SECURITY_TEST_GAP | LOW | UNIT_TEST | RESOLVED_CONFIRMED |
| SEC-UT-003 | SECURITY_TEST_GAP | LOW | UNIT_TEST | RESOLVED_CONFIRMED |
| SEC-IMP-001 | INJECTION_RISK | MEDIUM | IMPLEMENTATION | RESOLVED_CONFIRMED |
| SEC-IMP-002 | INPUT_VALIDATION_ISSUE | MEDIUM | IMPLEMENTATION | RESOLVED_CONFIRMED |
| SEC-IMP-003 | ERROR_LOGGING_SECURITY_ISSUE | LOW | IMPLEMENTATION | RESOLVED_CONFIRMED |
| SEC-IMP-004 | DEPENDENCY_CONFIGURATION_ISSUE | LOW | IMPLEMENTATION | RESOLVED_CONFIRMED |
| SEC-IMP-005 | AUTHORIZATION_ISSUE | LOW | IMPLEMENTATION | RESOLVED_CONFIRMED |
| SEC-IMP-006 | ERROR_LOGGING_SECURITY_ISSUE | LOW | IMPLEMENTATION | RESOLVED_CONFIRMED |
| SEC-REQ-001 | SECURITY_REQUIREMENT_ISSUE | LOW | REQUIREMENTS | CARRIED_FORWARD_ADVISORY |
| SEC-REQ-002 | SECURITY_REQUIREMENT_ISSUE | LOW | REQUIREMENTS | CARRIED_FORWARD_ADVISORY |
| SEC-REQ-003 | SECURITY_REQUIREMENT_ISSUE | LOW | REQUIREMENTS | CARRIED_FORWARD_ADVISORY |
| SEC-ITG-001 | SECURITY_TEST_GAP | MEDIUM | INTEGRATION_TEST | RESOLVED_CONFIRMED |
| SEC-ITG-002 | SECURITY_TEST_GAP | LOW | INTEGRATION_TEST | RESOLVED_CONFIRMED |

### SEC-ITG-001（MEDIUM・RESOLVED_CONFIRMED）

NFR-SC-06 について「全ログを走査して禁止項目0件」と報告されているが、実際の採取対象は minicommerce 系統の記録だけである。個人情報を運ぶことが実証された2つの出力先、すなわち照会文の記録（django.db.backends）と開発用サーバーの要求行（django.server）はこの範囲の外にあり、単体工程を含むどのテストからも固定されていない。現行の出荷時設定ではいずれも出力されず、防御そのものは正しい。しかし設定の1行が戻るだけで個人情報が記録へ到達し、それを検知する事例が存在しない。開発用サーバーの出力先は本実行で実際に欠陥（SEC-IMP-006）が起きた箇所であり、再発を捕捉できない状態が残ることを問題とする。

**是正の確認**

- 捕捉を最上位ロガーと全ての非伝播ロガー（minicommerce / django.request / django.db.backends / django.server）へ拡大
- 新設 ITC-GAP-004 が出力経路そのものを検査（期待値は要件から導出）
- mutation I8（照会文の記録を有効化）: 1件失敗（前回は生存）
- mutation I13（開発用サーバーの抑止を解除＝SEC-IMP-006 の再発）: 1件失敗（前回は生存）
- mutation I8b（設定入力値 DJANGO_DEBUG=true）: 1件失敗
- mutation I16（記録全体を抑止）: 7件失敗 — 陽性対照が本物であることを確認
- mutation I17（常時出力の抑止）: 5件失敗

### SEC-ITG-002（LOW・RESOLVED_CONFIRMED）

無操作時間の事例は、経過を模す補助関数が30分という境界をテスト側に直接書いているため、稼働中の設定値に依存しない。有効期間を1年へ広げ、要求ごとの延長を止めても77件すべてが通過した。期限切れの状態が実際に遮断され、ログイン画面へ戻り元の画面へ復帰する振る舞いは正しく固定されており、設定値そのものは単体工程で固定されているため、要件全体としては覆われている。

**是正の確認**

- 補助関数が稼働中の設定値から経過を導く形へ変更され、窓そのものを要件値で固定
- mutation I3（有効期間を1年へ・要求ごとの延長を停止）: 1件失敗（前回は生存）

## 6. 所見

- **SEC-OBS-021** … 統合範囲のテストコードに破壊的な後始末は存在しない（一時領域は pytest の仕組みのみを使用）。設定の上書き・中間処理の無効化・ログイン手続きの迂回も確認されない。
- **SEC-OBS-022** … 記録の捕捉は fixture 構築時点に存在する非伝播ロガーを対象とするため、同一ケースの実行中に初めて生成され伝播しない出力先は観測されない（mutation I14b が生存）。固定名で遅延生成される現実的な形は I14a が検出しており、現行の本番コードは取り込み時に固定名のロガーを5個取得するのみで動的生成がないため、対応する実在の露出経路はない。手法の限界として記録するにとどめ、指摘としては扱わない。
- **SEC-OBS-023** … データベース製品側の記録（サーバー側の文の記録など）は本システムの外にあり、どの工程のテストからも観測できない。本システムは照会文を出力しない設定であることを確認済みだが、基盤側の設定は運用時の確認事項として残る。
- **SEC-OBS-024** … ITC-GAP-004 の初稿が実行時の DEBUG だけを検査する無効な表明であった点を、作成側が自ら開示し是正している。当方の確認でも、設定入力値を検査する現在の形は DJANGO_DEBUG=true で実際に失敗することを確認した。
- **SEC-OBS-025** … conftest.py の捕捉はハンドラの着脱のみを行い、ロガーの水準や伝播設定を変更しない。fixture の終了処理で確実に取り外され、記録を握りつぶす余地もない（I16 で確認）。新たなテスト側の危険は認めない。

## 7. 上流の確認状況

- unit_test: PASS（reports/unit-test/validation-result.json）
- integration_test: PASS（reports/integration-test/validation-result.json）　※再生成後の集合を参照。junit.xml は 78件/失敗0/エラー0/除外0（timestamp 2026-11-13T23:17:59+09:00）。申告されたハッシュ（junit.xml=D1F236412BF9、trace-execution.json=A5BD7B8AECE3、evidence=7B26B217D16C、plan=E4766107CD50）はいずれも当方の再計算と一致した。

## 8. 集計

- 観点: 8（適合 8 / 対象外 0 / 不適合 0）
- 指摘: 15（差戻しを要するもの 0）

