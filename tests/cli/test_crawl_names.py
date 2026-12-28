"""Follow named Crawls from CLI flags to the selected SQLite file."""

from pathlib import Path

import pytest

from tests.fixture_site.plugin import StartSite
from tests.fixture_site.routes import Page, Site
from tests.support.cli import run_cli
from tests.support.crawls import query
from tests.support.filesystem import file_symlink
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


def test_initialise_a_named_workspace_without_a_seed(temp_workspace: TempWorkspace) -> None:
    root = temp_workspace.home / ".openlinx" / "workspaces" / "shop"
    first = run_cli("init", "--workspace-name", "shop")
    assert first.exit_code == 0, first.stderr
    assert first.json()["workspace"] == str(root)
    assert (root / "crawls").is_dir()
    assert (root / "openlinx.toml").is_file()
    second = run_cli("init", "--workspace-name", "shop")
    assert second.exit_code == 0, second.stderr
    assert second.json()["created"] == []
    assert second.json()["settings_file"] == str(root / "openlinx.toml")


def test_missing_named_workspace_on_read(temp_workspace: TempWorkspace) -> None:
    result = run_cli("status", "--workspace-name", "shop")
    assert (result.exit_code, result.errors()[0]["code"]) == (4, "workspace_not_found")
    assert not (temp_workspace.home / ".openlinx").exists()


def test_a_path_and_a_name_conflict(temp_workspace: TempWorkspace) -> None:
    result = run_cli("init", "--workspace", "there", "--workspace-name", "shop")
    assert (result.exit_code, result.errors()[0]["code"]) == (2, "option_conflict")
    assert not (temp_workspace.root / "there").exists()
    assert not (temp_workspace.home / ".openlinx").exists()


@pytest.mark.parametrize("name", ["con.example", "lpt9", "aux", "../folder", "", "a/B"])
def test_reserved_device_names_on_windows(temp_workspace: TempWorkspace, name: str) -> None:
    result = run_cli("init", "--workspace-name", name)
    (error,) = result.errors()
    assert (result.exit_code, error["code"]) == (2, "invalid_value")
    assert "--workspace-name" in error["message"]
    assert not (temp_workspace.home / ".openlinx").exists()


def test_a_supplied_label_keeps_the_id(
    temp_workspace: TempWorkspace, fixture_site: StartSite
) -> None:
    site = fixture_site(Site({"/": Page(body="<p>New</p>")}))
    (temp_workspace.root / "openlinx.toml").write_text("[crawl]\nmax_urls = -2\n", encoding="utf-8")
    result = run_cli(
        "crawl", site.url("/"), "--workspace-name", "shop", "--crawl-name", "spring", "--in-process"
    )
    assert result.exit_code == 0, result.stderr
    crawl_id = result.json()["crawl_id"]
    root = temp_workspace.home / ".openlinx" / "workspaces" / "shop"
    file = root / "crawls" / f"spring-{crawl_id}.sqlite"
    assert result.json()["crawl_file"] == str(file)
    assert query(file, "SELECT id FROM crawl") == [(crawl_id,)]
    for args in (("--workspace-name", "shop"), ("--workspace", str(root))):
        status = run_cli("status", *args, "--crawl", crawl_id)
        assert status.exit_code == 0, status.stderr
        assert status.json()["crawl_id"] == crawl_id
    assert not (temp_workspace.root / ".openlinx").exists()


def test_a_linked_site_cannot_redirect_a_write(temp_workspace: TempWorkspace) -> None:
    sites = temp_workspace.home / ".openlinx" / "workspaces"
    sites.mkdir(parents=True)
    file_symlink(sites / "shop.example.com", str(temp_workspace.root))
    result = run_cli("crawl", "https://shop.example.com/", "--crawl-name", "spring")
    assert (result.exit_code, result.errors()[0]["code"]) == (7, "workspace_not_writable")
    assert list(temp_workspace.root.iterdir()) == []


def test_an_invalid_label_is_reported_before_settings(temp_workspace: TempWorkspace) -> None:
    settings = temp_workspace.root / "openlinx.toml"
    settings.write_text("[crawl]\nmax_urls = -2\n", encoding="utf-8")
    result = run_cli("crawl", "https://example.com/", "--crawl-name", "../copy")
    [error] = result.errors()
    assert (result.exit_code, error["code"]) == (2, "invalid_value")
    assert "--crawl-name" in error["message"]
    assert not (temp_workspace.root / ".openlinx").exists()


def test_an_invalid_ipv6_prefix_is_not_a_crawl(temp_workspace: TempWorkspace) -> None:
    folder = temp_workspace.home / ".openlinx" / "crawls"
    folder.mkdir(parents=True)
    (folder / "ipv6~ab-20260927-110000-bbbb.sqlite").write_bytes(b"other file")
    result = run_cli("status")
    [error] = result.errors()
    assert (result.exit_code, error["code"]) == (4, "no_crawls")
