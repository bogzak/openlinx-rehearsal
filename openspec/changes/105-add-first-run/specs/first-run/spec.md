## Purpose

Tell the user what the installer verified and how to try a small Crawl on
Linux, macOS and Windows. The examples leave the first request to the user.

## ADDED Requirements

### Requirement: Next steps after installation

**In short:** Only a successful real installation ends with a guide to the first Crawl.

After version verification, Doctor and all requested Skill installations
succeed, both scripts SHALL print one final message on stdout. The message
SHALL start with `OpenLinx <version> installed` using the verified executable's
version, include `Doctor  Passed` and the Skill outcome, then show these
lines in order. Any PATH instruction needed for the current shell SHALL
precede the examples.

~~~text
Try a Crawl
  linx crawl https://example.com/ --max-urls 10
  linx summary --format table
  linx issues --format table

More commands
  linx --help
~~~

The scripts SHALL NOT execute the examples. Help, dry runs and exits 1, 2
and 10 SHALL omit the final message and retain their plans or diagnostics.

#### Scenario: Successful local wheel on Linux or macOS
- **WHEN** `sh scripts/install.sh --no-skill --package <wheel>` succeeds for version `0.1.0rc1` with the tool folder off PATH
- **THEN** stdout contains the current-shell `export PATH=` line before the examples and one `OpenLinx 0.1.0rc1 installed` message with `Doctor  Passed` and the four commands above
- **AND** exit is 0 and no Crawl is created

#### Scenario: Windows keeps a newer version
- **WHEN** `install.ps1 -NoSkill` for `0.1.0rc1` verifies an existing `0.1.0rc2` with the tool folder off PATH and Doctor succeeds
- **THEN** stdout includes the current-shell `$env:Path =` instruction before the examples and exactly one `OpenLinx 0.1.0rc2 installed` message with the same four commands
- **AND** the caller receives status 0 and no Crawl is created

#### Scenario: Preview
- **WHEN** `sh scripts/install.sh --dry-run` or `install.ps1 -DryRun` prints a successful plan
- **THEN** stdout contains `would run:` and neither `Doctor  Passed` nor `Try a Crawl`

#### Scenario: Doctor failure
- **WHEN** a real installation with Skill offers disabled encounters a failed Doctor check for a malformed Workspace
- **THEN** status is 10, the failed check remains visible and stdout omits the final message

#### Scenario: Requested Skill fails
- **WHEN** an accepted Skill cannot be written because its parent is a regular file
- **THEN** status is 1, stderr includes `error:` and `hint:` and stdout omits the final message

### Requirement: Skill outcome in the final message

**In short:** A user can tell which agents received a Skill in this run.

Both scripts SHALL report `Skill   Skipped` for disabled offers and
`Skill   No agent detected` if detection found neither agent. Otherwise
the message SHALL name each detected agent and report `Installed` after a
successful write, `Preserved` for an existing destination and `Skipped`
for a declined or deferred offer. A pre-existing path alone SHALL NOT count
as a working Skill. Existing instructions for deferred installation SHALL
remain available.

Exactly when this run installed at least one Skill, the message SHALL
include `Ask your agent` and a single sample request to Crawl
`https://example.com/` with a 10-URL limit, show the Crawl summary and list
any Issues found.

#### Scenario: One Skill installed and another preserved
- **WHEN** `--yes` or `-Yes` preserves an edited Claude Code destination and successfully writes the missing Codex Skill
- **THEN** the message includes `Claude Code  Preserved`, `Codex  Installed` and one `Ask your agent` example

#### Scenario: No Skill requested
- **WHEN** `--no-skill` or `-NoSkill` suppresses offers with Codex present
- **THEN** the message includes `Skill   Skipped` and omits `Ask your agent`

#### Scenario: Existing destination only
- **WHEN** the sole detected agent is Codex and its destination is an empty directory
- **THEN** the message includes `Codex  Preserved` and omits `Ask your agent`

#### Scenario: Offer deferred
- **WHEN** only Claude Code is detected with no Skill, terminal or automatic acceptance
- **THEN** stdout includes `linx skill install --target claude --require-missing`, the message includes `Claude Code  Skipped` and it omits `Ask your agent`

#### Scenario: No agent found
- **WHEN** neither agent is detected during a successful real installation with offers enabled
- **THEN** the message includes `Skill   No agent detected` and omits `Ask your agent`
