"""Check the SQL guidance an agent reads in the installed Skill."""

import re

import pytest

from tests.support.cli import run_cli
from tests.support.workspace import TempWorkspace


@pytest.fixture
def sql_reference(temp_workspace: TempWorkspace) -> str:
    result = run_cli("skill", "install", "--project", "--target", "codex")
    assert result.exit_code == 0, result.stderr
    path = temp_workspace.root / ".agents/skills/openlinx/references/sql-schema.md"
    return path.read_text(encoding="utf-8")


def _section(reference: str, title: str) -> str:
    return reference.split(f"\n## {title}\n", 1)[1].split("\n## ", 1)[0].strip()


def test_every_reference_is_in_the_joins_section(sql_reference: str) -> None:
    schema = run_cli("schema", "--limit", "1000", "--format", "json")
    assert schema.exit_code == 0, schema.stderr
    expected = [
        f"{table['name']}.{column['name']} -> {column['references']}"
        for table in schema.json()["items"]
        for column in table["columns"]
        if column["references"] is not None
    ]
    joins = _section(sql_reference, "Joins").replace("`", "")
    actual = [line.removeprefix("- ") for line in joins.splitlines() if line]
    assert sorted(actual) == sorted(expected)


def test_minimum_sqlite_version_is_stated(sql_reference: str) -> None:
    intro = sql_reference.partition("\n## ")[0]
    assert "SQLite 3.37 or later" in intro
    assert "STRICT" in intro


def test_sql_reference_limits_read_only_statements(sql_reference: str) -> None:
    intro = sql_reference.partition("\n## ")[0]
    assert "`linx sql`" in intro
    assert "read-only" in intro
    assert "only `SELECT` and `WITH`" in intro


def test_url_and_address_section(sql_reference: str) -> None:
    section = _section(sql_reference, "URL and address")
    assert {
        "urls.url",
        "pages.address",
        "pages.url_encoded_address",
        "url_path",
        "url_query",
        "linx page <url>",
    } <= set(re.findall(r"`([^`]+)`", section))


def test_pages_and_resources_section(sql_reference: str) -> None:
    section = _section(sql_reference, "Pages and Resources")
    names = set(re.findall(r"`([^`]+)`", section))
    assert {"pages", "urls", "image", "css", "javascript", "video", "audio", "media"} <= names


def test_cost_of_queries_section(sql_reference: str) -> None:
    cost = " ".join(_section(sql_reference, "Cost of queries").split())
    assert "`issues`" in cost
    assert "`affected_urls`" in cost
    assert "only when `crawl.state` is `completed` or `stopped`" in cost
    assert "empty or stale" in cost
    assert re.search(
        r"(?:Each|Every) call to `linx issues` (?:then )?reruns every enabled Rule", cost
    )
    assert "`rules.reproduce_sql`" in cost
    assert "Poll `linx status`" in cost
    assert "`linx summary`" in cost
    assert "scans the whole table" in cost
    assert re.search(r"`GROUP BY` and `LIMIT` (?:costs|takes) one scan", cost)
    assert "one scan per page" in cost
