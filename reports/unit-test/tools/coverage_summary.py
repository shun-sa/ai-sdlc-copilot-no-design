"""Derive reports/unit-test/coverage-summary.json (Unit Test Validator input) from the raw coverage.py JSON report.

- statements / lines: covered_lines / num_statements (coverage.py measures executable statements = lines)
- branches: covered_branches / num_branches (raw branch counts, branch measurement enabled)
- functions: functions with at least one executed statement / all functions (coverage.py "functions" regions,
  module-level region "" excluded)
The raw counts are kept next to each percentage. Nothing is estimated when the raw report is missing.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "reports/unit-test/coverage.json"
TARGET = ROOT / "reports/unit-test/coverage-summary.json"


def pct(covered: int, total: int) -> float:
    return round(100.0 * covered / total, 2) if total else 100.0


def main() -> int:
    raw = json.loads(SOURCE.read_text(encoding="utf-8"))
    if raw.get("meta", {}).get("branch_coverage") is not True:
        raise SystemExit("Branch measurement is not enabled in the raw coverage report")
    totals = raw["totals"]
    functions_total = functions_covered = 0
    for data in raw["files"].values():
        for name, region in data.get("functions", {}).items():
            if name == "":
                continue
            functions_total += 1
            if region["summary"]["covered_lines"] > 0:
                functions_covered += 1
    statements = {"covered": totals["covered_lines"], "total": totals["num_statements"]}
    branches = {"covered": totals["covered_branches"], "total": totals["num_branches"]}
    functions = {"covered": functions_covered, "total": functions_total}
    summary = {
        "source": "reports/unit-test/coverage.json",
        "source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        "tool": f"coverage.py {raw['meta']['version']} (branch=True)",
        "measured_files": len(raw["files"]),
        "total": {
            "statements": {**statements, "pct": pct(**statements)},
            "branches": {**branches, "pct": pct(**branches)},
            "functions": {**functions, "pct": pct(**functions)},
            "lines": {**statements, "pct": pct(**statements)},
        },
    }
    TARGET.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary["total"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
