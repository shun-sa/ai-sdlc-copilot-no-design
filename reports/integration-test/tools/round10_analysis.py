# trace: NFR-US-05
"""Builds analysis/round-10.json (re-test of IT-DEF-R9-001 / IT-DEF-R9-002 after the Implementation fix).

Inputs: the JUnit of the formal run (execution-logs/round-10-junit.xml), the IT-155 checklist written by the same run
(execution-logs/round-10-artifacts/a11y/it-155-checklist.json) and its tabulation (analysis/it-155-checklist-round-10.json).
Nothing is judged here: a defect of round 9 is recorded as resolved only when IT-155 passed in this run AND the
checklist of this run shows the criterion of the defect conform on every screen of the defect.  Any other non-PASS
JUnit testcase stops the build (it has to be analysed by hand first, nothing is classified automatically).

Usage (repository root):  python reports/integration-test/tools/round10_analysis.py
"""
from __future__ import annotations

import hashlib
import json
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / "reports" / "integration-test"
LOGS = REPORTS / "execution-logs"
JST = timezone(timedelta(hours=9))
PERF = [f"IT-{n}" for n in range(109, 119)]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    junit_path = LOGS / "round-10-junit.xml"
    junit = ET.parse(junit_path).getroot()
    cases = list(junit.iter("testcase"))
    bad = sorted({tc.get("name") for tc in cases
                  if tc.find("failure") is not None or tc.find("error") is not None or tc.find("skipped") is not None})
    if bad:
        raise SystemExit(f"non-PASS testcases in round 10 (analyse by hand before building the analysis): {bad}")
    checklist = json.loads((LOGS / "round-10-artifacts" / "a11y" / "it-155-checklist.json").read_text(encoding="utf-8"))
    report_path = REPORTS / "analysis" / "it-155-checklist-round-10.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    round9 = json.loads((REPORTS / "analysis" / "round-9.json").read_text(encoding="utf-8"))
    s = report["summary"]
    verdict = {(scr, sc): checklist["checklist"][scr][sc]["verdict"] for scr in checklist["screens"]
               for sc in ("2.2.1", "1.3.1")}
    timing = checklist["time_limits"]
    resolutions = {}
    for defect in round9["defects"]:
        sc = "2.2.1" if defect["defect_id"] == "IT-DEF-R9-001" else "1.3.1"
        ok = all(verdict[(scr, sc)] == "適合" for scr in defect["screens"])
        if not ok:
            raise SystemExit(f"{defect['defect_id']}: {sc} not conform on {defect['screens']} although IT-155 passed")
        if sc == "2.2.1":
            ext = {scr: timing[scr]["extension"] for scr in defect["screens"]}
            resolutions[defect["defect_id"]] = (
                "Implementation（implementation-result.md 13章、修正 cycle 1）：ログイン中の全画面に制限時間2分前の警告"
                "（role=alert の本文、残り時間の時刻）と『ログインを延長する』（利用者の操作時だけ CSRF 付き POST /session/extend、"
                "無操作30分の判定・切断後の遷移は変更なし）を追加。round 10：IT-155 PASS。2.2.1 は対象10画面（"
                + "・".join(defect["screens"]) + "）で適合：ブラウザの時計29分40秒（制限時間の20秒前）で警告表示、"
                f"警告の操作（{sorted({c for e in ext.values() for c in e['control']})}）で応答 "
                f"{sorted({e['status'] for e in ext.values()})}、最初の要求から31分後の画面要求が "
                f"{sorted({e.get('request_31_minutes_after_first') for e in ext.values()})}（延長が成立）。延長後さらに無操作31分の操作は"
                "全画面で SCR-004 へ遷移し再ログイン後に元の画面へ戻る（NFR-SC-09・CMN-10 は維持）"
            )
        else:
            resolutions[defect["defect_id"]] = (
                "Implementation（implementation-result.md 13章、修正 cycle 1）：SCR-001 の商品分類一覧を入れ子のリスト"
                "（子分類は親の li 内の ul）で出力し、字下げは入れ子の ul の padding で表示。round 10：IT-155 PASS。"
                "1.3.1 は SCR-001 で適合（字下げだけで階層を示す平らなリストなし。送信HTML・DOM の入れ子 ul は "
                "execution-logs/round-10-artifacts/a11y/it-155/SCR-001.*.html）"
            )
    perf_source = json.loads((LOGS / "round-8-evidence.json").read_text(encoding="utf-8"))
    document = {
        "run_id": "RUN-C0-MC-20261214-001",
        "workflow_profile": "NO_DESIGN_ADDR",
        "execution_round": 10,
        "analysed_at": datetime.now(JST).isoformat(timespec="seconds"),
        "repair_cycle": 1,
        "method": (
            "IT-DEF-R9-001・002 の修正（Implementation 修正 cycle 1、台帳は親が記録）後の再試験。Production Code の変更"
            "（base.html・products.html・_category_tree.html・app.js・style.css・context_processors.py・settings.py・"
            "views/account.py・views/catalog.py・urls.py）の影響ケースを特定し、性能・耐久系（test_it_nfr_perf.py：IT-109〜IT-118）"
            "を除く全Suiteを正式に実行（execution_round 10、--online-checks）。性能・耐久系はユーザー指示（Orchestrator 経由）"
            "により再実行せず round 8 の結果を再利用元つきで記録した。IT-155 は全14画面×JIS X 8341-3:2016 適合レベルA 25達成基準を"
            "再判定（期待値は変更なし）。IT-080 が使う検証データ VDC-01〜03 はソースの指紋が変わったため prepare_vdc.py で再作成した"
        ),
        "failures": {},
        "defects": [],
        "resolutions": resolutions,
        "assertion_notes": {
            "IT-155": (
                f"判定対象 JIS X 8341-3:2016 適合レベルA 25達成基準×14画面＝{s['judgements']}判定（入力エラーの状態7を含む21状態から画面ごとに集約）。"
                f"適合 {s['conform']}、不適合 {s['nonconform']}（{', '.join(s['criteria_with_nonconformity']) or 'なし'}）、該当なし {s['not_applicable']}"
                "（理由付き）。2.2.1 は警告の表示に加えて延長の操作と延長後の画面要求の受付を確認（round 10 のテスト修正）。"
                "IT-106（axe-core）・IT-156（ブラウザ操作）の同じ実行の結果と相互参照。チェックリスト："
                "reports/integration-test/analysis/it-155-checklist-round-10.md"
            ),
        },
        "it_155_checklist": {"path": report_path.relative_to(ROOT).as_posix(), "sha256": sha256(report_path),
                             "summary": s},
        "pre_execution_checks": {
            "runs": [
                {"id": "dev1", "junit": "reports/integration-test/execution-logs/round-10-precheck-dev1-junit.xml",
                 "scope": "IT-155（テスト変更前）", "tests": 1, "failed": []},
                {"id": "dev2", "junit": "reports/integration-test/execution-logs/round-10-precheck-dev2-junit.xml",
                 "scope": "IT-155（テスト変更後）", "tests": 1, "failed": []},
            ],
            "test_changes": [{
                "id": "IT-TE-R10-001",
                "classification": "TEST_ERROR",
                "case_id": "IT-155",
                "requirement_id": "NFR-US-05",
                "file": "app/tests/integration/test_it_nfr_browser.py",
                "functions": ["_time_limits", "_extend（新規）", "_judge（2.2.1 の判定条件）"],
                "finding": "round 9 で警告がない状態を検出するために作った 2.2.1 の判定は『ブラウザの時計を29分40秒進めた前後で画面の文字が"
                           "変わった』だけで適合としていた。dev1（変更前）で PASS したが、延長の手段が働くこと（2.2.1『簡単な操作で延長できる』）"
                           "を確かめておらず、文字が変わるだけの表示でも適合と判定する（偽の PASS の余地）",
                "fix": "警告の操作部品（役割 button・名前が延長等の語）を制限時間の20秒前に押し、応答と、最初の要求から31分後の画面要求が"
                       "受け付けられる（200）ことを確認。延長されない・部品がない場合は不適合。その後、最後の要求から31分後の操作で"
                       "SCR-004 へ遷移することを従来どおり確認（制限時間の存在）。期待値・計画の定義は変更なし",
                "detected_by": "実行前のテスト見直し（正式実行の失敗ではない）",
            }],
            "note": "正式な実行結果ではない（evidence・PASS率に含めない）。dev1・dev2 とも IT-155 だけを実行",
        },
        "impact_analysis": "reports/integration-test/progress/round-10-progress.md（影響ケースの特定）",
        "observations": [
            {"id": "IT-OBS-R10-001", "related_case": "IT-109〜IT-118", "requirement_id": "NFR-PF-01〜NFR-PF-16（性能・耐久）",
             "classification": "OBSERVATION_NOT_DEFECT",
             "summary": "ユーザー指示（Orchestrator 経由、round 10 の委譲）により性能・耐久試験（IT-109〜IT-118）は再実行せず round 8 の結果"
                        f"（全 PASS、execution-logs/round-8-evidence.json sha256 {sha256(LOGS / 'round-8-evidence.json')[:16]}…、"
                        f"round 8 開始 {perf_source['execution']['started_at']}）を再利用。根拠は今回の変更が画面テンプレート・JS・CSS と新規の画面"
                        "エンドポイント（POST /session/extend）で、API の処理・DB 処理・データ量に変更がないこと。ただし round 8 の測定は変更前の"
                        "ソース（指紋 c394e50f…）で行ったもので、変更後のソースでは測定していない。特に IT-114（NFR-PF-03 画面表示 p95）は"
                        "変更された base.html（全画面）と SCR-001 の分類一覧（入れ子のリストの組み立て・再帰 include）を描画する経路を測定対象に"
                        "含むため、影響は小さいと見込まれるが未測定の残存リスクとして記録する"},
            {"id": "IT-OBS-R10-002", "related_case": "IT-080", "requirement_id": "NFR-OM-15, NFR-PF-06",
             "classification": "OBSERVATION_NOT_DEFECT",
             "summary": "IT-080 は検証データ VDC-01〜03 のバックアップ（ソースの指紋が一致するもの）を使う。Production Code の変更で指紋が "
                        "c394e50f… から変わったため、正式実行の前に prepare_vdc.py（テストデータの作成、テストコードの変更なし）で再作成した。"
                        "round 7 作成のバックアップ（round 8 の性能測定で使用）は %LOCALAPPDATA%/mc-it/vdc-round7-c394e50f に保存し上書きしていない"},
            {"id": "IT-OBS-R10-003", "related_case": "IT-064", "requirement_id": "NFR-SC-05",
             "classification": "OBSERVATION_NOT_DEFECT",
             "summary": "新規の画面の更新要求 POST /session/extend は IT-064（全画面の更新操作の CSRF 拒否）の固定の一覧に含まれていない。"
                        "IT-155 の延長操作は正しい CSRF トークン付きの要求だけを確認している。ユーザー指示（範囲を広げない）により本 round では"
                        "ケースを追加していない。CSRF なしの拒否は Implementation の確認（implementation-result.md 13.4 #6：403）のみで、"
                        "結合試験の証跡はない（推奨：親の判断で IT-064 の対象へ追加するか Quality/Security Review で確認）"},
        ],
    }
    (REPORTS / "analysis" / "round-10.json").write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n",
                                                        encoding="utf-8")
    print(json.dumps({"junit_testcases": len(cases), "failed": bad, "resolutions": sorted(resolutions),
                      "it155": s}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
