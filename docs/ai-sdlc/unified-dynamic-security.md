# 3環境共通の動的セキュリティ診断

本契約は `.github/dynamic-security-policy.json` がある環境のDYNAMIC_SECURITYに優先適用する。C0の設計・ADDR除外、AI駆動の設計・ADDR、従来型の11設計書・ADDR除外、既存の親子Agent返却・Gate・ID・修正上限を変更しない。性能・耐久・負荷・運用実測の除外も維持する。

## ツールと設定

OWASP ZAPを共通のDocker RepoDigestで固定する。可変stableタグ・独自スキャナ・baselineのみ・API専用の縮小ルールによる代替は認めない。コンテナ内の同梱ルールを自動更新せず、全インストール済みactive rule、MEDIUM強度・MEDIUMしきい値で能動＋受動検査する。診断時のZAP版・add-on・rule inventoryも証跡へ残す。高リスクの未対処指摘0件と既存の独立SecurityReviewを要求する。中・低リスクも保存し、既存基準で評価する。

時間制限を品質合格の条件にしない。watchdogは停止・異常検知用で、期限超過・未完了・通信なしはERRORとする。部分診断をPASSへ変更しない。

公式仕様: https://www.zaproxy.org/docs/api/ 、https://www.zaproxy.org/docs/docker/ 。固定イメージは提供時にローカルで確認したRepoDigestであり、最新版を意味しない。3環境間で変更するときは新しい比較条件・新Runとして同時更新する。

## 対象範囲と要件定義Agent

比較実験の論理対象は既存要件だけから共通の規則で自動生成し、`reports/requirements/dynamic-security-targets.json` へ工程内の成果物として保存する。利用者が追加する要件定義書・共通inputではない。今回のMiniCommerceは全14画面・全24 API操作と各画面の操作／フォーム入力を含む。要件ID・画面IDを維持し、実装上のURL・HTTPメソッド・DBキーを論理IDへ解決する部分だけを各環境のAdapterに任せる。追加の公開入口も発見時に記録して検査し、共通の最低対象を削除しない。

Requirements Agentは通常の要件整合後、実施開始前に次を自動実行する。これは既存の機能一覧・アクター・画面一覧・操作から診断対象を生成する処理で、要件の要求内容やIDを変更せず、要件定義書のファイルも追加しない。初回参照時に一覧が未生成なら共通Helperが自動生成する。対象ID自体が要件に存在しない場合は誤ったプロジェクト入力なのでエラーにし、別の業務実験へMiniCommerceのIDを持ち込まない。

```text
python .github/dynamic_security.py build-targets
```

他の業務実験ではRequirements Agentが同梱の汎用templateを基に、要件から全画面・API操作・入力面・実利用者区分を列挙する。人手の結合試験項目表を要求しない。業務上の新たな判断が不要なURL解決・診断設定・試験データ生成はAgentが行う。

## 実行準備とAdapter契約

Integration Agentは `.github/skills/integration-test/templates/dynamic-security-runtime.example.json` を参照し、Production Codeを変更せず、専用環境に次を自動生成する。

- `.dast-private/runtime.json` とZAP native認証context。秘密値・生リクエスト・contextをGitやreportsへ保存しない。privateディレクトリを除外設定へ追加し、受入用データを使わない。
- Dockerの専用 `--internal` ネットワークと使い捨てアプリ・DB。実際に起動したコンテナ名をcontainersへ宣言する。診断originは同ネットワーク上のホスト名を使い、本番・外部サイトを指定しない。
- 会員・管理者・在庫あり商品・注文・カート明細・有効クーポン等の診断データを独立に用意する。状態を壊すAPIの操作には別のデータ／jobを用意し、他の診断を阻害させない。seed/schemaファイルとAdapter・認証scriptの全ソースをfixture_sources／adapter_sourcesへ宣言する。
- ANONYMOUS／BUYER／ADMINごと、および必要な画面／APIの認証方式ごとにjobを分ける。ログイン済みjobにはZAP nativeの認証・再認証、正のログイン確認、未ログイン判定、enabled userを設定する。固定Cookie/Tokenだけの手動認証は不可。ログアウト等の後にも再認証できることを確認する。
- 各論理対象に、全入力fieldを含む妥当なHTTPリクエストを用意する。画面の全required_surface_idsにはseedsを作る。遷移だけの操作も実遷移先を検査する。単にラベルを書くだけでは入力面を満たしたとしない。CSRF・入力値・データ残数を有効な状態へそろえる。
- 各jobに副作用のないauth_probeを置き、HTTP 200と本人／役割を識別できる本文を検査する。各対象の正常status／固有の本文も検査する。エラー画面以外の400/401/403/404/5xx、ログイン画面への誤遷移、空の診断は合格にしない。

native context内の認証script等のパスは `/private/...`、Hostは専用originと一致させる。context_fileは.dast-privateからの相対パス。認証方式・URL・fixtureを含むprivate設定もhashで束縛する。準備・preflightの失敗はTEST_ERROR／ENVIRONMENT_ERRORとして既存の原因別上限内で修正し、ユーザーへツール選択を求めない。

## 正式実行と再実行

計画の全DYNAMIC_SECURITYケースに `dynamic_security.target_ids` を追加し、ケース集合で全論理対象を網羅する。起源・生成段階・要件・ADR等の既存参照は維持する。scoped specには次を指定する。

```json
{"dast_cases": ["<DYNAMIC_SECURITYのcase_idをすべて列挙>"], "dynamic_security": {"runtime": ".dast-private/runtime.json"}}
```

DYNAMIC_SECURITYをcase_nodesやcase_checksの独自コマンドへ割り当てない。共通Runnerが機能・静的な全実施対象を検査し、それらのPASS後に診断する。未合格なら動的診断はNOT_RUN（BLOCKED理由付き）として分母へ残す。初回round=1を修正前に保存する契約は維持するので、初回項目表にはこのNOT_RUNもそのまま記録する。診断を実施対象外にしたりPASSとしたりしない。

```text
python .github/run_scoped_tests.py --kind integration --spec reports/integration-test/scoped-command-spec.json
```

ネットワーク上の全入口を無制限に再探索する代わりに、全画面・全API操作・全フォームの妥当な要求をZAPへ明示投入する。HTTPメソッド・query・body・roleを保持して全ノードを能動診断し、受動検査のqueue消化も待つ。クローラの省略は検査対象の省略ではなく、対象面を明示列挙する方式への統一である。入力面の不足は独立Quality/SecurityReviewで不合格にし、ケースをGAP_FILLする。

再試験は失敗対象→関連対象→全実施対象の原則を維持する。ただし全実施対象の再検証時、DASTに限り次の全条件を満たせば既存の実診断証跡を検証して再利用する。

1. 同一の親run_id、同一tool/settings/targets、同一のProduction Code・依存lock・構成・認証・Adapter・fixture定義・実稼働コンテナのimage/env/mount/networkであること。追加・削除された入力ファイルも検査する。
2. 実診断が全対象・全jobで完了し、24時間以内であること。raw scanのhashが一致し、未対処の高リスク指摘がないこと。
3. 今回のroundでも全対象の正常応答と認証を新しくpreflightすること。停止・到達不能・認証不成立なら過去PASSを流用しない。
4. 修正後の機能・静的検査がPASSであること。診断由来のFlaky疑い・診断手順の不備を修正した場合はAdapter／fixture定義に反映し、同じ入力として再利用しない。

製品・依存・構成・認証・fixture・診断対象／設定変更、期限超過、初回、有効な完全診断がない場合は全診断を再実行する。新Runでは旧Runを再利用しない。型・注釈等のTest Codeだけの変更、説明・派生Map・集計の変更で診断入力が同一なら再利用できる。単体の実行版hash検査を緩める変更はしない。

## 証跡・PASS率・評価値

`verification.json`、不変のverifications/<run_id>/round-N.json、contract-lock.json、scan raw JSON、input hashes、失敗attemptをreports/integration-test/dynamic-securityへ保存する。rawには全指摘の識別情報・hash、到達status、rule/add-on一覧、能動要求数・完了情報を記録する。個人情報・認証header・応答本文は公開報告に含めない。

scoped-executionの各DASTケースと最終Evidenceは共通verificationのpath/hash、result_source（EXECUTED／REUSED_VERIFIED／NOT_RUN）、diagnosis_executedを引き継ぐ。再利用時に生成するJUnitは「今回の証跡・入力・preflightの検証」を表し、新規の攻撃診断実施とは記録しない。診断時間を複数ケースへ重複計上しない。

全計画PASS率・全実施対象PASS率の分母、EXCLUDEDの扱い、初回／完了snapshotと増減比較を維持する。有効な実診断＋今回の検証がPASSしたケースだけPASSとし、再利用で分母を減らさない。NOT_RUN／ERROR／BLOCKED／期限切れは完了不可。要件→論理target→case→scan→各roundのverification→JUnit→snapshotをトレースし、既存のFR→コード→単体→結合の到達検査も維持する。

`dynamic_security_summary` は正式なverification履歴から、診断実行round数、証跡再利用round数、未実施／異常round数を別々に集計する。所要時間・トークンの測定区間を変更しない。

## 独立検査・誤検知・完了

高リスク指摘を一括IGNOREにしない。SecurityReviewが個別指摘を再現して誤検知と判断した場合だけ、triage.jsonへrun_id・raw_sha256・finding_id・FALSE_POSITIVE理由・再現証跡path/hash・独立SecurityReviewのINTEGRATION_TEST PASS validation path/hashを記録する。スキャン自体を改変せず同じ証跡を再検証する。製品修正なら再診断する。診断未完了や到達不能を誤検知として除外しない。

Integration ValidatorとTraceabilityの共通bundle検査は、source・実稼働環境・raw hash・全対象・再利用preflight・同一Run/roundを確認する。SecurityReviewは検査面・認証・指摘内容も独立確認する。親Orchestratorのみが結果を集約して既存Gateを判定し、自己承認や他Agentの直接起動はしない。

既存のIntegration ValidatorはSecurityReviewより前に動くため、誤検知の個別確認が必要なときは親が当該指摘のSecurityReviewを先に依頼できる。正式な統合Validator→Quality/Security/Traceability→Gateは省略せず再実行する。既存の修正上限を増やさない。


## 個別誤検知確認の実行契約

親はSecurityReviewへ task=DAST_FINDING_TRIAGE として個別指摘の確認を依頼する。この限定作業は通常の工程SecurityReviewを代替せず、未合格のIntegration ValidatorをPASSと仮定しない。
SecurityReviewは元の攻撃要求・応答を `.dast-private/evidence` のprivate-findings JSONで確認し、入力された攻撃文字列と正常対照の両方を再現して証跡JSONを作る。privateの原文・認証情報は公開報告へ転記しない。
再現証跡はfinding_id、original_payload_checked:true、positive_control_passed:true、conclusion:FALSE_POSITIVEと実際の検査手順・結果を含む。単なる未再現や診断未完了を誤検知としない。

SecurityReviewはreports/security-review/dast-triage-report.jsonへ reviewer:SecurityReview、audit_scope:INTEGRATION_TEST、run_id、raw_sha256、false_positives（finding_id、decision:FALSE_POSITIVE、reason、reproduction_evidenceのpath/sha256）を記録し、次を実行して親へ返す。

```text
python .github/dynamic_security.py validate-triage
```

この検証はDYNAMIC_SECURITY_TRIAGEとして個別報告と再現証跡だけを束縛する。正式なSecurityReview全体の合格証明とは区別する。親は共通Runnerで同じ実診断の再検証を行い、その後に通常のIntegration Validator、Quality/Security/Traceability、Gateを実施する。
private/evidenceは生成された診断出力であり、入力fingerprintからのみ除く。native認証contextや実行scriptを同ディレクトリへ置くことは禁止する。その他のprivate入力は内容hashで束縛する。

今回の論理対象は38件（14画面・24 API操作）、画面操作seedは43件、必須の利用者区分別target組合せは54件である。公開画面・公開APIの役割差、およびログアウト・本人照会の管理者経路もこの共通表で検査する。各jobのtargets集合はrequired_rolesを満たすまで省略できない。

jobは利用者区分と対象種別で固定分割する。今回の共通job名は ANONYMOUS-SCREEN、ANONYMOUS-API、BUYER-SCREEN、BUYER-API、ADMIN-SCREEN、ADMIN-API の6件である。各論理対象をrequired_rolesの各jobへ一度ずつ割り当て、環境によってjob数や検査の分割を変えない。認証contextの方式・物理URLだけを実装に合わせて解決する。


## データの再準備と証跡再利用

runtimeにはprepare_command（Python実行ファイル、adapter_sourcesに宣言したPythonソース、その引数）を指定する。共通Runnerは各検証の直前にこのAdapterを自動実行する。Adapterは診断専用DBの診断用データだけを定義済みの状態へ戻し、正常な対象リクエスト・native認証contextを用意する。機能試験のDB・本番・実データは変更しない。
更新・削除・注文・ログアウト等による前回の状態を持ち越さない。操作ごとに独立した診断データを用意し、job間でも干渉させない。ID・資格情報・コンテナ名・volume名は同じ定義から安定して再現し、不要な時刻・ランダム値をruntimeやcontextへ書き込まない。native認証による新しいセッション取得はZAPに任せる。
初期データのレシピ・Adapter・認証方式が同一なら、同じ定義から状態を復元して新しいpreflightを通したうえで再利用できる。データ内容・入力条件の変更を同じ定義として隠さない。レシピ／ソース／runtimeが変われば再診断する。privateのprepareログと原文の診断証跡は.dast-private/evidenceへ保存し、公開報告やGitへ含めない。


共通input ZIPの追加適用は不要である。生成一覧の正本は既存の要件定義書であり、reports内の一覧はその派生成果物である。Agentは一覧のファイル追加をユーザーへ要求しない。既存要件をインプットして要件定義Agentから開始すればよい。
