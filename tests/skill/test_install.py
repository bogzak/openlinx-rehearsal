"""Check independent installation outcomes through the Skill service."""

from pathlib import Path

from openlinx.output.diagnostics import Outcome
from openlinx.output.reporter import Collected
from openlinx.services.skill import InstallRequest, install_skill
from openlinx.skill.locations import SkillTarget


def test_a_failed_target_preserves_local_work_and_the_other_installation(tmp_path: Path) -> None:
    claude = tmp_path / ".claude/skills/openlinx"
    claude.mkdir(parents=True)
    (claude / "SKILL.md").write_bytes(b"Local guidance")
    request = InstallRequest(
        base=tmp_path,
        project=True,
        targets=(SkillTarget.CLAUDE, SkillTarget.CODEX),
        require_missing=True,
    )
    reporter = Collected()

    result = install_skill(request, reporter, commands=[])

    assert isinstance(result, Outcome)
    assert result.error.code == "skill_install_incomplete"
    assert result.error.diagnostic.details == {"targets": ["claude"]}
    failed, installed = result.result["targets"]
    assert (failed["status"], failed["error"]["code"]) == ("failed", "skill_write_failed")
    assert failed["error"]["details"] == {"path": str(claude)}
    assert (claude / "SKILL.md").read_bytes() == b"Local guidance"
    assert (installed["target"], installed["status"], installed["scope"]) == (
        "codex",
        "installed",
        "project",
    )
    assert b"name: openlinx" in (tmp_path / ".agents/skills/openlinx/SKILL.md").read_bytes()
    assert reporter.warnings == []
