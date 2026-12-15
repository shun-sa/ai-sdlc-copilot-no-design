# trace: NFR-OM-06
"""Builds the integration test reports from the plan, required coverage, AI INITIAL and the current evidence.

Outputs (reports/integration-test): case-comparison.json, coverage-gap-report.json, error-report.json/.md,
integration-test-report.json/.md.  Values are derived from the saved artefacts only (no hand-entered counts).

Usage (repository root):
    python reports/integration-test/tools/build_reports.py
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / "reports" / "integration-test"
RUN_ID = "RUN-C0-MC-20261214-001"
PROFILE = "NO_DESIGN_ADDR"
ID_RE = re.compile(r"\b(?:FR|NFR-[A-Z]{2}|IFR|SCR)-\d{2,3}\b")
AC_RE = re.compile(r"AC-UC-(\d{3})-(\d{3})(?:[/〜~](\d{3}))?((?:/\d{3})*)")


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, value) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pct(part: int, whole: int) -> float:
    return 100.0 if whole == 0 else round(part / whole * 100.0, 2)


def keys_of(case) -> set[str]:
    keys = set(case.get("coverage_keys") or [])
    if case.get("coverage_key"):
        keys.add(case["coverage_key"])
    return keys


def ac_ids(text: str) -> set[str]:
    found = set()
    for match in re.finditer(r"AC-UC-(\d{3})-([0-9/〜~]+)", text):
        uc, rest = match.group(1), match.group(2)
        for part in re.split(r"/", rest):
            if not part:
                continue
            if "〜" in part or "~" in part:
                low, high = re.split(r"[〜~]", part)[:2]
                if low.isdigit() and high.isdigit():
                    found.update(f"AC-UC-{uc}-{n:03d}" for n in range(int(low), int(high) + 1))
            elif part.isdigit() and len(part) == 3:
                found.add(f"AC-UC-{uc}-{part}")
    return found


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--validation", default="reports/integration-test/validation-result.json",
                        help="validator result to quote in the report (optional)")
    args = parser.parse_args()

    plan = read(REPORTS / "integration-test-plan.json")
    initial = read(REPORTS / "ai-initial-cases.json")
    required_doc = read(REPORTS / "required-coverage.json")
    evidence = read(REPORTS / "integration-test-evidence.json")
    required = required_doc["required_coverage"]
    required_keys = [item["coverage_key"] for item in required]
    cases = plan["cases"]
    initial_ids = {case["case_id"] for case in initial["cases"]}
    by_key_initial, by_key_gap = {}, {}
    for case in cases:
        target = by_key_initial if case["generation_stage"] == "INITIAL" else by_key_gap
        for key in keys_of(case):
            target.setdefault(key, []).append(case["case_id"])
    initial_covered = {key for key in required_keys if key in by_key_initial}
    missing = [key for key in required_keys if key not in by_key_initial]
    final_covered = {key for key in required_keys if key in by_key_initial or key in by_key_gap}
    final_missing = [key for key in required_keys if key not in final_covered]
    results = {item["case_id"]: item for item in evidence["case_results"]}

    # ---------------- case-comparison.json ----------------
    items = []
    for item in required:
        key = item["coverage_key"]
        items.append({
            "coverage_id": item["coverage_id"],
            "coverage_key": key,
            "requirement_id": item["requirement_id"],
            "related_adr": None,
            "classification": "AI_ONLY" if key in initial_covered else "MISSING",
            "ai_initial_cases": by_key_initial.get(key, []),
            "ai_gap_fill_cases": by_key_gap.get(key, []),
            "external_cases": [],
            "final_covered": key in final_covered,
        })
    comparison = {
        "run_id": RUN_ID,
        "workflow_profile": PROFILE,
        "note": "外部（人手）結合試験項目の入力は廃止。COMMON/EXTERNAL_ONLYは互換のため0。MISSINGはAI INITIALで未網羅（GAP_FILLで補完済みかはai_gap_fill_casesで示す）",
        "summary": {"required": len(required_keys), "common": 0, "ai_only": len(initial_covered),
                    "external_only": 0, "missing": len(missing),
                    "ai_initial_cases": len(initial_ids), "ai_gap_fill_cases": sum(1 for c in cases if c["generation_stage"] == "GAP_FILL"),
                    "external_cases": 0},
        "items": items,
    }
    write(REPORTS / "case-comparison.json", comparison)

    # ---------------- coverage-gap-report.json ----------------
    expected_fr = [line.strip() for line in (ROOT / "docs/requirements/expected-fr.txt").read_text(encoding="utf-8").splitlines()
                   if line.strip() and not line.startswith("#")]
    plan_ids = Counter()
    for case in cases:
        for rid in ID_RE.findall(case["requirement_id"]):
            plan_ids[rid] += 1
    fr_rows = []
    for fr in expected_fr:
        member = [c["case_id"] for c in cases if fr in ID_RE.findall(c["requirement_id"])]
        fr_rows.append({"requirement_id": fr, "cases": member,
                        "required_coverage_keys": [i["coverage_key"] for i in required if i["requirement_id"] == fr],
                        "final_results": {cid: results.get(cid, {}).get("result", "NOT_RUN") for cid in member},
                        "covered": bool(member),
                        "all_pass": bool(member) and all(results.get(cid, {}).get("result") == "PASS" for cid in member)})
    gaps = []
    for key in missing:
        item = next(i for i in required if i["coverage_key"] == key)
        gaps.append({"coverage_key": key, "coverage_id": item["coverage_id"], "requirement_id": item["requirement_id"],
                     "integration_point": item["integration_point"], "condition": item.get("condition"),
                     "reason": "AI INITIAL（ai-initial-cases.json）にこのcoverage_keyを持つケースがない",
                     "filled_by_gap_fill": by_key_gap.get(key, []),
                     "final_status": "FILLED" if key in final_covered else "MISSING"})
    coverage = {
        "run_id": RUN_ID,
        "workflow_profile": PROFILE,
        "derived_from": required_doc.get("derived_from"),
        "required_coverage": required,
        "initial_metrics": {"required": len(required_keys), "common": 0, "ai_only": len(initial_covered),
                            "external_only": 0, "missing": len(missing),
                            "ai_initial_coverage_rate": pct(len(initial_covered), len(required_keys)),
                            "external_coverage_rate": None,
                            "combined_initial_coverage_rate": pct(len(initial_covered), len(required_keys))},
        "final_metrics": {"covered": len(final_covered), "missing": len(final_missing),
                          "final_coverage_rate": pct(len(final_covered), len(required_keys))},
        "gaps": gaps,
        "final_missing": final_missing,
        "expected_fr": {"source": "docs/requirements/expected-fr.txt", "total": len(expected_fr),
                        "with_integration_cases": sum(1 for r in fr_rows if r["covered"]),
                        "all_cases_pass": sum(1 for r in fr_rows if r["all_pass"]), "rows": fr_rows},
    }
    write(REPORTS / "coverage-gap-report.json", coverage)

    # ---------------- error-report.json / .md ----------------
    analyses = {}
    for path in sorted((REPORTS / "analysis").glob("round-*.json")):
        data = read(path)
        analyses[data["execution_round"]] = data
    current_round = evidence["execution_round"]
    errors = []
    for number in sorted(analyses):
        if number > current_round:
            continue
        for case_id, failure in analyses[number].get("failures", {}).items():
            case = next(c for c in cases if c["case_id"] == case_id)
            locations = [failure["error_location"], *failure.get("additional_locations", [])]
            defect_ids = sorted({failure["defect_id"], *[l["defect_id"] for l in failure.get("additional_locations", []) if l.get("defect_id")]})
            resolution, resolution_round = [], None
            for later in sorted(analyses):
                if number < later <= current_round:
                    found = [analyses[later].get("resolutions", {}).get(d) for d in defect_ids]
                    found = [r for r in found if r]
                    if found:
                        resolution, resolution_round = found, later
            if resolution_round is not None and resolution_round < current_round:
                old = read(REPORTS / "execution-logs" / f"round-{resolution_round}-evidence.json")
                judged_result = next(c["result"] for c in old["case_results"] if c["case_id"] == case_id)
            else:
                judged_result = results[case_id]["result"]
            resolved = bool(resolution) and judged_result == "PASS" and current_round > number
            errors.append({
                "error_id": f"IT-ERR-R{number}-{case_id}",
                "case_id": case_id,
                "origin": case["origin"],
                "generation_stage": case["generation_stage"],
                "requirement_id": case["requirement_id"],
                "related_adr": None,
                "integration_point": case["integration_point"],
                "execution_round": number,
                "result": "FAIL",
                "classification": failure["classification"],
                "cause": failure["cause"],
                "actual": failure["actual"],
                "requirement_basis": failure.get("requirement_basis"),
                "error_location_identifiable": True,
                "error_location": locations,
                "defect_ids": defect_ids,
                "resolution": resolution,
                "resolved": resolved,
                "resolved_round": (resolution_round or current_round) if resolved else None,
            })
    unique_defects = evidence["defects"]
    error_report = {
        "run_id": RUN_ID,
        "workflow_profile": PROFILE,
        "execution_round": current_round,
        "summary": {
            "total_errors": len(errors),
            "errors_by_origin": {"AI_GENERATED": len(errors), "EXTERNAL": 0},
            "errors_by_stage": dict(Counter(e["generation_stage"] for e in errors)),
            "errors_by_cause": dict(Counter(e["classification"] for e in errors)),
            "errors_by_round": {str(k): v for k, v in sorted(Counter(e["execution_round"] for e in errors).items())},
            "unique_defects": len(unique_defects),
            "unique_defects_by_cause": dict(Counter(d["classification"] for d in unique_defects)),
            "unique_defects_resolved": sum(1 for d in unique_defects if d["resolved"]),
            "unresolved_errors": sum(1 for e in errors if not e["resolved"]),
            "production_code_defects": sum(1 for d in unique_defects if d["classification"] == "IMPLEMENTATION_ERROR"),
            "requirement_defects": sum(1 for d in unique_defects if d["classification"] == "REQUIREMENT_ERROR"),
        },
        "errors": errors,
        "unique_defects": unique_defects,
        "observations": evidence.get("observations", []),
    }
    write(REPORTS / "error-report.json", error_report)
    md = [f"# 結合試験 エラーレポート（{RUN_ID}・{PROFILE}）", "",
          f"- 対象execution_round: {current_round}",
          f"- ケース単位のエラー件数（全round累計）: {len(errors)}（原因別 {dict(Counter(e['classification'] for e in errors))}）",
          f"- Unique Defect: {len(unique_defects)}件（原因別 {dict(Counter(d['classification'] for d in unique_defects))}）、解決 {error_report['summary']['unique_defects_resolved']}件",
          f"- Production Code不備（IMPLEMENTATION_ERROR）: {error_report['summary']['production_code_defects']}件、要件不備: {error_report['summary']['requirement_defects']}件",
          f"- 未解決エラー: {error_report['summary']['unresolved_errors']}件", "",
          "## ケース別エラー", "", "| Error ID | Case | Stage | Round | 分類 | 原因 | 箇所 | Defect | 解決 |", "|---|---|---|---|---|---|---|---|---|"]
    for e in errors:
        loc = "; ".join(f"{l['file']}:{l['line']}" for l in e["error_location"])
        md.append(f"| {e['error_id']} | {e['case_id']} | {e['generation_stage']} | {e['execution_round']} | {e['classification']} | "
                  f"{e['cause'].replace('|', '／')} | {loc} | {', '.join(e['defect_ids'])} | {'済(round ' + str(e['resolved_round']) + ')' if e['resolved'] else '未'} |")
    md += ["", "## Unique Defect", "", "| Defect | 分類 | 検出ケース | 根本原因 | 修正内容 | 再試験（対象/関連/全Suite） | 解決 |", "|---|---|---|---|---|---|---|"]
    for d in unique_defects:
        rerun = d["rerun"]
        md.append(f"| {d['defect_id']} | {d['classification']} | {', '.join(d['detected_by_cases'])} | {d['root_cause']} | "
                  f"{(d.get('resolution') or '-').replace('|', '／')} | {rerun['target_cases']}/{rerun['related_cases']}/{rerun['full_suite']} | {'済' if d['resolved'] else '未'} |")
    if evidence.get("observations"):
        md += ["", "## 参考（不具合としない観察）", ""]
        md += [f"- {o['id']}（{o['related_case']}、{o['requirement_id']}）: {o['summary']}" for o in evidence["observations"]]
    (REPORTS / "error-report.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    # ---------------- integration-test-report.json / .md ----------------
    index_path = REPORTS / "integration-test-item-snapshots.json"
    index = read(index_path) if index_path.exists() else None
    validation_path = ROOT / args.validation
    validation = read(validation_path) if validation_path.exists() else None
    stage_summary = evidence["summary_by_stage"]

    def bucket(stage):
        s = stage_summary[stage]
        return {"total": s["total"], "passed": s["passed"], "failed": s["failed"], "blocked": s["blocked"], "not_run": s["not_run"]}

    all_ac = set()
    for path in sorted((ROOT / "docs/requirements/use-cases").glob("UC-*.md")):
        all_ac.update(re.findall(r"^#{2,4} [0-9.]+ (AC-UC-\d{3}-\d{3})", path.read_text(encoding="utf-8"), re.M))
    referenced_ac = set()
    for case in cases:
        referenced_ac |= ac_ids(" ".join(str(case.get(f) or "") for f in ("title", "steps", "expected_result", "notes")))
    referenced_ac &= all_ac
    uc_rows = {}
    for ac in sorted(all_ac):
        uc = ac[3:9]
        row = uc_rows.setdefault(uc, {"uc": uc, "ac_total": 0, "ac_referenced_by_integration_cases": 0})
        row["ac_total"] += 1
        row["ac_referenced_by_integration_cases"] += ac in referenced_ac
    report = {
        "run_id": RUN_ID,
        "workflow_profile": PROFILE,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "execution_round": current_round,
        "test_summary": {
            "ai_initial": bucket("INITIAL"),
            "ai_gap_fill": bucket("GAP_FILL"),
            "external": {"total": 0, "passed": 0, "failed": 0, "blocked": 0},
            "total": {"total": evidence["summary"]["total"], "passed": evidence["summary"]["passed"],
                      "failed": evidence["summary"]["failed"] + evidence["summary"]["errors"],
                      "blocked": evidence["summary"]["blocked"], "not_run": evidence["summary"]["not_run"] + evidence["summary"]["skipped"],
                      "pass_rate": evidence["summary"]["pass_rate"]},
            "junit": {"testcases": evidence["summary"]["junit_testcases"], "passed": evidence["summary"]["junit_passed"]},
        },
        "coverage": {"required": len(required_keys), "common": 0, "ai_only": len(initial_covered), "external_only": 0,
                     "missing": len(missing), "ai_initial_coverage_rate": coverage["initial_metrics"]["ai_initial_coverage_rate"],
                     "external_coverage_rate": None,
                     "combined_initial_coverage_rate": coverage["initial_metrics"]["combined_initial_coverage_rate"],
                     "final_coverage_rate": coverage["final_metrics"]["final_coverage_rate"], "gap_fill_keys": missing},
        "requirement_coverage": {
            "expected_fr_total": len(expected_fr),
            "expected_fr_with_integration_cases": coverage["expected_fr"]["with_integration_cases"],
            "expected_fr_all_cases_pass": coverage["expected_fr"]["all_cases_pass"],
            "requirement_ids_in_plan": sorted(plan_ids),
            "uc_ac": {"ac_total_in_uc_documents": len(all_ac), "ac_referenced_by_integration_cases": len(referenced_ac),
                      "note": "ACの正本はUC詳細。結合試験ケースのexpected_resultが参照するAC数（単体試験側のAC網羅は reports/unit-test を参照）",
                      "by_uc": list(uc_rows.values())},
        },
        "defects": {"total": len(unique_defects), "common": 0, "ai_only": len(unique_defects), "external_only": 0,
                    "by_cause": dict(Counter(d["classification"] for d in unique_defects)),
                    "detected_by_stage": dict(Counter(s for d in unique_defects for s in d["detected_by_stage"])),
                    "resolved": sum(1 for d in unique_defects if d["resolved"])},
        "execution_history": evidence["execution_history"] + [{"execution_round": current_round, "summary": evidence["summary"],
                                                               "non_pass_cases": [c["case_id"] for c in evidence["case_results"] if c["result"] != "PASS"],
                                                               "started_at": evidence["execution"]["started_at"],
                                                               "finished_at": evidence["execution"]["finished_at"]}],
        "test_item_snapshots": index,
        "validation": validation and {"status": validation.get("status"), "errors": validation.get("errors"), "path": args.validation},
        "known_unresolved_inherited": evidence.get("known_unresolved_inherited"),
        "observations": evidence.get("observations", []),
        "artifacts": {name: {"path": f"reports/integration-test/{name}", "sha256": sha256(REPORTS / name)}
                      for name in ("ai-initial-cases.json", "integration-test-plan.json", "required-coverage.json",
                                   "integration-test-evidence.json", "junit.xml") if (REPORTS / name).exists()},
    }
    write(REPORTS / "integration-test-report.json", report)
    ts = report["test_summary"]
    lines = [f"# 結合試験レポート（{RUN_ID}・{PROFILE}）", "",
             "## 概要", "",
             f"- 計画: {ts['total']['total']}件（AI INITIAL {ts['ai_initial']['total']}件、AI GAP_FILL {ts['ai_gap_fill']['total']}件、外部 0件）。JUnit testcase {ts['junit']['testcases']}件",
             f"- 最終実行（execution_round={current_round}）: PASS {ts['total']['passed']} / FAIL {ts['total']['failed']} / BLOCKED {ts['total']['blocked']} / NOT_RUN {ts['total']['not_run']}、PASS率 {ts['total']['pass_rate']}%",
             f"- Required Coverage {len(required_keys)}件: AI INITIAL網羅 {len(initial_covered)}件（{coverage['initial_metrics']['ai_initial_coverage_rate']}%）、MISSING {len(missing)}件 → GAP_FILL後 {coverage['final_metrics']['final_coverage_rate']}%",
             f"- expected-fr.txt {len(expected_fr)}件中、結合試験ケースあり {coverage['expected_fr']['with_integration_cases']}件、全ケースPASS {coverage['expected_fr']['all_cases_pass']}件",
             f"- UC詳細のAC {len(all_ac)}件中、結合試験ケースが参照するAC {len(referenced_ac)}件",
             f"- Unique Defect {len(unique_defects)}件（{dict(Counter(d['classification'] for d in unique_defects))}）、解決 {report['defects']['resolved']}件", "",
             "## 実行履歴", "", "| round | 開始(UTC) | 件数 | PASS | PASS率 | 非PASS |", "|---|---|---|---|---|---|"]
    for h in report["execution_history"]:
        lines.append(f"| {h['execution_round']} | {h['started_at']} | {h['summary']['total']} | {h['summary']['passed']} | {h['summary']['pass_rate']}% | {', '.join(h['non_pass_cases']) or '-'} |")
    if index:
        lines += ["", "## 項目表スナップショット", "", f"- 開始版（初回実施後）: {index['start']['path']}（{index['start']['summary']['passed']}/{index['start']['summary']['total']}、{index['start']['summary']['pass_rate']}%）"]
        if "completion" in index:
            c = index["comparison"]
            lines += [f"- 完了版: {index['completion']['path']}（{index['completion']['summary']['passed']}/{index['completion']['summary']['total']}、{index['completion']['summary']['pass_rate']}%）",
                      f"- 比較: 初回 {c['first_execution_pass_rate']}% → 完了 {c['completion_pass_rate']}%（{c['pass_rate_change_points']:+} ポイント）、追加項目 {c['added_case_ids'] or 'なし'}"]
    lines += ["", "## ケース結果", "", "| Case | Stage | 要件 | 結果 | 分類 |", "|---|---|---|---|---|"]
    for c in evidence["case_results"]:
        lines.append(f"| {c['case_id']} | {c['generation_stage']} | {c['requirement_id']} | {c['result']} | {c['classification'] or '-'} |")
    lines += ["", "## expected-fr.txt 対応", "", "| FR | ケース | 全PASS |", "|---|---|---|"]
    for r in fr_rows:
        lines.append(f"| {r['requirement_id']} | {', '.join(r['cases'])} | {'Yes' if r['all_pass'] else 'No'} |")
    lines += ["", "## Criteria", ""] + [f"- {c['criterion']}: {c['result']}（{len(c['cases'])}ケース）" for c in evidence["criteria_coverage"]]
    lines += ["", "## 環境", "", f"- DB: {evidence['database']['engine']}（{evidence['database']['image']}、{evidence['database']['bind']}、Disposable・終了後削除）",
              f"- ENV-01: {evidence['environment']['app_under_test'][1]}、終了後 {evidence['environment']['cleanup']['env01']}",
              f"- ブラウザ: {evidence['environment']['browser']}", f"- 本番環境・本番DB・本番認証情報・本番データ: 不使用",
              "", "## 引継ぎ（既知の未解決・新しいループにしない）", "", f"- {', '.join(evidence.get('known_unresolved_inherited') or [])}"]
    if validation:
        lines += ["", "## Validator", "", f"- status: {validation.get('status')}"] + [f"  - {e}" for e in validation.get("errors", [])]
    (REPORTS / "integration-test-report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"errors": len(errors), "unique_defects": len(unique_defects), "final_coverage": coverage["final_metrics"],
                      "fr": coverage["expected_fr"]["with_integration_cases"], "ac": [len(referenced_ac), len(all_ac)]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
