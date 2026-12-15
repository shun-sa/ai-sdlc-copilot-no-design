# trace: FR-060, NFR-OM-04, NFR-OM-13, NFR-SC-15, NFR-SC-22
"""manage.py load_initial_data <definition file> [--reset]

FR-060, run by the operator on the server only.

* Exit code 0 on success, 1 on any failure (受領補足条件 2.4).
* Every execution - success or failure - writes one audit log entry
  (initial_data_load, user empty).
* --reset deletes all data except the audit log before loading; with any
  violation nothing is deleted.
"""
from __future__ import annotations

import logging
import sys

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, IntegrityError, connections

from accounts.models import AuditEvent, AuditResult
from accounts.services import record_audit
from core import clock
from core.logging import JOB_LOGGER, log_event, log_system_error
from operations.loader import (
    COUNT_KEYS,
    COUNT_LABELS,
    InitialDataLoader,
    LoadError,
    counts_detail,
    empty_counts,
    read_definition,
)

RESET_OPTION = "--reset"
ARGUMENT_MESSAGE = ("実行時の指定が誤っています。指定できるのは、定義ファイル（1件）と、"
                    "既存データ（監査ログを除く）を削除してから投入する指定（--reset）だけです。")
NOTHING_LOADED = "何も投入しませんでした（既存データも変更していません）。"
SYSTEM_FAILURE = (
    "システム障害のため何も投入しませんでした"
    "（内部の詳細はアプリケーションログを確認してください）。"
)


# trace: FR-060, NFR-SC-15, NFR-SC-22
class Command(BaseCommand):
    help = (
        "定義ファイルから初期データを一括投入します"
        "（--reset: 監査ログ以外の全データを削除してから投入）。"
    )

    def add_arguments(self, parser):
        parser.add_argument("definition_file", nargs="?", help="定義ファイル（UTF-8 の JSON）")
        parser.add_argument(RESET_OPTION, action="store_true",
                            help="既存データ（監査ログを除く）を削除してから投入する（検証環境の初期化専用）")

    @staticmethod
    def _only_allowed_options(arguments) -> bool:
        """E-060-01: the only execution option is --reset (Django's
        standard options are not accepted either).
        """
        return all(
            not argument.startswith("-") or argument == RESET_OPTION for argument in arguments
        )

    def run_from_argv(self, argv):
        self._called_from_command_line = (
            False  # argument errors raise CommandError instead of exiting with 2
        )
        self._started_at = clock.now()
        try:
            try:
                if not self._only_allowed_options(argv[2:]):
                    raise CommandError(ARGUMENT_MESSAGE)
                parser = self.create_parser(argv[0], argv[1])
                options = parser.parse_args(argv[2:])
            except CommandError:
                self._fail_arguments()
                sys.exit(1)
            cmd_options = vars(options)
            args = cmd_options.pop("args", ())
            try:
                self.execute(*args, **cmd_options)
            except CommandError:
                sys.exit(1)
        finally:
            connections.close_all()

    def _record_failure(self) -> None:
        try:
            record_audit(
                AuditEvent.INITIAL_DATA_LOAD,
                None,
                AuditResult.FAILURE,
                counts_detail(empty_counts()),
                occurred_at=getattr(self, "_started_at", None),
            )
        except DatabaseError as exc:
            log_system_error(exc, "audit_log_failure")

    def _fail_arguments(self) -> None:
        self.stderr.write(f"初期データ一括投入に失敗しました。{ARGUMENT_MESSAGE}")
        self.stderr.write(NOTHING_LOADED)
        log_event(
            JOB_LOGGER, "initial_data_load", logging.WARNING, result="failure", reason="arguments"
        )
        self._record_failure()

    def handle(self, *args, **options):
        # FR-060 6.26.3: the load time (start of processing) is used for
        # the registration / update times and for the occurrence time of
        # the audit entry (手順11), on success and on failure alike.
        started_at = getattr(self, "_started_at", None) or clock.now()
        self._started_at = started_at
        path = options.get("definition_file")
        reset = bool(options.get("reset"))
        if not path:
            self._fail_arguments()
            raise CommandError(ARGUMENT_MESSAGE)
        try:
            document = read_definition(path)
            loader = InitialDataLoader(document, reset=reset, loaded_at=started_at)

            def on_success(counts):
                record_audit(
                    AuditEvent.INITIAL_DATA_LOAD,
                    None,
                    AuditResult.SUCCESS,
                    counts_detail(counts),
                    occurred_at=started_at,
                )

            try:
                counts = loader.load(on_success)
            except IntegrityError:
                # A concurrent registration won the race for a business
                # key: report it as E-060-05.
                InitialDataLoader(
                    read_definition(path), reset=reset, loaded_at=started_at
                ).validate()
                raise LoadError(
                    "violations",
                    "定義ファイルに一意性・参照整合性の違反があります（登録済みのデータと業務キーが重複しています）。",
                ) from None
        except LoadError as error:
            self._report_failure(error)
            raise CommandError(error.message) from None
        except Exception as exc:  # noqa: BLE001 - E-060-06: any storage / unexpected failure
            log_system_error(exc, "initial_data_load_failure")
            self.stderr.write(f"初期データ一括投入に失敗しました。{SYSTEM_FAILURE}")
            self._record_failure()
            raise CommandError(SYSTEM_FAILURE) from None

        self.stdout.write("初期データ一括投入が完了しました。投入件数：")
        for key in COUNT_KEYS:
            self.stdout.write(f"  {COUNT_LABELS[key]}：{counts[key]}件")
        log_event(JOB_LOGGER, "initial_data_load", result="success", counts=counts, reset=reset)

    def _report_failure(self, error: LoadError) -> None:
        self.stderr.write(f"初期データ一括投入に失敗しました。{error.message}")
        for violation in error.violations:
            self.stderr.write(f"  {violation.describe()}")
        if error.violations:
            self.stderr.write(f"  違反件数：{len(error.violations)}件")
        self.stderr.write(NOTHING_LOADED)
        log_event(
            JOB_LOGGER,
            "initial_data_load",
            logging.WARNING,
            result="failure",
            reason=error.kind,
            violations=[
                {"data": v.dataset, "row": v.row, "item": v.item, "reason": v.reason}
                for v in error.violations
            ],
        )
        self._record_failure()
