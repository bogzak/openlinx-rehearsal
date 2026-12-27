"""Check the release job graph and the boundaries that hand off its bundle."""

import re
from typing import Any

import pytest
import yaml

from tests.support.cli import REPO_ROOT


def _workflow() -> dict[str, Any]:
    path = REPO_ROOT / ".github/workflows/release.yml"
    assert path.is_file(), "release workflow is missing"
    workflow: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return workflow


def test_release_workflow_runs_on_version_tags() -> None:
    workflow = _workflow()
    assert workflow["on"] == {"push": {"tags": ["v*"]}}
    for job in workflow["jobs"].values():
        checkout = next(
            step for step in job["steps"] if "actions/checkout@" in step.get("uses", "")
        )
        assert checkout["with"]["ref"] == "${{ github.sha }}"
        assert checkout["with"]["persist-credentials"] is False


def test_rehearsal_stays_separate() -> None:
    production = _workflow()
    assert production["on"] == {"push": {"tags": ["v*"]}}
    template = REPO_ROOT / "docs/release-templates/testpypi.yml"
    rehearsal = yaml.safe_load(template.read_text(encoding="utf-8"))
    assert rehearsal["on"] == {"workflow_dispatch": None}
    assert rehearsal["permissions"] == {"contents": "read"}
    jobs = rehearsal["jobs"]
    assert set(jobs) == {"build", "testpypi"}
    build = jobs["build"]
    assert build["if"] == (
        "github.event.repository.fork && github.repository != 'openlinx/openlinx' "
        "&& github.ref_type == 'tag' && startsWith(github.ref_name, 'v')"
    )
    assert "permissions" not in build
    commands = "\n".join(step.get("run", "") for step in build["steps"])
    assert "test ! -e .github/workflows/release.yml" in commands
    assert "scripts/release.py verify-source" in commands
    assert "scripts/release.py verify-skill" in commands
    assert "scripts/release.py verify-handoff" in commands
    upload = jobs["testpypi"]
    assert upload["needs"] == ["build"]
    assert upload["environment"] == "testpypi"
    assert upload["permissions"] == {"contents": "read", "id-token": "write"}
    [download, verify, publisher] = upload["steps"]
    assert download["with"]["artifact-ids"] == "${{ needs.build.outputs.artifact_id }}"
    assert "sha256sum --strict -c -" in verify["run"]
    assert publisher["uses"] == production["jobs"]["pypi"]["steps"][-1]["uses"]
    assert publisher["with"] == {
        "packages-dir": "pypi-dists/",
        "repository-url": "https://test.pypi.org/legacy/",
    }
    assert "publish-github" not in yaml.safe_dump(rehearsal)


def test_a_failed_prerequisite_prevents_publication() -> None:
    _assert_publication_prerequisites(_workflow())


def _assert_publication_prerequisites(workflow: dict[str, Any]) -> None:
    jobs = workflow["jobs"]
    assert jobs["smoke"]["needs"] == ["build"]
    assert jobs["pypi"]["needs"] == ["build", "smoke"]
    assert jobs["github-release"]["needs"] == ["build", "pypi"]

    for job in jobs.values():
        assert "if" not in job
        assert not job.get("continue-on-error")
        for step in job["steps"]:
            assert not step.get("continue-on-error")

    required = {
        "build": (
            ("run", "scripts/release.py verify-source"),
            ("run", "scripts/release.py verify-skill"),
            ("run", "uv run --locked pytest"),
            ("run", "scripts/release.py build "),
            ("uses", "actions/upload-artifact@"),
        ),
        "smoke": (("run", "scripts/smoke_release.py"),),
        "pypi": (
            ("run", "scripts/release.py verify-publication"),
            ("uses", "pypa/gh-action-pypi-publish@"),
        ),
        "github-release": (("run", "scripts/release.py publish-github"),),
    }
    for job_id, steps in required.items():
        positions = []
        for field, marker in steps:
            [position] = [
                index
                for index, step in enumerate(jobs[job_id]["steps"])
                if marker in step.get(field, "")
            ]
            step = jobs[job_id]["steps"][position]
            assert "if" not in step, f"{job_id} {marker} must run unconditionally"
            positions.append(position)
        assert positions == sorted(set(positions)), f"{job_id} prerequisite steps are out of order"


@pytest.mark.parametrize(
    ("job_id", "command", "condition"),
    [
        ("smoke", "scripts/smoke_release.py", False),
        ("smoke", "scripts/smoke_release.py", "${{ runner.os != 'Windows' }}"),
        ("build", "scripts/release.py verify-skill", False),
        ("build", "uv run --locked pytest", False),
        ("pypi", "scripts/release.py verify-publication", False),
    ],
)
def test_publication_prerequisites_cannot_be_skipped(
    job_id: str, command: str, condition: bool | str
) -> None:
    workflow = _workflow()
    [step] = [step for step in workflow["jobs"][job_id]["steps"] if command in step.get("run", "")]
    step["if"] = condition

    with pytest.raises(AssertionError, match="must run unconditionally"):
        _assert_publication_prerequisites(workflow)


def test_the_release_smoke_uses_one_wheel_on_three_native_systems() -> None:
    smoke = _workflow()["jobs"]["smoke"]
    direct = [
        row["os"] for row in smoke["strategy"]["matrix"]["include"] if row["installer"] == "direct"
    ]
    assert sorted(direct) == ["macos-latest", "ubuntu-latest", "windows-latest"]
    assert smoke["runs-on"] == "${{ matrix.os }}"
    steps = smoke["steps"]
    runs = [step["run"] for step in steps if "run" in step]
    script = next(run for run in runs if "smoke_release.py" in run)
    assert "cat .python-version" in script
    command = script.partition("scripts/smoke_release.py")[2]
    assert '--wheel "$wheel"' in command
    assert '--wheel-sha256 "$BUILD_WHEEL_SHA256"' in command


def test_job_order() -> None:
    workflow = _workflow()
    _assert_publication_prerequisites(workflow)
    smoke = workflow["jobs"]["smoke"]
    assert smoke["strategy"]["fail-fast"] is False
    matrix = smoke["strategy"]["matrix"]
    assert set(matrix) == {"include"}
    assert sorted((row["os"], row["installer"]) for row in matrix["include"]) == [
        ("macos-latest", "direct"),
        ("macos-latest", "sh"),
        ("ubuntu-latest", "direct"),
        ("ubuntu-latest", "sh"),
        ("windows-latest", "direct"),
        ("windows-latest", "powershell"),
        ("windows-latest", "pwsh"),
    ]
    assert smoke["env"]["INSTALLER"] == "${{ matrix.installer }}"
    [run] = [s["run"] for s in smoke["steps"] if "scripts/smoke_release.py" in s.get("run", "")]
    assert '--installer "$INSTALLER"' in run.partition("scripts/smoke_release.py")[2]


def test_pypi_uses_trusted_publishing() -> None:
    _assert_trusted_publishing(_workflow())


def _assert_trusted_publishing(workflow: dict[str, Any]) -> None:
    assert workflow["permissions"] == {"contents": "read"}
    jobs = workflow["jobs"]
    assert jobs["build"].get("permissions", workflow["permissions"]) == {"contents": "read"}
    assert jobs["smoke"].get("permissions", workflow["permissions"]) == {"contents": "read"}
    assert {name for name, job in jobs.items() if "id-token" in job.get("permissions", {})} == {
        "pypi"
    }
    assert not re.search(
        r"\bsecrets\s*[.\[]|\b(?:twine_password|pypi_token|pypi_api_token)\b",
        yaml.safe_dump(workflow),
        re.I,
    )
    assert jobs["pypi"]["environment"]["name"] == "pypi"
    assert jobs["pypi"]["permissions"] == {"contents": "read", "id-token": "write"}
    assert jobs["github-release"]["permissions"] == {"contents": "write"}
    steps = jobs["pypi"]["steps"]
    publisher = steps[-1]
    assert publisher["uses"].startswith("pypa/gh-action-pypi-publish@")
    assert publisher["with"] == {"packages-dir": "pypi-dists/"}
    assert "env" not in publisher
    assert "release.py verify-publication" in steps[-2]["run"]
    assert "--out-dir pypi-dists" in steps[-2]["run"]


def test_publication_uses_the_checked_artifacts() -> None:
    jobs = _workflow()["jobs"]
    build = jobs["build"]
    expected = {
        "source_sha",
        "wheel_sha256",
        "sdist_sha256",
        "install_sh_sha256",
        "install_ps1_sha256",
        "checksums_sha256",
    }
    assert build["outputs"] == {
        "artifact_id": "${{ steps.upload.outputs.artifact-id }}",
        **{name: f"${{{{ steps.bundle.outputs.{name} }}}}" for name in expected},
    }
    upload = next(
        step for step in build["steps"] if "actions/upload-artifact@" in step.get("uses", "")
    )
    assert upload["id"] == "upload"
    assert upload["with"]["if-no-files-found"] == "error"
    assert upload["with"]["name"] == "release-bundle-${{ github.run_attempt }}"
    assert upload["with"]["path"] == "release-bundle"
    bundle = build["steps"][build["steps"].index(upload) - 1]
    assert bundle["id"] == "bundle"
    builds, compare, handoff = bundle["run"].partition("diff -r release-bundle release-rebuild\n")
    assert compare
    assert 'build_record="$(uv run --locked python scripts/release.py build ' in builds
    assert '--out-dir release-bundle)"' in builds
    assert "scripts/release.py verify-handoff" in handoff
    for job_id in ["smoke", "pypi", "github-release"]:
        job = jobs[job_id]
        for output in expected:
            assert (
                job["env"][f"BUILD_{output.upper()}"] == f"${{{{ needs.build.outputs.{output} }}}}"
            )
        [verify] = [
            step["run"] for step in job["steps"] if "scripts/release.py" in step.get("run", "")
        ]
        for digest in expected - {"source_sha"}:
            option = digest.replace("_", "-")
            assert f'--{option} "$BUILD_{digest.upper()}"' in verify
        download = next(
            step for step in job["steps"] if "actions/download-artifact@" in step.get("uses", "")
        )
        assert download["with"]["artifact-ids"] == "${{ needs.build.outputs.artifact_id }}"
        assert download["with"]["path"] == upload["with"]["path"]


def test_github_release_job_calls_the_guarded_publisher() -> None:
    step = _workflow()["jobs"]["github-release"]["steps"][-1]
    assert "scripts/release.py publish-github" in step["run"]
    assert '--event-sha "$GITHUB_SHA"' in step["run"]
    assert "--record release-bundle/build.json" in step["run"]
    assert '--wheel-sha256 "$BUILD_WHEEL_SHA256"' in step["run"]
    assert '--sdist-sha256 "$BUILD_SDIST_SHA256"' in step["run"]
    assert '--repository "$GITHUB_REPOSITORY"' in step["run"]
