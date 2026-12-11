# C0の注釈方式トレーサビリティ

正本は分割要件本文・UC/AC・CRと、コード/テストの実在ID注釈です。Map・表は毎回再生成し手編集しません。
Architecture/ADDR/Task/設計Gateは作成・要求・再利用せず、要件→コード→テストを直接結びます。

## 対象FRとID

Requirementsが承認済み本文の全FRをdocs/requirements/expected-fr.txtへ実装対象または理由付き対象外として固定します。
形式はFR-nnn、対象外はEXCLUDE FR-nnn: 承認理由です。既存コードや監査結果から分母を作りません。
新規主IDはデータDR-nnn、外部IF IFR-nnn、画面はSCR-nnnを基本とし既存UIRを保持します。
DR/IFR/SCR/UIRの既存説明欄に親FRを明示し、参照を推測で補完しません。既存IDは無断改番しません。

## 注釈と必須検査

Production/Testの先頭に実在要件のtraceを記入します。ACは併記でき、テストの要件参照を代替しません。
Pythonは先頭ID>=2かつトップレベル定義>=2なら、private/helperも含め各定義直前・decoratorより前に部分集合の注釈を付けます。
実際の言語・配置をPolicyのinclude/excludeと照合します。JS/TS/Java等は現行スキャナのファイル単位解析を使います。
C02/C03/C04/C09だけを設計除外として記録し、C12を含む他のScope別強度を維持します。
C12は実装以降でFR全件のコード到達とコードから要件の逆引きをFAIL検査します。最終対象FR到達率は100%を要求します。
構文的到達を意味的な実装/assertの正しさと見なさず、Quality/Security/Testの独立Gateも実施します。

```text
python .github/skills/traceability-audit/scripts/trace_check.py --scope IMPLEMENTATION
python .github/skills/traceability-audit/scripts/trace_check.py --scope IMPLEMENTATION --no-write
```

実JUnitの生成直後、入力/JUnitを変える前に--record-test-run unit_testまたはintegration_testを実行します。
過去JUnitの付替え、未実施/skipのPASS化、無関係IDの注釈での穴埋めは禁止です。
生成・同条件no-writeの一致、現在版の実行hash、未解決状態を検証します。
Trace Mapにはimplementation_scopeとsources[].resolved_fr、Reportにはexpected_fr_to_implementationを保存します。
ADDR別一覧は互換の空出力のままです。元成果物はProducerが修正し、Auditorは派生物のみ再生成します。

詳しい運用はtraceability-fr-runbook.md、C0の除外・差し戻し・計測はno-design-comparison.mdに従います。
