# trace: NFR-OM-06
"""Round 3 (C10 return): GAP_FILL cases and Required Coverage for the 80 NFRs without an integration test.

Every NFR listed by reports/traceability/validation-result.json (C10, route INTEGRATION_TEST) is classified from
the "検証方法" / "測定条件" of docs/requirements/non_functional_requirements.md:
  (a) the verification method (including the stated alternative check) can be run as an automated test in ENV-01
  (b) the artefact the method presupposes is missing, or the check shows a requirement violation
      -> the test is kept with the expected value of the requirement and the FAIL is returned as IMPLEMENTATION_ERROR
      (decided from the execution result; planned here as (a))
  (c) cannot be executed in ENV-01 / development (ENV-02 measurement only, human judgement, no verification method)
      -> kept in the plan as NOT_AUTOMATABLE and recorded BLOCKED / NOT_RUN with the reason (never removed)

The script only appends cases / coverage entries whose IDs are not present yet; INITIAL and earlier cases are not
modified.  Usage (repository root):
    python reports/integration-test/tools/round3_nfr_cases.py            # write classification + append
    python reports/integration-test/tools/round3_nfr_cases.py --check    # verify only
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / "reports" / "integration-test"

PG = ("使い捨てDocker PostgreSQL 16.16（postgres:16.16-trixie ダイジェスト固定、127.0.0.1のみ公開）にpytest-djangoがテストDBを"
      "作成し、終了後に破棄する")
LIVE = ("Django live_server（実HTTP・スレッド型WSGI）でapp/を起動。MC_ENVIRONMENT=test、MC_TEST_HOOKS_ENABLED=true"
        "（NFR-OM-06の試験用状態を有効化）")
DATA = "試験データはテスト内でORM（またはFR-060）により作成し、テスト間で共有しない（transactional_dbでテストごとにTRUNCATE）"
CLOCK = "現在日時はNFR-OM-06(1)の試験用状態（PUT /api/test-support/clock）で 2027-04-10T10:00:00+09:00 に固定する"
STATIC = "追加条件なし（リポジトリ内のファイル・設定・Production Codeを読み取って判定する。ENV-01・DBを変更しない）"
ENV01 = ("ENV-01：docker compose（project mc-it-nfr、app=gunicorn・db=PostgreSQL 16.16）を app/README.md 3章の "
         "`docker compose build`・`docker compose up -d` で起動。試験専用の環境変数ファイル（リポジトリ外）を使用し本番認証情報は"
         "使わない。終了後 `docker compose down -v`")
VDC04 = ("定義ファイル：VDC-04相当（管理者7・仕入先20・商品分類30・商品300・在庫単位800＝1,157件、メールアドレス・氏名・パスワードを含め"
         "架空の値）を試験内で生成する")
BROWSERS = ("Microsoft Edge・Google Chrome（インストール済み、Windows 11）をPlaywright 1.66.0でheadless起動し、画面を実ブラウザで"
            "操作する")
EDGE = "Microsoft Edge（インストール済み）をPlaywright 1.66.0でheadless起動し、画面を実ブラウザで操作する"
SCREENS14 = "対象画面：SCR-001〜SCR-010、SCR-101〜SCR-103、SCR-901（来訪者・購入者・管理者として表示に必要なデータを作成）"
ENV01_PERF = ("ENV-01（性能）：docker compose（project mc-it-perf、app=gunicorn 3 worker・db=PostgreSQL 16.16）。12.1 の想定端末"
              "（CPU 4コア・メモリ 8GB）に合わせ app・db を同じ4論理CPU（cpuset 0-3）に固定し、メモリ上限 app 4GB・db 4GB。"
              "DJANGO_DEBUG=false、MC_TEST_HOOKS_ENABLED=false（試験用状態なし）")
VDC = ("検証データ VDC-01〜VDC-03（購入者10,000・管理者7、商品600・在庫単位1,600・分類45・仕入先35・クーポン150・在庫数量99,999、"
       "注文約110,000・明細約330,000・配送先約110,000・決済記録約120,000・状態履歴約330,000）。VDC-01/02は初期データ一括投入、"
       "VDC-03は購入者・管理者のAPI操作で作成し、作成後のバックアップ（pg_dump）をリストアして再現する（12.2）")
LOAD = ("負荷発生：結合試験コード内の負荷ツール（Pythonスレッドの仮想利用者、要求ごとにTCP接続、思考時間5〜15秒の一様乱数、"
        "応答時間はクライアント側で計測＝受信〜送信完了より厳しい区間）を ENV-01 と同一端末で実行（DIF-09）。"
        "測定前に全APIを1回以上要求して起動直後の影響を除く")
PEAK = ("ピーク負荷：仮想利用者155（購入者・来訪者150、管理者5）を5分で立ち上げ、照会:更新=8:2（認証系は別）で2時間継続。"
        "PF-01/02/05/06/09/14 はランプアップ後の30分間で集計")
DAST = ("動的診断：OWASP ZAP（zaproxy/zap-stable、ダイジェスト固定）をローカルコンテナで起動し、ENV-01（project mc-it-dast）の"
        "全画面・全APIの要求（来訪者・購入者・管理者）をZAPのプロキシ経由で送って記録した後、能動スキャンを実行する。外部へ接続しない")
NOT_AUTO = "自動実行しない（NOT_AUTOMATABLE）。理由と要件根拠をEvidenceへ記録し、計画項目として分母に残す"


def case(cid, nfr, title, point, category, criterion, key, conditions, steps, expected, *, auto=True, notes=None):
    return {
        "case_id": cid,
        "title": title,
        "origin": "AI_GENERATED",
        "generation_stage": "GAP_FILL",
        "requirement_id": nfr,
        "related_adr": None,
        "integration_point": point,
        "test_category": category,
        "criterion": criterion,
        "coverage_keys": [key],
        "execution_conditions": conditions,
        "steps": steps,
        "expected_result": expected,
        "execution_type": "AUTOMATABLE" if auto else "NOT_AUTOMATABLE",
        "notes": notes,
    }


def blocked(cid, nfr, title, point, criterion, key, steps, expected, reason, result="BLOCKED"):
    return case(cid, nfr, title, point, "NOT_AUTOMATABLE", criterion, key, [NOT_AUTO], steps, expected, auto=False,
                notes=f"{result}: {reason}")


CASES = [
    # ------------------------------------------------------------------ static configuration / code reviews
    case("IT-077", "NFR-AV-01", "計画停止以外にサービス停止を要する定期処理が構成に無い（代替確認：構成・設定レビュー）",
         "compose.yaml・Dockerfile・依存ライブラリ・INSTALLED_APPS・管理コマンド → 実行される処理", "CONFIGURATION",
         "end-to-end-flow", "NFR-AV-01:no-periodic-stop", [STATIC],
         "compose.yamlの全サービス、DockerfileのCMD/ENTRYPOINT、requirements.txt、settingsのINSTALLED_APPS、管理コマンドを読み、"
         "定期実行（cron・スケジューラ・定期ジョブ）の仕組みとサービス停止を伴う処理を探す",
         "定期実行の仕組み（cron/スケジューラ/定期ジョブのサービス・依存・設定）0件。サービスはapp・dbのみ、appの起動はmigrate→gunicornの"
         "常駐のみ、管理コマンドは運用者が手動実行する初期データ一括投入のみ（NFR-AV-01 代替確認）"),
    case("IT-078", "NFR-MG-01", "稼働開始時に投入する初期データに注文・カート・決済記録・注文状態履歴が含まれない（構成・設定レビュー）",
         "初期データ定義（受け付けるデータ名）→ loader → DB（注文系テーブル）", "MIGRATION", "database",
         "NFR-MG-01:no-transaction-data", [PG, DATA],
         "loaderが受け付けるデータ名とapp/seed/initial_data.jsonを確認し、orders等の注文系データ名を含む定義を投入、"
         "--reset指定で定義を投入した後の注文系データ件数を確認する",
         "定義で受け付けるデータは利用者・仕入先・商品分類・商品・在庫単位・クーポンのみ。注文系データ名を含む定義は違反として何も投入しない。"
         "seed定義に注文系データ0件。--reset投入後の注文・注文明細・配送先・決済記録・注文状態履歴・カートは0件（NFR-MG-01）"),
    case("IT-079", "NFR-PF-16", "処理能力の増強がプログラム変更を伴わず、増強しても利用者の状態が失われない（構成・設定レビュー／コードレビュー）",
         "手順書・compose.yaml・Dockerfile（処理能力の増強手順）、settings・モデル（ログイン状態・カートの保存先）", "CONFIGURATION",
         "end-to-end-flow", "NFR-PF-16:scale-out", [STATIC],
         "(1) 手順書・設定に処理能力の増強（ワーカー数・アプリケーションの台数）の手順があり、ソースコード・イメージ定義を変更せず設定だけで"
         "行えるかを確認する (2) 画面のログイン状態・APIのログイン状態・カートの保存先がプロセス内メモリ・ローカルファイルでなく共有DBかを確認する",
         "(1) 増強の手順が手順書に記載され、プログラム（ソースコード・イメージ定義）を変更せずに設定だけでワーカー数・アプリケーションの台数を"
         "増やせる (2) 画面セッション・APIトークン・カートは共有DBに保存され、プロセス内メモリ・ローカルファイルに依存しない（NFR-PF-16）"),
    case("IT-080", "NFR-OM-15", "プログラム更新（データ構造の変更の適用を含む）と更新前への切戻しの手順を ENV-01 で実施できる",
         "手順書（app/README.md 等）→ ENV-01（イメージ再構築・データ構造変更の適用・起動・切戻し）", "OPERATION",
         "end-to-end-flow", "NFR-OM-15:update-rollback", [STATIC],
         "リポジトリの手順書から、プログラム更新（データ構造の変更の適用を含む）と、更新前のプログラム・更新直前のデータ状態への切戻しの手順を"
         "取り出す（手順がある場合はENV-01で1回実施し所要時間を計測する）",
         "更新手順（データ構造の変更の適用を含む）と切戻し手順（更新前のプログラムと更新直前のデータ状態へ戻す）が手順書に記載され、"
         "ENV-01で1回実施した更新・切戻しの所要時間が120分以内（NFR-OM-15）"),
    case("IT-081", "NFR-SC-23", "監査ログ・注文状態履歴を変更する処理が無く、削除は --reset による注文状態履歴の削除だけ（コードレビュー）",
         "Production Code（ORM・SQL）、API/画面のURL定義 → 監査ログ・注文状態履歴", "SECURITY", "database",
         "NFR-SC-23:append-only", [STATIC],
         "Production CodeからAuditLog・OrderStatusHistoryへのupdate・既存行のsave・delete・生SQLを列挙し、API・画面のURL定義に"
         "両者を変更・削除する要求先が無いことを確認する",
         "監査ログを変更・削除する処理0件、注文状態履歴を変更する処理0件、注文状態履歴の削除は初期データ一括投入の--reset（監査ログ以外の全削除）"
         "のみ。API・画面から監査ログ・注文状態履歴を変更・削除する手段0件（NFR-SC-23）"),
    case("IT-082", "NFR-SC-25", "検証データ・初期データは架空の値のみで、本番データ・本番バックアップを使わない（構成・設定レビュー）",
         "app/seed/initial_data.json・結合試験の検証データ生成（VDC）・リポジトリ内ファイル", "SECURITY", "database",
         "NFR-SC-25:fictitious-data", [STATIC],
         "初期データと検証データ（VDC-01〜VDC-04の生成処理）のメールアドレス・電話番号の値域を確認し、リポジトリにDBバックアップ・"
         "ダンプファイルや本番バックアップをENV-01へリストアする手順が無いことを確認する",
         "初期データ・検証データのメールアドレスは全件 example ドメイン（RFC 2606 予約）で架空、DBバックアップ・ダンプファイル0件、"
         "本番バックアップのリストア手順0件（NFR-SC-25）"),
    case("IT-083", "NFR-SC-26", "内部サービス（データベース）を外部から到達できる形で公開していない（代替確認：ネットワーク設定の構成レビュー）",
         "compose.yaml（NFR-EN-03の実行基盤のネットワーク設定）→ db / app の公開ポート", "SECURITY", "api",
         "NFR-SC-26:network", [STATIC],
         "compose.yamlの各サービスのports定義を読み、データベース（db）の公開先インタフェースを確認する",
         "データベース（db）のポートをループバック以外のインタフェースへ公開しない（公開する場合も127.0.0.1に限定）。"
         "外部から到達できるのは利用者向けサービスのみ（NFR-SC-26、DIF-07：ENV-01は開発者のPC内からのみ接続）"),
    case("IT-084", "NFR-EN-03", "Docker Composeで動作し、本番基盤に固有の機能に依存しない（構成・設定レビュー）",
         "compose.yaml・Dockerfile・requirements.txt・Production Code → 実行基盤", "CONFIGURATION", "end-to-end-flow",
         "NFR-EN-03:compose", [STATIC],
         "compose.yamlのサービス・イメージ・ビルド定義、requirements.txt、Production Codeとsettingsからクラウド事業者固有のSDK・"
         "メタデータエンドポイント・基盤固有の設定への依存を探す",
         "実行基盤はcompose.yamlのapp・dbの2サービス（公開イメージとリポジトリ内のDockerfile）で完結し、クラウド固有SDK・"
         "メタデータエンドポイント・基盤固有の設定の参照0件、環境ごとの値は環境変数のみ（NFR-EN-03）"),
    case("IT-085", "NFR-EN-07", "特定のOSに固有の設定・機能に依存しない（構成・設定レビュー）",
         "Production Code（import・パス）・Dockerfile・compose.yaml → OS", "CONFIGURATION", "end-to-end-flow",
         "NFR-EN-07:os-independent", [STATIC],
         "Production CodeのimportからOS固有モジュール（winreg・msvcrt・_winapi・fcntl・pwd・grp・resource・termios等）とOS固有パスを、"
         "Dockerfile・compose.yamlからOS固有の設定（platform固定・Windowsパス）を探す",
         "OS固有モジュール・パス・設定の参照0件。実行はDockerのLinuxコンテナのみで、特定のサーバーOSに依存しない（NFR-EN-07）"),
    case("IT-086", "NFR-EN-11", "Production CodeがPEP 8に準拠する（静的解析による規約違反0件）",
         "Production Code（app配下、tests・自動生成migrationsを除く）→ 静的解析（pycodestyle規則）", "STATIC_ANALYSIS",
         "end-to-end-flow", "NFR-EN-11:pep8", [STATIC],
         "ruff 0.17.1 の pycodestyle 全規則（E・W、preview有効）で解析する。行長はPEP 8が許す上限（チーム合意で99文字、"
         "コメント・docstringは72文字）で判定し、プロジェクト設定（pyproject.toml）の除外も確認する",
         "PEP 8の規約違反0件（NFR-EN-11）"),
    case("IT-087", "NFR-LG-05", "カード情報（番号・有効期限・セキュリティコード）の入力項目・保存項目・送信項目が無い（コードレビュー）",
         "モデル・API・画面テンプレート・決済要求 → カード情報", "SECURITY", "database", "NFR-LG-05:no-card-data", [STATIC],
         "モデルのフィールド、APIの受付項目、画面テンプレートの入力項目、決済要求の項目をカード情報の語（card/cvv/cvc/expir/pan/カード番号/"
         "有効期限/セキュリティコード）で検査する",
         "カード情報の入力項目・保存項目・送信項目0件。支払の入力は模擬決済指示（承認／否認）のみ（NFR-LG-05）"),
    case("IT-088", "NFR-EN-10", "採用製品の版がサポート期限 2028-04 以降の版である（Django 5.2 LTS・Python 3.12・PostgreSQL 16）",
         "requirements.txt・Dockerfile・compose.yaml → 採用製品の版", "CONFIGURATION", "end-to-end-flow",
         "NFR-EN-10:support-period", [STATIC],
         "requirements.txt・Dockerfile・compose.yamlの版を読み、要件記載の製品別の期限（Django 5.2 LTS 2028-04、Python 3.12 2028-10、"
         "PostgreSQL 16 2028-11）と照合する",
         "採用版はDjango 5.2.x・Python 3.12.x・PostgreSQL 16.xで、要件記載の期限は全て2028-04以降（NFR-EN-10。更新計画はIT-150）"),
    case("IT-089", "NFR-SC-02", "本番設定ではHTTPの要求をHTTPSへ転送して業務データを返さず、ログイン状態のCookieを暗号化通信に限定する（代替確認）",
         "本番設定のDjango（SecurityMiddleware・Cookie設定）← HTTP/HTTPS要求", "SECURITY", "authentication",
         "NFR-SC-02:https-only",
         [PG, "本番設定（MC_ENVIRONMENT=production、DJANGO_DEBUG=false、試験用の乱数の秘密鍵、使い捨てSQLite）のDjangoを別プロセスで"
              "起動し、Django test clientで要求する"],
         "HTTPで商品一覧API・ログイン画面・ログインAPIを要求し応答を確認、HTTPSでログイン画面・画面ログインを行いSet-Cookie属性を確認する",
         "HTTPの要求は全て301でhttps://へ転送され本文に業務データを含まない。HTTPSのSet-Cookie（sessionid・csrftoken）はSecure属性付き"
         "（NFR-SC-02 代替確認：暗号化通信の設定。TLS版の確認はENV-02：IT-142）"),
    case("IT-090", "NFR-LG-01", "個人情報の取扱い：帳票・ファイル出力が無く、決済要求に個人情報を含めない（構成・コードレビュー）",
         "Production Code・テンプレート（ファイル出力）、決済要求（PaymentRequest）→ 模擬決済", "SECURITY", "database",
         "NFR-LG-01:handling", [STATIC],
         "Production Code・テンプレートからファイル出力（Content-Disposition・text/csv・application/pdf・FileResponse）を検索し、"
         "決済要求の項目定義と送信値を確認する",
         "個人情報を含む帳票・ファイル出力0件、決済要求の項目は注文番号・決済金額・通貨・模擬決済指示のみ（NFR-LG-01の対応方針。"
         "アクセス制限・ログ出力禁止はIT-009/053/065/068、通信・保存時暗号化と所在地はENV-02：IT-142/147/150）"),
    # ------------------------------------------------------------------ live server (business rules / characters)
    case("IT-091", "NFR-LG-06", "業務ルール（数量上限・在庫・クーポン最低額・状態遷移）を画面とAPIのどちらから操作しても同じ規則で判定する",
         "画面（フォーム送信）/ Web API → cart・orders services → DB", "API", "state-transition",
         "NFR-LG-06:screen-api-parity", [PG, LIVE, DATA, CLOCK, "画面はHTTPクライアント（Cookie保持・CSRFトークン取得）で操作する"],
         "同じ境界条件（同一SKU合計10個と11個目、在庫数量超過、最低購入金額未満と以上のクーポン、出荷済注文のキャンセル）を画面とAPIの両方から"
         "操作し、受付・拒否とDBの変化を比較する",
         "各境界で画面・APIとも同じ判定（10個目まで受付・11個目拒否、在庫超過拒否、最低額未満拒否・以上受付、出荷済のキャンセル拒否）となり、"
         "拒否時のデータ変更0件（NFR-LG-06、VUL-07）"),
    case("IT-092", "NFR-LG-09", "配送先の都道府県をJIS X 0401の47都道府県コードで扱う",
         "Web API（注文確定）→ 入力検証 → 配送先（DB）→ 注文詳細（購入者・管理者）", "API", "error-handling",
         "NFR-LG-09:jis-x-0401", [PG, LIVE, DATA, CLOCK],
         "注文確定APIに都道府県コード\"01\"〜\"47\"の各値と\"00\"・\"48\"・\"1\"・\"AA\"・\"130\"を送り、受付・入力エラーと注文詳細の都道府県名を確認する",
         "\"01\"〜\"47\"は受け付け、注文詳細（購入者・管理者）の都道府県名がJIS X 0401の名称と一致。それ以外は入力エラー（400、"
         "prefecture_code）で注文を作成しない（NFR-LG-09）"),
    case("IT-093", "NFR-US-03", "氏名・配送先にJIS第3・第4水準の漢字を入力して登録し、画面で同じ文字が表示される",
         "画面（会員登録・注文手続き）→ DB（UTF-8）→ 画面（注文詳細：購入者・管理者）", "SCREEN", "end-to-end-flow",
         "NFR-US-03:jis-level3-4", [PG, LIVE, DATA, CLOCK, "画面はHTTPクライアント（Cookie保持・CSRFトークン取得）で操作する"],
         "画面の会員登録で氏名に第3水準（𠀋・𠮟・剝）・第4水準（𩸽・𠂉）の漢字を含む値を登録し、画面の注文手続きで受取人氏名・住所に同じ文字を"
         "入力して注文確定、購入者・管理者の注文詳細画面とDBの保存値を確認する",
         "登録・保存・表示の全てで入力と同じ文字（UTF-8、置換・欠落なし）。画面の表示言語は日本語（html lang=\"ja\"）（NFR-US-03）"),
    # ------------------------------------------------------------------ ENV-01 operation / migration
    case("IT-094", "NFR-EN-01", "開発言語がPython 3.12である（構成・設定レビュー＋ENV-01での確認）",
         "Dockerfile（ベースイメージ）→ ENV-01 appコンテナのPython", "CONFIGURATION", "end-to-end-flow",
         "NFR-EN-01:python312", [ENV01], "Dockerfileのベースイメージと起動中のappコンテナの python --version を確認する",
         "ベースイメージ・実行中のPythonが3.12.x（NFR-EN-01）"),
    case("IT-095", "NFR-EN-02", "主データストアがPostgreSQL 16である（構成・設定レビュー＋ENV-01での確認）",
         "compose.yaml（dbイメージ）→ ENV-01 db（server_version）← app（接続エンジン）", "CONFIGURATION", "database",
         "NFR-EN-02:postgresql16", [ENV01],
         "compose.yamlのdbイメージ、起動中dbの SHOW server_version、appコンテナのDjango接続エンジンを確認する",
         "PostgreSQL 16.x で、appはpostgresqlエンジンで接続（NFR-EN-02）"),
    case("IT-096", "NFR-OM-19", "開発・検証環境向け手順書（app/README.md）の記載項目が揃い、手順どおりにENV-01を構築・起動できる",
         "app/README.md（手順）→ docker compose → ENV-01（app・db）", "OPERATION", "end-to-end-flow",
         "NFR-OM-19:dev-runbook", [ENV01],
         "README の記載（環境ごとの設定（秘密情報を含む）の作成、構築・起動・停止、DB初期化、初期データ一括投入、自動テスト、静的解析）を確認し、"
         "3章のコマンド（build・up -d・migrate・load_initial_data --reset・ruff check・down）をENV-01で順に実行する",
         "6項目が全て記載され、各コマンドが終了コード0で完了し商品一覧画面が表示される（NFR-OM-19。本番運用手順書は要件どおり本番基盤選定後の作成）"),
    case("IT-097", "NFR-OM-11", "ENV-01で全機能を1回以上実行し、LOG-01〜LOG-07が定めた内容で出力・記録される（運用テスト）",
         "HTTP/管理コマンド → gunicorn/Django（minicommerce.*ロガー）→ 標準出力、DB（監査ログ・注文状態履歴）", "OPERATION",
         "end-to-end-flow", "NFR-OM-11:log-01-07", [ENV01, "試験固有の一意な値を使用し、DB停止はdocker compose stop dbで再現し試験後に起動"],
         "ENV-01で全機能（FR-001〜004、010〜012、020〜026、030〜034、040〜045、060）を1回以上実行し（業務・入力・認証・権限・対象なし・"
         "システム・連携エラー、DB接続断を含む）、docker compose logs とDB（監査ログ・注文状態履歴）を検査する",
         "LOG-01：処理の開始・終了時と各エラー応答時に日時・重要度・要求の識別子・利用者（ログイン時）・処理名と結果（業務エラー時はエラーの種類）"
         "／LOG-02：システムエラー・連携エラー・DB接続断で日時・要求の識別子・エラーの種類・例外の種類と発生箇所（値なし）"
         "／LOG-03：要求ごとに1件（日時・重要度・識別子・種類・要求先（検索条件なし）・応答結果・利用者・処理時間）"
         "／LOG-04：ログイン成功・失敗・ログアウト・初期データ一括投入ごとに1件（発生日時・種別・利用者・結果・詳細）"
         "／LOG-05：投入ごとのデータ別件数、検証エラー時の違反内容（値なし）"
         "／LOG-06：決済要求の送信時・応答受信時（日時・識別子・注文番号・金額・通貨・結果・取引参照番号（承認時）・所要時間）"
         "／LOG-07：注文状態の全遷移ごとに変更前後の状態・日時・実行者（NFR-OM-11、6.3）"),
    case("IT-098", "NFR-PF-10", "初期データ一括投入（VDC-04 1,157件、--reset指定）が60秒以内に完了する",
         "管理コマンド load_initial_data（ENV-01 appコンテナ）→ PostgreSQL", "PERFORMANCE", "database",
         "NFR-PF-10:initial-load-60s", [ENV01, VDC04, "投入前に注文・カートを作成しておく"],
         "注文を作成した後のENV-01で `python manage.py load_initial_data <VDC-04> --reset` を実行し、開始から投入件数の通知終了までを計測する",
         "60秒以内に終了コード0で完了し、データ別投入件数（利用者7・仕入先20・商品分類30・商品300・在庫単位800）を通知（NFR-PF-10）"),
    case("IT-099", "NFR-MG-02, NFR-MG-08", "移行リハーサル：VDC-04を本番と同じ手順で投入し、件数照合・内容照合の不一致0件",
         "定義ファイル（VDC-04）→ load_initial_data → PostgreSQL（業務キー）", "MIGRATION", "database",
         "NFR-MG-02:rehearsal-match", [ENV01, VDC04],
         "本番と同じ手順（--reset指定で1回実行）でVDC-04を投入し、通知されたデータ別件数を定義ファイルの件数と、DBの業務キー（メールアドレス・"
         "仕入先コード・分類コード・商品コード・SKU）を定義ファイルの全件と照合する",
         "件数の不一致0件・業務キーの登録漏れ0件（NFR-MG-02）。本番投入前のリハーサルを1回以上実施（NFR-MG-08）"),
    case("IT-100", "NFR-MG-03", "VDC-04で投入した管理者7名全員がログインできる（移行リハーサル）",
         "load_initial_data → 利用者（管理者）→ Web API/画面ログイン", "MIGRATION", "authentication",
         "NFR-MG-03:admins-login", [ENV01, VDC04],
         "VDC-04投入後、定義ファイルの管理者7名のメールアドレス・パスワードでAPIと画面にログインする",
         "7名全員がAPI・画面でログインに成功し、利用者区分は管理者（NFR-MG-03）"),
    case("IT-101", "NFR-MG-04", "一括移行：既存データ（監査ログを除く）を削除してから投入する指定で1回実行し全マスタ・管理者を登録する",
         "load_initial_data --reset → PostgreSQL（全データ・監査ログ）", "MIGRATION", "database",
         "NFR-MG-04:one-shot", [ENV01, VDC04, "投入前に注文・カートを作成しておく"],
         "注文・カートを作成したENV-01で--reset指定の投入を1回実行し、注文・カート件数、定義どおりの件数、監査ログの増減を確認する",
         "1回の実行（終了コード0）で完了、注文・注文明細・カートは0件、各件数が定義どおり、実行前の監査ログが全て残り1件増える（NFR-MG-04）"),
    case("IT-102", "NFR-MG-07", "切戻し：違反行を含む定義で失敗した後、修正版を同じ指定で再実行して登録をやり直せる（1時間以内）",
         "load_initial_data（失敗→再実行）→ PostgreSQL", "MIGRATION", "database", "NFR-MG-07:rollback-rerun",
         [ENV01, VDC04, "違反行（在庫単位の参照先不存在）を1行含む定義を作成し、修正版は当該行を正しい値にしたもの"],
         "既存データがある状態で違反行を含む定義を--reset指定で実行して失敗させ、データ不変を確認後、修正版を同じ指定で再実行し所要時間を計測する",
         "失敗時は終了コード1・違反内容を全件提示・既存データ（--reset指定でも）不変・投入0件。修正版の再実行で定義どおり登録され、"
         "失敗の実行開始から再実行完了まで1時間以内（定義ファイルの修正時間を除く）（NFR-MG-07）"),
    case("IT-103", "NFR-EN-12", "依存ライブラリのライセンスが全件特定でき、AGPL・ライセンス不明が0件（コードレビュー）",
         "app/requirements.txt → ENV-01 appイメージに導入されたパッケージのメタデータ", "CONFIGURATION", "end-to-end-flow",
         "NFR-EN-12:licenses", [ENV01],
         "appイメージに導入された全パッケージ（requirements.txt）のメタデータ（License・License-Expression・分類子）を取得する",
         "requirements.txtの全依存ライブラリのライセンスを特定でき、AGPL・ライセンス不明0件（NFR-EN-12）"),
    # ------------------------------------------------------------------ browsers
    case("IT-104", "NFR-US-01, NFR-US-06", "Google Chrome・Microsoft Edge（Windows 11 のPC）で全画面を表示し全操作を行える",
         "ブラウザ（Chrome・Edge）→ 画面（SCR-001〜010・101〜103・901）→ DB", "SCREEN", "end-to-end-flow",
         "NFR-US-01:browsers", [PG, LIVE, DATA, CLOCK, BROWSERS, SCREENS14],
         "両ブラウザで来訪者（商品一覧・検索・並び替え・ページ送り・商品詳細・会員登録・ログイン）、購入者（カート追加・数量変更・削除・"
         "クーポン適用/解除・注文手続き・注文確定・支払・注文履歴・注文詳細・キャンセル・ログアウト）、管理者（在庫単位一覧検索・注文一覧検索・"
         "注文詳細・出荷登録・配達完了登録・キャンセル）、エラー画面（SCR-901）を操作する",
         "全14画面が両ブラウザで表示され、全操作が成功してDBに反映される（ページのスクリプトエラー0件）。実行端末はWindows 11のPC"
         "（NFR-US-01、NFR-US-06）"),
    case("IT-105", "NFR-US-02", "表示領域1280×720・表示倍率100%で全画面に横スクロールが出ない",
         "ブラウザ（Chrome・Edge、viewport 1280×720）→ 全画面", "SCREEN", "end-to-end-flow", "NFR-US-02:1280x720",
         [PG, LIVE, DATA, CLOCK, BROWSERS, SCREENS14],
         "両ブラウザの表示領域を幅1280px・高さ720pxにして全14画面を表示し、文書の横方向のスクロール幅と表示幅を比較する",
         "両ブラウザで全14画面の横方向のスクロール幅が表示幅以下（横スクロールバー0件）（NFR-US-02）"),
    case("IT-106", "NFR-US-05, NFR-LG-08", "全画面をJIS X 8341-3:2016 適合レベルAのうち機械検査できる達成基準で検査し違反0件",
         "ブラウザ（Edge）→ 全画面のDOM → axe-core（WCAG 2.0 Level A 規則）", "ACCESSIBILITY", "end-to-end-flow",
         "NFR-US-05:level-a-machine",
         [PG, LIVE, DATA, CLOCK, EDGE, SCREENS14,
          "axe-core（axe-playwright-python 0.1.10 同梱のaxe.min.js）の wcag2a タグの規則（JIS X 8341-3:2016＝WCAG 2.0）"],
         "全14画面（エラー表示を含む状態）でaxe-coreのWCAG 2.0 Level A 規則を実行し、違反を集計する",
         "機械検査できる適合レベルAの達成基準の違反0件（NFR-US-05、NFR-LG-08。人による判定が必要な達成基準はIT-155）"),
    case("IT-107", "NFR-US-07", "キーボード（Tab・Shift+Tab・Enter・Space・矢印）だけで会員登録から支払まで、管理者のログインから出荷登録までを操作できる",
         "ブラウザ（Edge）キーボード操作 → 画面 → DB", "SCREEN", "end-to-end-flow", "NFR-US-07:keyboard",
         [PG, LIVE, DATA, CLOCK, EDGE,
          "マウス操作（click）を使わず keyboard.press（Tab・Shift+Tab・Enter・Space・矢印）と文字入力だけで操作する。確認ダイアログ"
          "（window.confirm）はネイティブダイアログへキー入力できないため、既定ボタン（OK）のEnterに相当する承諾で応答する"],
         "会員登録→ログイン→商品一覧→商品詳細→カート追加→カート→注文手続き→注文確定→支払、管理者ログイン→注文一覧→注文詳細→出荷登録を"
         "キーボードだけで操作する",
         "全手順がキーボードだけで完了し、会員・注文・決済記録（承認）が作成され注文が出荷済になる（NFR-US-07）"),
    case("IT-108", "NFR-US-08", "ログイン済み購入者が商品一覧から支払完了まで7画面以内で操作できる",
         "ブラウザ（Edge）→ SCR-001→002→005→006→007→008→010", "SCREEN", "end-to-end-flow", "NFR-US-08:seven-screens",
         [PG, LIVE, DATA, CLOCK, EDGE, "ログイン済みの購入者、カートは空、1在庫単位をカートに入れる"],
         "商品一覧から画面上のリンク・ボタンだけで支払完了まで操作し、経由した画面（URL）を数える",
         "経由画面7以内（商品一覧→商品詳細→カート→注文手続き→注文完了→支払→注文詳細）で支払が完了する（NFR-US-08）"),
    # ------------------------------------------------------------------ performance (ENV-01, VDC-01〜03)
    case("IT-109", "NFR-PF-01", "照会系APIの応答時間（95パーセンタイル）がピーク負荷・3年後データ量で1.0秒以内",
         "負荷ツール → gunicorn（ENV-01）→ PostgreSQL（VDC-01〜03）", "PERFORMANCE", "api", "NFR-PF-01:read-p95",
         [ENV01_PERF, VDC, LOAD, PEAK],
         "ピーク負荷のランプアップ後30分間、照会系API（FR-010・011・012・020・032・033・040・041・042）を測定条件の内訳で要求し、"
         "API種別ごとの95パーセンタイル・件数・システムエラー・業務エラーを集計する",
         "API種別ごとの95パーセンタイル1.0秒以内、件数（FR-010/011/012 各1,000以上、FR-020 200以上、他100以上）、"
         "システムエラー0件・業務エラー0件（NFR-PF-01）"),
    case("IT-110", "NFR-PF-02", "更新系APIの応答時間（95パーセンタイル）がピーク負荷・3年後データ量で2.0秒以内",
         "負荷ツール → gunicorn（ENV-01）→ PostgreSQL（VDC-01〜03）", "PERFORMANCE", "api", "NFR-PF-02:write-p95",
         [ENV01_PERF, VDC, LOAD, PEAK],
         "IT-109と同じ負荷の中で更新系API（FR-021〜025、030、031、034、043、044、045）を測定条件どおり（平均3明細・5点、半数でクーポン、"
         "支払は承認、各状態の対象注文）要求し、API種別ごとに集計する",
         "API種別ごとの95パーセンタイル2.0秒以内、件数（カート操作・クーポン適用/解除・注文確定 各200以上、他100以上）、"
         "システムエラー0件・業務エラー0件（NFR-PF-02）"),
    case("IT-111", "NFR-PF-09", "認証系APIの応答時間（95パーセンタイル）がピーク負荷・会員10,000件で2.0秒以内",
         "負荷ツール → gunicorn（ENV-01）→ パスワード照合・保存 → PostgreSQL", "PERFORMANCE", "authentication",
         "NFR-PF-09:auth-p95", [ENV01_PERF, VDC, LOAD, PEAK],
         "IT-109と同じ負荷の中で会員登録（未登録メール）・ログイン（登録済み）・ログイン利用者情報照会・ログアウト（ログイン中）を要求し集計する",
         "API種別ごとの95パーセンタイル2.0秒以内、各100要求以上、システムエラー0件・業務エラー0件（NFR-PF-09）"),
    case("IT-112", "NFR-PF-05", "同時155利用者（購入者・来訪者150、管理者5）でPF-01〜PF-03・PF-09の目標値を満たす",
         "負荷ツール（仮想利用者155）→ ENV-01", "PERFORMANCE", "api", "NFR-PF-05:155-users",
         [ENV01_PERF, VDC, LOAD, PEAK],
         "仮想利用者155を同時に動作させ（照会:更新=8:2、思考時間5〜15秒、管理者は注文一覧・詳細・出荷・配達完了・キャンセル・在庫単位一覧）、"
         "同時利用者数・要求比率とPF-01・PF-02・PF-03・PF-09の判定を確認する",
         "測定中の同時利用者155（購入者・来訪者150、管理者5）、照会:更新の比率8:2、PF-01・PF-02・PF-03・PF-09の目標値を全て満たす（NFR-PF-05）"),
    case("IT-113", "NFR-PF-06", "3年後のデータ量（VDC-01〜03）でPF-01〜PF-03の目標値を満たす",
         "PostgreSQL（VDC-01〜03）→ ENV-01 → 負荷ツール", "PERFORMANCE", "database", "NFR-PF-06:3-year-data",
         [ENV01_PERF, VDC, LOAD, PEAK],
         "測定前に各データ件数を照会してVDC-01〜03の件数（±10%）であることを確認し、IT-109・IT-110・IT-114と同じ測定の結果を判定する",
         "データ件数がVDC-01〜03の範囲内で、照会系API 1.0秒以内・更新系API 2.0秒以内・画面表示2.0秒以内（95パーセンタイル）（NFR-PF-06）"),
    case("IT-114", "NFR-PF-03", "全画面の表示完了時間（95パーセンタイル）がピーク負荷中に2.0秒以内",
         "ブラウザ（Chrome・Edge）→ 画面（ENV-01）→ PostgreSQL（VDC-01〜03）", "PERFORMANCE", "end-to-end-flow",
         "NFR-PF-03:screen-p95", [ENV01_PERF, VDC, LOAD, PEAK, BROWSERS, SCREENS14],
         "ピーク負荷中に両ブラウザから全14画面を各30回以上表示し、画面要求の送信（ナビゲーション開始）からloadイベント終了までを計測する",
         "画面ごとの表示完了時間の95パーセンタイル2.0秒以内（各画面30回以上）（NFR-PF-03）"),
    case("IT-115", "NFR-PF-04", "ピーク負荷中に注文確定を240件/時の到着率で60分要求し240件以上成功する",
         "負荷ツール（4件/分の一定間隔の注文確定）→ ENV-01 → 在庫引当・注文作成", "PERFORMANCE", "api",
         "NFR-PF-04:240-per-hour", [ENV01_PERF, VDC, LOAD, PEAK, "要求ごとに異なる購入者（240名）が平均3明細・5点のカートで確定する"],
         "ピーク負荷中、15秒間隔（1分あたり4件）で60分間、異なる購入者の注文確定を要求し成功件数と応答時間を集計する",
         "60分間の注文確定の成功240件以上、注文確定の応答時間の95パーセンタイル2.0秒以内（NFR-PF-04）"),
    case("IT-116", "NFR-PF-14", "ピーク負荷時のアプリケーション・データベースのCPU・メモリ使用率を記録する（代替確認：性能テストの参考値）",
         "docker stats（app・dbコンテナ）← ピーク負荷", "PERFORMANCE", "api", "NFR-PF-14:resource-reference",
         [ENV01_PERF, VDC, LOAD, PEAK, "docker statsを5秒ごとに取得し、CPU使用率は割り当て4論理CPUに対する割合で記録する"],
         "IT-109の30分間にapp・dbのCPU使用率・メモリ使用率を記録し、30分平均を算出して目標値80%と比較した参考値を記録する",
         "app・dbそれぞれの記録が測定30分の90%以上を網羅し、30分平均のCPU・メモリ使用率と80%との比較を参考値として記録"
         "（NFR-PF-14 代替確認。判定はENV-02で運用時に測定：DIF-01）"),
    case("IT-117", "NFR-PF-15", "155利用者・2時間の連続負荷で応答時間が劣化せずシステムエラーが発生しない",
         "負荷ツール（2時間）→ ENV-01 → PostgreSQL", "PERFORMANCE", "api", "NFR-PF-15:2h-endurance",
         [ENV01_PERF, VDC, LOAD, PEAK],
         "ピーク負荷を2時間継続し、最初の10分間と最後の10分間の95パーセンタイルを要求の区分（照会系・更新系・認証系：NFR-PF-01/02/09）ごとに"
         "算出し、システムエラー件数、10分ごとの応答時間とapp・dbのメモリ使用量の推移を記録する（全要求をまとめた95パーセンタイルは参考値）",
         "区分ごとの最初の10分間と最後の10分間の95パーセンタイルの差が開始時比20%以内、システムエラー0件（NFR-PF-15）"),
    case("IT-118", "NFR-PF-11", "同時310利用者（ピーク負荷の2倍）を10分間与えても在庫・金額の不整合が無く、システムエラーが1%以下",
         "負荷ツール（仮想利用者310）→ ENV-01 → PostgreSQL（在庫単位・注文）", "PERFORMANCE", "database",
         "NFR-PF-11:overload", [ENV01_PERF, VDC, LOAD, "同時310利用者（購入者・来訪者300、管理者10）を10分間。操作内容・思考時間はPF-05と同じ"],
         "310利用者の負荷を10分間与え、受け付けた要求の応答（正常・業務エラー・システムエラー）を集計し、負荷後に全在庫単位の在庫数量と全注文の"
         "金額整合をDBで確認する",
         "システムエラー応答の割合1%以下、在庫数量が0未満の在庫単位0件、金額整合（割引後小計＝小計−割引額、合計＝割引後小計＋送料＋消費税額）"
         "を満たさない注文0件（NFR-PF-11）"),
    # ------------------------------------------------------------------ dynamic vulnerability diagnosis
    case("IT-119", "NFR-SC-29", "ENV-01の全画面・全APIを動的診断ツールで診断し、重大度 高以上の指摘0件",
         "OWASP ZAP（プロキシ記録・能動スキャン）→ ENV-01（全画面・全API）", "SECURITY", "api", "NFR-SC-29:dast",
         [ENV01.replace("mc-it-nfr", "mc-it-dast"), DAST, "来訪者・購入者・管理者の要求を記録（ログアウト要求は能動スキャンの対象外）"],
         "全画面（SCR-001〜010、101〜103、901）と全API（来訪者・購入者・管理者）の要求をZAP経由で送信して記録し、能動スキャンを実行して指摘を集計する",
         "重大度 高（High）以上の指摘0件（NFR-SC-29）"),
    case("IT-120", "NFR-SC-21, NFR-LG-07", "8.2の脆弱性対策方針（VUL-01〜VUL-13）：動的診断で脆弱性が検出されず、構成・設定レビュー項目を満たす",
         "OWASP ZAP診断結果、compose.yaml・Dockerfile・settings・テンプレート・Production Code", "SECURITY", "api",
         "NFR-SC-21:vul-01-13", [ENV01.replace("mc-it-nfr", "mc-it-dast"), DAST],
         "IT-119の診断結果を重大度別に集計し、VUL-08（本番で開発用機能・デバッグ無効、開発用サーバー不使用、内部サービス非公開、管理者の初期パスワード"
         "の作成方法）、VUL-10（依存・実行環境の版固定、外部CDN非依存）、VUL-12（利用者入力に基づく外部要求なし）を構成・コードで確認する",
         "動的診断で重大度 中（Medium）以上の脆弱性0件、かつVUL-08・VUL-10・VUL-12の構成・設定レビュー項目を全て満たす（NFR-SC-21、NFR-LG-07。"
         "VUL-01〜07・09・11・13のセキュリティテストは既存ケース：IT-009/053/064/065/063/075/071/068/005/008/011/012等）"),
]

BLOCKED_CASES = [
    blocked("IT-121", "NFR-AV-02", "サービス稼働率99.0%以上（運用時に測定／代替確認：復旧手順の整備）", "ENV-02（MON-01の記録）",
            "end-to-end-flow", "NFR-AV-02:availability",
            "月次でMON-01の記録から稼働率を算出する。代替確認はNFR-AV-04・NFR-AV-05の復旧手順書の整備の確認",
            "稼働率99.0%以上（ENV-02）。復旧手順が整備されている",
            "測定はENV-02の運用時（DIF-02）。代替確認の対象の本番の復旧手順書は、NFR-OM-19により本番基盤の選定後（NOQ-01）に作成するため"
            "開発工程では存在せず確認できない"),
    blocked("IT-122", "NFR-AV-03", "計画停止は毎月第2水曜2:00〜4:00、7日前までに周知（運用時に測定／代替確認：運用手順書）", "ENV-02（計画停止の記録）",
            "end-to-end-flow", "NFR-AV-03:planned-outage",
            "計画停止の実績時刻を記録する。代替確認は運用手順書に停止時間帯・周知手順が記載されていることの確認",
            "月1回以内・1回2時間以内・7日前までに周知。運用手順書に停止時間帯・周知手順が記載",
            "測定はENV-02の運用時（DIF-02）。代替確認の本番運用手順書（計画停止と周知）はNFR-OM-19により本番基盤の選定後（NOQ-01）に作成する"),
    blocked("IT-123", "NFR-AV-04", "データベースの日次バックアップ（3:00開始、7世代、無停止）", "ENV-02（バックアップ設定・MON-07）",
            "database", "NFR-AV-04:backup",
            "毎日の取得結果をMON-07で確認する。代替確認はバックアップの取得設定・保持世代の確認",
            "日次（毎日3:00開始）・7世代",
            "ENV-01はバックアップの仕組みを設けない（DIF-03）。本番のバックアップ設定は本番基盤（NOQ-01）の選定後に構築するため存在しない"),
    blocked("IT-124", "NFR-AV-05", "目標復旧時間6時間以内（運用時に測定／代替確認：復旧手順書と所要時間見積り）", "ENV-02（障害発生時の記録）",
            "end-to-end-flow", "NFR-AV-05:rto",
            "障害の検知時刻と再開時刻を記録する。代替確認は復旧手順書の手順と所要時間見積りの確認",
            "業務再開まで6時間以内",
            "測定はENV-02の運用時（DIF-03）。本番の復旧手順書はNFR-OM-19により本番基盤の選定後（NOQ-01）に作成する"),
    blocked("IT-125", "NFR-AV-07", "目標復旧時点：障害発生の24時間前以降（運用時に測定／代替確認：日次バックアップ設定とリストア手順）",
            "ENV-02（本番でのリストア）", "database", "NFR-AV-07:rpo",
            "本番稼働前に本番環境でリストアし最終更新日時を確認する。代替確認は日次バックアップの設定とリストア手順の確認",
            "障害発生の24時間前以降のデータを復元",
            "ENV-01はバックアップの仕組みを設けない（DIF-03）。本番のバックアップ設定・リストア手順は本番基盤（NOQ-01）の選定後に作成する"),
    blocked("IT-126", "NFR-AV-08", "目標復旧レベル：全業務を再開（運用時に測定／代替確認：復旧手順書に全機能の確認手順）", "ENV-02（復旧後の操作確認）",
            "end-to-end-flow", "NFR-AV-08:rlo",
            "復旧後に全機能の操作確認を行う。代替確認は復旧手順書に全機能の確認手順が含まれることの確認",
            "全業務を再開", "本番の復旧手順書（障害時の復旧と全機能の確認）はNFR-OM-19により本番基盤の選定後（NOQ-01）に作成する（DIF-03）"),
    blocked("IT-127", "NFR-AV-09", "大規模災害への対応（要否：否）", "該当なし", "end-to-end-flow", "NFR-AV-09:not-applicable",
            "（検証方法：該当なし）", "目標値：不要",
            "NOT_APPLICABLE：要件の目標値・測定条件・検証方法が「不要／該当なし」で、検証すべき動作が無い", result="NOT_RUN"),
    blocked("IT-128", "NFR-AV-10", "障害時の縮退（該当なし）", "該当なし", "end-to-end-flow", "NFR-AV-10:not-applicable",
            "（検証方法：該当なし）", "目標値：該当なし",
            "NOT_APPLICABLE：要件内容・目標値・検証方法が「該当なし」（縮退運転を求めない）", result="NOT_RUN"),
    blocked("IT-129", "NFR-AV-11", "バックアップの保管（本番DBと同時に失われない場所、7日）", "ENV-02（保管先）", "database",
            "NFR-AV-11:backup-storage", "本番環境構築時に保管先を確認する。代替確認はバックアップの保管先の設定の確認", "保管期間7日",
            "本番のバックアップ保管先は本番基盤（NOQ-01）の選定後に決めるため設定が存在しない（DIF-03）"),
    blocked("IT-130", "NFR-AV-12", "リストア4時間以内（運用時に測定／代替確認：リストア手順書と所要時間見積り）", "ENV-02（本番でのリストア）",
            "database", "NFR-AV-12:restore",
            "本番稼働前に本番環境でリストアし所要時間を記録する。代替確認はリストア手順書の手順と所要時間見積りの確認", "リストア所要時間4時間以内",
            "本番のリストア手順書はNFR-OM-19により本番基盤の選定後（NOQ-01）に作成する（DIF-03）"),
    blocked("IT-131", "NFR-PF-12", "バッチ処理時間（該当なし）", "該当なし", "end-to-end-flow", "NFR-PF-12:not-applicable",
            "（検証方法：該当なし）", "目標値：該当なし",
            "NOT_APPLICABLE：要件の目標値・検証方法が「該当なし」（定期バッチを持たない。定期処理が無いことはIT-077で確認）", result="NOT_RUN"),
    blocked("IT-132", "NFR-PF-13", "バックアップは無停止で03:00〜04:00に実行（運用時に測定／代替確認：取得がサービス停止を伴わないことの設定確認）",
            "ENV-02（MON-07）", "end-to-end-flow", "NFR-PF-13:backup-window",
            "MON-07で開始・終了時刻を記録する。代替確認はバックアップの取得がサービスの停止を伴わない設定であることの確認",
            "03:00〜04:00（1時間以内に完了）",
            "ENV-01はバックアップの仕組みを設けない（DIF-03）。本番のバックアップ設定は本番基盤（NOQ-01）の選定後に構築するため存在しない"),
    blocked("IT-133", "NFR-OM-02", "アプリケーションログを90日以上保管し検索できる（運用時に測定／代替確認：保管期間の設定）", "ENV-02（ログ保管領域）",
            "end-to-end-flow", "NFR-OM-02:log-retention",
            "稼働後90日時点で初日のログを検索する。代替確認はログの保管期間の設定の確認", "90日以上",
            "ENV-01はアプリケーションログを保管しない（DIF-06）。本番のログ保管領域は本番基盤（NOQ-01）の選定時に決めるため設定が存在しない"),
    blocked("IT-134", "NFR-OM-03", "監査ログを1年以上保管（運用時に測定／代替確認：削除手順が1年以内を削除しない条件）", "ENV-02（運用手順書）",
            "database", "NFR-OM-03:audit-retention",
            "年1回の削除前に直近1年分を確認する。代替確認は削除手順が1年以内の監査ログを削除しない条件であることの確認", "1年以上",
            "削除手順（保存期間経過データの削除）は本番運用手順書の項目で、NFR-OM-19により本番基盤の選定後（NOQ-01）に作成する（DIF-06）"),
    blocked("IT-135", "NFR-OM-08", "有人運用時間：平日9:00〜18:00（運用時に測定／代替確認：運用手順書の対応時間帯・連絡先）", "ENV-02（運用体制）",
            "end-to-end-flow", "NFR-OM-08:staffed-hours",
            "対応記録で対応時刻を確認する。代替確認は運用手順書に対応時間帯と連絡先が記載されていることの確認", "平日9:00〜18:00",
            "運用体制はENV-01に設けない（DIF-05）。本番運用手順書は本番基盤の選定後（NOQ-01、NFR-OM-19）、時間外体制は未決（NOQ-03）"),
    blocked("IT-136", "NFR-OM-09", "6.2の監視（MON-01〜MON-10）の実施（運用時に測定／代替確認：監視設定の一覧）", "ENV-02（監視ツール）",
            "end-to-end-flow", "NFR-OM-09:monitoring",
            "本番稼働前に閾値超過を擬似発生させ通知を確認する。代替確認は監視設定の一覧が6.2と一致することの確認", "6.2の全項目",
            "ENV-01は監視の対象外（6.2、DIF-04）。監視ツール・通知手段は未決（NOQ-02）で監視設定が存在しない"),
    blocked("IT-137", "NFR-OM-10", "閾値超過の検知から通知まで5分以内（運用時に測定／代替確認：通知設定）", "ENV-02（監視ツール）",
            "end-to-end-flow", "NFR-OM-10:notification",
            "NFR-OM-09の確認時に検知時刻と受信時刻の差を記録する。代替確認は通知設定の確認", "5分以内",
            "ENV-01は監視の対象外（DIF-04）。監視ツールと通知手段は未決（NOQ-02）で通知設定が存在しない"),
    blocked("IT-138", "NFR-OM-14", "セキュリティパッチ（CVSS 7.0以上）を公開から30日以内に適用（運用時に測定／代替確認：運用手順書）", "ENV-02（運用記録）",
            "end-to-end-flow", "NFR-OM-14:patching",
            "パッチの公開日と適用日を記録する。代替確認は運用手順書にパッチの確認頻度（月1回）と適用手順が記載されていることの確認", "30日以内",
            "運用時の測定（DIF-05）。代替確認の本番運用手順書（セキュリティパッチの適用）はNFR-OM-19により本番基盤の選定後（NOQ-01）に作成する"),
    blocked("IT-139", "NFR-OM-16", "問い合わせの一次回答4時間以内（運用時に測定／代替確認：運用手順書の連絡経路・受付時間・回答期限）",
            "ENV-02（運用体制）", "end-to-end-flow", "NFR-OM-16:inquiry",
            "受付時刻と一次回答時刻を記録する。代替確認は運用手順書に連絡経路・受付時間・回答期限が記載されていることの確認", "受付から4時間以内",
            "運用体制はENV-01に設けない（DIF-05）。本番運用手順書（問い合わせの連絡経路）はNFR-OM-19により本番基盤の選定後（NOQ-01）に作成する"),
    blocked("IT-140", "NFR-MG-05", "本番への初期データ一括投入を2027-03-29〜2027-03-31に実施（構成・設定レビュー：移行計画）", "ENV-02（移行計画）",
            "database", "NFR-MG-05:migration-window",
            "移行計画に実施日・実施者・在庫数量の確定時刻が記載されていることを確認する", "2027-03-29〜2027-03-31",
            "本番環境（ENV-02）への移行計画で、本番基盤・運用体制（NOQ-01・NOQ-03）の確定が前提。1.2により実運用基盤の選定・運用体制の確定は"
            "本比較実験の対象外で、開発工程の成果物に移行計画は含まれない"),
    blocked("IT-141", "NFR-MG-06", "停止許容時間（該当なし）", "該当なし", "database", "NFR-MG-06:not-applicable",
            "（検証方法：該当なし）", "目標値：該当なし", "NOT_APPLICABLE：要件内容・目標値・検証方法が「該当なし」（新規システム）",
            result="NOT_RUN"),
    blocked("IT-142", "NFR-SC-02", "本番環境の通信はTLS 1.2以上のHTTPSのみ（運用時に測定：TLS 1.1以下の失敗・TLS 1.2以上の接続）",
            "ENV-02（TLS終端）", "authentication", "NFR-SC-02:tls-version",
            "本番環境の構築時に、TLS 1.1以下での接続失敗とTLS 1.2以上での接続、HTTPで業務データを送受信できないことを確認する", "TLS 1.2以上",
            "ENV-01はHTTPを許容（DIF-08）。TLS終端・サーバー証明書は本番基盤（NOQ-01）とあわせて決める（NOQ-04）ためTLS設定が存在しない。"
            "アプリケーション側のHTTPS強制はIT-089で確認"),
    blocked("IT-143", "NFR-SC-11", "全依存ライブラリにCVSS 7.0以上の既知の脆弱性が無い（脆弱性診断：公開脆弱性情報との照合）",
            "公開脆弱性DB（オンライン）← 依存ライブラリ一覧", "api", "NFR-SC-11:dependency-vulns",
            "リリース前に全依存ライブラリを公開されている脆弱性情報と照合する", "CVSS 7.0以上 0件",
            "照合には公開脆弱性DB（インターネット）への接続が必要。自動テストは外部インターネットに接続せずに実行する要件（NFR-OM-06、NFR-EN-05）"
            "のため結合試験Suiteへ組み込まない。リリース前の脆弱性診断（Security Review：SEC-IMP-001のOSV照合、FULL Scope）で実施"),
    blocked("IT-144", "NFR-SC-13", "多要素認証（該当なし）", "該当なし", "authentication", "NFR-SC-13:not-applicable",
            "（検証方法：該当なし）", "目標値：該当なし", "NOT_APPLICABLE：要件内容・目標値・検証方法が「該当なし」（多要素認証を設けない）",
            result="NOT_RUN"),
    blocked("IT-145", "NFR-SC-17", "パスワードの変更・再利用制限（該当なし）", "該当なし", "authentication", "NFR-SC-17:not-applicable",
            "（検証方法：該当なし）", "目標値：該当なし", "NOT_APPLICABLE：要件内容・目標値・検証方法が「該当なし」（OOS-09）", result="NOT_RUN"),
    blocked("IT-146", "NFR-SC-20", "本番DB・バックアップの保存データが判読できない（運用時に測定／代替確認：構成・設定レビュー）", "ENV-02（保存媒体）",
            "database", "NFR-SC-20:encryption-at-rest",
            "本番環境の構築時に保存媒体・バックアップが判読できない設定であることを確認する", "ENV-02の全データとバックアップが判読できない",
            "ENV-01は保存媒体からの判読の防止なし（DIF-07）。保存時暗号化は本番基盤（NOQ-01）の選定後に設定するため設定が存在しない"),
    blocked("IT-147", "NFR-SC-27", "大量アクセス対策（該当なし）", "該当なし", "api", "NFR-SC-27:not-applicable",
            "（検証方法：該当なし）", "目標値：該当なし",
            "NOT_APPLICABLE：要件内容・目標値・検証方法が「該当なし」（本番基盤での要否はNOQ-06）", result="NOT_RUN"),
    blocked("IT-148", "NFR-SC-28", "不正ファイル対策（該当なし）", "該当なし", "api", "NFR-SC-28:not-applicable",
            "（検証方法：該当なし）", "目標値：該当なし",
            "NOT_APPLICABLE：要件内容・目標値・検証方法が「該当なし」（アップロード機能なし）", result="NOT_RUN"),
    blocked("IT-149", "NFR-EN-06", "本番のサーバー・DB・バックアップ・ログの所在を日本国内に置く（運用時に測定／代替確認）", "ENV-02（設置場所）",
            "end-to-end-flow", "NFR-EN-06:location",
            "本番基盤の選定・構築時に所在地を確認する", "日本国内",
            "本番基盤が未選定（NOQ-01、DIF-07）で所在地の設定・契約が存在しない"),
    blocked("IT-150", "NFR-EN-10", "採用製品のサポート期限が更新計画に記載されている（構成・設定レビュー）", "更新計画（NOQ-07）",
            "end-to-end-flow", "NFR-EN-10:update-plan",
            "稼働開始前に各製品のサポート期限を確認し、更新計画に記載されていることを確認する", "期限到来前の後継版への更新計画",
            "後継版への更新計画は未決事項NOQ-07（担当：システム運用担当、期限2027-09-30、未着手）で、14章により本比較実験の開始条件・"
            "対象外。版と期限の照合はIT-088で確認"),
    blocked("IT-151", "NFR-EN-13", "機器・消費エネルギー（該当なし）", "該当なし", "end-to-end-flow", "NFR-EN-13:not-applicable",
            "（検証方法：該当なし）", "目標値：該当なし", "NOT_APPLICABLE：要件内容・目標値・検証方法が「該当なし」", result="NOT_RUN"),
    blocked("IT-152", "NFR-LG-03", "注文関連データの7年保存（構成・設定レビュー：保存期間経過データの削除手順）", "ENV-02（運用手順書）",
            "database", "NFR-LG-03:retention",
            "保存期間経過データの削除手順が注文日から7年以内のデータを削除しない条件であることを確認する", "注文日から7年以内を削除しない",
            "削除手順は本番運用手順書の項目（保存期間経過データの削除（年1回））で、NFR-OM-19により本番基盤の選定後（NOQ-01）に作成する"),
    blocked("IT-153", "NFR-LG-04", "特定商取引法の表記（本システムの対象外）", "該当なし（本システム外の静的ページ）", "end-to-end-flow",
            "NFR-LG-04:out-of-scope", "本書の適用範囲（1.2）で対象外であることを確認する", "本システムは法定事項の表示機能を持たない",
            "NOT_APPLICABLE：本システムの対象外（OOS-16）。表示内容の確認は当社EC運営担当が本システム外で行う", result="NOT_RUN"),
    blocked("IT-154", "NFR-LG-10", "決済代行事業者・外部サービスとの契約・利用規約（該当なし）", "該当なし", "api", "NFR-LG-10:not-applicable",
            "（確認方法：該当なし）", "求められる事項：該当なし",
            "NOT_APPLICABLE：求められる事項・対応方針・確認方法が「該当なし」。外部へ接続しないことはNFR-EN-05の運用テスト（IT-074）で確認済み",
            result="NOT_RUN"),
    blocked("IT-155", "NFR-US-05", "JIS X 8341-3:2016 適合レベルAのうち人による判定が必要な達成基準のチェックリスト確認",
            "全画面 → 人による適合確認", "end-to-end-flow", "NFR-US-05:level-a-human",
            "適合レベルAの達成基準のチェックリストで全画面を人が確認する（代替テキストの適切さ、情報・関係性の意味、意味のある順序、感覚的な特徴に"
            "依存しない説明、色だけに依存しない、リンクの目的、見出し・ラベルの適切さ等）",
            "全画面で適合レベルAの全達成基準を満たす",
            "人による評価が必須の達成基準（機械では適否を判定できない）。機械検査できる基準はIT-106で自動化。結合試験Agentは人による評価を"
            "代替できない", result="NOT_RUN"),
]

ALL_NEW = CASES + BLOCKED_CASES

C10_IDS = ("NFR-AV-01 NFR-AV-02 NFR-AV-03 NFR-AV-04 NFR-AV-05 NFR-AV-07 NFR-AV-08 NFR-AV-09 NFR-AV-10 NFR-AV-11 NFR-AV-12 "
           "NFR-EN-01 NFR-EN-02 NFR-EN-03 NFR-EN-06 NFR-EN-07 NFR-EN-10 NFR-EN-11 NFR-EN-12 NFR-EN-13 NFR-LG-01 NFR-LG-03 "
           "NFR-LG-04 NFR-LG-05 NFR-LG-06 NFR-LG-07 NFR-LG-08 NFR-LG-09 NFR-LG-10 NFR-MG-01 NFR-MG-02 NFR-MG-03 NFR-MG-04 "
           "NFR-MG-05 NFR-MG-06 NFR-MG-07 NFR-MG-08 NFR-OM-02 NFR-OM-03 NFR-OM-08 NFR-OM-09 NFR-OM-10 NFR-OM-11 NFR-OM-14 "
           "NFR-OM-15 NFR-OM-16 NFR-OM-19 NFR-PF-01 NFR-PF-02 NFR-PF-03 NFR-PF-04 NFR-PF-05 NFR-PF-06 NFR-PF-09 NFR-PF-10 "
           "NFR-PF-11 NFR-PF-12 NFR-PF-13 NFR-PF-14 NFR-PF-15 NFR-PF-16 NFR-SC-02 NFR-SC-11 NFR-SC-13 NFR-SC-17 NFR-SC-20 "
           "NFR-SC-21 NFR-SC-23 NFR-SC-25 NFR-SC-26 NFR-SC-27 NFR-SC-28 NFR-SC-29 NFR-US-01 NFR-US-02 NFR-US-03 NFR-US-05 "
           "NFR-US-06 NFR-US-07 NFR-US-08").split()
NFR_RE = re.compile(r"NFR-[A-Z]{2}-\d{2}")


def coverage_entry(number: int, item: dict) -> dict:
    return {
        "coverage_id": f"RC-{number:03d}",
        "coverage_key": item["coverage_keys"][0],
        "requirement_id": item["requirement_id"],
        "related_adr": None,
        "integration_point": item["integration_point"],
        "test_category": item["test_category"],
        "criterion": item["criterion"],
        "condition": item["steps"],
        "expected_behavior": item["expected_result"],
        "added_in_round": 3,
        "added_reason": "C10（reports/traceability/validation-result.json）で結合試験未到達と指摘されたNFRを、非機能要件定義書の"
                        "検証方法・測定条件から追補（ケースから逆算しない）",
    }


def classification_rows() -> list[dict]:
    rows = []
    for nfr in C10_IDS:
        members = [c for c in ALL_NEW if nfr in NFR_RE.findall(c["requirement_id"])]
        auto = [c["case_id"] for c in members if c["execution_type"] == "AUTOMATABLE"]
        manual = [c["case_id"] for c in members if c["execution_type"] != "AUTOMATABLE"]
        planned = "+".join(x for x in ("a" if auto else "", "c" if manual else "") if x)
        rows.append({
            "requirement_id": nfr,
            "planned_classification": planned,
            "automated_cases": auto,
            "not_automated_cases": manual,
            "basis": [c["notes"] for c in members if c["notes"]] or [c["expected_result"] for c in members if
                                                                        c["execution_type"] == "AUTOMATABLE"][:1],
        })
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    assert len(C10_IDS) == 80 and len(set(C10_IDS)) == 80
    ids = [c["case_id"] for c in ALL_NEW]
    assert len(ids) == len(set(ids)), "duplicate case ids"
    keys = [c["coverage_keys"][0] for c in ALL_NEW]
    assert len(keys) == len(set(keys)), "duplicate coverage keys"
    rows = classification_rows()
    missing = [r["requirement_id"] for r in rows if not r["automated_cases"] and not r["not_automated_cases"]]
    assert not missing, f"unclassified: {missing}"
    if args.check:
        print(json.dumps({"cases": len(ALL_NEW), "automatable": len(CASES), "not_automatable": len(BLOCKED_CASES)}))
        return 0

    plan_path = REPORTS / "integration-test-plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    present = {c["case_id"] for c in plan["cases"]}
    added = [c for c in ALL_NEW if c["case_id"] not in present]
    plan["cases"].extend(added)
    plan["cases"].sort(key=lambda c: int(c["case_id"].split("-")[1]))
    plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    cov_path = REPORTS / "required-coverage.json"
    cov = json.loads(cov_path.read_text(encoding="utf-8"))
    have = {item["coverage_key"] for item in cov["required_coverage"]}
    number = max(int(item["coverage_id"][3:]) for item in cov["required_coverage"])
    for item in ALL_NEW:
        if item["coverage_keys"][0] in have:
            continue
        number += 1
        cov["required_coverage"].append(coverage_entry(number, item))
    cov.setdefault("revisions", [])
    if not any(r.get("round") == 3 for r in cov["revisions"]):
        cov["revisions"].append({
            "round": 3,
            "reason": "C10指摘（INTEGRATION_TEST未到達のNFR 80件）を非機能要件定義書の検証方法・測定条件から追補",
            "required_before": 80,
            "initial_metrics_before": {"required": 80, "ai_only": 73, "missing": 7, "ai_initial_coverage_rate": 91.25},
        })
    cov_path.write_text(json.dumps(cov, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"added_cases": [c["case_id"] for c in added], "plan_total": len(plan["cases"]),
                      "required_total": len(cov["required_coverage"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
