# trace: NFR-OM-06
"""Classification table of the 80 NFRs reported by C10 (reports/traceability/validation-result.json).

(a) the verification method runs as an automated test in ENV-01 and the requirement is met (PASS)
(b) the presupposed artefact is missing or the check shows a requirement violation -> IMPLEMENTATION_ERROR
(c) not executable in ENV-01 / development -> NOT_AUTOMATABLE, BLOCKED or NOT_RUN with the reason (kept in the plan)

Derived from the plan (case definitions / notes) and the current evidence only.
Usage (repository root):  python reports/integration-test/tools/nfr_classification_report.py
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / "reports" / "integration-test"
sys.path.insert(0, str(Path(__file__).resolve().parent))

from round3_nfr_cases import C10_IDS  # noqa: E402

NFR_RE = re.compile(r"NFR-[A-Z]{2}-\d{2}")


def main() -> int:
    plan = json.loads((REPORTS / "integration-test-plan.json").read_text(encoding="utf-8"))
    evidence = json.loads((REPORTS / "integration-test-evidence.json").read_text(encoding="utf-8"))
    results = {c["case_id"]: c for c in evidence["case_results"]}
    rows = []
    for nfr in C10_IDS:
        members = [c for c in plan["cases"] if nfr in NFR_RE.findall(c["requirement_id"]) and c["generation_stage"] == "GAP_FILL"
                   and int(c["case_id"][3:]) >= 77]
        parts, basis, cases = [], [], []
        for case in members:
            res = results.get(case["case_id"], {})
            result, cls = res.get("result", "NOT_RUN"), res.get("classification")
            cases.append({"case_id": case["case_id"], "execution_type": case["execution_type"], "result": result,
                          "classification": cls})
            if case["execution_type"] == "NOT_AUTOMATABLE":
                parts.append("c")
                basis.append(f"{case['case_id']}（{result}）：{res.get('not_executed_reason') or case.get('notes')}")
            elif result == "PASS":
                parts.append("a")
                basis.append(f"{case['case_id']}（PASS）：{case['expected_result']}")
            elif cls == "IMPLEMENTATION_ERROR":
                parts.append("b")
                basis.append(f"{case['case_id']}（{result}・IMPLEMENTATION_ERROR）：{res.get('error_cause')}")
            elif cls == "ENVIRONMENT_ERROR":
                parts.append("a(ENV)")
                basis.append(f"{case['case_id']}（{result}・ENVIRONMENT_ERROR）：{res.get('error_cause')}")
            else:
                parts.append("a?")
                basis.append(f"{case['case_id']}（{result}・{cls}）：{res.get('error_cause') or res.get('error_message')}")
        label = "+".join(dict.fromkeys(sorted(parts, key=lambda p: "ab?c".find(p[0]))))
        rows.append({"requirement_id": nfr, "classification": label, "cases": cases, "basis": basis})
    counts = Counter(r["classification"] for r in rows)
    document = {
        "run_id": evidence["run_id"], "workflow_profile": evidence["workflow_profile"],
        "execution_round": evidence["execution_round"],
        "source": "reports/traceability/validation-result.json C10 WARN 80件（TEST_TRACEABILITY_MISSING、route INTEGRATION_TEST）",
        "definitions": {
            "a": "ENV-01で要件記載の検証方法（代替確認を含む）を自動テストとして実行し、要件を満たした",
            "b": "検証方法が前提とする成果物が無い、または検証の結果が要件違反（IMPLEMENTATION_ERROR、期待値は要件どおり）",
            "c": "ENV-01・開発工程では実行できない（ENV-02の運用時測定のみ、人による評価、検証方法が該当なし）。"
                 "計画にNOT_AUTOMATABLEとして残しBLOCKED/NOT_RUNを記録",
            "a(ENV)": "ENV-01で自動実行できる（a の対象）が、最終実行では測定環境の外部負荷によりFAIL（ENVIRONMENT_ERROR、環境の担当へ）",
        },
        "summary": dict(sorted(counts.items())),
        "rows": rows,
    }
    (REPORTS / "nfr-c10-classification.json").write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n",
                                                          encoding="utf-8")
    lines = [f"# C10 未到達NFR 80件の分類（{document['run_id']}・round {document['execution_round']}）", "",
             f"出典：{document['source']}", ""]
    lines += [f"- ({k}) {v}" for k, v in document["definitions"].items()]
    lines += ["", "## 集計", "", "| 分類 | 件数 |", "|---|---|"] + [f"| {k} | {v} |" for k, v in document["summary"].items()]
    lines += ["", "## 一覧", "", "| NFR ID | 分類 | ケースID（結果） | 根拠 |", "|---|---|---|---|"]
    for row in rows:
        cases = "、".join(f"{c['case_id']}（{c['result']}）" for c in row["cases"])
        basis = "<br>".join(b.replace("|", "／").replace("\n", " ") for b in row["basis"])
        lines.append(f"| {row['requirement_id']} | {row['classification']} | {cases} | {basis} |")
    (REPORTS / "nfr-c10-classification.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(document["summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
