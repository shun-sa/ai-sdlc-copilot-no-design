# trace: NFR-OM-06
"""Builds reports/integration-test/integration-test-evidence.json for one execution round.

Input: the JUnit written by the actual run (run_integration.py), the run metadata (last-execution.json),
the plan, and the round analyses (reports/integration-test/analysis/round-*.json) that classify every non-PASS
case against the requirements.  The builder never invents results: a planned case without JUnit testcases is
NOT_RUN, and a non-PASS case without a classification in the analysis of the same round stops the build.

Usage (repository root):
    python reports/integration-test/tools/build_evidence.py --round 1
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / "reports" / "integration-test"
RUN_ID = "RUN-C0-MC-20261214-001"
PROFILE = "NO_DESIGN_ADDR"
CASE_RE = re.compile(r"test_it_(\d{3})")
KNOWN_UNRESOLVED = ["QR-IMPL-006", "SEC-IMP-007", "SEC-REQ-001", "QR-REQ-004"]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def junit_tests(path: Path) -> dict[str, list[dict]]:
    by_case: dict[str, list[dict]] = defaultdict(list)
    root = ET.parse(path).getroot()
    for testcase in root.iter("testcase"):
        name = testcase.get("name", "")
        match = CASE_RE.search(name)
        if not match:
            raise SystemExit(f"JUnit testcase without case id: {name}")
        if testcase.find("failure") is not None:
            node, result = testcase.find("failure"), "FAIL"
        elif testcase.find("error") is not None:
            node, result = testcase.find("error"), "ERROR"
        elif testcase.find("skipped") is not None:
            node, result = testcase.find("skipped"), "SKIPPED"
        else:
            node, result = None, "PASS"
        message = None
        if node is not None:
            lines = (node.text or "").strip().splitlines()
            message = (node.get("message") or (lines[-1] if lines else ""))[:600]
        by_case[f"IT-{match.group(1)}"].append({
            "test": f"{testcase.get('classname', '')}::{name}",
            "result": result,
            "duration_seconds": round(float(testcase.get("time") or 0), 3),
            "message": message,
        })
    return by_case


def combine(results: list[str]) -> str:
    if not results:
        return "NOT_RUN"
    for status in ("ERROR", "FAIL", "BLOCKED", "SKIPPED"):
        if status in results:
            return status
    return "PASS"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--round", type=int, required=True)
    parser.add_argument("--junit", default="reports/integration-test/junit.xml")
    parser.add_argument("--meta", default="reports/integration-test/last-execution.json")
    parser.add_argument("--plan", default="reports/integration-test/integration-test-plan.json")
    parser.add_argument("--output", default="reports/integration-test/integration-test-evidence.json")
    parser.add_argument("--reuse-round", type=int, default=None,
                        help="earlier execution_round whose recorded results are reused for --reuse-cases")
    parser.add_argument("--reuse-cases", default="", help="comma separated case ids not executed in this round")
    parser.add_argument("--reuse-reason", default="")
    args = parser.parse_args()
    reuse_cases = [c for c in args.reuse_cases.split(",") if c]
    reused_source = None
    if reuse_cases:
        reused_path = REPORTS / "execution-logs" / f"round-{args.reuse_round}-evidence.json"
        reused_source = read(reused_path)
        reused_results = {c["case_id"]: c for c in reused_source["case_results"]}
        reused_junit = REPORTS / "execution-logs" / f"round-{args.reuse_round}-junit.xml"

    plan_path, junit_path, meta_path = ROOT / args.plan, ROOT / args.junit, ROOT / args.meta
    plan, meta = read(plan_path), read(meta_path)
    analyses = {}
    for path in sorted((REPORTS / "analysis").glob("round-*.json")):
        data = read(path)
        analyses[data["execution_round"]] = data
    current = analyses.get(args.round, {"failures": {}, "defects": [], "observations": [], "resolutions": {}})
    tests = junit_tests(junit_path)
    unknown = set(tests) - {case["case_id"] for case in plan["cases"]}
    if unknown:
        raise SystemExit(f"JUnit contains cases outside the plan: {sorted(unknown)}")

    case_results, traceability = [], []
    for case in plan["cases"]:
        case_id = case["case_id"]
        runs = tests.get(case_id, [])
        result = combine([run["result"] for run in runs])
        reused = None
        if case_id in reuse_cases:
            if runs:
                raise SystemExit(f"{case_id}: executed in this round, cannot be reused")
            old = reused_results[case_id]
            runs, result = old["tests"], old["result"]
            reused = {
                "execution_round": args.reuse_round,
                "result": old["result"],
                "evidence": f"reports/integration-test/execution-logs/round-{args.reuse_round}-evidence.json",
                "evidence_sha256": sha256(reused_path),
                "junit": f"reports/integration-test/execution-logs/round-{args.reuse_round}-junit.xml",
                "junit_sha256": sha256(reused_junit),
                "started_at": reused_source["execution"]["started_at"],
                "finished_at": reused_source["execution"]["finished_at"],
                "reason": args.reuse_reason,
            }
        manual = None
        if case["execution_type"] == "NOT_AUTOMATABLE" and not runs:
            # planned items that cannot be executed in ENV-01 / development (C10 round 3, class (c)): the plan
            # notes carry "BLOCKED: <reason>" or "NOT_RUN: <reason>"; they stay in the denominator.
            match = re.match(r"^(BLOCKED|NOT_RUN): (.+)$", case.get("notes") or "", re.S)
            if not match:
                raise SystemExit(f"{case_id}: NOT_AUTOMATABLE without 'BLOCKED:'/'NOT_RUN:' reason in the plan notes")
            manual = {"result": match.group(1), "reason": match.group(2)}
            result = manual["result"]
        entry = {
            "case_id": case_id,
            "title": case["title"],
            "origin": case["origin"],
            "generation_stage": case["generation_stage"],
            "requirement_id": case["requirement_id"],
            "related_adr": None,
            "integration_point": case["integration_point"],
            "criterion": case["criterion"],
            "execution_type": case["execution_type"],
            "expected_result": case["expected_result"],
            "result": result,
            "classification": None,
            "actual_result": "期待結果の全assertionが成立" if result == "PASS" else None,
            "duration_seconds": round(sum(run["duration_seconds"] for run in runs), 3),
            "tests": runs,
            "error_message": None,
            "error_cause": None,
            "error_location": None,
            "defect_ids": [],
        }
        if manual is not None:
            entry.update({
                "classification": "AUTOMATION_BLOCKED",
                "actual_result": f"未実施（{manual['result']}）：{manual['reason']}",
                "error_message": None,
                "error_cause": manual["reason"],
                "error_location": None,
                "defect_ids": [],
                "requirement_basis": case["expected_result"],
                "not_executed_reason": manual["reason"],
            })
        elif result != "PASS":
            failure = current["failures"].get(case_id)
            if failure is None:
                raise SystemExit(f"{case_id}: {result} without classification in analysis/round-{args.round}.json")
            entry.update({
                "classification": failure["classification"],
                "actual_result": failure["actual"],
                "error_message": next((run["message"] for run in runs if run["message"]), None)
                if runs else "JUnit testcase not found (NOT_RUN)",
                "error_cause": failure["cause"],
                "error_location": [failure["error_location"], *failure.get("additional_locations", [])],
                "defect_ids": sorted({failure["defect_id"], *[loc.get("defect_id") for loc in
                                                              failure.get("additional_locations", []) if loc.get("defect_id")]}),
                "requirement_basis": failure.get("requirement_basis"),
            })
        notes = current.get("assertion_notes", {}).get(case_id)
        if notes:
            entry["assertions"] = notes
        if reused is not None:
            entry["reused_from_round"] = reused
            entry["executed_in_this_round"] = False
            entry["actual_result"] = (f"round {args.reuse_round} の記録を使用（本 round では実行していない）："
                                      + (old.get("actual_result") or ""))
        case_results.append(entry)
        traceability.append({
            "case_id": case_id,
            "requirement_id": case["requirement_id"],
            "related_adr": None,
            "integration_point": case["integration_point"],
            "origin": case["origin"],
            "generation_stage": case["generation_stage"],
            "result": result,
            "test_functions": sorted({run["test"] for run in runs}),
        })

    result_by_case = {item["case_id"]: item["result"] for item in case_results}
    file_of_case = {}
    for item in case_results:
        for run in item["tests"]:
            file_of_case.setdefault(item["case_id"], set()).add(run["test"].split("::")[0])

    # cumulative defect registry: every unique cause detected in any round up to the current one.
    defects, seen = [], set()
    for number in sorted(analyses):
        if number > args.round:
            continue
        for defect in analyses[number].get("defects", []):
            if defect["defect_id"] in seen:
                continue
            seen.add(defect["defect_id"])
            targets = defect["detected_by_cases"]
            related = sorted({cid for cid, files in file_of_case.items()
                              if files & set().union(*(file_of_case.get(t, set()) for t in targets))})
            resolution, resolution_round = None, None
            for later in sorted(analyses):
                if number < later <= args.round and defect["defect_id"] in analyses[later].get("resolutions", {}):
                    resolution, resolution_round = analyses[later]["resolutions"][defect["defect_id"]], later
            # the re-execution that proved a resolution is evaluated on the evidence of that round (later rounds
            # may fail for other causes and must not re-open a defect that was already fixed and re-tested).
            judged_round = resolution_round if resolution_round is not None else args.round
            if judged_round != args.round:
                old = read(REPORTS / "execution-logs" / f"round-{judged_round}-evidence.json")
                judged = {c["case_id"]: c["result"] for c in old["case_results"]}
                related = [c for c in related if c in judged]
            else:
                judged = result_by_case
            target_pass = all(judged.get(t) == "PASS" for t in targets)
            related_pass = all(judged.get(c) == "PASS" for c in related)
            full_pass = all(value == "PASS" for value in judged.values())
            rerun_done = judged_round > number
            defects.append({
                **defect,
                "detection_source": "AI_ONLY_DEFECT",
                "detected_by_stage": sorted({next(c["generation_stage"] for c in plan["cases"] if c["case_id"] == t)
                                             for t in targets}),
                "detected_round": number,
                "resolution": resolution,
                "resolved": bool(rerun_done and resolution and target_pass),
                "resolved_round": judged_round if rerun_done and resolution and target_pass else None,
                "rerun": {
                    "round": judged_round if rerun_done else None,
                    "target_cases": ("PASS" if target_pass else "FAIL") if rerun_done else "NOT_RUN",
                    "related_cases": ("PASS" if related_pass else "FAIL") if rerun_done else "NOT_RUN",
                    "related_case_ids": related,
                    "full_suite": ("PASS" if full_pass else "FAIL") if rerun_done else "NOT_RUN",
                },
            })
    for defect in current.get("defects", []):
        if defect["defect_id"] not in seen:
            raise SystemExit(f"defect {defect['defect_id']} not registered")

    criteria = sorted(path.name.replace(".criterion.md", "") for path in
                      (ROOT / ".github/skills/integration-test/criteria").glob("*.criterion.md"))
    criteria_coverage = []
    for criterion in criteria:
        members = [item for item in case_results if item["criterion"] == criterion]
        passed = all(item["result"] == "PASS" for item in members)
        criteria_coverage.append({
            "criterion": criterion,
            "applicable": True,
            "result": "PASS" if members and passed else "FAIL",
            "cases": [item["case_id"] for item in members],
            "failed_cases": [item["case_id"] for item in members if item["result"] != "PASS"],
        })

    counts = defaultdict(int)
    for item in case_results:
        counts[item["result"]] += 1
    total = len(case_results)
    summary = {
        "total": total,
        "passed": counts["PASS"],
        "failed": counts["FAIL"],
        "errors": counts["ERROR"],
        "blocked": counts["BLOCKED"],
        "skipped": counts["SKIPPED"],
        "not_run": counts["NOT_RUN"],
        "pass_rate": round(100 * counts["PASS"] / total, 2),
        "junit_testcases": sum(len(v) for v in tests.values()),
        "junit_passed": sum(1 for v in tests.values() for run in v if run["result"] == "PASS"),
        "reused_cases": len(reuse_cases),
        "reused_from_round": args.reuse_round if reuse_cases else None,
        "executed_cases_this_round": total - len(reuse_cases),
    }
    by_stage = {}
    for stage in ("INITIAL", "GAP_FILL"):
        members = [item for item in case_results if item["generation_stage"] == stage]
        by_stage[stage] = {
            "total": len(members),
            "passed": sum(1 for item in members if item["result"] == "PASS"),
            "failed": sum(1 for item in members if item["result"] in ("FAIL", "ERROR")),
            "blocked": sum(1 for item in members if item["result"] == "BLOCKED"),
            "not_run": sum(1 for item in members if item["result"] in ("NOT_RUN", "SKIPPED")),
        }

    history = []
    for path in sorted((REPORTS / "execution-logs").glob("round-*-evidence.json")):
        old = read(path)
        if old["execution_round"] < args.round:
            history.append({"execution_round": old["execution_round"], "started_at": old["execution"]["started_at"],
                            "finished_at": old["execution"]["finished_at"], "summary": old["summary"],
                            "non_pass_cases": [c["case_id"] for c in old["case_results"] if c["result"] != "PASS"],
                            "evidence_copy": path.relative_to(ROOT).as_posix(), "evidence_sha256": sha256(path)})
    trace_exec = ROOT / "reports/integration-test/trace-execution.json"
    artifacts = []
    if meta.get("artifacts"):
        base = ROOT / meta["artifacts"]
        for path in sorted(base.rglob("*")) if base.exists() else []:
            if path.is_file():
                artifacts.append({"path": path.relative_to(ROOT).as_posix(), "sha256": sha256(path),
                                  "bytes": path.stat().st_size})
    evidence = {
        "run_id": RUN_ID,
        "workflow_profile": PROFILE,
        "execution_round": args.round,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "plan": {"path": args.plan, "sha256": sha256(plan_path)},
        "execution": {
            "command": (meta.get("command") or "python app/tests/integration/run_integration.py").strip()
            + " --junit " + args.junit,
            "online_checks": bool(meta.get("online_checks")),
            "runner_exit_code": meta["exit_code"],
            "started_at": meta["started_at"],
            "finished_at": meta["finished_at"],
            "python": meta["python"],
            "junit": {"path": args.junit, "sha256": sha256(junit_path)},
            "trace_execution": {"path": "reports/integration-test/trace-execution.json",
                                "sha256": sha256(trace_exec) if trace_exec.exists() else None},
        },
        "summary": summary,
        "summary_by_stage": by_stage,
        "reused_results": {
            "execution_round": args.reuse_round,
            "cases": reuse_cases,
            "reason": args.reuse_reason,
            "evidence": f"reports/integration-test/execution-logs/round-{args.reuse_round}-evidence.json",
            "evidence_sha256": sha256(reused_path),
            "junit": f"reports/integration-test/execution-logs/round-{args.reuse_round}-junit.xml",
            "junit_sha256": sha256(reused_junit),
        } if reuse_cases else None,
        "case_results": case_results,
        "criteria_coverage": criteria_coverage,
        "traceability": traceability,
        "defects": defects,
        "observations": current.get("observations", []),
        "flaky_tests": [],
        "environment": {
            "name": "Local disposable test environment (Windows 11 host + Docker Desktop)",
            "production_environment_used": False,
            "mc_environment": {"live_server": "test", "env01": "development"},
            "app_under_test": ["Django live_server (pytest-django, threaded WSGI, real sockets)",
                               "ENV-01: docker compose project mc-it (app=gunicorn, db=PostgreSQL 16.16)",
                               "ENV-01: projects mc-it-nfr (operation/migration), mc-it-ops (update and rollback of "
                               "app/README.md 9 on a throw-away copy of the deployment, VDC restored), mc-it-perf "
                               "(performance: app/db pinned to "
                               "4 logical CPUs, 4 GB each, test states disabled), mc-it-dast (dynamic diagnosis, test states "
                               "disabled), mc-it-scope (round 8: IT-131/143〜148/153/157〜159), mc-it-offline (round 8: "
                               "IT-154, default network internal: no route outside the host, app port not published)"],
            "external_network": ("IT-143 only (run_integration.py --online-checks): OSV https://api.osv.dev, package names, "
                                 "versions and vulnerability ids only; every other case runs without the internet")
            if meta.get("online_checks") else "not used (IT-143 skipped without --online-checks)",
            "test_hooks": "NFR-OM-06 test states enabled only in the test/ENV-01 run (MC_TEST_HOOKS_ENABLED=true); "
                          "disabled for mc-it-perf / mc-it-dast",
            "payment": "IFR-001 payment MOCK inside the application (no external payment service)",
            "browser": "Microsoft Edge and Google Chrome (installed) via Playwright 1.66.0, headless; axe-core via "
                       "axe-playwright-python 0.1.10",
            "diagnosis_tool": "OWASP ZAP zaproxy/zap-stable@sha256:d0fa70b1d435b883ed66ab97f8b50a5406dc75e9fbaeef80a8884293c8f9437c "
                              "(-silent, local container mc-it-zap)",
            "verification_data": "VDC-01〜03 created by prepare_vdc.py through FR-060 and Web API operations; backup outside the "
                                 "repository (MC_IT_VDC_DIR) restored for the measurement (12.2)",
            "cleanup": {"pytest_database_container_removed": meta["pytest_database"]["removed"],
                        "pytest_database_removed_with": meta["pytest_database"].get("removed_with"),
                        "env01": meta["env01"]["removed_with"],
                        "env01_projects_removed": meta["env01"].get("projects_removed"),
                        "containers_left": meta["env01"].get("containers_left"),
                        "temporary_env_files": "deleted (temp dir)"},
        },
        "artifacts": artifacts,
        "database": {
            "used": True,
            "engine": "PostgreSQL 16.16",
            "image": meta["pytest_database"]["image"],
            "bind": meta["pytest_database"]["bind"],
            "disposable": True,
            "production_database_used": False,
            "shared_database_used": False,
            "production_credentials_used": False,
            "production_data_used": False,
            "schema_reproducible": True,
            "schema_source": "Django migrations applied to a fresh test database (pytest-django) and on ENV-01 start",
            "test_data": "created per test (ORM / FR-060 seed file in the repository); transactional_db truncates between tests",
        },
        "external_input": {"provided": False, "hidden_acceptance_used": False},
        "known_unresolved_inherited": KNOWN_UNRESOLVED,
        "execution_history": history,
    }
    output = ROOT / args.output
    output.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    copy = REPORTS / "execution-logs" / f"round-{args.round}-evidence.json"
    copy.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"round": args.round, "summary": summary, "by_stage": by_stage,
                      "non_pass": {c["case_id"]: c["result"] for c in case_results if c["result"] != "PASS"}},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
