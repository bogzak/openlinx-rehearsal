# Changelog

## Unreleased — 0.1.0rc1

The first public pre-release is in qualification. These are changes since
the [6 December source baseline](https://github.com/openlinx/openlinx/tree/c0162dc3).

### Added

- Run `linx` in a terminal for a [one-screen guide](docs/cli.md#find-a-command).
  Full help remains available through pipes and files. Both installers now
  suggest a [first Crawl](docs/installation.md#after-installation) after success.
- [Install from a local wheel](docs/installation.md#install-from-a-local-bundle)
  on Linux, macOS and Windows. Preview the changes with `--dry-run` in sh
  or `-DryRun` in PowerShell. Both installers check the installed CLI
  with Doctor and use [`--require-missing`](docs/skill.md#protect-an-existing-skill)
  to preserve a Skill that appears while the CLI starts.
- Start a [background Crawl](docs/crawl-control.md#run-a-crawl-in-the-background)
  with `--detach`. Inspect progress, request a graceful stop and resume
  unfinished work in the same Crawl file.
- Filter and sort a Rule's [Affected URLs](docs/cli.md#listing-issues).
  Use `--fields` to keep the result small.
- Check installation and Workspace problems with [Doctor](docs/doctor.md).
  The [Skill](docs/skill.md) teaches Codex and Claude Code how to run a
  bounded Quick check and report the evidence.

### Changed

- Page preparation runs in a process pool by default. The
  [benchmark record](docs/benchmarks.md) distinguishes HTTP Crawls from
  Writer-only measurements.
- New Crawl files use a `WITHOUT ROWID` Links table and a composite target
  and type index. See [Store compatibility](docs/crawl-store.md) before
  continuing an older Crawl.
- The [release workflow](docs/releasing.md) checks tag and source identity,
  compares builds and tests one wheel on Linux, macOS and Windows before
  publication.

### Fixed

- Both installers show how to put the verified `linx` first when another
  copy takes precedence on PATH. An existing user Skill cannot be the
  destination for the CLI. PowerShell reports missing `-Package` values
  with exit code 2. The shell installer rejects a second `--package`
  before it changes the installation.
- Resume hints keep the selected file and an explicit `--workspace` when
  a recovered copy shares a Crawl ID with the original.
- `linx stop --wait 1` checks for a stop during that second. A detached
  Crawl logs `crawl_started` before a SQLite journal warning.
- `linx issues <rule-id> --format table` shows the recorded Rule even when
  filters exclude every Affected URL. Wide tables show each item's fields
  in order. With `--limit 0`, table and JSON Lines output report a count
  even for an empty list.
- A recovered Seed can still redirect from `www` to the main site after
  a robots.txt outage. Long network waits now schedule probes as needed.
- Slow writes no longer bunch request starts together under `--rate`.
  The last available URL cannot trigger competing robots.txt requests
  for multiple origins.
- An overlong Seed reports the 2,000-character URL limit before matching
  patterns.

See the [candidate notes](docs/releases/v0.1.0rc1.md) for trial instructions,
known risks and outstanding checks.
