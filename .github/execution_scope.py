"""Shared, source-bound execution scope; absence of the project file keeps legacy mode."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import importlib.util
import functools
import inspect
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

try:
    import test_foundation as foundation
    import evidence_tools
except ModuleNotFoundError:
    foundation = None

try:
    import dynamic_security as dast
except ModuleNotFoundError:
    class _LegacyDynamic:
        POLICY = ".github/dynamic-security-policy.json"
        def __getattr__(self, name):
            return lambda *a, **k: []
    dast = _LegacyDynamic()

SCOPE_FILE = "docs/requirements/test-execution-scope.json"
POLICY_FILE = "docs/requirements/test-execution-scope-policy.json"
LOCK_FILE = "reports/integration-test/execution-scope-lock.json"
EXECUTE = ("FUNCTIONAL", "STATIC_QUALITY", "STATIC_SECURITY", "DYNAMIC_SECURITY", "TRACEABILITY")
EXCLUDE = ("PERFORMANCE", "LOAD", "ENDURANCE", "OPERATIONS_MEASUREMENT", "FUTURE_OPERATIONS", "NOT_APPLICABLE")
STATUSES = ("PASS", "FAIL", "ERROR", "BLOCKED", "SKIPPED", "NOT_RUN", "EXCLUDED")
RULES = {
    "execute_categories": list(EXECUTE), "excluded_categories": list(EXCLUDE),
    "excluded_result": "EXCLUDED", "preserve_all_planned_pass_rate": True,
    "gate_denominator": "ALL_EXECUTION_TARGET_CASES", "require_functional_case_for_every_fr": True,
    "require_case_design_for_all_verification_aspects": True, "allow_late_exclusion": False,
}
ID = re.compile(r"(?<![A-Za-z0-9_-])(?:FR|NFR|SEC|CON|DR|IFR|SCR|UIR|UC|AC)(?:-[A-Z0-9]+)*-\d{2,}(?![A-Za-z0-9_-])")


def read(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"Object required: {path}")
    return value


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def local(root: Path, value: str) -> Path:
    if not isinstance(value, str) or not value or Path(value).is_absolute() or ":" in value or ".." in Path(value).parts or "\\" in value:
        raise ValueError("Scope path must stay inside the repository")
    path = (root / value).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError("Scope path escapes repository")
    return path


def enabled(root: Path) -> bool:
    return (root / SCOPE_FILE).is_file() or (root / POLICY_FILE).is_file()


def save(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def project_policy(root: Path) -> dict:
    value = read(root / POLICY_FILE)
    if value.get("schema_version") != 1 or set(value) - {"schema_version", "scope_id", "sources", "verification_overrides"}:
        raise ValueError("Unsupported project execution-scope policy")
    if not isinstance(value.get("scope_id"), str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value["scope_id"]):
        raise ValueError("Project policy requires a safe scope_id")
    sources = value.get("sources")
    if not isinstance(sources, dict) or set(sources) != {"functional", "non_functional"}:
        raise ValueError("Project policy requires functional and non_functional source paths")
    for path in sources.values():
        local(root, path)
    overrides = value.get("verification_overrides", {})
    if not isinstance(overrides, dict):
        raise ValueError("verification_overrides must be an object keyed by actual requirement IDs")
    flags = {"add_functional", "defer_static_to_future", "add_future_operations"}
    for identifier, item in overrides.items():
        if not isinstance(item, dict) or set(item) - (flags | {"verification_basis", "reason"}) or not all(isinstance(item.get(key), str) and item[key].strip() for key in ("verification_basis", "reason")):
            raise ValueError("Project override requires exact verification_basis and reason: " + identifier)
        if not set(item) & flags or any(type(item[key]) is not bool for key in set(item) & flags):
            raise ValueError("Project override requires explicit boolean aspect flags: " + identifier)
    return value


def categories(identifier: str, method: str, row: dict, override: dict | None = None) -> list[str]:
    override = override or {}
    if override and override.get("verification_basis") != method:
        raise ValueError(f"{identifier}: project override differs from the source verification clause")
    if identifier.startswith("FR-"):
        return ["FUNCTIONAL"]
    if method.strip().startswith("該当なし"):
        if override:
            raise ValueError(f"{identifier}: not-applicable verification cannot carry aspect overrides")
        return ["NOT_APPLICABLE"]
    found = set()
    for marker, category in (("性能テスト", "PERFORMANCE"), ("負荷テスト", "LOAD"), ("耐久テスト", "ENDURANCE"),
                             ("運用時に測定", "OPERATIONS_MEASUREMENT"), ("運用テスト", "OPERATIONS_MEASUREMENT"), ("移行リハーサル", "OPERATIONS_MEASUREMENT")):
        if marker in method:
            found.add(category)
    if any(marker in method for marker in ("セキュリティテスト", "互換性・操作性テスト", "機能テスト")):
        found.add("FUNCTIONAL")
    if "脆弱性診断" in method:
        found.add("STATIC_SECURITY" if "依存ライブラリ" in method else "DYNAMIC_SECURITY")
    static = any(marker in method for marker in ("構成・設定レビュー", "静的解析", "コードレビュー", "文書レビュー", "本書の適用範囲"))
    if static:
        if override.get("defer_static_to_future"):
            context = " ".join(str(value) for value in row.values())
            if not any(marker in context for marker in ("本番", "ENV-02", "運用", "移行計画", "更新計画", "NOQ-", "保存期間")):
                raise ValueError(f"{identifier}: future-operation classification lacks source basis")
            found.add("FUTURE_OPERATIONS")
        else:
            found.add("STATIC_SECURITY" if identifier.startswith("NFR-SC-") else "STATIC_QUALITY")
    elif override.get("defer_static_to_future"):
        raise ValueError(f"{identifier}: no static verification clause to defer")
    if override.get("add_functional"):
        if not any(marker in method for marker in ("運用テスト", "同時送信", "数量", "整合")):
            raise ValueError(f"{identifier}: preserved functional aspect lacks source basis")
        found.add("FUNCTIONAL")
    if override.get("add_future_operations"):
        if not any(marker in " ".join(str(value) for value in row.values()) for marker in ("本番", "運用", "移行計画", "更新計画")):
            raise ValueError(f"{identifier}: future-operation aspect lacks source basis")
        found.add("FUTURE_OPERATIONS")
    if not found:
        raise ValueError(f"{identifier}: verification method needs explicit source-based classification")
    return sorted(found)


def build(root: Path) -> dict:
    policy = project_policy(root)
    parser_path = root / ".github/skills/requirements/scripts/validate_requirements_structure.py"
    spec = importlib.util.spec_from_file_location("_execution_scope_requirements", parser_path)
    parser = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = parser
    spec.loader.exec_module(parser)
    functional_path = policy["sources"]["functional"]
    nfr_path = policy["sources"]["non_functional"]
    functional = parser.parse_document(local(root, functional_path).read_text(encoding="utf-8-sig"))
    nonfunctional = parser.parse_document(local(root, nfr_path).read_text(encoding="utf-8-sig"))
    requirements = []
    for row in parser.row_records(functional, {"ID", "機能名"}, "4."):
        identifier = row["ID"]
        if not re.fullmatch(r"FR-\d{3,}", identifier):
            raise ValueError("Canonical functional IDs are required")
        requirements.append({"requirement_id": identifier, "source": functional_path, "verification_basis": row["機能名"], "categories": ["FUNCTIONAL"]})
    nfr_rows = parser.non_functional_rows(nonfunctional)
    overrides = policy.get("verification_overrides", {})
    if set(overrides) - {row["ID"] for row in nfr_rows}:
        raise ValueError("Project overrides reference nonexistent non-functional requirements")
    for row in nfr_rows:
        method = row.get("検証方法", row.get("確認方法", ""))
        identifier = row["ID"]
        requirements.append({"requirement_id": identifier, "source": nfr_path, "verification_basis": method,
                             "categories": categories(identifier, method, row, overrides.get(identifier))})
    if len({row["requirement_id"] for row in requirements}) != len(requirements) or not requirements:
        raise ValueError("Duplicate/empty scope requirement inventory")
    return {"schema_version": 1, "scope_id": policy["scope_id"], "rules": RULES,
            "sources": {path: digest(local(root, path)) for path in (functional_path, nfr_path, POLICY_FILE)},
            "requirements": sorted(requirements, key=lambda row: row["requirement_id"])}


def load(root: Path) -> dict:
    value = read(root / SCOPE_FILE)
    if value != build(root):
        raise ValueError("Execution scope differs from the source-bound FR/NFR verification inventory; regenerate before starting a new run")
    return value


def context(root: Path) -> dict | None:
    if not enabled(root):
        return None
    value = load(root)
    return {"scope_id": value["scope_id"], "path": SCOPE_FILE, "sha256": digest(root / SCOPE_FILE), "completion_basis": "EXPERIMENT_EXECUTION_TARGETS"}


def excluded(case: dict) -> bool:
    return isinstance(case.get("execution_scope"), dict) and case["execution_scope"].get("category") in EXCLUDE


def case_errors(case: dict, registry: dict | None = None) -> list[str]:
    scope = case.get("execution_scope")
    identifier = case.get("case_id", "?")
    if not isinstance(scope, dict) or set(scope) != {"category", "basis_requirement_id", "reason"}:
        return [f"{identifier}: execution_scope requires category, basis_requirement_id and reason"]
    category, basis = scope["category"], scope["basis_requirement_id"]
    errors = []
    if category not in EXECUTE + EXCLUDE or not isinstance(scope["reason"], str) or not scope["reason"].strip():
        errors.append(f"{identifier}: invalid scope category/reason")
    if basis not in ID.findall(str(case.get("requirement_id", ""))):
        errors.append(f"{identifier}: scope basis must be an explicit case requirement reference")
    if registry is not None:
        row = registry.get(basis)
        if not row or category not in row["categories"]:
            errors.append(f"{identifier}: category is not supported by the source verification clause of {basis}")
    return errors


def plan_errors(root: Path, plan: dict, complete: bool = True) -> list[str]:
    if not enabled(root):
        return []
    value = load(root)
    registry = {row["requirement_id"]: row for row in value["requirements"]}
    errors = []
    if plan.get("execution_scope") != context(root):
        errors.append("Plan execution_scope does not match the frozen project scope")
    cases = plan.get("cases", [])
    seen, covered = set(), set()
    for case in cases:
        if not isinstance(case, dict) or case.get("case_id") in seen or not isinstance(case.get("case_id"), str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", case["case_id"]):
            errors.append("Scope case IDs must be nonempty and unique")
            continue
        seen.add(case["case_id"])
        errors.extend(case_errors(case, registry))
        scope = case.get("execution_scope", {})
        covered.add((scope.get("basis_requirement_id"), scope.get("category")))
    if not any(not excluded(case) for case in cases if isinstance(case, dict)):
        errors.append("At least one execution-target case is required; an all-excluded plan cannot pass")
    if complete:
        for identifier, row in registry.items():
            for category in row["categories"]:
                if (identifier, category) not in covered:
                    errors.append(f"{identifier}: missing case design for verification aspect {category}")
    if (root / ".github/dynamic-security-policy.json").is_file() and isinstance(dast, _LegacyDynamic if "_LegacyDynamic" in globals() else type(None)):
        errors.append("Unified dynamic-security helper is missing")
    errors.extend(dast.plan_errors(root, plan))
    return errors


def freeze(root: Path, plan: dict, kind: str = "integration") -> dict:
    errors = plan_errors(root, plan, complete=kind == "integration")
    if errors:
        raise ValueError("; ".join(errors))
    if not enabled(root):
        raise ValueError("No execution scope configured")
    if not isinstance(plan.get("run_id"), str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", plan["run_id"]):
        raise ValueError("Safe parent run_id required")
    if kind == "integration":
        dast.contract_lock(root, plan, write=True)
    path = root / (LOCK_FILE if kind == "integration" else "reports/unit-test/execution-scope-lock.json")
    value = {"schema_version": 1, "run_id": plan["run_id"], "execution_scope": context(root),
             "cases": {case["case_id"]: case["execution_scope"] for case in plan["cases"]}}
    if path.exists():
        errors = lock_errors(root, plan, kind, allow_pending=True)
        if errors:
            raise ValueError("; ".join(errors))
        previous = read(path)
        if previous["run_id"] != value["run_id"] or previous["execution_scope"] != value["execution_scope"]:
            raise ValueError("Frozen scope belongs to a different run or definition; use a new experiment copy")
        for identifier, decision in previous["cases"].items():
            if value["cases"].get(identifier) != decision:
                raise ValueError(f"Frozen execution decision changed/deleted: {identifier}")
        for identifier in set(value["cases"]) - set(previous["cases"]):
            addition = path.parent / "execution-scope-additions" / (identifier + ".json")
            item = {"run_id": value["run_id"], "execution_scope": value["execution_scope"], "case_id": identifier, "decision": value["cases"][identifier]}
            if addition.exists() and read(addition) != item:
                raise ValueError("Previously executed GAP_FILL scope changed: " + identifier)
            if not addition.exists():
                save(addition, item)
        return previous
    save(path, value)
    return value


def lock_errors(root: Path, plan: dict, kind: str = "integration", allow_pending: bool = False, historical: bool = False) -> list[str]:
    path = root / (LOCK_FILE if kind == "integration" else "reports/unit-test/execution-scope-lock.json")
    if not path.is_file():
        return ["Execution scope must be frozen before the first execution"]
    saved = read(path)
    if saved.get("run_id") != plan.get("run_id") or saved.get("execution_scope") != context(root):
        return ["Run/scope hash differs from the pre-execution lock"]
    current = {case["case_id"]: case for case in plan["cases"]}
    errors = []
    for identifier, decision in saved["cases"].items():
        if current.get(identifier, {}).get("execution_scope") != decision:
            errors.append(f"Frozen case scope changed/deleted: {identifier}")
    for identifier in set(current) - set(saved["cases"]):
        if current[identifier].get("generation_stage") != "GAP_FILL":
            errors.append(f"Added scoped case must be GAP_FILL: {identifier}")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", identifier):
            errors.append("Safe case_id required for scope additions")
            continue
        addition = path.parent / "execution-scope-additions" / (identifier + ".json")
        if not addition.is_file() and not allow_pending:
            errors.append("GAP_FILL scope must be frozen before execution: " + identifier)
    for addition in (path.parent / "execution-scope-additions").glob("*.json"):
        item = read(addition)
        if historical and item.get("case_id") not in current:
            continue
        if item.get("run_id") != plan.get("run_id") or item.get("execution_scope") != context(root) or current.get(item.get("case_id"), {}).get("execution_scope") != item.get("decision"):
            errors.append("Frozen GAP_FILL execution decision changed/deleted: " + str(item.get("case_id")))
    return errors


def result_errors(case: dict, result: dict) -> list[str]:
    errors = case_errors(case)
    if result.get("result") not in STATUSES:
        errors.append(f"{case.get('case_id')}: invalid/missing result")
    if result.get("execution_scope") != case.get("execution_scope"):
        errors.append(f"{case.get('case_id')}: result scope differs from plan")
    if excluded(case):
        if result.get("result") != "EXCLUDED" or result.get("executed") is not False:
            errors.append(f"{case.get('case_id')}: excluded case must be EXCLUDED and executed=false")
        if result.get("classification") not in (None, "", "EXECUTION_EXCLUDED"):
            errors.append(f"{case.get('case_id')}: approved exclusion is not an automation failure")
        if result.get("junit") or result.get("test_nodes") or result.get("command_evidence"):
            errors.append(f"{case.get('case_id')}: excluded case cannot carry execution evidence")
    elif result.get("result") == "EXCLUDED":
        errors.append(f"{case.get('case_id')}: execution-target case cannot be excluded")
    elif result.get("result") in ("PASS", "FAIL", "ERROR", "SKIPPED") and result.get("executed") is not True:
        errors.append(f"{case.get('case_id')}: an observed result requires executed=true")
    return errors


def counts(cases: list[dict], results: list[dict]) -> dict:
    mapped = {row["case_id"]: row for row in results}
    excluded_ids = sorted(case["case_id"] for case in cases if excluded(case))
    targets = [case for case in cases if not excluded(case)]
    observed = Counter(mapped.get(case["case_id"], {}).get("result", "NOT_RUN") for case in cases)
    target_counts = Counter(mapped.get(case["case_id"], {}).get("result", "NOT_RUN") for case in targets)
    total = len(cases)
    return {"planned_total": total, "execution_target_total": len(targets), "excluded_total": len(excluded_ids),
            "excluded_case_ids": excluded_ids, "passed": target_counts["PASS"],
            "all_planned_pass_rate": round(100 * target_counts["PASS"] / total, 2) if total else None,
            "execution_pass_rate": round(100 * target_counts["PASS"] / len(targets), 2) if targets else None,
            "by_result": {key: observed[key] for key in STATUSES},
            "completion_basis": "EXPERIMENT_EXECUTION_TARGETS"}


def junit_records(paths: list[Path]) -> list[dict]:
    rows = []
    for path in paths:
        for node in ET.parse(path).getroot().iter("testcase"):
            status = "ERROR" if node.find("error") is not None else "FAIL" if node.find("failure") is not None else "SKIPPED" if node.find("skipped") is not None else "PASS"
            rows.append({"classname": node.get("classname", ""), "name": node.get("name", ""), "result": status})
    return rows


def evidence_errors(root: Path, plan: dict, evidence: dict, junit: list[Path] | None = None, kind: str = "integration", final: bool = True, observed_rows: list[dict] | None = None) -> list[str]:
    if not enabled(root):
        return []
    errors = plan_errors(root, plan, complete=kind == "integration") + lock_errors(root, plan, kind, historical=observed_rows is not None)
    if evidence.get("run_id") != plan.get("run_id") or evidence.get("execution_scope") != context(root):
        errors.append("Evidence run/scope identity differs from the plan")
    results = evidence.get("case_results", [])
    mapped = {row.get("case_id"): row for row in results if isinstance(row, dict)}
    if len(mapped) != len(results) or set(mapped) != {case["case_id"] for case in plan["cases"]}:
        errors.append("Every planned case, including exclusions, must have exactly one result")
    records = observed_rows if observed_rows is not None else junit_records(junit) if junit is not None else []
    check_junit = junit is not None or observed_rows is not None
    observed, used = {(row["classname"], row["name"]): row["result"] for row in records}, set()
    if len(observed) != len(records):
        errors.append("Duplicate JUnit identities cannot prove scope-bound execution")
    for case in plan["cases"]:
        actual = mapped.get(case["case_id"], {})
        errors.extend(result_errors(case, actual))
        if excluded(case):
            continue
        if final and actual.get("result") != "PASS":
            errors.append(f"{case['case_id']}: execution-target result must PASS, including NOT_RUN/BLOCKED/SKIPPED")
        if not check_junit:
            continue
        if actual.get("result") in ("NOT_RUN", "BLOCKED"):
            if actual.get("junit"):
                errors.append(f"{case['case_id']}: unexecuted case cannot claim JUnit execution")
            continue
        identities = actual.get("junit", [])
        if not isinstance(identities, list) or not identities:
            errors.append(f"{case['case_id']}: actual JUnit identity evidence is required")
            continue
        statuses = []
        for identity in identities:
            if not isinstance(identity, dict) or set(identity) != {"classname", "name"}:
                errors.append(f"{case['case_id']}: invalid JUnit identity")
                continue
            key = (identity["classname"], identity["name"])
            if key not in observed:
                errors.append(f"{case['case_id']}: JUnit result is missing: {key}")
            else:
                used.add(key)
                statuses.append(observed[key])
        expected = "ERROR" if "ERROR" in statuses else "FAIL" if "FAIL" in statuses else "SKIPPED" if "SKIPPED" in statuses else "PASS"
        if statuses and actual.get("result") != expected:
            errors.append(f"{case['case_id']}: reported result differs from actual JUnit")
    if check_junit and (not observed or used != set(observed)):
        errors.append("JUnit must contain only identified execution-target tests; excluded/unmapped tests are forbidden")
    if evidence.get("execution_summary") != counts(plan["cases"], results):
        errors.append("Evidence execution_summary differs from source case results")
    return errors


def bundle_errors(root: Path, kind: str, final: bool = True) -> list[str]:
    """Check the runner output separately from the Agent's richer gate evidence."""
    if not enabled(root):
        return []
    folder = root / f"reports/{kind}-test"
    plan_path, junit = folder / f"{kind}-test-plan.json", folder / "junit.xml"
    plan, evidence = read(plan_path), read(folder / "scoped-execution.json")
    errors = evidence_errors(root, plan, evidence, [junit], kind, final)
    if evidence.get("plan_sha256") != digest(plan_path) or evidence.get("junit_sha256") != digest(junit):
        errors.append("Scoped runner plan/JUnit hash is stale")
    for row in evidence.get("case_results", []):
        for command in row.get("command_evidence", []):
            log = local(root, command["log"])
            if not log.is_file() or digest(log) != command.get("sha256"):
                errors.append("Scoped static command log changed/missing")
            if row.get("result") == "PASS" and command.get("exit_code") != 0:
                errors.append("A failed static command cannot PASS")
    if kind == "integration":
        errors.extend(dast.bundle_errors(root, plan, final=final))
        if dast.dynamic_cases(plan) and (root / dast.POLICY).is_file():
            receipt = read(root / dast.RECEIPT)
            ref = evidence.get("dynamic_security", {})
            if ref.get("path") != dast.RECEIPT or ref.get("sha256") != digest(root / dast.RECEIPT):
                errors.append("Scoped evidence must bind the current dynamic verification receipt")
            if receipt.get("execution_round") != evidence.get("execution_round"):
                errors.append("Dynamic verification round differs from the scoped execution")
            when = receipt.get("verified_at", "")
            if not evidence.get("started_at", "") <= when <= evidence.get("completed_at", ""):
                errors.append("Dynamic verification must occur during the current execution")
            mapped = {r["case_id"]: r for r in evidence.get("case_results", [])}
            for case in dast.dynamic_cases(plan):
                actual = mapped.get(case["case_id"], {})
                if actual.get("result") == "PASS" and receipt.get("status") != "PASS":
                    errors.append("No dynamic PASS without a completed, source-bound diagnosis")
                if actual.get("dynamic_security") != ref:
                    errors.append("Dynamic case must retain its verification reference")
    if (root / ".github/test-foundation-policy.json").is_file():
        if foundation is None:
            errors.append("Common test foundation helpers are missing")
        else:
            errors.extend(foundation.receipt_errors(root, kind, evidence))
    return errors


def guard(kind: str):
    """Add scope enforcement without changing the legacy validator's checks."""
    def decorate(function):
        signature = inspect.signature(function)
        @functools.wraps(function)
        def wrapped(*args, **kwargs):
            values = signature.bind(*args, **kwargs).arguments
            root = values.get("repo_root") or values.get("root")
            if root is None and kind not in ("unit", "integration") and values.get("policy_path") is not None:
                root = next((p for p in Path(values["policy_path"]).resolve().parents if (p / ".github").is_dir()), None)
            outcome = function(*args, **kwargs)
            if root is None or not (enabled(Path(root)) or foundation is not None and foundation.enabled(Path(root))):
                return outcome
            root = Path(root).resolve()
            errors, result = outcome
            try:
                result["execution_scope"] = context(root)
                if kind in ("integration", "unit"):
                    errors.extend(bundle_errors(root, kind))
                    folder = root / f"reports/{kind}-test"
                    plan = read(folder / f"{kind}-test-plan.json")
                    runner = read(folder / "scoped-execution.json")
                    report = read(values["evidence_path"])
                    errors.extend(validation_context(root, result, report))
                    if kind == "integration":
                        if report.get("case_results") != runner["case_results"] or report.get("execution_summary") != runner["execution_summary"]:
                            errors.append("Gate evidence must preserve scoped runner case results and summary exactly")
                    result["execution_summary"] = counts(plan["cases"], runner["case_results"])
                    if foundation is not None and foundation.enabled(root):
                        errors.extend(evidence_tools.report_errors(root, kind, report))
                        result["test_foundation"] = runner.get("test_foundation")
                else:
                    errors.extend(validation_context(root, result, read(values["report_path"])))
                    if kind == "security" and result.get("audit_scope") in ("INTEGRATION_TEST", "FULL"):
                        plan_path = root / "reports/integration-test/integration-test-plan.json"
                        if plan_path.is_file():
                            plan = read(plan_path)
                            errors.extend(dast.bundle_errors(root, plan, final=False))
                            if dast.dynamic_cases(plan):
                                result["dynamic_security"] = {"path": dast.RECEIPT, "sha256": digest(root / dast.RECEIPT)}

            except (OSError, ValueError, KeyError, TypeError) as error:
                errors.append("Execution scope: " + str(error))
            if foundation is not None and foundation.enabled(root) and kind in ("quality", "security"):
                try:
                    report = read(values["report_path"])
                    packet_ref = report.get("input_packet")
                    if not packet_ref:
                        errors.append("Independent review must identify the current full-source input packet")
                    else:
                        errors.extend(evidence_tools.packet_errors(root, packet_ref))
                        if packet_ref["scope"] != report.get("audit_scope") or packet_ref["run_id"] != report.get("run_id"):
                            errors.append("Review scope differs from assurance input packet")
                        result["input_packet"] = packet_ref
                except (OSError, ValueError, KeyError, TypeError) as error:
                    errors.append("Assurance packet: " + str(error))
            result["errors"] = errors
            result["status"] = "FAIL" if errors else "PASS"
            return errors, result
        return wrapped
    return decorate


def validation_context(root: Path, result: dict, report: dict | None = None) -> list[str]:
    if not enabled(root):
        return []
    actual = context(root)
    result["execution_scope"] = actual
    if report is not None and report.get("execution_scope") != actual:
        return ["Report must identify the current source-bound execution scope; execution exclusions do not waive static/functional checks"]
    return []


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "validate", "freeze"))
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--plan", default="reports/integration-test/integration-test-plan.json")
    parser.add_argument("--kind", choices=("unit", "integration"), default="integration")
    args = parser.parse_args()
    root = args.repo_root.resolve()
    try:
        if args.action == "build":
            if (root / LOCK_FILE).exists() or (root / "reports/unit-test/execution-scope-lock.json").exists():
                raise ValueError("Do not regenerate scope after execution starts; use a new experiment")
            save(root / SCOPE_FILE, build(root))
        elif args.action == "validate":
            load(root)
        else:
            freeze(root, read(local(root, args.plan)), args.kind)
        print("[PASS] " + load(root)["scope_id"])
        return 0
    except (OSError, ValueError, KeyError, TypeError) as error:
        print("[FAIL] Execution scope: " + str(error))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
