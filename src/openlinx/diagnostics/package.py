"""Measure the installation and import the native modules a Crawl uses."""

import sqlite3
import sys
from collections.abc import Mapping
from contextlib import closing
from importlib import import_module
from pathlib import Path

from openlinx import __file__ as package_file
from openlinx import __version__
from openlinx.crawl.fetch.zstd_provider import zstd_module_name
from openlinx.diagnostics.check import REINSTALL_HINT, Check
from openlinx.naming import PRODUCT_NAME


def _required_imports(python_version: tuple[int, int]) -> tuple[str, ...]:
    return (
        "aiohttp",
        "brotlicffi",
        "msgspec",
        "psutil",
        "selectolax.lexbor",
        zstd_module_name(python_version),
    )


def package_check(
    *,
    version: str,
    location: str,
    python_version: tuple[int, int],
    import_errors: Mapping[str, str],
    sqlite_version: str,
    sqlite_json: bool,
) -> Check:
    """Report missing imports and SQLite features required by a Crawl."""
    failed = [name for name in _required_imports(python_version) if name in import_errors]
    problems = []
    if failed:
        problems.append(f"imports failed for {', '.join(failed)}")
    if tuple(map(int, sqlite_version.split("."))) < (3, 37):
        problems.append(f"SQLite {sqlite_version} is older than 3.37")
    if not sqlite_json:
        problems.append("SQLite could not run the required JSON functions")
    message = f"{PRODUCT_NAME} {version} and SQLite {sqlite_version} are ready."
    if problems:
        message = f"Package check failed because {' and '.join(problems)}."
    return Check(
        id="package",
        status="fail" if problems else "ok",
        message=message,
        hint=REINSTALL_HINT if problems else None,
        details={"version": version, "location": location, "sqlite_version": sqlite_version},
    )


def _sqlite_json_works() -> bool:
    # STRICT table support alone does not guarantee the JSON functions used by Rules and Resume.
    try:
        with closing(sqlite3.connect(":memory:")) as connection:
            row: tuple[object, ...] | None = connection.execute(
                "SELECT json_extract(json_object('items', json_group_array(json(value))), "
                "'$.items[0]') FROM json_each(json_array(1))"
            ).fetchone()
    except sqlite3.Error:
        return False
    return row == (1,)


def installed_package_check() -> Check:
    """Attempt every required import, even when an earlier one failed."""
    python_version = sys.version_info[:2]
    import_errors: dict[str, str] = {}
    for name in _required_imports(python_version):
        try:
            module = import_module(name)
            # Without the extension, the bundled lexbor source directory is importable.
            if name == "selectolax.lexbor" and not hasattr(module, "LexborHTMLParser"):
                raise ImportError("selectolax.lexbor lacks the Crawl's HTML parser")
        except (ImportError, OSError) as error:
            import_errors[name] = str(error)
    return package_check(
        version=__version__,
        location=str(Path(package_file).resolve().parent),
        python_version=python_version,
        import_errors=import_errors,
        sqlite_version=sqlite3.sqlite_version,
        sqlite_json=_sqlite_json_works(),
    )
