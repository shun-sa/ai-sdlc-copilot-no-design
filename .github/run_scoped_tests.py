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

try:
    import test_foundation as foundation
    import test_support
    import evidence_tools
except ModuleNotFoundError:
    foundation = None

from execution_scope import dast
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
    dynamic_ids = {c["case_id"] for c in dast.dynamic_cases(plan)} if kind == "integration" else set()
    declared_dynamic = spec.get("dast_cases", [])
    if len(set(declared_dynamic)) != len(declared_dynamic) or set(declared_dynamic) != dynamic_ids:
        raise ValueError("Every DYNAMIC_SECURITY case must use dast_cases and the unified ZAP runner")
    if dynamic_ids & (set(nodes) | set(commands)):
        raise ValueError("A custom node/command cannot replace the unified dynamic diagnosis")
    if dynamic_ids and (not (root / dast.POLICY).is_file() or not isinstance(spec.get("dynamic_security"), dict)):
        raise ValueError("Unified policy and runtime adapter specification required")
    if set(nodes) | set(commands) | dynamic_ids != target_ids:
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


def run(root: Path, spec: dict, kind: str, spec_path: Path | None = None) -> int:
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
    active = (root / ".github/test-foundation-policy.json").is_file()
    if active and foundation is None:
        raise ValueError("Common test foundation helpers are missing")
    previous = read(output) if active and output.is_file() else {}
    if active:
        folder = junit.parent / "executions" / plan["run_id"] / ("round-" + str(round_number))
        if (folder / "execution.json").exists():
            raise ValueError("Formal execution round already exists; preserve history and increment")
    junit.unlink(missing_ok=True)
    output.unlink(missing_ok=True)
    started = datetime.now(timezone.utc).isoformat()
    previous_cwd = Path.cwd()
    os.environ.update({str(key): str(value) for key, value in spec.get("environment", {}).items()})
    nodes_exit = 0
    observer = None
    reused = False
    if active:
        runtime = foundation.load_runtime(root, required=True, kind=kind)
        os.environ.update({str(k): str(v) for k, v in runtime["roles"][kind].get("environment", {}).items()})
        os.environ.update({str(k): str(v) for k, v in spec.get("environment", {}).items()})
        os.environ['SDLC_RUN_ID'] = plan['run_id']
        os.environ['SDLC_TEST_KIND'] = kind
        runtime = foundation.prepare(root, kind, plan['run_id'])
        os.environ.update({str(k): str(v) for k, v in runtime["roles"][kind].get("environment", {}).items()})
        os.environ.update({str(k): str(v) for k, v in spec.get("environment", {}).items()})
        # Source-specific preparation is Agent-generated; sources/fixtures/config are all fingerprinted.
        config_path = root / ".test-private/artifacts" / (kind + "-configuration-" + __import__("uuid").uuid4().hex + ".json")
        foundation.write_json(config_path, spec, immutable=True)
        configuration_ref = {"path": config_path.relative_to(root).as_posix(), "sha256": digest(config_path)}
        proof_path = local(root, runtime["roles"][kind]["preflight_evidence"])
        proof_archive = config_path.with_name(config_path.stem + "-preflight.json")
        foundation.write_json(proof_archive, foundation.read(proof_path), immutable=True)
        preflight_ref = {"path": proof_archive.relative_to(root).as_posix(), "sha256": digest(proof_archive)}
        prior_observed = previous.get("test_foundation", {}).get("observed_inputs", [])
        input_before = foundation.inputs(root, kind, prior_observed, spec)
        observer = foundation.ReadObserver(root)
        reused = foundation.can_reuse(root, kind, plan, spec, previous)
    pytest_junit = junit.parent / "pytest-junit.xml" if active else junit
    if active:
        pytest_junit.unlink(missing_ok=True)
    try:
        if reused:
            original = local(root, previous["test_foundation"]["pytest_junit"]["path"])
            pytest_junit.write_bytes(original.read_bytes())
        elif selectors:
            import pytest

            class SelectionGuard:
                def pytest_collection_modifyitems(self, items):
                    for item in items:
                        if not any(item.nodeid == node or item.nodeid.startswith(node + "[") for node in selectors):
                            raise pytest.UsageError("Unapproved collected test: " + item.nodeid)

            os.chdir(working)
            plugins = [SelectionGuard()]
            if active:
                plugins.append(test_support.pytest_plugin())
                observer.start()
            try:
                nodes_exit = int(pytest.main([*selectors, "-q", "-o", "junit_family=xunit2", "--junitxml=" + str(pytest_junit)], plugins=plugins))
            finally:
                if observer:
                    observer.stop()
    finally:
        os.chdir(previous_cwd)
    document = ET.parse(pytest_junit).getroot() if pytest_junit.exists() else ET.Element("testsuites")
    if active and reused:
        for node in document.iter("testcase"):
            node.set("time", "0")
            properties = ET.SubElement(node, "properties")
            ET.SubElement(properties, "property", name="result_source", value="REUSED_VERIFIED")
    if active:
        observed_inputs = sorted(set(prior_observed) | observer.paths)
        input_after_old = foundation.inputs(root, kind, prior_observed, spec)
        stable = (input_before["runtime_sha256"] == input_after_old["runtime_sha256"]
                  and input_before["trace_metadata_sha256"] == input_after_old["trace_metadata_sha256"]
                  and all(foundation.execution_hash(root / path, foundation.role_of(path) is not None) == expected
                          for path, expected in observer.read_hashes.items()))
        execution_inputs = foundation.inputs(root, kind, observed_inputs, spec)
        if not stable:
            nodes_exit = 1
            for node in document.iter("testcase"):
                ET.SubElement(node, "error", message="Execution inputs changed during the test; assertions cannot prove current inputs")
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
    dynamic_ref = None
    dynamic_ids = set(spec.get("dast_cases", []))
    if dynamic_ids:
        prerequisite_ok = not nodes_exit and not any(
            n.find("failure") is not None or n.find("error") is not None or n.find("skipped") is not None
            for n in document.iter("testcase"))
        before_dast = time.monotonic()
        receipt = dast.verify(root, plan, local(root, spec["dynamic_security"].get("runtime", ".dast-private/runtime.json")),
                              prerequisite_ok=prerequisite_ok, execution_round=round_number)
        dynamic_ref = {"path": dast.RECEIPT, "sha256": digest(root / dast.RECEIPT),
                       "result_source": receipt["result_source"], "diagnosis_executed": receipt["diagnosis_executed"]}
        if receipt["status"] != "BLOCKED":
            suite = ET.SubElement(document, "testsuite", name="scope_dast")
            for i, identifier in enumerate(sorted(dynamic_ids)):
                node = ET.SubElement(suite, "testcase", classname="scope_dast", name=identifier,
                                     time=str(time.monotonic() - before_dast) if i == 0 else "0")
                if receipt["status"] != "PASS":
                    ET.SubElement(node, "error" if receipt["status"] == "ERROR" else "failure", message="Unified dynamic diagnosis did not PASS")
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
            selected = [row for row in observed if ((identifier in commands and row["classname"] == "scope_checks" or identifier in dynamic_ids and row["classname"] == "scope_dast") and row["name"] == identifier) or any(matches(node, row) for node in mappings.get(identifier, []))]
            statuses = {row["result"] for row in selected}
            result.update(result="ERROR" if "ERROR" in statuses else "FAIL" if "FAIL" in statuses else "SKIPPED" if "SKIPPED" in statuses else "PASS" if statuses else "NOT_RUN", executed=bool(selected), junit=[{"classname": row["classname"], "name": row["name"]} for row in selected])
            if identifier in command_evidence:
                result["command_evidence"] = command_evidence[identifier]
        if identifier in dynamic_ids:
            result["dynamic_security"] = dynamic_ref
        if active and identifier in mappings:
            result["result_source"] = "REUSED_VERIFIED" if reused else "EXECUTED"
            result["test_executed"] = bool(selected) and not reused
        results.append(result)
    evidence = {"run_id": plan["run_id"], "execution_round": round_number, "execution_scope": context(root), "case_results": results, "execution_summary": counts(plan["cases"], results), "plan_sha256": digest(plan_path), "junit_sha256": digest(junit), "started_at": started, "completed_at": datetime.now(timezone.utc).isoformat()}
    if dynamic_ref:
        evidence["dynamic_security"] = dynamic_ref
    if active:
        previous_foundation = previous.get("test_foundation", {})
        evidence["test_foundation"] = {
            "schema_version": 1, "run_id": plan["run_id"], "execution_round": round_number,
            "result_source": "REUSED_VERIFIED" if reused else "EXECUTED", "pytest_executed": bool(selectors) and not reused,
            "pytest_executed_at": previous_foundation["pytest_executed_at"] if reused else started,
            "inputs": execution_inputs, "inputs_stable_during_execution": stable,
            "observed_inputs": observed_inputs, "static_checks_present": bool(commands) or any(c["case_id"] in mappings and c["execution_scope"]["category"] != "FUNCTIONAL" for c in plan["cases"]),
            "configuration": configuration_ref,
            "preflight_evidence": preflight_ref,
            "configuration_source": spec_path.relative_to(root).as_posix() if spec_path is not None else None,
            "pytest_junit": previous_foundation.get("pytest_junit") if reused else None,
            "preparation_and_preflight": "PASS"}
        foundation.archive_execution(root, kind, evidence, pytest_junit)
    save(output, evidence)
    if active:
        evidence_tools.mechanical(root, kind)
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
        return run(args.repo_root.resolve(), read(Path(args.spec)), args.kind, Path(args.spec).resolve())
    except (OSError, ValueError, KeyError, TypeError) as error:
        print("[FAIL] Scoped execution: " + str(error))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
