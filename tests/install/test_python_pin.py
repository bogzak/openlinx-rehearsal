"""Check the Python line selected by the installers against the package metadata."""

import re
import tomllib
from email.parser import BytesHeaderParser
from pathlib import Path
from zipfile import ZipFile

import pytest
from packaging.specifiers import SpecifierSet

ROOT = Path(__file__).resolve().parents[2]


def test_installers_use_the_release_python_within_the_supported_range() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    python = (ROOT / ".python-version").read_text(encoding="utf-8").strip()
    assert python == "3.14"
    assert project["requires-python"] == ">=3.12,<3.15"
    assert python in SpecifierSet(project["requires-python"])

    shell = (ROOT / "scripts/install.sh").read_text(encoding="utf-8")
    powershell = (ROOT / "scripts/install.ps1").read_text(encoding="utf-8")
    assert re.findall(r"""^PYTHON_VERSION=['"]?([0-9.]+)['"]?$""", shell, re.M) == [python]
    assert re.findall(r"""^\$PythonVersion *= *['"]([0-9.]+)['"]$""", powershell, re.M | re.I) == [
        python
    ]

    classifiers = project.get("classifiers", [])
    assert {c for c in classifiers if c.startswith("Programming Language :: Python :: 3.")} == {
        "Programming Language :: Python :: 3.12",
        "Programming Language :: Python :: 3.13",
        "Programming Language :: Python :: 3.14",
    }


@pytest.mark.slow
def test_wheel_declares_the_supported_python_range(wheel: Path) -> None:
    with ZipFile(wheel) as archive:
        (name,) = [entry for entry in archive.namelist() if entry.endswith(".dist-info/METADATA")]
        metadata = BytesHeaderParser().parsebytes(archive.read(name))

    (requires_python,) = metadata.get_all("Requires-Python", [])
    assert SpecifierSet(requires_python) == SpecifierSet(">=3.12,<3.15")
