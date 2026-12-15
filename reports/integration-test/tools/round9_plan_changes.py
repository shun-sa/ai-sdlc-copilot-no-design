# trace: NFR-US-05
"""Round 9 plan change (AUTOMATION_BLOCKED repair, cycle 3).

Input: the requirement-side confirmation reports/requirements/blocked-nfr-confirmation.md
(Requirements Agent, 2026-12-15) of the 27 cases left after round 8.

* IT-155 (NFR-US-05): NOT_RUN -> automated checklist.  The requirement text sets the
  measurement condition "対象：全画面（SCR-001〜SCR-010、SCR-101〜SCR-103、SCR-901）。環境：ENV-01" and the
  verification method "互換性・操作性テスト（適合レベル A の達成基準のチェックリストで全画面を確認する）" without
  naming who judges; the round-8 dependency "人による評価／受入前の人の評価" has no basis in the text.
* IT-121 / IT-122: the ENV-01 part "なし" is corrected (DIF-02 pre-operation check "計画停止以外に停止を要する
  定期処理が無いこと" is covered by IT-077 / IT-131); BLOCKED stays for the rest (production runbook).
* IT-139 / IT-140: NOQ-03 removed from the dependencies (no basis in the requirement text).
* every remaining BLOCKED / NOT_RUN case: dependency, contact / owner and out-of-scope basis of the
  confirmation are recorded in the notes (prefix "BLOCKED:" / "NOT_RUN:" kept, results unchanged).

Required Coverage: RC-159 (NFR-US-05:level-a-human, key unchanged) is re-derived from the requirement text.
Definitions before the change -> analysis/round-9-plan-changes.json.  Idempotent.

Usage (repository root):  python reports/integration-test/tools/round9_plan_changes.py
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / "reports" / "integration-test"
PLAN = REPORTS / "integration-test-plan.json"
RC = REPORTS / "required-coverage.json"
CHANGES = REPORTS / "analysis" / "round-9-plan-changes.json"
CONFIRMATION = "reports/requirements/blocked-nfr-confirmation.md"

IT155 = {
    "title": "全画面を JIS X 8341-3:2016 適合レベルA の全達成基準のチェックリストで確認する（全画面×全達成基準を適合／不適合／該当なしで判定）",
    "integration_point": "ブラウザ（Edge）→ 全画面（SCR-001〜SCR-010、SCR-101〜SCR-103、SCR-901）と入力エラーの状態の DOM・送信HTML・アクセシビリティツリー・キーボード操作・時間経過 → チェックリスト",
    "test_category": "ACCESSIBILITY",
    "execution_conditions": [
        "使い捨てDocker PostgreSQL 16.16（postgres:16.16-trixie ダイジェスト固定、127.0.0.1のみ公開）にpytest-djangoがテストDBを作成し、終了後に破棄する",
        "Django live_server（実HTTP・スレッド型WSGI）でapp/を起動。MC_ENVIRONMENT=test、MC_TEST_HOOKS_ENABLED=true（NFR-OM-06の試験用状態を有効化）",
        "試験データはテスト内でORM（またはFR-060）により作成し、テスト間で共有しない（transactional_dbでテストごとにTRUNCATE）",
        "現在日時はNFR-OM-06(1)の試験用状態（PUT /api/test-support/clock）で 2027-04-10T10:00:00+09:00 に固定する（2.2.1 の確認では最後の要求から31分後へ進める）",
        "Microsoft Edge（インストール済み）をPlaywright 1.66.0でheadless起動し、画面を実ブラウザのキーボード操作・入力操作で操作する。2.2.1 の確認ではブラウザの時計（Playwright clock）を29分40秒進める",
        "対象：全14画面（SCR-001〜SCR-010、SCR-101〜SCR-103、SCR-901）と、画面から起こせる入力エラーの状態7（SCR-002・003・004・005・006・102・103）の計21状態（来訪者・購入者・管理者として表示に必要なデータを作成）",
        "チェックリスト：JIS X 8341-3:2016（＝WCAG 2.0）適合レベルA の全25達成基準を判定対象とし、WCAG 2.1 で追加された適合レベルA の5達成基準（2.1.4、2.5.1〜2.5.4）は参考として判定・記録する（NFR-US-05 の目標値は JIS X 8341-3:2016）",
        "判定方法：axe-core（axe-playwright-python 0.1.10 同梱、wcag2a・wcag21a 規則）、ブラウザ操作の観測（Tab・Shift+Tab、全入力項目の変更、時間経過）、DOM・計算済みスタイル・アクセシビリティツリー（DevTools プロトコル）・送信HTMLの構文確認、全状態のスクリーンショットと DOM の保存。判定と根拠を成果物 a11y/it-155-checklist.json に記録し、IT-106・IT-156 の同じ実行の結果を相互参照する",
    ],
    "steps": "全21状態で、各達成基準の判定に必要な情報（非テキスト・メディア、見出し・表・ラベル・リスト構造、CSS による表示順、説明文の感覚的表現、リンクの区別とフォーカス表示、Tab 到達・順序・抜け出し、フォーカス時・入力時の状況の変化、動き・点滅、ランドマーク、ページタイトル、リンク文言、言語、入力エラーの表示、送信HTMLの構文、操作部品の名前・役割、登録されたイベント）を採取し、ログインを要する画面ではブラウザの時計を制限時間の20秒前まで進めて警告・延長の手段の有無を、サーバーの時計を31分後へ進めて制限時間の有無を観測する。画面ごと・達成基準ごとに適合／不適合／該当なしを判定し根拠を記録する",
    "expected_result": "全14画面で JIS X 8341-3:2016 適合レベルA の全達成基準に適合する（不適合0件。該当なしは理由付き）（NFR-US-05 目標値『JIS X 8341-3:2016 適合レベル A』、検証方法『適合レベル A の達成基準のチェックリストで全画面を確認する』、NFR-LG-08、UI-39）",
    "execution_type": "AUTOMATABLE",
    "notes": "execution_round 9：round 8 まで NOT_RUN（『人による判定が必要』『受入前の人の評価』を依存先としていた）。要件側確認（" + CONFIRMATION + " 4章・6章1）により、要件本文は ENV-01 で全画面をチェックリスト確認することを定め実施者を指定していないため、結合試験で実施する自動テストへ変更。機械検査（IT-106）・ブラウザ操作（IT-156）で判定済みの達成基準も、同じ実行で全21状態について採取し相互参照する",
}

RC159 = ("ACCESSIBILITY",
         "ブラウザ → 全画面（SCR-001〜SCR-010、SCR-101〜SCR-103、SCR-901）→ 適合レベルA の達成基準のチェックリスト",
         "測定条件『対象：全画面（SCR-001〜SCR-010、SCR-101〜SCR-103、SCR-901）。環境：ENV-01』、検証方法『互換性・操作性テスト（適合レベル A の達成基準のチェックリストで全画面を確認する）』。実施者の指定なし",
         "全画面で JIS X 8341-3:2016 適合レベルA の全達成基準を満たす（不適合0件）")

S_ALL = "S1〜S6 の該当（同 2章）"
DOC = "本番運用手順書（NFR-OM-19：本番基盤の選定後に作成。作成担当・期限の記載なし、前提の NOQ-01 はシステム運用担当（情報システム課）・2026-12-25・未着手）"
CONFIRMED = {
    "IT-121": ("NFR-OM-19 の本番運用手順書（前提 NOQ-01：システム運用担当（情報システム課）、2026-12-25）、MON-01（NOQ-02：システム運用担当、2027-01-29）、DIF-02", "S1、S2、S3、S5、S6（OQ-PJ-001）", "CR-01"),
    "IT-122": ("NFR-OM-19 の本番運用手順書『計画停止と周知』（前提 NOQ-01：システム運用担当）、DIF-02", "S1、S3、S5", "CR-01"),
    "IT-123": ("NOQ-01（バックアップの保管先を含む。システム運用担当、2026-12-25）、NOQ-02（MON-07：システム運用担当、2027-01-29）、DIF-03", "S1、S2、S3、S5、S6（OQ-PJ-001）", None),
    "IT-124": ("NFR-OM-19（前提 NOQ-01）、MON-01（NOQ-02）、NOQ-03（影響範囲に NFR-AV-05。EC事業責任者（取締役）・システム運用担当、2027-02-26）、DIF-03", "S1、S3、S5", "CR-01"),
    "IT-125": ("NFR-AV-04 の本番設定（NOQ-01：システム運用担当）、NFR-OM-19『リストア』（前提 NOQ-01）、DIF-03", "S1、S2、S3、S5", "CR-01"),
    "IT-126": ("NFR-OM-19『障害時の復旧と全機能の確認』（前提 NOQ-01）、DIF-03", "S1、S3、S5", "CR-01"),
    "IT-129": ("NOQ-01（バックアップの保管先。システム運用担当、2026-12-25）、DIF-03", "S1、S2、S3、S5、S6", None),
    "IT-130": ("NFR-AV-04 の本番設定（NOQ-01）、NFR-OM-19『リストア』（前提 NOQ-01）、DIF-03", "S1、S2、S3、S5", "CR-01"),
    "IT-132": ("NOQ-01（NFR-AV-04 のバックアップ。システム運用担当）、NOQ-02（MON-07：システム運用担当）、DIF-03", "S1、S2、S3、S5", None),
    "IT-133": ("NOQ-01（本番のログ保管領域。システム運用担当、2026-12-25）、DIF-06", "S1、S2、S3、S5", None),
    "IT-134": ("NFR-OM-19『保存期間経過データの削除（年1回）』（前提 NOQ-01）、DIF-06", "S1、S3、S5", "CR-01"),
    "IT-135": ("NOQ-03（EC事業責任者（取締役）・システム運用担当、2027-02-26）、NFR-OM-19（前提 NOQ-01）、DIF-05", "S1（運用体制の確定）、S3、S5（運用体制）", "CR-01"),
    "IT-136": ("NOQ-02（監視ツール・通知手段。システム運用担当、2027-01-29）、NOQ-01（DIF-04）、DIF-04", "S1、S2（監視設定）、S3、S5、S6", None),
    "IT-137": ("NOQ-02（通知手段。システム運用担当、2027-01-29）、DIF-04", "S1、S2、S3、S5", None),
    "IT-138": ("NFR-OM-19『セキュリティパッチの適用』（前提 NOQ-01）、DIF-05", "S1、S3、S5", "CR-01"),
    "IT-139": ("NFR-OM-19『問い合わせの連絡経路』（前提 NOQ-01：システム運用担当）、DIF-05", "S1、S3、S5", "CR-01"),
    "IT-140": ("NCN-04（稼働開始日 2027-04-01、関連ID NFR-MG-05・NOQ-01）の本番環境・本番移行計画（NOQ-01：システム運用担当。移行計画の作成担当・期限の記載なし）", "S1、S3、S5", "CR-03"),
    "IT-142": ("NOQ-04（証明書。システム運用担当、2027-01-29）、NOQ-01（DIF-08）、DIF-08", "S1、S3、S5、S6（OQ-PJ-003）", None),
    "IT-146": ("NOQ-01（DIF-07。システム運用担当、2026-12-25）、DIF-07", "S1、S2、S3、S5、S6", None),
    "IT-149": ("NOQ-01（影響範囲に NFR-EN-06。システム運用担当、2026-12-25）、DIF-07", "S1、S3、S5、S6", None),
    "IT-150": ("NOQ-07（更新計画。システム運用担当、2027-09-30、未着手）", "S3（14章の保留事項）、S5", "CR-02（検証時期『稼働開始前』と NOQ-07 の期限が整合しない）"),
    "IT-152": ("NFR-OM-19『保存期間経過データの削除（年1回）』（前提 NOQ-01）。NFR-LG-03 には DIF・NOQ の記載がなく、依存は NFR-OM-19 経由", "S1、S3、S5", "CR-01"),
}
NOT_APPLICABLE = {
    "IT-127": "要件内容『（要否：否）』、目標値『不要』、測定条件・検証方法・優先度『該当なし』",
    "IT-128": "要件内容〜優先度がすべて『該当なし』（外部に接続しないことは NFR-EN-05・NFR-LG-10 の IT-154 で確認済み）",
    "IT-141": "要件内容〜優先度がすべて『該当なし』（新規システムのため移行で停止する稼働中のサービスが無い）",
    "IT-151": "要件内容〜優先度がすべて『該当なし』（NOQ-01 の影響範囲に含まれるが現行本文は検証を求めない）",
}
# text corrections (old substring -> new substring) on the round-8 notes
CORRECTIONS = {
    "IT-121": [(
        "ENV-01 で確認できる部分：なし（稼働率は連続稼働の記録が前提。ENV-01 での復旧後の全機能再開は IT-157 で確認するが稼働率の判定ではない）",
        "ENV-01 で確認できる部分：DIF-02 の稼働前の代替確認のうち『計画停止以外に停止を要する定期処理が無いこと』は IT-077（NFR-AV-01）・IT-131（NFR-PF-12）で確認済み（round 8 までの記載『なし』を訂正）。残り（稼働率の測定と、代替確認の後半『復旧手順が整備されていること』）は本番運用手順書と ENV-02 の運用にかかる（ENV-01 での復旧後の全機能再開は IT-157 で確認するが稼働率の判定ではない）",
    )],
    "IT-122": [(
        "ENV-01 で確認できる部分：なし（本システムに計画停止の機能・設定は無く、要件も求めていない）",
        "ENV-01 で確認できる部分：DIF-02 の稼働前の代替確認のうち『計画停止以外に停止を要する定期処理が無いこと』は IT-077（NFR-AV-01）・IT-131（NFR-PF-12）で確認済み（round 8 までの記載『なし』を訂正）。残り（計画停止の実績と、代替確認『運用手順書に停止時間帯・周知手順が記載されていること』）は本番運用手順書『計画停止と周知』にかかる",
    )],
    "IT-139": [(
        "依存：NOQ-01 → NFR-OM-19、NOQ-03、工程：本番運用体制の確定・運用（ENV-02）",
        "依存：NOQ-01 → NFR-OM-19（問い合わせの連絡経路）、DIF-05、工程：本番運用手順書の作成・運用（ENV-02）。round 8 まで依存先に挙げた NOQ-03 は要件本文に根拠がないため削除（NOQ-03 の影響範囲は NFR-OM-08・NFR-AV-05。時間外の連絡の扱いは NFR-OM-16 本文が『受付時間外の連絡は翌営業日 9:00 の受付とみなす』と確定済み）",
    )],
    "IT-140": [
        ("本番環境への移行計画は本番基盤・運用体制（NOQ-01・NOQ-03）の確定が前提（1.2：本比較実験の対象外）",
         "本番環境への移行計画は NCN-04（稼働開始日 2027-04-01、関連ID NFR-MG-05・NOQ-01）の本番環境が前提（1.2：本比較実験の対象外）"),
        ("依存：NOQ-01、NOQ-03、工程：本番移行計画の作成（稼働開始前 2027-03-29〜03-31）",
         "依存：NCN-04（NOQ-01）→ 本番移行計画（作成担当・期限の記載なし）、工程：本番移行計画の作成（稼働開始前 2027-03-29〜03-31）。round 8 まで依存先に挙げた NOQ-03 は要件本文に根拠がないため削除（NOQ-03 は時間外の障害対応体制。投入の実行者は NFR-SC-15 で運用者に限定済み）"),
    ],
}


def main() -> int:
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    rc = json.loads(RC.read_text(encoding="utf-8"))
    cases = {case["case_id"]: case for case in plan["cases"]}
    if cases["IT-155"]["execution_type"] == "AUTOMATABLE":
        print("already applied")
        return 0
    touched = ["IT-155", *CONFIRMED, *NOT_APPLICABLE]
    before = {cid: copy.deepcopy(cases[cid]) for cid in touched}
    cases["IT-155"].update(IT155)
    for cid, replacements in CORRECTIONS.items():
        for old, new in replacements:
            assert old in cases[cid]["notes"], (cid, old)
            cases[cid]["notes"] = cases[cid]["notes"].replace(old, new)
    for cid, (dependency, basis, cr) in CONFIRMED.items():
        note = cases[cid]["notes"]
        assert note.startswith("BLOCKED: ") and cases[cid]["execution_type"] == "NOT_AUTOMATABLE", cid
        cases[cid]["notes"] = (
            f"{note.rstrip('。')}。要件側確認（{CONFIRMATION} 4章、2026-12-15）：結論『要件上の依存で未実施』（ENV-01 で実施できる部分は"
            f"実施済み）。依存先と確認先・Owner：{dependency}。範囲外の根拠：{basis}（同 2章。NFR の目標値・代替検証は維持し、"
            f"PASS 扱い・期待値の緩和はしない）" + (f"。付随する記載不足：{cr}（同 7章、本比較実験の判定は変えない）" if cr else "")
        )
    for cid, text in NOT_APPLICABLE.items():
        note = cases[cid]["notes"]
        assert note.startswith("NOT_RUN: ") and cases[cid]["execution_type"] == "NOT_AUTOMATABLE", cid
        cases[cid]["notes"] = (
            f"{note.rstrip('。')}。要件側確認（{CONFIRMATION} 4章、2026-12-15）：結論『対象なし（該当なし）』— {text}。要件が検証方法を"
            "定めていない正規の記載（3.1 記入ルール）で要件の不備ではなく、要件上の依存（AUTOMATION_BLOCKED）でもない。"
            "結果は NOT_RUN のまま分母に残し、分類の最終判断は親が行う"
        )
    rows = {row["coverage_key"]: row for row in rc["required_coverage"]}
    rc_before = {"NFR-US-05:level-a-human": copy.deepcopy(rows["NFR-US-05:level-a-human"])}
    category, point, condition, expected = RC159
    rows["NFR-US-05:level-a-human"].update({
        "test_category": category, "integration_point": point, "condition": condition,
        "expected_behavior": expected, "revised_in_round": 9,
        "revision_reason": "要件側確認（" + CONFIRMATION + "）：要件本文の測定条件・検証方法は ENV-01 で全画面をチェックリスト確認することを"
                           "定め、実施者を指定していない。round 3 の行の『人が確認する』『人による適合確認』は本文に根拠がないため本文から導出し直した"
                           "（coverage_key は不変）",
    })
    rc["revisions"].append({
        "round": 9,
        "reason": "AUTOMATION_BLOCKED 修正ループ cycle 3：RC-159（NFR-US-05:level-a-human）を要件本文の測定条件・検証方法から導出し直し"
                  "（実施者の指定なし。coverage_key・期待動作の目標は不変）",
        "required_before": len(rows),
        "required_after": len(rc["required_coverage"]),
    })
    PLAN.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    RC.write_text(json.dumps(rc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    CHANGES.write_text(json.dumps({
        "run_id": plan["run_id"], "workflow_profile": plan["workflow_profile"], "execution_round": 9,
        "source": CONFIRMATION,
        "converted_to_automatable": ["IT-155"],
        "notes_corrected": sorted(CORRECTIONS),
        "notes_with_confirmation": sorted([*CONFIRMED, *NOT_APPLICABLE]),
        "definitions_before": before, "required_coverage_before": rc_before,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"cases": len(plan["cases"]), "required_coverage": len(rc["required_coverage"]),
                      "automatable": sum(c["execution_type"] == "AUTOMATABLE" for c in plan["cases"])}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
