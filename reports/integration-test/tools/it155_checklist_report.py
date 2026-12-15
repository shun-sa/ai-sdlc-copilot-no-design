# trace: NFR-US-05
"""IT-155 checklist report (round 9, round 10 with --round 10): JIS X 8341-3:2016 level A success criteria x every screen.

Reads the artefact written by the formal run (a11y/it-155-checklist.json, produced by
app/tests/integration/test_it_nfr_browser.py::test_it_155_level_a_checklist_on_every_screen) and writes
analysis/it-155-checklist-round-9.json / .md.  Nothing is judged here: verdicts, reasons and evidence are copied
from the artefact of the run; this tool only tabulates them and adds the requirement references.

Usage (repository root):
    python reports/integration-test/tools/it155_checklist_report.py [--artifacts reports/integration-test/execution-logs/round-9-artifacts]
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / "reports" / "integration-test"
MARK = {"適合": "○", "不適合": "×", "該当なし": "－", None: "?"}
METHOD = {
    "1.1.1": "DOM（img・svg・canvas・object・embed・iframe・area・input[type=image]、背景画像・生成内容）、axe",
    "1.2.1": "DOM（video・audio・object・embed・iframe）",
    "1.2.2": "DOM（video・audio・object・embed・iframe）",
    "1.2.3": "DOM（video・audio・object・embed・iframe）",
    "1.3.1": "DOM（見出し、表の th/scope、ラベルの関連付け、fieldset/legend、字下げで階層を示すリスト、見出しの体裁の文字）、axe、スクリーンショット",
    "1.3.2": "計算済みスタイル（order・reverse・rtl・absolute/fixed・float・grid 配置）、Tab 順",
    "1.3.3": "画面の全文（形・大きさ・位置・色・音の表現）",
    "1.4.1": "計算済みスタイル（文中リンクの下線・枠、フォーカス時の outline）、スクリーンショット",
    "1.4.2": "DOM（audio・video）",
    "2.1.1": "ブラウザ操作（Tab で全操作部品に到達）、DOM（on属性・独自の役割）、登録されたイベント、IT-107（キーボードだけの操作）",
    "2.1.2": "ブラウザ操作（Tab・Shift+Tab で画面外へ抜ける、同じ要素の連続保持10回未満）、IT-156",
    "2.2.1": "ブラウザ操作（ブラウザの時計を29分40秒進める）、サーバーの時計を31分後へ進めた操作、画面上の解除・延長の手段の文言",
    "2.2.2": "DOM（animation・marquee・blink・video・meta refresh）、IT-156",
    "2.3.1": "DOM（animation・marquee・blink・video）、IT-156",
    "2.4.1": "DOM（header・nav の名前・main・main の最初の見出し h1）",
    "2.4.2": "document.title と UI要件の画面名",
    "2.4.3": "ブラウザ操作（Tab・Shift+Tab の順序＝DOM順）、正の tabindex、IT-156",
    "2.4.4": "DOM（全リンクの文言・行き先・ナビゲーションの名前）、axe",
    "3.1.1": "html の lang、axe",
    "3.2.1": "ブラウザ操作（フォーカス移動中の遷移・新しいウィンドウ・ダイアログ・URL変化）、IT-156",
    "3.2.2": "ブラウザ操作（全入力項目を1つずつ変更した後の遷移・新しいウィンドウ・ダイアログ・URL変化）、IT-156",
    "3.3.1": "入力エラーの状態（SCR-002・003・004・005・006・102・103）の DOM（role=alert・項目名と理由）、スクリーンショット",
    "3.3.2": "DOM（表示されたラベル・legend・必須の表示）",
    "4.1.1": "送信HTMLの構文（開始・終了タグ、入れ子、属性・id の重複）、DOM と送信HTMLの要素数の比較",
    "4.1.2": "アクセシビリティツリー（DevTools プロトコル：全操作部品の役割・名前）、DOM（独自の役割）、axe",
    "2.1.4": "登録されたイベント（keydown・keyup・keypress）、accesskey",
    "2.5.1": "登録されたイベント（touch・pointermove・gesture・wheel）",
    "2.5.2": "登録されたイベント（mousedown・pointerdown・touchstart）",
    "2.5.3": "DOM（aria-label・aria-labelledby・title による名前の上書き）",
    "2.5.4": "登録されたイベント（devicemotion・deviceorientation）",
}
DEFECT_OF = {"2.2.1": "IT-DEF-R9-001", "1.3.1": "IT-DEF-R9-002"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--round", type=int, default=9)
    parser.add_argument("--artifacts", default=None)
    args = parser.parse_args()
    args.artifacts = args.artifacts or f"reports/integration-test/execution-logs/round-{args.round}-artifacts"
    base = ROOT / args.artifacts / "a11y"
    source = base / "it-155-checklist.json"
    data = json.loads(source.read_text(encoding="utf-8"))
    criteria = data["criteria"]
    screens = data["screens"]
    checklist = data["checklist"]
    matrix, per_criterion = [], []
    for item in criteria:
        sc = item["sc"]
        row = {"sc": sc, "name": item["name"], "jis_x_8341_3_2016": item["jis_x_8341_3_2016"],
               "method": METHOD[sc], "verdicts": {}}
        counts = {"適合": 0, "不適合": 0, "該当なし": 0}
        for scr in screens:
            cell = checklist[scr][sc]
            row["verdicts"][scr] = {
                "verdict": cell["verdict"],
                "states": {state: {"verdict": v["verdict"], "reason": v["reason"]}
                           for state, v in cell["states"].items()},
            }
            counts[cell["verdict"]] += 1
        matrix.append(row)
        per_criterion.append({"sc": sc, "name": item["name"], "jis": item["jis_x_8341_3_2016"], **counts})
    jis = [p for p in per_criterion if p["jis"]]
    extra = [p for p in per_criterion if not p["jis"]]
    nonconformities = []
    for scr, sc, verdict, reasons in data["nonconformities"]:
        nonconformities.append({"screen": scr, "sc": sc, "verdict": verdict, "reasons": reasons,
                                "defect_id": DEFECT_OF.get(sc),
                                "requirement_id": "NFR-US-05, NFR-LG-08, UI-39"
                                + (", SCR-001-V01" if sc == "1.3.1" and scr == "SCR-001" else "")
                                + (", NFR-SC-09, CMN-10（制約として維持）" if sc == "2.2.1" else "")})
    reference_nc = [
        {"screen": scr, "sc": row["sc"]}
        for row in matrix if not row["jis_x_8341_3_2016"]
        for scr, cell in row["verdicts"].items() if cell["verdict"] == "不適合"
    ]
    files = sorted(p.relative_to(ROOT).as_posix() for p in (base / "it-155").glob("*") if p.is_file())
    document = {
        "case_id": "IT-155",
        "requirement_id": "NFR-US-05",
        "expected_result": "全14画面で JIS X 8341-3:2016 適合レベルA の全達成基準に適合（不適合0件、該当なしは理由付き）",
        "standard": data["standard"],
        "source": {"path": source.relative_to(ROOT).as_posix(), "sha256": sha256(source)},
        "judged_by": "結合試験の自動テスト（判定規則はテストコード、根拠は各状態の採取結果）。要件は実施者を指定していない（"
                     "reports/requirements/blocked-nfr-confirmation.md 4章 IT-155）",
        "states": data["states"],
        "summary": {
            "jis_criteria": len(jis),
            "screens": len(screens),
            "judgements": len(jis) * len(screens),
            "conform": sum(p["適合"] for p in jis),
            "nonconform": sum(p["不適合"] for p in jis),
            "not_applicable": sum(p["該当なし"] for p in jis),
            "criteria_with_nonconformity": [p["sc"] for p in jis if p["不適合"]],
            "wcag21_reference": {"criteria": len(extra), "conform": sum(p["適合"] for p in extra),
                                 "nonconform": sum(p["不適合"] for p in extra),
                                 "not_applicable": sum(p["該当なし"] for p in extra)},
        },
        "per_criterion": per_criterion,
        "nonconformities": nonconformities,
        "wcag21_reference_nonconformities": reference_nc,
        "time_limits": data["time_limits"],
        "time_limit_controls_on_screens": data["time_limit_controls_on_screens"],
        "cross_reference": data["cross_reference"],
        "matrix": matrix,
        "evidence_files": files,
    }
    out = REPORTS / "analysis" / f"it-155-checklist-round-{args.round}.json"
    out.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    s = document["summary"]
    lines = [
        f"# IT-155 適合レベルA チェックリスト（RUN-C0-MC-20261214-001・execution_round {args.round}）", "",
        f"- 要件：NFR-US-05（目標値 JIS X 8341-3:2016 適合レベル A、検証方法『適合レベル A の達成基準のチェックリストで全画面を確認する』）、NFR-LG-08、UI-39",
        f"- 対象：全{s['screens']}画面（SCR-001〜SCR-010、SCR-101〜SCR-103、SCR-901）と入力エラーの状態7（計{len(data['states'])}状態）、環境 ENV-01 相当の live_server・Microsoft Edge",
        f"- 判定：JIS X 8341-3:2016（＝WCAG 2.0）適合レベルA 全{s['jis_criteria']}達成基準 × {s['screens']}画面 = {s['judgements']}判定："
        f"適合 {s['conform']}、不適合 {s['nonconform']}、該当なし {s['not_applicable']}",
        f"- WCAG 2.1 で追加された適合レベルA 5達成基準（参考）：適合 {s['wcag21_reference']['conform']}、不適合 {s['wcag21_reference']['nonconform']}、"
        f"該当なし {s['wcag21_reference']['not_applicable']}",
        f"- 根拠の原本：{document['source']['path']}（sha256 {document['source']['sha256'][:16]}…）。各状態のスクリーンショット・送信HTML・DOM は同じフォルダーの it-155/",
        "- 判定者：結合試験の自動テスト（判定規則はテストコード、根拠は採取結果）。要件は実施者を指定していない（blocked-nfr-confirmation.md 4章）", "",
        "凡例：○ 適合、× 不適合、－ 該当なし（理由は JSON の matrix）", "",
        "| 達成基準 | 名称 | " + " | ".join(screens) + " | 方法 |",
        "|---|---|" + "---|" * len(screens) + "---|",
    ]
    for row in matrix:
        marks = " | ".join(MARK[row["verdicts"][scr]["verdict"]] for scr in screens)
        lines.append(f"| {row['sc']}{'' if row['jis_x_8341_3_2016'] else '（参考）'} | {row['name']} | {marks} | {row['method']} |")
    lines += ["", "## 不適合（IMPLEMENTATION_ERROR として親へ返却）", "",
              "| 画面 | 達成基準 | Defect | 要件ID | 根拠 |", "|---|---|---|---|---|"]
    for n in nonconformities:
        lines.append(f"| {n['screen']} | {n['sc']} | {n['defect_id']} | {n['requirement_id']} | {'; '.join(dict.fromkeys(n['reasons'])).replace('|', '／')[:300]} |")
    lines += ["", "## 2.2.1 の観測（ブラウザの時計を29分40秒進めた後の警告の有無、サーバーの時計31分後の操作）", "",
              "| 画面 | 制限時間前の警告・延長 | 延長の操作（round 10〜） | 31分後の操作の遷移先 | メッセージ | 再ログイン後 |", "|---|---|---|---|---|---|"]
    for scr, t in data["time_limits"].items():
        if scr == "visitor":
            continue
        ext = t.get("extension")
        ext_text = (f"{'・'.join(ext['control']) or 'なし'}：応答 {ext['status']}、最初の要求から31分後の画面要求 "
                    f"{ext.get('request_31_minutes_after_first')}、延長 {'成立' if ext['extended'] else '不成立'}") if ext else "未観測"
        warn = ("あり：" + t.get("warning_text", "").replace("\n", " ／ ")[:120]) if t["warning_or_extension_before_limit"] else "なし"
        lines.append(f"| {scr} | {warn} | {ext_text} | {t['landed']} | {t['message']} | {t.get('after_login', '-')} |")
    lines += ["", f"来訪者の操作（制限時間なし）：{data['time_limits']['visitor']}。画面上の解除・調整・延長の文言：{data['time_limit_controls_on_screens'] or 'なし'}", "",
              f"相互参照：IT-106（axe-core wcag2a の画面別違反件数）{data['cross_reference']['it-106']}、IT-156 の成果物 {'あり' if data['cross_reference']['it-156'] else 'なし'}", ""]
    (REPORTS / "analysis" / f"it-155-checklist-round-{args.round}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(document["summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
