"""Compare the release commands installed by the CLI with the human-facing examples."""

import os
import re
from pathlib import Path
from zipfile import ZipFile

from tests.support.cli import run_cli, run_cli_process
from tests.support.workspace import TempWorkspace


def _install_section(root: Path, version: str) -> str:
    skill = (root / ".agents/skills/openlinx/SKILL.md").read_text(encoding="utf-8")
    assert f'  version: "{version}"' in skill.split("---\n", 2)[1].splitlines()
    return skill.split("\n## Install\n", 1)[1].split("\n## ", 1)[0]


def test_only_the_agent_passes_unattended_options_to_the_tagged_scripts(
    temp_workspace: TempWorkspace,
) -> None:
    result = run_cli("skill", "install", "--target", "codex", "--project")
    assert result.exit_code == 0, result.stderr
    section = _install_section(temp_workspace.root, "0.1.0rc1")
    guide = (Path(__file__).resolve().parents[2] / "docs/installation.md").read_text(
        encoding="utf-8"
    )
    release = "https://github.com/openlinx/openlinx/releases/download/v0.1.0rc1"
    examples = re.findall(r"^`{3}[^\n]*\n(.*?)\n`{3}$", guide, re.M | re.S)
    downloads = [example for example in examples if "/releases/download/" in example]
    for example in downloads:
        assert not re.search(r"(?:^|\s)-{1,2}(?:y(?:es)?|no-?skill)\b", example, re.I)
    (shell,) = [line for line in downloads if line.startswith("(s=$(curl ")]
    (powershell,) = [line for line in downloads if line.startswith("& { ")]
    assert f"{release}/install.sh" in shell
    assert f"{release}/install.ps1" in powershell
    assert shell.removesuffix(")") + " --yes --no-skill)" in section.splitlines()
    assert powershell.removesuffix(" }") + " -Yes -NoSkill }" in section.splitlines()


def test_another_wheel_stamps_its_version_on_all_three_install_commands(
    temp_workspace: TempWorkspace, newer_wheel: tuple[Path, str]
) -> None:
    wheel, version = newer_wheel
    # Use this wheel's package and distribution metadata with the locked dependencies.
    packages = temp_workspace.home / "packages"
    with ZipFile(wheel) as archive:
        archive.extractall(packages)
    result = run_cli_process(
        "skill",
        "install",
        "--target",
        "codex",
        "--project",
        env={**os.environ, "PYTHONPATH": str(packages)},
    )
    assert result.exit_code == 0, result.stderr
    section = _install_section(temp_workspace.root, version)
    assert f'uv tool install --python 3.14 "openlinx=={version}"' in section.splitlines()
    for script in ("install.sh", "install.ps1"):
        assert (
            f"https://github.com/openlinx/openlinx/releases/download/v{version}/{script}" in section
        )
    assert "0.1.0rc1" not in section
