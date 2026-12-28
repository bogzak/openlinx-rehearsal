"""Verify CLI output formats."""

import re
from pathlib import Path

from tests.support.cli import run_cli
from tests.support.crawl_store import crawl_store
from tests.support.workspace import TempWorkspace


def test_unsupported_format_is_an_invalid_value_whose_hint_lists_the_formats() -> None:
    result = run_cli("commands", "--format", "jsonl")
    error = result.stderr_json_lines()[-1]

    assert (result.exit_code, error["code"], "json" in error["hint"], "table" in error["hint"]) == (
        2,
        "invalid_value",
        True,
        True,
    )


def test_table_for_people(shop: Path) -> None:
    stdout = run_cli("init", "--format", "table").stdout

    assert (b"data_dir" in stdout, stdout.startswith(b"{")) == (True, False)


def test_table_shows_all_page_fields_in_schema_order(temp_workspace: TempWorkspace) -> None:
    crawl = crawl_store(temp_workspace, pages={"https://example.com/a": "<title>Article</title>"})
    schema = run_cli("schema", "pages")
    assert schema.exit_code == 0, schema.stderr
    (table,) = schema.json()["items"]
    fields = [column["name"] for column in table["columns"]]

    result = run_cli("pages", "--crawl", str(crawl), "--fields", "all", "--format", "table")

    assert result.exit_code == 0, result.stderr
    output = result.stdout.decode()
    assert [word for word in output.split() if word in fields] == fields * 2
    assert re.findall(r"\baddress\b\W+(https://\S+)", output) == [
        "https://example.com/",
        "https://example.com/a",
    ]


def test_unknown_format(shop: Path) -> None:
    result = run_cli("init", "--format", "xml")

    assert (result.exit_code, result.stderr_json_lines()[-1]["code"]) == (2, "invalid_value")


def test_errors_stay_json(temp_workspace: TempWorkspace) -> None:
    (temp_workspace.root / "notes.txt").write_bytes(b"")
    site = temp_workspace.root / "notes.txt" / "site"

    result = run_cli("init", "--format", "table", "--workspace", str(site))

    assert result.stderr_json_lines()[-1]["code"] == "workspace_not_writable"


def test_documents_have_no_json_lines(shop: Path) -> None:
    result = run_cli("init", "--format", "jsonl")

    assert (result.exit_code, result.stderr_json_lines()[-1]["code"]) == (2, "invalid_value")


def test_an_unknown_format_hint_lists_the_command_formats(shop: Path) -> None:
    error = run_cli("init", "--format", "xml").stderr_json_lines()[-1]

    assert error["hint"] == "Use --format with one of: json, table."
    assert error["details"]["accepted"] == ["json", "table"]
    assert "jsonl" not in error["message"]
