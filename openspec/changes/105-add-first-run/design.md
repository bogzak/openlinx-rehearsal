## Context

The [proposal](proposal.md) joins two existing points in the user journey.
The installer already knows the outcome of each step. The CLI already routes
an empty invocation and explicit help through the same callback. Both can
suggest the same small Crawl without running another Command.

## Goals / Non-Goals

Keep shell examples copyable, the CLI light and the user in control of the
first network request. Avoid a first-use marker, an interactive wizard and
any dependency between the installed CLI and the installer source tree.

## Decisions

### D1. Select the view in the help callback

**In short:** Choose the guide only for root help on the actual stdout terminal.

Keep the no-argument rewrite and the eager option callbacks in
`openlinx.cli.runner`. At the root, use `Invocation.command` and the same
product name and version as `--version`. Ask `Output` about its own binary
stream. Stdin may still be carrying a script, and stderr can be redirected
independently. Checking either one would select the wrong view.

Keep `ctx.get_help()` plus its existing newline for all other cases. A global
Typer formatter would also affect nested help and redirected text. Both
paths use the same UTF-8 writer, flush and exit. Do no Workspace discovery,
Skill lookup or input reads in the guide.

### D2. Lay out complete lines before styling the name

**In short:** A pure renderer chooses between two small layouts and emits one string.

Keep terminal detection in `openlinx.output`. Read the terminal size from the
output descriptor. Use wide spacing at 80 columns or more and compact
spacing below that or when the size is unknown. A simple terminal or a
console with uncertain glyph support replaces just the artwork with the
plain name. Preserve the full HTTPS example on a wide console. Use colour
only with known support and honour `NO_COLOR`. Leave console modes alone.
This avoids an extra rendering dependency on the help path.

Use the visible root names from the CLI to check the four groups. Fall back
to full help if a build has different Commands. A fixed list alone would
silently hide an extension. Test the shipped groups against the literal
names in the [CLI delta](specs/cli-contract/spec.md).

The proposed wide view uses six rows of block letters with a double-line
shadow. On a colour terminal the name alone shades from yellow to amber.
The rest uses the terminal's default colours. This example assumes
single-cell drawing characters and an 80-column terminal.

~~~text
 █████╗  ██████╗  ██████╗ ███╗ ██╗ ██╗     ████╗ ███╗ ██╗ ██╗  ██╗
██╔══██╗ ██╔══██╗ ██╔═══╝ ████╗██║ ██║     ╚██╔╝ ████╗██║ ╚██╗██╔╝
██║  ██║ ██████╔╝ █████╗  ██╔████║ ██║      ██║  ██╔████║  ╚███╔╝
██║  ██║ ██╔═══╝  ██╔══╝  ██║╚███║ ██║      ██║  ██║╚███║  ██╔██╗
╚█████╔╝ ██║      ██████╗ ██║ ╚██║ ██████╗ ████╗ ██║ ╚██║ ██╔╝╚██╗
 ╚════╝  ╚═╝      ╚═════╝ ╚═╝  ╚═╝ ╚═════╝ ╚═══╝ ╚═╝  ╚═╝ ╚═╝  ╚═╝
0.1.0rc1 · Crawl a website and find SEO issues.

First Crawl
  Start       linx crawl https://example.com/ --max-urls 10
  Summary     linx summary --format table
  Issues      linx issues --format table

Usage: linx [OPTIONS] COMMAND [ARGS]...
  --version  Print version   --help  Show help

Commands
  Crawl    crawl status resume stop
  Review   summary issues pages page
  Inspect  rules schema sql commands
  Setup    init doctor skill
  More help  linx <command> --help
~~~

At 40 columns, place each label on the preceding line. The bare Seed uses
the CLI's default HTTPS scheme. The longest example for `openlinx` takes
all 40 cells, so remove its indentation. Wrap the longer usage line at a
space and use the blank row before it to stay within 22 lines.

~~~text
OpenLinx 0.1.0rc1
Crawl a website and find SEO issues.

First Crawl
  Run a small Crawl
    linx crawl example.com --max-urls 10
  Review the summary
    linx summary --format table
  See Issues by Rule
    linx issues --format table

Add --help to a command for details.

Usage: linx [OPTIONS] COMMAND [ARGS]...
  --version  Print version
  --help     Show help

Commands
  Crawl    crawl status resume stop
  Review   summary issues pages page
  Inspect  rules schema sql commands
  Setup    init doctor skill
~~~

### D3. Summarise the work already done

**In short:** Each script prints the final message only on its real success path.

In sh, use the verified version and final status after `offer_skills`.
In PowerShell, use the checked version and the final Doctor status after the
agent loop, inside the real-install branch. Preserve the existing failure
handlers, output encoding restoration and the caller's exit status. A common
exit handler would also see successful plans and help requests.

Keep the existing shell-specific PATH instruction before the examples.
Record each detected agent's outcome as it happens. A directory can contain
local edits or unrelated files. Only a successful Skill install warrants
the agent example. Reporting an existing destination as preserved avoids
reading its contents or promising a usable Skill. Calling the installed CLI
again to render this message would also fail with older supported wheels.

## Risks / Trade-offs

- A terminal reader may expect `Usage:` first → document full redirected help
  and keep the original generator for that path.
- A terminal can give drawing characters two cells → choose the plain name
  where width or support is uncertain. Allow natural wrapping below 40 columns.
- Installers and CLI can drift → compare all three against the same copyable
  commands in the [installation message](specs/first-run/spec.md).

## Verification and rollout

Use [CLI seam 1 and install seam 8](../../../docs/testing.md#seams). Exercise
terminal output with a real pseudo-terminal or Windows console, and compare
piped output to the pre-change help under identical conditions. Extend
existing local-wheel cases with final-message assertions. No new seam or
test double is needed.

Include both scripts with the wheel before release qualification. Reverting
the help and final-message changes needs no data migration or user action.
