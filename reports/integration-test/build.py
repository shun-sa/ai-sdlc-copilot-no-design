# -*- coding: utf-8 -*-
"""Generate the Integration Test reports of RUN-C0-20261113-01 from the catalog.

Commands:
    python reports/integration-test/build.py initial   # AI INITIAL cases (frozen)
    python reports/integration-test/build.py plan      # final test plan
    python reports/integration-test/build.py results   # evidence / reports from junit.xml
"""

import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from catalog import CASES, COVERAGE, CRITERIA, GAP_CASES  # noqa: E402

# Requirement namespace of the Traceability Policy (ids.requirement).
# CMN / ERR / MSG / BR / AC are real identifiers of the requirement documents but
# they are not requirement IDs, so they are kept in `notes` instead of
# `requirement_id` (Traceability C01). No information is dropped.
REQUIREMENT_ID = re.compile(r"^(?:FR|NFR|SEC|CON|DR|IFR|UIR|UC)(?:-[A-Z0-9]+)*-[0-9]{2,}$")
ACCEPTANCE_ID = re.compile(r"^AC(?:-[A-Z0-9]+)*-[0-9]{2,}$")

# Cases whose original requirement_id contained only common-specification IDs.
# The requirement IDs below are the機能 the case actually exercises (確認済み)。
REQUIREMENT_FALLBACK = {
    "ITC-ERR-001": ["FR-021", "FR-030", "FR-033", "FR-041"],
    "ITC-ERR-003": ["FR-030", "FR-031"],
}

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports" / "integration-test"
RUN_ID = "RUN-C0-20261113-01"
JST = timezone(timedelta(hours=9))

EXTERNAL_INPUT = {
    "provided": False,
    "user_confirmed_without_external_cases": True,
    "standard_location": "external-tests/integration-test/",
    "location_existed_at_decision": False,
    "decision": "USER_CONFIRMED_NO_EXTERNAL_CASES",
    "decided_at": "2026-11-13T21:45:00+09:00",
    "decided_by": "ユーザー（SDLC Orchestrator 経由で external_cases_confirmed_absent: true として受領）",
    "requested_status_returned_to_orchestrator": "EXTERNAL_TEST_INPUT_REQUIRED",
    "note": (
        "AI INITIAL ケースの固定後に標準配置先を確認した時点で external-tests/integration-test/ は存在しなかった。"
        "Integration Test Agent は自身で外部ケースなしと判断せず EXTERNAL_TEST_INPUT_REQUIRED を返し、"
        "ユーザーが明示的に外部ケースなしで続行することを選択した結果として記録している"
        "（『配置されていない』状態と『利用者が明示的に選択した』状態は区別する）。"
    ),
}


def coverage_items():
    items = []
    for cid, key, req, point, category, criterion, condition, expected in COVERAGE:
        items.append(
            {
                "coverage_id": cid,
                "coverage_key": key,
                "requirement_id": req,
                "related_adr": None,
                "integration_point": point,
                "test_category": category,
                "criterion": criterion,
                "condition": condition,
                "expected_behavior": expected,
            }
        )
    return items


def split_identifiers(case_id, raw):
    """Split the catalog's ID list into requirement IDs and the rest (C01)."""
    tokens = [token.strip() for token in raw.split(",") if token.strip()]
    requirements = [token for token in tokens if REQUIREMENT_ID.match(token)]
    acceptance = [token for token in tokens if ACCEPTANCE_ID.match(token)]
    common = [
        token
        for token in tokens
        if not REQUIREMENT_ID.match(token) and not ACCEPTANCE_ID.match(token)
    ]
    if not requirements:
        requirements = list(REQUIREMENT_FALLBACK[case_id])
    return requirements, acceptance, common


def frozen_initial_cases():
    """The frozen AI INITIAL artefact: the reference for every amendment."""
    path = OUT / "ai-initial-cases.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return {case["case_id"]: case for case in data["cases"]}


def case_objects(include_gap_fill=True):
    """Plan case objects plus the amendment record against the frozen INITIAL."""
    frozen = frozen_initial_cases()
    cases = []
    amendments = []
    source = [(case, "INITIAL") for case in CASES]
    if include_gap_fill:
        source += [(case, "GAP_FILL") for case in GAP_CASES]
    for (cid, title, req, category, criterion, pre, inp, steps, expected, keys, ref), stage in source:
        requirements, acceptance, common = split_identifiers(cid, req)
        notes = "automation: " + ref
        requirement_id = ", ".join(requirements)
        if acceptance:
            notes += " | 関連受入基準: " + ", ".join(acceptance)
        if common:
            notes += " | 関連共通仕様・エラー種別・業務ルール: " + ", ".join(common)

        reference = frozen.get(cid)
        if reference is not None and (
            reference["requirement_id"] != requirement_id or reference["notes"] != notes
        ):
            frozen_tokens = [
                token.strip()
                for token in reference["requirement_id"].split(",")
                if token.strip()
            ]
            added = [value for value in requirements if value not in frozen_tokens]
            fallback = [value for value in added if cid in REQUIREMENT_FALLBACK]
            amendments.append(
                {
                    "case_id": cid,
                    "generation_stage": stage,
                    "frozen_requirement_id": reference["requirement_id"],
                    "plan_requirement_id": requirement_id,
                    "relocated_to_notes_required_by_c01": acceptance + common,
                    "added_because_requirement_id_would_be_empty": fallback,
                    "added_for_accuracy_not_required_by_c01": [
                        value for value in added if value not in fallback
                    ],
                    "case_content_changed": False,
                }
            )
        cases.append(
            {
                "case_id": cid,
                "origin": "AI_GENERATED",
                "generation_stage": stage,
                "title": title,
                "requirement_id": requirement_id,
                "related_adr": None,
                "test_category": category,
                "criterion": criterion,
                "precondition": pre,
                "input": inp,
                "steps": steps,
                "expected_result": expected,
                "execution_type": "AUTOMATABLE",
                "coverage_keys": keys,
                "notes": notes,
            }
        )
    return cases, amendments


def check_consistency(cases, coverage):
    keys = {item["coverage_key"] for item in coverage}
    problems = []
    seen = set()
    for case in cases:
        if case["case_id"] in seen:
            problems.append(f"duplicate case_id {case['case_id']}")
        seen.add(case["case_id"])
        if case["criterion"] not in CRITERIA:
            problems.append(f"{case['case_id']}: unknown criterion {case['criterion']}")
        for key in case["coverage_keys"]:
            if key not in keys:
                problems.append(f"{case['case_id']}: unknown coverage_key {key}")
    covered = {key for case in cases for key in case["coverage_keys"]}
    for key in sorted(keys - covered):
        problems.append(f"coverage not covered by any case: {key}")
    return problems


def write(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print(f"[WROTE] {path.relative_to(ROOT).as_posix()}")


def automation_ref(case):
    """`notes` holds the automation reference first, then the relocated IDs."""
    return case["notes"].split("automation: ", 1)[1].split(" | ", 1)[0].strip()


def junit_results():
    """(classname, name) -> (status, time, message)."""
    path = OUT / "junit.xml"
    results = {}
    root = ET.parse(path).getroot()
    for case in root.iter("testcase"):
        name = re.sub(r"\[.*\]$", "", case.get("name", ""))
        status, message = "PASS", ""
        failure = case.find("failure")
        error = case.find("error")
        skipped = case.find("skipped")
        if failure is not None:
            status = "FAIL"
            message = (failure.get("message") or "")[:800]
        elif error is not None:
            status = "ERROR"
            message = (error.get("message") or "")[:800]
        elif skipped is not None:
            status = "BLOCKED"
            message = (skipped.get("message") or "")[:800]
        results[(case.get("classname", ""), name)] = (
            status,
            float(case.get("time", 0.0)),
            message,
        )
    return results


def main() -> int:
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    coverage = coverage_items()
    cases, amendments = case_objects()
    problems = check_consistency(cases, coverage)
    if problems:
        for problem in problems:
            print(f"[CATALOG ERROR] {problem}", file=sys.stderr)
        return 2

    if command == "initial":
        print(
            "[REFUSED] AI INITIAL cases are frozen for this run and are not regenerated.",
            file=sys.stderr,
        )
        return 2

    if command == "plan":
        write(
            OUT / "integration-test-plan.json",
            {
                "schema_version": 1,
                "run_id": RUN_ID,
                "phase": "INTEGRATION_TEST",
                "workflow_profile": "NO_DESIGN_ADDR",
                "generated_at": datetime.now(JST).isoformat(timespec="seconds"),
                "external_input": EXTERNAL_INPUT,
                "case_counts": {
                    "ai_initial": sum(
                        1 for case in cases if case["generation_stage"] == "INITIAL"
                    ),
                    "ai_gap_fill": sum(
                        1 for case in cases if case["generation_stage"] == "GAP_FILL"
                    ),
                    "external": 0,
                    "total": len(cases),
                },
                "test_environment": {
                    "description": "docker compose（app + db）。使い捨て試験データベース test_minicommerce",
                    "command": (
                        "docker compose run --rm -T -v <repo>:/workspace -e PYTHONPATH=/srv/app "
                        "-w /srv/app app pytest /workspace/tests/integration "
                        "-c /srv/app/pyproject.toml --junit-xml=/workspace/reports/integration-test/junit.xml "
                        "--junit-prefix=tests.integration"
                    ),
                },
                "initial_case_amendments": {
                    "reason": (
                        "(1) Traceability C01（2026-11-13 22:25 の監査, cycle 0）への対応として、"
                        "requirement_id には要件名前空間（FR/NFR/SEC/CON/DR/IFR/UIR/UC）のIDだけを置き、"
                        "実在する CMN/ERR/MSG/BR の共通仕様IDと AC の受入基準IDを notes へ移設した（情報は削除していない）。"
                        "ITC-ERR-001 と ITC-ERR-003 は共通仕様IDのみを持っていたため、当該ケースが実際に実行する機能の要件IDを明示した。"
                        "(2) Security Review（2026-11-13 23:09, cycle 0）対応の再実行にあわせ、"
                        "ケースが実際に検証している要件IDを追記した（NFR-EN-05 / NFR-OM-04 / NFR-PF-08）。"
                        "これは C01 が要求した訂正ではなく正確性のための追記であり、固定済み INITIAL との差分を C01 起因分より広げている。"
                        "AI INITIAL の品質（最初の生成が用いた requirement_id の記法と網羅）を読み取れるよう、両者を欄で区別している。"
                    ),
                    "classification": {
                        "relocated_to_notes_required_by_c01": "C01 がフィールド規約違反として不合格にした識別子の移設",
                        "added_because_requirement_id_would_be_empty": "移設の結果 requirement_id が空になるため補った要件ID",
                        "added_for_accuracy_not_required_by_c01": "機械検査は要求していないが、ケースが実際に検証している要件ID",
                    },
                    "unchanged_fields": [
                        "case_id", "title", "steps", "input", "precondition", "expected_result",
                        "origin", "generation_stage", "criterion", "test_category",
                        "execution_type", "coverage_keys", "related_adr",
                    ],
                    "frozen_artifact": "reports/integration-test/ai-initial-cases.json（未変更・ハッシュ固定済み）",
                    "amended_case_count": len(amendments),
                    "amendments": amendments,
                },
                "cases": cases,
            },
        )
        print(f"[AMENDED] requirement_id/notes corrected on {len(amendments)} frozen INITIAL case(s)")
        return 0

    if command == "results":
        return write_results(cases, coverage)

    print(__doc__)
    return 2


def write_results(cases, coverage):
    from results import build_results  # noqa: E402

    return build_results(cases, coverage, OUT, ROOT, RUN_ID, JST, EXTERNAL_INPUT, junit_results, write, automation_ref)


if __name__ == "__main__":
    sys.exit(main())
