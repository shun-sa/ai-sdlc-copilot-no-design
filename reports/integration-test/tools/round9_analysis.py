# trace: NFR-US-05
"""Builds analysis/round-9.json (classification of the non-PASS cases of execution_round 9).

Inputs: the JUnit of the formal run (execution-logs/round-9-junit.xml) and the IT-155 checklist written by the same
run (execution-logs/round-9-artifacts/a11y/it-155-checklist.json).  The only expected non-PASS JUnit case is IT-155;
any other non-PASS testcase stops the build (it has to be analysed by hand first).  The classification of the
IT-155 non-conformities is IMPLEMENTATION_ERROR: the requirement (NFR-US-05 target JIS X 8341-3:2016 level A) is
not met by the implementation, and both causes can be fixed in the implementation without changing a requirement
(NFR-SC-09 / CMN-10 stay as they are).

Usage (repository root):  python reports/integration-test/tools/round9_analysis.py
"""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / "reports" / "integration-test"
LOGS = REPORTS / "execution-logs"
JST = timezone(timedelta(hours=9))


def main() -> int:
    junit = ET.parse(LOGS / "round-9-junit.xml").getroot()
    failed = sorted({tc.get("name") for tc in junit.iter("testcase")
                     if tc.find("failure") is not None or tc.find("error") is not None or tc.find("skipped") is not None})
    if any("test_it_155" not in name for name in failed):
        raise SystemExit(f"unexpected non-PASS testcases (analyse by hand): {failed}")
    checklist = json.loads((LOGS / "round-9-artifacts" / "a11y" / "it-155-checklist.json").read_text(encoding="utf-8"))
    report = json.loads((REPORTS / "analysis" / "it-155-checklist-round-9.json").read_text(encoding="utf-8"))
    nonconform = checklist["nonconformities"]
    by_sc: dict[str, list[str]] = {}
    for scr, sc, _verdict, _reasons in nonconform:
        by_sc.setdefault(sc, []).append(scr)
    timing = checklist["time_limits"]
    s = report["summary"]
    failures, defects = {}, []
    if failed:
        assert set(by_sc) <= {"2.2.1", "1.3.1"}, by_sc
        failures["IT-155"] = {
            "classification": "IMPLEMENTATION_ERROR",
            "defect_id": "IT-DEF-R9-001" if "2.2.1" in by_sc else "IT-DEF-R9-002",
            "actual": (
                f"チェックリスト {s['judgements']}判定（25達成基準×14画面）：適合 {s['conform']}、不適合 {s['nonconform']}、"
                f"該当なし {s['not_applicable']}。不適合：2.2.1 タイミング調整可能 {len(by_sc.get('2.2.1', []))}画面"
                f"（{'・'.join(by_sc.get('2.2.1', []))}）— ログイン状態は最後の要求から無操作30分で切断され（サーバーの時計を31分後へ"
                "進めた操作は全画面で SCR-004『30分間操作がなかったためログインが切れています』へ遷移）、ブラウザの時計を制限時間の"
                "20秒前（29分40秒）まで進めても警告・延長の手段が表示されない（ダイアログ・画面の変化・時間の解除/調整の項目なし、"
                "画面のスクリプトは submit・pageshow の処理だけ）。"
                f"1.3.1 情報及び関係性 {len(by_sc.get('1.3.1', []))}画面（{'・'.join(by_sc.get('1.3.1', []))}）— 商品分類一覧の"
                "親子関係（SCR-001-V01『親子関係（最大3階層）が識別できるように表示する』）を字下げ（padding-left 0px／19px）"
                "だけで表し、DOM は1つの平らな ul（入れ子のリスト・aria-level・階層を示す文字なし）で支援技術から親子関係を判別できない"
            ),
            "cause": (
                "実装が NFR-US-05（目標値 JIS X 8341-3:2016 適合レベル A）の達成基準を満たさない。"
                "(1) 2.2.1：NFR-SC-09・CMN-10 の無操作30分の切断（制限時間）に対し、終了前の警告と簡単な操作での延長"
                "（20秒以上の猶予）・解除・調整のいずれも実装されていない。例外（実時間・必須・20時間）に当たらない（"
                "警告と延長を設けても NFR-SC-09『無操作30分で無効化』・CMN-10 の切断後の振る舞いは維持できるため必須の例外ではない）。"
                "(2) 1.3.1：商品分類の階層を CSS の字下げだけで表示し、構造（入れ子のリスト等）で表していない"
            ),
            "requirement_basis": (
                "NFR-US-05（目標値『JIS X 8341-3:2016 適合レベル A』、測定条件『全画面、ENV-01』、検証方法『適合レベル A の達成基準の"
                "チェックリストで全画面を確認する』）、NFR-LG-08、UI-39、SCR-001-V01。制約として維持：NFR-SC-09、CMN-10"
            ),
            "error_location": {
                "file": "app/core/middleware.py", "line": 165,
                "function": "SessionInactivityMiddleware（無操作30分で切断。画面側の警告・延長なし）",
            },
            "additional_locations": [
                {"file": "app/web/static/web/app.js", "line": 6,
                 "function": "画面のスクリプト（submit・pageshow のみ。制限時間の警告・延長の処理なし）", "defect_id": "IT-DEF-R9-001"},
                {"file": "app/web/templates/web/products.html", "line": 13,
                 "function": "category-tree（平らな ul の li.depth-N）", "defect_id": "IT-DEF-R9-002"},
                {"file": "app/web/static/web/style.css", "line": 24,
                 "function": ".category-tree .depth-2/.depth-3（字下げだけで階層を表示）", "defect_id": "IT-DEF-R9-002"},
            ],
        }
        if "2.2.1" in by_sc:
            defects.append({
                "defect_id": "IT-DEF-R9-001", "classification": "IMPLEMENTATION_ERROR", "detected_by_cases": ["IT-155"],
                "root_cause": "無操作30分のログイン状態の切断（NFR-SC-09・CMN-10）に、終了前の警告と延長（または解除・調整）の手段がない"
                              f"（JIS X 8341-3:2016 2.2.1、{len(by_sc['2.2.1'])}画面）",
                "error_location_identifiable": True,
                "error_location": {"file": "app/core/middleware.py", "line": 165},
                "screens": by_sc["2.2.1"],
                "requirement_id": "NFR-US-05, NFR-LG-08, UI-39（制約：NFR-SC-09, CMN-10）",
            })
        if "1.3.1" in by_sc:
            defects.append({
                "defect_id": "IT-DEF-R9-002", "classification": "IMPLEMENTATION_ERROR", "detected_by_cases": ["IT-155"],
                "root_cause": "商品分類一覧の親子関係を字下げだけで表示し、構造で表していない（JIS X 8341-3:2016 1.3.1、SCR-001）",
                "error_location_identifiable": True,
                "error_location": {"file": "app/web/templates/web/products.html", "line": 13},
                "screens": by_sc["1.3.1"],
                "requirement_id": "NFR-US-05, NFR-LG-08, UI-39, SCR-001-V01",
            })
    observations = [
        {"id": "IT-OBS-R9-001", "related_case": "IT-155", "requirement_id": "NFR-US-05",
         "classification": "OBSERVATION_NOT_DEFECT",
         "summary": "NFR-US-05 の目標値は JIS X 8341-3:2016（＝WCAG 2.0）適合レベル A のため、判定対象は25達成基準。委譲で示された WCAG 2.1 "
                    "適合レベル A のうち 2.1 で追加された5達成基準（2.1.4、2.5.1〜2.5.4）は参考として同じ方法で判定・記録し、IT-155 の合否には含めない"
                    f"（参考判定：適合 {s['wcag21_reference']['conform']}、不適合 {s['wcag21_reference']['nonconform']}、該当なし "
                    f"{s['wcag21_reference']['not_applicable']}）"},
        {"id": "IT-OBS-R9-002", "related_case": "IT-155", "requirement_id": "CMN-10",
         "classification": "OBSERVATION_NOT_DEFECT",
         "summary": "2.2.1 の観測で、SCR-006 に配送先（受取人氏名『時間 制限』・電話番号）を入力し31分後に注文確定した後、再ログインで SCR-006 に戻った"
                    f"時の入力欄：{timing.get('SCR-006', {}).get('input_after_login')}（入力した値は保持されない。受取人氏名の値は画面の初期値）。"
                    "CMN-10『切断前に入力中だった内容は保持しない』の範囲で、2.2.1 の判定には使っていない"},
        {"id": "IT-OBS-R9-003", "related_case": "IT-139", "requirement_id": "NFR-OM-16",
         "classification": "OBSERVATION_NOT_DEFECT",
         "summary": "IT-139 の依存先は要件側確認（blocked-nfr-confirmation.md 4章・6章3）のとおり NFR-OM-19（本番運用手順書『問い合わせの連絡経路』）と "
                    "DIF-05 に訂正した。委譲の『NFR-OM-16（時間外の連絡の扱い）』は IT-139 自身の要件で、時間外の連絡の扱いは NFR-OM-16 本文で"
                    "確定済みのため、NOQ-03 を依存先から外す根拠として記録した（依存先にはしていない）"},
        {"id": "IT-OBS-R9-004", "related_case": None, "requirement_id": "NFR-OM-19, NFR-EN-10, NFR-MG-05",
         "classification": "OBSERVATION_NOT_DEFECT",
         "summary": "要件側確認が挙げた変更要求 CR-01（NFR-OM-19 と NOQ-01 の影響範囲）、CR-02（NFR-EN-10 の確認時期と NOQ-07 の期限の不整合）、"
                    "CR-03（本番移行計画の作成担当・期限）は要件の追跡性の不足で、本比較実験の判定と ENV-01 の実施可否を変えない。結合試験では"
                    "該当ケースの notes に参照を記録した（要件の変更は人の承認が必要で本工程では行わない）"},
        {"id": "IT-OBS-R9-005", "related_case": "IT-109〜IT-118", "requirement_id": "NFR-PF-01〜NFR-PF-16（性能・耐久）",
         "classification": "OBSERVATION_NOT_DEFECT",
         "summary": "ユーザー指示により round 9 では性能・耐久試験（IT-109〜IT-118）を再実行せず round 8 の結果（全 PASS、"
                    "execution-logs/round-8-evidence.json・round-8-junit.xml）を再利用。前提の Production Code 不変はソースの指紋（app/ のテスト以外＋_vdc.py）"
                    "c394e50f… で確認。本 round で変更したのはテストコード（test_it_nfr_browser.py の IT-155）と計画・記録のみ。"
                    "最初の全件実行は IT-117 の途中で停止（JUnit なし、結果に不使用）"},
    ]
    document = {
        "run_id": "RUN-C0-MC-20261214-001",
        "workflow_profile": "NO_DESIGN_ADDR",
        "execution_round": 9,
        "analysed_at": datetime.now(JST).isoformat(timespec="seconds"),
        "repair_cycle": 3,
        "method": (
            "AUTOMATION_BLOCKED 修正ループ cycle 3（issue UNRESOLVED-30c5d8b8ce483a25、台帳は親が記録）。要件側確認 "
            "reports/requirements/blocked-nfr-confirmation.md に従い、(1) IT-155（NFR-US-05）を全14画面×JIS X 8341-3:2016 適合レベルA "
            "全25達成基準のチェックリストを判定する自動テストへ変更（axe-core、ブラウザ操作、DOM・計算済みスタイル・アクセシビリティツリー・送信HTML、"
            "全21状態のスクリーンショット・DOM、時間経過の観測。判定と根拠は a11y/it-155-checklist.json）、(2) IT-121・IT-122 の『ENV-01 で確認"
            "できる部分：なし』を訂正（DIF-02 前半は IT-077・IT-131 で確認済み）、(3) IT-139・IT-140 の依存先から根拠のない NOQ-03 を削除、"
            "(4) 残る BLOCKED 22件・NOT_RUN 4件に依存先・確認先・Owner・範囲外の根拠を記録。期待値は要件本文から導き、既存ケースの期待値は変更していない。"
            "全Suiteを正式に実行（execution_round 9、--online-checks）。ただしユーザー指示（Orchestrator 経由、2026-12-15）により長時間の性能・耐久試験"
            "（test_it_nfr_perf.py：IT-109〜IT-118、2時間連続の IT-117 を含む）は再実行せず（--ignore）、round 8 以降 Production Code が変わっていない"
            "（ソースの指紋 c394e50f… が round 7 の VDC 作成時・round 8 と同じ）ため round 8 の結果を evidence に再利用元つきで記録した。"
            "先に開始した全件の実行（06:52 開始）は性能試験の途中（IT-117 実行中）で同指示により停止し、JUnit が無いため結果に使っていない"
            "（コンソール execution-logs/round-9-aborted-attempt-console.txt、資源は削除済み）"
        ),
        "failures": failures,
        "defects": defects,
        "resolutions": {},
        "assertion_notes": {
            "IT-155": (
                f"判定対象 JIS X 8341-3:2016 適合レベルA 25達成基準×14画面＝{s['judgements']}判定（入力エラーの状態7を含む21状態から画面ごとに集約）。"
                f"適合 {s['conform']}、不適合 {s['nonconform']}（{', '.join(s['criteria_with_nonconformity']) or 'なし'}）、該当なし {s['not_applicable']}"
                "（理由付き：画像・音声・映像・動き・閃光がない、ログイン状態を要しない画面で制限時間なし、画面から起こせる入力エラーがない）。"
                "IT-106（axe-core）・IT-156（ブラウザ操作）の同じ実行の結果と相互参照。チェックリスト："
                "reports/integration-test/analysis/it-155-checklist-round-9.md"
            ),
        },
        "observations": observations,
        "pre_execution_checks": {
            "runs": [
                {"id": "dev1", "junit": "reports/integration-test/execution-logs/round-9-precheck-dev1-junit.xml",
                 "scope": "IT-106・IT-156・IT-155", "tests": 3, "failed": ["IT-155"]},
                {"id": "dev2", "junit": "reports/integration-test/execution-logs/round-9-precheck-dev2-junit.xml",
                 "scope": "IT-106・IT-156・IT-155", "tests": 3, "failed": ["IT-155"]},
                {"id": "dev3", "junit": "reports/integration-test/execution-logs/round-9-precheck-dev3-junit.xml",
                 "scope": "IT-106・IT-156・IT-155", "tests": 3, "failed": ["IT-155"]},
            ],
            "note": "新規テスト IT-155 の開発確認（正式な実行結果ではなく、evidence・PASS率に含めない）。3回とも同じ不適合11件（2.2.1×10画面、1.3.1×SCR-001）。"
                    "dev1→dev2：2.2.1 の観測で管理者のログインを最初の使用時へ変更し、SCR-006 の再ログイン後の入力欄を値で記録（記録のみ）。"
                    "dev2→dev3：4.1.2 のアクセシビリティツリーの対象を役割名ではなく DOM の操作部品（a[href]・button・input・select・textarea）で選ぶよう変更"
                    "（日付入力の役割 Date が対象外だった）。判定規則・期待結果の変更なし",
        },
    }
    (REPORTS / "analysis" / "round-9.json").write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"failed": failed, "defects": [d["defect_id"] for d in defects], "by_sc": by_sc}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
