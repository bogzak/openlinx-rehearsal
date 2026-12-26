"""Create the files that define a Workspace."""

import errno
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from stat import S_ISDIR, S_ISREG

from openlinx.file_open import create_file_no_follow, create_managed_directory
from openlinx.naming import PRODUCT_NAME
from openlinx.output.codes import WORKSPACE_NOT_WRITABLE
from openlinx.output.diagnostics import OpenLinxError
from openlinx.workspace.discovery import Workspace, check_managed_paths, managed_mode

GITIGNORE = f"# Created by {PRODUCT_NAME}: crawl data is not committed.\n*\n"


def create_workspace(workspace: Workspace, settings_text: str) -> list[Path]:
    created = create_data_folder(workspace)
    with as_workspace_not_writable(workspace):
        created += _file(workspace.settings_file, settings_text, root=workspace.managed_root)
    return created


def create_data_folder(workspace: Workspace) -> list[Path]:
    check_managed_paths(workspace)
    with as_workspace_not_writable(workspace):
        created = []
        if workspace.managed_root is not None:
            workspace.managed_root.parent.mkdir(parents=True, exist_ok=True)
        if workspace.global_data_dir is not None:
            # Named Workspaces share the global Crawl id reservations.
            created.extend(_data_folder(workspace.global_data_dir, root=workspace.global_data_dir))
            # Check the container itself if another creator supplied it.
            _folder(workspace.root.parent, root=workspace.global_data_dir)
        created.extend(_data_folder(workspace.data_dir, root=workspace.managed_root))
        return created


def _data_folder(folder: Path, *, root: Path | None) -> list[Path]:
    return [
        *_folder(folder, root=root),
        *_file(folder / ".gitignore", GITIGNORE, root=root),
        *_folder(folder / "crawls", root=root),
    ]


@contextmanager
def as_workspace_not_writable(workspace: Workspace) -> Iterator[None]:
    try:
        yield
    except OSError as error:
        raise OpenLinxError(
            WORKSPACE_NOT_WRITABLE,
            f"Cannot create or write the Workspace folder {workspace.root}.",
            details={
                "path": str(error.filename or workspace.root),
                "error": errno.errorcode.get(error.errno or 0),
            },
        ) from error


def _folder(path: Path, *, root: Path | None) -> list[Path]:
    if root is None and path.is_dir():
        return []
    try:
        if root is None:
            path.mkdir(parents=True)
        else:
            create_managed_directory(path, root)
    except FileExistsError:
        if not S_ISDIR(managed_mode(path)):
            raise
        return []
    return [path]


def _file(path: Path, content: str, *, root: Path | None) -> list[Path]:
    if root is None and path.is_file():
        return []
    try:
        with create_file_no_follow(path, managed_root=root) as file:
            file.write(content.encode())
    except FileExistsError:
        if not S_ISREG(managed_mode(path)):
            raise
        return []
    return [path]
