# trace: NFR-OM-06
"""Round 8 re-check of the 35 BLOCKED / NOT_RUN cases of round 7 (AUTOMATION_BLOCKED repair, cycle 2).

Writes reports/integration-test/analysis/blocked-recheck-round-8.json from the plan (round-8 definitions and notes),
the definitions before the change (analysis/round-8-plan-changes.json) and the round-8 evidence (actual results).
Nothing is decided here that is not in the plan / evidence: the action per case and the dependency of the cases
that stay BLOCKED / NOT_RUN are listed explicitly below.

Usage (repository root):  python reports/integration-test/tools/round8_recheck_report.py
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / "reports" / "integration-test"

ACTION = {
    # converted to an executable check of the requirement text
    "IT-143": ("CONVERTED", None, "検証方法『公開されている脆弱性情報と照合する』をネットワークを要する実施条件付きで自動実行"),
    "IT-131": ("CONVERTED", None, "根拠欄『定期的に実行するバッチ処理を持たない』を ENV-01 で観測"),
    "IT-144": ("CONVERTED", None, "根拠欄『多要素認証を設けない』を ENV-01 で観測"),
    "IT-145": ("CONVERTED", None, "根拠欄『変更・再設定の機能は対象外、有効期限・初期パスワードの変更強制を設けない』を ENV-01 で観測"),
    "IT-147": ("CONVERTED", None, "根拠欄『送信元単位のリクエスト数の制限を行わない（ログイン試行回数の制限も対象外）』を ENV-01 で観測"),
    "IT-148": ("CONVERTED", None, "根拠欄『画面・API にファイルをアップロードする機能が無い』を ENV-01 で観測"),
    "IT-153": ("CONVERTED", None, "対応方針『本システムは法定事項の表示機能を持たない』と確認方法（1.2）を ENV-01・要件定義書で確認"),
    "IT-154": ("CONVERTED", None, "求められる事項『実在の決済サービス・外部サービスと接続しない』を外部への経路の無い ENV-01 で確認"),
    # the ENV-01 part split into a GAP_FILL case, the original keeps the ENV-02 / document / human part
    "IT-126": ("SPLIT_AND_KEPT", "IT-157", "ENV-01 の停止→復旧後の全機能再開を IT-157 へ分割"),
    "IT-134": ("SPLIT_AND_KEPT", "IT-159", "システムの処理が保管期間内の監査ログを削除しないことを IT-159 へ分割"),
    "IT-140": ("SPLIT_AND_KEPT", "IT-158", "在庫数量が定義ファイルの値のまま反映されることを IT-158 へ分割"),
    "IT-152": ("SPLIT_AND_KEPT", "IT-159", "システムの処理が7年以内の注文関連データを削除・変更しないことを IT-159 へ分割"),
    "IT-155": ("SPLIT_AND_KEPT", "IT-156", "ブラウザ操作で機械的に判定できる達成基準を IT-156 へ分割"),
}

DEPENDENCY = {
    "IT-121": (["NFR-AV-02", "NFR-AV-04", "NFR-AV-05", "NFR-OM-19", "MON-01"], ["NOQ-01", "NOQ-02"], ["DIF-02"], "本番環境の構築・運用（ENV-02）、本番運用手順書の作成"),
    "IT-122": (["NFR-AV-03", "NFR-OM-19"], ["NOQ-01"], ["DIF-02"], "本番運用手順書の作成・運用（ENV-02）"),
    "IT-123": (["NFR-AV-04", "MON-07"], ["NOQ-01", "NOQ-02"], ["DIF-03"], "本番環境の構築（ENV-02）"),
    "IT-124": (["NFR-AV-05", "NFR-OM-19", "MON-01"], ["NOQ-01", "NOQ-02", "NOQ-03"], ["DIF-03"], "本番運用手順書の作成・運用（ENV-02）"),
    "IT-125": (["NFR-AV-07", "NFR-AV-04", "NFR-OM-19"], ["NOQ-01"], ["DIF-03"], "本番環境の構築（ENV-02、本番稼働前のリストア）"),
    "IT-126": (["NFR-AV-08", "NFR-OM-19"], ["NOQ-01"], ["DIF-03"], "本番運用手順書の作成・運用（ENV-02）"),
    "IT-129": (["NFR-AV-11", "NFR-AV-04"], ["NOQ-01"], ["DIF-03"], "本番環境の構築（ENV-02）"),
    "IT-130": (["NFR-AV-12", "NFR-AV-04", "NFR-OM-19"], ["NOQ-01"], ["DIF-03"], "本番環境の構築（ENV-02、本番稼働前のリストア）"),
    "IT-132": (["NFR-PF-13", "NFR-AV-04", "MON-07"], ["NOQ-01", "NOQ-02"], ["DIF-03"], "本番環境の構築（ENV-02）"),
    "IT-133": (["NFR-OM-02"], ["NOQ-01"], ["DIF-06"], "本番環境の構築・運用（ENV-02、稼働後90日）"),
    "IT-134": (["NFR-OM-03", "NFR-OM-19"], ["NOQ-01"], ["DIF-06"], "本番運用手順書の作成・運用（ENV-02）"),
    "IT-135": (["NFR-OM-08", "NFR-OM-19"], ["NOQ-01", "NOQ-03"], ["DIF-05"], "本番運用体制の確定・運用（ENV-02）"),
    "IT-136": (["NFR-OM-09", "MON-01〜MON-10"], ["NOQ-02", "NOQ-01"], ["DIF-04"], "本番環境の構築（ENV-02、稼働前の閾値超過の擬似発生）"),
    "IT-137": (["NFR-OM-10", "NFR-OM-09"], ["NOQ-02"], ["DIF-04"], "本番環境の構築（ENV-02）"),
    "IT-138": (["NFR-OM-14", "NFR-OM-19"], ["NOQ-01"], ["DIF-05"], "本番運用（ENV-02）、本番運用手順書の作成"),
    "IT-139": (["NFR-OM-16", "NFR-OM-19"], ["NOQ-01", "NOQ-03"], ["DIF-05"], "本番運用体制の確定・運用（ENV-02）"),
    "IT-140": (["NFR-MG-05"], ["NOQ-01", "NOQ-03"], [], "本番移行計画の作成（稼働開始前 2027-03-29〜03-31）"),
    "IT-142": (["NFR-SC-02", "MON-10"], ["NOQ-01", "NOQ-04"], ["DIF-08"], "本番環境の構築（ENV-02）"),
    "IT-146": (["NFR-SC-20", "NFR-AV-11"], ["NOQ-01"], ["DIF-07"], "本番環境の構築（ENV-02）"),
    "IT-149": (["NFR-EN-06"], ["NOQ-01"], ["DIF-07"], "本番基盤の選定（ENV-02）"),
    "IT-150": (["NFR-EN-10"], ["NOQ-07"], [], "更新計画の作成（稼働開始前）"),
    "IT-152": (["NFR-LG-03", "NFR-OM-19"], ["NOQ-01"], [], "本番運用手順書の作成（ENV-02）"),
    "IT-127": (["NFR-AV-09"], [], [], "なし（目標値『不要』・検証方法『該当なし』）"),
    "IT-128": (["NFR-AV-10"], [], [], "なし（全欄『該当なし』）"),
    "IT-141": (["NFR-MG-06"], [], [], "なし（全欄『該当なし』）"),
    "IT-151": (["NFR-EN-13"], [], [], "なし（全欄『該当なし』）"),
    "IT-155": (["NFR-US-05", "NFR-LG-08"], [], [], "人による互換性・操作性テスト（チェックリスト確認）"),
}


def main() -> int:
    plan = json.loads((REPORTS / "integration-test-plan.json").read_text(encoding="utf-8"))
    evidence = json.loads((REPORTS / "integration-test-evidence.json").read_text(encoding="utf-8"))
    changes = json.loads((REPORTS / "analysis" / "round-8-plan-changes.json").read_text(encoding="utf-8"))
    round7 = json.loads((REPORTS / "analysis" / "blocked-recheck-round-7.json").read_text(encoding="utf-8"))
    cases = {c["case_id"]: c for c in plan["cases"]}
    results = {c["case_id"]: c for c in evidence["case_results"]}
    items = []
    for old in round7["items"]:
        cid = old["case_id"]
        case, result = cases[cid], results[cid]
        action, split_to, how = ACTION.get(cid, ("KEPT", None, "ENV-01・開発工程で確認できる部分なし（理由は reason）"))
        entry = {
            "case_id": cid,
            "requirement_id": case["requirement_id"],
            "result_round_7": old["result_round_7"],
            "action_round_8": action,
            "how": how,
            "definition_changed": cid in changes["converted_to_automatable"],
            "result_round_8": result["result"],
            "classification_round_8": result["classification"],
        }
        if split_to:
            split = results[split_to]
            entry["split_to"] = {"case_id": split_to, "requirement_id": cases[split_to]["requirement_id"],
                                 "result_round_8": split["result"], "classification": split["classification"]}
        if result["result"] in ("BLOCKED", "NOT_RUN"):
            reqs, noqs, difs, phase = DEPENDENCY[cid]
            entry.update({"reason": result.get("not_executed_reason"),
                          "depends_on": {"requirements": reqs, "open_questions": noqs, "differences": difs,
                                         "phase": phase}})
        items.append(entry)
    new_cases = []
    for cid in changes["added_gap_fill"]:
        new_cases.append({"case_id": cid, "requirement_id": cases[cid]["requirement_id"],
                          "split_from": sorted(k for k, v in ACTION.items() if v[1] == cid),
                          "result_round_8": results[cid]["result"], "classification": results[cid]["classification"]})
    summary = {
        "rechecked": len(items),
        "converted_executed": sum(1 for i in items if i["action_round_8"] == "CONVERTED"),
        "converted_pass": sum(1 for i in items if i["action_round_8"] == "CONVERTED" and i["result_round_8"] == "PASS"),
        "split_into_gap_fill": len(new_cases),
        "gap_fill_pass": sum(1 for n in new_cases if n["result_round_8"] == "PASS"),
        "still_blocked": sum(1 for i in items if i["result_round_8"] == "BLOCKED"),
        "still_not_run": sum(1 for i in items if i["result_round_8"] == "NOT_RUN"),
        "results_round_8": dict(Counter(i["result_round_8"] for i in items)),
    }
    document = {
        "run_id": plan["run_id"],
        "workflow_profile": plan["workflow_profile"],
        "execution_round": evidence["execution_round"],
        "purpose": "AUTOMATION_BLOCKED 修正ループ cycle 2：round 7 の BLOCKED 23件・NOT_RUN 12件を要件本文（要件内容・目標値・測定条件・"
                   "検証方法・根拠／対応方針・確認方法）に照らして再確認し、実施できる対処を行う。期待値・要件の解釈は緩めず、"
                   "本番の成果物は作らない",
        "rules": [
            "本文が観測可能な振る舞い・制約を定める（〜を行わない・〜を持たない・〜は対象外とし〜となる）場合は ENV-01 で確認する自動テストへ変更し、期待値は本文から導く",
            "本文が検証方法を『該当なし』とするだけで観測できる振る舞いが無い場合は NOT_RUN のまま理由を記録する",
            "BLOCKED は要件本文の代替確認と ENV-01 で確認できる部分を項目ごとに確かめ、確認できる部分は GAP_FILL として分割し、残る部分は依存先（要件ID・未決事項ID・工程）を明記して残す",
        ],
        "summary": summary,
        "items": items,
        "new_gap_fill_cases": new_cases,
        "plan_changes": "reports/integration-test/analysis/round-8-plan-changes.json",
    }
    (REPORTS / "analysis" / "blocked-recheck-round-8.json").write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
