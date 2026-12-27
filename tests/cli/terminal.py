"""Run short help requests with only stdout connected to a POSIX terminal."""

import os
import select
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryFile

from tests.support.cli import CLI_PROCESS_TIMEOUT, CliResult

if sys.platform == "win32":

    def run_on_terminal(*argv: str, columns: int = 80) -> CliResult:
        raise RuntimeError("A POSIX terminal is required")

else:
    import termios

    def _read_until_exit(master: int, done: int) -> bytes:
        output = bytearray()
        while done not in select.select([master, done], [], [])[0]:
            output.extend(os.read(master, 65536))
        return bytes(output)

    def run_on_terminal(*argv: str, columns: int = 80) -> CliResult:
        master, slave = os.openpty()
        done, signal_exit = os.pipe()
        with (
            os.fdopen(master, "rb") as reader,
            os.fdopen(slave, "wb") as stdout,
            os.fdopen(done, "rb"),
            ThreadPoolExecutor(max_workers=1) as pool,
            os.fdopen(signal_exit, "wb") as signal,
            TemporaryFile() as inp,
        ):
            termios.tcsetwinsize(slave, (24, columns))
            inp.write(b"next command\n")
            inp.seek(0)
            # Even the wide guide can fill a macOS PTY before the child exits.
            output = pool.submit(_read_until_exit, master, done)
            result = subprocess.run(
                argv, stdin=inp, stdout=stdout, stderr=subprocess.PIPE, timeout=CLI_PROCESS_TIMEOUT
            )
            # Wake the reader without closing the slave: the PTY may still hold the tail.
            signal.close()
            prefix = output.result()
            assert inp.tell() == 0
            os.set_blocking(master, False)
            return CliResult(result.returncode, prefix + (reader.read() or b""), result.stderr)
