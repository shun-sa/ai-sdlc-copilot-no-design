"""Run only explicit approved pytest nodes/static commands; never execute excluded cases."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

from execution_scope import context, counts, digest, evidence_errors, excluded, freeze, local, plan_errors, read, result_errors, save


def matches(node: str, record: dict) -> bool:
    parts = node.split("::")
    module = parts[0].removesuffix(".py").replace("/", ".")
    classes = ".".join(parts[1:-1])
    expected_class = module + ("." + classes if classes else "")
    name = parts[-1]
    return (record["classname"].endswith(expected_class) or expected_class.endswith(record["classname"])) and (
        record["name"] == name or record["name"].startswith(name + "[")
    )


def validate_spec(root: Path, plan: dict, spec: dict, kind: str) -> tuple[list[str], dict, dict, Path]:
    errors = plan_errors(root, plan, complete=kind == "integration")
    if errors:
        raise ValueError("; ".join(errors))
    target_ids = {case["case_id"] for case in plan["cases"] if not excluded(case)}
    nodes = spec.get("case_nodes", {})
    commands = spec.get("case_checks", {})
    if not isinstance(nodes, dict) or not isinstance(commands, dict) or set(nodes) & set(commands):
        raise ValueError("Disjoint case_nodes/case_checks objects required")
    if set(nodes) | set(commands) != target_ids:
        raise ValueError("Runner must cover every execution target and no excluded/unknown case")
    working = local(root, spec.get("working_directory", "app"))
    selectors = []
    for identifier, values in nodes.items():
        if not isinstance(values, list) or not values:
            raise ValueError(f"{identifier}: explicit pytest node selectors required")
        for value in values:
            if not isinstance(value, str) or not re.fullmatch(r"[^\s:*?]+\.py::[^\s*?]+", value) or ".." in Path(value.split("::")[0]).parts:
                raise ValueError("Use explicit test functions, not a module, directory, -k filter or glob")
            if not (working / value.split("::")[0]).resolve().is_relative_to(root.resolve()):
                raise ValueError("Test selector escapes repository")
            selectors.append(value)
    cases = {case["case_id"]: case for case in plan["cases"]}
    for identifier, values in commands.items():
        if cases[identifier]["execution_scope"]["category"] not in ("STATIC_QUALITY", "STATIC_SECURITY", "DYNAMIC_SECURITY", "TRACEABILITY"):
            raise ValueError("Functional cases require executable pytest node evidence")
        if not isinstance(values, list) or not values or any(not isinstance(argv, list) or not argv or not all(isinstance(value, str) and value for value in argv) for argv in values):
            raise ValueError("Static checks require nonempty command argument arrays")
    return sorted(set(selectors)), nodes, commands, working


def run(root: Path, spec: dict, kind: str) -> int:
    round_number = spec.get("execution_round")
    if type(round_number) is not int or round_number < 1:
        raise ValueError("Positive execution_round required")
    plan_path = local(root, spec.get("plan", f"reports/{kind}-test/{kind}-test-plan.json"))
    plan = read(plan_path)
    selectors, mappings, commands, working = validate_spec(root, plan, spec, kind)
    freeze(root, plan, kind)
    junit = local(root, f"reports/{kind}-test/junit.xml")
    output = local(root, f"reports/{kind}-test/scoped-execution.json")
    junit.parent.mkdir(parents=True, exist_ok=True)
    junit.unlink(missing_ok=True)
    output.unlink(missing_ok=True)
    started = datetime.now(timezone.utc).isoformat()
    previous_cwd = Path.cwd()
    os.environ.update({str(key): str(value) for key, value in spec.get("environment", {}).items()})
    nodes_exit = 0
    try:
        if selectors:
            import pytest

            class SelectionGuard:
                def pytest_collection_modifyitems(self, items):
                    for item in items:
                        if not any(item.nodeid == node or item.nodeid.startswith(node + "[") for node in selectors):
                            raise pytest.UsageError("Unapproved collected test: " + item.nodeid)

            os.chdir(working)
            nodes_exit = int(pytest.main([*selectors, "-q", "-o", "junit_family=xunit2", "--junitxml=" + str(junit)], plugins=[SelectionGuard()]))
    finally:
        os.chdir(previous_cwd)
    document = ET.parse(junit).getroot() if junit.exists() else ET.Element("testsuites")
    if document.tag == "testsuite":
        wrapper = ET.Element("testsuites")
        wrapper.append(document)
        document = wrapper
    static_suite = ET.SubElement(document, "testsuite", name="scope_checks")
    command_evidence = {}
    for identifier, checks in commands.items():
        start = time.monotonic()
        codes = []
        for number, argv in enumerate(checks, 1):
            try:
                result = subprocess.run(argv, cwd=working, capture_output=True, timeout=spec.get("command_timeout_seconds", 300))
            except (OSError, subprocess.TimeoutExpired) as error:
                result = subprocess.CompletedProcess(argv, 127, b"", str(error).encode("utf-8"))
            log = junit.parent / "scoped-command-logs" / f"{identifier}-{number}.txt"
            log.parent.mkdir(exist_ok=True)
            log.write_bytes(result.stdout + result.stderr)
            codes.append(result.returncode)
            command_evidence.setdefault(identifier, []).append({"argv": argv, "exit_code": result.returncode, "log": log.relative_to(root).as_posix(), "sha256": digest(log)})
        node = ET.SubElement(static_suite, "testcase", classname="scope_checks", name=identifier, time=str(time.monotonic() - start))
        if any(codes):
            ET.SubElement(node, "failure", message="Static command returned nonzero")
    ET.ElementTree(document).write(junit, encoding="utf-8", xml_declaration=True)
    observed = []
    for node in document.iter("testcase"):
        observed.append({"classname": node.get("classname", ""), "name": node.get("name", ""), "result": "ERROR" if node.find("error") is not None else "FAIL" if node.find("failure") is not None else "SKIPPED" if node.find("skipped") is not None else "PASS"})
    results = []
    for case in plan["cases"]:
        identifier = case["case_id"]
        result = {"case_id": identifier, "origin": case.get("origin", "AI_GENERATED"), "generation_stage": case.get("generation_stage", "INITIAL"), "execution_scope": case["execution_scope"]}
        if excluded(case):
            result.update(result="EXCLUDED", executed=False, classification="EXECUTION_EXCLUDED")
        else:
            selected = [row for row in observed if (identifier in commands and row["classname"] == "scope_checks" and row["name"] == identifier) or any(matches(node, row) for node in mappings.get(identifier, []))]
            statuses = {row["result"] for row in selected}
            result.update(result="ERROR" if "ERROR" in statuses else "FAIL" if "FAIL" in statuses else "SKIPPED" if "SKIPPED" in statuses else "PASS" if statuses else "NOT_RUN", executed=bool(selected), junit=[{"classname": row["classname"], "name": row["name"]} for row in selected])
            if identifier in command_evidence:
                result["command_evidence"] = command_evidence[identifier]
        results.append(result)
    evidence = {"run_id": plan["run_id"], "execution_round": round_number, "execution_scope": context(root), "case_results": results, "execution_summary": counts(plan["cases"], results), "plan_sha256": digest(plan_path), "junit_sha256": digest(junit), "started_at": started, "completed_at": datetime.now(timezone.utc).isoformat()}
    save(output, evidence)
    errors = evidence_errors(root, plan, evidence, [junit], kind, final=False)
    if errors:
        raise ValueError("; ".join(errors))
    return 1 if nodes_exit or any(row["result"] != "PASS" for row in results if row["result"] != "EXCLUDED") else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--kind", choices=("unit", "integration"), required=True)
    parser.add_argument("--spec", required=True)
    args = parser.parse_args()
    try:
        return run(args.repo_root.resolve(), read(Path(args.spec)), args.kind)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print("[FAIL] Scoped execution: " + str(error))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
