"""Read the long script name and examples from a private 40-column Windows console."""

import subprocess
import sys
from pathlib import Path

import pytest

from tests.support.cli import CLI_PROCESS_TIMEOUT

# Keep stdout attached to the console. Piping it would exercise the full help instead.
_READ_GUIDE = r"""
import ctypes
import msvcrt
import os
import subprocess
import sys
from ctypes import wintypes
from pathlib import Path

system = Path(os.environ["SystemRoot"]) / "System32"
subprocess.run([system / "mode.com", "con", "cols=40", "lines=32"], check=True)
subprocess.run([system / "cmd.exe", "/d", "/c", "cls"], check=True)
assert os.get_terminal_size(1).columns == 40
script = Path(sys.executable).with_name("openlinx.exe")
result = subprocess.run([script, "--help"], stderr=subprocess.PIPE, timeout=15)
Path("stderr").write_bytes(result.stderr)

kernel = ctypes.WinDLL("kernel32", use_last_error=True)
handle = wintypes.HANDLE(msvcrt.get_osfhandle(1))
screen = ctypes.create_unicode_buffer(40 * 32)
count = wintypes.DWORD()
if not kernel.ReadConsoleOutputCharacterW(handle, screen, len(screen), 0, ctypes.byref(count)):
    raise ctypes.WinError(ctypes.get_last_error())
Path("screen").write_text(screen[:count.value], encoding="utf-8")
sys.exit(result.returncode)
"""


@pytest.mark.skipif(sys.platform != "win32", reason="Native Windows console")
@pytest.mark.slow
def test_windows_console(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-c", _READ_GUIDE],
        creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
        cwd=tmp_path,
        timeout=CLI_PROCESS_TIMEOUT,
        check=False,
    )

    assert result.returncode == 0
    assert (tmp_path / "stderr").read_bytes() == b""
    screen = (tmp_path / "screen").read_text(encoding="utf-8").rstrip()
    rows = [screen[i : i + 40].rstrip() for i in range(0, len(screen), 40)]
    assert len(rows) <= 22, rows
    assert rows[0].startswith("OpenLinx ")
    assert "openlinx crawl example.com --max-urls 10" in rows
    assert "openlinx summary --format table" in [row.strip() for row in rows]
    assert "openlinx issues --format table" in [row.strip() for row in rows]
    assert any(row.startswith("Usage: openlinx ") for row in rows)
    assert any("init doctor skill" in row for row in rows)
