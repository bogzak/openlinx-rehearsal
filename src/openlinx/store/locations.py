"""Locate Crawl files by their stable id across labelled and legacy filenames."""

import os
from collections.abc import Iterator
from pathlib import Path

from openlinx.store.ids import CRAWL_FILE_SUFFIX, filename_id
from openlinx.store.records import CrawlFile
from openlinx.workspace.discovery import Workspace


def crawl_files(workspace: Workspace, crawl_id: str | None = None) -> Iterator[CrawlFile]:
    yield from _files_in(workspace.crawls_dir, crawl_id)


def has_crawl(workspace: Workspace, crawl_id: str) -> bool:
    return any(crawl_files(workspace, crawl_id))


def _files_in(folder: Path, crawl_id: str | None) -> Iterator[CrawlFile]:
    suffix = f"{crawl_id or ''}{CRAWL_FILE_SUFFIX}"
    try:
        entries = os.scandir(folder)
    except FileNotFoundError:
        return
    with entries:
        for entry in entries:
            if entry.name.endswith(suffix):
                found = filename_id(entry.name)
                if found is not None and entry.is_file():
                    yield CrawlFile(id=found, path=Path(entry.path))
