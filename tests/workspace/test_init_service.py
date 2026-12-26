"""Verify Workspace initialization through the service API without the CLI."""

from openlinx.output.reporter import Collected
from openlinx.services.workspace import InitRequest, init_workspace
from tests.support.filesystem import file_symlink
from tests.support.workspace import TempWorkspace


def test_initialising_without_the_cli(temp_workspace: TempWorkspace) -> None:
    shop = temp_workspace.root / "shop"
    (shop / ".openlinx").mkdir(parents=True)
    blog = shop / "blog"
    data = blog / ".openlinx"
    reporter = Collected()
    request = InitRequest(cwd=temp_workspace.root, home=temp_workspace.home, workspace=blog)

    result = init_workspace(request, reporter)

    assert (
        result.created,
        [(warning.code, warning.details) for warning in reporter.warnings],
    ) == (
        [data, data / ".gitignore", data / "crawls", blog / "openlinx.toml"],
        [("workspace_nested", {"parent": str(shop)})],
    )


def test_init_keeps_an_existing_local_settings_link(temp_workspace: TempWorkspace) -> None:
    root = temp_workspace.root
    settings = root / "openlinx.toml"
    shared = root / "shared.toml"
    shared.write_bytes(b"[crawl]\nmax_urls = 17\n")
    file_symlink(settings, shared.name)
    request = InitRequest(cwd=root, home=temp_workspace.home, workspace=root)

    result = init_workspace(request, Collected())

    assert settings not in result.created
    assert settings.is_symlink()
    assert shared.read_bytes() == b"[crawl]\nmax_urls = 17\n"
