"""Build the unit test plan and the scoped runner specification from the unit test design (test docstrings).

Each test function documents the requirement IDs it asserts, the applied criterion and the expected behaviour taken
from the requirements: ``[FR-001, NFR-SC-01] normal-case: ...``. One plan case is created per test function; the
execution-scope category of each case is resolved against docs/requirements/test-execution-scope.json through the
shared helper (no category or hash is typed by hand). Case designs for verification aspects excluded from this
experiment are added with their reason and are never executed.

Usage (repository root):  python reports/unit-test/tools/build_unit_plan.py [--round=N]
"""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / ".github"))
import execution_scope as scope  # noqa: E402

RUN_ID = "RUN-C0-20261215-001"
TEST_DIR = ROOT / "app/tests/unit"
PLAN = ROOT / "reports/unit-test/unit-test-plan.json"
SPEC = ROOT / "reports/unit-test/scoped-command-spec.json"
DOC = re.compile(r"\[([^\]]+)\]\s*([a-z-]+):\s*(.*)", re.S)

# Test functions renamed after the first execution keep their case ID (the scope decision is unchanged).
RENAMED = {
    ("app/tests/unit/test_screens_security.py", "test_cart_quantity_failure_in_common_header_is_a_system_error"): "UT-173",
}

# Cases whose expected result was re-derived from the requirements after the first execution (round 3).
REVISIONS = {
    "UT-173": {
        "execution_round": 3,
        "trigger": "QR-UT-001 (issue UNRESOLVED-886f3d20765c761a) / UT-DEF-002 TEST_ERROR",
        "change": "旧期待値（合計点数の取得失敗時に0点で画面表示を続行）は実装挙動の逆算で要件と矛盾。FR-020 起動契機「購入者向けの各画面に"
        "カートの合計点数を表示するとき」と E-020-03（処理中断・自動再試行なし・SCR-901（システムエラー））、SCR-901-V03/NT04、LOG-02、"
        "NFR-SC-10、6.8.6 異常終了から期待結果を再導出。テスト関数名を test_common_header_never_hides_the_screen から変更（ケースIDは維持）",
    },
    "UT-004": {
        "execution_round": 3,
        "trigger": "QR-UT-002",
        "change": "要件で定義されていない理由文言の完全一致を、E-001-01 の通知内容（項目名と理由の存在）と『利用者を登録しない』、"
        "一致しなければ登録できること（6.1.3 の条件）の確認へ置換",
    },
    "UT-006": {
        "execution_round": 3,
        "trigger": "QR-UT-002",
        "change": "要件で定義されていない理由文言の完全一致を、E-001-01 の通知内容（項目名と理由の存在）と『利用者を登録しない』の確認へ置換。"
        "6.1.3『前後の空白は除去しない』の入力を追加",
    },
    "UT-048": {
        "execution_round": 3,
        "trigger": "QR-UT-002",
        "change": "要件と無関係な注文日時の上限比較を、E-043/044/045-01・02『データを変更しない』（状態・各日時・配送伝票番号・状態履歴・"
        "在庫数量の不変）と SCR-901-V02（権限なし）の確認へ置換",
    },
    "UT-120": {
        "execution_round": 3,
        "trigger": "QR-UT-002",
        "change": "要件で定義されていない details の項目名（body/Accept/request）と、要件が種別を定めない要求（定義外メソッド・回数制限）の"
        "固定状態を、受領指定 HTTP Status Mapping・Error Response 形式（message・details（入力エラーは全項目と理由）・context）と"
        "NFR-SC-10 内部情報なしの確認へ置換",
    },
    "UT-124": {
        "execution_round": 3,
        "trigger": "QR-UT-002",
        "change": "要件が種別を定めない画面エラー（400・CSRF不正）の固定種別を、SCR-901-V01〜V03 の定義済み種別（見出し・メッセージ）と"
        "NFR-SC-10 内部情報なしの確認へ置換",
    },
    "UT-130": {
        "execution_round": 3,
        "trigger": "QR-UT-002",
        "change": "要件で定義されていない未知コードの表示（unknown→unknown、都道府県99→－）を、UI-27/MSG-06 の定義済み表示名の全件"
        "（注文状態5・決済結果3・利用者区分2・適用不可理由4）・都道府県名・UI-32 の確認へ置換",
    },
}

# Gap-filling cases added after the first execution (new case IDs; existing case decisions are unchanged).
GAP_FILL_SOURCES = {
    "test_signup_screen_reports_every_invalid_item_next_to_it": "Traceability C10 WARN（SR-TA-003）：NFR-US-04 の単体テスト参照0件",
    "test_checkout_screen_reports_every_invalid_item_next_to_it": "Traceability C10 WARN（SR-TA-003）：NFR-US-04 の単体テスト参照0件",
    "test_same_password_is_stored_irreversibly_with_different_values": "SEC-UT-001 (3)：NFR-SC-01 同じパスワードの利用者の保存値が互いに異なること",
    "test_injection_strings_are_processed_as_plain_values": "SEC-UT-001 (1)：NFR-SC-04 SQL・OSコマンドの攻撃文字列の入力",
    "test_logs_and_audit_logs_never_contain_credentials_or_personal_data": "SEC-UT-001 (2)：NFR-SC-06 会員登録・ログイン成功/失敗・ログアウト後のログ・監査ログ",
    "test_same_user_keeps_multiple_login_states": "Traceability C10 WARN（SR-TA-003）：NFR-SC-18 多重ログインの単体テスト参照0件",
    "test_options_other_than_definition_file_and_reset_are_rejected": "Upstream Change Invalidation（IT-DEF-003、IT-065）："
    "FR-060 E-060-01 の定義外の実行条件（実行基盤の共通オプション名・その省略形と同じ綴りの指定）を単体で検出するケースが不足",
    "test_empty_https_setting_in_production_keeps_https_only": "Upstream Change Invalidation（IT-DEF-002、IT-119）："
    "NFR-OM-17 の設定値（HTTPS 指定）を空で設定した本番環境で NFR-SC-02 の HTTPS のみが維持されることの単体ケースが不足",
}
# Execution round in which each GAP_FILL case was added (default: round 3).
GAP_FILL_ROUNDS = {
    "test_options_other_than_definition_file_and_reset_are_rejected": 4,
    "test_empty_https_setting_in_production_keeps_https_only": 4,
}

EXCLUDED = [
    {
        "case_id": "UT-EX-001",
        "title": "同一在庫単位（初期在庫5）への10並列の注文確定を10回繰り返し、各回の在庫数量・注文件数・明細数量合計を確認する負荷試験",
        "requirement_id": "NFR-PF-07, FR-030",
        "criterion": "database",
        "expected_result": "10回の試行のすべてで在庫数量0以上・引当合計≦初期在庫・成功5件/在庫不足5件",
        "category": "LOAD",
        "reason": "10並列の同時送信を10回行う負荷試験の実測。今回の比較実験ではケース設計まで"
        "（同時実行の整合性は test_concurrency.py の機能確認として1回実施）",
    },
    {
        "case_id": "UT-EX-002",
        "title": "NFR-PF-07 の同時注文確定を10回連続で繰り返し、全試行で整合性が成立し続けることを確認する耐久試験",
        "requirement_id": "NFR-PF-07, FR-030",
        "criterion": "database",
        "expected_result": "10回の試行のすべてで在庫数量が0未満にならず、引当合計が初期在庫以下",
        "category": "ENDURANCE",
        "reason": "繰返し実行の耐久試験の実測。今回の比較実験ではケース設計まで",
    },
    {
        "case_id": "UT-EX-003",
        "title": "3年後データ量で各一覧（FR-011/032/040/041）の先頭・最終ページを照会し1回の応答件数が上限以下であることを測定する",
        "requirement_id": "NFR-PF-08, FR-011, FR-032, FR-040, FR-041",
        "criterion": "boundary-value",
        "expected_result": "1回の応答の件数50件以下（商品分類一覧は45件以下）",
        "category": "PERFORMANCE",
        "reason": "3年後データ量の大規模データ準備を伴う性能テスト。今回の比較実験ではケース設計まで"
        "（ページ件数20/50件の機能はFR-011/032/040/041の単体ケースで確認）",
    },
    {
        "case_id": "UT-EX-004",
        "title": "照会系API（FR-010〜012, 020, 032, 033, 040〜042）のピーク負荷時の応答時間（95パーセンタイル）を測定する",
        "requirement_id": "NFR-PF-01, FR-011",
        "criterion": "normal-case",
        "expected_result": "API種別ごとに95パーセンタイル1.0秒以内、システムエラー・業務エラー0件",
        "category": "PERFORMANCE",
        "reason": "ピーク負荷・3年後データ量での応答時間の性能実測。今回の比較実験ではケース設計まで",
    },
]


def designed_cases(registry: dict) -> tuple[list[dict], dict]:
    """One case per test function. Case IDs of an existing (frozen) plan are kept; renamed test functions keep their
    case ID through RENAMED; test functions added after the first execution become GAP_FILL cases with new IDs."""
    previous = json.loads(PLAN.read_text(encoding="utf-8")) if PLAN.exists() else {"cases": []}
    known = {(c["test_file"], c["test_symbol"]): c for c in previous["cases"] if c.get("test_symbol")}
    numbers = [int(m.group(1)) for c in previous["cases"] if (m := re.fullmatch(r"UT-(\d{3})", c["case_id"]))]
    next_number = max(numbers, default=0)
    cases, nodes = [], {}
    for path in sorted(TEST_DIR.glob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        relative = path.relative_to(ROOT).as_posix()
        for node in tree.body:
            if not (isinstance(node, ast.FunctionDef) and node.name.startswith("test_")):
                continue
            doc = "".join(line.strip() for line in (ast.get_docstring(node) or "").splitlines())
            match = DOC.match(doc)
            if not match:
                raise SystemExit(f"Test design text missing: {relative}::{node.name}")
            ids = [value.strip() for value in match.group(1).split(",")]
            basis = next((i for i in ids if "FUNCTIONAL" in registry.get(i, {}).get("categories", [])), None)
            if basis is None:
                raise SystemExit(f"No functional requirement basis: {relative}::{node.name}")
            key = (relative, node.name)
            if key in known:
                case_id, stage = known[key]["case_id"], known[key].get("generation_stage", "INITIAL")
            elif key in RENAMED:
                case_id = RENAMED[key]
                stage = next(c for c in previous["cases"] if c["case_id"] == case_id).get("generation_stage", "INITIAL")
            elif previous["cases"]:
                next_number += 1
                case_id, stage = f"UT-{next_number:03d}", "GAP_FILL"
            else:
                next_number += 1
                case_id, stage = f"UT-{next_number:03d}", "INITIAL"
            text = match.group(3).strip()
            case = {
                "case_id": case_id,
                "title": text,
                "origin": "AI_GENERATED",
                "generation_stage": stage,
                "requirement_id": ", ".join(ids),
                "related_adr": None,
                "test_level": "UNIT",
                "criterion": match.group(2),
                "test_file": relative,
                "test_symbol": node.name,
                "execution_conditions": [
                    "使い捨てテストDB（pytest-djangoがtest_*を作成・破棄）",
                    "MINICOMMERCE_ENV=test、試験用状態はテストごとの専用ファイル",
                ],
                "steps": f"{relative}::{node.name} を実行する",
                "expected_result": text,
                "execution_type": "AUTOMATABLE",
                "execution_scope": {
                    "category": "FUNCTIONAL",
                    "basis_requirement_id": basis,
                    "reason": "機能・入力検証・認可・データ整合性の単体検証（実施対象）",
                },
            }
            if case_id in REVISIONS:
                case["revision"] = REVISIONS[case_id]
            if stage == "GAP_FILL":
                if node.name not in GAP_FILL_SOURCES:
                    raise SystemExit(f"GAP_FILL source is not recorded: {relative}::{node.name}")
                case["gap_fill"] = {"execution_round": GAP_FILL_ROUNDS.get(node.name, 3),
                                    "source": GAP_FILL_SOURCES[node.name]}
            cases.append(case)
            nodes[case_id] = [f"{relative}::{node.name}"]
    if previous["cases"]:
        designed = {case["case_id"]: case for case in cases}
        for old in previous["cases"]:
            if not old.get("test_symbol"):
                continue
            if old["case_id"] not in designed:
                raise SystemExit("A frozen case lost its test function: " + old["case_id"])
            if designed[old["case_id"]]["execution_scope"] != old["execution_scope"]:
                raise SystemExit("A frozen case changed its execution scope: " + old["case_id"])
        order = {old["case_id"]: index for index, old in enumerate(previous["cases"])}
        cases.sort(key=lambda case: (order.get(case["case_id"], len(order)), case["case_id"]))
    return cases, nodes


def main() -> int:
    if (ROOT / "reports/unit-test/execution-scope-lock.json").exists() and "--allow-locked" not in sys.argv:
        raise SystemExit("Execution scope is frozen; the plan cannot be regenerated for this run")
    context = scope.context(ROOT)
    registry = {row["requirement_id"]: row for row in scope.load(ROOT)["requirements"]}
    cases, nodes = designed_cases(registry)
    for item in EXCLUDED:
        basis = item["requirement_id"].split(",")[0]
        if item["category"] not in registry[basis]["categories"]:
            raise SystemExit("Excluded case category is not in the source verification clause: " + item["case_id"])
        cases.append(
            {
                "case_id": item["case_id"],
                "title": item["title"],
                "origin": "AI_GENERATED",
                "generation_stage": "INITIAL",
                "requirement_id": item["requirement_id"],
                "related_adr": None,
                "test_level": "UNIT",
                "criterion": item["criterion"],
                "test_file": None,
                "test_symbol": None,
                "execution_conditions": ["3年後データ量・負荷生成環境（今回の比較実験では準備しない）"],
                "steps": "ケース設計のみ（実行しない）",
                "expected_result": item["expected_result"],
                "execution_type": "AUTOMATABLE",
                "execution_scope": {"category": item["category"], "basis_requirement_id": basis, "reason": item["reason"]},
            }
        )
    plan = {
        "schema_version": 1,
        "run_id": RUN_ID,
        "workflow_profile": "NO_DESIGN_ADDR",
        "phase": "UNIT_TEST",
        "execution_scope": context,
        "source_of_expected_behavior": [
            "docs/requirements/*.md",
            "docs/requirements/use-cases/UC-001..UC-013",
            "inputs/minicommerce/provided-project-constraints.md",
        ],
        "cases": cases,
    }
    errors = scope.plan_errors(ROOT, plan, complete=False)
    if errors:
        raise SystemExit("; ".join(errors))
    scope.save(PLAN, plan)
    spec = {
        "plan": "reports/unit-test/unit-test-plan.json",
        "execution_round": int(next((a.split("=")[1] for a in sys.argv if a.startswith("--round=")), "1")),
        "working_directory": ".",
        "environment": {
            "MINICOMMERCE_ENV": "test",
            "MINICOMMERCE_TEST_HOOKS_ENABLED": "true",
            "DB_ENGINE": "postgresql",
            "DB_HOST": "localhost",
            "DB_PORT": "5432",
            "DJANGO_SECRET_KEY": "unit-test-only-not-a-secret",
            "DJANGO_DEBUG": "false",
            "PYTEST_ADDOPTS": "--rootdir=. -p no:cacheprovider",
        },
        "case_nodes": nodes,
        "case_checks": {},
    }
    scope.save(SPEC, spec)
    targets = sum(1 for case in cases if not scope.excluded(case))
    print(f"[PASS] plan cases={len(cases)} targets={targets} excluded={len(cases) - targets}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
