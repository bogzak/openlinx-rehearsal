"""Check the deadline and startup failure through the process boundary."""

import json
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import BinaryIO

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
from tests.support.crawls import STARTED_AT, create_any_crawl, current_workspace, new_crawl
from tests.support.filesystem import file_symlink
from tests.support.workspace import TempWorkspace


@dataclass(frozen=True)
class PendingChild:
    pid: int
    exit_code: int | None

    def poll(self) -> int | None:
        return self.exit_code


@pytest.mark.parametrize("exit_code", [1, None])
def test_unconfirmed_admission_reports_child_exit_or_deadline(
    temp_workspace: TempWorkspace, exit_code: int | None
) -> None:
    workspace = current_workspace(temp_workspace)
    directory = temp_workspace.home / ".openlinx" / "workspaces" / "127.0.0.1" / "crawls"
    reserved_at = STARTED_AT.replace(microsecond=345678)
    clock = FakeClock(start=reserved_at)
    argv = ("openlinx", "--", "crawl", "http://127.0.0.1/", "--auth", "user:password", "--detach")

    request = replace(
        new_crawl(workspace), cwd=temp_workspace.root, command_argv=argv, seeds=[argv[3]]
    )

    def spawn(
        args: Sequence[str], environment: dict[str, str], cwd: Path, log: BinaryIO
    ) -> tuple[PendingChild, bool]:
        assert cwd == temp_workspace.root
        assert list(args[:-1]) == ["-P", "-m", "openlinx", "crawl", "--_run-detached"]
        payload = json.loads(environment["OPENLINX_BACKGROUND_HANDOVER"])
        assert payload["leaf"] == "crawl"
        assert payload["command_argv"] == list(argv)
        assert [payload["crawl_id"]] == list(args[-1:])
        assert datetime.fromisoformat(payload["reserved_at"]) == reserved_at
        assert log.writable()
        if exit_code is None:
            clock.advance(3.0)
        return PendingChild(pid=31337, exit_code=exit_code), False

    if exit_code is None:
        result = detach_new_crawl(request, clock, spawn=spawn)
        assert Path(result.crawl_file).name == f"127.0.0.1-{result.crawl_id}.sqlite"
        assert Path(result.log_file).name == f"{result.crawl_id}.log"
        assert (result.state, result.run, result.pid) == (None, 1, None)
        assert [warning["code"] for warning in result.warnings] == ["detach_unconfirmed"]
        assert clock.monotonic() == 10
    else:
        with pytest.raises(OpenLinxError) as raised:
            detach_new_crawl(request, clock, spawn=spawn)
        assert (raised.value.code, raised.value.exit_code) == ("detach_failed", 1)
        [log] = list(directory.glob("*.log"))
        assert str(log) in (raised.value.diagnostic.hint or "")
        assert clock.monotonic() == 0
    assert list(directory.glob("*.sqlite")) == []


@pytest.mark.parametrize("kind", ["database", "symlink", "hardlink"])
def test_detached_resume_refuses_an_unsafe_log(temp_workspace: TempWorkspace, kind: str) -> None:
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

    def spawn(
        args: Sequence[str], environment: dict[str, str], cwd: Path, log: BinaryIO
    ) -> tuple[PendingChild, bool]:
        pytest.fail("The child would write output into an unsafe log.")

    with pytest.raises(OpenLinxError) as caught:
        detach_resume(
            selected,
            1,
            ("linx", "resume", "--crawl", str(database), "--detach"),
            temp_workspace.root,
            FakeClock(),
            spawn=spawn,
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
