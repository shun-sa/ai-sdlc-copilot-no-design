# trace: NFR-OM-06
"""Round 8 plan change (AUTOMATION_BLOCKED repair, cycle 2).

* IT-143 (NFR-SC-11): BLOCKED -> automated with a network execution condition.
* IT-131/144/145/147/148/153/154: NOT_RUN -> automated checks of the behaviour stated in the requirement text.
* IT-156〜IT-159: GAP_FILL cases for the parts of NFR-US-05 / NFR-AV-08 / NFR-MG-05 / NFR-OM-03・NFR-LG-03 that can
  be observed on ENV-01 (the original cases keep the ENV-02 / human parts).
* NOT_RUN / BLOCKED cases that stay: notes rewritten with the round-8 re-check and the dependency.

Required Coverage: the rows of the converted cases are re-derived from the requirement text (key unchanged) and the
split ENV-01 parts get new rows (derived from the requirement text and DIF table, not from the cases).
The definitions before the change are written to analysis/round-8-plan-changes.json.  Idempotent.

Usage (repository root):  python reports/integration-test/tools/round8_scope_cases.py
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / "reports" / "integration-test"
PLAN = REPORTS / "integration-test-plan.json"
RC = REPORTS / "required-coverage.json"
CHANGES = REPORTS / "analysis" / "round-8-plan-changes.json"

ENV_SCOPE = ("ENV-01：docker compose（project mc-it-scope、app=gunicorn・db=PostgreSQL 16.16）を `docker compose build`・"
             "`docker compose up -d` で起動。試験専用の環境変数ファイル（リポジトリ外）を使用し本番認証情報は使わない。"
             "終了後 `docker compose down -v`")
SEED = ("初期データは seed/initial_data.json を初期データ一括投入（--reset）で投入する。現在日時は NFR-OM-06(1) の試験用状態"
        "（PUT /api/test-support/clock）で 2027-04-10T10:00:00+09:00 に固定する（ケースで指定した時点へ変更する場合を除く）")
LIVE = [
    "使い捨てDocker PostgreSQL 16.16（postgres:16.16-trixie ダイジェスト固定、127.0.0.1のみ公開）にpytest-djangoがテストDBを作成し、終了後に破棄する",
    "Django live_server（実HTTP・スレッド型WSGI）でapp/を起動。MC_ENVIRONMENT=test、MC_TEST_HOOKS_ENABLED=true（NFR-OM-06の試験用状態を有効化）",
    "試験データはテスト内でORM（またはFR-060）により作成し、テスト間で共有しない（transactional_dbでテストごとにTRUNCATE）",
    "現在日時はNFR-OM-06(1)の試験用状態（PUT /api/test-support/clock）で 2027-04-10T10:00:00+09:00 に固定する",
    "Microsoft Edge（インストール済み）をPlaywright 1.66.0でheadless起動し、画面を実ブラウザのキーボード操作・入力操作で操作する",
    "対象画面：SCR-001〜SCR-010、SCR-101〜SCR-103、SCR-901 と SCR-003・SCR-006 の入力エラーの状態（計16状態。来訪者・購入者・管理者として表示に必要なデータを作成）",
]

CONVERTED = {
    "IT-143": {
        "integration_point": "app/requirements.txt の == 固定版全件 ＋ アプリケーションのイメージ（ENV-01）に導入済みの全パッケージ（pip を含む）→ 公開脆弱性DB OSV（https://api.osv.dev、オンライン）",
        "test_category": "SECURITY",
        "execution_conditions": [
            "ネットワーク：インターネット（https://api.osv.dev）への接続が必要。run_integration.py に --online-checks を指定した実行でだけ実施する（未指定の実行では理由付きで SKIPPED。NFR-OM-06：自動テストはインターネットに接続せずに実行できること）",
            "送信する情報はパッケージ名・版・エコシステム（PyPI）と、該当した脆弱性のIDだけ。秘密情報・ソースコード・データは送らない",
            ENV_SCOPE + "。イメージ（app/Dockerfile）で `python -m pip list --format=json` を実行し、導入済みの全パッケージと版を取得する",
            "照合対象：app/requirements.txt の == 固定版の全件（環境マーカー付きの Windows 専用を含む）とイメージの導入済みパッケージ（pip を含む）の和集合",
            "重大度：OSV の各脆弱性の CVSS v3 ベクトルから基本値を算出（CVSS v3.1 仕様）。CVSS v3 が無い場合は GitHub Advisory の重大度区分（HIGH・CRITICAL＝7.0以上）、それも無い場合は別名（GHSA）の記録を参照。判定できない脆弱性は不合格として扱う",
            "照会日時（UTC・JST）・照会先・照合件数・結果を成果物 vulnerability/it-143-osv.json に記録する",
        ],
        "steps": "全依存ライブラリ（固定版全件とイメージの導入済みパッケージ）の名前と版を OSV の照会API（querybatch）で公開脆弱性情報と照合し、該当した脆弱性の詳細（/v1/vulns/<id>）から CVSS 基本値を求める",
        "expected_result": "CVSS 7.0以上 0件（NFR-SC-11。重大度を判定できない該当も0件）",
        "execution_type": "AUTOMATABLE",
        "notes": "execution_round 8：round 7 まで BLOCKED（オフラインの自動テストに入れられない）。要件の検証方法『リリース前に全依存ライブラリを公開されている脆弱性情報と照合する』を、ネットワークを要する実施条件付きの自動実行へ変更（期待結果は不変）",
    },
    "IT-131": {
        "title": "定期的に実行するバッチ処理を持たない（未払い注文の自動キャンセル・保存期間経過データの自動削除が起きない）",
        "integration_point": "ENV-01（app・db コンテナのプロセス、DB の注文関連データ・監査ログ）← 現在日時（NFR-OM-06(1)）・アプリケーションの再起動",
        "test_category": "OPERATION",
        "execution_conditions": [
            ENV_SCOPE,
            SEED,
            "現在日時を注文の8年後（2035-04-11T10:00:00+09:00）へ進めてアプリケーションを再起動し、130秒間（分の境界を2回含む）観測する。プロセスは10秒ごとに docker top で採取する",
        ],
        "steps": "未払い（注文受付）の注文と支払済の注文、ログイン・ログアウトの監査ログを作成し、現在日時を8年後へ進めて再起動した後、130秒間 app・db のプロセスを採取し、観測前後の注文・注文明細・配送先・決済記録・注文状態履歴・監査ログと PostgreSQL の拡張（pg_extension）を比較する",
        "expected_result": "app のプロセスは gunicorn だけ、db のプロセスは PostgreSQL だけで、定期実行の仕組み（cron・スケジューラ・pg_cron）0件。観測の前後で未払いの注文は注文受付、支払済の注文は支払済のままで、保存期間を経過したものを含む全データが不変（NFR-PF-12 根拠：本システムは定期的に実行するバッチ処理を持たない。未払い注文の自動キャンセル・保存期間経過データの自動削除は本リリースの対象外）",
        "execution_type": "AUTOMATABLE",
        "notes": "execution_round 8：round 7 まで NOT_RUN（目標値・検証方法 該当なし）。根拠欄が観測できる制約（定期的に実行するバッチ処理を持たない）を定めているため、ENV-01 で確認する自動テストへ変更",
    },
    "IT-144": {
        "title": "多要素認証を設けない（メールアドレスとパスワードだけで認証が完了する）",
        "integration_point": "Web API（POST /api/auth/login）・画面（SCR-004）→ 認証 → 保護された API・画面、URL 構成（ENV-01）",
        "test_category": "SECURITY",
        "execution_conditions": [ENV_SCOPE, SEED],
        "steps": "初期データの購入者・管理者として API と画面からメールアドレス・パスワードを送信し、応答・遷移先・ログイン画面の入力項目・URL 構成（Django の URL 定義）を確認する",
        "expected_result": "API はログイン状態（トークン）を返し保護された API（/api/auth/me、/api/admin/orders）を利用でき、画面はログイン後の画面へ直接遷移する。2要素目（ワンタイムコード・認証コード等）の要求・入力項目・URL 0件（NFR-SC-13 根拠：多要素認証を設けない）",
        "execution_type": "AUTOMATABLE",
        "notes": "execution_round 8：round 7 まで NOT_RUN（目標値・検証方法 該当なし）。根拠欄の『多要素認証を設けない』を ENV-01 で確認する自動テストへ変更",
    },
    "IT-145": {
        "title": "パスワードの変更・再設定の機能を持たず、有効期限・初期パスワードの変更強制を設けない",
        "integration_point": "URL 構成・全画面（SCR-001〜010・101〜103・901）・ログイン（API/画面）← 現在日時（NFR-OM-06(1)）（ENV-01）",
        "test_category": "SECURITY",
        "execution_conditions": [
            ENV_SCOPE,
            SEED,
            "ログインの時点：2027-04-10T10:00:00+09:00 と想定運用期間の終わり 2032-03-31T23:00:00+09:00。対象は初期データの管理者（初期パスワード）と会員登録した購入者",
        ],
        "steps": "URL 構成と全画面の表示内容からパスワードの変更・再設定の機能を探し、管理者（初期パスワード）と購入者で両時点に API・画面からログインする",
        "expected_result": "パスワードの変更・再設定の URL・画面の案内 0件。両時点とも同じパスワードでログインでき（API 200、画面は通常のログイン後の画面へ遷移）、パスワード変更への誘導なし（NFR-SC-17 根拠：変更・再設定の機能は対象外（OOS-09）、有効期限・再利用禁止世代・初期パスワードの変更強制を設けない）",
        "execution_type": "AUTOMATABLE",
        "notes": "execution_round 8：round 7 まで NOT_RUN（目標値・検証方法 該当なし）。根拠欄の制約を ENV-01 で確認する自動テストへ変更",
    },
    "IT-147": {
        "title": "送信元単位の要求数の制限を行わない（ログイン試行回数の制限も行わない）",
        "integration_point": "同一送信元（127.0.0.1）→ Web API・画面（ENV-01、gunicorn）",
        "test_category": "SECURITY",
        "execution_conditions": [
            ENV_SCOPE,
            SEED,
            "同一の送信元から14並列で計420要求（商品一覧検索 API 300・商品一覧画面 120）を連続送信する。ログインは誤ったパスワードで API 30回・画面 10回の後に正しいパスワードで送信する",
        ],
        "steps": "同一送信元から連続要求を送り応答を集計し、誤ったパスワードでのログインを繰り返した後に正しいパスワードでログインする",
        "expected_result": "全要求が通常の応答（200、Retry-After なし、429・503 なし）。誤ったパスワードの API ログインは毎回 認証エラー（401）で、その後正しいパスワードでログインできる（API 200、画面 302）（NFR-SC-27 根拠：送信元単位のリクエスト数の制限を行わない。ログイン試行回数の制限も対象外：OOS-11）",
        "execution_type": "AUTOMATABLE",
        "notes": "execution_round 8：round 7 まで NOT_RUN（目標値・検証方法 該当なし）。根拠欄の『送信元単位のリクエスト数の制限を行わない』を ENV-01 で確認する自動テストへ変更",
    },
    "IT-148": {
        "title": "画面・API にファイルをアップロードする機能が無い",
        "integration_point": "全画面（SCR-001〜010・101〜103・901）・本文を受け付ける全 Web API・データモデル → DB・ファイル（ENV-01）",
        "test_category": "SECURITY",
        "execution_conditions": [
            ENV_SCOPE,
            SEED,
            "ファイル部分（内容とファイル名に乱数の目印を含む）を持つ multipart/form-data を、本文を受け付ける全 Web API（11種）へ送信する",
        ],
        "steps": "全画面の HTML のファイル入力欄・multipart フォーム、データモデルのファイル項目を確認し、全 Web API へファイル付きの要求を送った後、DB の全データ（pg_dump）とアプリケーションのファイル（/app・/tmp・/home）に目印が無いことを確認する",
        "expected_result": "ファイル入力欄・multipart フォーム 0件、データモデルのファイル項目 0件、送ったファイルの内容が DB・ファイルのどこにも保存されない（NFR-SC-28 根拠：画面・API にファイルをアップロードする機能が無い）",
        "execution_type": "AUTOMATABLE",
        "notes": "execution_round 8：round 7 まで NOT_RUN（目標値・検証方法 該当なし）。根拠欄の『ファイルをアップロードする機能が無い』を ENV-01 で確認する自動テストへ変更",
    },
    "IT-153": {
        "title": "本システムは特定商取引法の法定事項の表示機能を持たない（本書の適用範囲で対象外）",
        "integration_point": "非機能要件定義書 1.2・全画面（SCR-001〜010・101〜103・901）・URL 構成（ENV-01）",
        "test_category": "SCREEN",
        "execution_conditions": [ENV_SCOPE, SEED],
        "steps": "本書の適用範囲（1.2）の対象外に OOS-16 が記載されていることを確認し、全画面の表示内容・リンク先と URL 構成から法定事項（特定商取引法に基づく表記）の表示機能を探す",
        "expected_result": "1.2 の対象外に「特定商取引法に基づく表記」の静的ページ（OOS-16）が記載され、全画面・URL に法定事項の表示・リンク 0件（NFR-LG-04 対応方針：本システムは法定事項の表示機能を持たない。表示内容の確認は本システム外）",
        "execution_type": "AUTOMATABLE",
        "notes": "execution_round 8：round 7 まで NOT_RUN（本システムの対象外）。対応方針の『本システムは法定事項の表示機能を持たない』と確認方法（1.2 で対象外であること）を ENV-01・要件定義書で確認する自動テストへ変更",
    },
    "IT-154": {
        "title": "実在の決済サービス・外部サービスと接続せずに支払が完了する（外部への経路が無い ENV-01）",
        "integration_point": "API の支払 → 決済サービス（本システム内の模擬機能 payments.mock.MockPaymentGateway）→ 決済記録・LOG-06（ENV-01、外部へ接続できないネットワーク）",
        "test_category": "API",
        "execution_conditions": [
            "ENV-01：docker compose（project mc-it-offline、app=gunicorn・db=PostgreSQL 16.16）。既定のネットワークを internal（外部への経路・既定経路なし）とし app のポート公開を外した構成で起動する。要求は app コンテナ内から 127.0.0.1:8000 へ送る。試験専用の環境変数ファイル（リポジトリ外）を使用し、終了後 `docker compose down -v`",
            SEED,
        ],
        "steps": "外部への経路が無いこと（internal ネットワーク、既定経路なし）を確認した後、初期データの購入者で注文を確定し、支払（否認→承認）を行い、注文・決済記録・外部連携ログ（LOG-06）と決済サービスの設定を確認する",
        "expected_result": "外部へ接続できない状態で否認（409）・承認（200、支払済）とも応答し、決済記録は否認・承認（取引参照番号あり）の順に作成され、LOG-06 の応答受信は否認・承認。決済サービスの設定は本システム内の模擬機能（NFR-LG-10：本リリースは実在の決済サービス・外部サービスと契約・接続しない。外部への接続が無いことは NFR-EN-05 の運用テスト（IT-074）でも確認）",
        "execution_type": "AUTOMATABLE",
        "notes": "execution_round 8：round 7 まで NOT_RUN（確認方法 該当なし）。求められる事項の『実在の決済サービス・外部サービスと契約・接続しない』のうち接続しないことを、外部への経路が無い ENV-01 で確認する自動テストへ変更",
    },
}

NEW_CASES = [
    {
        "case_id": "IT-156",
        "title": "全画面の JIS X 8341-3:2016 適合レベルA のうち、ブラウザ操作で機械的に判定できる達成基準（2.1.2・3.2.1・3.2.2・2.2.2/2.3.1・2.4.3 の正の tabindex）",
        "requirement_id": "NFR-US-05",
        "integration_point": "ブラウザ（Edge）のキーボード操作・入力操作 → 全画面（SCR-001〜010・101〜103・901、入力エラーの状態を含む）",
        "test_category": "ACCESSIBILITY",
        "criterion": "end-to-end-flow",
        "coverage_keys": ["NFR-US-05:level-a-operation"],
        "execution_conditions": LIVE + [
            "判定方法：キーボードトラップは、同じ要素が10回以上連続してフォーカスを保持する、またはフォーカスが画面の外（または先頭）へ移動しない場合（日付入力は欄内の年・月・日でフォーカスを保持する）。状況の変化は画面遷移・新しいウィンドウ・ダイアログ・URL の変化",
        ],
        "steps": "全16状態で、Tab・Shift+Tab だけでフォーカスを移動し（2.1.2）、フォーカス移動中に状況の変化が起きないこと（3.2.1）、各入力欄・選択肢・チェックを1つずつ変更して状況の変化が起きないこと（3.2.2）、5秒を超えて動く・点滅する表示（2.2.2・2.3.1）と正の tabindex（2.4.3）が無いことを確認する",
        "expected_result": "全画面で違反0件：キーボードトラップ0件、フォーカス・入力の変更による画面遷移・新しいウィンドウ・ダイアログ0件、5秒を超えるアニメーション・marquee/blink/video/自動再生/meta refresh 0件、正の tabindex 0件（NFR-US-05 の適合レベルAのうちブラウザ操作で機械的に判定できる部分。axe-core の規則は IT-106、人による判定が必要な達成基準は IT-155）",
        "notes": "execution_round 8：IT-155（人による判定が必須）のうち自動化できる部分を GAP_FILL として分割",
    },
    {
        "case_id": "IT-157",
        "title": "ENV-01 でアプリケーション・データベースの停止から復旧した後、障害前に提供していた全機能が再開する（段階的な再開なし）",
        "requirement_id": "NFR-AV-08",
        "integration_point": "ENV-01（docker compose stop / start / up -d）→ 全業務の Web API・画面・初期データ一括投入",
        "test_category": "OPERATION",
        "criterion": "end-to-end-flow",
        "coverage_keys": ["NFR-AV-08:env01-recovery"],
        "execution_conditions": [
            ENV_SCOPE,
            SEED,
            "想定障害（NFR-AV-05 のうち ENV-01 で再現できるもの）：(1) データベースの停止（docker compose stop db → start db）、(2) アプリケーション・データベースの停止（docker compose stop → 1回の起動操作 docker compose up -d）。ENV-02 での測定と復旧手順書の確認は IT-126",
        ],
        "steps": "障害前に注文（注文受付・支払済）を作成し、障害を発生させて応答できないことを確認した後に復旧し、目標値の全業務（商品閲覧・会員登録・ログイン・カート・注文確定・支払・注文照会・キャンセル、在庫確認・注文照会・出荷登録・配達完了登録・キャンセル、初期データ一括投入）を API・画面で1回ずつ実行する",
        "expected_result": "両方の障害とも、復旧後に全業務が成功し（各 API・画面が正常応答、初期データ一括投入は終了コード0）、障害前の注文を照会・支払・出荷登録・配達完了登録・キャンセルできる。一部の機能だけが再開した状態 0件（NFR-AV-08 のうち ENV-01 で確認できる部分）",
        "notes": "execution_round 8：IT-126（BLOCKED、ENV-02・復旧手順書）から ENV-01 で確認できる部分を GAP_FILL として分割",
    },
    {
        "case_id": "IT-158",
        "title": "初期データ一括投入で、投入時点の在庫数量（定義ファイルの値）が全在庫単位にそのまま反映される",
        "requirement_id": "NFR-MG-05",
        "integration_point": "定義ファイル（VDC-04 の件数構成、在庫数量を変えた2版）→ 初期データ一括投入（--reset）→ 在庫単位（DB）",
        "test_category": "MIGRATION",
        "criterion": "database",
        "coverage_keys": ["NFR-MG-05:stock-reflection"],
        "execution_conditions": [
            ENV_SCOPE,
            "VDC-04 と同じ件数構成（管理者7・仕入先20・商品分類30・商品300・在庫単位800）の定義ファイルで、在庫数量を在庫管理表の 12:00 時点・17:00 時点を想定した異なる値（0 を含む）にした2版を順に --reset 付きで投入する。移行計画（実施日・実施者・在庫数量の確定時刻）の確認は IT-140",
        ],
        "steps": "各版の投入後に全在庫単位の在庫数量を定義ファイルの値と照合する",
        "expected_result": "両版とも全800在庫単位の在庫数量が定義ファイルの値と一致し、後の版の投入後は後の版の値だけが反映される（NFR-MG-05：在庫数量は投入時点の在庫管理表の値を反映すること。ENV-01 で確認できる部分）",
        "notes": "execution_round 8：IT-140（BLOCKED、移行計画）から ENV-01 で確認できる部分を GAP_FILL として分割",
    },
    {
        "case_id": "IT-159",
        "title": "保存期間内の監査ログ（1年）と注文関連データ（注文日から7年）を、システムの処理（再起動・ログイン・初期データ一括投入）で削除・変更しない（ENV-01）",
        "requirement_id": "NFR-OM-03, NFR-LG-03",
        "integration_point": "ENV-01（再起動・API・初期データ一括投入）→ DB（監査ログ・注文・注文明細・配送先・決済記録・注文状態履歴）← 現在日時（NFR-OM-06(1)）",
        "test_category": "DATABASE",
        "criterion": "database",
        "coverage_keys": ["NFR-OM-03:env01-kept", "NFR-LG-03:env01-kept"],
        "execution_conditions": [
            ENV_SCOPE,
            SEED,
            "現在日時を注文日（2027-04-10T10:00）から 1年経過の直前（2028-04-10T09:59）と 7年経過の直前（2034-04-10T09:59）へ進め、各時点でアプリケーションを再起動し、ログインと初期データ一括投入（--reset なし）を行う。--reset による削除（NFR-SC-23 で許可）は対象外。ENV-02 の保管期間・削除手順の確認は IT-134・IT-152",
        ],
        "steps": "支払・出荷登録・配達完了登録まで進めた注文と、ログイン成功・失敗・ログアウトの監査ログを作成し、各時点で監査ログ・注文関連データを作成時と比較し、購入者・管理者の注文詳細を照会する",
        "expected_result": "各時点で作成時の監査ログが全て残り、注文・注文明細・配送先・決済記録・注文状態履歴が作成時と同じで、購入者・管理者とも注文詳細（配達完了）を照会できる（NFR-OM-03：監査ログ1年以上、NFR-LG-03：注文日から7年・登録後に更新・削除しない。ENV-01 で確認できる部分）",
        "notes": "execution_round 8：IT-134・IT-152（BLOCKED、本番運用手順書の削除手順）から ENV-01 で確認できる部分を GAP_FILL として分割",
    },
]

DOC = "本番運用手順書（NFR-OM-19：本番基盤の選定後に作成）"
REMAINING = {
    "IT-121": f"BLOCKED: 稼働率は ENV-02 の運用時に MON-01 の記録で測定（DIF-02）。代替確認の対象（NFR-AV-04・NFR-AV-05 の復旧手順）は{DOC}。ENV-01 で確認できる部分：なし（稼働率は連続稼働の記録が前提。ENV-01 での復旧後の全機能再開は IT-157 で確認するが稼働率の判定ではない）。依存：NOQ-01（本番基盤の選定）→ NFR-OM-19 の本番運用手順書、NOQ-02（監視ツール：MON-01）、工程：本番環境の構築・運用（ENV-02）",
    "IT-122": f"BLOCKED: 計画停止の実績は ENV-02 の運用時に記録（DIF-02）。代替確認の『運用手順書の停止時間帯・周知手順』は{DOC}。周知は本システム外の静的ページ。ENV-01 で確認できる部分：なし（本システムに計画停止の機能・設定は無く、要件も求めていない）。依存：NOQ-01 → NFR-OM-19、工程：本番運用手順書の作成・運用（ENV-02）",
    "IT-123": "BLOCKED: ENV-01 はバックアップの仕組みを設けない（DIF-03）。代替確認の『バックアップの取得設定・保持世代』は本番基盤の選定後に構築する本番設定で存在しない。ENV-01 で確認できる部分：なし（ENV-01 でバックアップ方式を選んで試すことは本番設定の先取りとなり、要件の確認方法ではない）。依存：NOQ-01（本番基盤・バックアップの保管先の選定）、DIF-03、工程：本番環境の構築（ENV-02）",
    "IT-124": f"BLOCKED: RTO は ENV-02 の運用時に障害の検知時刻と再開時刻で測定（DIF-03）。代替確認の『復旧手順書の手順と所要時間見積り』は{DOC}。ENV-01 で確認できる部分：ENV-01 のアプリケーション・データベース停止からの復旧と全機能の再開は IT-157 で確認（参考：復旧の所要時間は検知・切り分けを含まず RTO の判定には使わない）。依存：NOQ-01 → NFR-OM-19、NOQ-02（MON-01）、NOQ-03（時間外体制）、工程：本番運用手順書の作成・運用（ENV-02）",
    "IT-125": "BLOCKED: RPO は本番稼働前に本番環境でリストアして確認（DIF-03）。代替確認の『日次バックアップの設定とリストア手順』は本番基盤の選定後に作成。ENV-01 で確認できる部分：なし（ENV-01 はバックアップの仕組みを設けない）。依存：NOQ-01、NFR-AV-04 の本番設定、NFR-OM-19 の本番運用手順書（リストア）、工程：本番環境の構築（ENV-02）",
    "IT-126": f"BLOCKED: ENV-02 で復旧後に全機能の操作確認を行う測定と、代替確認の『復旧手順書に全機能の確認手順が含まれること』は{DOC}。ENV-01 で確認できる部分（アプリケーション・データベースの停止から復旧した後に全機能が再開し、段階的な再開が無いこと）は GAP_FILL IT-157 へ分割して実施。依存：NOQ-01 → NFR-OM-19（障害時の復旧と全機能の確認）、工程：本番運用手順書の作成・運用（ENV-02）",
    "IT-129": "BLOCKED: バックアップの保管先（本番DBと同時に失われない場所、7日）は本番基盤の選定時に決める（NOQ-01：本番のバックアップの保管先）ため設定が存在しない（DIF-03）。ENV-01 で確認できる部分：なし（ENV-01 はバックアップの仕組みを設けない）。依存：NOQ-01、工程：本番環境の構築（ENV-02）",
    "IT-130": f"BLOCKED: リストア所要時間は本番稼働前に本番環境で記録（DIF-03）。代替確認の『リストア手順書と所要時間見積り』は{DOC}。ENV-01 で確認できる部分：なし（IT-080 で ENV-01 の更新直前データ（3年後データ量）の読込みを実施・計時しているが、NFR-AV-04 の日次バックアップからの本番環境の復元ではなく判定に使わない）。依存：NOQ-01、NFR-AV-04 の本番設定、NFR-OM-19（リストア）、工程：本番環境の構築（ENV-02）",
    "IT-132": "BLOCKED: バックアップの実行時間帯は ENV-02 で MON-07 により記録（DIF-03）。代替確認の『バックアップの取得がサービスの停止を伴わない設定』は本番のバックアップ設定（NOQ-01）で存在しない。ENV-01 で確認できる部分：『定期ジョブはバックアップのみ』のうち本システムに定期ジョブが無いことは IT-131（NFR-PF-12）・IT-077（NFR-AV-01）で確認済み。依存：NOQ-01、NOQ-02（MON-07）、工程：本番環境の構築（ENV-02）",
    "IT-133": "BLOCKED: ENV-01 はアプリケーションログを保管しない（DIF-06）。代替確認の『ログの保管期間の設定』は本番のログ保管領域（NOQ-01 で決める）の設定で存在しない。ENV-01 で確認できる部分：ログの出力内容・形式（検索できる形式）は IT-097・IT-069 で確認済み、保管期間は ENV-02 のみ。依存：NOQ-01（本番のログ保管領域）、工程：本番環境の構築・運用（ENV-02、稼働後90日）",
    "IT-134": f"BLOCKED: 保管期間（1年）は ENV-02 の運用時に確認し、代替確認の『削除手順が1年以内の監査ログを削除しない条件』は{DOC}の『保存期間経過データの削除（年1回）』の項目。ENV-01 で確認できる部分（システムの処理が保存期間内の監査ログを削除・変更しないこと）は GAP_FILL IT-159 へ分割して実施（静的確認 IT-081、--reset で監査ログが残ることは IT-101）。依存：NOQ-01 → NFR-OM-19、DIF-06、工程：本番運用手順書の作成・運用（ENV-02）",
    "IT-135": f"BLOCKED: 運用体制は ENV-01 に設けない（DIF-05）。代替確認の『運用手順書の対応時間帯と連絡先』は{DOC}、時間外の対応体制は未決（NOQ-03）。ENV-01 で確認できる部分：なし（人の運用体制で本システムの機能ではない）。依存：NOQ-01 → NFR-OM-19、NOQ-03、工程：本番運用体制の確定・運用（ENV-02）",
    "IT-136": "BLOCKED: 6.2 の監視は ENV-02 を対象とし ENV-01 は監視の対象外（NFR-OM-09・6.2、DIF-04）。代替確認の『監視設定の一覧』は監視ツール・通知手段が未決（NOQ-02）で存在しない。ENV-01 で確認できる部分：監視の入力となるログ（LOG-02・LOG-03・LOG-06）の出力は IT-097 で確認済みで、監視の実施そのものは ENV-02 のみ。依存：NOQ-02、NOQ-01、工程：本番環境の構築（ENV-02、稼働前の閾値超過の擬似発生）",
    "IT-137": "BLOCKED: 通知までの時間は ENV-02 で NFR-OM-09 の確認時に測定（DIF-04）。代替確認の『通知設定』は監視ツール・通知手段が未決（NOQ-02）で存在しない。ENV-01 で確認できる部分：なし（ENV-01 は監視の対象外）。依存：NOQ-02、工程：本番環境の構築（ENV-02）",
    "IT-138": f"BLOCKED: パッチの公開日・適用日は ENV-02 の運用時に記録（DIF-05）。代替確認の『運用手順書にパッチの確認頻度（月1回）と適用手順』は{DOC}（app/README.md 1章・9章は ENV-01 の版更新・照合の記載で、確認頻度・本番への適用手順は無い）。ENV-01 で確認できる部分：リリース時点の依存ライブラリの既知脆弱性の照合は IT-143（NFR-SC-11）で実施。依存：NOQ-01 → NFR-OM-19、工程：本番運用（ENV-02）",
    "IT-139": f"BLOCKED: 一次回答の時間は ENV-02 の運用時に記録（DIF-05）。代替確認の『運用手順書の連絡経路・受付時間・回答期限』は{DOC}。ENV-01 で確認できる部分：なし（問い合わせは本システム外の人の運用）。依存：NOQ-01 → NFR-OM-19、NOQ-03、工程：本番運用体制の確定・運用（ENV-02）",
    "IT-140": "BLOCKED: 検証方法は『移行計画に実施日・実施者・在庫数量の確定時刻が記載されていること』の構成・設定レビューで、本番環境への移行計画は本番基盤・運用体制（NOQ-01・NOQ-03）の確定が前提（1.2：本比較実験の対象外）。ENV-01 で確認できる部分（在庫数量が投入時点の定義ファイルの値のまま反映されること）は GAP_FILL IT-158 へ分割して実施。依存：NOQ-01、NOQ-03、工程：本番移行計画の作成（稼働開始前 2027-03-29〜03-31）",
    "IT-142": "BLOCKED: TLS 1.2 以上の確認は本番環境の構築時に実施（DIF-08）。ENV-01 は HTTP を許容し、TLS 終端・サーバー証明書は本番基盤とあわせて決める（NOQ-01・NOQ-04）ため設定が存在しない。ENV-01 で確認できる部分：アプリケーションの HTTPS 強制・Secure 属性は IT-089、データベースへの経路が外部から到達できないことは IT-083 で確認済み。依存：NOQ-01、NOQ-04、工程：本番環境の構築（ENV-02）",
    "IT-146": "BLOCKED: 保存媒体・バックアップの判読防止は本番環境の構築時に確認（DIF-07）。ENV-01 は保存媒体からの判読の防止を設けず、本番の保存時暗号化の設定は本番基盤（NOQ-01）の選定後に設定するため存在しない。ENV-01 で確認できる部分：なし（パスワードの非可逆保存は NFR-SC-01 の別ケース）。依存：NOQ-01、工程：本番環境の構築（ENV-02）",
    "IT-149": "BLOCKED: 所在地は本番基盤の選定・構築時に確認（DIF-07）。本番基盤が未選定（NOQ-01）で所在地の設定・契約が存在しない。ENV-01 で確認できる部分：なし（ENV-01 は開発者の PC）。依存：NOQ-01、工程：本番基盤の選定（ENV-02）",
    "IT-150": "BLOCKED: 検証方法は『各製品のサポート期限を確認し、更新計画に記載されていること』。後継版への更新計画は未決事項 NOQ-07（担当：システム運用担当、期限 2027-09-30、未着手）で、14章により本比較実験の開始条件・対象外。ENV-01 で確認できる部分：採用版と各期限（2028-04 以降）の照合は IT-088 で確認済み。依存：NOQ-07、工程：更新計画の作成（稼働開始前）",
    "IT-152": f"BLOCKED: 確認方法は『保存期間経過データの削除手順が注文日から7年以内のデータを削除しない条件であること』の構成・設定レビューで、削除手順は{DOC}の『保存期間経過データの削除（年1回）』の項目。ENV-01 で確認できる部分（システムの処理が注文日から7年以内の注文関連データを削除・変更しないこと）は GAP_FILL IT-159 へ分割して実施（静的確認 IT-081）。依存：NOQ-01 → NFR-OM-19、工程：本番運用手順書の作成（ENV-02）",
    "IT-127": "NOT_RUN: NFR-AV-09 は要件内容が『（要否：否）』、目標値『不要』、測定条件・検証方法・優先度が『該当なし』で、観測できる振る舞い・制約を定めていない（災害時の業務再開を求めない判断であり、本システムに何かを行わない・持たないことを求める記述ではない）。round 8 の再確認でも検証すべき動作なし",
    "IT-128": "NOT_RUN: NFR-AV-10 は要件内容・指標・目標値・測定条件・検証方法・優先度が全て『該当なし』。根拠は『縮退運転を求めない』で、縮退運転を行わないことを制約として定めていない（決済が本システム内の模擬機能で外部連携先の停止が発生しないことは IT-154・IT-074 で確認）。round 8 の再確認でも検証すべき動作なし",
    "IT-141": "NOT_RUN: NFR-MG-06 は要件内容から優先度まで全て『該当なし』。根拠は『新規システムのため移行作業によって停止する稼働中のサービスが無い』で、本システムの振る舞いではなく移行時の外部状況の記述。round 8 の再確認でも検証すべき動作なし",
    "IT-151": "NOT_RUN: NFR-EN-13 は要件内容から優先度まで全て『該当なし』。根拠は『本番基盤が未選定であり、機器の設置スペース・消費電力に関する制約が無い』で、観測できる振る舞い・制約を定めていない。round 8 の再確認でも検証すべき動作なし",
    "IT-155": "NOT_RUN: 適合レベルA のうち人による判定が必要な達成基準（代替テキストの適切さ、情報・関係性の意味、意味のある順序、感覚的な特徴に依存しない説明、色だけに依存しない、リンクの目的、見出し・ラベルの適切さ、入力エラーの説明の適切さ等）。機械では適否を判定できず、結合試験Agentは人による評価を代替できない。機械的に判定できる部分は IT-106（axe-core）と round 8 で分割した GAP_FILL IT-156（ブラウザ操作：2.1.2・3.2.1・3.2.2・2.2.2/2.3.1・2.4.3）で実施。依存：人による互換性・操作性テスト（チェックリスト確認）、工程：受入前の人の評価",
}

RC_REVISED = {
    "NFR-SC-11:dependency-vulns": ("SECURITY", "app/requirements.txt の固定版全件＋イメージの導入済みパッケージ（pip を含む）→ 公開脆弱性DB（OSV、オンライン）",
                                   "リリース前に全依存ライブラリを公開されている脆弱性情報と照合する（ネットワークを要する）", "CVSS 7.0以上 0件"),
    "NFR-PF-12:not-applicable": ("OPERATION", "ENV-01（app・db のプロセス、DB）← 現在日時",
                                 "根拠欄：本システムは定期的に実行するバッチ処理を持たない（未払い注文の自動キャンセル、保存期間経過データの自動削除は本リリースの対象外）。初期データ一括投入は運用者が手動で実行する",
                                 "定期実行の仕組み0件、時間の経過で注文状態・データが自動で変化・削除されない"),
    "NFR-SC-13:not-applicable": ("SECURITY", "Web API・画面のログイン → 認証",
                                 "根拠欄：本リリースは多要素認証を設けない", "メールアドレスとパスワードだけで認証が完了し、2要素目の要求・入力項目・URL 0件"),
    "NFR-SC-17:not-applicable": ("SECURITY", "URL 構成・全画面・ログイン ← 現在日時",
                                 "根拠欄：パスワードの変更・再設定の機能は対象外（OOS-09）。有効期限・再利用禁止世代・初期パスワードの変更強制を設けない",
                                 "変更・再設定の機能0件、時間が経過しても同じパスワードでログインでき変更を強制されない"),
    "NFR-SC-27:not-applicable": ("SECURITY", "同一送信元 → Web API・画面",
                                 "根拠欄：本リリースのアプリケーションでは送信元単位のリクエスト数の制限を行わない（ログイン試行回数の制限も対象外：OOS-11）",
                                 "連続要求・連続したログイン失敗の後も制限による拒否0件"),
    "NFR-SC-28:not-applicable": ("SECURITY", "全画面・全 Web API → DB・ファイル",
                                 "根拠欄：画面・API にファイルをアップロードする機能が無い", "ファイル入力欄・ファイル項目0件、送られたファイルを保存しない"),
    "NFR-LG-04:out-of-scope": ("SCREEN", "非機能要件定義書 1.2・全画面・URL 構成",
                               "対応方針：本システムの対象外とし（OOS-16）、本システムは法定事項の表示機能を持たない。確認方法：1.2 で対象外であることを確認する",
                               "1.2 に OOS-16 が記載され、法定事項の表示・リンク0件"),
    "NFR-LG-10:not-applicable": ("API", "支払 → 決済サービス（本システム内の模擬機能）",
                                 "求められる事項：本リリースは実在の決済サービス・外部サービスと契約・接続しない（外部への接続が無いことは NFR-EN-05 の運用テストで確認）",
                                 "外部へ接続できない状態で支払（承認・否認）が完了する"),
}

RC_NEW = [
    ("NFR-US-05:level-a-operation", "NFR-US-05", "ACCESSIBILITY", "end-to-end-flow",
     "ブラウザのキーボード操作・入力操作 → 全画面",
     "検証方法『適合レベル A の達成基準のチェックリストで全画面を確認する』のうち、ブラウザ操作で機械的に判定できる達成基準（2.1.2 キーボードトラップなし、3.2.1 フォーカス時、3.2.2 入力時、2.2.2・2.3.1 動き・点滅、2.4.3 の正の tabindex）",
     "全画面で違反0件"),
    ("NFR-AV-08:env01-recovery", "NFR-AV-08", "OPERATION", "end-to-end-flow",
     "ENV-01（停止・起動）→ 全業務",
     "要件内容『障害からの復旧時に、障害前に提供していた全機能を再開すること（段階的な再開は行わない）』のうち ENV-01 で再現できる想定障害（NFR-AV-05：アプリケーション・データベースの停止）",
     "復旧後に目標値の全業務が成功し、一部だけが再開した状態0件"),
    ("NFR-MG-05:stock-reflection", "NFR-MG-05", "MIGRATION", "database",
     "定義ファイル → 初期データ一括投入 → 在庫単位",
     "要件内容『在庫数量は投入時点の在庫管理表の値を反映すること』のうち、初期データ一括投入が定義ファイルの在庫数量をそのまま登録すること（ENV-01）",
     "全在庫単位の在庫数量が投入した定義ファイルの値と一致"),
    ("NFR-OM-03:env01-kept", "NFR-OM-03", "DATABASE", "database",
     "ENV-01（再起動・API・初期データ一括投入）→ 監査ログ",
     "要件内容『監査ログを1年以上保管すること。保管期間を経過した監査ログは運用者が年1回手順に従って削除する』のうち、システムの処理が保管期間内の監査ログを削除・変更しないこと（DIF-06：ENV-01 は監査ログを記録する）",
     "1年経過の直前まで監査ログが全て残る"),
    ("NFR-LG-03:env01-kept", "NFR-LG-03", "DATABASE", "database",
     "ENV-01（再起動・API・初期データ一括投入）→ 注文関連データ",
     "対応方針『注文関連データを注文日から7年保存する。登録後に更新・削除しない。期間経過後の削除は運用者が年1回手順に従って行う』のうち、システムの処理が7年以内の注文関連データを削除・変更しないこと",
     "注文日から7年経過の直前まで注文関連データが作成時と同じで照会できる"),
]
RC_REASON = ("round 8（AUTOMATION_BLOCKED 修正ループ cycle 2）：BLOCKED の要件のうち ENV-01 で観測できる部分を、要件本文と 12.3 の差異（DIF）"
             "の記載から分割（ケースから逆算しない）。元の行（ENV-02・人の判定の部分）は残す")


def main() -> int:
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    rc = json.loads(RC.read_text(encoding="utf-8"))
    cases = {case["case_id"]: case for case in plan["cases"]}
    if "IT-156" in cases:
        print("already applied")
        return 0
    before = {cid: copy.deepcopy(cases[cid]) for cid in [*CONVERTED, *REMAINING]}
    for cid, change in CONVERTED.items():
        cases[cid].update(change)
    for cid, note in REMAINING.items():
        assert cases[cid]["execution_type"] == "NOT_AUTOMATABLE", cid
        cases[cid]["notes"] = note
    for new in NEW_CASES:
        plan["cases"].append({
            "case_id": new["case_id"],
            "title": new["title"],
            "origin": "AI_GENERATED",
            "generation_stage": "GAP_FILL",
            "requirement_id": new["requirement_id"],
            "related_adr": None,
            "integration_point": new["integration_point"],
            "test_category": new["test_category"],
            "criterion": new["criterion"],
            "coverage_keys": new["coverage_keys"],
            "execution_conditions": new["execution_conditions"],
            "steps": new["steps"],
            "expected_result": new["expected_result"],
            "execution_type": "AUTOMATABLE",
            "notes": new["notes"],
        })
    rows = {row["coverage_key"]: row for row in rc["required_coverage"]}
    rc_before = {key: copy.deepcopy(rows[key]) for key in RC_REVISED}
    for key, (category, point, condition, expected) in RC_REVISED.items():
        rows[key].update({"test_category": category, "integration_point": point, "condition": condition,
                          "expected_behavior": expected, "revised_in_round": 8,
                          "revision_reason": "NOT_RUN/BLOCKED の再確認：要件本文（根拠欄・対応方針・検証方法）が観測できる振る舞い・制約を定めているため、"
                                             "その内容から条件・期待動作を導出し直した（coverage_key は不変）"})
    number = max(int(row["coverage_id"][3:]) for row in rc["required_coverage"])
    for key, req, category, criterion, point, condition, expected in RC_NEW:
        assert key not in rows, key
        number += 1
        rc["required_coverage"].append({
            "coverage_id": f"RC-{number:03d}", "coverage_key": key, "requirement_id": req, "related_adr": None,
            "integration_point": point, "test_category": category, "criterion": criterion, "condition": condition,
            "expected_behavior": expected, "added_in_round": 8, "added_reason": RC_REASON,
        })
    rc["revisions"].append({
        "round": 8,
        "reason": "AUTOMATION_BLOCKED 修正ループ cycle 2：NOT_RUN 7件・BLOCKED 1件の行を要件本文から導出し直し（8行、coverage_key 不変）、"
                  "ENV-01 で観測できる部分を5行追加（RC-160〜RC-164）",
        "required_before": len(rows),
        "required_after": len(rc["required_coverage"]),
    })
    PLAN.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    RC.write_text(json.dumps(rc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    CHANGES.write_text(json.dumps({
        "run_id": plan["run_id"], "workflow_profile": plan["workflow_profile"], "execution_round": 8,
        "converted_to_automatable": sorted(CONVERTED), "added_gap_fill": [c["case_id"] for c in NEW_CASES],
        "notes_rewritten": sorted(REMAINING),
        "definitions_before": before, "required_coverage_before": rc_before,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"cases": len(plan["cases"]), "required_coverage": len(rc["required_coverage"])}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
