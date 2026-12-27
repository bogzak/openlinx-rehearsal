"""Keep detached output and Crawl data in their original Workspace."""

import json
import subprocess
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import BinaryIO, Never

import pytest

from openlinx.clock import SystemClock
from openlinx.output.diagnostics import OpenLinxError
from openlinx.services.detach import detach_new_crawl, detach_resume
from openlinx.services.detach_process import spawn_detached
from openlinx.store.selection import resolve_crawl
from tests.fixture_site.plugin import StartSite
from tests.fixture_site.routes import Page, Site
from tests.support.cli import PROCESS_TIMEOUT
from tests.support.clock import FakeClock
from tests.support.crawls import create_any_crawl, current_workspace, new_crawl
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


@pytest.mark.slow
def test_a_new_local_workspace_cannot_redirect_a_detached_crawl(
    temp_workspace: TempWorkspace, fixture_site: StartSite
) -> None:
    site = fixture_site(Site({"/": Page(body="<p>Seed</p>")}))
    request = replace(
        new_crawl(current_workspace(temp_workspace)),
        command_argv=("linx", "crawl", site.url("/"), "--detach", "--in-process"),
        seeds=[site.url("/")],
        cwd=temp_workspace.root,
    )

    def spawn(
        args: Sequence[str], environment: dict[str, str], cwd: Path, log: BinaryIO
    ) -> tuple[subprocess.Popen[bytes], bool]:
        (cwd / "openlinx.toml").write_text("", encoding="utf-8")
        child, job_may_end = spawn_detached(args, environment, cwd, log)
        # Wait for the child to reject the changed Workspace before checking its log.
        try:
            assert child.wait(timeout=PROCESS_TIMEOUT) == 1
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=PROCESS_TIMEOUT)
        return child, job_may_end

    with pytest.raises(OpenLinxError) as caught:
        detach_new_crawl(request, SystemClock(), spawn=spawn)
    assert caught.value.code == "detach_failed"
    directory = temp_workspace.home / ".openlinx" / "workspaces" / "127.0.0.1" / "crawls"
    [log_file] = directory.glob("*.log")
    assert str(log_file) in (caught.value.diagnostic.hint or "")
    records = [json.loads(line) for line in log_file.read_bytes().splitlines()]
    assert [r["code"] for r in records if r.get("level") == "error"] == ["detach_failed"]
    assert not (temp_workspace.root / ".openlinx").exists()
    assert not list(temp_workspace.home.rglob("*.sqlite"))
    assert not site.requests
