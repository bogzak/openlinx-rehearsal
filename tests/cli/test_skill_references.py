"""Check the SQL guidance an agent reads in the installed Skill."""

import re
from typing import Any

import pytest

from openlinx.services.schema_doc import parse_tables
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


def _assert_claim(text: str, pattern: str) -> None:
    # Start at the sentence boundary so "Do not trust" cannot match "Trust".
    sentences = re.split(r"(?<=[.!?])\s+|\n\n+", text.replace("`", ""))
    claims = [" ".join(s.removeprefix("- ").split()) for s in sentences]
    assert any(re.match(pattern, claim, re.IGNORECASE) for claim in claims), (pattern, claims)


def _schema() -> list[dict[str, Any]]:
    schema = run_cli("schema", "--limit", "1000", "--format", "json")
    assert schema.exit_code == 0, schema.stderr
    items: list[dict[str, Any]] = schema.json()["items"]
    return items


def test_every_index_is_documented(sql_reference: str) -> None:
    indexes = {table["name"]: table["indexes"] for table in parse_tables(sql_reference)}
    for table in _schema():
        name = table["name"]
        assert indexes[name] == table["indexes"], name
        if table["kind"] == "table":
            # An omitted notice and an explicit absence both parse as an empty list.
            section = _section(sql_reference, f"Table `{name}`")
            lines = {line.strip().removesuffix(".").lower() for line in section.splitlines()}
            assert ("no secondary index" in lines) == (not table["indexes"]), name


def test_every_reference_is_in_the_joins_section(sql_reference: str) -> None:
    expected = [
        f"{table['name']}.{column['name']} -> {column['references']}"
        for table in _schema()
        for column in table["columns"]
        if column["references"] is not None
    ]
    joins = _section(sql_reference, "Joins").replace("`", "")
    actual = [line.removeprefix("- ") for line in joins.splitlines() if line]
    assert sorted(actual) == sorted(expected)


def test_minimum_sqlite_version_is_stated(sql_reference: str) -> None:
    intro = sql_reference.partition("\n## ")[0]
    _assert_claim(
        intro,
        r"(?:Use |Requires? |You need )?(?:SQLite 3\.37(?: or (?:later|newer|higher)|\+)"
        r"|at least SQLite 3\.37\b)",
    )
    assert "STRICT" in intro


def test_sql_reference_limits_read_only_statements(sql_reference: str) -> None:
    intro = sql_reference.partition("\n## ")[0]
    _assert_claim(intro, r"linx sql (?:is|runs in) read[- ]only\b")
    _assert_claim(
        intro,
        r"(?:linx sql|It) (?:is read[- ]only and )?(?:accepts|allows|supports) only "
        r"(?:SELECT (?:and|or) WITH|WITH (?:and|or) SELECT)(?: statements)?\.",
    )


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


def test_link_query_uses_the_source_page_encoding(sql_reference: str) -> None:
    section = _section(sql_reference, "URL and address")
    _assert_claim(
        section,
        r"(?:Its|The|A Link's) query (?:uses|is (?:percent-)?encoded in) "
        r"the (?:source )?Page's encoding\b",
    )
    _assert_claim(
        section,
        r"(?:On|For) a windows-1251 Page, /й\?q=й (?:becomes|resolves to|→) /%D0%B9\?q=%E9\.",
    )


def test_pages_and_resources_section(sql_reference: str) -> None:
    section = _section(sql_reference, "Pages and Resources")
    names = set(re.findall(r"`([^`]+)`", section))
    assert {"pages", "urls", "image", "css", "javascript", "video", "audio", "media"} <= names


def _assert_issue_freshness(cost: str) -> None:
    _assert_claim(
        cost,
        r"(?:(?:Trust|Use|Rely on) them|(?:They|The results) are (?:current|valid|reliable)) "
        r"only (?:when|if) crawl\.state is (?:completed or stopped|stopped or completed)\.",
    )


def test_issue_freshness_check_distinguishes_opposite_advice() -> None:
    states = "crawl.state is completed or stopped."
    _assert_issue_freshness(f"They are current only if {states}")
    with pytest.raises(AssertionError):
        _assert_issue_freshness(f"Distrust them only when {states}")


def test_cost_of_queries_section(sql_reference: str) -> None:
    cost = _section(sql_reference, "Cost of queries")
    assert "`issues`" in cost
    assert "`affected_urls`" in cost
    _assert_issue_freshness(cost)
    _assert_claim(
        cost,
        r"(?:In (?:all )?other states,?|Otherwise,?) they (?:can|may) be "
        r"(?:empty or stale|stale or empty)\b",
    )
    _assert_claim(
        cost,
        r"(?:(?:Each|Every) call to|On (?:each|every) call,?) linx issues "
        r"(?:then )?(?:re)?runs (?:every|each) enabled Rule\b",
    )
    assert "`rules.reproduce_sql`" in cost
    _assert_claim(cost, r"(?:Poll|Use|Run) linx status\b")
    assert "`linx summary`" in cost
    _assert_claim(
        cost,
        r"(?:A filter or sort|Filtering or sorting) on a column "
        r"that no index (?:starts|begins) with scans the (?:whole|entire) table\b",
    )
    scan = r"(?:costs|takes|requires) (?:one|a single) scan"
    _assert_claim(cost, rf"(?:An aggregate|Aggregating) with GROUP BY (?:and|with) LIMIT {scan}\.")
    _assert_claim(
        cost,
        rf"Paging (?:through the results )?{scan} (?:per|for each) page\.|Each page {scan}\.",
    )
