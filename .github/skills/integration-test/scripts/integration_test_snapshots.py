from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from workflow_profile import DIRECT, direct, integration_errors

import sys as _scope_sys
from pathlib import Path as _ScopePath
_scope_sys.path.insert(0, str(_ScopePath(__file__).resolve().parents[3]))
import execution_scope as exec_scope

INDEX_NAME = "integration-test-item-snapshots.json"
STATUSES = ("PASS", "FAIL", "ERROR", "BLOCKED", "SKIPPED", "NOT_RUN")
SCHEMA_VERSION = 2
CAPTURE_TIMINGS = {"start": "AFTER_FIRST_EXECUTION", "completion": "PHASE_COMPLETION"}


def read_object(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def mapped(values: list, key: str) -> dict:
    if not isinstance(values, list):
        raise ValueError(f"{key}: array required")
    result = {}
    for value in values:
        if not isinstance(value, dict) or not isinstance(value.get(key), str) or not value[key].strip():
            raise ValueError(f"Non-empty {key} required")
        if value[key] in result:
            raise ValueError(f"Duplicate {key}: {value[key]}")
        result[value[key]] = value
    return result


def definitions(plan: dict) -> dict:
    cases = mapped(plan.get("cases"), "case_id")
    if not cases:
        raise ValueError("At least one test case is required")
    for case in cases.values():
        for field in ("title", "requirement_id", "steps", "expected_result", "integration_point"):
            if not isinstance(case.get(field), str) or not case[field].strip():
                raise ValueError(f"{case['case_id']}: {field} required")
        if case.get("origin") != "AI_GENERATED" or case.get("generation_stage") not in ("INITIAL", "GAP_FILL"):
            raise ValueError("Only AI_GENERATED INITIAL/GAP_FILL cases are supported")
        conditions = case.get("execution_conditions")
        if not isinstance(conditions, list) or not conditions or any(
            not isinstance(condition, str) or not condition.strip() for condition in conditions
        ):
            raise ValueError(f"{case['case_id']}: non-empty execution_conditions required")
        if "source_case_id" in case or "source_file" in case:
            raise ValueError("External integration test input is retired")
    return cases


def summary(items: list[dict]) -> dict:
    if any("execution_scope" in item.get("case_definition", {}) for item in items):
        value = exec_scope.counts([item["case_definition"] for item in items], [item["execution_evidence"] for item in items])
        if not items or any(item["result"] not in exec_scope.STATUSES for item in items):
            raise ValueError("Nonempty scoped items with valid results required")
        return {"total": len(items), "passed": value["passed"], "pass_rate": value["all_planned_pass_rate"], "by_result": value["by_result"], "execution_summary": value}
    counts = Counter(item["result"] for item in items)
    if not items or set(counts) - set(STATUSES):
        raise ValueError("Non-empty items with valid results required")
    return {"total": len(items), "passed": counts["PASS"],
            "pass_rate": round(100 * counts["PASS"] / len(items), 2),
            "by_result": {status: counts[status] for status in STATUSES}}


def make_items(plan: dict, evidence: dict | None = None) -> list[dict]:
    cases = definitions(plan)
    results = mapped(evidence.get("case_results"), "case_id") if evidence is not None else {}
    if set(results) - set(cases):
        raise ValueError("Evidence contains unknown case IDs")
    items = []
    for case_id, case in cases.items():
        actual = results.get(case_id, {})
        if actual and (actual.get("origin") != case["origin"] or actual.get("generation_stage") != case["generation_stage"]):
            raise ValueError(f"{case_id}: evidence origin/stage differs from plan")
        result = actual.get("result", "NOT_RUN")
        if "execution_scope" in case:
            scope_errors = exec_scope.result_errors(case, actual)
            if scope_errors:
                raise ValueError("; ".join(scope_errors))
        if result not in (exec_scope.STATUSES if "execution_scope" in case else STATUSES):
            raise ValueError(f"{case_id}: invalid result {result}")
        if result == "PASS" and case.get("execution_type") != "AUTOMATABLE":
            raise ValueError(f"{case_id}: non-automatable case cannot PASS")
        item = {"テスト項目番号": case_id, "テスト項目概要": case["title"]}
        item.update({f"実施条件{index}": condition for index, condition in enumerate(case["execution_conditions"], 1)})
        item.update({"case_id": case_id, "requirement_id": case["requirement_id"],
                     "related_adr": case.get("related_adr"), "integration_point": case["integration_point"],
                     "origin": case["origin"], "generation_stage": case["generation_stage"],
                     "result": result, "execution_evidence": actual, "case_definition": case})
        items.append(item)
    return items


def write_frozen(path: Path, content: dict) -> dict:
    if path.exists():
        previous = read_object(path)
        if {key: value for key, value in previous.items() if key != "captured_at"} != {
            key: value for key, value in content.items() if key != "captured_at"
        }:
            raise ValueError(f"Frozen snapshot cannot be replaced: {path}")
        return previous
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(content, ensure_ascii=False, indent=2) + "\n")
    return content


def execution_round(evidence: dict, run_id: str, first: bool = False) -> int:
    if evidence.get("run_id") != run_id:
        raise ValueError("Evidence run_id must match the parent run_id")
    round_number = evidence.get("execution_round")
    if type(round_number) is not int or round_number < 1:
        raise ValueError("Evidence requires a positive integer execution_round")
    if first and round_number != 1:
        raise ValueError("Start snapshot requires first execution evidence (execution_round=1)")
    results = mapped(evidence.get("case_results"), "case_id")
    if first and not any(result.get("result") in set(STATUSES) - {"NOT_RUN"} for result in results.values()):
        raise ValueError("Start snapshot requires first execution results, not an unexecuted plan")
    if first and evidence.get("execution_scope") and not any(row.get("result") in ("PASS", "FAIL", "ERROR") and row.get("executed") is True for row in results.values()):
        raise ValueError("First snapshot requires actual execution-target results")
    return round_number


def check_baseline(start: dict, plan: dict, evidence: dict) -> None:
    initial_cases = mapped(start.get("items"), "case_id")
    current_cases = definitions(plan)
    results = mapped(evidence.get("case_results"), "case_id")
    for case_id, original in initial_cases.items():
        if current_cases.get(case_id) != original["case_definition"]:
            raise ValueError(f"Start case deleted or changed: {case_id}")
        if evidence["execution_round"] == start["execution_round"] and results.get(case_id, {}) != original["execution_evidence"]:
            raise ValueError("Changed execution results require a new execution_round")
    for case_id in set(current_cases) - set(initial_cases):
        if current_cases[case_id]["generation_stage"] != "GAP_FILL":
            raise ValueError("Cases added after start must be GAP_FILL")
        if evidence["execution_round"] == start["execution_round"] and case_id in results:
            raise ValueError("Executing added cases requires a new execution_round")


def comparison(start: dict, completion: dict) -> dict:
    initial_ids = {item["case_id"] for item in start["items"]}
    final_ids = {item["case_id"] for item in completion["items"]}
    extra = {}
    if "execution_summary" in start["summary"]:
        first, final = start["summary"]["execution_summary"], completion["summary"]["execution_summary"]
        extra = {"first_execution_target_pass_rate": first["execution_pass_rate"], "completion_target_pass_rate": final["execution_pass_rate"], "execution_pass_rate_change_points": round(final["execution_pass_rate"] - first["execution_pass_rate"], 2), "first_execution_scope": first, "completion_execution_scope": final}
    return {**extra,"first_execution_pass_rate": start["summary"]["pass_rate"],
            "completion_pass_rate": completion["summary"]["pass_rate"],
            "pass_rate_change_points": round(completion["summary"]["pass_rate"] - start["summary"]["pass_rate"], 2),
            "first_execution_total": start["summary"]["total"], "completion_total": completion["summary"]["total"],
            "added_case_ids": sorted(final_ids - initial_ids),
            "first_execution_cases_at_completion": summary([item for item in completion["items"] if item["case_id"] in initial_ids])}


def capture(reports: Path, run_id: str, phase: str, plan_path: Path, evidence_path: Path | None = None, repo_root: Path | None = None) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", run_id):
        raise ValueError("run_id must be a safe, non-empty identifier")
    if phase not in ("start", "completion"):
        raise ValueError("Unknown snapshot phase")
    plan = read_object(plan_path)
    if plan.get("run_id") != run_id:
        raise ValueError("Plan run_id must match the parent run_id")
    folder = reports / "runs" / run_id
    start_path = folder / "integration-test-items-start.json"
    if evidence_path is None:
        raise ValueError("Both snapshots require execution evidence")
    evidence = read_object(evidence_path)
    if repo_root is not None:
        context_errors = integration_errors(repo_root, plan, evidence)
        if context_errors:
            raise ValueError("; ".join(context_errors))
    if repo_root is not None and exec_scope.enabled(repo_root):
        scope_errors = exec_scope.bundle_errors(repo_root, "integration", final=False)
        scope_errors += exec_scope.evidence_errors(repo_root, plan, evidence, [reports / "junit.xml"], final=False)
        if scope_errors:
            raise ValueError("; ".join(scope_errors))
    round_number = execution_round(evidence, run_id, first=phase == "start")
    if phase == "completion":
        start = read_object(start_path)
        if start.get("schema_version") != SCHEMA_VERSION or start.get("capture_timing") != CAPTURE_TIMINGS["start"]:
            raise ValueError("First-execution snapshot required; pre-execution snapshots cannot be reused")
        if start.get("run_id") != run_id or start.get("phase") != "start":
            raise ValueError("Matching start snapshot required")
        start_index = read_object(reports / INDEX_NAME)
        if start_index.get("run_id") != run_id or start_index["start"]["sha256"] != digest(start_path):
            raise ValueError("Frozen start reference/hash mismatch")
        check_baseline(start, plan, evidence)
    items = make_items(plan, evidence)
    content = {"schema_version": SCHEMA_VERSION, "run_id": run_id, "phase": phase,
               "capture_timing": CAPTURE_TIMINGS[phase], "execution_round": round_number,
               "captured_at": datetime.now(timezone.utc).isoformat(),
               "plan_sha256": digest(plan_path), "evidence_sha256": digest(evidence_path),
               "items": items, "summary": summary(items)}
    if repo_root is not None and direct(repo_root):
        content["workflow_profile"] = DIRECT
    if repo_root is not None and exec_scope.enabled(repo_root):
        content["execution_scope"] = exec_scope.context(repo_root)
        if phase == "start":
            content["source_junit_xml"] = (reports / "junit.xml").read_bytes().decode("utf-8")
            content["source_junit_sha256"] = digest(reports / "junit.xml")
    if phase == "start":
        content.update({"source_plan": plan, "source_evidence": evidence})
    if phase == "completion":
        content["start_sha256"] = digest(start_path)
    if phase == "start":
        path = start_path
    else:
        revisions = sorted(folder.glob("integration-test-items-completion-*.json"))
        path = revisions[-1] if revisions else folder / "integration-test-items-completion-000001.json"
        if path.exists():
            previous = read_object(path)
            if previous["execution_round"] > round_number or (
                previous["execution_round"] == round_number and previous["items"] != content["items"]
            ):
                raise ValueError("Changed execution results require a new execution_round")
            if {key: value for key, value in previous.items() if key != "captured_at"} != {
                key: value for key, value in content.items() if key != "captured_at"
            }:
                sequence = int(path.stem.rsplit("-", 1)[1]) + 1
                path = folder / f"integration-test-items-completion-{sequence:06d}.json"
    saved = write_frozen(path, content)
    index_path = reports / INDEX_NAME
    index = read_object(index_path) if index_path.exists() else {}
    if index.get("run_id") != run_id:
        index = {"schema_version": SCHEMA_VERSION, "run_id": run_id}
    if repo_root is not None and direct(repo_root):
        index["workflow_profile"] = DIRECT
    if repo_root is not None and exec_scope.enabled(repo_root):
        index["execution_scope"] = exec_scope.context(repo_root)
    index[phase] = {"path": path.relative_to(reports).as_posix(), "sha256": digest(path), "summary": content["summary"]}
    if phase == "completion":
        index["comparison"] = comparison(start, saved)
    temporary = index_path.with_suffix(".tmp")
    temporary.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(index_path)
    return path


def validate_snapshots(reports: Path, plan: dict, evidence: dict, plan_path: Path, evidence_path: Path, repo_root: Path | None = None) -> list[str]:
    try:
        index = read_object(reports / INDEX_NAME)
        if index["schema_version"] != SCHEMA_VERSION:
            raise ValueError("First-execution snapshot schema required")
        if repo_root is not None:
            context_errors = integration_errors(repo_root, plan, evidence)
            if context_errors:
                raise ValueError("; ".join(context_errors))
            if direct(repo_root) and index.get("workflow_profile") != DIRECT:
                raise ValueError("C0 snapshot index must identify workflow_profile")
        run_id = index["run_id"]
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", run_id):
            raise ValueError("Invalid snapshot run_id")
        if plan.get("run_id") != run_id or evidence.get("run_id") != run_id:
            raise ValueError("Snapshot, plan and evidence run_id must match")
        snapshots = {}
        for phase in ("start", "completion"):
            reference = index[phase]
            expected_path = reference["path"]
            pattern = rf"runs/{re.escape(run_id)}/integration-test-items-" + (
                r"start\.json" if phase == "start" else r"completion-[0-9]{6}\.json"
            )
            if not re.fullmatch(pattern, expected_path):
                raise ValueError("Invalid snapshot path")
            path = reports / expected_path
            if not path.resolve().is_relative_to(reports.resolve()):
                raise ValueError("Snapshot path escapes reports")
            if digest(path) != reference["sha256"]:
                raise ValueError(f"{phase}: snapshot SHA-256 mismatch")
            snapshot = read_object(path)
            if snapshot["schema_version"] != SCHEMA_VERSION or snapshot["run_id"] != run_id or snapshot["phase"] != phase:
                raise ValueError(f"{phase}: snapshot identity mismatch")
            if snapshot["capture_timing"] != CAPTURE_TIMINGS[phase]:
                raise ValueError(f"{phase}: snapshot capture timing mismatch")
            if repo_root is not None and direct(repo_root) and snapshot.get("workflow_profile") != DIRECT:
                raise ValueError("C0 snapshot must identify workflow_profile")
            captured = datetime.fromisoformat(snapshot["captured_at"])
            if captured.tzinfo is None:
                raise ValueError("Snapshot timestamp requires timezone")
            snapshots[phase] = snapshot
            if summary(snapshot["items"]) != snapshot["summary"] or snapshot["summary"] != reference["summary"]:
                raise ValueError(f"{phase}: PASS rate/count mismatch")
        start, completion = snapshots["start"], snapshots["completion"]
        if repo_root is not None and exec_scope.enabled(repo_root):
            import xml.etree.ElementTree as ET
            expected_scope = exec_scope.context(repo_root)
            if any(value.get("execution_scope") != expected_scope for value in (index, start, completion)):
                raise ValueError("Snapshot scope differs between first execution and completion")
            xml = start["source_junit_xml"]
            if hashlib.sha256(xml.encode("utf-8")).hexdigest() != start["source_junit_sha256"]:
                raise ValueError("Frozen first-execution JUnit hash mismatch")
            rows = [{"classname": n.get("classname", ""), "name": n.get("name", ""), "result": "ERROR" if n.find("error") is not None else "FAIL" if n.find("failure") is not None else "SKIPPED" if n.find("skipped") is not None else "PASS"} for n in ET.fromstring(xml).iter("testcase")]
            scope_errors = exec_scope.evidence_errors(repo_root, start["source_plan"], start["source_evidence"], final=False, observed_rows=rows)
            scope_errors += exec_scope.evidence_errors(repo_root, plan, evidence, [reports / "junit.xml"], final=False)
            if scope_errors:
                raise ValueError("; ".join(scope_errors))
        if datetime.fromisoformat(start["captured_at"]) > datetime.fromisoformat(completion["captured_at"]):
            raise ValueError("Completion precedes start")
        if start["source_plan"].get("run_id") != run_id:
            raise ValueError("First-execution plan run_id mismatch")
        if start["execution_round"] != execution_round(start["source_evidence"], run_id, first=True):
            raise ValueError("First-execution round mismatch")
        if start["items"] != make_items(start["source_plan"], start["source_evidence"]):
            raise ValueError("Start items differ from frozen first-execution plan/evidence")
        if completion["execution_round"] != execution_round(evidence, run_id):
            raise ValueError("Completion execution round mismatch")
        check_baseline(start, plan, evidence)
        if completion["items"] != make_items(plan, evidence):
            raise ValueError("Completion items differ from final plan/evidence")
        if completion["start_sha256"] != index["start"]["sha256"]:
            raise ValueError("Completion does not reference frozen start")
        if completion["plan_sha256"] != digest(plan_path) or completion["evidence_sha256"] != digest(evidence_path):
            raise ValueError("Completion plan/evidence is stale; rerun required")
        if index["comparison"] != comparison(start, completion):
            raise ValueError("First-execution/completion comparison mismatch")
        return []
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        return [f"Integration test snapshots: {error}"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Freeze AI-generated integration test item tables and PASS rates")
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--phase", choices=("start", "completion"), required=True)
    parser.add_argument("--reports-dir", type=Path, default=Path("reports/integration-test"))
    parser.add_argument("--plan", type=Path, default=Path("reports/integration-test/integration-test-plan.json"))
    parser.add_argument("--evidence", type=Path, default=Path("reports/integration-test/integration-test-evidence.json"))
    args = parser.parse_args()
    try:
        print(capture(args.reports_dir, args.run_id, args.phase, args.plan, args.evidence, args.repo_root))
        return 0
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(f"FAIL: {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
