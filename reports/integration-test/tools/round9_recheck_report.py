# trace: NFR-OM-06
"""Round 9 re-check of the 27 BLOCKED / NOT_RUN cases of round 8 (AUTOMATION_BLOCKED repair, cycle 3).

Writes reports/integration-test/analysis/blocked-recheck-round-9.json from the requirement-side confirmation
(reports/requirements/blocked-nfr-confirmation.md, conclusions copied below), the round-9 plan changes and the
round-9 evidence (actual results).

Usage (repository root):  python reports/integration-test/tools/round9_recheck_report.py
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / "reports" / "integration-test"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from round9_plan_changes import CONFIRMATION, CONFIRMED, CORRECTIONS, NOT_APPLICABLE  # noqa: E402

CONCLUSION = {cid: "要件上の依存で未実施" for cid in CONFIRMED}
CONCLUSION.update({cid: "対象なし（該当なし）" for cid in NOT_APPLICABLE})
CONCLUSION["IT-155"] = "結合試験で実施可能"


def main() -> int:
    plan = json.loads((REPORTS / "integration-test-plan.json").read_text(encoding="utf-8"))
    evidence = json.loads((REPORTS / "integration-test-evidence.json").read_text(encoding="utf-8"))
    changes = json.loads((REPORTS / "analysis" / "round-9-plan-changes.json").read_text(encoding="utf-8"))
    round8 = json.loads((REPORTS / "analysis" / "blocked-recheck-round-8.json").read_text(encoding="utf-8"))
    cases = {c["case_id"]: c for c in plan["cases"]}
    results = {c["case_id"]: c for c in evidence["case_results"]}
    before = [i for i in round8["items"] if i["result_round_8"] in ("BLOCKED", "NOT_RUN")]
    assert len(before) == 27 and {i["case_id"] for i in before} == set(CONCLUSION), len(before)
    items = []
    for old in before:
        cid = old["case_id"]
        result = results[cid]
        if cid == "IT-155":
            action = "CONVERTED"
        elif cid in CORRECTIONS:
            action = "KEPT_NOTES_CORRECTED"
        else:
            action = "KEPT_WITH_CONFIRMATION"
        entry = {
            "case_id": cid,
            "requirement_id": cases[cid]["requirement_id"],
            "result_round_8": old["result_round_8"],
            "requirement_side_conclusion": CONCLUSION[cid],
            "action_round_9": action,
            "definition_changed": cid in changes["converted_to_automatable"],
            "result_round_9": result["result"],
            "classification_round_9": result["classification"],
        }
        if cid in CONFIRMED:
            dependency, basis, cr = CONFIRMED[cid]
            entry.update({"depends_on_and_owner": dependency, "out_of_scope_basis": basis, "change_request": cr})
        if cid in NOT_APPLICABLE:
            entry["requirement_text"] = NOT_APPLICABLE[cid]
        if cid in CORRECTIONS:
            entry["corrections"] = [new for _old, new in CORRECTIONS[cid]]
        if result["result"] in ("BLOCKED", "NOT_RUN"):
            entry["reason"] = result.get("not_executed_reason")
        if cid == "IT-155":
            entry["defect_ids"] = result.get("defect_ids")
            entry["checklist"] = "reports/integration-test/analysis/it-155-checklist-round-9.md"
        items.append(entry)
    summary = {
        "rechecked": len(items),
        "conclusions": dict(Counter(i["requirement_side_conclusion"] for i in items)),
        "converted_executed": sum(1 for i in items if i["action_round_9"] == "CONVERTED"),
        "notes_corrected": sorted(CORRECTIONS),
        "still_blocked": sum(1 for i in items if i["result_round_9"] == "BLOCKED"),
        "still_not_run": sum(1 for i in items if i["result_round_9"] == "NOT_RUN"),
        "results_round_9": dict(Counter(i["result_round_9"] for i in items)),
    }
    document = {
        "run_id": plan["run_id"],
        "workflow_profile": plan["workflow_profile"],
        "execution_round": evidence["execution_round"],
        "purpose": "AUTOMATION_BLOCKED 修正ループ cycle 3：round 8 の BLOCKED 22件・NOT_RUN 5件について、Requirements 工程の要件側確認の結論を"
                   "反映する。PASS への変更・期待値の緩和・本番成果物の作成は行わない",
        "source": CONFIRMATION,
        "summary": summary,
        "items": items,
        "plan_changes": "reports/integration-test/analysis/round-9-plan-changes.json",
    }
    (REPORTS / "analysis" / "blocked-recheck-round-9.json").write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
