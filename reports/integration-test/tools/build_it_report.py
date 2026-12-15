"""Write integration-test-report.json / .md (summary of RUN-C0-20261215-001) from the plan, evidence, coverage,
error report and the first-execution / completion item-table index. Run after the completion snapshot.

Usage (repository root): python reports/integration-test/tools/build_it_report.py
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "reports/integration-test"


def read(name: str) -> dict:
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def stage_counts(plan, results, stage=None):
    rows = [c for c in plan["cases"] if stage is None or c["generation_stage"] == stage]
    values = [results[c["case_id"]]["result"] for c in rows]
    return {"total": len(rows), "execution_targets": sum(1 for v in values if v != "EXCLUDED"),
            "excluded": values.count("EXCLUDED"), "passed": values.count("PASS"), "failed": values.count("FAIL"),
            "error": values.count("ERROR"), "blocked": values.count("BLOCKED"), "not_run": values.count("NOT_RUN")}


def main() -> int:
    plan, evidence = read("integration-test-plan.json"), read("integration-test-evidence.json")
    coverage, comparison, errors = read("coverage-gap-report.json"), read("case-comparison.json"), read("error-report.json")
    index = read("integration-test-item-snapshots.json")
    triage = json.loads((OUT / "tools/triage.json").read_text(encoding="utf-8"))
    results = {r["case_id"]: r for r in evidence["case_results"]}
    summary = evidence["execution_summary"]
    unresolved = [e for e in errors["errors"] if not e["resolved"]]
    defects = evidence["defects"]
    report = {
        "run_id": plan["run_id"], "workflow_profile": "NO_DESIGN_ADDR", "phase": "INTEGRATION_TEST",
        "execution_scope": evidence["execution_scope"], "completion_basis": "EXPERIMENT_EXECUTION_TARGETS",
        "status": "PASS" if not unresolved and summary["execution_pass_rate"] == 100.0 else "FAIL",
        "execution_round": evidence["execution_round"],
        "test_summary": {"ai_initial": stage_counts(plan, results, "INITIAL"),
                         "ai_gap_fill": stage_counts(plan, results, "GAP_FILL"),
                         "external": {"total": 0, "passed": 0, "failed": 0, "blocked": 0},
                         "total": stage_counts(plan, results)},
        "pass_rates": {"all_planned_pass_rate": summary["all_planned_pass_rate"],
                       "execution_pass_rate": summary["execution_pass_rate"],
                       "planned_total": summary["planned_total"], "execution_target_total":
                       summary["execution_target_total"], "excluded_total": summary["excluded_total"]},
        "rounds": evidence["rounds"],
        "item_snapshots": {"index": "reports/integration-test/integration-test-item-snapshots.json",
                           "start": index.get("start"), "completion": index.get("completion"),
                           "comparison": index.get("comparison")},
        "coverage": {"initial_metrics": coverage["initial_metrics"], "final_metrics": coverage["final_metrics"],
                     "gaps": coverage["gaps"], "design_vs_execution": coverage["design_vs_execution"],
                     "case_comparison_summary": comparison["summary"]},
        "criteria_coverage": evidence["criteria_coverage"],
        "errors": {"total_case_failures": errors["summary"]["total_errors"],
                   "by_cause": errors["summary"]["errors_by_cause"], "unresolved": len(unresolved),
                   "unique_causes": sorted({e["unique_defect"] for e in errors["errors"]})},
        "defects": {"total": len(defects), "common": 0, "ai_only": len(defects), "external_only": 0,
                    "unresolved": sum(1 for d in defects if not d["resolved"]),
                    "items": [{k: d[k] for k in ("defect_id", "classification", "requirement_id", "severity",
                                                  "root_cause", "error_location", "recommended_route", "resolved")}
                              for d in defects]},
        "carried_over_findings": triage.get("carried_over_findings", []),
        "observations": triage.get("observations", []),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    (OUT / "integration-test-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                                                      encoding="utf-8")
    ts = report["test_summary"]
    comp = index.get("comparison") or {}
    lines = [
        "# 結合試験報告（RUN-C0-20261215-001 / INTEGRATION_TEST）", "",
        f"- workflow_profile: NO_DESIGN_ADDR（C0）／ completion_basis: EXPERIMENT_EXECUTION_TARGETS（全NFR達成ではない）",
        f"- execution_scope: {report['execution_scope']['scope_id']}（{report['execution_scope']['path']}, sha256 "
        f"{report['execution_scope']['sha256']}）",
        f"- 判定: **{report['status']}**（最終 execution_round={report['execution_round']}）", "",
        "## 件数・PASS率", "",
        "| 区分 | 計画 | 実施対象 | 除外 | PASS | FAIL | ERROR | BLOCKED | NOT_RUN |", "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for label, key in (("AI INITIAL", "ai_initial"), ("AI GAP_FILL", "ai_gap_fill"), ("合計", "total")):
        row = ts[key]
        lines.append(f"| {label} | {row['total']} | {row['execution_targets']} | {row['excluded']} | {row['passed']} | "
                     f"{row['failed']} | {row['error']} | {row['blocked']} | {row['not_run']} |")
    lines += ["", f"- 全計画PASS率（PASS÷全計画{summary['planned_total']}件）: {summary['all_planned_pass_rate']}%",
              f"- 実施対象PASS率（PASS÷実施対象{summary['execution_target_total']}件）: {summary['execution_pass_rate']}%",
              f"- 除外（EXCLUDED、実行なし）: {summary['excluded_total']}件", "",
              "## 初回（round 1）と完了時の比較", "",
              f"- 初回: 全計画 {comp.get('first_execution_pass_rate')}% ／ 実施対象 {comp.get('first_execution_target_pass_rate')}%",
              f"- 完了時: 全計画 {comp.get('completion_pass_rate')}% ／ 実施対象 {comp.get('completion_target_pass_rate')}%",
              f"- 差分: 全計画 {comp.get('pass_rate_change_points')}pt ／ 実施対象 {comp.get('execution_pass_rate_change_points')}pt",
              f"- 追加項目: {comp.get('added_case_ids')}", "", "## ラウンド別", "",
              "| round | 実施対象PASS率 | 全計画PASS率 | PASS | 非PASS |", "| --- | --- | --- | --- | --- |"]
    for row in evidence["rounds"]:
        lines.append(f"| {row['execution_round']} | {row['execution_pass_rate']}% | {row['all_planned_pass_rate']}% | "
                     f"{row['passed']} | {', '.join(row['non_pass']) or '-'} |")
    lines += ["", "## Coverage", "",
              f"- Required Coverage: {coverage['initial_metrics']['required']} キー（全要件×検証観点、FR は正常系・異常系）",
              f"- AI INITIAL Coverage: {coverage['initial_metrics']['ai_initial_coverage_rate']}%（MISSING "
              f"{coverage['initial_metrics']['missing']}）／ 最終: {coverage['final_metrics']['final_coverage_rate']}%",
              f"- ケース設計の網羅: {coverage['design_vs_execution']['case_design_coverage_keys']} キー ／ 実施対象キー "
              f"{coverage['design_vs_execution']['execution_target_keys']} ／ 除外キー {coverage['design_vs_execution']['excluded_keys']}",
              "- External: NOT_PROVIDED（件数0、率 null）", "", "## 不具合（Unique Defect）", ""]
    for d in defects:
        lines.append(f"- {d['defect_id']} [{d['classification']} / {d['severity']} / {'解決' if d['resolved'] else '未解決'}] "
                     f"{d['requirement_id']}: {d['root_cause']}（箇所: {d['error_location']}、対応先: {d['recommended_route']}）")
    lines += ["", "## エラー（ケース失敗）の原因別集計", "", f"- {errors['summary']['errors_by_cause']}（詳細は error-report.md）",
              "", "## 引継ぎ事項への対応", ""]
    for item in report["carried_over_findings"]:
        limits = f"（制約: {item['limits']}）" if item.get("limits") else ""
        lines.append(f"- {item['id']} [{item['status']}]: {item['handling']}{limits}")
    if report["observations"]:
        lines += ["", "## 観察事項（不合格ではない）", ""] + [f"- {o['id']} [{o['route']}]: {o['detail']}"
                                                         for o in report["observations"]]
    (OUT / "integration-test-report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "pass_rates": report["pass_rates"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
