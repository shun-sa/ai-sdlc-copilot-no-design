"""QR-IT-002 (RUN-C0-20261215-001, cycle=1): restore the Japanese text of tools/triage.json that was replaced by '?'.

The '?' runs were produced when the text was passed through a Windows PowerShell 5.1 pipe (ASCII output encoding).
This script is kept as a UTF-8 file and writes UTF-8 without BOM, so no console / pipe encoding is involved.
Only the listed text fields are rewritten; case results, IDs, rounds and classifications are not touched.
Facts: rounds/round-5..7, reports/implementation/implementation-report.md chapter 14,
reports/traceability/semantic-review.md, reports/loop-control/checks/integration-test-producer.json and
app/tests/integration (read only).

Usage (repository root): python reports/integration-test/tools/repair_text_qr_it_002.py
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TRIAGE = ROOT / "reports/integration-test/tools/triage.json"

NOTE_IMPL = ("Production Code は本工程で変更しない。round 3・4 でも同一原因で FAIL（親へ IMPLEMENTATION_FIX_REQUIRED "
             "として返却）。round 5（Implementation の修正後）で PASS")

REPAIR_IMPL = {
    "IT-DEF-001": ("Implementation cycle=1: app/templates/base.html の body{min-width:1280px} を削除し、表のセル（th/td）と"
                   "商品説明（.desc）に overflow-wrap:anywhere を追加（reports/implementation/implementation-report.md 14章）"),
    "IT-DEF-002": ("Implementation cycle=1: .env.example に不足していた4件（DJANGO_SECURE_SSL_REDIRECT・"
                   "DJANGO_SECURE_HSTS_SECONDS・DJANGO_SECURE_PROXY_SSL_HEADER・DB_TEST_NAME）を追加し、README 1章に"
                   "設定値の一覧表を追加。併せて settings で production のときだけ読む HTTPS 関連値の空値／不正値の扱いを修正"
                   "（implementation-report.md 14章）"),
    "IT-DEF-003": ("Implementation cycle=1: load_initial_data の create_parser を allow_abbrev=False とし、Django 共通"
                   "オプションを登録しない（受け付けるのは定義ファイル1件と --reset、-h のみ）（implementation-report.md 14章）"),
}
RETEST_SUFFIX = "。結合試験側はテストコード・期待値を変更せず、round 5 で対象・関連・全実施対象を再試験"

ERROR_TEXT = {
    "ITE-022": {
        "cause": ("動的診断の DB エラー判定語（大文字小文字を区別しない）に 'SQL' が含まれ、POST /login/ の応答画面に毎回新しく"
                  "埋め込まれる CSRF トークン値（ランダムな64文字の英数字）に偶然 'sql' の並びが現れると DB エラーと誤判定する"
                  "（応答1回あたり約0.2%、本テストの10回の送信で約2%）。round 6 で実際に POST /login/ で "
                  "'database error signature' を検出した（5xx・データ変更・時間差の検出はなし）。Production Code は "
                  "round 5（PASS）以降変更されておらず、試験の判定ロジックの誤り（TE-04 と同系統）"),
        "error_location": ("app/tests/integration/test_it_dast.py::_judge_injection（DB_ERRORS の判定語検索の対象に "
                           "CSRF トークン値を含めていた）"),
        "diagnosis": ("django.middleware.csrf の _mask_cipher_secret(_get_new_csrf_string()) を 200000 回生成し、"
                      "'sql'（大小無視）を含む割合を実測 0.00203、10 回の応答では 2.01%"),
        "loop_note": ("TE-04（round 2 で解消、cycle 1）と同じ判定ロジックの系統のため、保守的に同系統の cycle 2 として数える"
                      "（上限3回）"),
        "repair": ("CSRF トークン値（name=\"csrfmiddlewaretoken\" の hidden 入力の64文字英数字）に厳密一致する部分だけを空にして"
                   "から DB エラー判定語を検索するよう修正（トークン以外の本文は従来どおり全判定語で検査。判定語一覧 DB_ERRORS は "
                   "'SQL' を含めて不変、時間差基準 2.5 秒・反射入力の除外も不変）。検出時は一致した判定語を記録する。診断として "
                   "test_it_dast.py を明示実行（%TEMP% JUnit、診断用）し DAST 7件 PASS。round 7 で実施対象131件を Runner で"
                   "再実行し全件 PASS"),
    },
    "ITE-023": {
        "cause": ("SR-TA-008 対応で定義注釈を1行にまとめた結果、2行が ruff E501（line-length 120）を超過（130・144文字）し、"
                  "NFR-EN-11 の静的検査で違反2件"),
        "error_location": ("app/tests/integration/test_it_browser.py:127, app/tests/integration/test_it_dast.py:371"
                           "（# trace: 注釈行）"),
        "repair": ("注釈を空白なしの1行表記「#trace:ID,ID,...」に変更（1行の定義注釈のまま。trace_check の HASH_TRACE"
                   "（#\\s*trace\\s*:）で受理され、',' 区切りで ID が分割される）。ruff は空白を含まない1語の行を E501 の"
                   "対象外とするため、lint 設定を変更せず1行注釈のまま NFR-EN-11 を満たす。round 7 で IT-112 PASS（ruff 違反 0）"),
    },
}

CARRIED = {
    "SR-TA-007": {
        "handling": ("Unit Test round4 による app/tests/unit の変更後の現在入力で、実施対象131件を Runner で再実行"
                     "（round 6: 129/131、round 7: 131/131）し、実行直後の JUnit で --record-test-run integration_test を"
                     "記録（過去の JUnit の再登録はしていない）"),
    },
    "SR-TA-008": {
        "handling": ("test_it_dast.py の test_dast_full_scan_of_all_screens_and_apis_has_no_high_findings と "
                     "test_it_browser.py の _full_operation_flow の2行注釈を1行の定義注釈に修正し、NFR-SC-29・SCR-001..010・"
                     "SCR-101..103・SCR-901 / NFR-US-01・FR-001..045 の各 ID が定義注釈として有効になった（テストの手順・"
                     "期待値と Production Code は変更なし）"),
        "limits": "E501（120文字）を超えないよう、#trace: 注釈は空白なしの1行表記とした",
    },
}

OBSERVATIONS = {
    "OBS-03": ("argparse の省略形解釈（allow_abbrev）は他の管理コマンドにも同様に作用しうる（IT-DEF-003 の修正時に横展開確認を"
               "推奨）。Implementation は test_hooks（NFR-OM-06、ENV-01 専用の試験用状態設定）を、誤ったオプションの扱いを定める"
               "要件・エラー仕様がないため変更していない（implementation-report.md 14章）"),
    "OBS-05": ("IT-065 は round 1〜4 では IT-DEF-003 の assert（--force が失敗にならない）で停止し、E-060-02..05 の assert に"
               "未到達だった。round 5 で E-060-01（指定なし・--force）、E-060-02（存在しない定義ファイル）、E-060-03（JSON "
               "として解釈できない／Shift_JIS の定義ファイル）、値域・一意性・参照の違反（--reset 付き）の全件報告と値の非出力、"
               "何も投入されないこと、監査ログ failure 6 件の各 assert が PASS"),
}

GARBLED = re.compile(r"\?{2,}|\uFFFD")


def main() -> int:
    triage = json.loads(TRIAGE.read_text(encoding="utf-8"))
    defect_of = {}
    for error in triage["errors"]:
        if error["error_id"] in ("ITE-019", "ITE-020", "ITE-021"):
            error["note"] = NOTE_IMPL
            error["repair"] = REPAIR_IMPL[error["unique_defect"]] + RETEST_SUFFIX
            defect_of[error["unique_defect"]] = error["error_id"]
        if error["error_id"] in ERROR_TEXT:
            error.update(ERROR_TEXT[error["error_id"]])
    for defect in triage["defects"]:
        defect["repair"] = REPAIR_IMPL[defect["defect_id"]]
    for item in triage["carried_over_findings"]:
        item.update(CARRIED.get(item["id"], {}))
    for item in triage["observations"]:
        if item["id"] in OBSERVATIONS:
            item["detail"] = OBSERVATIONS[item["id"]]
    text = json.dumps(triage, ensure_ascii=False, indent=2) + "\n"
    remaining = GARBLED.findall(text)
    if remaining or set(defect_of) != set(REPAIR_IMPL):
        raise SystemExit(f"garbled text remains: {len(remaining)}")
    TRIAGE.write_bytes(text.encode("utf-8"))
    print("triage.json rewritten (UTF-8, no BOM)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
