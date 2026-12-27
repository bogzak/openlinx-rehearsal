"""Verify Crawl file creation within a Workspace."""

import errno
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from openlinx.output.diagnostics import OpenLinxError
from openlinx.output.reporter import Collected
from openlinx.services.crawls import create_crawl, create_crawl_with_admission
from openlinx.store.claim import claim_writer
from openlinx.store.records import CrawlFile
from openlinx.store.run_launch import reserve_crawl_log
from openlinx.workspace.discovery import resolve_workspace
from tests.support.cli import PROCESS_TIMEOUT, REPO_ROOT
from tests.support.clock import FakeClock
from tests.support.crawls import STARTED_AT, new_crawl, query
from tests.support.filesystem import before_open, file_symlink
from tests.support.permissions import unwritable_folder
from tests.support.processes import python_command
from tests.support.randomness import scripted_choice
from tests.support.workspace import TempWorkspace


def test_creation_refuses_and_preserves_a_replacement_opened_by_sqlite(
    temp_workspace: TempWorkspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace = resolve_workspace(
        cwd=temp_workspace.root, flag=temp_workspace.root, home=temp_workspace.home
    )
    destination = workspace.crawls_dir / "example.com-20260927-140312-k3f9.sqlite"
    original = destination.with_name("original.sqlite")
    foreign = temp_workspace.root / "foreign.sqlite"
    with closing(sqlite3.connect(foreign)) as connection, connection:
        connection.execute("CREATE TABLE retained (value TEXT)")
        connection.execute("INSERT INTO retained VALUES ('foreign data')")
    before = foreign.read_bytes()
    sqlite_connect = sqlite3.connect

    def replace_before_open(database: str, *, uri: bool, timeout: float) -> sqlite3.Connection:
        if not original.exists():
            destination.rename(original)
            foreign.rename(destination)
        return sqlite_connect(database, uri=uri, timeout=timeout)

    with monkeypatch.context() as system:
        system.setattr(sqlite3, "connect", replace_before_open)
        with (
            pytest.raises(OpenLinxError) as caught,
            create_crawl(
                replace(new_crawl(workspace), journal_setting="wal"),
                FakeClock(start=STARTED_AT),
                Collected(),
                scripted_choice("k3f9"),
            ),
        ):
            pass

    assert original.read_bytes() == b""
    assert (destination.is_file(), destination.read_bytes() if destination.exists() else None) == (
        True,
        before,
    )
    assert (caught.value.code, caught.value.diagnostic.details) == (
        "crawl_not_writable",
        {"file": str(destination)},
    )
    assert query(destination, "PRAGMA journal_mode") == [("delete",)]
    assert query(destination, "SELECT value FROM retained") == [("foreign data",)]


def test_creation_leaves_the_target_of_a_substituted_link_absent(
    temp_workspace: TempWorkspace,
) -> None:
    workspace = resolve_workspace(
        cwd=temp_workspace.root, flag=temp_workspace.root, home=temp_workspace.home
    )
    destination = workspace.crawls_dir / "example.com-20260927-140312-k3f9.sqlite"
    target = destination.with_name("unrelated")

    with (
        before_open(destination, lambda: file_symlink(destination, target.name)),
        create_crawl(
            new_crawl(workspace),
            FakeClock(start=STARTED_AT),
            Collected(),
            scripted_choice("k3f9m2p7"),
        ) as created,
    ):
        assert created.id == "20260927-140312-m2p7"

    assert destination.is_symlink()
    assert not target.exists()
    assert query(created.path, "SELECT id FROM crawl") == [("20260927-140312-m2p7",)]


def test_workspace_preparation_leaves_the_target_of_a_substituted_link_absent(
    temp_workspace: TempWorkspace,
) -> None:
    workspace = resolve_workspace(
        cwd=temp_workspace.root, flag=temp_workspace.root, home=temp_workspace.home
    )
    ignore = workspace.data_dir / ".gitignore"
    target = ignore.with_name("unrelated")

    with (
        before_open(ignore, lambda: file_symlink(ignore, target.name)),
        pytest.raises(OpenLinxError) as caught,
        create_crawl(new_crawl(workspace), FakeClock(start=STARTED_AT), Collected()),
    ):
        pass

    assert caught.value.code == "workspace_not_writable"
    assert ignore.is_symlink()
    assert not target.exists()


def test_log_reservation_leaves_the_target_of_a_substituted_link_absent(
    temp_workspace: TempWorkspace,
) -> None:
    workspace = resolve_workspace(
        cwd=temp_workspace.root, flag=temp_workspace.root, home=temp_workspace.home
    )
    log = workspace.crawls_dir / "20260927-140312-k3f9.log"
    target = log.with_name("unrelated")

    with (
        before_open(log, lambda: file_symlink(log, target.name)),
        reserve_crawl_log(new_crawl(workspace), STARTED_AT, scripted_choice("k3f9m2p7")) as (
            file,
            path,
            stream,
        ),
    ):
        assert file.id == "20260927-140312-m2p7"
        stream.write(b"output")

    assert log.is_symlink()
    assert not target.exists()
    assert path.read_bytes() == b"output"


def test_log_reservation_closes_the_descriptor_when_stream_open_fails(
    temp_workspace: TempWorkspace,
) -> None:
    workspace = resolve_workspace(
        cwd=temp_workspace.root, flag=temp_workspace.root, home=temp_workspace.home
    )
    log = workspace.crawls_dir / "20260927-140312-k3f9.log"
    observing = True
    descriptor: int | None = None

    def reject_stream(event: str, args: tuple[object, ...]) -> None:
        nonlocal descriptor
        if (
            observing
            and event == "open"
            and isinstance(opened := args[0], int)
            and log.is_file()
            and os.path.samestat(os.fstat(opened), log.stat())
        ):
            descriptor = opened
            raise OSError(errno.EMFILE, "Cannot wrap the log descriptor")

    sys.addaudithook(reject_stream)
    try:
        with (
            pytest.raises(OpenLinxError) as caught,
            reserve_crawl_log(new_crawl(workspace), STARTED_AT, scripted_choice("k3f9")),
        ):
            pass
    finally:
        observing = False

    assert caught.value.code == "workspace_not_writable"
    assert isinstance(cause := caught.value.__cause__, OSError)
    assert cause.errno == errno.EMFILE
    assert descriptor is not None
    try:
        os.fstat(descriptor)
    except OSError as error:
        descriptor_errno = error.errno
    else:
        os.close(descriptor)
        descriptor_errno = None
    assert descriptor_errno == errno.EBADF


@pytest.mark.parametrize("suffix", ["-journal", "-wal", "-shm"])
def test_creation_preserves_an_existing_sqlite_sidecar(
    temp_workspace: TempWorkspace, suffix: str
) -> None:
    workspace = resolve_workspace(
        cwd=temp_workspace.root, flag=temp_workspace.root, home=temp_workspace.home
    )
    workspace.crawls_dir.mkdir(parents=True)
    file = workspace.crawls_dir / "example.com-20260927-140312-k3f9.sqlite"
    sidecar = file.with_name(file.name + suffix)
    sidecar.write_bytes(b"belongs to a prior file")

    with (
        pytest.raises(OpenLinxError) as caught,
        create_crawl(
            new_crawl(workspace), FakeClock(start=STARTED_AT), Collected(), scripted_choice("k3f9")
        ),
    ):
        pass

    assert (caught.value.code, caught.value.diagnostic.details) == (
        "crawl_not_writable",
        {"file": str(file)},
    )
    assert not file.exists()
    assert sidecar.read_bytes() == b"belongs to a prior file"


def test_location_of_a_crawl_file(temp_workspace: TempWorkspace) -> None:
    shop = temp_workspace.root / "shop"
    (shop / ".openlinx" / "crawls").mkdir(parents=True)
    workspace = resolve_workspace(cwd=shop, flag=None, home=temp_workspace.home)

    with create_crawl(
        replace(new_crawl(workspace), seeds=["https://Shop.Example.com:8443/catalog?q=1"]),
        FakeClock(start=STARTED_AT),
        Collected(),
        scripted_choice("k3f9"),
    ) as file:
        expected = shop / ".openlinx" / "crawls" / "shop.example.com-20260927-140312-k3f9.sqlite"
        assert file.id == "20260927-140312-k3f9"
        assert file.path == expected
        assert expected.is_file()


def test_first_crawl_in_the_global_workspace(temp_workspace: TempWorkspace) -> None:
    workspace = resolve_workspace(cwd=temp_workspace.root, flag=None, home=temp_workspace.home)

    with create_crawl(
        new_crawl(workspace), FakeClock(start=STARTED_AT), Collected(), scripted_choice("k3f9")
    ):
        pass

    data = temp_workspace.home / ".openlinx"
    site = data / "workspaces" / "example.com"
    assert (site / "crawls" / "example.com-20260927-140312-k3f9.sqlite").is_file()
    assert (data / ".gitignore").is_file()
    assert (site / ".gitignore").is_file()
    assert not (site / "openlinx.toml").exists()


def test_no_settings_file_is_created_by_storing_a_crawl(temp_workspace: TempWorkspace) -> None:
    shop = temp_workspace.root / "shop"
    (shop / ".openlinx").mkdir(parents=True)
    workspace = resolve_workspace(cwd=shop, flag=None, home=temp_workspace.home)

    with create_crawl(
        new_crawl(workspace), FakeClock(start=STARTED_AT), Collected(), scripted_choice("k3f9")
    ):
        pass

    assert not (shop / "openlinx.toml").exists()


def test_unwritable_data_folder(temp_workspace: TempWorkspace) -> None:
    data = temp_workspace.home / ".openlinx"
    data.write_text("not a folder", encoding="utf-8")
    workspace = resolve_workspace(cwd=temp_workspace.root, flag=None, home=temp_workspace.home)

    with (
        pytest.raises(OpenLinxError) as raised,
        create_crawl(new_crawl(workspace), FakeClock(), Collected()),
    ):
        pass

    assert (raised.value.code, raised.value.diagnostic.details["path"].startswith(str(data))) == (
        "workspace_not_writable",
        True,
    )


def test_a_taken_id_is_drawn_again(temp_workspace: TempWorkspace) -> None:
    crawls = temp_workspace.home / ".openlinx" / "crawls"
    crawls.mkdir(parents=True)
    (crawls / "20260927-140312-k3f9.sqlite").touch()
    workspace = resolve_workspace(cwd=temp_workspace.root, flag=None, home=temp_workspace.home)
    clock = FakeClock(start=datetime(2026, 9, 27, 14, 3, 12, 900000, tzinfo=UTC))

    with create_crawl(
        new_crawl(workspace), clock, Collected(), scripted_choice("k3f9m2p7")
    ) as crawl:
        pass

    assert crawl.id == "20260927-140312-m2p7"


def test_an_id_with_a_writer_claim_file_is_drawn_again(temp_workspace: TempWorkspace) -> None:
    workspace = resolve_workspace(cwd=temp_workspace.root, flag=None, home=temp_workspace.home)
    workspace.crawls_dir.mkdir(parents=True)
    lock = workspace.crawls_dir / "20260927-140312-k3f9.lock"
    lock.write_bytes(b"reserved")
    clock = FakeClock(start=datetime(2026, 9, 27, 14, 3, 12, 900000, tzinfo=UTC))

    with create_crawl(
        new_crawl(workspace), clock, Collected(), scripted_choice("k3f9m2p7")
    ) as crawl:
        pass

    assert (crawl.id, lock.read_bytes(), lock.with_suffix(".sqlite").exists()) == (
        "20260927-140312-m2p7",
        b"reserved",
        False,
    )


def test_a_reserved_id_is_drawn_again(temp_workspace: TempWorkspace) -> None:
    workspace = resolve_workspace(cwd=temp_workspace.root, flag=None, home=temp_workspace.home)
    workspace.crawls_dir.mkdir(parents=True)
    (workspace.crawls_dir / "20260927-140312-k3f9.log").touch()
    clock = FakeClock(start=STARTED_AT)

    with create_crawl(
        new_crawl(workspace), clock, Collected(), scripted_choice("k3f9m2p7")
    ) as crawl:
        assert crawl.id == "20260927-140312-m2p7"

    assert not (workspace.crawls_dir / "20260927-140312-k3f9.sqlite").exists()


@pytest.mark.parametrize("suffix", [".log", ".lock"])
def test_reservation_reports_an_inaccessible_entry_in_another_site(
    temp_workspace: TempWorkspace, monkeypatch: pytest.MonkeyPatch, suffix: str
) -> None:
    workspace = resolve_workspace(cwd=temp_workspace.root, flag=None, home=temp_workspace.home)
    other = workspace.data_dir / "workspaces" / "other" / "crawls"
    other.mkdir(parents=True)
    entry = other / f"20260927-140312-k3f9{suffix}"
    entry.touch()
    lstat = os.lstat

    def denied(path: Any, *args: Any, **kwargs: Any) -> os.stat_result:
        if path == entry or path == str(entry):
            raise PermissionError(errno.EACCES, "Permission denied", path)
        return lstat(path, *args, **kwargs)

    with monkeypatch.context() as system:
        system.setattr(os, "lstat", denied)
        with (
            pytest.raises(OpenLinxError) as raised,
            reserve_crawl_log(new_crawl(workspace), STARTED_AT, scripted_choice("k3f9")),
        ):
            pytest.fail("reserved an id without checking the other site")

    assert (raised.value.code, raised.value.diagnostic.details) == (
        "workspace_not_writable",
        {"path": str(entry), "error": "EACCES"},
    )
    assert not (workspace.crawls_dir / "20260927-140312-k3f9.lock").exists()


def test_two_sites_draw_the_same_id(temp_workspace: TempWorkspace) -> None:
    workspace = resolve_workspace(cwd=temp_workspace.root, flag=None, home=temp_workspace.home)
    first = replace(new_crawl(workspace), seeds=["https://one.example/"])
    second = replace(new_crawl(workspace), seeds=["https://two.example/"])
    clock = FakeClock(start=STARTED_AT)
    with (
        create_crawl(first, clock, Collected(), scripted_choice("k3f9")) as one,
        create_crawl(second, clock, Collected(), scripted_choice("k3f9m2p7")) as two,
    ):
        assert one.id == "20260927-140312-k3f9"
        assert two.id == "20260927-140312-m2p7"
        assert one.path.parent != two.path.parent


def test_a_site_reservation_precedes_the_file(temp_workspace: TempWorkspace) -> None:
    workspace = resolve_workspace(cwd=temp_workspace.root, flag=None, home=temp_workspace.home)
    request = new_crawl(workspace)
    other = replace(request, seeds=["https://two.example/"])
    with (
        reserve_crawl_log(request, STARTED_AT, scripted_choice("k3f9")) as (reserved, log, _),
        reserve_crawl_log(other, STARTED_AT, scripted_choice("k3f9m2p7")) as (second, _, _),
    ):
        assert log.is_file()
        assert reserved.id == "20260927-140312-k3f9"
        assert not reserved.path.exists()
        assert second.id == "20260927-140312-m2p7"


@pytest.mark.parametrize(
    "name",
    ["spring-20260927-140312-k3f9.sqlite", "20260927-140312-k3f9.log", "20260927-140312-k3f9.lock"],
)
def test_a_dangling_link_keeps_the_id_taken(temp_workspace: TempWorkspace, name: str) -> None:
    workspace = resolve_workspace(cwd=temp_workspace.root, flag=None, home=temp_workspace.home)
    other = workspace.data_dir / "workspaces" / "other" / "crawls"
    other.mkdir(parents=True)
    file_symlink(other / name, "missing")

    with create_crawl(
        new_crawl(workspace), FakeClock(start=STARTED_AT), Collected(), scripted_choice("k3f9m2p7")
    ) as crawl:
        assert crawl.id == "20260927-140312-m2p7"
    assert (other / name).is_symlink()
    assert not (other / "missing").exists()


def test_a_label_cannot_reuse_an_id(temp_workspace: TempWorkspace) -> None:
    workspace = resolve_workspace(
        cwd=temp_workspace.root, flag=temp_workspace.root, home=temp_workspace.home
    )
    workspace.crawls_dir.mkdir(parents=True)
    file = workspace.crawls_dir / "spring-20260927-140312-k3f9.sqlite"
    file.write_bytes(b"untouched")

    with create_crawl(
        new_crawl(workspace), FakeClock(start=STARTED_AT), Collected(), scripted_choice("k3f9m2p7")
    ) as crawl:
        assert crawl.id == "20260927-140312-m2p7"
    assert file.read_bytes() == b"untouched"


def test_a_chosen_id_is_created_once(temp_workspace: TempWorkspace) -> None:
    workspace = resolve_workspace(cwd=temp_workspace.root, flag=None, home=temp_workspace.home)
    request = new_crawl(workspace)
    clock = FakeClock(start=STARTED_AT)
    chosen = "20260927-140312-bbbb"

    with create_crawl_with_admission(request, clock, chosen_id=chosen, reserved_at=STARTED_AT) as (
        file,
        _,
        _,
    ):
        assert file.id == chosen

    with (
        pytest.raises(OpenLinxError) as raised,
        create_crawl_with_admission(request, clock, chosen_id=chosen, reserved_at=STARTED_AT),
    ):
        pytest.fail("the chosen id was created twice")
    assert (raised.value.code, raised.value.exit_code) == ("crawl_id_taken", 5)
    assert query(file.path, "SELECT id, detached FROM crawl_runs") == [(1, 1)]


_CREATE_WITH_COLLIDING_ID = """
import sys
from pathlib import Path

from openlinx.output.reporter import Collected
from openlinx.services.crawls import create_crawl
from openlinx.workspace.discovery import resolve_workspace
from tests.support.clock import FakeClock
from tests.support.crawls import STARTED_AT, new_crawl
from tests.support.randomness import scripted_choice

workspace = resolve_workspace(cwd=Path(sys.argv[1]), home=Path(sys.argv[2]), flag=None)
with create_crawl(
    new_crawl(workspace), FakeClock(start=STARTED_AT), Collected(), scripted_choice("k3f9m2p7")
) as crawl:
    print(crawl.id)
"""


@pytest.mark.slow
def test_an_id_claimed_before_its_sqlite_file_exists_is_drawn_again(
    temp_workspace: TempWorkspace,
) -> None:
    workspace = resolve_workspace(cwd=temp_workspace.root, flag=None, home=temp_workspace.home)
    workspace.crawls_dir.mkdir(parents=True)
    held = CrawlFile(
        id="20260927-140312-k3f9", path=workspace.crawls_dir / "20260927-140312-k3f9.sqlite"
    )
    command = python_command(
        "-c", _CREATE_WITH_COLLIDING_ID, str(temp_workspace.root), str(temp_workspace.home)
    )

    with claim_writer(held):
        created = subprocess.run(
            command.argv,
            cwd=REPO_ROOT,
            env=command.env,
            capture_output=True,
            text=True,
            timeout=PROCESS_TIMEOUT,
            check=False,
        )

    assert (created.returncode, created.stdout) == (0, "20260927-140312-m2p7\n"), created.stderr


@pytest.mark.skipif(
    sys.implementation.name != "cpython"
    or sys.version_info[:2] != (3, 12)
    or sys.platform == "win32",
    reason="CPython 3.12 POSIX resolves symlink chains recursively",
)
def test_writer_claim_propagates_recursion_error_from_an_acyclic_symlink_chain(
    tmp_path: Path,
) -> None:
    target = tmp_path / "target.sqlite"
    target.touch()
    for index in range(sys.getrecursionlimit()):
        link = tmp_path / f"link-{index}.sqlite"
        link.symlink_to(target.name)
        target = link
    crawl = CrawlFile(id="20260927-140312-k3f9", path=target)

    active_error = OSError(errno.ELOOP, "An unrelated symlink loop")
    try:
        raise active_error
    except OSError:
        with pytest.raises(RecursionError) as caught, claim_writer(crawl):
            pytest.fail("The writer claim was acquired despite the resolution failure")

        assert caught.value.__context__ is active_error


def test_writer_claim_propagates_an_unrelated_symlink_loop_from_its_body(tmp_path: Path) -> None:
    crawl = CrawlFile(id="20260927-140312-k3f9", path=tmp_path / "20260927-140312-k3f9.sqlite")
    failure = RuntimeError("Owner failed")
    # Match the implicit chain that Path.resolve creates on Python 3.12.
    failure.__context__ = OSError(errno.ELOOP, "An unrelated symlink loop")

    with pytest.raises(RuntimeError) as caught, claim_writer(crawl):
        raise failure

    assert caught.value is failure


def test_unwritable_crawls_folder(temp_workspace: TempWorkspace) -> None:
    crawls = temp_workspace.root / "shop" / ".openlinx" / "crawls"
    crawls.mkdir(parents=True)
    workspace = resolve_workspace(cwd=crawls.parent.parent, flag=None, home=temp_workspace.home)

    with (
        unwritable_folder(crawls),
        pytest.raises(OpenLinxError) as raised,
        create_crawl(new_crawl(workspace), FakeClock(), Collected()),
    ):
        pass

    assert (raised.value.code, raised.value.diagnostic.details["path"].startswith(str(crawls))) == (
        "workspace_not_writable",
        True,
    )


@pytest.mark.parametrize(
    "relative",
    [
        "crawls/20260927-140312-k3f9.lock",
        "workspaces/example.com/crawls/20260927-140312-k3f9.lock",
        "workspaces/example.com/crawls/20260927-140312-k3f9.log",
        "workspaces/example.com/crawls/example.com-20260927-140312-k3f9.sqlite",
    ],
)
def test_replacing_the_crawls_folder_cannot_redirect_a_new_crawl(
    temp_workspace: TempWorkspace, relative: str
) -> None:
    workspace = resolve_workspace(cwd=temp_workspace.root, flag=None, home=temp_workspace.home)
    destination = workspace.data_dir / relative
    folder = destination.parent

    def redirect() -> None:
        folder.rename(folder.with_name("old"))
        file_symlink(folder, str(temp_workspace.root), directory=True)

    request = new_crawl(workspace)
    choice = scripted_choice("k3f9")
    reservation = (
        reserve_crawl_log(request, STARTED_AT, choice)
        if destination.suffix == ".log"
        else create_crawl(request, FakeClock(start=STARTED_AT), Collected(), choice)
    )
    with before_open(destination, redirect), pytest.raises(OpenLinxError) as raised, reservation:
        pytest.fail("A managed Crawl followed a replaced directory.")

    assert raised.value.code == "workspace_not_writable"
    assert list(temp_workspace.root.iterdir()) == []
