# trace: FR-060, NFR-OM-04, NFR-OM-11, NFR-SC-06
"""``python manage.py load_initial_data <file> [--reset]`` (FR-060).

Only the operator can run it, on the server; neither the screens nor the Web
API expose it (CMN-37). Exit code 0 on success, non-zero on failure. Success
and failure both write exactly one audit log row (CMN-24); the result never
contains passwords, e-mail addresses or names (NFR-SC-06).
"""

import json
import logging
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from core.services import audit, seed_loader
from core.services.common import now

# LOG-05 ジョブ実行ログ: one event per execution with the per-data inserted
# counts and, on a validation failure, the violations as data name / row /
# field / reason. The violating value itself is never written (NFR-SC-06).
logger = logging.getLogger("minicommerce.job")


# trace: FR-060
class Command(BaseCommand):
    help = "定義ファイル（JSON, UTF-8）から初期データを一括投入する（FR-060）"

    def add_arguments(self, parser) -> None:
        parser.add_argument("definition_file", help="定義ファイルのパス（JSON, UTF-8）")
        parser.add_argument(
            "--reset",
            action="store_true",
            help="監査ログ以外の全データを削除してから投入する（検証環境専用）",
        )

    def handle(self, *args, **options) -> None:
        at = now()
        path = Path(options["definition_file"])
        reset = bool(options["reset"])

        if not path.exists() or not path.is_file():
            audit.record_initial_data_load(False, self._zero_counts(), at)
            self._log_job("error", violation_reason="定義ファイルが見つかりません")
            raise CommandError(f"定義ファイルが見つかりません（読み込めません）: {path}")

        try:
            # UTF-8 (NFR-EN-04). A byte order mark written by an editor is
            # accepted; any other encoding fails as E-060-03.
            raw = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as exc:
            audit.record_initial_data_load(False, self._zero_counts(), at)
            self._log_job("error", violation_reason="定義ファイルを読み込めません（文字コード）")
            raise CommandError("定義ファイルを読み込めません（文字コードは UTF-8 とします）。") from exc

        try:
            data = json.loads(raw)
        except ValueError as exc:
            # JSONDecodeError and the int conversion limit of a huge numeric
            # literal are both ValueError: the file cannot be interpreted
            # (E-060-03), which is an input error, not a system error.
            audit.record_initial_data_load(False, self._zero_counts(), at)
            self._log_job("error", violation_reason="定義ファイルを解釈できません（JSON の記載形式）")
            raise CommandError("定義ファイルを解釈できません（JSON の記載形式に誤りがあります）。") from exc

        if not isinstance(data, dict):
            audit.record_initial_data_load(False, self._zero_counts(), at)
            self._log_job("error", violation_reason="定義ファイルを解釈できません（最上位の形式）")
            raise CommandError("定義ファイルを解釈できません（最上位はオブジェクトで記載します）。")

        try:
            result = seed_loader.load(data, reset=reset, at=at)
        except Exception as exc:  # system error (E-060-06): nothing is stored
            audit.record_initial_data_load(False, self._zero_counts(), at)
            self._log_job("error", violation_reason="システム障害")
            raise CommandError("システム障害のため何も投入していません。") from exc

        if not result.succeeded:
            audit.record_initial_data_load(False, self._zero_counts(), at)
            self._log_job("error", violations=result.violations)
            self.stderr.write("初期データ一括投入は失敗しました。何も投入していません。")
            for violation in result.violations:
                self.stderr.write(f"  - {violation.as_text()}")
            raise CommandError(f"定義ファイルの違反 {len(result.violations)} 件")

        audit.record_initial_data_load(True, result.counts_text(), at)
        self._log_job("success", counts=result.counts)
        self.stdout.write("初期データ一括投入が成功しました。")
        self.stdout.write(f"  投入件数: {result.counts_text()}")

    def _log_job(
        self,
        result: str,
        counts: dict[str, int] | None = None,
        violations: list | None = None,
        violation_reason: str = "",
    ) -> None:
        """LOG-05 ジョブ実行ログ（実行ごとに1件）.

        The violations carry データ名・行番号・項目・理由 only; the value that
        failed validation is never written (NFR-SC-06).
        """
        entries = [
            {
                "data": seed_loader.DATA_LABELS.get(violation.data, violation.data),
                "row": violation.row,
                "field": violation.field,
                "reason": violation.reason,
            }
            for violation in (violations or [])
        ]
        if violation_reason:
            entries.append(
                {"data": "定義ファイル", "row": 0, "field": "定義ファイル", "reason": violation_reason}
            )
        extra = {
            "log": "LOG-05",
            "event": "initial_data_load",
            "result": result,
            "counts": {
                seed_loader.DATA_LABELS[key]: (counts or {}).get(key, 0)
                for key in seed_loader.DATA_LABELS
            },
            "violations": entries,
        }
        if result == "success":
            logger.info("initial data load", extra=extra)
        else:
            logger.error("initial data load", extra=extra)

    def _zero_counts(self) -> str:
        return ", ".join(f"{label}=0" for label in seed_loader.DATA_LABELS.values())
