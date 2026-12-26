"""Check a release wheel or an already published installer on a disposable host."""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from hashlib import file_digest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread


class _FixturePage(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        page = b"<!doctype html><title>OpenLinx release smoke</title>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)


class _FixtureServer(ThreadingHTTPServer):
    def __init__(self) -> None:
        self.connected = Event()
        super().__init__(("127.0.0.1", 0), _FixturePage)

    def verify_request(self, request: object, client_address: tuple[str, int]) -> bool:
        if client_address[0] != "127.0.0.1":
            return False
        self.connected.set()
        return True


def _run(
    command: list[str], cwd: Path, *, timeout: int, env: dict[str, str] | None = None
) -> bytes:
    result = subprocess.run(
        command,
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=False,
        timeout=timeout,
    )
    if result.returncode:
        output = (result.stdout + result.stderr).decode("utf-8", errors="replace").strip()
        raise ValueError(f"{' '.join(command)} exited {result.returncode}: {output}")
    return result.stdout


def _cli_environment(launcher: Path, home: Path) -> dict[str, str]:
    # Use a new profile and make the installed entry point win Doctor's PATH check.
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.upper().startswith(("LINX_", "OPENLINX_", "XDG_", "PYTHON"))
        and not key.upper().endswith("_PROXY")
        and key.upper()
        not in {"__PYVENV_LAUNCHER__", "VIRTUAL_ENV", "CODEX_SANDBOX_NETWORK_DISABLED"}
    }
    env.update(
        HOME=str(home),
        USERPROFILE=str(home),
        # PowerShell requires both directories strictly below USERPROFILE.
        APPDATA=str(home / "AppData" / "Roaming"),
        LOCALAPPDATA=str(home / "AppData" / "Local"),
        NO_PROXY="127.0.0.1",
        PATH=f"{launcher.parent}{os.pathsep}{os.environ.get('PATH', '')}",
    )
    return env


def _verify_doctor(
    report: object, version: str, workspace: Path, url: str, python_line: str | None
) -> None:
    if not isinstance(report, dict) or report.get("version") != version:
        raise ValueError(f"expected Doctor {version}, got {report!r}")
    items = report.get("checks")
    if not isinstance(items, list) or not items:
        raise ValueError("Doctor did not report its checks")
    checks: dict[str, dict[str, object]] = {}
    counts = {"ok": 0, "warn": 0, "fail": 0}
    for item in items:
        check_id = item.get("id") if isinstance(item, dict) else None
        status = item.get("status") if isinstance(item, dict) else None
        if (
            not isinstance(check_id, str)
            or not check_id
            or check_id in checks
            or not isinstance(status, str)
            or status not in counts
        ):
            raise ValueError(f"Doctor reported invalid or duplicate checks: {item!r}")
        checks[check_id] = item
        counts[status] += 1
    reported = report.get("counts")
    if (
        not isinstance(reported, dict)
        or any(type(count) is not int for count in reported.values())
        or reported != counts
        or counts["fail"] != 0
    ):
        raise ValueError(f"Doctor check counts {reported!r} do not confirm zero failures: {counts}")

    if python_line is not None:
        python = checks.get("python", {})
        details = python.get("details")
        actual = details.get("version") if isinstance(details, dict) else None
        if (
            python.get("status") != "ok"
            or not isinstance(actual, str)
            or not actual.startswith(f"{python_line}.")
        ):
            raise ValueError(f"expected installed Python {python_line}, Doctor reported {actual!r}")

    local = checks.get("workspace", {})
    details = local.get("details")
    location = details.get("path") if isinstance(details, dict) else None
    if (
        local.get("status") != "ok"
        or not isinstance(details, dict)
        or details.get("source") != "local"
        or details.get("exists") is not True
        or not isinstance(location, str)
        or Path(location) != workspace
    ):
        raise ValueError(f"Doctor did not check the initialized local Workspace {workspace}")
    network = checks.get("network", {})
    details = network.get("details")
    if network.get("status") != "ok" or not isinstance(details, dict) or details.get("url") != url:
        raise ValueError(f"Doctor did not report a successful network check for {url}")
    if report.get("status") != ("warn" if counts["warn"] else "ok"):
        raise ValueError("Doctor status does not match its check counts")


def _doctor(
    linx: Path,
    workspace: Path,
    env: dict[str, str],
    version: str,
    *,
    python_line: str | None = None,
) -> object:
    workspace = workspace.resolve()
    initialized = json.loads(_run([str(linx), "init"], workspace, timeout=30, env=env))
    root = initialized.get("workspace") if isinstance(initialized, dict) else None
    marker = initialized.get("settings_file") if isinstance(initialized, dict) else None
    if (
        not isinstance(initialized, dict)
        or initialized.get("global") is not False
        or not isinstance(root, str)
        or Path(root) != workspace
        or not isinstance(marker, str)
        or Path(marker).parent != workspace
        or not Path(marker).is_file()
    ):
        raise ValueError(f"linx init did not create a local Workspace at {workspace}")
    with _FixtureServer() as fixture:
        thread = Thread(target=fixture.serve_forever)
        thread.start()
        try:
            url = f"http://127.0.0.1:{fixture.server_port}/"
            output = _run(
                [str(linx), "doctor", "--format", "json", "--url", url],
                workspace,
                timeout=60,
                env=env,
            )
            if not fixture.connected.wait(timeout=2):
                raise ValueError("Doctor did not connect to its loopback fixture")
        finally:
            fixture.shutdown()
            thread.join()
    report = json.loads(output)
    _verify_doctor(report, version, workspace, url, python_line)
    return report


def _check_tag(tag: str) -> None:
    if re.fullmatch(r"v[0-9][0-9a-z.!+]*", tag) is None:
        raise ValueError(f"invalid release tag {tag!r}")


def _verify_digest(path: Path, expected: str, kind: str) -> str:
    with path.open("rb") as file:
        digest = file_digest(file, "sha256").hexdigest()
    if digest != expected:
        raise ValueError(f"{path.name}: expected {kind} SHA-256 {expected}, found {digest}")
    return digest


def _verify_wheel(wheel: Path, expected_digest: str, tag: str, python_line: str) -> str:
    _check_tag(tag)
    if re.fullmatch(r"3\.[0-9]+", python_line) is None:
        raise ValueError(f"expected a Python major.minor line, got {python_line!r}")
    return _verify_digest(wheel, expected_digest, "wheel")


def _verify_version(linx: Path, workspace: Path, env: dict[str, str], version: str) -> bytes:
    line = _run([str(linx), "--version"], workspace, timeout=30, env=env)
    expected = f"OpenLinx {version}\n"
    if line != expected.encode("ascii"):
        raise ValueError(f"expected installed version {expected!r}, got {line!r}")
    return line


def _smoke(wheel: Path, expected_digest: str, tag: str, python_line: str) -> None:
    digest = _verify_wheel(wheel, expected_digest, tag, python_line)
    uv = shutil.which("uv")
    if uv is None:
        raise ValueError("uv is required for the installed-wheel smoke")

    version = tag[1:]
    with tempfile.TemporaryDirectory(prefix="openlinx-smoke-") as temp:
        scratch = Path(temp)
        venv = scratch / "installed wheel"
        workspace = scratch / "Workspace"
        home = scratch / "home"
        workspace.mkdir()
        home.mkdir()
        _run([uv, "--no-config", "venv", "--python", python_line, str(venv)], scratch, timeout=120)
        windows = os.name == "nt"
        launchers = venv / ("Scripts" if windows else "bin")
        python = launchers / ("python.exe" if windows else "python")
        linx = launchers / ("linx.exe" if windows else "linx")
        env = _cli_environment(linx, home)
        installed_python = (
            _run(
                [str(python), "-I", "-c", "import sys; print('%d.%d' % sys.version_info[:2])"],
                workspace,
                timeout=30,
                env=env,
            )
            .decode("ascii")
            .strip()
        )
        if installed_python != python_line:
            raise ValueError(f"expected installed Python {python_line}, found {installed_python}")

        _run(
            [uv, "--no-config", "pip", "install", "--python", str(python), str(wheel)],
            scratch,
            timeout=180,
        )
        line = _verify_version(linx, workspace, env, version)
        print(
            f"{sys.platform} Python {installed_python}, {wheel.name} SHA-256 {digest}: {line!r}",
            flush=True,
        )
        print(json.dumps(_doctor(linx, workspace, env, version), ensure_ascii=True))


def _published_url(tag: str, script: Path) -> str:
    _check_tag(tag)
    return f"https://github.com/openlinx/openlinx/releases/download/{tag}/{script.name}"


def _installer_command(shell: str, script: Path, wheel: Path | None) -> list[str]:
    if shell == "sh":
        options = ["--package", str(wheel)] if wheel else ["--no-skill"]
        return ["sh", str(script), "--yes", *options]
    command = [shell, "-NoProfile"]
    if wheel is None:
        # The public command runs a script block and reports status through LASTEXITCODE.
        # The working directory contains the verified download.
        return [
            *command,
            "-Command",
            "$global:LASTEXITCODE = 1; "
            "$s = Get-Content -LiteralPath ./install.ps1 -Raw -Encoding UTF8 -ErrorAction Stop; "
            "& ([scriptblock]::Create($s)) -Yes -NoSkill; exit $LASTEXITCODE",
        ]
    if shell == "powershell":
        command.extend(["-ExecutionPolicy", "ByPass"])
    return [*command, "-File", str(script), "-Yes", "-Package", str(wheel)]


def _installer_environment(
    linx: Path, home: Path, *, require_bootstrap: bool = True
) -> dict[str, str]:
    env = {
        key: value
        for key, value in _cli_environment(linx, home).items()
        if not key.upper().startswith(("UV_", "CARGO_", "PIP_"))
        and key.upper() not in {"BASH_ENV", "ENV", "ZDOTDIR"}
    }
    clean_path = []
    excluded = ("uv", "linx") if require_bootstrap else ("linx",)
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        directory = Path(entry.strip('"'))
        if directory.is_absolute() and not any(
            shutil.which(str(directory / name)) for name in excluded
        ):
            clean_path.append(str(directory))
    data = home / ".local" / "share" / "uv"
    env.update(
        PATH=os.pathsep.join(clean_path),
        UV_INSTALL_DIR=str(linx.parent),
        UV_TOOL_DIR=str(data / "tools"),
        UV_TOOL_BIN_DIR=str(linx.parent),
        UV_PYTHON_INSTALL_DIR=str(data / "python"),
        UV_CACHE_DIR=str(home / ".cache" / "uv"),
    )
    if os.name != "nt":
        # update-shell must choose startup files from the temporary profile.
        env["SHELL"] = "/bin/bash"
    return env


def _verify_installed_skill(home: Path) -> None:
    expected = Path(__file__).resolve().parents[1] / "skills" / "openlinx"
    installed = home / ".claude" / "skills" / "openlinx"
    files = {path.relative_to(expected) for path in expected.rglob("*") if path.is_file()}
    actual = {path.relative_to(installed) for path in installed.rglob("*") if path.is_file()}
    if len(files) != 6 or actual != files:
        raise ValueError(f"expected exactly the six checked-in Skill files in {installed}")
    for relative in sorted(files):
        if (installed / relative).read_bytes() != (expected / relative).read_bytes():
            raise ValueError(f"installed Claude Code Skill differs from the checkout: {relative}")


def _smoke_installer(
    wheel: Path | None,
    expected_digest: str,
    tag: str,
    shell: str,
    *,
    python_line: str | None = None,
) -> None:
    version = tag[1:]
    windows = os.name == "nt"
    filename = "install.sh" if shell == "sh" else "install.ps1"
    with tempfile.TemporaryDirectory(prefix="openlinx-installer-") as temp:
        scratch = Path(temp).resolve()
        home = scratch / ("Test User" if windows else "home")
        (home / ".claude").mkdir(parents=True)
        workspace = scratch / "Workspace"
        workspace.mkdir()
        linx = home / ".local" / "bin" / ("linx.exe" if windows else "linx")
        env = _installer_environment(linx, home, require_bootstrap=wheel is not None)
        if wheel is None:
            script = scratch / filename
            source = _published_url(tag, script)
            curl = "curl.exe" if windows else "curl"
            _run(
                [curl, "-q", "--proto", "=https", "-fsSL", source, "-o", str(script)],
                scratch,
                timeout=90,
                env=env,
            )
            _verify_digest(script, expected_digest, "installer")
        else:
            script = wheel.with_name(filename)
            source = wheel.name
        _run(_installer_command(shell, script, wheel), scratch, timeout=600, env=env)

        env["PATH"] = os.pathsep.join((str(linx.parent), env["PATH"]))
        line = _verify_version(linx, workspace, env, version)
        if wheel is None:
            if (home / ".claude" / "skills" / "openlinx").exists():
                raise ValueError("the published installer ignored the no-Skill option")
        else:
            _verify_installed_skill(home)
            report = _doctor(linx, workspace, env, version, python_line=python_line)
            print(json.dumps(report, ensure_ascii=True))
        print(f"{sys.platform} {shell}, {source} SHA-256 {expected_digest}: {line!r}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--wheel", type=Path)
    source.add_argument(
        "--published-installer-sha256", help="script digest from the approved build"
    )
    parser.add_argument("--wheel-sha256")
    parser.add_argument("--tag", required=True)
    parser.add_argument("--python")
    parser.add_argument(
        "--installer", choices=("direct", "sh", "powershell", "pwsh"), default="direct"
    )
    args = parser.parse_args()
    try:
        if args.wheel is None:
            if args.installer == "direct" or args.wheel_sha256 or args.python:
                parser.error("select an installer and omit all wheel and Python options")
            if not re.fullmatch(r"[a-f0-9]{64}", args.published_installer_sha256):
                parser.error("expected a lowercase installer SHA-256 from the release build")
            _smoke_installer(None, args.published_installer_sha256, args.tag, args.installer)
            return
        if not args.wheel_sha256 or not args.python:
            parser.error("--wheel requires --wheel-sha256 and --python")
        wheel = args.wheel.absolute()
        if args.installer == "direct":
            _smoke(wheel, args.wheel_sha256, args.tag, args.python)
        else:
            digest = _verify_wheel(wheel, args.wheel_sha256, args.tag, args.python)
            _smoke_installer(wheel, digest, args.tag, args.installer, python_line=args.python)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")


if __name__ == "__main__":
    main()
