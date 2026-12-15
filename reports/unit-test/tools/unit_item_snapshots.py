"""Fix the unit test item table (JSON) after the first execution (round 1, before any repair) and at completion.

The table is built only from the frozen plan and the runner output (scoped-execution.json + JUnit); results are never
typed by hand. The start table cannot be overwritten. Completion tables are numbered; identical content is reused.

Usage (repository root):
  python reports/unit-test/tools/unit_item_snapshots.py --phase start
  python reports/unit-test/tools/unit_item_snapshots.py --phase completion
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FOLDER = ROOT / "reports/unit-test"
STATUSES = ("PASS", "FAIL", "ERROR", "BLOCKED", "SKIPPED", "NOT_RUN", "EXCLUDED")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def table(plan: dict, runner: dict) -> dict:
    results = {row["case_id"]: row for row in runner["case_results"]}
    items = []
    for case in plan["cases"]:
        result = results[case["case_id"]]
        item = {"テスト項目番号": case["case_id"], "テスト項目概要": case["title"]}
        for number, condition in enumerate(case.get("execution_conditions", []), start=1):
            item[f"実施条件{number}"] = condition
        item.update(
            {
                "case_id": case["case_id"],
                "requirement_id": case["requirement_id"],
                "related_adr": None,
                "criterion": case.get("criterion"),
                "origin": case.get("origin"),
                "generation_stage": case.get("generation_stage"),
                "execution_scope": case["execution_scope"],
                "result": result["result"],
                "executed": result.get("executed"),
                "case_definition": case,
                "execution_evidence": {key: result[key] for key in ("junit", "classification") if key in result},
            }
        )
        items.append(item)
    total = len(items)
    by_result = Counter(item["result"] for item in items)
    passed = by_result["PASS"]
    return {
        "items": items,
        "summary": {
            "total": total,
            "passed": passed,
            "pass_rate": round(100 * passed / total, 2) if total else None,
            "by_result": {key: by_result[key] for key in STATUSES},
        },
        "execution_summary": runner["execution_summary"],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=("start", "completion"), required=True)
    args = parser.parse_args()
    plan_path, runner_path, junit_path = FOLDER / "unit-test-plan.json", FOLDER / "scoped-execution.json", FOLDER / "junit.xml"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    runner = json.loads(runner_path.read_text(encoding="utf-8"))
    if runner["plan_sha256"] != digest(plan_path) or runner["junit_sha256"] != digest(junit_path):
        raise SystemExit("Runner output is stale against the plan / JUnit")
    run_dir = FOLDER / "runs" / plan["run_id"]
    run_dir.mkdir(parents=True, exist_ok=True)
    body = {
        "schema_version": 1,
        "run_id": plan["run_id"],
        "phase": args.phase,
        "execution_round": runner["execution_round"],
        "execution_scope": runner["execution_scope"],
        "sources": {
            "plan": {"path": "reports/unit-test/unit-test-plan.json", "sha256": digest(plan_path)},
            "scoped_execution": {"path": "reports/unit-test/scoped-execution.json", "sha256": digest(runner_path)},
            "junit": {"path": "reports/unit-test/junit.xml", "sha256": digest(junit_path)},
        },
        **table(plan, runner),
    }
    index_path = FOLDER / "unit-test-item-snapshots.json"
    index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else {"runs": {}}
    entry = index["runs"].setdefault(plan["run_id"], {})
    if args.phase == "start":
        if runner["execution_round"] != 1:
            raise SystemExit("The start table is fixed from execution_round 1 only")
        target = run_dir / "unit-test-items-start.json"
        if target.exists():
            raise SystemExit("Start table already fixed; it cannot be overwritten")
    else:
        existing = sorted(run_dir.glob("unit-test-items-completion-*.json"))
        same = [p for p in existing if json.loads(p.read_text(encoding="utf-8"))["sources"] == body["sources"]]
        target = same[0] if same else run_dir / f"unit-test-items-completion-{len(existing) + 1:06d}.json"
    if not target.exists():
        body["created_at"] = datetime.now(timezone.utc).isoformat()
        target.write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    entry[args.phase] = {
        "path": target.relative_to(ROOT).as_posix(),
        "sha256": digest(target),
        "summary": body["summary"],
        "execution_summary": body["execution_summary"],
    }
    if "start" in entry and "completion" in entry:
        start, done = entry["start"], entry["completion"]
        start_items = json.loads((ROOT / start["path"]).read_text(encoding="utf-8"))["items"]
        done_items = json.loads((ROOT / done["path"]).read_text(encoding="utf-8"))["items"]
        cohort = {item["case_id"] for item in start_items}
        cohort_targets = {item["case_id"] for item in start_items if item["result"] != "EXCLUDED"}
        cohort_passed = sum(1 for item in done_items if item["case_id"] in cohort and item["result"] == "PASS")
        gap_fill = sorted(item["case_id"] for item in done_items if item.get("generation_stage") == "GAP_FILL")
        entry["comparison"] = {
            "first_execution_pass_rate": start["summary"]["pass_rate"],
            "completion_pass_rate": done["summary"]["pass_rate"],
            "pass_rate_change_points": round(done["summary"]["pass_rate"] - start["summary"]["pass_rate"], 2),
            "first_execution_execution_pass_rate": start["execution_summary"]["execution_pass_rate"],
            "completion_execution_pass_rate": done["execution_summary"]["execution_pass_rate"],
            "first_execution_total": start["summary"]["total"],
            "completion_total": done["summary"]["total"],
            "first_execution_execution_target_total": start["execution_summary"]["execution_target_total"],
            "completion_execution_target_total": done["execution_summary"]["execution_target_total"],
            "first_execution_excluded_total": start["execution_summary"]["excluded_total"],
            "excluded_total": done["execution_summary"]["excluded_total"],
            "gap_fill_case_ids": gap_fill,
            "same_cohort_as_first_execution": {
                "planned_total": len(cohort),
                "execution_target_total": len(cohort_targets),
                "passed_at_completion": cohort_passed,
                "all_planned_pass_rate": round(100 * cohort_passed / len(cohort), 2) if cohort else None,
                "execution_pass_rate": round(100 * cohort_passed / len(cohort_targets), 2) if cohort_targets else None,
            },
            "note": "ケース追加（GAP_FILL）があるため、単純な率の増減ではなく同一コホートの完了時率と併せて評価する"
            if gap_fill else None,
        }
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[PASS] {args.phase}: {target.relative_to(ROOT).as_posix()} {body['summary']} {body['execution_summary']['execution_pass_rate']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
