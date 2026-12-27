"""Verify the shared public contract of the Query Commands."""

from contextlib import closing
from shutil import copyfile

import pytest

from openlinx.crawl.urls import NormalizedUrl
from openlinx.store.connections import connect
from openlinx.store.urls import queued_batch, record_seed
from openlinx.store.writer import CrawlWriter
from tests.support.cli import run_cli
from tests.support.clock import FakeClock
from tests.support.crawl_store import crawl_store, store_queued_response
from tests.support.crawls import STARTED_AT, create_crawl_at
from tests.support.workspace import TempWorkspace


@pytest.mark.parametrize(
    "command",
    [("pages", "--sort", "address"), ("issues", "title-missing", "--sort", "address"), ("issues",)],
)
def test_a_cursor_rejects_another_file_with_the_same_crawl_id(
    temp_workspace: TempWorkspace, command: tuple[str, ...]
) -> None:
    original = crawl_store(
        temp_workspace,
        pages={"https://example.com/a": "<p>A</p>", "https://example.com/b": "<p>B</p>"},
        journal_setting="delete",
    )
    other = copyfile(original, temp_workspace.root / "other.sqlite")
    first = run_cli(*command, "--crawl", str(original), "--limit", "1")
    assert first.exit_code == 0, first.stderr
    cursor = first.json()["next_cursor"]
    assert cursor
    wrong = run_cli(*command, "--crawl", str(other), "--cursor", cursor)
    assert (wrong.exit_code, wrong.stdout) == (2, b"")
    [error] = wrong.errors()
    assert error["code"] == "invalid_cursor"


@pytest.mark.parametrize(
    ("command", "legacy", "second"),
    [
        pytest.param(
            ("pages", "--fields", "address"),
            "eyJ2IjoyLCJxIjoiYzA1OTJkZjYwZGYyNWQ2MyIsImsiOlsxLFtdLCJmNzZhYWRjNmNlNDdiZjNjYzBkOGQy"
            "MjU4ZjFmZWQ3MjJkOTMzNmMwYjc0YzIyODEyNzc3OWQ1MDdmOWE1YmQwIl19",
            {"address": "https://example.com/b"},
            id="pages",
        ),
        pytest.param(
            ("issues", "title-missing", "--fields", "url"),
            "eyJ2IjozLCJxIjoiZGIxNmNlMTQ1OGRmYTgyMiIsImsiOlsxLFtudWxsXSwiZTNiMGM0NDI5OGZjMWMxNDlh"
            "ZmJmNGM4OTk2ZmI5MjQyN2FlNDFlNDY0OWI5MzRjYTQ5NTk5MWI3ODUyYjg1NSIsIjU4YzY2NTEzYzQzZjUw"
            "OGJhZGIzMTY1NjFjYzYzYjk4NmQzNTllOTMzNjE0NjNlOGY2ZTc0NDRmZjY1YzcxNzIiXX0",
            {"url": "https://example.com/b"},
            id="affected-urls",
        ),
        pytest.param(
            ("issues", "--category", "titles,headings,meta_descriptions", "--fields", "rule_id"),
            "eyJ2Ijo0LCJxIjoiYzc1Mjg0YTdhOGFmMTVmZCIsImsiOlsxLCI3ZDc4YTk4MTA5ZjI1MzNhIiwiNGJhNTFi"
            "YWY4NGUwYWUwZGE0NDNjYmY0Y2ViYzNlZjJhOWUwMmZhMjE4MzBjMjkxODc2ZGI2ZDBjZDJkNTkxOCJdfQ",
            {"rule_id": "h1-missing"},
            id="issues",
        ),
    ],
)
def test_continuing_an_id_only_cursor_binds_the_next_one_to_the_file(
    temp_workspace: TempWorkspace, command: tuple[str, ...], legacy: str, second: dict[str, str]
) -> None:
    # These first-window tokens predate file identity and require a fixed Crawl ID.
    crawl = create_crawl_at(temp_workspace, "2026-09-27T14:03:12+00:00", "k3f9")
    with CrawlWriter(crawl.path, FakeClock()) as writer:
        for name in ("a", "b", "c"):
            url = NormalizedUrl(f"https://example.com/{name}")
            writer.run(record_seed(url, is_internal=True, in_scope=True))
        for queued in writer.run(queued_batch(0, 0, 10, 10)):
            store_queued_response(writer, queued, "<p>Text</p>", STARTED_AT)
    other = copyfile(crawl.path, temp_workspace.root / "other.sqlite")

    continued = run_cli(*command, "--crawl", str(crawl.path), "--limit", "1", "--cursor", legacy)
    assert continued.exit_code == 0, continued.stderr
    assert continued.json()["items"] == [second]
    cursor = continued.json()["next_cursor"]
    assert cursor
    wrong = run_cli(*command, "--crawl", str(other), "--cursor", cursor)
    assert (wrong.exit_code, wrong.stdout) == (2, b"")
    [error] = wrong.errors()
    assert error["code"] == "invalid_cursor"


def test_query_commands_leave_the_crawl_unchanged(temp_workspace: TempWorkspace) -> None:
    crawl = crawl_store(temp_workspace, pages={"https://example.com/a": "<h1>A</h1>"})
    selection = ("--crawl", str(crawl))

    with closing(connect(crawl, read_only=True)) as connection:
        before = tuple(connection.iterdump())

        overview = run_cli("summary", *selection)
        assert overview.exit_code == 0, overview.stderr
        assert overview.json()["totals"]["pages"] == 2
        assert tuple(connection.iterdump()) == before

        pages = run_cli("pages", *selection, "--fields", "address")
        assert pages.exit_code == 0, pages.stderr
        assert pages.json()["items"] == [
            {"address": "https://example.com/"},
            {"address": "https://example.com/a"},
        ]
        assert tuple(connection.iterdump()) == before

        page = run_cli("page", "https://example.com/", *selection)
        assert page.exit_code == 0, page.stderr
        assert page.json()["url"] == "https://example.com/"
        assert tuple(connection.iterdump()) == before

        issues = run_cli("issues", *selection, "--fields", "rule_id,affected_count")
        assert issues.exit_code == 0, issues.stderr
        assert {"rule_id": "title-missing", "affected_count": 1} in issues.json()["items"]
        assert tuple(connection.iterdump()) == before

        affected = run_cli("issues", "title-missing", *selection)
        assert affected.exit_code == 0, affected.stderr
        assert affected.json()["items"] == [{"url": "https://example.com/a", "detail": None}]
        assert tuple(connection.iterdump()) == before

        sql = run_cli("sql", "SELECT 1", *selection)
        assert sql.exit_code == 0, sql.stderr
        assert sql.json()["rows"] == [[1]]
        assert tuple(connection.iterdump()) == before
