## MODIFIED Requirements

### Requirement: Workspace layout

**In short:** a Workspace is a folder with a data folder, a settings file or both; the global one lives in the home folder.

A local Workspace SHALL be a folder, its root, that contains a `.openlinx/` data folder, an `openlinx.toml` settings file, or both. Its Crawls SHALL be stored in `<root>/.openlinx/crawls/`, and its settings SHALL be read from `<root>/openlinx.toml`.

The global Workspace SHALL keep existing Crawls in `H/.openlinx/crawls/`.
New global Crawls SHALL use a named Workspace at
`H/.openlinx/workspaces/<name>/`. Its root is also its data folder.
Crawls live in `crawls/` there. A named Workspace SHALL use its own
`openlinx.toml` if present, otherwise the global `H/.openlinx/openlinx.toml`.
Only one settings file SHALL be read.

Discovery SHALL NOT follow a symbolic link or Windows reparse point in
the managed `workspaces`, name or `crawls` components. Creating a Crawl or
initialising through such a component SHALL fail with `workspace_not_writable`
without writing outside the managed tree.

Every data folder SHALL contain a `.gitignore` file whose content is exactly `# Created by OpenLinx: crawl data is not committed.\n*\n`.

#### Scenario: Files of a new local Workspace
- **WHEN** `linx init` runs in the empty folder `H/work/shop`
- **THEN** exactly these entries exist under `H/work/shop`: `.openlinx/`, `.openlinx/.gitignore`, `.openlinx/crawls/` and `openlinx.toml`

#### Scenario: Data folder ignores its own contents
- **WHEN** `linx init` runs in the empty folder `H/work/shop`
- **THEN** `H/work/shop/.openlinx/.gitignore` contains exactly `# Created by OpenLinx: crawl data is not committed.\n*\n`

#### Scenario: Location of the global Workspace
- **WHEN** the global Workspace is resolved
- **THEN** its data folder is `H/.openlinx` and its settings file is `H/.openlinx/openlinx.toml`

#### Scenario: A named Workspace inherits global settings
- **WHEN** the global file sets `[crawl] max_urls = 17` and the named Workspace `shop` has no settings file
- **THEN** a Crawl in `shop` uses `max_urls = 17`

#### Scenario: Site settings take precedence
- **WHEN** the global file sets `[crawl] max_urls = 17` and `H/.openlinx/workspaces/shop.example.com/openlinx.toml` sets `[crawl] max_urls = 23`
- **THEN** a global Crawl of `https://shop.example.com/` uses `max_urls = 23`

#### Scenario: A linked site cannot redirect a write
- **WHEN** the entry `H/.openlinx/workspaces/shop.example.com` links to an empty folder outside the Workspace and a global Crawl starts for `https://shop.example.com/`
- **THEN** it fails with `workspace_not_writable` and the target remains empty

### Requirement: Finding the Workspace

**In short:** a Command uses an explicit path or name, else the nearest Workspace above the current folder, else the global Workspace, and never searches past the home folder.

A Command that uses a Workspace SHALL take the first of these that applies:
1. the folder given with `--workspace` or the named Workspace given with `--workspace-name`
2. the nearest folder that is a named Workspace or contains `.openlinx/` or `openlinx.toml`, searching the current folder and then each parent in turn
3. the global Workspace

The search SHALL stop at the home folder. A search that reaches the home folder SHALL select the global Workspace.

The home folder is never a local Workspace. `--workspace` naming the home folder SHALL select the global Workspace, whose settings file is `H/.openlinx/openlinx.toml`. A file `H/openlinx.toml` SHALL never be read.

When the `--workspace` folder does not exist, `linx init` SHALL create it.
`linx doctor` SHALL check whether it could be created without creating it.
Other Commands SHALL fail with the error code `workspace_not_found`.

An explicit path to a named root SHALL find the same Workspace as its name.
Only `init` and `crawl` MAY create a missing named Workspace supplied by name.
Other Commands SHALL report `workspace_not_found` for a missing name.
When the result for a new Crawl would be global, the first Seed's host label
SHALL select the name before settings are loaded. This applies also to
`--workspace H`. A local Workspace or explicit name SHALL keep all sites together.

#### Scenario: The flag wins
- **WHEN** the current folder is `H/work/a`, which contains `.openlinx/`, and the Workspace is resolved with `--workspace H/work/b`
- **THEN** the Workspace root is `H/work/b`

#### Scenario: Workspace in the current folder
- **WHEN** the Workspace is resolved from the current folder `H/work/shop`, which contains `.openlinx/`
- **THEN** the Workspace root is `H/work/shop`

#### Scenario: Workspace in a parent folder
- **WHEN** the Workspace is resolved from `H/work/shop/blog`, and only `H/work/shop` contains `.openlinx/`
- **THEN** the Workspace root is `H/work/shop`

#### Scenario: A settings file alone marks a Workspace
- **WHEN** the Workspace is resolved from `H/work/shop/blog`, and `H/work/shop` contains `openlinx.toml` but no `.openlinx/`
- **THEN** the Workspace root is `H/work/shop`

#### Scenario: The nearest Workspace wins
- **WHEN** the Workspace is resolved from `H/work/shop/blog`, and both `H/work` and `H/work/shop` contain `.openlinx/`
- **THEN** the Workspace root is `H/work/shop`

#### Scenario: Fallback to the global Workspace
- **WHEN** the Workspace is resolved from `H/work/notes`, and no folder from `H/work/notes` up to `H` contains `.openlinx/` or `openlinx.toml`
- **THEN** the global Workspace is selected, with the data folder `H/.openlinx`

#### Scenario: The home folder is the global Workspace
- **WHEN** the Workspace is resolved from the current folder `H`, which contains `.openlinx/`
- **THEN** the global Workspace is selected, with the settings file `H/.openlinx/openlinx.toml`

#### Scenario: The home folder given with --workspace
- **WHEN** the Workspace is resolved from `H/work/a` with `--workspace H`
- **THEN** the global Workspace is selected, with the settings file `H/.openlinx/openlinx.toml`

#### Scenario: A settings file in the home folder is not read
- **WHEN** the settings are resolved from `H/work/notes`, which is not a Workspace, while `H/openlinx.toml` contains `[example]\nlevel = "high"\n` and `H/.openlinx/openlinx.toml` does not exist
- **THEN** `example.level` is `"low"`

#### Scenario: Missing --workspace folder
- **WHEN** the Workspace is resolved for a read with `--workspace H/missing`, and `H/missing` does not exist
- **THEN** resolution fails with the error code `workspace_not_found`

#### Scenario: Forward slashes on Windows
- **WHEN** on Windows the Workspace is resolved with `--workspace` written as `H/work/b`, using `/` separators
- **THEN** the Workspace root is the folder `H\work\b`

#### Scenario: Home folder with non-ASCII characters on Windows
- **WHEN** on Windows the home folder `H` is a folder named `Пользователь`, and the Workspace is resolved from `H\notes`, which is not a Workspace
- **THEN** the data folder of the selected global Workspace is `H\.openlinx`

#### Scenario: A named root is also a Workspace by path
- **WHEN** the Workspace is resolved from `H/.openlinx/workspaces/shop/crawls`
- **THEN** the data folder is `H/.openlinx/workspaces/shop`

#### Scenario: Missing named Workspace on read
- **WHEN** `linx status --workspace-name shop` runs without a `shop` Workspace
- **THEN** it exits 4 with `workspace_not_found` and creates no folder

### Requirement: Initialising a Workspace with linx init

**In short:** `linx init` makes a local or named Workspace, creating only what is missing and never modifying an existing file.

`linx init` SHALL make its target a Workspace. The target is the current folder,
a path given with `--workspace` or the named root given with `--workspace-name`.
It creates that folder and any missing parents.

It SHALL create only what is missing and SHALL never modify an existing file.

Its JSON result SHALL have the keys `workspace`, `data_dir`, `settings_file`, `global` and `created`, in that order:
- the first three are absolute paths
- `global` is `true` only when the target is the home folder
- For a local Workspace, `created` lists the paths this run created, in the order `.openlinx`, `.openlinx/.gitignore`, `.openlinx/crawls`, `openlinx.toml`

For a named Workspace, `created` lists newly created data folders, ignore files, Crawl directories and its own settings file in creation order. Global settings SHALL remain unchanged.

When a folder above the target, below the home folder, is already a local Workspace, `linx init` SHALL still succeed. It SHALL also write the warning `workspace_nested`, whose `details.parent` is that Workspace's root.

When the target or its data folder cannot be created or written, `linx init` SHALL fail with the error code `workspace_not_writable`, whose message names the folder.

#### Scenario: First run
- **WHEN** `linx init` runs in the empty current folder `H/work/shop`
- **THEN** the exit code is 0, and stdout is the JSON object `{"workspace":"H/work/shop","data_dir":"H/work/shop/.openlinx","settings_file":"H/work/shop/openlinx.toml","global":false,"created":["H/work/shop/.openlinx","H/work/shop/.openlinx/.gitignore","H/work/shop/.openlinx/crawls","H/work/shop/openlinx.toml"]}`

#### Scenario: Second run creates nothing
- **WHEN** `linx init` runs twice in `H/work/shop`
- **THEN** the second run exits 0 with `"created":[]`

#### Scenario: Existing settings file is kept byte for byte
- **WHEN** `linx init` runs in `H/work/shop`, whose `openlinx.toml` contains exactly `[example]\nlevel = "high"\n`
- **THEN** `H/work/shop/openlinx.toml` still contains exactly `[example]\nlevel = "high"\n`

#### Scenario: Target folder is created
- **WHEN** `linx init --workspace H/work/new/site` runs, and `H/work/new` does not exist
- **THEN** the exit code is 0, and `H/work/new/site/.openlinx/crawls` exists

#### Scenario: Initialising the home folder
- **WHEN** `linx init` runs in the current folder `H`
- **THEN** the result has `"global":true` and `"settings_file":"H/.openlinx/openlinx.toml"`

#### Scenario: Nested Workspace warning
- **WHEN** `linx init` runs in `H/work/shop/blog`, and `H/work/shop` contains `.openlinx/`
- **THEN** the exit code is 0, and stderr has one line with `"level":"warning"`, `"code":"workspace_nested"` and `"details":{"parent":"H/work/shop"}`

#### Scenario: Unwritable target folder
- **WHEN** `linx init --workspace H/work/notes.txt/site` runs, and `H/work/notes.txt` is a file
- **THEN** the exit code is 7, and the error has the code `workspace_not_writable`

#### Scenario: Initialise a named Workspace without a Seed
- **WHEN** `linx init --workspace-name shop` runs twice
- **THEN** the second run reports `"created":[]` and `"settings_file":"H/.openlinx/workspaces/shop/openlinx.toml"`
