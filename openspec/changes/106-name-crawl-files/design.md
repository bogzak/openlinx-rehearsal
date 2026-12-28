## Context

A Crawl is a portable SQLite file (ADR-0002). A detached parent reserves
the log before its child creates the database. Queries and control Commands
must agree with both processes on the id and the resolved file identity.

## Goals / Non-Goals

Recognise the site in the file browser and keep existing references useful.
The label is a filename component. It does not change the schema, the Seed,
the Scope or the rules for trusting a copied database.

## Decisions

### D1. Keep the id as the final component

**In short:** The host or a supplied name precedes the complete id.

The readable prefix comes from the normalised first Seed. Redirections and
the URL path cannot change it. A bounded ASCII component also works on
case-insensitive filesystems. A reversible form for IPv6 and a short digest
for unusually long or unsafe hosts avoid turning arbitrary URL text into
paths. A free-form replacement for the entire filename would lose the id
needed to select a Crawl without opening every database.

### D2. Route a new Crawl before loading settings

**In short:** A named Workspace owns its settings and files under the global data folder.

When a Crawl would use the global Workspace, the Seed selects a named
Workspace. A supplied name has the same layout. A named settings file
replaces the global fallback as a whole. Merging files could bring unrelated
credentials into a configured site. For local projects the normal Workspace
continues to own all their Crawls, even across domains. Doctor treats an
explicit target like a Seed and keeps its default network check global
when there is no local or explicit Workspace. A read without
a Seed can select a name or search globally. No last-used-site pointer
can go stale or switch a Command to another user's active project.

### D3. Share discovery and reservation

**In short:** Resolve the id from the filename and carry the selected path to the writer.

Enumerate the flat directory and at most one level of named Workspaces.
Use the suffix for ordering, then open only the latest candidates for
sub-second ordering and identity checks. One parser handles old and new names.
If two files claim the same id, a path disambiguates them. A second database,
hard link or symlink index could outlive the file and complicate recovery.

Names share the global id space. Reserve ids exclusively across sites and
check existing files, logs and claims, including old ones. Keep writer claims
and logs beside the database and keyed by id so a copied or renamed file
retains the existing control protocol. A detached child must use the location
its parent reserved, even if discovery changes while spawning.

## Risks / Trade-offs

- Global selection may inspect many filenames. It does no recursive walk and
  opens no older database to identify a label.
- A generated name could select a redirect. Reject links and Windows reparse
  points in managed paths before reading settings or writing data. Explicit
  file paths retain the existing file identity checks and trust assumptions.
- The host becomes visible in backups and filenames. Use explicit labels for
  both components when that matters. The file itself still contains the Seed.

## Migration Plan

Ship the reader with the writer. Leave old files, journals, claims and logs
in place. Older versions can open a closed, compatible file by explicit path.
Use the CLI and service/Store seams (1 and 2) and the existing local HTTP
fixture (3) for foreground and detached runs. No new test seam.
