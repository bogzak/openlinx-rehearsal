"""Run short help requests with only stdout connected to a POSIX terminal."""

import os
import subprocess
import sys
from tempfile import TemporaryFile

from tests.support.cli import CLI_PROCESS_TIMEOUT, CliResult


def run_on_terminal(*argv: str, columns: int = 80) -> CliResult:
    if sys.platform == "win32":
        raise RuntimeError("A POSIX terminal is required")
    import termios

    master, slave = os.openpty()
    with (
        os.fdopen(master, "rb") as reader,
        os.fdopen(slave, "wb") as stdout,
        TemporaryFile() as inp,
    ):
        termios.tcsetwinsize(slave, (24, columns))
        inp.write(b"next command\n")
        inp.seek(0)
        result = subprocess.run(
            argv, stdin=inp, stdout=stdout, stderr=subprocess.PIPE, timeout=CLI_PROCESS_TIMEOUT
        )
        assert inp.tell() == 0
        # Drain the completed write with the slave still open (closing it can cause EIO).
        os.set_blocking(master, False)
        return CliResult(result.returncode, reader.read() or b"", result.stderr)
