"""Install the rendered Skill and report the outcome for each selected target."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from packaging.version import Version

from openlinx import __version__
from openlinx.naming import COMMAND_NAME, SKILL_NAME
from openlinx.output.codes import (
    SKILL_CLEANUP_FAILED,
    SKILL_INSTALL_INCOMPLETE,
    SKILL_WRITE_FAILED,
    USAGE_ERROR,
)
from openlinx.output.diagnostics import Diagnostic, OpenLinxError, Outcome
from openlinx.output.reporter import Reporter
from openlinx.skill.generate import render_skill
from openlinx.skill.locations import SkillTarget, check_install_path, skill_path
from openlinx.skill.write import inspect_destination, replace_skill


@dataclass(frozen=True, kw_only=True)
class InstallRequest:
    base: Path
    project: bool
    targets: tuple[SkillTarget, ...]
    force: bool = False
    require_missing: bool = False


def install_skill(
    request: InstallRequest, reporter: Reporter, *, commands: Sequence[dict[str, Any]]
) -> dict[str, Any] | Outcome:
    if request.require_missing and request.force:
        raise OpenLinxError(
            USAGE_ERROR,
            "--require-missing and --force cannot be used together.",
            hint="Choose one installation policy.",
            details={"options": ["--require-missing", "--force"]},
        )
    documents = render_skill(commands)
    rows = [_install_target(request, target, documents, reporter) for target in request.targets]
    result = {
        "skill": SKILL_NAME,
        "version": __version__,
        "files": sorted(documents),
        "targets": rows,
    }
    incomplete = [row["target"] for row in rows if row["status"] in ("failed", "skipped")]
    if incomplete:
        return Outcome(
            result,
            OpenLinxError(
                SKILL_INSTALL_INCOMPLETE,
                f"Skill installation was incomplete for {', '.join(incomplete)}.",
                details={"targets": incomplete},
            ),
        )
    return result


def _install_target(
    request: InstallRequest,
    target: SkillTarget,
    documents: Mapping[str, bytes],
    reporter: Reporter,
) -> dict[str, Any]:
    path = skill_path(request.base, target)
    row: dict[str, Any] = {
        "target": target.value,
        "scope": "project" if request.project else "user",
        "path": str(path),
        "previous_version": None,
    }
    try:
        check_install_path(path)
        destination = inspect_destination(path)
        if destination.version is not None:
            row["previous_version"] = str(destination.version)
        if request.require_missing and destination.directory is not None:
            raise FileExistsError(f"Skill destination is occupied: {path}")
        if destination.directory is not None and not request.force:
            if destination.version is None:
                return {**row, "status": "skipped", "reason": "not_generated"}
            if destination.version > Version(__version__):
                return {**row, "status": "skipped", "reason": "newer_installed"}
        cleanup = replace_skill(
            destination,
            documents,
            install=True,
            require_missing=request.require_missing,
        )
    except OSError as error:
        if request.require_missing and isinstance(error, FileExistsError):
            message = f"The Skill destination already exists at {path}."
            hint = "Review the existing entry. Keep --require-missing to avoid replacing it."
        elif request.require_missing:
            reason = error.strerror or str(error)
            message = f"Could not create the Skill without replacement at {path}. {reason}"
            hint = "Check the path and atomic rename support before using --require-missing."
        else:
            message = f"Could not write the Skill at {path}. {error}"
            hint = f"Check path permissions and rerun {COMMAND_NAME} skill install."
        return {
            **row,
            "status": "failed",
            "error": OpenLinxError(
                SKILL_WRITE_FAILED,
                message,
                hint=hint,
                details={"path": str(path)},
            ).diagnostic.to_json(),
        }
    if cleanup is not None:
        reporter.warn(
            Diagnostic.of(
                SKILL_CLEANUP_FAILED,
                f"The Skill was written at {path}, but staging cleanup failed. {cleanup.error}",
                hint=f"Review and manually remove the leftover staging folder at {cleanup.path}.",
                details={"path": str(cleanup.path), "target": target.value},
            )
        )
    return {**row, "status": "installed" if destination.directory is None else "updated"}
