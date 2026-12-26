"""Check the release installer invocation and fresh profile before bootstrap."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import smoke_release


@pytest.mark.parametrize(
    ("shell", "prefix", "script", "options"),
    [
        ("sh", ["sh"], "install.sh", ["--yes", "--package"]),
        (
            "powershell",
            ["powershell", "-NoProfile", "-ExecutionPolicy", "ByPass", "-File"],
            "install.ps1",
            ["-Yes", "-Package"],
        ),
        ("pwsh", ["pwsh", "-NoProfile", "-File"], "install.ps1", ["-Yes", "-Package"]),
    ],
)
def test_installer_command(
    tmp_path: Path, shell: str, prefix: list[str], script: str, options: list[str]
) -> None:
    bundle = tmp_path / "release bundle"
    wheel = bundle / "openlinx-0.1.0rc1-py3-none-any.whl"
    assert smoke_release._installer_command(shell, bundle / script, wheel) == [
        *prefix,
        str(bundle / script),
        *options,
        str(wheel),
    ]


def test_published_commands_select_the_tag(tmp_path: Path) -> None:
    base = "https://github.com/openlinx/openlinx/releases/download/v0.1.0rc1/"
    for shell, name in (
        ("sh", "install.sh"),
        ("powershell", "install.ps1"),
        ("pwsh", "install.ps1"),
    ):
        script = tmp_path / name
        url = smoke_release._published_url("v0.1.0rc1", script)
        assert url == base + name
        command = smoke_release._installer_command(shell, script, None)
        if shell == "sh":
            assert command == ["sh", str(script), "--yes", "--no-skill"]
        else:
            assert command[:-1] == [shell, "-NoProfile", "-Command"]
            assert "install.ps1" in command[-1]
            assert command[-1].endswith(
                "& ([scriptblock]::Create($s)) -Yes -NoSkill; exit $LASTEXITCODE"
            )
    with pytest.raises(ValueError, match="invalid release tag"):
        smoke_release._published_url("v0.1.0rc1/../latest", tmp_path / "install.sh")


def test_installer_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    safe = tmp_path / "system tools"
    safe.mkdir()
    uv_bin = tmp_path / "runner uv"
    linx_bin = tmp_path / "runner linx"
    suffix = ".exe" if os.name == "nt" else ""
    for folder, executable in ((uv_bin, "uv"), (linx_bin, "linx")):
        folder.mkdir()
        tool = folder / f"{executable}{suffix}"
        tool.touch(mode=0o755)
    monkeypatch.setenv("PATH", os.pathsep.join(map(str, (uv_bin, safe, linx_bin))))
    monkeypatch.setenv("UV_OFFLINE", "1")
    monkeypatch.setenv("XDG_BIN_HOME", str(uv_bin))
    monkeypatch.setenv("CARGO_DIST_FORCE_INSTALL_DIR", str(uv_bin))

    home = tmp_path / "Test User"
    linx = home / ".local" / "bin" / f"linx{suffix}"
    env = smoke_release._installer_environment(linx, home)

    assert env["PATH"] == str(safe)
    # A system uv can share its directory with sh and curl.
    published = smoke_release._installer_environment(linx, home, require_bootstrap=False)
    assert published["PATH"] == os.pathsep.join(map(str, (uv_bin, safe)))
    assert env["HOME"] == env["USERPROFILE"] == str(home)
    for profile in (env, published):
        assert Path(profile["APPDATA"]) == home / "AppData" / "Roaming"
        assert Path(profile["LOCALAPPDATA"]) == home / "AppData" / "Local"
    assert "UV_OFFLINE" not in env
    assert "XDG_BIN_HOME" not in env
    assert "CARGO_DIST_FORCE_INSTALL_DIR" not in env
    for name in (
        "UV_INSTALL_DIR",
        "UV_TOOL_DIR",
        "UV_TOOL_BIN_DIR",
        "UV_PYTHON_INSTALL_DIR",
        "UV_CACHE_DIR",
    ):
        assert Path(env[name]).is_relative_to(home)
    assert Path(env["UV_TOOL_BIN_DIR"]) == linx.parent


@pytest.mark.slow
def test_installer_rejects_wheel_digest_mismatch(tmp_path: Path) -> None:
    wheel = tmp_path / "openlinx-0.1.0rc1-py3-none-any.whl"
    wheel.write_bytes(b"truncated")
    result = subprocess.run(
        [
            sys.executable,
            smoke_release.__file__,
            "--installer",
            "powershell" if os.name == "nt" else "sh",
            "--tag",
            "v0.1.0rc1",
            "--python",
            "3.14",
            "--wheel",
            str(wheel),
            "--wheel-sha256",
            "0" * 64,
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert result.returncode == 1
    assert f"{wheel.name}: expected wheel SHA-256" in result.stderr
