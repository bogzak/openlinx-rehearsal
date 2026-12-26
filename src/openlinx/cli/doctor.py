"""Adapt the Doctor checks to the CLI report."""

from pathlib import Path
from typing import Annotated, Any

import typer

from openlinx.cli.click_compat import ParameterSource
from openlinx.cli.meta import Example, command_meta
from openlinx.cli.options import GLOBAL, WorkspaceNameOpt, WorkspaceOpt
from openlinx.cli.runner import Invocation
from openlinx.naming import COMMAND_NAME
from openlinx.output.diagnostics import Outcome
from openlinx.output.writer import Format


def _check_rows(report: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {field: check[field] for field in ("id", "status", "message", "hint")}
        for check in report["checks"]
    ]


@command_meta(
    output="document",
    formats=[Format.JSON, Format.TABLE],
    examples=[Example(f"{COMMAND_NAME} doctor --format table", "Read the diagnostic checks.")],
    table_rows=_check_rows,
)
def doctor(
    ctx: typer.Context,
    workspace_dir: WorkspaceOpt = None,
    workspace_name: WorkspaceNameOpt = None,
    url: Annotated[str, typer.Option("--url", help="HTTP or HTTPS target for network checks.")] = (
        "https://example.com/"
    ),
    output_format: Annotated[
        Format, typer.Option("--format", metavar="<json|table>", help="Output format."), GLOBAL
    ] = Format.JSON,
) -> dict[str, Any] | Outcome:
    """Check the local installation and diagnose Crawl setup."""
    from openlinx.services.doctor import run_doctor

    invocation: Invocation = ctx.obj
    return run_doctor(
        url,
        url_explicit=ctx.get_parameter_source("url") is ParameterSource.COMMANDLINE,
        cwd=Path.cwd(),
        home=Path.home(),
        workspace=workspace_dir,
        workspace_name=workspace_name,
        tables=invocation.settings_tables,
    )
