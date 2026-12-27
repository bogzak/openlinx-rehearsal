"""Exercise the release smoke against an isolated installation from a local wheel."""

import json
import re
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import pytest

from openlinx import __version__


def _direct_smoke(
    tmp_path: Path, env: dict[str, str], wheel: Path
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(Path(__file__).resolve().parents[2] / "scripts/smoke_release.py"),
            "--installer",
            "direct",
            "--tag",
            f"v{__version__}",
            "--python",
            "3.14",
            "--wheel",
            str(wheel),
            "--wheel-sha256",
            sha256(wheel.read_bytes()).hexdigest(),
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=45,
    )


@pytest.mark.slow
def test_direct_smoke_runs_doctor_from_the_installed_wheel(
    tmp_path: Path, offline_install: dict[str, str], wheel: Path
) -> None:
    result = _direct_smoke(tmp_path, offline_install, wheel)
    assert result.returncode == 0, (result.stdout, result.stderr)
    record, output = result.stdout.splitlines()
    assert f"{wheel.name} SHA-256 {sha256(wheel.read_bytes()).hexdigest()}" in record
    assert f"OpenLinx {__version__}" in record
    report = json.loads(output)
    assert report["version"] == __version__
    assert report["counts"]["fail"] == 0
    checks = {item["id"]: item for item in report["checks"]}
    assert checks["python"]["details"]["version"].startswith("3.14.")
    scripts = Path(checks["python"]["details"]["executable"]).parent
    assert scripts.is_relative_to(tmp_path)
    assert checks["path"]["status"] == "ok"
    assert Path(checks["path"]["details"]["command_path"]).parent == scripts
    assert Path(checks["package"]["details"]["location"]).is_relative_to(scripts.parent)
    assert checks["workspace"]["details"]["source"] == "local"
    assert checks["workspace"]["details"]["exists"] is True
    assert checks["network"]["status"] == "ok"
    assert checks["network"]["details"]["url"].startswith("http://127.0.0.1:")


@pytest.mark.slow
def test_direct_smoke_rejects_a_version_mismatch(
    tmp_path: Path, offline_install: dict[str, str], old_wheel: Path
) -> None:
    result = _direct_smoke(tmp_path, offline_install, old_wheel)
    assert result.returncode == 1, (result.stdout, result.stderr)
    assert result.stdout == ""
    expected = rf"\bexpected (?:installed version )?['\"]?OpenLinx {re.escape(__version__)}\b"
    actual = r"\b(?:got|found|linx reports) b?['\"]?OpenLinx 0\.0\.1\b"
    assert re.search(expected, result.stderr, re.I), result.stderr
    assert re.search(actual, result.stderr, re.I), result.stderr
