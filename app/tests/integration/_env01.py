# trace: NFR-OM-05, NFR-OM-19
"""ENV-01 (docker compose) instances used by the NFR integration
modules.

Each module starts its own compose project (mc-it-nfr / mc-it-perf /
mc-it-dast) from compose.yaml with the throw-away environment file
written by run_integration.py (outside the repository) and an optional
override, and removes it with `docker compose down -v` (containers,
network, named and anonymous volumes).
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

from tests.integration._helpers import Http

REPO = Path(__file__).resolve().parents[3]
URL = os.environ.get("MC_IT_ENV01_URL", "http://127.0.0.1:8000")


# trace: NFR-OM-05
def run(args, timeout=600, stdin=None, binary=False) -> subprocess.CompletedProcess:
    if binary:
        return subprocess.run(args, capture_output=True, timeout=timeout, input=stdin)
    return subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        input=stdin,
    )


# trace: NFR-OM-05
def artifact_dir(name: str) -> Path:
    base = Path(
        os.environ.get("MC_IT_ARTIFACT_DIR") or Path(tempfile.gettempdir()) / "mc-it-artifacts"
    )
    target = base / name
    target.mkdir(parents=True, exist_ok=True)
    return target


# trace: NFR-OM-05
def write_artifact(name: str, file_name: str, value) -> Path:
    path = artifact_dir(name) / file_name
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8"
    )
    return path


# trace: NFR-OM-05
class Env01:
    """docker compose project = ENV-01 (app = gunicorn, db = PostgreSQL
    16.16)."""

    def __init__(
        self, base_args: list[str], project: str, override: str | None = None, url: str = URL
    ):
        argv = list(base_args)
        argv[argv.index("-p") + 1] = project
        if override:
            workdir = Path(os.environ.get("MC_IT_WORKDIR") or tempfile.mkdtemp(prefix="mc-it-"))
            path = workdir / f"{project}.override.yaml"
            path.write_text(override, encoding="utf-8", newline="\n")
            argv += ["-f", str(path)]
        self.project = project
        self.compose = argv
        self.url = url
        self.started_at: float | None = None
        self.ready_after: float | None = None

    def __call__(
        self, *args, timeout=600, stdin=None, binary=False
    ) -> subprocess.CompletedProcess:
        return run([*self.compose, *args], timeout=timeout, stdin=stdin, binary=binary)

    def down(self) -> subprocess.CompletedProcess:
        return self("down", "-v", "--remove-orphans", timeout=300)

    def build_and_up(self) -> None:
        self.down()
        build = self("build", timeout=1800)
        assert build.returncode == 0, build.stderr[-3000:]
        self.started_at = time.monotonic()
        up = self("up", "-d", timeout=900)
        assert up.returncode == 0, up.stderr[-3000:]
        self.ready_after = self.wait_ready()

    def wait_ready(self, timeout=300) -> float:
        started = time.monotonic()
        while time.monotonic() - started < timeout:
            try:
                if Http(self.url, timeout=5).get("/").status == 200:
                    return time.monotonic() - started
            except OSError:
                pass
            time.sleep(2)
        raise AssertionError(f"ENV-01 ({self.project}) did not answer within {timeout} s")

    def exec_app(self, *command, timeout=600, stdin=None) -> subprocess.CompletedProcess:
        return self("exec", "-T", "app", *command, timeout=timeout, stdin=stdin)

    def psql(self, sql: str, timeout=600) -> list[list[str]]:
        """Runs SQL in the db container (same credentials as the app)
        and returns rows of strings."""
        result = self(
            "exec",
            "-T",
            "db",
            "sh",
            "-c",
            'psql -X -q -A -t -F "|" -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
            timeout=timeout,
            stdin=sql,
        )
        assert result.returncode == 0, result.stderr[-2000:]
        return [line.split("|") for line in result.stdout.splitlines() if line.strip()]

    def scalar(self, sql: str) -> str:
        rows = self.psql(sql)
        return rows[0][0] if rows else ""

    def copy_to_app(self, local: Path, remote: str) -> None:
        result = self("cp", str(local), f"app:{remote}")
        assert result.returncode == 0, result.stderr

    def load_definition(
        self, document: dict, reset: bool, remote="/tmp/definition.json", timeout=7200
    ):
        """Runs FR-060 in the app container and returns
        (CompletedProcess, seconds)."""
        with tempfile.NamedTemporaryFile(
            "w", suffix=".json", delete=False, encoding="utf-8"
        ) as handle:
            json.dump(document, handle, ensure_ascii=False)
        try:
            self.copy_to_app(Path(handle.name), remote)
        finally:
            os.unlink(handle.name)
        command = ["python", "manage.py", "load_initial_data", remote] + (
            ["--reset"] if reset else []
        )
        started = time.monotonic()
        result = self.exec_app(*command, timeout=timeout)
        return result, time.monotonic() - started

    def logs(self, service="app") -> list[str]:
        result = self("logs", "--no-color", "--no-log-prefix", service, timeout=300)
        assert result.returncode == 0, result.stderr
        return (result.stdout + result.stderr).splitlines()

    def container_id(self, service: str) -> str:
        result = self("ps", "-q", service)
        return result.stdout.strip()


# trace: NFR-OM-05
def base_compose_args() -> list[str]:
    value = os.environ.get("MC_IT_COMPOSE_ARGS")
    if not value:
        raise RuntimeError("MC_IT_COMPOSE_ARGS is not set (run through run_integration.py)")
    return json.loads(value)
