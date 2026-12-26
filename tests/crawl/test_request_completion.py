"""Check HTTP completion while the Writer is still busy with an earlier URL."""

import asyncio
from collections.abc import Sequence
from functools import partial
from threading import Event

from sqlalchemy import Connection

from openlinx.crawl.engine.hooks import Hooks, handler
from openlinx.crawl.engine.stop import StopSignal
from tests.support.cli import PROCESS_TIMEOUT
from tests.support.clock import FakeClock
from tests.support.crawling import continued, crawl_result
from tests.support.crawls import query
from tests.support.fetcher import FakeFetcher, FakePage
from tests.support.workspace import TempWorkspace


def _hold_writer(release: Event) -> Hooks:
    def write(connection: Connection, urls: Sequence[str]) -> None:
        if "http://site.test/hold" in urls:
            assert release.wait(timeout=PROCESS_TIMEOUT)

    return Hooks(handlers=(handler("hold", lambda result: [result.url], write),))


def test_stop_keeps_a_response_received_while_the_writer_is_busy(
    temp_workspace: TempWorkspace,
) -> None:
    clock, stop, release = FakeClock(), StopSignal(), Event()

    async def hang() -> None:
        try:
            await asyncio.Event().wait()
        finally:
            # The Writer catches up only when Stop cancels the outstanding request.
            release.set()

    def stop_after_answer() -> None:
        stop.set("requested")
        # Return the response to the Fetcher caller before the grace expires.
        asyncio.get_running_loop().call_soon(clock.advance, 11)

    pages = {
        "/": FakePage('<a href="/hang">A</a><a href="/hold">B</a><a href="/quick">C</a>'),
        "/hang": FakePage("Late"),
        "/hold": FakePage("Busy"),
        "/quick": FakePage("Ready"),
    }
    fetcher = FakeFetcher(
        clock, pages, before_answer={"/hang": hang}, on_answer={"/quick": stop_after_answer}
    )
    stopped = crawl_result(
        "http://site.test/",
        _hold_writer(release),
        clock=clock,
        fetcher=fetcher,
        concurrency=2,
        rate=16,
        stop=stop,
    )

    assert stopped.summary.stop_reason == "requested"
    rows = query(stopped.crawl_file, "SELECT url, fetch_state, status_code FROM urls ORDER BY id")
    assert rows == [
        ("http://site.test/", "fetched", 200),
        ("http://site.test/hang", "queued", None),
        ("http://site.test/hold", "fetched", 200),
        ("http://site.test/quick", "fetched", 200),
    ]
    resumed = FakeFetcher(clock, pages)
    continued(stopped, clock=clock, fetcher=resumed)
    assert [path for path, _ in resumed.path_starts] == ["/robots.txt", "/hang"]


def test_a_busy_writer_cannot_reorder_responses_for_possible_blocking(
    temp_workspace: TempWorkspace,
) -> None:
    clock, release, reset = FakeClock(), Event(), asyncio.Event()
    blocked = [f"/blocked/{n}" for n in range(8)]
    paths = [*blocked, "/last", "/hold", "/reset", "/tail"]
    answers: list[str] = []

    def answered(path: str) -> None:
        answers.append(path)
        if path == "/reset":
            reset.set()
        elif path == "/last":
            # Give /tail its rate turn while the Writer is still busy. It needs the
            # slot of /last, whose request started before the Writer got held up.
            clock.advance(1)

    fetcher = FakeFetcher(
        clock,
        {
            "/": FakePage("".join(f'<a href="{path}">Link</a>' for path in paths)),
            **dict.fromkeys([*blocked, "/hold", "/last"], FakePage("", status=403)),
            "/reset": FakePage("OK"),
            "/tail": FakePage("Done"),
        },
        before_answer={"/last": reset.wait},
        on_start={"/tail": release.set},
        on_answer={path: partial(answered, path) for path in paths},
    )
    result = crawl_result(
        "http://site.test/",
        _hold_writer(release),
        clock=clock,
        fetcher=fetcher,
        concurrency=2,
        rate=16,
    )

    assert answers == [*blocked, "/hold", "/reset", "/last", "/tail"]
    assert [warning.code for warning in result.warnings] == []
