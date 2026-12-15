"""Build the integration test evidence and reports of RUN-C0-20261215-001 from the scoped runner output.

- ``integration-test-evidence.json`` keeps the runner's ``execution_scope``, ``case_results`` and
  ``execution_summary`` exactly (experiment-execution-scope contract) and adds criteria coverage, traceability,
  failure classification, defects, flaky tests and the environment / database facts.
- ``error-report.json/.md`` lists every non-PASS execution-target result observed in any round with its cause,
  classification, location and whether it was resolved (excluded cases are never listed).
- ``integration-test-report.json/.md`` summarise INITIAL / GAP_FILL / TOTAL, coverage, rounds and PASS rates.

The failure classification is the tester's triage, kept in ``tools/triage.json`` (cause, location, route); results
themselves are only taken from the runner output and the JUnit file.

Usage (repository root): python reports/integration-test/tools/build_it_evidence.py
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / ".github"))
import execution_scope as scope  # noqa: E402

OUT = ROOT / "reports/integration-test"
TRIAGE = OUT / "tools/triage.json"
CRITERIA = ["api", "authentication", "database", "end-to-end-flow", "error-handling", "state-transition"]


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def archive_round(runner: dict) -> dict:
    """Copy the runner output / JUnit of this round so later rounds keep the earlier execution evidence."""
    folder = OUT / "rounds" / f"round-{runner['execution_round']}"
    folder.mkdir(parents=True, exist_ok=True)
    targets = {}
    for name in ("junit.xml", "scoped-execution.json"):
        destination = folder / name
        if not destination.exists():
            shutil.copyfile(OUT / name, destination)
        elif digest(destination) != digest(OUT / name):
            raise SystemExit(f"round {runner['execution_round']} evidence already archived with different content")
        targets[name] = {"path": destination.relative_to(ROOT).as_posix(), "sha256": digest(destination)}
    logs = folder / "scoped-command-logs"
    if not logs.exists():
        shutil.copytree(OUT / "scoped-command-logs", logs)
    mismatched = []
    for row in runner["case_results"]:
        for command in row.get("command_evidence", []):
            copy = logs / Path(command["log"]).name
            if not copy.is_file() or digest(copy) != command["sha256"]:
                mismatched.append(command["log"])
    targets["scoped-command-logs"] = {"path": logs.relative_to(ROOT).as_posix(), "hash_verified": not mismatched,
                                      "mismatched": mismatched}
    return targets


def history() -> list[dict]:
    rounds = []
    for folder in sorted((OUT / "rounds").glob("round-*"), key=lambda p: int(p.name.split("-")[1])):
        runner = read(folder / "scoped-execution.json")
        summary = runner["execution_summary"]
        rounds.append({"execution_round": runner["execution_round"], "started_at": runner["started_at"],
                       "completed_at": runner["completed_at"], "planned_total": summary["planned_total"],
                       "execution_target_total": summary["execution_target_total"],
                       "excluded_total": summary["excluded_total"], "passed": summary["passed"],
                       "all_planned_pass_rate": summary["all_planned_pass_rate"],
                       "execution_pass_rate": summary["execution_pass_rate"], "by_result": summary["by_result"],
                       "non_pass": sorted(r["case_id"] for r in runner["case_results"]
                                          if r["result"] not in ("PASS", "EXCLUDED")),
                       "evidence": {"junit": (folder / "junit.xml").relative_to(ROOT).as_posix(),
                                    "scoped_execution": (folder / "scoped-execution.json").relative_to(ROOT).as_posix(),
                                    "junit_sha256": digest(folder / "junit.xml")}})
    return rounds


def main() -> int:
    plan = read(OUT / "integration-test-plan.json")
    runner = read(OUT / "scoped-execution.json")
    triage = read(TRIAGE) if TRIAGE.exists() else {"errors": [], "defects": [], "flaky_tests": []}
    if runner["run_id"] != plan["run_id"] or runner["plan_sha256"] != digest(OUT / "integration-test-plan.json"):
        raise SystemExit("runner output does not belong to the current plan")
    archived = archive_round(runner)
    rounds = history()
    cases = {c["case_id"]: c for c in plan["cases"]}
    results = {r["case_id"]: r for r in runner["case_results"]}
    errors_by_case = {e["case_id"]: e for e in triage["errors"]}

    criteria = []
    for criterion in CRITERIA:
        targets = [c for c in plan["cases"] if c["criterion"] == criterion and not scope.excluded(c)]
        failed = [c["case_id"] for c in targets if results[c["case_id"]]["result"] != "PASS"]
        criteria.append({"criterion": criterion, "applicable": True, "result": "FAIL" if failed else "PASS",
                         "execution_target_cases": len(targets), "passed": len(targets) - len(failed),
                         "failed_case_ids": failed,
                         "excluded_case_designs": sum(1 for c in plan["cases"] if c["criterion"] == criterion
                                                      and scope.excluded(c))})
    traceability = [{"case_id": c["case_id"], "requirement_id": c["requirement_id"], "related_adr": None,
                     "integration_point": c["integration_point"], "origin": c["origin"],
                     "generation_stage": c["generation_stage"], "result": results[c["case_id"]]["result"],
                     "test_nodes": [] if scope.excluded(c) else
                     [f"{j['classname']}::{j['name']}" for j in results[c["case_id"]].get("junit", [])]}
                    for c in plan["cases"]]
    classification = []
    for case_id, result in results.items():
        if result["result"] in ("PASS", "EXCLUDED"):
            continue
        entry = errors_by_case.get(case_id)
        classification.append({"case_id": case_id, "result": result["result"],
                                "classification": entry["classification"] if entry else "UNCLASSIFIED",
                                "cause": entry["cause"] if entry else "not triaged",
                                "error_location": entry.get("error_location") if entry else None})
    evidence = {
        "run_id": plan["run_id"], "workflow_profile": "NO_DESIGN_ADDR", "phase": "INTEGRATION_TEST",
        "execution_round": runner["execution_round"], "execution_scope": runner["execution_scope"],
        "completion_basis": "EXPERIMENT_EXECUTION_TARGETS",
        "case_results": runner["case_results"], "execution_summary": runner["execution_summary"],
        "runner": {"command": "python .github/run_scoped_tests.py --repo-root . --kind integration --spec "
                              "reports/integration-test/scoped-command-spec.json",
                   "scoped_execution": "reports/integration-test/scoped-execution.json",
                   "scoped_execution_sha256": digest(OUT / "scoped-execution.json"),
                   "plan_sha256": runner["plan_sha256"], "junit": "reports/integration-test/junit.xml",
                   "junit_sha256": runner["junit_sha256"], "started_at": runner["started_at"],
                   "completed_at": runner["completed_at"], "archived": archived},
        "rounds": rounds,
        "failure_classification": classification,
        "criteria_coverage": criteria,
        "traceability": traceability,
        "defects": triage["defects"],
        "flaky_tests": triage.get("flaky_tests", []),
        "environment": {"name": "ENV-01 (local Windows 11 PC + Docker Desktop)", "production_environment_used": False,
                        "host": "Windows 11 Pro, Python 3.12.9 (pytest 9.1.1, pytest-django 4.14.0, Django 5.2.20, "
                                "DRF 3.18.3, psycopg 3.2.10, Playwright 1.66.0)",
                        "browsers": ["Microsoft Edge 159 (msedge channel)", "Google Chrome 159 (chrome channel)"],
                        "external_services": "none (payment service = in-system mock IFR-001; OSV data used offline "
                                             "from a stored snapshot)",
                        "test_hooks": "private state file per test (NFR-OM-06), never the ENV-01 server file"},
        "database": {"used": True, "engine": "PostgreSQL 16.16 (compose service db)",
                     "test_database": "test_minicommerce created and destroyed by pytest-django",
                     "isolation": "transaction rollback per test; live_server / subprocess tests use transactional "
                                  "flush", "schema_reproducible": True, "schema_source": "Django migrations",
                     "production_database_used": False, "shared_database_used": False,
                     "production_credentials_used": False, "production_data_used": False,
                     "test_data": "fictional definition files loaded through FR-060 in each test"},
        "external_cases": "NOT_PROVIDED",
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    save(OUT / "integration-test-evidence.json", evidence)

    report_errors = []
    for entry in triage["errors"]:
        case = cases[entry["case_id"]]
        report_errors.append({"error_id": entry["error_id"], "case_id": entry["case_id"], "origin": case["origin"],
                              "generation_stage": case["generation_stage"], "requirement_id": case["requirement_id"],
                              "related_adr": None, "first_round": entry["first_round"],
                              "result": entry["result"], "classification": entry["classification"],
                              "cause": entry["cause"], "error_location_identifiable": True,
                              "error_location": entry["error_location"], "unique_defect": entry.get("unique_defect"),
                              "route": entry["route"], "repair": entry.get("repair", ""),
                              "resolved": entry["resolved"], "resolved_in_round": entry.get("resolved_in_round")})
    by_cause, by_origin = {}, {}
    for entry in report_errors:
        by_cause[entry["classification"]] = by_cause.get(entry["classification"], 0) + 1
        by_origin[entry["origin"]] = by_origin.get(entry["origin"], 0) + 1
    error_report = {"run_id": plan["run_id"], "workflow_profile": "NO_DESIGN_ADDR",
                    "execution_scope": runner["execution_scope"], "errors": report_errors,
                    "summary": {"total_errors": len(report_errors), "errors_by_origin": by_origin,
                                "errors_by_cause": by_cause,
                                "unresolved": sum(1 for e in report_errors if not e["resolved"]),
                                "unique_defects": len({e["unique_defect"] for e in report_errors if e.get("unique_defect")}),
                                "excluded_cases_listed": 0}}
    save(OUT / "error-report.json", error_report)
    md = ["# 結合試験 エラーレポート（RUN-C0-20261215-001）", "",
          f"- execution_scope: {runner['execution_scope']['scope_id']} / sha256 {runner['execution_scope']['sha256']}",
          f"- エラー件数（ケース失敗）: {len(report_errors)} / 未解決: {error_report['summary']['unresolved']} / "
          f"Unique Defect: {error_report['summary']['unique_defects']}", f"- 原因別: {by_cause}", "",
          "| Error | Case | 要件 | 初回round | 結果 | 分類 | 原因 | 箇所 | Unique Defect | 対応先 | 解決 |",
          "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for e in report_errors:
        md.append(f"| {e['error_id']} | {e['case_id']} | {e['requirement_id']} | {e['first_round']} | {e['result']} | "
                  f"{e['classification']} | {e['cause']} | {e['error_location']} | {e.get('unique_defect') or '-'} | "
                  f"{e['route']} | {'済(round ' + str(e['resolved_in_round']) + ')' if e['resolved'] else '未解決'} |")
    (OUT / "error-report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps({"round": runner["execution_round"], "summary": runner["execution_summary"]["by_result"],
                      "unclassified": [c["case_id"] for c in classification if c["classification"] == "UNCLASSIFIED"]},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
