# Semantic Review（助言・機械判定外）

- run_id: RUN-C0-MC-20261214-001
- audit_scope: FULL / workflow_profile: NO_DESIGN_ADDR（C0）
- 位置付け: 本書は助言です。traceability-report.json / validation-result.json の機械判定（PASS・不合格0件・警告0件）を上書きしません。
- Trace PASSは、仕様を意味的に満たしていること・品質・安全性・テストの成功を保証しません。Quality/Security/各Test ValidatorのGateは別途必要です。
- 監査: 2026-12-15 生成（`--scope FULL`、終了値0）→ 同一Scope・同一Policyの `--no-write` で独立再計算（終了値0、C11一致）。
- 実行版: unit_test WORKTREE:05acc0e8…（unit-exec-9、JUnit sha256 e563119a…）、integration_test WORKTREE:52a91644…（round 10、JUnit sha256 0e25d3b6…）。round 8 の性能試験の記録（execution-logs/round-8-*）は確認表の入力にしていません。
- 前回（INTEGRATION_TEST Scope、2026-12-14）の本書の SR-01〜SR-04 は、この版で置き換えました。

## SR-01 C10 は計画のリンクだけで成立している NFR を含む（助言・原因工程候補: INTEGRATION_TEST／扱いは Requirements・親）

- 機械判定: C10（FULLではFAIL検査）の対象 141件（FR 26・NFR 115・SEC 0）はすべてテストにリンクしており、C10 は 0件です。
- C10 はテストコードの注釈と結合テスト計画の requirement_id の両方をリンクとして数えます。次の NFR 20件はテストコードの注釈がなく、計画の項目だけでリンクしています。確認表では合否「－」、判定「未確認」です。
  - NFR-AV-02, NFR-AV-03, NFR-AV-04, NFR-AV-05, NFR-AV-07, NFR-AV-09, NFR-AV-10, NFR-AV-11, NFR-AV-12, NFR-EN-06, NFR-EN-13, NFR-MG-06, NFR-OM-02, NFR-OM-08, NFR-OM-09, NFR-OM-10, NFR-OM-14, NFR-OM-16, NFR-PF-13, NFR-SC-20
- 確認表で「未実行あり」となった NFR は 13件です: NFR-MG-02, NFR-OM-05, NFR-PF-01, NFR-PF-02, NFR-PF-03, NFR-PF-04, NFR-PF-05, NFR-PF-06, NFR-PF-09, NFR-PF-10, NFR-PF-11, NFR-PF-14, NFR-PF-15（性能・耐久の試験は round 10 で実行していません）。
- C10 の PASS は「リンクがある」という意味です。上記の要件が確かめられたことは意味しません。

## SR-02 未解決の記録が確認表のどの要件にも反映されていない（助言・原因工程候補: INTEGRATION_TEST／親）

- retry-ledger の UNRESOLVED-30c5d8b8ce483a25（AUTOMATION_BLOCKED、NFR の計画35件が BLOCKED/NOT_RUN、修正3回）は、traceability-report の「3回修正後の未解決事項」に記録されています。
- その signature.requirement_reference は `"NFR"` で、個別の要件IDを含みません。このため、確認表で判定が「未解決あり」になった要件はありません。
- 対象の要件を確認表に反映するには、台帳の記録元が個別の要件IDを記録する必要があります。本Auditorは台帳を変更せず、意味推論で要件へ割り当てていません。

## SR-03 テストはあるがコードに要件注釈がない NFR（助言・原因工程候補: IMPLEMENTATION）

- 確認表の「未確認」は 98件です（NFR 77・UC 13・DR 8）。NFR 77件の未対応事項には、すべて「実装へのリンクなし」が含まれます（SC・US・LG・MG・EN・OM・PF・AV など）。
- C12 の対象は expected-fr.txt の FR 26件だけです。このため、これは機械FAILではありません。FR 26件はすべてコードに到達し（100%）、確認表の判定は「充足」です。
- 実装へ要件IDの注釈を付けるかどうかは、Implementation工程が判断してください。本Auditorは意味推論でリンクを補いません。

## SR-04 その他（情報）

- C08 は `--commits` を指定せずに実行したため、監査していません（合格の証拠ではありません）。
- trace-map.json の integration_test_cases[].related_adr は `[]` です。正本の integration-test-plan.json では 159件すべて `null` です。スクリプトが値を配列にそろえるためです。正本は契約どおりで、機械判定への影響はありません。
- DR-002, DR-004, DR-005, DR-007, DR-011, DR-012, DR-014, DR-015 と UC-001〜UC-013 は、確認表の「確認した版」が「未記録」です（テストの注釈がありません）。DR・UC はテスト必須の種別（FR/NFR/SEC）ではないため、検査対象外です。
- SEC 接頭辞の要件は定義されていません。セキュリティ要件は NFR-SC-* として C10 の対象に含まれています。
