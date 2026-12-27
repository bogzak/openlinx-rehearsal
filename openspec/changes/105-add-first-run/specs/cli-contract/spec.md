Root help adapts to stdout. Scripts can keep reading the full help through a pipe.

## MODIFIED Requirements

### Requirement: Help and version are plain text

**In short:** Root help gives a terminal guide or full redirected help. Command help and version stay plain.

`--help` at the root or on any Command SHALL print help to stdout, leave
stderr empty and exit 0. With no arguments each script SHALL behave exactly
as with `--help` under the same conditions. Only root help with stdout on a
terminal SHALL use the first Crawl guide. A file or pipe SHALL receive the
same full plain-text help byte for byte as before, including the final LF.
Command and group help SHALL keep their full plain-text output on every
destination. `linx --version` SHALL print `OpenLinx <version>` followed by
`\n` and exit 0. Help and version SHALL leave Command results, progress
events and diagnostics unchanged.

#### Scenario: Help
- **WHEN** `linx init --help` runs
- **THEN** the exit code is 0, and stdout contains `Usage:`

#### Scenario: No arguments
- **WHEN** `linx` runs with no arguments
- **THEN** the exit code is 0, stdout is the same as for `linx --help`, and stderr is empty

#### Scenario: Version
- **WHEN** `linx --version` runs
- **THEN** stdout is exactly `OpenLinx `, then the `version` in `pyproject.toml`, then `\n`

#### Scenario: Redirected help is complete
- **WHEN** `linx --help` writes to a file and to a pipe at the same width
- **THEN** both copies match the full plain-text help, start with `Usage: linx `, end in LF and contain neither `First Crawl` nor ESC

#### Scenario: Nested help stays complete
- **WHEN** `linx rules show --help` runs on a terminal
- **THEN** stdout begins with `Usage: linx rules show ` and contains no `First Crawl`

### Requirement: Two console scripts

**In short:** the package installs `linx` and `openlinx`, which run the same entry point, and the usage line and the recorded command line name the one that ran.

The distribution SHALL install two console scripts with the same entry point: `linx`, the name the docs use, and `openlinx`, for a machine where another package's `linx` comes first on PATH.
- The usage line and root guide examples SHALL name the script that ran, and `linx` when the tool runs some other way, such as `python -m openlinx`.
- `crawl.command_argv` SHALL start with that same name (`crawl-store`).
- Diagnostic hints that name a command SHALL name `linx`.

#### Scenario: Both console scripts run the same entry point
- **WHEN** the console scripts of the installed distribution are read
- **THEN** `linx` and `openlinx` both name `openlinx.cli.app:main`

#### Scenario: Usage names the script that ran
- **WHEN** `openlinx --help` runs through its console script, and then `python -m openlinx --help` runs, both with stdout piped
- **THEN** the first stdout starts with `Usage: openlinx `, and the second with `Usage: linx `

#### Scenario: A hint names linx whichever script ran
- **WHEN** `openlinx crawl <url> --workspace <folder>` runs through its console script, for a folder that does not exist
- **THEN** the error has the code `workspace_not_found`, and its hint starts with `Create it with: linx init`

#### Scenario: The recorded command line starts with the script that ran
- **WHEN** `openlinx crawl <url>` runs through its console script, for a URL of the local fixture site
- **THEN** the Crawl's `crawl.command_argv` starts with `"openlinx"`, `"crawl"`

## ADDED Requirements

### Requirement: First Crawl guide on a terminal

**In short:** One screen shows how to start a small Crawl, read its results and find every Command.

The guide SHALL show OpenLinx, its running version, its purpose, `First Crawl`,
three copyable examples in the order below, `Usage:`, `--version`, `--help`,
the four groups and how to get help for a Command. In each example, use the
script name from the usage line.

~~~text
linx crawl https://example.com/ --max-urls 10
linx summary --format table
linx issues --format table
~~~

| Group | Visible names in order |
|---|---|
| Crawl | `crawl status resume stop` |
| Review | `summary issues pages page` |
| Inspect | `rules schema sql commands` |
| Setup | `init doctor skill` |

At 80 or 40 columns the guide SHALL fit in 22 displayed lines including
blank lines, without clipping any text or splitting an example. At 40 columns
it SHALL use the Seed `example.com`. A wide terminal with single-cell drawing
support SHALL show a six-line OpenLinx name. A narrow or simple terminal
SHALL show the plain name. Only the name MAY use colour, with the default
restored before the next line of text.

The guide SHALL NOT use a pager, animate, wait for input, make network
requests, create a Workspace or start a Crawl.

#### Scenario: Wide guide
- **WHEN** `linx` and `linx --help` run on the same 80 by 24 terminal with drawing support
- **THEN** both print the same guide with the six-line name, all three full examples, `Usage: linx`, both flags and the 15 names above in at most 22 lines of at most 80 cells
- **AND** both exit 0 with empty stderr

#### Scenario: Narrow guide with the longer script name
- **WHEN** `openlinx` and `openlinx --help` run on the same 40-column terminal
- **THEN** both print the same guide in at most 22 lines of at most 40 cells, starting with `OpenLinx ` and the running version
- **AND** it includes `openlinx crawl example.com --max-urls 10` on one line, `openlinx summary --format table`, `openlinx issues --format table`, `Usage: openlinx`, both flags and all 15 names

#### Scenario: Simple terminal
- **WHEN** `python -m openlinx --help` runs at 80 columns with `TERM=dumb`
- **THEN** stdout starts with `OpenLinx ` and the running version, contains `Usage: linx` and the full HTTPS example, and has no ESC byte

#### Scenario: Windows console
- **WHEN** `openlinx --help` writes to a 40-column Windows console
- **THEN** the plain name and all three examples using `openlinx` fit in the guide without clipping, and exit is 0 with empty stderr
