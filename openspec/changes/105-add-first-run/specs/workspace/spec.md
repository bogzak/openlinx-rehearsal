Terminal presentation signals affect only the name in the root guide.

## MODIFIED Requirements

### Requirement: No environment variables

**In short:** environment variables never select the Workspace, change a setting or change a result, apart from the standard proxy variables.

Environment variables SHALL NOT select the Workspace, SHALL NOT be a source of settings, and SHALL NOT change a Command's behaviour or output. The only inputs are flags and `openlinx.toml`, plus the operating system's own notion of the home folder and the current folder. The following exceptions apply.

- **Proxy variables.** From v0.1, the standard proxy variables `HTTP_PROXY`, `HTTPS_PROXY` and `NO_PROXY`, in any letter case, SHALL be honoured for fetching. From v0.2, `--proxy` or `[crawl] proxy` SHALL override them; `022-add-fetch-policy` owns this behaviour. They are the only variables that `linx commands` lists under `environment`.
- **Detection signals.** Read-only detection signals that host agents set, such as Codex's `CODEX_SANDBOX_NETWORK_DISABLED`, MAY be read to word diagnostics and hints, for example by `linx doctor`. They SHALL NOT change a Command's result, its exit code, the Workspace or any setting.
- **Terminal presentation.** For root help on a terminal only, `TERM` and
  `NO_COLOR` MAY affect the rendering of the name. `TERM=dumb` SHALL select
  the plain name. The presence of `NO_COLOR` SHALL disable colour. These
  signals SHALL NOT change examples, Command results, settings, diagnostics,
  exit codes, redirected output or the `linx commands` environment list.

#### Scenario: A Workspace variable is ignored
- **WHEN** the Workspace is resolved from `H/work/a`, which contains `.openlinx/`, while the environment variables `OPENLINX_WORKSPACE` and `HTTP_PROXY` are set to `H/work/b` and `http://127.0.0.1:3128`
- **THEN** the Workspace root is `H/work/a`

#### Scenario: The proxy variables are the one exception
- **WHEN** `linx commands` runs
- **THEN** its `environment` list holds exactly one entry, whose `names` are `["HTTP_PROXY","HTTPS_PROXY","NO_PROXY"]`, and no entry names `OPENLINX_WORKSPACE`

#### Scenario: Detection signals change nothing
- **WHEN** `linx commands` runs once with the environment variable `CODEX_SANDBOX_NETWORK_DISABLED=1` and once without it
- **THEN** both runs write byte-identical stdout and exit with code 0

#### Scenario: Setting variables are ignored
- **WHEN** the settings of a Workspace without `openlinx.toml` are resolved with the environment variables `OPENLINX_EXAMPLE__LEVEL`, `EXAMPLE__LEVEL` and `LEVEL` all set to `high`
- **THEN** `example.level` is `"low"`

#### Scenario: Colour disabled on a terminal
- **WHEN** `linx --help` runs on an 80-column colour terminal with `NO_COLOR=1`
- **THEN** stdout contains `First Crawl` and no ESC byte

#### Scenario: Terminal signals leave agent output alone
- **WHEN** `linx commands` runs with `TERM=dumb` and `NO_COLOR=1` and then without either variable
- **THEN** stdout is byte-identical and both exits are 0
