## 1. Recognisable Crawl files in existing Workspaces

- [x] 1.1 At seam 2 drive "Location of a crawl file", "An international host has a portable filename" and "IPv6 names on Windows" from red to green, including long and reserved host components.
- [x] 1.2 At seam 2 drive "By id", "Two copies require a path", "A legacy id still selects its original file" and latest selection with both layouts. Preserve id validation and the unpublished-file rule.
- [x] 1.3 At seams 1 and 2 drive "A name cannot escape the Workspace" and a local Crawl label through the CLI. Keep the id and reject invalid input before writes.
- [x] 1.4 Update docs/crawl-store.md and docs/crawling.md with the file contract, explicit labels and migration by path. Check examples against the returned crawl_file.
- [ ] 1.5 Review this group's commits for Standards and Spec, address findings with focused tests and follow CONTRIBUTING.md#checks.

## 2. Group sites and keep control of a Crawl

- [ ] 2.1 At seams 1 and 2 drive "Initialise a named Workspace without a Seed", "A named root is also a Workspace by path", "Missing named Workspace on read" and "A linked site cannot redirect a write". Verify named and local discovery.
- [ ] 2.2 At seam 1 drive "Named Workspace is a global flag", "A path and a name conflict" and "Reserved device names on Windows". Verify consistent selection and CLI metadata.
- [ ] 2.3 At seams 1 and 2 drive "First Crawl in the global Workspace", "A named Workspace inherits global settings", "Site settings take precedence" and "A supplied label keeps the id". Retain local paths and settings precedence.
- [ ] 2.4 At seam 2 drive "Latest spans old files and sites" and "Two sites draw the same id". Verify reservations, log and claim collisions, explicit selection and no writes on read.
- [ ] 2.5 At seams 1–3 drive "A detached Crawl uses its reserved file" with the local HTTP fixture. Exercise Status, Stop and Resume with new and legacy paths and a changed Workspace during launch.
- [ ] 2.6 Align Workspace and CLI docs, examples, architecture and test navigation. Verify that scripts and Skill guidance use the reported paths.
- [ ] 2.7 Review this group's commits for Standards and Spec. Confirm scenario coverage, address findings and use the coordinated PR checks in CONTRIBUTING.md#checks.
