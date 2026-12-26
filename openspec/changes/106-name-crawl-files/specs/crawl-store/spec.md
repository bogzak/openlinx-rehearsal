## MODIFIED Requirements

### Requirement: One file per Crawl

**In short:** each Crawl is one self-contained SQLite file that opens from anywhere by its path.

Each Crawl SHALL be stored as one SQLite file, `<data folder>/crawls/<label>-<crawl-id>.sqlite`. The file SHALL be self-contained: a copy SHALL open as the same Crawl from any folder when its path is given to `--crawl`.

Unless supplied, the label SHALL be the normalised first Seed hostname
in lowercase ASCII, retaining the subdomain, omitting a final DNS dot, port,
path, query and fragment. IPv6 SHALL use `ipv6~` followed by the compressed
address with colons replaced by hyphens. Other hosts outside the portable
name rules SHALL use a safe bounded label with a stable host digest.
Redirects SHALL NOT change the chosen name.

#### Scenario: Location of a crawl file
- **WHEN** a Crawl with the id `20260927-140312-k3f9` for `https://Shop.Example.com:8443/catalog?q=1` is created in the local Workspace `H/work/shop`
- **THEN** the file `H/work/shop/.openlinx/crawls/shop.example.com-20260927-140312-k3f9.sqlite` exists

#### Scenario: A copied file opens by its path
- **WHEN** the crawl file of the Crawl `20260927-140312-k3f9` is copied to `H/work/copy/c.sqlite`, and the Crawl `H/work/copy/c.sqlite` is opened
- **THEN** its `crawl.id` is `"20260927-140312-k3f9"`

#### Scenario: An international host has a portable filename
- **WHEN** a Crawl starts for `https://bücher.example/a?token=hidden` with id `20260927-140312-k3f9`
- **THEN** its filename is `xn--bcher-kva.example-20260927-140312-k3f9.sqlite`

#### Scenario: IPv6 names on Windows
- **WHEN** a Crawl starts for `http://[2001:db8::1]:8080/` on Windows with id `20260927-140312-k3f9`
- **THEN** its filename is `ipv6~2001-db8--1-20260927-140312-k3f9.sqlite`

#### Scenario: A detached Crawl uses its reserved file
- **WHEN** a global Crawl of `http://127.0.0.1:8080/` starts with `--detach`
- **THEN** `status` for the returned id reads the file `H/.openlinx/workspaces/127.0.0.1/crawls/127.0.0.1-<id>.sqlite` and its log is beside it at `<id>.log`

### Requirement: Crawl ids
**In short:** A new Crawl draws an id unused by any crawl file, writer claim file or log file in its Workspace.

A crawl id SHALL consist of:
- the Crawl's UTC start time, formatted `YYYYMMDD-HHMMSS`
- a hyphen
- 4 random characters from `0123456789abcdefghjkmnpqrstvwxyz`

An id SHALL count as taken in a Workspace when either filename for that id, the writer claim's file `<id>.lock` or the log file `<id>.log` exists in its `crawls/` folder. A new id SHALL never be a taken one: new random characters SHALL be drawn until it is not, and the crawl file SHALL be created exclusively, so two processes can never create the same id.

A process MAY reserve a new id by creating `<id>.log` exclusively, and then create the Crawl with that chosen id (`060-add-crawl-control`'s background Crawls). Creating a Crawl with a chosen id SHALL fail with the error code `crawl_id_taken` (exit code 5, because another process made that Crawl), and create nothing, when a file for the id exists.

Named Workspaces and the global Workspace SHALL share one id space.
An existing id in any of those locations SHALL prevent reuse in the others.

#### Scenario: Id from the start time
- **WHEN** a Crawl is created at `2026-09-27T14:03:12.345Z`, and the random source yields `k3f9`
- **THEN** its id is `20260927-140312-k3f9`

#### Scenario: A taken id is drawn again
- **WHEN** `20260927-140312-k3f9.sqlite` exists, and a Crawl is created at `2026-09-27T14:03:12.900Z` while the random source yields `k3f9` and then `m2p7`
- **THEN** the new Crawl's id is `20260927-140312-m2p7`

#### Scenario: A reserved id is drawn again
- **WHEN** only `20260927-140312-k3f9.log` exists, and a Crawl is created at `2026-09-27T14:03:12.900Z` while the random source yields `k3f9` and then `m2p7`
- **THEN** the new Crawl's id is `20260927-140312-m2p7`

#### Scenario: An id with a writer claim file is drawn again
- **WHEN** only `20260927-140312-k3f9.lock` exists, and a Crawl is created at `2026-09-27T14:03:12.900Z` while the random source yields `k3f9` and then `m2p7`
- **THEN** the new Crawl's id is `20260927-140312-m2p7`

#### Scenario: A chosen id is created once
- **WHEN** a Crawl has been created with the chosen id `20260927-140312-k3f9`, and a second Crawl is created with the same chosen id
- **THEN** the second creation fails with the error code `crawl_id_taken`, and the first Crawl's file is unchanged

#### Scenario: Character set
- **WHEN** ids are created with the system random source for any UTC start time from `2000-01-01T00:00:00.000Z` to `2099-12-31T23:59:59.999Z`
- **THEN** every id matches `^[0-9]{8}-[0-9]{6}-[0-9a-hjkmnp-tv-z]{4}$`

#### Scenario: Two sites draw the same id
- **WHEN** a global Crawl of `one.example` holds id `20260927-140312-k3f9` and a Crawl of `two.example` starts in that second drawing `k3f9` then `m2p7`
- **THEN** the second id is `20260927-140312-m2p7`

### Requirement: Storing a Crawl creates the data folder

**In short:** creating a Crawl creates a missing data folder, never the settings file, and fails before crawling when that folder cannot be written.

Creating a Crawl SHALL create the Workspace's data folder, its `.gitignore` and its `crawls/` folder, as `010-add-workspace-and-cli-contract` defines them, when they are missing. It SHALL NOT create the settings file. When the data folder cannot be created or written, creating the Crawl SHALL fail with `workspace_not_writable`, whose `details.path` names the path that failed, before anything is crawled.

#### Scenario: First Crawl in the global Workspace
- **WHEN** a Crawl with the id `20260927-140312-k3f9` for `https://example.com/` is created in the global Workspace, and `H/.openlinx` does not exist
- **THEN** the file `H/.openlinx/workspaces/example.com/crawls/example.com-20260927-140312-k3f9.sqlite` exists

#### Scenario: No settings file is created by storing a Crawl
- **WHEN** a Crawl is created in the local Workspace `H/work/shop`, which has `.openlinx/` but no `openlinx.toml`
- **THEN** `H/work/shop/openlinx.toml` does not exist

#### Scenario: Unwritable data folder
- **WHEN** a Crawl is created in the global Workspace, and `H/.openlinx` is a file
- **THEN** creation fails with the error code `workspace_not_writable`, and `details.path` starts with `H/.openlinx`

#### Scenario: Unwritable crawls folder
- **WHEN** a Crawl is created in the local Workspace `H/work/shop`, and no new file can be created in `H/work/shop/.openlinx/crawls/`
- **THEN** creation fails with the error code `workspace_not_writable`, and `details.path` starts with `H/work/shop/.openlinx/crawls`

### Requirement: Selecting a Crawl with --crawl

**In short:** `--crawl` selects the latest Crawl by default, or a Crawl given by id or by file path, and never creates a folder or crawl file.

A Command that reads a Crawl SHALL take the global flag `--crawl` with one of these values:
- `latest`, the default
- a crawl id
- the path of a crawl file: a value that contains a path separator or ends in `.sqlite`

`latest` SHALL be the Crawl that started most recently, whatever its state. The start time is taken from the id. Among ids of the same second, the later `crawl.started_at` wins, and then the greater id, so the choice is always the same.

Only `<id>.sqlite` and `<label>-<id>.sqlite` SHALL count as Crawls.
Global selection SHALL include its flat directory and the Crawl directories
of named Workspaces. Named and local selection SHALL stay in that Workspace.
If an id under consideration has more than one file, selection SHALL fail
with `crawl_file_invalid` and a hint to give a path. Selecting a Crawl SHALL NOT create any folder or crawl file. SQLite's own `-wal` and `-shm` companions of an existing crawl file MAY appear, because a reader in WAL mode needs the shared-memory file; they never count as Crawls.

A Crawl selected by id or by `latest` SHALL be the Crawl of that id: its filename ends in its id, so a `crawl` row with another id makes the file invalid. A Crawl selected by path SHALL have the id of its `crawl` row, whatever the file is named.

Failures SHALL use these error codes:

| Code | When |
|---|---|
| `no_crawls` | the Workspace has no Crawl; the hint names `linx crawl` |
| `crawl_not_found` | no Crawl has the given id, or no file exists at the given path |
| `crawl_file_invalid` | the selected file is not a readable crawl file, or a file selected by id or `latest` holds another id; `details.file` names it |
| `invalid_value` | any other value |

#### Scenario: Latest is the most recent start
- **WHEN** `latest` is resolved in a Workspace holding `20260927-100000-aaaa`, started at `2026-09-27T10:00:00.000Z`, and `20260927-110000-bbbb`, started at `2026-09-27T11:00:00.000Z`
- **THEN** the Crawl `20260927-110000-bbbb` is selected

#### Scenario: A running Crawl can be latest
- **WHEN** `latest` is resolved in a Workspace holding `20260927-100000-aaaa`, in the state `completed`, and `20260927-110000-bbbb`, in the state `running`
- **THEN** the Crawl `20260927-110000-bbbb` is selected

#### Scenario: Two Crawls in the same second
- **WHEN** `latest` is resolved in a Workspace holding `20260927-100000-zzzz`, started at `2026-09-27T10:00:00.100Z`, and `20260927-100000-aaaa`, started at `2026-09-27T10:00:00.900Z`
- **THEN** the Crawl `20260927-100000-aaaa` is selected

#### Scenario: Only crawl files are Crawls
- **WHEN** `latest` is resolved in a Workspace holding `20260927-100000-aaaa.sqlite` and only `20260927-110000-bbbb.log` for the later id
- **THEN** the Crawl `20260927-100000-aaaa` is selected

#### Scenario: By id
- **WHEN** `20260927-100000-aaaa` is resolved in a Workspace holding that Crawl
- **THEN** the Crawl `20260927-100000-aaaa` is selected

#### Scenario: No Crawls
- **WHEN** `latest` is resolved in a Workspace with no Crawl
- **THEN** resolution fails with the error code `no_crawls`

#### Scenario: Unknown id
- **WHEN** `20260101-000000-zzzz` is resolved, and no Crawl has that id
- **THEN** resolution fails with the error code `crawl_not_found`

#### Scenario: Malformed reference
- **WHEN** `yesterday` is resolved
- **THEN** resolution fails with the error code `invalid_value`

#### Scenario: Not a crawl file
- **WHEN** `H/work/notes.sqlite`, a text file containing `hello`, is resolved
- **THEN** resolution fails with the error code `crawl_file_invalid`

#### Scenario: A missing crawl file path
- **WHEN** `H/work/none.sqlite` is resolved, and no such file exists
- **THEN** resolution fails with the error code `crawl_not_found`

#### Scenario: A crawl file that holds another id
- **WHEN** `20260927-100000-aaaa` is resolved, and the `crawl` row of `20260927-100000-aaaa.sqlite` has the id `20260927-090000-zzzz`
- **THEN** resolution fails with the error code `crawl_file_invalid`, and `details` has `expected_id` `"20260927-100000-aaaa"` and `found_id` `"20260927-090000-zzzz"`

#### Scenario: Companion files are not Crawls
- **WHEN** `latest` is resolved in a Workspace holding `20260927-100000-aaaa.sqlite` and only `20260927-110000-bbbb.sqlite-wal` for the later id
- **THEN** the Crawl `20260927-100000-aaaa` is selected

#### Scenario: A broken newest file is reported, not skipped
- **WHEN** `latest` is resolved in a Workspace holding a valid `20260927-100000-aaaa` and an empty file `20260927-110000-bbbb.sqlite`
- **THEN** resolution fails with the error code `crawl_file_invalid`, and `details.file` ends with `20260927-110000-bbbb.sqlite`

#### Scenario: Reading creates nothing
- **WHEN** `latest` is resolved from the current folder `H/work/notes`, which resolves to the global Workspace, and `H/.openlinx` does not exist
- **THEN** `H/.openlinx` still does not exist afterwards

#### Scenario: The flag defaults to latest
- **WHEN** a Command that reads a Crawl runs without `--crawl` in a Workspace holding `20260927-100000-aaaa` and `20260927-110000-bbbb`
- **THEN** it reads the Crawl `20260927-110000-bbbb`

#### Scenario: Unknown id on the command line
- **WHEN** a Command that reads a Crawl runs with `--crawl 20260101-000000-zzzz`, and no Crawl has that id
- **THEN** the exit code is 4, and the error has the code `crawl_not_found`

#### Scenario: No Crawls on the command line
- **WHEN** a Command that reads a Crawl runs in a Workspace with no Crawl
- **THEN** the exit code is 4, and the error has the code `no_crawls` and a hint that contains `linx crawl`

#### Scenario: A text file on the command line
- **WHEN** a Command that reads a Crawl runs with `--crawl H/work/notes.sqlite`, a text file containing `hello`
- **THEN** the exit code is 6, and the error has the code `crawl_file_invalid`

#### Scenario: A malformed value on the command line
- **WHEN** a Command that reads a Crawl runs with `--crawl yesterday`
- **THEN** the exit code is 2, and the error has the code `invalid_value`

#### Scenario: The flag is described as global
- **WHEN** `linx commands` runs on the test app
- **THEN** the example Command's `--crawl` option has `"global":true` and `"default":"latest"`

#### Scenario: Latest spans old files and sites
- **WHEN** global `crawls/` holds `20260927-100000-aaaa.sqlite` and named Workspaces contain `z.example-20260927-110000-bbbb.sqlite` and `a.example-20260927-120000-cccc.sqlite`
- **THEN** global `latest` resolves to `20260927-120000-cccc`

#### Scenario: A legacy id still selects its original file
- **WHEN** `--crawl 20260927-100000-aaaa` is resolved globally after a new site Crawl
- **THEN** the existing file `H/.openlinx/crawls/20260927-100000-aaaa.sqlite` is selected in place

#### Scenario: Two copies require a path
- **WHEN** `--crawl 20260927-100000-aaaa` matches `20260927-100000-aaaa.sqlite` and `shop-20260927-100000-aaaa.sqlite` in the same Workspace
- **THEN** selection fails with `crawl_file_invalid` and a hint to give the path
