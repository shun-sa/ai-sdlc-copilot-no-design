from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import integration_test_snapshots as snapshots
import validate_integration_test as validator


SCRIPTS = Path(__file__).resolve().parent
SKILL = SCRIPTS.parent


def test_case(case_id="AI-IT-001", stage="INITIAL"):
    return {"case_id": case_id, "title": "注文の登録連携", "origin": "AI_GENERATED",
            "generation_stage": stage, "requirement_id": "FR-001", "related_adr": "ADDR-001",
            "integration_point": "API -> DB", "test_category": "API", "criterion": "api",
            "coverage_key": "COV-001", "execution_conditions": ["隔離DB起動済み", "顧客登録済み"],
            "steps": "注文を登録しDBを照会", "expected_result": "201とDB登録", "execution_type": "AUTOMATABLE"}


class SnapshotTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.reports = Path(self.temporary.name)
        self.plan_path = self.reports / "integration-test-plan.json"
        self.evidence_path = self.reports / "integration-test-evidence.json"
        self.plan = {"run_id": "RUN-001", "cases": [test_case()]}
        self.evidence = {"run_id": "RUN-001", "execution_round": 1,
                         "case_results": [self.result(self.plan["cases"][0], "FAIL")]}
        self.save_plan()

    def write(self, path, value):
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def save_plan(self):
        self.write(self.plan_path, self.plan)

    def result(self, case, status="PASS"):
        return {"case_id": case["case_id"], "origin": case["origin"], "generation_stage": case["generation_stage"], "result": status}

    def start(self):
        self.evidence["execution_round"] = 1
        self.write(self.evidence_path, self.evidence)
        return snapshots.capture(self.reports, "RUN-001", "start", self.plan_path, self.evidence_path)

    def complete(self, round_number=2):
        self.evidence["execution_round"] = round_number
        self.write(self.evidence_path, self.evidence)
        return snapshots.capture(self.reports, "RUN-001", "completion", self.plan_path, self.evidence_path)

    def validate(self):
        return snapshots.validate_snapshots(self.reports, self.plan, self.evidence, self.plan_path, self.evidence_path)

    def test_first_execution_columns_traceability_and_actual_failure(self):
        snapshot = snapshots.read_object(self.start())
        item = snapshot["items"][0]
        self.assertEqual(["テスト項目番号", "テスト項目概要", "実施条件1", "実施条件2"], list(item)[:4])
        self.assertEqual("AI-IT-001", item["テスト項目番号"])
        self.assertEqual("FR-001", item["requirement_id"])
        self.assertEqual("ADDR-001", item["related_adr"])
        self.assertEqual("FAIL", item["result"])
        self.assertEqual(0, snapshot["summary"]["pass_rate"])
        self.assertEqual("AFTER_FIRST_EXECUTION", snapshot["capture_timing"])
        self.assertEqual(self.evidence, snapshot["source_evidence"])
        self.assertEqual(snapshots.digest(self.evidence_path), snapshot["evidence_sha256"])

    def test_all_planned_items_are_denominator(self):
        for index, status in enumerate(snapshots.STATUSES, 1):
            self.plan["cases"].append(test_case(f"AI-IT-{index + 1:03d}", "GAP_FILL"))
        self.save_plan()
        self.start()
        self.evidence["case_results"] = [self.result(case, status) for case, status in zip(self.plan["cases"], snapshots.STATUSES)]
        content = snapshots.read_object(self.complete())
        self.assertEqual(7, content["summary"]["total"])
        self.assertEqual(14.29, content["summary"]["pass_rate"])
        self.assertEqual(2, content["summary"]["by_result"]["NOT_RUN"])
        self.assertEqual([], self.validate())

    def test_missing_result_is_not_run_and_quality_gate_fails(self):
        self.start()
        self.evidence["case_results"] = []
        content = snapshots.read_object(self.complete())
        self.assertEqual("NOT_RUN", content["items"][0]["result"])
        self.assertEqual([], self.validate())
        policy = validator.read_yaml(SKILL / "policy/integration-test-policy.yaml")
        self.assertTrue(validator.validate_case_results(self.evidence, snapshots.definitions(self.plan), policy))

    def test_idempotent_start_preserves_bytes_and_timestamp(self):
        path = self.start()
        before = path.read_bytes()
        self.start()
        self.assertEqual(before, path.read_bytes())

    def test_changed_start_is_rejected(self):
        self.start()
        self.plan["cases"][0]["title"] = "変更"
        self.save_plan()
        with self.assertRaisesRegex(ValueError, "Frozen"):
            self.start()

    def test_completion_revisions_preserve_start_and_previous_failure(self):
        start_path = self.start()
        baseline = start_path.read_bytes()
        self.evidence["case_results"] = [self.result(self.plan["cases"][0], "FAIL")]
        first = self.complete()
        previous = first.read_bytes()
        self.evidence["case_results"][0]["result"] = "PASS"
        second = self.complete(round_number=3)
        self.assertNotEqual(first, second)
        self.assertEqual(previous, first.read_bytes())
        self.assertEqual(baseline, start_path.read_bytes())
        self.assertEqual(second, self.complete(round_number=3))
        self.assertEqual([], self.validate())

    def test_gap_fill_addition_is_preserved(self):
        self.start()
        self.plan["cases"].append(test_case("AI-GAP-002", "GAP_FILL"))
        self.save_plan()
        self.evidence["case_results"] = [self.result(case) for case in self.plan["cases"]]
        self.complete()
        self.assertEqual([], self.validate())

    def test_initial_addition_after_start_is_rejected(self):
        self.start()
        self.plan["cases"].append(test_case("AI-LATE-002"))
        self.save_plan()
        with self.assertRaisesRegex(ValueError, "GAP_FILL"):
            self.complete()

    def test_case_deletion_is_rejected(self):
        self.start()
        self.plan["cases"] = [test_case("AI-REPLACEMENT", "GAP_FILL")]
        self.save_plan()
        with self.assertRaisesRegex(ValueError, "deleted or changed"):
            self.complete()

    def test_case_definition_change_is_rejected(self):
        self.start()
        self.plan["cases"][0]["execution_conditions"] = ["緩和した条件"]
        self.save_plan()
        with self.assertRaisesRegex(ValueError, "deleted or changed"):
            self.complete()

    def test_external_cases_are_rejected(self):
        self.plan["cases"][0]["origin"] = "EXTERNAL"
        self.save_plan()
        with self.assertRaisesRegex(ValueError, "Only AI_GENERATED"):
            self.start()

    def test_duplicate_ids_and_missing_conditions_are_rejected(self):
        self.plan["cases"].append(copy.deepcopy(self.plan["cases"][0]))
        self.save_plan()
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.start()
        self.plan["cases"] = [test_case()]
        self.plan["cases"][0]["execution_conditions"] = []
        self.save_plan()
        with self.assertRaisesRegex(ValueError, "execution_conditions"):
            self.start()

    def test_empty_suite_is_rejected(self):
        self.plan["cases"] = []
        self.save_plan()
        with self.assertRaisesRegex(ValueError, "At least one"):
            self.start()

    def test_start_before_first_execution_is_rejected(self):
        self.evidence["case_results"] = []
        with self.assertRaisesRegex(ValueError, "first execution results"):
            self.start()

    def test_retest_cannot_be_used_as_first_execution(self):
        self.evidence["execution_round"] = 2
        self.write(self.evidence_path, self.evidence)
        with self.assertRaisesRegex(ValueError, "execution_round=1"):
            snapshots.capture(self.reports, "RUN-001", "start", self.plan_path, self.evidence_path)

    def test_completion_requires_start_and_matching_run(self):
        with self.assertRaises(OSError):
            self.complete()
        self.start()
        self.evidence["run_id"] = "RUN-OTHER"
        with self.assertRaisesRegex(ValueError, "run_id"):
            self.complete()

    def test_stale_evidence_fails_validation(self):
        self.start()
        self.complete()
        self.evidence["changed"] = True
        self.write(self.evidence_path, self.evidence)
        self.assertTrue(any("stale" in error for error in self.validate()))

    def test_tampered_snapshot_and_rate_are_rejected(self):
        self.start()
        path = self.complete()
        content = snapshots.read_object(path)
        content["summary"]["pass_rate"] = 100
        self.write(path, content)
        self.assertTrue(any("SHA-256" in error for error in self.validate()))
        index_path = self.reports / snapshots.INDEX_NAME
        index = snapshots.read_object(index_path)
        index["completion"]["sha256"] = snapshots.digest(path)
        self.write(index_path, index)
        self.assertTrue(any("rate/count" in error for error in self.validate()))

    def test_unknown_or_duplicate_result_ids_are_rejected(self):
        self.start()
        self.evidence["case_results"] = [self.result(test_case("UNKNOWN"))]
        with self.assertRaisesRegex(ValueError, "unknown"):
            self.complete()
        self.evidence["case_results"] = [self.result(self.plan["cases"][0])] * 2
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.complete()

    def test_path_escape_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "safe"):
            snapshots.capture(self.reports, "../escape", "start", self.plan_path)
        self.start()
        self.complete()
        index_path = self.reports / snapshots.INDEX_NAME
        index = snapshots.read_object(index_path)
        index["completion"]["path"] = "../../outside.json"
        self.write(index_path, index)
        self.assertTrue(any("path" in error for error in self.validate()))

    def test_new_run_keeps_previous_run_files(self):
        original = self.start()
        original_bytes = original.read_bytes()
        self.complete()
        self.plan["run_id"] = "RUN-002"
        self.save_plan()
        self.evidence.update({"run_id": "RUN-002", "execution_round": 1})
        self.write(self.evidence_path, self.evidence)
        snapshots.capture(self.reports, "RUN-002", "start", self.plan_path, self.evidence_path)
        self.assertEqual(original_bytes, original.read_bytes())
        self.assertEqual("RUN-002", snapshots.read_object(self.reports / snapshots.INDEX_NAME)["run_id"])

    def test_traceability_mismatch_is_rejected(self):
        case = self.plan["cases"][0]
        self.evidence["case_results"] = [self.result(case)]
        self.evidence["traceability"] = [{"case_id": case["case_id"], "origin": case["origin"],
            "requirement_id": "FR-WRONG", "related_adr": "ADDR-WRONG", "integration_point": "WRONG", "result": "FAIL"}]
        policy = validator.read_yaml(SKILL / "policy/integration-test-policy.yaml")
        errors = validator.validate_traceability(self.evidence, snapshots.definitions(self.plan), policy)
        self.assertEqual(4, len(errors))

    def test_cli_capture_and_invalid_run_exit_codes(self):
        self.write(self.evidence_path, self.evidence)
        command = [sys.executable, str(SCRIPTS / "integration_test_snapshots.py"), "--run-id", "RUN-001",
                   "--phase", "start", "--plan", str(self.plan_path), "--reports-dir", str(self.reports),
                   "--evidence", str(self.evidence_path), "--repo-root", str(self.reports)]
        self.assertEqual(0, subprocess.run(command, capture_output=True).returncode)
        command[3] = "../invalid"
        self.assertEqual(1, subprocess.run(command, capture_output=True).returncode)

    def test_full_validator_uses_snapshots_without_external_input(self):
        self.start()
        case = self.plan["cases"][0]
        self.evidence["case_results"] = [self.result(case)]
        self.evidence["traceability"] = [{**{field: case.get(field) for field in (
            "case_id", "origin", "requirement_id", "related_adr", "integration_point")}, "result": "PASS"}]
        criteria = validator.discover_criteria(SKILL / "criteria", "*.criterion.md")
        self.evidence["criteria_coverage"] = [
            {"criterion": name, "applicable": name == "api", "result": "PASS" if name == "api" else "NOT_APPLICABLE",
             "reason": "This fixture covers only API integration"} for name in criteria]
        self.complete()
        policy_path = SKILL / "policy/integration-test-policy.yaml"
        policy = validator.read_yaml(policy_path)
        coverage = {"required_coverage": [{"coverage_id": "RC-001", "coverage_key": "COV-001",
            "requirement_id": "FR-001", "integration_point": "API -> DB", "test_category": "API", "criterion": "api",
            "expected_behavior": case["expected_result"]}],
            "initial_metrics": {"required": 1, "common": 0, "ai_only": 1, "external_only": 0, "missing": 0,
                "ai_initial_coverage_rate": 100, "external_coverage_rate": None, "combined_initial_coverage_rate": 100},
            "final_metrics": {"covered": 1, "missing": 0, "final_coverage_rate": 100}, "gaps": []}
        comparison = {"items": [{"coverage_key": "COV-001", "classification": "AI_ONLY"}],
            "summary": {"common": 0, "ai_only": 1, "external_only": 0, "missing": 0}}
        for name in policy["reports"]["required"]:
            path = self.reports / name
            if not path.exists():
                path.write_text("{}\n", encoding="utf-8")
        self.write(self.reports / "coverage-gap-report.json", coverage)
        self.write(self.reports / "case-comparison.json", comparison)
        self.write(self.reports / "error-report.json", {"errors": [], "summary": {"total_errors": 0}})
        (self.reports / "junit.xml").write_text('<testsuite><testcase name="AI-IT-001"/></testsuite>', encoding="utf-8")
        arguments = (policy_path, SKILL / "criteria", self.reports, self.plan_path,
            self.reports / "case-comparison.json", self.reports / "coverage-gap-report.json", self.evidence_path,
            self.reports / "error-report.json", [str(self.reports / "junit.xml")])
        errors, report = validator.validate(*arguments)
        self.assertEqual([], errors)
        self.assertEqual("PASS", report["status"])
        (self.reports / snapshots.INDEX_NAME).unlink()
        errors, report = validator.validate(*arguments)
        self.assertEqual("FAIL", report["status"])
        self.assertTrue(any("snapshots" in error for error in errors))

    def test_first_and_final_rates_compare_actual_results_and_original_cohort(self):
        self.plan["cases"].append(test_case("AI-IT-002"))
        self.save_plan()
        self.evidence["case_results"] = [self.result(self.plan["cases"][0]), self.result(self.plan["cases"][1], "FAIL")]
        baseline_path = self.start()
        baseline_bytes = baseline_path.read_bytes()
        self.assertEqual(50, snapshots.read_object(baseline_path)["summary"]["pass_rate"])
        self.plan["cases"].append(test_case("AI-GAP-003", "GAP_FILL"))
        self.save_plan()
        self.evidence["case_results"] = [self.result(case) for case in self.plan["cases"]]
        self.complete()
        index = snapshots.read_object(self.reports / snapshots.INDEX_NAME)
        self.assertEqual(50, index["comparison"]["first_execution_pass_rate"])
        self.assertEqual(100, index["comparison"]["completion_pass_rate"])
        self.assertEqual(50, index["comparison"]["pass_rate_change_points"])
        self.assertEqual(["AI-GAP-003"], index["comparison"]["added_case_ids"])
        self.assertEqual(2, index["comparison"]["first_execution_cases_at_completion"]["total"])
        self.assertEqual(100, index["comparison"]["first_execution_cases_at_completion"]["pass_rate"])
        self.assertEqual(baseline_bytes, baseline_path.read_bytes())
        self.assertEqual([], self.validate())

    def test_completion_can_use_first_execution_when_no_retest_is_needed(self):
        self.evidence["case_results"] = [self.result(self.plan["cases"][0])]
        self.start()
        self.complete(round_number=1)
        self.assertEqual([], self.validate())

    def test_same_execution_round_cannot_have_different_results(self):
        self.start()
        self.evidence["case_results"][0]["result"] = "PASS"
        with self.assertRaisesRegex(ValueError, "new execution_round"):
            self.complete(round_number=1)
        self.complete(round_number=2)
        self.evidence["case_results"][0]["result"] = "FAIL"
        with self.assertRaisesRegex(ValueError, "new execution_round"):
            self.complete(round_number=2)

    def test_first_execution_all_pass_is_not_forced_to_zero(self):
        self.evidence["case_results"] = [self.result(self.plan["cases"][0])]
        initial = snapshots.read_object(self.start())
        self.assertEqual(100, initial["summary"]["pass_rate"])

    def test_old_pre_execution_snapshot_version_is_rejected(self):
        path = self.start()
        content = snapshots.read_object(path)
        content["schema_version"] = 1
        self.write(path, content)
        with self.assertRaisesRegex(ValueError, "pre-execution"):
            self.complete()

    def test_first_snapshot_requires_actual_evidence_file(self):
        with self.assertRaises(FileNotFoundError):
            snapshots.capture(self.reports, "RUN-001", "start", self.plan_path, self.evidence_path)

    def test_all_not_run_cannot_be_first_execution_snapshot(self):
        self.evidence["case_results"][0]["result"] = "NOT_RUN"
        with self.assertRaisesRegex(ValueError, "first execution results"):
            self.start()

    def test_first_results_cannot_be_replaced_after_retest(self):
        path = self.start()
        initial_bytes = path.read_bytes()
        self.evidence["case_results"][0]["result"] = "PASS"
        with self.assertRaisesRegex(ValueError, "Frozen"):
            self.start()
        self.assertEqual(initial_bytes, path.read_bytes())

    def test_comparison_mismatch_is_rejected(self):
        self.start()
        self.evidence["case_results"][0]["result"] = "PASS"
        self.complete()
        path = self.reports / snapshots.INDEX_NAME
        index = snapshots.read_object(path)
        index["comparison"]["pass_rate_change_points"] = 0
        self.write(path, index)
        self.assertTrue(any("comparison mismatch" in error for error in self.validate()))

    def test_first_snapshot_is_checked_against_frozen_execution_evidence(self):
        self.start()
        path = self.complete()
        index_path = self.reports / snapshots.INDEX_NAME
        index = snapshots.read_object(index_path)
        start_path = self.reports / index["start"]["path"]
        initial = snapshots.read_object(start_path)
        initial["source_evidence"]["case_results"][0]["result"] = "PASS"
        self.write(start_path, initial)
        index["start"]["sha256"] = snapshots.digest(start_path)
        self.write(index_path, index)
        self.assertTrue(any("frozen first-execution" in error for error in self.validate()))


if __name__ == "__main__":
    unittest.main()
