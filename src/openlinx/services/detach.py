"""Hand a Crawl to a child process and wait for its committed run."""

import asyncio
import json
import os
import secrets
import stat
from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, BinaryIO, Literal, Protocol

import msgspec

from openlinx.aio import loop_factory
from openlinx.clock import Clock
from openlinx.file_open import open_file_no_follow
from openlinx.naming import COMMAND_NAME, PACKAGE_NAME
from openlinx.output.codes import CRAWL_BUSY, DETACH_FAILED, DETACH_UNCONFIRMED, JOB_MAY_END_CRAWL
from openlinx.output.crawl_hints import crawl_control_arguments
from openlinx.output.diagnostics import Diagnostic, OpenLinxError
from openlinx.services.detach_process import spawn_detached
from openlinx.store.claim import writer_claim_held
from openlinx.store.ids import crawl_path, is_crawl_id
from openlinx.store.records import CrawlFile, NewCrawl
from openlinx.store.run_launch import read_admitted_run, reserve_crawl_log

_HANDOVER = "OPENLINX_BACKGROUND_HANDOVER"
_PRIVATE_FLAG = "--_run-detached"
_POLL_SECONDS = 0.1
_START_WINDOW = 10.0
# Private child status. Public exit 5 also covers SQLite contention. The shared
# append-only log cannot identify which concurrent Resume emitted a diagnostic.
RESUME_LOCKED_EXIT = 75

type DetachedLeaf = Literal["crawl", "resume"]


class DetachedChild(msgspec.Struct, frozen=True, kw_only=True):
    crawl_id: str
    leaf: DetachedLeaf
    command_argv: tuple[str, ...]
    selected_path: str
    selected_identity: tuple[int, int] | None = None
    reserved_at: Annotated[datetime, msgspec.Meta(tz=True)] | None = None


class DetachedResult(msgspec.Struct, frozen=True, kw_only=True):
    crawl_id: str
    state: str | None
    run: int | None
    pid: int | None
    crawl_file: str
    log_file: str
    warnings: tuple[dict[str, Any], ...]
    hint: str


class Process(Protocol):
    @property
    def pid(self) -> int: ...

    def poll(self) -> int | None: ...


class Spawn(Protocol):
    def __call__(
        self, args: Sequence[str], environment: dict[str, str], cwd: Path, log: BinaryIO
    ) -> tuple[Process, bool]: ...


def read_handover(args: Sequence[str]) -> DetachedChild | None:
    if len(args) != 3 or args[0] not in ("crawl", "resume") or args[1] != _PRIVATE_FLAG:
        return None
    raw = os.environ.pop(_HANDOVER, None)
    if raw is None:
        return None
    child = msgspec.json.decode(raw, type=DetachedChild)
    if (
        child.leaf != args[0]
        or len(child.command_argv) < 2
        or child.command_argv[0] not in (COMMAND_NAME, PACKAGE_NAME)
        or not is_crawl_id(child.crawl_id)
        or child.crawl_id != args[2]
        or not Path(child.selected_path).is_absolute()
        or ((args[0] == "resume") != (child.selected_identity is not None))
        or ((args[0] == "crawl") != (child.reserved_at is not None))
    ):
        raise RuntimeError("The background Crawl handover does not match the entry point.")
    return child


def verify_reservation(request: NewCrawl, child: DetachedChild) -> None:
    # Recompute the destination from the validated arguments. A handover can
    # veto a changed Workspace, but never direct a write to an arbitrary path.
    expected = crawl_path(request.workspace.crawls_dir, child.crawl_id, request.file_label)
    if expected.resolve() != Path(child.selected_path):
        raise OpenLinxError(
            DETACH_FAILED,
            f"The Workspace changed while starting Crawl {child.crawl_id}.",
            hint="Choose the intended Workspace explicitly and start a new Crawl.",
        )


def detach_new_crawl(
    request: NewCrawl,
    clock: Clock,
    *,
    workspace_explicit: bool = False,
    spawn: Spawn = spawn_detached,
) -> DetachedResult:
    deadline = clock.monotonic() + _START_WINDOW
    reserved_at = clock.now()
    with reserve_crawl_log(request, reserved_at, secrets.choice) as (selected, log, stream):
        if workspace_explicit:
            selected = replace(selected, workspace_root=request.workspace.root)
        control_args = crawl_control_arguments(selected)
        return _launch(
            selected,
            log,
            stream,
            tuple(request.command_argv),
            request.cwd,
            clock,
            spawn,
            deadline=deadline,
            leaf="crawl",
            previous_run=0,
            control_args=control_args,
            reserved_at=reserved_at,
        )


def detach_resume(
    selected: CrawlFile,
    previous_run: int,
    command_argv: tuple[str, ...],
    cwd: Path,
    clock: Clock,
    *,
    spawn: Spawn = spawn_detached,
) -> DetachedResult:
    deadline = clock.monotonic() + _START_WINDOW
    control_args = crawl_control_arguments(selected)
    log = selected.log_path
    with _resume_log(selected, log) as stream:
        return _launch(
            selected,
            log,
            stream,
            command_argv,
            cwd,
            clock,
            spawn,
            deadline=deadline,
            leaf="resume",
            previous_run=previous_run,
            control_args=control_args,
        )


def _resume_log(selected: CrawlFile, log: Path) -> BinaryIO:
    # A path selection may itself be named <id>.log. Never give the child a
    # descriptor for that database, a redirected log or a different hard link.
    try:
        database = selected.path.stat()
        flags = os.O_WRONLY | os.O_APPEND
        try:
            previous = log.lstat()
        except FileNotFoundError:
            previous = None
            flags |= os.O_CREAT | os.O_EXCL
        if previous is not None and (
            not stat.S_ISREG(previous.st_mode) or os.path.samestat(database, previous)
        ):
            raise _unsafe_log(selected, log)

        fd = open_file_no_follow(log, flags)
        try:
            opened = os.fstat(fd)
            if (
                not stat.S_ISREG(opened.st_mode)
                or opened.st_nlink != 1
                or os.path.samestat(opened, database)
                or not os.path.samestat(opened, log.lstat())
                or (previous is not None and not os.path.samestat(opened, previous))
            ):
                raise _unsafe_log(selected, log)
            return os.fdopen(fd, "ab")
        except BaseException:
            os.close(fd)
            raise
    except OSError as error:
        raise _unsafe_log(selected, log) from error


def _unsafe_log(selected: CrawlFile, log: Path) -> OpenLinxError:
    return OpenLinxError(
        DETACH_FAILED,
        f"Cannot safely append to the log {log} for Crawl {selected.id}.",
        hint="Use a separate, writable log file without links or resume in the foreground.",
    )


def _launch(
    selected: CrawlFile,
    log: Path,
    stream: BinaryIO,
    command_argv: tuple[str, ...],
    cwd: Path,
    clock: Clock,
    spawn: Spawn,
    *,
    deadline: float,
    leaf: DetachedLeaf,
    previous_run: int,
    control_args: str,
    reserved_at: datetime | None = None,
) -> DetachedResult:
    identity = selected.identity
    handover = DetachedChild(
        crawl_id=selected.id,
        leaf=leaf,
        command_argv=command_argv,
        selected_path=str(identity.path if identity is not None else selected.path.resolve()),
        selected_identity=(identity.device, identity.inode) if identity is not None else None,
        reserved_at=reserved_at,
    )
    environment = {**os.environ, _HANDOVER: json.dumps(msgspec.to_builtins(handover))}
    try:
        process, job_may_end = spawn(
            ["-P", "-m", PACKAGE_NAME, leaf, _PRIVATE_FLAG, selected.id], environment, cwd, stream
        )
    except OSError as error:
        raise _detach_failed(selected, log) from error
    admitted = asyncio.run(
        _await_admission(selected, previous_run, process, clock, log, deadline),
        loop_factory=loop_factory,
    )
    warnings = []
    if admitted is None:
        warnings.append(
            Diagnostic.of(
                DETACH_UNCONFIRMED,
                f"Crawl {selected.id} did not confirm its background start in time.",
            ).to_json()
        )
    if job_may_end:
        warnings.append(
            Diagnostic.of(
                JOB_MAY_END_CRAWL,
                "A Windows job may end the background Crawl when the job closes.",
                hint="Start the Crawl from a normal terminal to keep it running.",
            ).to_json()
        )
    run, pid = admitted if admitted is not None else (previous_run + 1, None)
    return DetachedResult(
        crawl_id=selected.id,
        state="running" if admitted is not None else None,
        run=run,
        pid=pid,
        crawl_file=str(selected.path.absolute()),
        log_file=str(log.absolute()),
        warnings=tuple(warnings),
        hint=(
            f"Check with {COMMAND_NAME} status {control_args} "
            f"or stop with {COMMAND_NAME} stop {control_args}."
        ),
    )


async def _await_admission(
    selected: CrawlFile,
    previous_run: int,
    process: Process,
    clock: Clock,
    log: Path,
    deadline: float,
) -> tuple[int, int] | None:
    if clock.monotonic() > deadline:
        return None
    while True:
        # Observe exit before opening the snapshot. A child that commits and immediately
        # exits must still be confirmed by its persisted run.
        exit_code = process.poll()
        if previous_run and exit_code == RESUME_LOCKED_EXIT:
            raise writer_claim_held(selected)
        # A child may die during the last sleep. Check for a missing run even
        # if the parent woke late, but never confirm a run past the deadline.
        if exit_code is None and clock.monotonic() > deadline:
            return None
        try:
            row = read_admitted_run(selected, pid=process.pid, previous_run=previous_run)
        except OpenLinxError as error:
            # A busy snapshot cannot establish that an exited child left no run.
            if error.code != CRAWL_BUSY.code:
                raise
        else:
            if row is not None:
                return row if clock.monotonic() <= deadline else None
            if exit_code is not None:
                raise _detach_failed(selected, log)
        remaining = deadline - clock.monotonic()
        if remaining <= 0:
            return None
        await clock.sleep(min(remaining, _POLL_SECONDS))


def _detach_failed(selected: CrawlFile, log: Path) -> OpenLinxError:
    return OpenLinxError(
        DETACH_FAILED,
        f"The background process did not admit a run for Crawl {selected.id}.",
        hint=f"Check the log file at {log.absolute()}.",
    )
