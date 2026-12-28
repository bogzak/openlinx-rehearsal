"""Locate Crawl files by their stable id across labelled and legacy filenames."""

import os
from collections.abc import Iterator
from pathlib import Path

from openlinx.file_open import create_file_no_follow
from openlinx.store.ids import CRAWL_FILE_SUFFIX, filename_id
from openlinx.store.records import CrawlFile
from openlinx.workspace.discovery import Workspace, crawl_folders


def crawl_files(workspace: Workspace, crawl_id: str | None = None) -> Iterator[CrawlFile]:
    for folder in crawl_folders(workspace):
        yield from _files_in(folder, crawl_id)


def has_crawl(workspace: Workspace, crawl_id: str) -> bool:
    return any(any(_files_in(folder, crawl_id)) for folder in crawl_folders(workspace, shared=True))


def reserve_id(workspace: Workspace, crawl_id: str) -> bool:
    """Reject old reservations, then arbitrate concurrent starts across named sites."""
    for folder in crawl_folders(workspace, shared=True):
        if (
            _entry_exists(folder / f"{crawl_id}.lock")
            or _entry_exists(folder / f"{crawl_id}.log")
            or any(_files_in(folder, crawl_id))
        ):
            return False
    if workspace.global_data_dir is not None:
        # Older writers also reserve this name before publishing a flat file.
        # The site keeps its own writer claim beside the database for Resume.
        marker = workspace.global_data_dir / "crawls" / f"{crawl_id}.lock"
        try:
            with create_file_no_follow(marker, managed_root=workspace.global_data_dir):
                pass
        except FileExistsError:
            return False
    return True


def _entry_exists(path: Path) -> bool:
    try:
        os.lstat(path)
    except FileNotFoundError:
        return False
    return True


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
                # Even a dangling link occupies the id. Validate only the selected file.
                if found is not None and (
                    entry.is_symlink() or entry.is_file(follow_symlinks=False)
                ):
                    yield CrawlFile(id=found, path=Path(entry.path))
