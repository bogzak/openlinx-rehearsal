"""Render follow-up Command arguments for the selected crawl file and Workspace."""

import sys
from pathlib import Path
from shlex import quote
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from openlinx.store.records import CrawlFile

_POWERSHELL_SINGLE_QUOTES = str.maketrans({char: char * 2 for char in "'\u2018\u2019\u201a\u201b"})


def _quote_path(path: Path) -> str:
    if sys.platform == "win32":
        # PowerShell also recognizes typographic single quotes as delimiters.
        return "'" + str(path).translate(_POWERSHELL_SINGLE_QUOTES) + "'"
    else:
        return quote(str(path))


def crawl_control_arguments(
    selected: "CrawlFile", *, max_urls: int | Literal["<higher>"] | None = None
) -> str:
    crawl_arg = selected.id
    if selected.by_path:
        path = selected.identity.path if selected.identity is not None else selected.path.absolute()
        crawl_arg = _quote_path(path)
    args = f"--crawl {crawl_arg}"
    if max_urls is not None:
        args += f" --max-urls {max_urls}"
    if selected.workspace_root is not None:
        args += f" --workspace {_quote_path(selected.workspace_root)}"
    return args
