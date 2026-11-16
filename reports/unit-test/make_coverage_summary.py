#!/usr/bin/env python3
"""Build reports/unit-test/coverage-summary.json from the raw coverage.py JSON.

The Unit Test Policy asks for statements / branches / functions / lines.
coverage.py reports statements (= lines) and branches directly; function
coverage is derived here from the executed line numbers of the same run:
a function or method counts as covered when at least one statement of its
body was executed. Nothing is estimated - every value comes from the raw
measurement produced by the recorded test run.

Usage (from the repository root):
    python reports/unit-test/make_coverage_summary.py
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "reports/unit-test/coverage.json"
OUT = ROOT / "reports/unit-test/coverage-summary.json"
# Paths inside the raw report are relative to the application directory
# (/srv/app inside the container == app/ in the repository).
SOURCE_ROOT = ROOT / "app"


def function_coverage(files: dict) -> tuple[int, int]:
    total = 0
    covered = 0
    for relative, data in files.items():
        path = SOURCE_ROOT / relative
        if not path.is_file():
            continue
        executed = set(data.get("executed_lines", []))
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            body_lines = {
                line
                for statement in node.body
                for line in range(statement.lineno, (statement.end_lineno or statement.lineno) + 1)
            }
            total += 1
            if body_lines & executed:
                covered += 1
    return covered, total


def percent(covered: int, total: int) -> float:
    return round(100 * covered / total, 2) if total else 100.0


def main() -> int:
    raw = json.loads(RAW.read_text(encoding="utf-8"))
    totals = raw["totals"]
    if raw.get("meta", {}).get("branch_coverage") is not True:
        raise SystemExit("branch coverage is not enabled in the raw report")

    statements_covered = totals["covered_lines"]
    statements_total = totals["num_statements"]
    branches_covered = totals["covered_branches"]
    branches_total = totals["num_branches"]
    functions_covered, functions_total = function_coverage(raw["files"])

    summary = {
        "total": {
            "statements": percent(statements_covered, statements_total),
            "branches": percent(branches_covered, branches_total),
            "functions": percent(functions_covered, functions_total),
            "lines": percent(statements_covered, statements_total),
        },
        "counts": {
            "statements": {"covered": statements_covered, "total": statements_total},
            "branches": {"covered": branches_covered, "total": branches_total},
            "functions": {"covered": functions_covered, "total": functions_total},
            "lines": {"covered": statements_covered, "total": statements_total},
        },
        "source": "reports/unit-test/coverage.json",
        "tool": raw.get("meta", {}).get("version", ""),
        "branch_coverage_enabled": True,
    }
    OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary["total"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
