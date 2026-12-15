# trace: NFR-PF-06, NFR-OM-06
"""Creates the performance verification data VDC-01〜VDC-03 on a
dedicated ENV-01 and stores its backup.

12.2 VDC-03: "作成後のデータをバックアップし、再試験時はリストアで再現す
る". The data are created through the system itself: VDC-01/02 with one
FR-060 run (--reset), VDC-03 with buyer / administrator Web API
operations. The backup (pg_dump custom format) and a manifest (counts,
SHA-256, source fingerprint) are written outside the repository
(MC_IT_VDC_DIR, default %LOCALAPPDATA%/mc-it/vdc). Values are fictitious
only (NFR-SC-25).

During creation only, gunicorn runs with more workers (compose override
of this throw-away project) so that the ~700,000 operations finish in
reasonable time; measurements always use the unmodified image command.

Usage (repository root): .venv/Scripts/python.exe
app/tests/integration/prepare_vdc.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import shutil
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tests.integration import _vdc  # noqa: E402
from tests.integration._env01 import Env01  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
PROJECT = "mc-it-vdc"
SOURCE_EXCLUDE = {"tests", "__pycache__", ".pytest_cache", ".ruff_cache", "staticfiles", "seed"}


# trace: NFR-PF-06
def source_fingerprint() -> str:
    """SHA-256 over the application source (everything under app/ except
    tests, caches and seed data)."""
    digest = hashlib.sha256()
    app = REPO / "app"
    for path in sorted(app.rglob("*")):
        rel = path.relative_to(app)
        if (
            not path.is_file()
            or set(rel.parts) & SOURCE_EXCLUDE
            or path.suffix in (".pyc", ".sqlite3")
        ):
            continue
        digest.update(rel.as_posix().encode() + b"\0" + path.read_bytes() + b"\0")
    digest.update((REPO / "app/tests/integration/_vdc.py").read_bytes())
    return digest.hexdigest()


# trace: NFR-PF-06
def vdc_dir() -> Path:
    base = os.environ.get("MC_IT_VDC_DIR") or str(
        Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "mc-it" / "vdc"
    )
    path = Path(base)
    path.mkdir(parents=True, exist_ok=True)
    return path


# trace: NFR-PF-06
def current_backup() -> dict | None:
    manifest = vdc_dir() / "vdc-manifest.json"
    if not manifest.exists():
        return None
    data = json.loads(manifest.read_text(encoding="utf-8"))
    dump = vdc_dir() / data["dump_file"]
    if data.get("source_sha256") != source_fingerprint() or not dump.exists():
        return None
    if hashlib.sha256(dump.read_bytes()).hexdigest() != data["dump_sha256"]:
        return None
    return {**data, "dump_path": str(dump)}


# trace: NFR-PF-06
def _standalone_compose(workdir: Path) -> list[str]:
    env_file = workdir / "env01.env"
    env_file.write_text(
        "MC_ENVIRONMENT=development\nMC_DB_NAME=minicommerce\nMC_DB_USER=mcit\n"
        f"MC_DB_PASSWORD={secrets.token_urlsafe(24)}\n",
        encoding="utf-8",
        newline="\n",
    )
    override = workdir / "compose.vdc-base.yaml"
    override.write_text(
        "services:\n  app:\n    environment:\n"
        f'      DJANGO_SECRET_KEY: "{secrets.token_urlsafe(50)}"\n'
        '      DJANGO_DEBUG: "false"\n      MC_TEST_HOOKS_ENABLED: "false"\n'
        '      MC_LOG_LEVEL: "WARNING"\n',
        encoding="utf-8",
        newline="\n",
    )
    return [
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


# trace: NFR-PF-06
def prepare(base_args: list[str] | None = None, threads: int = 64, workers: int = 16) -> dict:
    out = vdc_dir()
    progress = out / "vdc-progress.json"
    workdir = Path(tempfile.mkdtemp(prefix="mc-it-vdc-"))
    os.environ.setdefault("MC_IT_WORKDIR", str(workdir))
    base = base_args or _standalone_compose(workdir)
    # creation only: more workers, persistent DB connections
    # (MC_DB_CONN_MAX_AGE, avoids client port exhaustion at ~400
    # requests/s) and a separate loopback port so that the creation
    # never collides with the ENV-01 under test.
    override = (
        'services:\n  app:\n    environment:\n      MC_TEST_HOOKS_ENABLED: "false"\n'
        '      MC_LOG_LEVEL: "WARNING"\n      MC_DB_CONN_MAX_AGE: "60"\n'
        '    ports: !override\n      - "127.0.0.1:18000:8000"\n'
        '    command: ["sh", "-c", "python manage.py migrate --noinput && exec gunicorn '
        f"config.wsgi:application --bind 0.0.0.0:8000 --workers {workers} "
        '--timeout 300 --preload"]\n'
        "  db:\n    ports: !reset []\n"
    )
    url = "http://127.0.0.1:18000"
    env = Env01(base, PROJECT, override, url=url)
    started = datetime.now(UTC).isoformat()
    try:
        env.build_and_up()
        progress.write_text(
            json.dumps(
                {
                    "phase": "VDC-01/02 load (FR-060, ~10,007 password hashes)",
                    "started_at": datetime.now(UTC).isoformat(),
                }
            ),
            encoding="utf-8",
        )
        result, load_seconds = env.load_definition(
            _vdc.vdc01_02(), reset=True, remote="/tmp/vdc0102.json", timeout=14400
        )
        assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
        vdc03 = _vdc.build_vdc03(url, progress, threads=threads)
        counts = {row[0]: row[1] for row in env.psql(_vdc.COUNT_SQL)}
        problems = _vdc.check_counts(counts)
        unexpected = vdc03["stats"].get("unexpected", 0)
        assert not problems and unexpected <= 0.001 * max(1, vdc03["stats"].get("requests", 0)), (
            problems,
            unexpected,
            vdc03["failures"][:10],
        )
        dump = env(
            "exec",
            "-T",
            "db",
            "sh",
            "-c",
            'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc -f /tmp/vdc.dump',
            timeout=3600,
        )
        assert dump.returncode == 0, dump.stderr
        target = out / "vdc.dump"
        copied = env("cp", "db:/tmp/vdc.dump", str(target), timeout=3600)
        assert copied.returncode == 0, copied.stderr
        manifest = {
            "created_at": started,
            "finished_at": datetime.now(UTC).isoformat(),
            "method": "VDC-01/02: load_initial_data --reset (1 run); "
            "VDC-03: buyer/administrator Web API operations",
            "load_initial_data_seconds": round(load_seconds, 1),
            "load_output": result.stdout.strip()[-800:],
            "vdc03": {k: v for k, v in vdc03.items() if k != "failures"},
            "vdc03_failures": vdc03["failures"][:50],
            "counts": counts,
            "dump_file": target.name,
            "dump_bytes": target.stat().st_size,
            "dump_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
            "source_sha256": source_fingerprint(),
            "fictitious_values_only": True,
            "creation_gunicorn_workers": workers,
        }
        (out / "vdc-manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        progress.write_text(
            json.dumps({"phase": "done", "finished_at": manifest["finished_at"]}), encoding="utf-8"
        )
        return {**manifest, "dump_path": str(target)}
    finally:
        env.down()
        shutil.rmtree(workdir, ignore_errors=True)


# trace: NFR-PF-06
def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--threads", type=int, default=64)
    parser.add_argument("--workers", type=int, default=16)
    args = parser.parse_args()
    started = time.monotonic()
    manifest = prepare(None, args.threads, args.workers)
    print(
        json.dumps(
            {
                "seconds": round(time.monotonic() - started),
                "counts": manifest["counts"],
                "dump_sha256": manifest["dump_sha256"],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
