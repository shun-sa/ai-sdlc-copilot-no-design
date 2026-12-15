# trace: FR-060, NFR-OM-04, NFR-OM-13, NFR-SC-06, NFR-SC-15
"""``python manage.py load_initial_data <definition-file> [--reset]`` (FR-060, run by the operator on the server).

The only accepted options are the definition file (exactly one) and ``--reset`` (delete all data except audit logs
before loading; for ENV-01 initialisation only). Exit code: 0 on success, 1 on failure. Outputs never include item
values such as passwords, e-mail addresses or names (NFR-SC-06). There is no screen / Web API entry (NFR-SC-15).
"""

import os
import sys

from django.core.management.base import BaseCommand, CommandError, CommandParser, DjangoHelpFormatter
from django.db import transaction

from core import clock, codes, jsonlog
from seeding.loader import LoadFailure, counts_text, load, read_definition, record_audit

ZERO_COUNTS: dict = {}
# FR-060 E-060-01: Django's common options are not execution conditions of this command; BaseCommand still reads
# them, so they are fixed to Django's defaults instead of being accepted on the command line.
_FIXED_BASE_OPTIONS = {
    "verbosity": 1,
    "settings": None,
    "pythonpath": None,
    "traceback": False,
    "no_color": False,
    "force_color": False,
    "skip_checks": False,
}


# trace: FR-060
class _ArgumentProblem(Exception):
    pass


# trace: FR-060, NFR-OM-04, NFR-OM-13
class Command(BaseCommand):
    help = (
        "定義ファイル（UTF-8 JSON）から初期データを一括投入する。"
        "--reset 指定時は監査ログ以外の全データを削除してから投入する。"
    )

    # trace: FR-060
    def create_parser(self, prog_name, subcommand, **kwargs):
        """E-060-01: the only execution conditions are the definition file and ``--reset``.

        * ``allow_abbrev=False``: an unknown option is never taken as an abbreviation of a defined one (e.g.
          ``--force`` must not become Django's ``--force-color``, ``--res`` must not become ``--reset``).
        * Django's common command options (``--verbosity``, ``--settings``, ``--pythonpath``, ``--traceback``,
          ``--no-color``, ``--force-color``, ``--skip-checks``, ``--version``) are not offered either; their values
          are fixed to the Django defaults so that ``BaseCommand.execute`` / ``call_command`` keep working.
        """
        kwargs.setdefault("formatter_class", DjangoHelpFormatter)
        parser = CommandParser(
            prog=f"{os.path.basename(prog_name)} {subcommand}",
            description=self.help or None,
            missing_args_message=getattr(self, "missing_args_message", None),
            called_from_command_line=getattr(self, "_called_from_command_line", None),
            allow_abbrev=False,
            **kwargs,
        )
        parser.set_defaults(**_FIXED_BASE_OPTIONS)
        self.add_arguments(parser)

        def error(message):
            raise _ArgumentProblem(message)

        parser.error = error
        return parser

    def add_arguments(self, parser):
        parser.add_argument("definition_file", nargs="?", help="定義ファイルのパス（1件）")
        parser.add_argument(
            "--reset", action="store_true", help="既存データ（監査ログを除く）を削除してから投入する（検証環境専用）"
        )

    def run_from_argv(self, argv):
        try:
            super().run_from_argv(argv)
        except _ArgumentProblem:
            try:
                self._fail(LoadFailure("E-060-01", "実行時の指定が誤っています。"), clock.now_seconds())
            except CommandError as error:
                self.stderr.write(f"CommandError: {error}")
                sys.exit(error.returncode)

    def handle(self, *args, **options):
        started_at = clock.now_seconds()
        path = options.get("definition_file")
        if not path:
            self._fail(LoadFailure("E-060-01", "実行時の指定が誤っています。"), started_at)
        try:
            document = read_definition(path)
            counts = load(document, bool(options.get("reset")), started_at)
        except LoadFailure as failure:
            self._fail(failure, started_at)
        except Exception as exc:  # noqa: BLE001 - E-060-06 system failure
            jsonlog.error_log("system_error", exc, job="initial_data_load")
            self._fail(LoadFailure("E-060-06", "システム障害のため、何も投入しませんでした。"), started_at)
        self.stdout.write("初期データ一括投入が成功しました。")
        self.stdout.write(f"投入件数: {counts_text(counts)}")

    def _fail(self, failure: LoadFailure, started_at):
        try:
            with transaction.atomic():
                record_audit(codes.AUDIT_FAILURE, ZERO_COUNTS, started_at)
        except Exception as exc:  # noqa: BLE001 - audit log cannot be written (E-060-06 note)
            jsonlog.error_log("system_error", exc, job="initial_data_load")
        jsonlog.job_log(
            "initial_data_load",
            "failure",
            error_id=failure.error_id,
            violations=[
                {"data": v.data, "row": v.row, "item": v.item, "reason": v.reason} for v in failure.violations
            ],
        )
        self.stderr.write(f"初期データ一括投入に失敗しました（{failure.error_id}）。何も投入しませんでした。")
        self.stderr.write(f"理由: {failure.reason}")
        if failure.error_id == "E-060-01":
            self.stderr.write(
                "指定できる内容: 定義ファイル（1件）と --reset"
                "（既存データ（監査ログを除く）を削除してから投入する指定）"
            )
        for violation in failure.violations:
            self.stderr.write(f"違反: {violation.text()}")
        raise CommandError("初期データ一括投入は失敗しました。", returncode=1)
