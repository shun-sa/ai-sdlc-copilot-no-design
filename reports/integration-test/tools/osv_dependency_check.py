"""Dependency vulnerability check (NFR-SC-11 / VUL-09): compares every locked dependency of app/requirements.txt
with the public vulnerability information of the OSV database (https://osv.dev, ecosystem PyPI, which aggregates
the GitHub Advisory Database and the PyPA advisory database).

- ``fetch`` (needs internet, run once by the tester): queries OSV for every locked package name and stores the
  complete advisories in ``reports/integration-test/vulnerability-db/osv-pypi-snapshot.json`` with the fetch time
  and a SHA-256 so the check itself runs offline (NFR-EN-05: automated tests do not use the internet).
- ``check`` (offline): evaluates the affected versions / ECOSYSTEM ranges of every advisory against the locked
  version, grades the severity (CVSS v3.x base score computed from the vector; GHSA severity when only a CVSS v4
  vector or no vector is given; unknown severity is treated as high) and fails when any advisory with CVSS >= 7.0
  (high / critical) affects a locked version. All affecting advisories are printed.

Usage (repository root):
  python reports/integration-test/tools/osv_dependency_check.py fetch
  python reports/integration-test/tools/osv_dependency_check.py check
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from packaging.version import InvalidVersion, Version

ROOT = Path(__file__).resolve().parents[3]
REQUIREMENTS = ROOT / "app/requirements.txt"
SNAPSHOT = ROOT / "reports/integration-test/vulnerability-db/osv-pypi-snapshot.json"
OSV_QUERY = "https://api.osv.dev/v1/query"


def normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def locked() -> dict:
    pins = {}
    for line in REQUIREMENTS.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^([A-Za-z0-9_.\-]+)(?:\[[^\]]*\])?==([^\s\\]+)", line.strip())
        if match:
            pins[normalize(match.group(1))] = match.group(2)
    if not pins:
        raise SystemExit("no locked dependencies found")
    return pins


def fetch() -> int:
    packages = {}
    for name in sorted(locked()):
        vulns, token = [], None
        while True:
            body = {"package": {"name": name, "ecosystem": "PyPI"}}
            if token:
                body["page_token"] = token
            request = urllib.request.Request(OSV_QUERY, data=json.dumps(body).encode("utf-8"), method="POST",
                                             headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(request, timeout=60) as response:
                payload = json.loads(response.read().decode("utf-8"))
            vulns += payload.get("vulns", [])
            token = payload.get("next_page_token")
            if not token:
                break
        packages[name] = vulns
        print(f"{name}: {len(vulns)} advisories")
    document = {"source": OSV_QUERY, "ecosystem": "PyPI", "fetched_at": datetime.now(timezone.utc).isoformat(),
                "packages": packages}
    SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOT.write_text(json.dumps(document, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"saved {SNAPSHOT.relative_to(ROOT).as_posix()} sha256={hashlib.sha256(SNAPSHOT.read_bytes()).hexdigest()}")
    return 0


def _version(value: str):
    try:
        return Version(value)
    except InvalidVersion:
        return None


def affects(affected: dict, version: str) -> bool:
    if version in affected.get("versions", []):
        return True
    current = _version(version)
    if current is None:
        return True  # cannot be judged -> conservative
    for range_ in affected.get("ranges", []):
        if range_.get("type") != "ECOSYSTEM":
            continue
        inside = False
        events = range_.get("events", [])
        for event in events:
            if "introduced" in event:
                start = event["introduced"]
                if start == "0" or (_version(start) is not None and current >= _version(start)):
                    inside = True
            elif "fixed" in event and _version(event["fixed"]) is not None and current >= _version(event["fixed"]):
                inside = False
            elif "last_affected" in event and _version(event["last_affected"]) is not None and \
                    current > _version(event["last_affected"]):
                inside = False
        if inside:
            return True
    return False


WEIGHTS = {
    "AV": {"N": 0.85, "A": 0.62, "L": 0.55, "P": 0.2}, "AC": {"L": 0.77, "H": 0.44},
    "UI": {"N": 0.85, "R": 0.62}, "C": {"H": 0.56, "L": 0.22, "N": 0.0}, "I": {"H": 0.56, "L": 0.22, "N": 0.0},
    "A": {"H": 0.56, "L": 0.22, "N": 0.0},
}


def roundup(value: float) -> float:
    integer = round(value * 100000)
    return integer / 100000.0 if integer % 10000 == 0 else (math.floor(integer / 10000) + 1) / 10.0


def cvss3_base(vector: str) -> float | None:
    """CVSS v3.0/3.1 base score from the vector (specification formula)."""
    if not vector.startswith("CVSS:3"):
        return None
    metrics = dict(part.split(":", 1) for part in vector.split("/")[1:] if ":" in part)
    try:
        scope_changed = metrics["S"] == "C"
        privileges = {"N": 0.85, "L": 0.68 if scope_changed else 0.62, "H": 0.5 if scope_changed else 0.27}[metrics["PR"]]
        iss = 1 - (1 - WEIGHTS["C"][metrics["C"]]) * (1 - WEIGHTS["I"][metrics["I"]]) * (1 - WEIGHTS["A"][metrics["A"]])
        impact = 7.52 * (iss - 0.029) - 3.25 * (iss - 0.02) ** 15 if scope_changed else 6.42 * iss
        exploitability = 8.22 * WEIGHTS["AV"][metrics["AV"]] * WEIGHTS["AC"][metrics["AC"]] * privileges * \
            WEIGHTS["UI"][metrics["UI"]]
    except KeyError:
        return None
    if impact <= 0:
        return 0.0
    total = 1.08 * (impact + exploitability) if scope_changed else impact + exploitability
    return roundup(min(total, 10.0))


def grade(vuln: dict) -> tuple[str, str]:
    scores = [cvss3_base(item.get("score", "")) for item in vuln.get("severity", [])
              if item.get("type") in ("CVSS_V3", "CVSS_V3_1")]
    scores = [score for score in scores if score is not None]
    if scores:
        score = max(scores)
        label = "CRITICAL" if score >= 9 else "HIGH" if score >= 7 else "MEDIUM" if score >= 4 else "LOW"
        return label, f"CVSS v3 {score}"
    ghsa = str(vuln.get("database_specific", {}).get("severity", "")).upper()
    if ghsa in ("CRITICAL", "HIGH", "MODERATE", "MEDIUM", "LOW"):
        return ("MEDIUM" if ghsa == "MODERATE" else ghsa), f"GHSA {ghsa}"
    return "HIGH", "severity unknown (treated as high)"


def check() -> int:
    if not SNAPSHOT.is_file():
        print("[ERROR] vulnerability snapshot missing; run the fetch step first")
        return 1
    document = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    print(f"snapshot {SNAPSHOT.relative_to(ROOT).as_posix()} fetched_at={document['fetched_at']} "
          f"sha256={hashlib.sha256(SNAPSHOT.read_bytes()).hexdigest()}")
    pins = locked()
    missing = sorted(set(pins) - set(document["packages"]))
    if missing:
        print("[ERROR] snapshot does not cover: " + ", ".join(missing))
        return 1
    blocking, informational = [], []
    for name, version in sorted(pins.items()):
        hits = []
        for vuln in document["packages"][name]:
            if vuln.get("withdrawn"):
                continue
            for affected in vuln.get("affected", []):
                package = affected.get("package", {})
                if normalize(package.get("name", "")) == name and package.get("ecosystem") == "PyPI" and \
                        affects(affected, version):
                    hits.append(vuln)
                    break
        for vuln in hits:
            label, basis = grade(vuln)
            row = f"{name}=={version}: {vuln['id']} {label} ({basis}) {vuln.get('summary', '')[:100]}"
            (blocking if label in ("HIGH", "CRITICAL") else informational).append(row)
        print(f"{name}=={version}: {len(document['packages'][name])} advisories known, {len(hits)} affect this version")
    for row in informational:
        print("[INFO] " + row)
    for row in blocking:
        print("[VIOLATION] " + row)
    print(f"[{'FAIL' if blocking else 'PASS'}] NFR-SC-11: {len(blocking)} high/critical, {len(informational)} lower")
    return 1 if blocking else 0


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("fetch", "check"):
        print(__doc__)
        raise SystemExit(2)
    raise SystemExit(fetch() if sys.argv[1] == "fetch" else check())
