# Doctor

Run `linx doctor` to check the installation, the selected Workspace and
connectivity to a Crawl target. See [troubleshooting](troubleshooting.md)
for first-run symptoms and next steps.

## Read the report

Doctor reports JSON by default. Find each check by its `id` in the `checks`
array. The `details` fields below belong to that check. Use `--format table`
to see just the `id`, `status`, `message` and `hint` for each check.
Use `--url` to set the HTTP or HTTPS target for connectivity checks.
The default target is `https://example.com/`. The report includes the URL
as supplied, so leave sensitive query parameters out.

An `ok` check passed. A `warn` check calls for attention but leaves the
exit code at 0 if no check fails.
If a check reports `fail`, Doctor keeps the full report on stdout, names the
failed checks in one `doctor_checks_failed` diagnostic on stderr and exits 1.
An invalid `--url` produces `usage_error` on stderr, exits 2 and leaves stdout empty.

## Python

The `python` check measures the interpreter that runs the Command. In JSON,
`details.version` gives its version and `details.executable` gives its path.
Python 3.12 through 3.14 returns `ok`. For other versions, the check suggests
reinstalling OpenLinx with a supported interpreter. Select the intended
OpenLinx version when reinstalling. See the
[installation instructions](../README.md#install).

## Package

The `package` check reports the version of the OpenLinx installation running
Doctor and the directory it loads from in `details.version` and
`details.location`.
The SQLite version reported in `details.sqlite_version` comes from the
SQLite library used by the running interpreter.

It imports the Crawl's `aiohttp`, `brotlicffi`, `msgspec`, `psutil` and
`selectolax.lexbor` modules and the Fetcher's Zstd provider. The default Page
executor uses `psutil` to size the pool and track its processes. The
`selectolax.lexbor` import must provide the HTML parser used by a Crawl.
Python 3.12 and 3.13 use `backports.zstd`. Python 3.14 uses `compression.zstd`.
If any of these imports fail, Doctor names the modules and suggests reinstalling.

The check runs after the CLI loads. An import failure in a startup dependency
such as `orjson` can stop Doctor before it produces a report. See the
[installation instructions](../README.md#install).

SQLite 3.37 or later is required to open Crawl files that use `STRICT`
tables. Rules and Resume also need SQLite's JSON functions. Doctor tests
those functions in memory, without opening a Crawl file. If the library is
too old or its JSON support fails, reinstall with a supported Python that
includes a recent SQLite build with JSON support.

## PATH

The `path` check runs `--version` on the first `linx` on PATH. On Windows
it looks for `linx.exe`. JSON shows the chosen executable and its version in
`details.command_path` and `details.command_version`. A missing executable,
an unreadable version or a version mismatch produces a warning. If a
different version comes first, put the intended installation earlier on PATH.
If you installed with uv and no executable is found, run `uv tool update-shell`
and open a new terminal.

## Workspace

The `workspace` check uses the path given with `--workspace` or an existing
Workspace selected with `--workspace-name`. Otherwise it looks upward for the
nearest Workspace and falls back to the global Workspace. Its details show
the path, whether the folder exists and how it was selected (`flag`, `local`
or `global`).

When that selection is global, including `--workspace` pointing to your home
folder, an explicit `--url` selects the same site Workspace as a new Crawl.
For example, `linx doctor --url https://shop.example.com/` checks
`~/.openlinx/workspaces/shop.example.com/`. Its `openlinx.toml` supplies all
settings, including the proxy and journal mode. If the file is absent,
Doctor uses `~/.openlinx/openlinx.toml`. Without `--url`, the default
connectivity target leaves the Workspace selection unchanged.

Doctor loads the Workspace settings, checks that Crawl data can be written
and removes the temporary probe as soon as the check ends. For an existing
Crawl data directory, Doctor creates and removes a temporary file there.
For a missing directory, it creates and removes a temporary folder in the
nearest existing parent. Doctor creates no Workspace and leaves settings,
Crawls and installed Skills untouched. A missing path given with `--workspace`
can pass if it can be created. A missing name given with `--workspace-name`
gives `workspace_not_found` (exit 4). If the settings cannot be loaded, review
the named settings file. If the data location is blocked, use `--workspace` to select a writable
location. Run `linx init` to set up a new Workspace.

## WAL

The `wal` check predicts the [journal mode](crawl-store.md#the-journal-mode)
from the path and `[store].journal_mode`. It does not open a database.
With `auto`, a UNC path triggers a warning and selects `delete`. Other
paths select WAL, including mapped drives and network mounts that Doctor
cannot detect. Explicit `wal` and `delete` settings both pass this check.
For concurrent queries during a Crawl, use a local Workspace with WAL.

For a Workspace in the current folder, run

```sh
linx doctor --workspace .
```

When Workspace discovery fails or settings cannot be loaded, `workspace`
has status `fail` and reports the cause. The `wal` check has status `warn`,
points to `workspace` and reports null for `details.setting` and
`details.journal_mode`.

## Network

The `network` check attempts a TCP connection to the HTTP or HTTPS target
or the selected Crawl proxy. The ten-second deadline includes resolving
the TCP peer's host name when needed. The check reports `ok` if TCP connects
and `fail` if the attempt fails. The report shows the target URL, elapsed
milliseconds, the proxy source and any failure reason.

Doctor uses a nonempty `[crawl].proxy` from `openlinx.toml` even if `NO_PROXY`
lists the target. Otherwise it uses `HTTP_PROXY` or `HTTPS_PROXY` for the
target scheme unless `NO_PROXY` excludes the target. A nonempty lowercase
variable takes precedence over its uppercase form. The `network` check
reports `settings`, `env` or `none` in `details.proxy.source`. Proxy passwords
appear as `***`. If no settings file applies, Doctor uses the normal defaults.

If Workspace discovery fails or settings cannot be loaded, Doctor skips
DNS, TCP and the TLS handshake for the connectivity checks. Both `network`
and `tls` report `warn`. In the `network` check, `details.elapsed_ms`,
`details.proxy.source` and `details.proxy.url` are null.
See the `workspace` check for the cause. Doctor prints the full report
and exits 1.

If the write probe fails after the settings load, `workspace` reports
`fail` and Doctor still checks connectivity using the loaded settings.

Doctor opens no Crawl and sends no origin HTTP request. For an HTTP target
behind a proxy, a successful TCP connection only confirms that the proxy
is reachable. For HTTPS through a proxy, Doctor sends CONNECT to the proxy
before checking the target's certificate. It also verifies the proxy's
certificate when the proxy URL uses HTTPS. The TLS handshakes and CONNECT
share a separate ten-second timeout.
Using `--url` lets you check a local listener or a server you intend to crawl.
If Codex blocks the connection, request network access for this Command
where permitted.

## TLS

The `tls` check uses the Crawl's TLS configuration. JSON identifies the system
trust store as `system` or the certifi bundle as `bundled`. If neither trust
source can load, the value is null. A successful HTTPS handshake verifies the
target's certificate and host name. Plain HTTP and an unreachable peer produce
a warning because the check had no HTTPS handshake to verify.

A TLS failure includes the error and its classification
(`certificate_verify_failed`, `handshake_failed` or `timeout`). If an approved
proxy or antivirus inspects TLS, ask its administrator to verify the
certificate and the trust source in the report. Changes to the operating
system trust store apply when Doctor uses `system`. With `bundled`, Doctor
loads the certifi bundle. On macOS, the hint may also mention the python.org
installer's **Install Certificates** step.

## Skill

`skill.claude` and `skill.codex` inspect the home installations.
`skill.claude.project` and `skill.codex.project` inspect the installations
relative to the current folder. Each row gives the directory, installed
version if stamped, and CLI version. An absent installation directory passes
and lists the corresponding installation command. If the directory exists
without `SKILL.md`, Doctor warns and names the directory. Review it and move
it outside the agent's `skills` directory before installing. The ordinary
installer skips this destination even if it is empty.

Doctor compares version stamps. It cannot detect local edits or distinguish
[Skills generated by different builds of the same version](skill.md#how-the-agent-checks-the-cli).
An older Skill warns and suggests reinstalling it. A newer Skill warns and
suggests `uv tool upgrade openlinx`. Before upgrading, check the installation
source and release availability. A file without a recognised stamp warns
and offers the matching `linx skill install` command with `--force`. Review
the existing Skill before forcing replacement.

A Skill that Doctor cannot inspect warns with the path and the reason. Check
permissions and use a regular directory for the installed Skill.
