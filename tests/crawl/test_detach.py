"""Keep detached output and Crawl data in their original Workspace."""

import subprocess
from typing import Never

import pytest

from openlinx.output.diagnostics import OpenLinxError
from openlinx.services.detach import detach_resume
from openlinx.store.selection import resolve_crawl
from tests.support.clock import FakeClock
from tests.support.crawls import create_any_crawl, current_workspace
from tests.support.filesystem import file_symlink
from tests.support.workspace import TempWorkspace


@pytest.mark.parametrize("kind", ["database", "symlink", "hardlink"])
def test_detached_resume_refuses_an_unsafe_log(
    temp_workspace: TempWorkspace, kind: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace = current_workspace(temp_workspace)
    file = create_any_crawl(temp_workspace)
    log = file.log_path
    database = file.path
    if kind == "database":
        database = file.path.rename(log)
        target = database
    else:
        target = temp_workspace.root / "other"
        target.write_bytes(b"keep")
        if kind == "symlink":
            file_symlink(log, str(target))
        else:
            log.hardlink_to(target)
    selected = resolve_crawl(str(database), workspace=workspace, cwd=temp_workspace.root)
    before = target.read_bytes()

    def forbid_spawn(*args: object, **kwargs: object) -> Never:
        pytest.fail("The child would write output into an unsafe log.")

    monkeypatch.setattr(subprocess, "Popen", forbid_spawn)
    with pytest.raises(OpenLinxError) as caught:
        detach_resume(
            selected,
            1,
            ("linx", "resume", "--crawl", str(database), "--detach"),
            temp_workspace.root,
            FakeClock(),
        )
    assert caught.value.code == "detach_failed"
    assert target.read_bytes() == before
