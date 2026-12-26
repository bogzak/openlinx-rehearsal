## MODIFIED Requirements

### Requirement: Global flags

**In short:** `--workspace`, `--workspace-name`, `--crawl` and `--format` mean the same on every Command that takes them, and go after the Command name.

`--workspace <dir>`, `--workspace-name <name>`, `--crawl <ref>` and `--format <format>` SHALL mean the same on every Command that accepts them. They SHALL be given after the Command name.
- A Command SHALL reject a global flag it does not use with `usage_error`.
- A global flag given before the Command name SHALL fail with `usage_error`, whose hint says to put it after the Command name.

`--crawl` is defined by `015-add-crawl-store`.

#### Scenario: After the Command name
- **WHEN** `linx init --format json` runs in the empty folder `H/work/shop`
- **THEN** the exit code is 0

#### Scenario: A flag the Command does not use
- **WHEN** `linx commands --workspace H/work` runs
- **THEN** the exit code is 2, and the error has the code `usage_error`

#### Scenario: Before the Command name
- **WHEN** `linx --format table init` runs
- **THEN** the exit code is 2, and the error has the code `usage_error` and a hint that contains `after the Command name`

#### Scenario: Global flags of init
- **WHEN** `linx commands` runs
- **THEN** the options of the `init` entry include `--workspace` and `--format`, each with `"global":true`

#### Scenario: Named Workspace is a global flag
- **WHEN** `linx commands` runs
- **THEN** every built-in Command with `--workspace` also lists `--workspace-name` with `"global":true`

## ADDED Requirements

### Requirement: Portable names

**In short:** A name is a single portable label. The id still identifies the Crawl.

`--workspace-name` SHALL select a named Workspace. Giving it with
`--workspace` SHALL fail with `option_conflict`. Only `linx crawl` SHALL
take `--crawl-name`, replacing the host portion of the filename.

Names SHALL contain 1–64 lowercase ASCII letters, digits, dots, hyphens or
underscores, with a letter or digit at each end. Repeated dots and Windows
device names (including before an extension) are invalid. An invalid name
SHALL fail before any write with `invalid_value` and identify the flag.

#### Scenario: A path and a name conflict
- **WHEN** `linx init --workspace H/work --workspace-name shop` runs
- **THEN** it exits 2 with `option_conflict` and creates no Workspace

#### Scenario: A name cannot escape the Workspace
- **WHEN** `linx crawl https://example.com/ --crawl-name ../copy` runs
- **THEN** it exits 2 with `invalid_value` naming `--crawl-name` and creates no Crawl

#### Scenario: Reserved device names on Windows
- **WHEN** `linx init --workspace-name con.example` runs on Windows
- **THEN** it exits 2 with `invalid_value` naming `--workspace-name`

#### Scenario: A supplied label keeps the id
- **WHEN** `linx crawl https://example.com/ --workspace-name shop --crawl-name spring` creates id `20260927-140312-k3f9`
- **THEN** `crawl_file` is `H/.openlinx/workspaces/shop/crawls/spring-20260927-140312-k3f9.sqlite`
