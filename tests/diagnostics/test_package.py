"""Verify the package check's decisions over measured import outcomes."""

import re

import pytest

from openlinx.diagnostics.package import package_check


def test_missing_compiled_dependency() -> None:
    check = package_check(
        version="0.1.0",
        location="/opt/tool/site-packages/openlinx",
        python_version=(3, 14),
        sqlite_version="3.37.0",
        sqlite_json=True,
        import_errors={
            "selectolax.lexbor": "DLL load failed",
            "msgspec": "No module named 'msgspec'",
            "psutil": "DLL load failed",
        },
    )

    assert check.status == "fail"
    assert "selectolax.lexbor" in check.message
    assert "msgspec" in check.message
    assert "psutil" in check.message
    assert check.hint == "uv tool install --python 3.14 --reinstall openlinx"


@pytest.mark.parametrize(
    ("python_version", "failed_provider"),
    [((3, 12), "compression.zstd"), ((3, 13), "compression.zstd"), ((3, 14), "backports.zstd")],
)
def test_working_zstd_provider_for_the_running_python(
    python_version: tuple[int, int], failed_provider: str
) -> None:
    check = package_check(
        version="0.1.0",
        location="/opt/tool/site-packages/openlinx",
        python_version=python_version,
        sqlite_version="3.37.0",
        sqlite_json=True,
        import_errors={failed_provider: "No module", "zstandard": "No module"},
    )

    assert (check.status, check.hint) == ("ok", None)


@pytest.mark.parametrize(
    ("python_version", "selected_provider"),
    [((3, 13), "backports.zstd"), ((3, 14), "compression.zstd")],
)
def test_missing_zstd_provider_names_the_selected_module(
    python_version: tuple[int, int], selected_provider: str
) -> None:
    check = package_check(
        version="0.1.0",
        location="/opt/tool/site-packages/openlinx",
        python_version=python_version,
        sqlite_version="3.37.0",
        sqlite_json=True,
        import_errors={selected_provider: "No module"},
    )

    assert check.status == "fail"
    assert selected_provider in check.message
    assert check.hint == "uv tool install --python 3.14 --reinstall openlinx"


@pytest.mark.parametrize(
    ("sqlite_version", "expected_status"),
    [("3.36.0", "fail"), ("3.37.0", "ok"), ("3.9.0", "fail")],
)
def test_sqlite_older_than_3_37(sqlite_version: str, expected_status: str) -> None:
    check = package_check(
        version="0.1.0",
        location="/opt/tool/site-packages/openlinx",
        python_version=(3, 14),
        sqlite_version=sqlite_version,
        sqlite_json=True,
        import_errors={},
    )

    assert check.status == expected_status
    if expected_status == "fail":
        assert f"SQLite {sqlite_version}" in check.message
        assert check.hint == "uv tool install --python 3.14 --reinstall openlinx"


def test_package_reports_both_an_old_sqlite_and_a_failed_import() -> None:
    check = package_check(
        version="0.1.0",
        location="/opt/tool/site-packages/openlinx",
        python_version=(3, 14),
        sqlite_version="3.36.0",
        sqlite_json=True,
        import_errors={"selectolax.lexbor": "DLL load failed"},
    )

    assert check.status == "fail"
    assert "SQLite 3.36.0" in check.message
    assert "selectolax.lexbor" in check.message


def _assert_sqlite_json_failure(message: str) -> None:
    reason = (
        r"SQLite (?:could not run|cannot run|lacks|does not support) (?:the required )?JSON"
        r"|SQLite JSON (?:support|functions?) (?:is|are) (?:unavailable|missing|disabled)"
    )
    assert re.search(rf"\b(?:{reason})\b", message, re.IGNORECASE), message


def test_json_diagnostic_identifies_the_missing_capability() -> None:
    _assert_sqlite_json_failure("SQLite JSON support is unavailable.")
    with pytest.raises(AssertionError):
        _assert_sqlite_json_failure("SQLite JSON works. STRICT is unavailable.")


def test_sqlite_without_working_json_functions() -> None:
    check = package_check(
        version="0.1.0",
        location="/opt/tool/site-packages/openlinx",
        python_version=(3, 14),
        sqlite_version="3.37.0",
        sqlite_json=False,
        import_errors={},
    )

    assert check.status == "fail"
    _assert_sqlite_json_failure(check.message)
    assert check.hint == "uv tool install --python 3.14 --reinstall openlinx"
    assert check.details == {
        "version": "0.1.0",
        "location": "/opt/tool/site-packages/openlinx",
        "sqlite_version": "3.37.0",
    }
