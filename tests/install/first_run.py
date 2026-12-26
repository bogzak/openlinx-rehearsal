"""Check the same copyable first Crawl in both installers' real output."""

import re


def assert_final_message(stdout: str, version: str, *skills: str) -> None:
    lines = stdout.splitlines()
    heading = f"OpenLinx {version} installed"
    assert re.findall(r"^OpenLinx .* installed$", stdout, re.MULTILINE) == [heading], stdout
    assert lines.count("Try a Crawl") == 1
    expected = [heading, "", "  Doctor  Passed"]
    if skills in (("Skipped",), ("No agent detected",)):
        expected.append(f"  Skill   {skills[0]}")
    else:
        expected.append("  Skill")
        expected.extend(f"    {outcome}" for outcome in skills)
    expected.extend(
        [
            "",
            "Try a Crawl",
            "  linx crawl https://example.com/ --max-urls 10",
            "  linx summary --format table",
            "  linx issues --format table",
            "",
            "More commands",
            "  linx --help",
        ]
    )
    installed = any(outcome.endswith("  Installed") for outcome in skills)
    if installed:
        expected.extend(
            [
                "",
                "Ask your agent",
                "  Crawl https://example.com/ (up to 10 URLs). Show the summary and any Issues.",
            ]
        )
    assert lines.count("Ask your agent") == int(installed)
    assert lines[lines.index(heading) :] == expected


def assert_no_final_message(stdout: str) -> None:
    assert not re.search(r"^OpenLinx .* installed$", stdout, re.MULTILINE)
    for line in ("  Doctor  Passed", "Try a Crawl", "More commands", "Ask your agent"):
        assert line not in stdout.splitlines()
