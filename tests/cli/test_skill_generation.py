"""Check the files agents receive from a user installation of the Skill."""

from pathlib import Path

import pytest
import yaml

from openlinx.skill.stamp import read_stamp
from tests.support.cli import run_cli
from tests.support.skill import skill_files
from tests.support.workspace import TempWorkspace


def _install(home: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    result = run_cli("skill", "install", "--target", "claude")
    assert result.exit_code == 0, result.stderr
    folder = home / ".claude/skills/openlinx"
    (target,) = result.json()["targets"]
    assert target["path"] == str(folder)
    assert (folder / "SKILL.md").is_file()
    return Path(target["path"])


@pytest.fixture
def installed(temp_workspace: TempWorkspace, monkeypatch: pytest.MonkeyPatch) -> Path:
    return _install(temp_workspace.home / "home-alice", monkeypatch)


def test_installed_skill_folder(installed: Path) -> None:
    assert skill_files(installed).keys() == {
        "SKILL.md",
        "references/columns.md",
        "references/commands.md",
        "references/recipes.md",
        "references/rules.md",
        "references/sql-schema.md",
    }


def test_default_installs_for_both_targets(temp_workspace: TempWorkspace) -> None:
    result = run_cli("skill", "install")
    assert result.exit_code == 0, result.stderr
    for target in (".claude", ".agents"):
        assert (temp_workspace.home / target / "skills/openlinx/SKILL.md").is_file()


def test_windows_profile_path_with_a_space(
    temp_workspace: TempWorkspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _install(temp_workspace.home / "Ana Lopez", monkeypatch)
    assert folder == temp_workspace.home / "Ana Lopez/.claude/skills/openlinx"


def test_two_installs_produce_identical_bytes(
    temp_workspace: TempWorkspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    left = _install(temp_workspace.home / "a", monkeypatch)
    right = _install(temp_workspace.home / "b", monkeypatch)
    assert skill_files(left) == skill_files(right)


def test_lf_line_endings_on_windows(installed: Path) -> None:
    for name, data in skill_files(installed).items():
        assert b"\r" not in data, name
        assert data.endswith(b"\n"), name
        assert not data.endswith(b"\n\n"), name
        assert not data.startswith(b"\xef\xbb\xbf"), name
        data.decode("utf-8")


def test_no_machine_specific_values(installed: Path) -> None:
    for name, data in skill_files(installed).items():
        assert b"home-alice" not in data, name


def test_stamp_equals_the_cli_version(installed: Path) -> None:
    version = run_cli("--version").stdout.decode("utf-8").split()[1]
    _, frontmatter, _ = (installed / "SKILL.md").read_bytes().split(b"---\n", 2)
    stamp = yaml.safe_load(frontmatter)["metadata"]
    assert stamp["generator"] == "openlinx"
    assert stamp["version"] == version
    assert f'  version: "{version}"' in frontmatter.decode("utf-8").splitlines()


@pytest.mark.parametrize("bom", [b"", b"\xef\xbb\xbf"], ids=["utf8", "bom"])
@pytest.mark.parametrize("end", [b"\n", b"\r\n"], ids=["lf", "crlf"])
def test_stamp_lies_within_the_first_4_kib(installed: Path, bom: bytes, end: bytes) -> None:
    version = run_cli("--version").stdout.decode("utf-8").split()[1]
    path = installed / "SKILL.md"
    prefix = (bom + path.read_bytes().replace(b"\n", end))[:4096]
    path.write_bytes(prefix)
    assert str(read_stamp(installed)) == version
