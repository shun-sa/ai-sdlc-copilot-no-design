from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

import test_no_design_profile as fixtures


ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / ".github/skills/integration-test/scripts"))
import integration_test_snapshots as snapshots
import validate_integration_test as integration


class LatestC0ContractTests(unittest.TestCase):
    def setUp(self):
        self.flow = fixtures.ComparisonTests()
        self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.root = self.flow.root
        self.write = self.flow.write
        self.reports = self.root / "reports/integration-test"
        self.plan_path = self.reports / "integration-test-plan.json"
        self.evidence_path = self.reports / "integration-test-evidence.json"

    def case(self, identifier, stage="INITIAL"):
        return {"case_id": identifier, "title": "注文APIとDBの登録連携", "origin": "AI_GENERATED", "generation_stage": stage,
            "requirement_id": "FR-001", "related_adr": None, "integration_point": "API -> DB", "test_category": "API",
            "criterion": "api", "coverage_key": "COV-001", "execution_conditions": ["隔離DBが起動済み", "顧客登録済み"],
            "steps": "APIを呼びDBを確認", "expected_result": "注文が登録される", "execution_type": "AUTOMATABLE"}

    def prepare_integration(self):
        self.plan = {"run_id": "RUN-C0", "workflow_profile": fixtures.profile.DIRECT,
                     "cases": [self.case("AI-IT-001"), self.case("AI-IT-002")]}
        self.evidence = {"run_id": "RUN-C0", "workflow_profile": fixtures.profile.DIRECT, "execution_round": 1,
            "case_results": [{"case_id": case["case_id"], "origin": case["origin"], "generation_stage": case["generation_stage"],
                "result": result, "related_adr": None} for case, result in zip(self.plan["cases"], ("PASS", "FAIL"))]}
        self.save_integration()

    def save_integration(self):
        self.write(self.plan_path.relative_to(self.root), self.plan)
        self.write(self.evidence_path.relative_to(self.root), self.evidence)

    def capture(self, phase):
        return snapshots.capture(self.reports, "RUN-C0", phase, self.plan_path, self.evidence_path, self.root)

    def complete_integration(self):
        self.prepare_integration()
        self.capture("start")
        self.evidence["execution_round"] = 2
        for result in self.evidence["case_results"]:
            result["result"] = "PASS"
        self.evidence["traceability"] = [{"case_id": case["case_id"], "origin": case["origin"], "requirement_id": "FR-001",
            "related_adr": None, "integration_point": case["integration_point"], "result": "PASS"} for case in self.plan["cases"]]
        criteria_dir = ROOT / ".github/skills/integration-test/criteria"
        self.evidence["criteria_coverage"] = [{"criterion": criterion, "applicable": criterion == "api",
            "result": "PASS" if criterion == "api" else "NOT_APPLICABLE", "reason": "API fixture only"}
            for criterion in integration.discover_criteria(criteria_dir, "*.criterion.md")]
        self.save_integration()
        self.capture("completion")
        policy = integration.read_yaml(ROOT / ".github/skills/integration-test/policy/integration-test-policy.yaml")
        for name in policy["reports"]["required"]:
            path = self.reports / name
            if not path.exists():
                self.write(path.relative_to(self.root), "{}\n")
        self.write("reports/integration-test/coverage-gap-report.json", {
            "required_coverage": [{"coverage_id": "RC-001", "coverage_key": "COV-001", "requirement_id": "FR-001",
                "integration_point": "API -> DB", "test_category": "API", "criterion": "api", "expected_behavior": "注文登録"}],
            "initial_metrics": {"required": 1, "common": 0, "ai_only": 1, "external_only": 0, "missing": 0,
                "ai_initial_coverage_rate": 100, "external_coverage_rate": None, "combined_initial_coverage_rate": 100},
            "final_metrics": {"covered": 1, "missing": 0, "final_coverage_rate": 100}, "gaps": []})
        self.write("reports/integration-test/case-comparison.json", {"items": [{"coverage_key": "COV-001", "classification": "AI_ONLY"}],
            "summary": {"common": 0, "ai_only": 1, "external_only": 0, "missing": 0}})
        self.write("reports/integration-test/error-report.json", {"errors": [], "summary": {"total_errors": 0}})
        self.write("reports/integration-test/junit.xml", '<testsuite><testcase name="AI-IT-001"/><testcase name="AI-IT-002"/></testsuite>')

    def validate(self):
        return integration.validate(ROOT / ".github/skills/integration-test/policy/integration-test-policy.yaml",
            ROOT / ".github/skills/integration-test/criteria", self.reports, self.plan_path,
            self.reports / "case-comparison.json", self.reports / "coverage-gap-report.json", self.evidence_path,
            self.reports / "error-report.json", [str(self.reports / "junit.xml")], repo_root=self.root)

    def test_c12_is_required_in_every_enabled_engineering_scope(self):
        policy = fixtures.profile.effective_policy(self.root, self.flow.policy("traceability"), "traceability")
        self.assertEqual({"C02", "C03", "C04", "C09"}, set(policy["excluded_checks"]))
        for scope in ("IMPLEMENTATION", "UNIT_TEST", "INTEGRATION_TEST", "FULL"):
            self.assertIn("C12", policy["checks"]["scopes"][scope]["fail"])

    def test_missing_expected_fr_is_a_c0_failure(self):
        self.flow.prepare_trace()
        (self.root / "docs/requirements/expected-fr.txt").unlink()
        self.assertTrue(any(issue.check == "C12" and issue.classification == "EXPECTED_FR_LIST_MISSING" for issue in self.flow.auditor().issues))

    def test_unimplemented_fr_fails_without_reducing_the_denominator(self):
        self.flow.prepare_trace()
        self.write("docs/requirements/functional_requirements.md", "# 要件\n- FR-001: 注文登録\n- FR-002: 注文取消\n")
        self.write("docs/requirements/expected-fr.txt", "FR-001\nFR-002\n")
        audit = self.flow.auditor()
        self.assertTrue(any(issue.classification == "FR_CODE_UNREACHABLE" for issue in audit.issues))
        coverage = audit.coverage(audit.requirement_rows())["expected_fr_to_implementation"]
        self.assertEqual(2, coverage["total"])
        self.assertEqual(50, coverage["rate"])

    def test_data_if_and_screen_ids_resolve_to_explicit_parent_fr(self):
        self.flow.prepare_trace()
        for prefix, name in (("DR", "data_requirements.md"), ("IFR", "external_interface_requirements.md"), ("SCR", "ui_report_requirements.md")):
            with self.subTest(prefix=prefix):
                self.write("docs/requirements/" + name, f"# 関連要件\n- {prefix}-001: FR-001の対象\n")
                self.write("app/service.py", f"# trace: {prefix}-001\ndef value():\n    return 1\n")
                audit = self.flow.auditor()
                self.assertFalse([issue for issue in audit.issues if issue.level == "FAIL"])
                self.assertEqual({"FR-001", prefix + "-001"}, audit.requirement_origins(prefix + "-001"))

    def test_javascript_typescript_and_java_are_scanned(self):
        self.flow.prepare_trace()
        (self.root / "app/service.py").unlink()
        paths = ("frontend/src/entry.tsx", "src/entry.js", "backend/Service.java")
        for path in paths:
            self.write(path, "// trace: FR-001\nexport default 1;\n")
        audit = self.flow.auditor()
        self.assertFalse([issue for issue in audit.issues if issue.level == "FAIL"])
        self.assertTrue(set(paths).issubset({source.path for source in audit.sources}))

    def test_first_and_completion_snapshots_compare_actual_rates(self):
        self.complete_integration()
        index = snapshots.read_object(self.reports / snapshots.INDEX_NAME)
        self.assertEqual(fixtures.profile.DIRECT, index["workflow_profile"])
        self.assertEqual(50, index["comparison"]["first_execution_pass_rate"])
        self.assertEqual(100, index["comparison"]["completion_pass_rate"])
        self.assertEqual(50, index["comparison"]["pass_rate_change_points"])
        self.assertEqual([], snapshots.validate_snapshots(self.reports, self.plan, self.evidence, self.plan_path, self.evidence_path, self.root))

    def test_full_integration_validator_passes_without_manual_input_or_design(self):
        self.complete_integration()
        errors, result = self.validate()
        self.assertEqual([], errors)
        self.assertEqual("PASS", result["status"])
        self.assertEqual(fixtures.profile.DIRECT, result["workflow_profile"])
        self.assertNotIn("external_input", self.evidence)
        for directory in ("docs/architecture", "docs/addr", "reports/architecture", "reports/addr"):
            self.assertFalse((self.root / directory).exists())

    def test_snapshot_cli_uses_c0_profile(self):
        self.prepare_integration()
        result = subprocess.run([sys.executable, str(ROOT / ".github/skills/integration-test/scripts/integration_test_snapshots.py"),
            "--repo-root", str(self.root), "--run-id", "RUN-C0", "--phase", "start", "--plan", str(self.plan_path),
            "--evidence", str(self.evidence_path), "--reports-dir", str(self.reports)], capture_output=True)
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        initial = snapshots.read_object(self.reports / "runs/RUN-C0/integration-test-items-start.json")
        self.assertEqual(fixtures.profile.DIRECT, initial["workflow_profile"])
        self.assertEqual(50, initial["summary"]["pass_rate"])

    def test_full_validator_cli_returns_c0_parent_contract(self):
        self.complete_integration()
        skill = ROOT / ".github/skills/integration-test"
        result = subprocess.run([sys.executable, str(skill / "scripts/validate_integration_test.py"),
            "--repo-root", str(self.root), "--policy", str(skill / "policy/integration-test-policy.yaml"),
            "--criteria-dir", str(skill / "criteria")], cwd=self.root, capture_output=True)
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        report = snapshots.read_object(self.reports / "validation-result.json")
        self.assertEqual("PASS", report["status"])
        self.assertEqual(fixtures.profile.DIRECT, report["workflow_profile"])

    def test_fake_or_array_related_adr_is_rejected(self):
        self.prepare_integration()
        for value in ("ADDR-001", []):
            with self.subTest(value=value):
                self.plan["cases"][0]["related_adr"] = value
                self.save_integration()
                with self.assertRaisesRegex(ValueError, "related_adr must be null"):
                    self.capture("start")

    def test_non_null_adr_in_final_evidence_fails_validation(self):
        self.complete_integration()
        self.evidence["traceability"][0]["related_adr"] = "ADDR-001"
        self.save_integration()
        errors, result = self.validate()
        self.assertEqual("FAIL", result["status"])
        self.assertTrue(any("related_adr must be null" in error for error in errors))

    def test_snapshots_reject_stale_design_workspace(self):
        self.prepare_integration()
        self.write("docs/addr/ADDR-001.md", "old decision")
        with self.assertRaisesRegex(ValueError, "C0 must not reuse"):
            self.capture("start")

    def test_wrong_profile_and_missing_snapshot_marker_fail(self):
        self.complete_integration()
        index_path = self.reports / snapshots.INDEX_NAME
        index = snapshots.read_object(index_path)
        del index["workflow_profile"]
        self.write(index_path.relative_to(self.root), index)
        self.assertTrue(any("workflow_profile" in error for error in snapshots.validate_snapshots(
            self.reports, self.plan, self.evidence, self.plan_path, self.evidence_path, self.root)))
        self.plan["workflow_profile"] = "FULL"
        self.assertTrue(fixtures.profile.integration_errors(self.root, self.plan))

    def test_expected_fr_change_invalidates_saved_loop_transition(self):
        self.flow.prepare_trace()
        checks, event = self.flow.prepare_loop()
        self.write(checks["build"], {"status": "PASS", "audit_scope": "IMPLEMENTATION", "errors": []})
        decision = fixtures.loop.phase_decision(self.root, "IMPLEMENTATION", checks)
        self.assertEqual("PASS", decision["status"])
        self.write("docs/requirements/expected-fr.txt", "FR-001\nFR-002\n")
        with self.assertRaises(ValueError):
            fixtures.loop.verify_transition(self.root, "IMPLEMENTATION")

    def test_active_criteria_do_not_require_excluded_c0_phases(self):
        for skill in ("unit-test", "integration-test", "quality-review", "security-review"):
            for path in (ROOT / ".github/skills" / skill / "criteria").glob("*.criterion.md"):
                if path.name == "architecture-quality.criterion.md":
                    continue  # C0 policy explicitly makes this excluded criterion NOT_APPLICABLE.
                with self.subTest(criterion=str(path)):
                    content = path.read_text(encoding="utf-8")
                    for forbidden in ("ADR_REQUIRED", "Accepted ADR", "- ARCHITECTURE\n", "- ADDR\n", "- Related ADR", "- ADR\n"):
                        self.assertNotIn(forbidden, content)

    def test_parent_agent_registration_excludes_design_and_retains_assurance(self):
        import yaml
        content = (ROOT / ".github/agents/sdlc-orchestrator.agent.md").read_text(encoding="utf-8")
        front = yaml.safe_load(content.split("---", 2)[1])
        self.assertFalse(set(front["agents"]) & {"Architecture", "ADDR"})
        self.assertTrue({"IntegrationTest", "QualityReview", "SecurityReview", "TraceabilityAuditor"}.issubset(front["agents"]))
        self.assertNotIn("external_cases_confirmed_absent", content)
        self.assertNotIn("EXTERNAL_TEST_INPUT_REQUIRED", content)


if __name__ == "__main__":
    unittest.main()
