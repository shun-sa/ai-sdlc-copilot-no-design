# 3環境共通の試験基盤・実行入力・機械証跡

本契約は `.github/test-foundation-policy.json` がある環境で優先適用する。C0は設計・ADDRなし、AI駆動は設計＋ADDR、従来型は11設計書・ADDRなしという工程差、既存Gate・修正上限・親子Agent責務・Hidden Acceptance隔離を維持する。前回の共通DAST契約と性能・負荷・耐久・運用実測の除外を維持する。

## 研究対象と共通処理の境界

共通化するのは実行・入力束縛・集計・監査への受渡しである。設計内容、業務ケース、ケース数、期待値、Coverageの必要性、境界値・否定系、初期テスト生成、原因分類・修正方針、品質・セキュリティ判断は各Agentが従来どおり生成・判断する。共通helperから業務の正解・既成の試験項目表・人の受入データを渡さない。テストを削除・skipして短縮せず、全実施対象PASS・独立Assurance・Coverage閾値を維持する。

## 実行結果と追跡情報を分ける

`test_foundation.py` は製品ソース・要件/設計/ADDR（存在する工程のみ）・環境/依存・共通設定・共通fixture・試験固有ソース・当該計画を入力として束縛する。単体と結合の試験ディレクトリを分け、相手工程だけの変更を無条件にpytestの無効化へ広げない。

共通fixtureは両方へ反映する。実行中に実際に読んだリポジトリ内の追加ファイルも記録するため、動的import等で相手工程のhelperに依存していれば、その変更も無効化対象となる。Python subprocess等で読む入力は各adapter_sources／fixture_inputs／additional_inputsへ必ず宣言する。宣言で既定の製品・共有入力を削れない。

当該試験と、実際に読んだ依存のソースは注釈も含む全バイトで束縛する。コメントや行位置をデータとして検査するテストもあるため、独自の意味的同値判定で入力変更を無視しない。無関係な相手工程の注釈変更は依存がない限りpytestへ波及させないが、現在の注釈からのトレース表と必要なAssuranceは更新する。既存のID解析・C01〜C12・正本参照方式を変更しない。静的/トレース検査をpytestノードで行う混在スイートは保守的に実実行し、コマンドで行う静的検査も各回実施する。

静的検査と監査の入力は生のソースhashで確認する。相手工程の注釈だけの変更でも、全コード対象の静的検査は再確認が必要になり得る。この場合は有効なpytest結果を保持し、静的コマンド等を今回あらためて実行する。以前のQuality/Security/TraceabilityのPASSを新しい成果物の承認として使わない。

## Agentが準備する実行Adapter

Unit Agentが実装成果物から `.test-private/runtime.json` と専用のPython Adapterを自動作成する。Integration Agentは結合の定義を追加する。テンプレートは `.github/skills/unit-test/templates/test-runtime.example.json`。Unitの時点でIntegrationのコードを先に生成する必要はなく、未到達のroleはstate:PENDINGでよい。準備・疎通確認の不備は既存のTEST_ERROR／ENVIRONMENT_ERRORとして親へ返し、ツール選択のような定型判断をユーザーへ求めない。

各roleには次を宣言する。

- adapter_sources: 準備・疎通確認のPythonソースと、そこから使うhelperの全ソース。
- fixture_inputs: 使用する初期データ定義・schema・fixtureのファイル。業務データと期待値はAgentが要件から作る。
- additional_inputs: subprocess、外部コマンド等で使う上記以外の入力。DBやファイルを外部環境へ逃がして入力検査を回避しない。
- prepare_command／preflight_command: Python実行ファイル、adapter_sources中のPythonファイル、引数という配列。shell文字列で組み立てない。
- environment: 当該環境で必要なテスト設定。秘密値はprivateにとどめる。公開証跡へは内容hashだけを記録する。

prepareは専用DB・データ・時計・利用者状態を必要な範囲で初期化する。preflightはPython/依存、DBの隔離・接続・schema、時計と時差、必要なログイン、ブラウザchannel・起動条件、アプリの正常応答を当該roleに必要な分だけ実測してassertする。単にexit 0だけを返すstubは不可。mockだけの単体試験に不必要なDBやブラウザを要求しない。DB検証は既存のRepository/DAOのコンテナ方針を維持する。

同じ定義から安定して再現できる入力を使い、不要な生成時刻・ランダムIDをruntimeへ追加しない。共有DB・本番データ・本番資格情報を使わず、別工程の実行中データも破壊しない。準備と疎通確認は各正式実行／証跡再検証の直前に共通Runnerが行い、失敗した場合は以前のPASSを引き継がない。

## 共通の試験機構

Runnerがpytest fixture `sdlc_test_support` を提供する。Agentは `.github/test_support.py` の次の機構を利用し、業務のassertは自分で生成する。

- ClockController: アプリ側の検証用時計への明示的なgetter/setter。timezone付き日時を使用し、復元する。製品のdatetimeを無条件に置換しない。
- LoginHandle: 通常フローで日時を変更した後は明示的にrefreshする。期限切れ・ログアウト・認証エラー試験では古い資格情報を維持する。helperが自動的に再ログインして不具合を隠すことはない。
- isolated_state: 準備・後始末を対にし、失敗時もcleanupする。具体的なschema・データはAgentのAdapterで扱う。
- parallel_start: 全workerの準備後にbarrierで開始する。OSのスケジューリングに対する任意の10ms制約等を追加しない。要件で指定された並列数・試行数・同時処理の確認・在庫や数量の整合性assertは維持する。
- wait_ready: 準備完了を条件で待ち、未完了は失敗にする。製品のタイムアウト要件をこの待機に置き換えない。
- http_session／browser_context: 利用者ごとに認証状態を分離し、browser contextを終了時に閉じる。viewport・timezone・channel等は要件どおりにAgentが指定する。
- fixture_rng: fixture内だけの乱数器。製品側の乱数・認証tokenを固定しない。

これらは補助機構であって業務ケースの共通化ではない。INITIALは実行前に固定し、開始snapshotは初回の実際の実行結果を得てから修正前に保存する。失敗・未実行を残し、不足はGAP_FILLで追加する。

## 実行と証跡の再検証

通常は同じ共通Runnerで全実施対象を実行する。

```text
python .github/run_scoped_tests.py --kind unit --spec reports/unit-test/scoped-command-spec.json
python .github/run_scoped_tests.py --kind integration --spec reports/integration-test/scoped-command-spec.json
```

初回、製品・要件・設計判断・共有fixture・当該試験の実行文・環境・依存・計画等が変わった場合はpytestを実行する。Parentは後続工程の変更後、必要に応じ次で影響を確認する。

```text
python .github/test_foundation.py assess --kind unit
python .github/test_foundation.py assess --kind integration
```

当該pytest入力が同じ場合だけ、specの `verify_unchanged:true` で証跡再検証を依頼できる。親Runが同一、初回ではない、前回pytestが全PASS・非skip、24時間以内、raw JUnit hashが一致、入力が同一、今回の準備・preflightがPASSという全条件を要求する。Flaky疑いでは再利用しない。条件不成立なら共通Runnerが実実行へ切り替える。過去の不合格pytestを再利用して合格へ変えない。

静的コマンドは今回あらためて実行する。DASTは前回共通契約で今回も検証する。再利用pytestのJUnitは検証した同じ結果と出典を示し、time=0、result_source=REUSED_VERIFIED、test_executed:falseで実実行と区別する。元のJUnitと実行時間は不変の参照先へ保持し、時間を二重に加算しない。

再検証でも全計画ケースと全実施対象の分母を維持し、全実施対象の有効なPASSが必要である。除外はEXCLUDEDのまま、未実行・失敗・古い証跡は合格にしない。Case ID・要件ID・生成段階・関連ADRの有無・Coverage判定は維持する。これは無関係な変更に対する無効化の適正化であり、失敗対象・関連対象・全実施対象の確認方針を削るものではない。

実行直後のtrace_check --record-test-runは、Runnerが開始時点から束縛した入力・実際のJUnitを検証して記録する。JUnit作成後にソースを変えて現在のhashを後付けしない。legacyな実行版記録を新方式の証拠にせず、新Runで最初から実行する。

## 機械的な証跡・集計とAgentの判断

共通Runnerは `reports/<kind>-test/mechanical-evidence.json` を生成する。case結果・件数・両PASS率・INITIAL/GAP_FILL別集計・要件参照・JUnit件数・Source hashだけを扱う。品質の十分性や不具合原因を判断せず、quality_gateはNOT_EVALUATEDである。

Agentは従来のcriteria_coverage、coverage十分性、環境・DB検証、flaky、原因・修正等の判断を `reports/<kind>-test/<kind>-test-analysis.json` へ記録する。冒頭のmechanical_basisは現在のrun_id・execution_round・scoped-execution.jsonのSHA-256を指定する。自分の判断を書いた後に次で結合する。

```text
python .github/evidence_tools.py assemble --kind unit --analysis reports/unit-test/unit-test-analysis.json
python .github/evidence_tools.py assemble --kind integration --analysis reports/integration-test/integration-test-analysis.json
```

Agentが実行結果・件数・要件参照を上書きすることを拒否する。分析が別Run・別round・別runnerを指す場合も拒否する。既存Validatorは結合後のevidenceを従来どおり検証し、さらに機械部分と判断部分の出典hashを確認する。原因分類はAgentが行い、機械的な件数集計は実際に分類済みの記録に基づいて保持する。誤分類を共通helperが自動的に正解扱いしない。

各正式roundのplan.json・pytest-junit.xml・execution.jsonはexecutions/<run_id>/round-Nへ不変保存する。初回計画・結果の追跡を保ち、失敗を消さず、同じroundを上書きしない。Integrationの初回／完了項目表とその比較は既存snapshot機構をそのまま使う。実行結果の生成元が変わっても、日本語列・実施条件の展開・両PASS率を維持する。

## 監査への受渡し

親はProducer、機械証跡との結合、実行版記録、既存Validatorが揃ってからAssurance前に次を実行する。

```text
python .github/evidence_tools.py packet --scope UNIT_TEST --run-id <親Run ID>
```

scopeは現在の工程またはFULLを指定する。packetは当該条件に存在する正本・関連Producer証跡・Validator結果の全パス/hashと変更一覧を固定する。C0へ設計・ADDRを要求せず、従来型へADDRを要求しない。秘密値・Hidden Acceptanceは入力しない。

親は同じpacket参照（path/sha256/run_id/scope）をQuality/Security/Traceabilityへ渡す。Quality/Securityの報告にはrun_id・audit_scope・input_packetを含め、Validatorが現行入力との一致を検査する。Traceabilityも同じpacketをsource_snapshotへ含め、古いpacketや入力変更をC01で不合格にする。

変更一覧は読取りの案内であり、全文書・全ソースの参照を制限しない。diffだけでレビューを終了したり、初回・最終Assuranceや必要な独立レビューを省略したりしない。正本が変わればpacketを新規revisionとして作り直し、影響ScopeのAssuranceを再実行する。packet生成自体は品質PASSではない。Quality/Security/Traceabilityは他Agentを直接起動せず、親へ結果を返す。

## 評価値と移行

experiment journalへCOMMON_TEST_FOUNDATION_20261217とpolicy hashを固定し、既存Runの途中で方式を変更しない。評価値には単体・結合それぞれの正式検証round数、実pytest実行round数、証跡再検証round数を分けて追加する。工程時間・手戻りの辺・モデル/トークンの元の計測区間と算出法を変えない。新しい比較条件は3環境へ同時適用し、過去Runの時間から後付けで準備・監査時間を差し引かない。

元の要件内容、業務ID、ケース定義、設計成果物、閾値、原因別の修正上限は変更しない。新しい実験コピーで開始し、既存Runの初回snapshotと過去証跡を保管する。


## 原因別件数の生成

Agentがerror-report.jsonの各errorsにclassification、resolved、同一原因のunique_defectまたはdefect_id等を記録した後、`python .github/evidence_tools.py findings --kind integration` で件数を再計算する。件数・原因別内訳・起源別内訳・未解決数と、明示済みIDによる一意不具合数だけを更新し、分類・解決判断・原因グルーピングは変更しない。未分類や解決状態不明を0件へ丸めない。機械的な件数と分類元のhashをevidenceへ引き継ぐ。


## 環境確認の証跡

prepare/preflightはRunnerと同じPython環境を使う。preflight_evidenceはunitが`.test-private/preflight/unit.json`、integrationが`.test-private/preflight/integration.json`に固定する。前回の結果は実行前に除去し、今回のcallbackが新しく書く。callbackは環境変数SDLC_RUN_IDとSDLC_TEST_KINDを引き継ぎ、run_id・kind・status:PASS・checks（各nameとresult:PASS）・空でないruntime_identityを出力する。
checksは実際にassertした確認項目であり、検査せずPASSを並べない。runtime_identityには実測したPython/依存、必要なDB・アプリimage/config、ブラウザ等の安定した識別情報を記録し、生成時刻や一時的なcontainer ID・session IDで毎回変動させない。必要な構成が変われば識別情報も変わり、pytestは再実行される。原文はprivateに保持し、公開証跡には今回の確認のpath/hashと識別情報のhashを残す。
.coverage・coverage.json/xml・junit.xml等の測定出力はソース入力と分ける。試験の一時出力を製品コードの場所へ置かず、reports・private artifacts・pytestのtmp_pathへ保存する。生成出力の更新だけで無関係な試験やDASTを再実行しない。


DAST_FINDING_TRIAGEは前回契約の個別指摘確認であり、正常な工程Assuranceを先取りしない。まだIntegration ValidatorがPASSでなくても、親がraw scanの正確なhashと再現証跡を渡して専用のvalidate-triageを実施できる。通常のAssurance packetとQuality/Security/Traceabilityの完全検査は、修正・証跡再検証・Producer Validator後に別途行う。個別誤検知確認の結果を工程全体のPASSへ流用しない。
