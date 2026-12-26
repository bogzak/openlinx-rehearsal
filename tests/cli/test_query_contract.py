"""Verify the shared public contract of the Query Commands."""

from contextlib import closing
from shutil import copyfile

import pytest

from openlinx.store.connections import connect
from tests.support.cli import run_cli
from tests.support.crawl_store import crawl_store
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
