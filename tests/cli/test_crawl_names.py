"""Follow named Crawls from CLI flags to the selected SQLite file."""

from pathlib import Path

import pytest

from tests.fixture_site.plugin import StartSite
from tests.fixture_site.routes import Page, Site
from tests.support.cli import run_cli
from tests.support.crawls import query
from tests.support.workspace import TempWorkspace


@pytest.mark.parametrize("name", ["../copy", "", "a..b", "site.", "a" * 65, "nul.test", "abc:def"])
def test_a_name_cannot_escape_the_workspace(temp_workspace: TempWorkspace, name: str) -> None:
    result = run_cli("crawl", "https://example.com/", "--crawl-name", name)
    (error,) = result.errors()
    assert (result.exit_code, error["code"]) == (2, "invalid_value")
    assert "--crawl-name" in error["message"]
    assert not (temp_workspace.home / ".openlinx").exists()


def test_a_local_crawl_uses_the_supplied_label(shop: Path, fixture_site: StartSite) -> None:
    site = fixture_site(Site({"/": Page(body="<p>Shop</p>")}))
    (shop / "openlinx.toml").write_text("", encoding="utf-8")
    result = run_cli("crawl", site.url("/"), "--in-process", "--crawl-name", "spring")
    assert result.exit_code == 0, result.stderr
    crawl_id = result.json()["crawl_id"]
    file = shop / ".openlinx" / "crawls" / f"spring-{crawl_id}.sqlite"
    assert result.json()["crawl_file"] == str(file)
    assert query(file, "SELECT id FROM crawl") == [(crawl_id,)]
    assert run_cli("status", "--crawl", crawl_id).json()["crawl_id"] == crawl_id
