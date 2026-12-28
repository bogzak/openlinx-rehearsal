"""Check portable Crawl filenames against the actual SQLite files created by the Store."""

from dataclasses import replace
from pathlib import Path

import pytest

from openlinx.output.reporter import Collected
from openlinx.services.crawls import create_crawl
from tests.support.clock import FakeClock
from tests.support.crawls import STARTED_AT, current_workspace, new_crawl
from tests.support.randomness import scripted_choice
from tests.support.workspace import TempWorkspace


def _created_path(temp_workspace: TempWorkspace, seed: str) -> Path:
    request = replace(new_crawl(current_workspace(temp_workspace)), seeds=[seed])
    with create_crawl(
        request, FakeClock(start=STARTED_AT), Collected(), scripted_choice("k3f9")
    ) as file:
        assert file.path.is_file()
        return file.path


def test_an_international_host_has_a_portable_filename(temp_workspace: TempWorkspace) -> None:
    file = _created_path(temp_workspace, "https://bücher.example/a?token=hidden")
    assert file.name == "xn--bcher-kva.example-20260927-140312-k3f9.sqlite"


def test_ipv6_names_on_windows(temp_workspace: TempWorkspace) -> None:
    file = _created_path(temp_workspace, "http://[2001:db8::1]:8080/")
    assert file.name == "ipv6~2001-db8--1-20260927-140312-k3f9.sqlite"


@pytest.mark.parametrize("host", ["::ffff:127.0.0.1", "::ffff:7f00:1"])
def test_ipv4_mapped_ipv6_names_in_the_global_workspace(
    temp_workspace: TempWorkspace, host: str
) -> None:
    file = _created_path(temp_workspace, f"http://[{host}]:8080/")

    root = temp_workspace.home / ".openlinx" / "workspaces" / "ipv6~--ffff-127.0.0.1"
    assert file == root / "crawls" / "ipv6~--ffff-127.0.0.1-20260927-140312-k3f9.sqlite"


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("con.example", "host~con.example-f184a16e54af9f9f"),
        ("a" * 60 + ".example", "host~" + "a" * 40 + "-19dbfa489d12899a"),
    ],
)
def test_reserved_or_long_hosts_have_bounded_labels(
    temp_workspace: TempWorkspace, host: str, expected: str
) -> None:
    file = _created_path(temp_workspace, f"https://{host}/")
    assert file.name == f"{expected}-20260927-140312-k3f9.sqlite"
