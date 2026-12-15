# trace: NFR-OM-06
"""Runs the integration test suite against disposable infrastructure
only.

* A throw-away PostgreSQL 16.16 container (digest pinned, published on
  127.0.0.1 only) hosts the pytest-django test database (created and
  dropped by pytest-django).
* ENV-01 (docker compose: app = gunicorn, db = PostgreSQL 16.16) is
  started / stopped by the ENV-01 test module with a dedicated project
  name and a throw-away environment file written outside the repository;
  no production credential, production data or shared database is used.
* Every resource is removed afterwards (container removed,
  `docker compose down -v`, temp files deleted).

Usage (repository root):
    .venv/Scripts/python.exe app/tests/integration/run_integration.py
        [--junit reports/integration-test/junit.xml]
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PG_IMAGE = (
    "postgres:16.16-trixie@sha256:ce81150802644ddfac1db4da9e63be6f2a3818aa6ee98a7a28838aeea65dc37a"
)
PG_PORT = "55433"
PROJECT = "mc-it"
# ENV-01 instances of the NFR modules (operation, update / rollback,
# performance, dynamic diagnosis, scope checks, isolated network) and
# the diagnosis tool container.
EXTRA_PROJECTS = (
    "mc-it-nfr",
    "mc-it-ops",
    "mc-it-perf",
    "mc-it-dast",
    "mc-it-scope",
    "mc-it-offline",
)
EXTRA_CONTAINERS = ("mc-it-zap",)


def _run(args: list[str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(
        args, capture_output=True, text=True, encoding="utf-8", errors="replace", **kwargs
    )


def _wait_pg(name: str, timeout: float = 90) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if (
            _run(["docker", "exec", name, "pg_isready", "-U", "mcit", "-d", "mc_it"]).returncode
            == 0
        ):
            # pg_isready can answer before the init scripts restart the
            # server; require two consecutive answers.
            time.sleep(1.5)
            if (
                _run(
                    ["docker", "exec", name, "pg_isready", "-U", "mcit", "-d", "mc_it"]
                ).returncode
                == 0
            ):
                return
        time.sleep(1)
    raise SystemExit("disposable PostgreSQL did not become ready")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--junit", default="reports/integration-test/junit.xml")
    parser.add_argument("--meta", default="reports/integration-test/last-execution.json")
    parser.add_argument(
        "--artifacts",
        default="reports/integration-test/artifacts/current",
        help="directory for measurement artefacts written by the tests (performance, DAST, a11y)",
    )
    parser.add_argument(
        "--online-checks",
        action="store_true",
        help="also run the cases that need the internet (IT-143: OSV lookup of the "
        "dependency names and versions, NFR-SC-11); without it they are skipped so "
        "that the suite runs offline (NFR-OM-06)",
    )
    parser.add_argument("pytest_args", nargs="*")
    args = parser.parse_args()
    artifacts = (REPO / args.artifacts).resolve()
    artifacts.mkdir(parents=True, exist_ok=True)

    workdir = Path(tempfile.mkdtemp(prefix="mc-it-"))
    pg_name = f"mc-it-pytest-pg-{secrets.token_hex(4)}"
    pg_password = secrets.token_urlsafe(24)
    env01_password = secrets.token_urlsafe(24)
    env_file = workdir / "env01.env"
    env_file.write_text(
        "MC_ENVIRONMENT=development\nMC_DB_NAME=minicommerce\nMC_DB_USER=mcit\n"
        f"MC_DB_PASSWORD={env01_password}\n",
        encoding="utf-8",
        newline="\n",
    )
    override = workdir / "compose.it.yaml"
    override.write_text(
        "services:\n  app:\n    environment:\n"
        f'      DJANGO_SECRET_KEY: "{secrets.token_urlsafe(50)}"\n'
        '      DJANGO_DEBUG: "false"\n      MC_TEST_HOOKS_ENABLED: "true"\n'
        '      MC_LOG_LEVEL: "INFO"\n',
        encoding="utf-8",
        newline="\n",
    )
    compose = [
        "docker",
        "compose",
        "-p",
        PROJECT,
        "--project-directory",
        str(REPO),
        "--env-file",
        str(env_file),
        "-f",
        str(REPO / "compose.yaml"),
        "-f",
        str(override),
    ]
    started = datetime.now(UTC).isoformat()
    code = 1
    try:
        result = _run(
            [
                "docker",
                "run",
                "-d",
                "--rm",
                "--name",
                pg_name,
                "-e",
                "POSTGRES_USER=mcit",
                "-e",
                f"POSTGRES_PASSWORD={pg_password}",
                "-e",
                "POSTGRES_DB=mc_it",
                "-e",
                "TZ=Asia/Tokyo",
                "-e",
                "POSTGRES_INITDB_ARGS=--encoding=UTF8",
                "-p",
                f"127.0.0.1:{PG_PORT}:5432",
                PG_IMAGE,
            ]
        )
        if result.returncode != 0:
            print(result.stderr)
            return 1
        _wait_pg(pg_name)
        env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith(("MC_", "DJANGO_")) or key.startswith("MC_IT_")
        }
        env.update(
            {
                "MC_ENVIRONMENT": "test",
                "MC_DB_ENGINE": "postgresql",
                "MC_DB_HOST": "127.0.0.1",
                "MC_DB_PORT": PG_PORT,
                "MC_DB_NAME": "mc_it",
                "MC_DB_USER": "mcit",
                "MC_DB_PASSWORD": pg_password,
                "MC_DB_TEST_NAME": "test_mc_it",
                "MC_TEST_HOOKS_ENABLED": "true",
                "DJANGO_DEBUG": "false",
                "MC_IT_REQUIRE_ALL": "1",
                "MC_IT_COMPOSE_ARGS": json.dumps(compose),
                "MC_IT_ENV01_URL": "http://127.0.0.1:8000",
                "DJANGO_ALLOW_ASYNC_UNSAFE": "true",
                "PYTHONIOENCODING": "utf-8",
                "MC_IT_ARTIFACT_DIR": str(artifacts),
                "MC_IT_ONLINE_CHECKS": "1" if args.online_checks else "0",
                "MC_IT_WORKDIR": str(workdir),
                "MC_IT_VDC_DIR": os.environ.get("MC_IT_VDC_DIR")
                or str(
                    Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "mc-it" / "vdc"
                ),
            }
        )
        command = [
            sys.executable,
            "-m",
            "pytest",
            "app/tests/integration",
            "-c",
            "app/pyproject.toml",
            "--rootdir=.",
            "--ds=config.settings",
            "-p",
            "no:cacheprovider",
            f"--junitxml={args.junit}",
            "-rA",
            *args.pytest_args,
        ]
        print("$", " ".join(command[:12]), "...", flush=True)
        code = subprocess.call(command, cwd=REPO, env=env)
    finally:
        # -v: the anonymous volume of the throw-away PostgreSQL (VOLUME
        # /var/lib/postgresql/data) is removed as well.
        removed_pg = _run(["docker", "rm", "-f", "-v", pg_name]).returncode == 0
        cleanup = {}
        for project in (PROJECT, *EXTRA_PROJECTS):
            argv = list(compose)
            argv[argv.index("-p") + 1] = project
            cleanup[project] = _run([*argv, "down", "-v", "--remove-orphans"]).returncode
        for container in EXTRA_CONTAINERS:
            _run(["docker", "rm", "-f", "-v", container])
        leftovers = _run(
            ["docker", "ps", "-a", "--filter", f"name={PROJECT}", "--format", "{{.Names}}"]
        ).stdout.split()
        shutil.rmtree(workdir, ignore_errors=True)
        meta = {
            "started_at": started,
            "finished_at": datetime.now(UTC).isoformat(),
            "exit_code": code,
            "command": "python app/tests/integration/run_integration.py "
            + ("--online-checks " if args.online_checks else "")
            + " ".join(args.pytest_args),
            "online_checks": args.online_checks,
            "pytest_database": {
                "image": PG_IMAGE,
                "bind": f"127.0.0.1:{PG_PORT}",
                "removed": removed_pg,
                "removed_with": "docker rm -f -v (container and its anonymous volume)",
            },
            "env01": {
                "compose_project": PROJECT,
                "removed_with": "docker compose down -v",
                "projects_removed": cleanup,
                "containers_left": leftovers,
            },
            "artifacts": str(
                artifacts.relative_to(REPO) if artifacts.is_relative_to(REPO) else artifacts
            ).replace("\\", "/"),
            "python": sys.version.split()[0],
        }
        target = REPO / args.meta
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
