"""Own one invocation's output format and streams through a single Output object."""

import os
import shutil
import threading
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, BinaryIO, Literal

from openlinx.output.diagnostics import Diagnostic, OpenLinxError
from openlinx.output.encoding import json_bytes
from openlinx.output.guide import GuideStyle
from openlinx.output.table import TitledTables, render_items_table, render_table

# Not a terminal: a fixed width, so the table is the same on every OS and in CI.
TABLE_WIDTH = 120


class Format(StrEnum):
    JSON = "json"
    JSONL = "jsonl"
    TABLE = "table"


@dataclass(frozen=True, kw_only=True)
class Document:
    value: Any
    format: Format
    kind: Literal["document", "list"]
    notice: Diagnostic | None = None
    error: OpenLinxError | None = None
    table_rows: Sequence[Mapping[str, Any]] | None = None
    table_header: Mapping[str, Any] | None = None


@dataclass(frozen=True)
class Rows:
    rows: Iterable[Mapping[str, Any]]
    format: Format


class Output:
    # Bytes, not text: a text stream on Windows would turn the LF into CR LF.
    def __init__(self, stdout: BinaryIO, stderr: BinaryIO) -> None:
        self._stdout = stdout
        self._stderr = stderr
        self._stderr_lock = threading.Lock()

    def guide_style(self) -> GuideStyle | None:
        if not self._stdout.isatty():
            return None
        try:
            fd = self._stdout.fileno()
            columns = os.get_terminal_size(fd).columns
        except OSError:
            return "compact"
        if columns < 80:
            return "compact"
        encoding = (os.device_encoding(fd) or "").lower()
        if os.name == "nt" or encoding not in ("utf-8", "utf8"):
            return "plain"
        term = os.environ.get("TERM", "")
        if term.endswith("-256color") or term in ("xterm-kitty", "alacritty", "foot", "wezterm"):
            return "mono" if "NO_COLOR" in os.environ else "colour"
        return "mono" if term in ("xterm", "screen", "tmux", "rxvt") else "plain"

    def text(self, text: str, *, flush: bool = False) -> None:
        self._stdout.write(text.encode("utf-8", errors="backslashreplace"))
        if flush:
            self._stdout.flush()

    def document(self, document: Document) -> None:
        if document.format is Format.JSONL:
            for item in document.value["items"]:
                self._stdout.write(_json_line(item))
        elif document.format is Format.TABLE:
            width = shutil.get_terminal_size().columns if self._stdout.isatty() else TABLE_WIDTH
            if document.table_rows is not None:
                text = render_items_table(document.table_rows, width)
            elif document.kind == "list":
                items = document.value["items"]
                text = render_items_table(items, width) if items else ""
                if document.table_header is not None:
                    text = render_table(document.table_header, width) + text
            elif isinstance(document.value, TitledTables):
                text = document.value.render(width)
            else:
                text = render_table(document.value, width)
            self.text(text)
        else:
            self._stdout.write(_json_line(document.value))

    def rows(self, rows: Rows) -> None:
        for row in rows.rows:
            self._stdout.write(_json_line(row))
            # Each row as it is made: a reader sees it before the next one exists.
            self._stdout.flush()

    def diagnostic(self, diagnostic: Diagnostic) -> None:
        self.stderr_line(_json_line(diagnostic.to_json()))

    def stderr_line(self, line: bytes) -> None:
        # A piped stderr is block-buffered: without the flush an agent would see a warning only
        # when the process ends. The lock keeps lines from two threads whole and in order.
        with self._stderr_lock:
            self._stderr.write(line)
            self._stderr.flush()


def _json_line(value: Any) -> bytes:
    return json_bytes(value) + b"\n"
