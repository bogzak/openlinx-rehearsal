"""Verify that two public Resume Commands compete for one writer claim."""

import json
import subprocess
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
from typing import Any

import pytest

from tests.fixture_site.plugin import StartSite
from tests.fixture_site.routes import Page, Site
from tests.fixture_site.server import ServerHandle
from tests.support.cli import CRAWL_PROCESS_TIMEOUT, run_cli, run_cli_process, start_cli_process
from tests.support.crawl_barriers import await_end, pass_barrier
from tests.support.crawls import query
from tests.support.workspace import TempWorkspace


@pytest.fixture
def held_resume_site(fixture_site: StartSite) -> ServerHandle:
    return fixture_site(
        Site(
            {
                "/": Page(body='<a href="/held">Next</a>'),
                "/held": Page(body="<p>Last Page</p>", after="/release"),
                "/ready": Page(body="ready", after="/held"),
                "/release": Page(body="ready"),
            }
        )
    )


@pytest.mark.slow
def test_two_resumes_at_the_same_time(
    temp_workspace: TempWorkspace, held_resume_site: ServerHandle
) -> None:
    site = held_resume_site
    started = run_cli_process("crawl", site.url("/"), "--max-urls", "1")
    assert started.exit_code == 0, started.stderr
    result = started.json()
    assert result["state"] == "stopped"
    file = Path(result["crawl_file"])
    args = ("resume", "--crawl", result["crawl_id"], "--max-urls", "3")

    with (
        ThreadPoolExecutor(2) as pool,
        start_cli_process(*args) as first,
        start_cli_process(*args) as second,
    ):
        replies = {
            pool.submit(process.communicate, timeout=CRAWL_PROCESS_TIMEOUT): process
            for process in (first, second)
        }
        try:
            pass_barrier(site, "/ready")
            done, pending = wait(replies, timeout=30, return_when=FIRST_COMPLETED)
            [refused], [admitted] = done, pending
            stdout, stderr = refused.result()
            assert (replies[refused].returncode, stdout) == (5, b"")
            [error] = [json.loads(line) for line in stderr.splitlines()]
            assert error["code"] == "crawl_locked"
            assert query(file, "SELECT id, end_state FROM crawl_runs ORDER BY id") == [
                (1, "stopped"),
                (2, None),
            ]
        finally:
            pass_barrier(site, "/release")
        stdout, stderr = admitted.result()
        assert replies[admitted].returncode == 0, stderr

    assert (json.loads(stdout)["run"], json.loads(stdout)["state"]) == (2, "completed")
    assert query(file, "SELECT id, end_state FROM crawl_runs ORDER BY id") == [
        (1, "stopped"),
        (2, "completed"),
    ]
    assert [request.path for request in site.requests].count("/held") == 1


@pytest.mark.slow
def test_detached_resume_reports_a_writer_that_wins_after_validation(
    temp_workspace: TempWorkspace, held_resume_site: ServerHandle, monkeypatch: pytest.MonkeyPatch
) -> None:
    site = held_resume_site
    started = run_cli_process("crawl", site.url("/"), "--max-urls", "1")
    assert started.exit_code == 0, started.stderr
    result = started.json()
    file = Path(result["crawl_file"])
    args = ("resume", "--crawl", result["crawl_id"], "--max-urls", "3", "--detach")
    popen = subprocess.Popen

    def race(*argv: Any, **kwargs: Any) -> subprocess.Popen[bytes]:
        # Both parents pass validation before the first parent's child starts.
        monkeypatch.setattr(subprocess, "Popen", popen)
        admitted = run_cli_process(*args)
        assert admitted.exit_code == 0, admitted.stderr
        assert (admitted.json()["state"], admitted.json()["run"]) == ("running", 2)
        pass_barrier(site, "/ready")
        return popen(*argv, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", race)
    try:
        refused = run_cli(*args)
    finally:
        pass_barrier(site, "/release")
    await_end(file, "completed")
    assert (refused.exit_code, refused.stdout) == (5, b""), refused.stderr
    [error] = refused.errors()
    assert error["code"] == "crawl_locked"
    assert query(file, "SELECT id, end_state FROM crawl_runs ORDER BY id") == [
        (1, "stopped"),
        (2, "completed"),
    ]
    assert [request.path for request in site.requests].count("/held") == 1
