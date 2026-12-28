Write one test at the named seam and see it fail for the right reason. Write
only enough code to make it pass. Keep each scenario's red and green results
separate and mark a task complete only when all its scenarios pass.
[Commit one small, green outcome](../../../CONTRIBUTING.md#commits-and-pull-requests).
Related tasks may share a commit when they can be reviewed and reverted together.
Name the task numbers in the commit and preserve the order of dependencies.

Follow the [check schedule](../../../CONTRIBUTING.md#checks) for affected tests,
quick checks and full runs. During `100-add-installers`, the focused installer
rule applies. Keep Standards and Spec reviews for each group and the required
PR, candidate and publication checks.

Seams (docs/testing.md):
- **[3+6]**: crawl the fixture site through the Crawl Service, with test extractors added to `020`'s `default_hooks()`, then read the documented tables read-only
- **[CLI]**: seam 1, `CliRunner`
- **[Subprocess]**: seam 1, a real `linx` process

Group 1 is the benchmark, run against `020`'s in-process executor. Groups 2–4 build the pool, which is unconditional in v0.1 (the user's decision of 2026-10-11).

**v0.1 qualification**

[CI run 52042882507](https://github.com/openlinx/openlinx/actions/runs/52042882507)
used workflow `81328396` to test source `ea85c11e`. All nine suites and
the coverage gate passed on Windows, macOS and Linux with Python 3.12–3.14.
The results and the Standards and Spec reviews of groups 2 and 3 cover only
that source. Tasks 1.1, 1.3 and 5.1 cite earlier measurements. This run did
not repeat the benchmarks.

## 1. The 10k HTTP release baseline

- [ ] 1.1 Benchmark: add `scripts/crawl_500k.py` with a seeded synthetic site supporting up to 500,000 Pages, which injects a share of the hostile fixtures' faults, deeply nested `<div>` Pages over the deadline and Pages that end their worker included; the site records its injected counts, has a latency option and a direct mode (design D6). It records URLs per second, peak memory, machine-wide CPU and clock frequency, the crawl file's size with each table's share, the WAL peak, and the share of the crawl process's CPU time spent in page preparation, and it fails a run that crashes, grows its memory, or leaves a URL unaccounted for in `urls`. Check it locally on the 10,000-Page HTTP fixture with `nested_divs` and `ends_worker` disabled for both executors. Both ~500k-URL runs follow v0.1.
  The release HTTP run accounted for all 12,175 URLs, with 9,990 parsed
  Pages and ten injected HTTP 500 outcomes. The accepted run uses Links layout A.
  The separate [full-pipeline qualification](../../../docs/benchmarks.md#v01-full-pipeline-http-qualification)
  used layout C and live readers.

- [x] 1.2 Docs: run the 10,000-Page HTTP baseline against `020`'s in-process executor, and record its results, the machine and the commit in `docs/benchmarks.md`.
- [x] 1.3 Check: the crawl-file layout variants (design D6). For the `links` layout, if `030`'s task 10.1 has already chosen it, record that choice; otherwise run 10.1's four layouts and decision rule, and record the choice in the "Links layout" section of `docs/benchmarks.md`, which 10.1 then takes. Also measure a 16 KB page size, a zstd dictionary for stored HTML, and the WAL size of a ~100k-Page run without a concurrent reader, and record them.
  The four-layout experiment selected layout C (`WITHOUT ROWID` with
  `(target_url_id, type)`), at 60.10 attempted Pages/s in the pooled Writer
  trials. See [Links layout](../../../docs/benchmarks.md#links-layout).
  The 16 KiB, zstd dictionary and 100k no-reader WAL results are recorded in
  [SQLite and HTML storage experiments](../../../docs/benchmarks.md#sqlite-and-html-storage-experiments).

- [ ] 1.4 Review: run the code-review skill on group 1's commits, and refactor during review with the required checks green.

## 2. Page preparation in worker processes

- [x] 2.1 [3+6] Drive "Pages are parsed outside the crawl process".

  Done when: the pool executor in `openlinx.crawl.pages.parse_pool` implements `020`'s `PageExecutor.prepare(url, response)` with its own `spawn` workers, one Page per worker at a time; each worker starts with the settings snapshot and the registered extractors, and a work item carries only the URL and its response (design D1); extractors and handlers are unchanged.
- [x] 2.2 [CLI] Drive "The number of parse workers is reported" and "In-process Crawl reports no parse workers".
  Check `crawl_started.data.parse_workers` against the default count from D1 (including
  the 62-worker limit on Windows before Python 3.13) and `0` for `--in-process`.
  `psutil` is a runtime dependency for `openlinx.crawl.pages.parse_pool` and
  `openlinx.crawl.pages.parse_guard`. Keep it off the CLI startup path and verify
  `tests/cli/test_startup.py` still passes.
- [x] 2.3 [Subprocess, Windows in CI] Drive "Pages are parsed in worker processes on Windows (Windows)".
- [x] 2.4 Docs: document the parse pool (start method, worker count, the snapshot sent once when a worker starts, the unchanged extractor interface) in `docs/architecture.md`.
- [x] 2.5 Review: run the code-review skill on group 2's commits, and refactor during review with the required checks green.

## 3. Bounded queue and crash containment

- [x] 3.1 [3+6] Drive "Fetching waits for slow parsing". Check the global request cap + 2 × `parse_workers` and the per-host bound of `--concurrency` + 2 × `parse_workers` (design D2).
- [x] 3.2 [3+6] Drive "A crashed worker is recorded": a dead worker's one Page is `worker_crashed`, and the worker is replaced (design D3).
- [x] 3.3 [3+6] Drive "The Crawl continues after a worker crash".
- [x] 3.4 [3+6] Drive "A Page that takes too long to prepare is recorded": `PREPARE_DEADLINE_SECONDS`, from the moment a worker takes the Page; the worker over it is killed and replaced, and the URL gets `parse_timeout` (design D8).
- [x] 3.5 [3+6] Drive "The Crawl continues after a preparation timeout".
- [x] 3.6 [3+6] Drive "Other Pages are not charged for a preparation timeout".
- [x] 3.7 Docs: document the queue bound, crash handling and the preparation deadline (its value, and why it is a constant) in `docs/architecture.md`.
- [x] 3.8 Review: run the code-review skill on group 3's commits, and refactor during review with the required checks green.

On Linux at `cbfedcdb`, the pool, queue and CLI startup checks passed,
including worker replacement after a crash or deadline. With two workers
and a per-host limit of five, an additional run with 50 linked Pages and
one second of preparation per Page peaked at nine outstanding Pages.
The three Linux interrupt checks passed.

## 4. Shutdown and Windows consoles

- [x] 4.1 [Subprocess] Drive "No parse worker outlives a completed Crawl": the owner closes each worker's work socket and joins it (design D4).
- [x] 4.2 [Subprocess] Drive "An interrupt ends the parse workers": the owner handles the interrupt, and a worker still preparing a Page when the grace period of `020`'s `StopSignal` ends is killed, its URL left `queued`.
- [x] 4.2a [Subprocess, Windows in CI] Drive "Ctrl+Break ends the parse tree during Windows bootstrap" with targeted and broadcast events for the guardian, an initial worker and a replacement. Check console isolation, redirected streams, native exit status and Store recovery. Include no-signal and negative controls for inherited consoles and missing early shutdown.
- [ ] 4.2b [Windows foreground console] Exercise keyboard Ctrl+C and Ctrl+Break during bootstrap and during Page preparation. Check the same interrupt stop, exit bound, window visibility and Store outcome on the exact candidate.
- [x] 4.2c [Subprocess, Windows in CI] Hold a child in bootstrap and send a second Ctrl+Break after the first reaches `stopping`. Verify the owner's exit 130, no surviving parse child within 10 seconds, the last committed Store rows, and a fresh two-Page recovery Crawl.
- [x] 4.3 [Subprocess, Windows in CI] Drive "Parse workers open no console window (Windows)".
- [x] 4.4 Docs: document shutdown and Windows console behaviour, including `CREATE_NO_WINDOW` and Job ownership from process creation, in `docs/architecture.md`.
- [ ] 4.5 Review: run the code-review skill on group 4's commits, and refactor during review with the required checks green.

On `ea85c11e`, all three Windows jobs passed the targeted and broadcast
Ctrl+Break tests for 4.2a and 4.2c. Each job passed the no-signal and grace
controls and detected both mutations (inherited console and missing early
shutdown). The eight physical keyboard checks in 4.2b remain open.

## 5. Change check

- [ ] 5.1 Rerun the 10,000-Page HTTP fixture with the default pool and record the results next to the in-process baseline in `docs/benchmarks.md`. The comparison with each D6 variant (the Writer's URL-to-ID cache and the Link extractor's fast paths) is deferred. Record those results alongside the baseline when the series is complete.
  The default four-worker Crawl on layout A matched the in-process run
  across 3,976,427 Link rows and passed the Crawl-process RSS growth limit
  (56,274,944 of 67,108,864 bytes).
  [HTTP results](../../../docs/benchmarks.md#http-crawl-with-10000-seeded-page-urls)
  record the conditions for both runs. No [D6 series](../../../docs/benchmarks.md#excluded-d6-trials-2026-12-12)
  completed all six trials. Keep the cache and extractor comparisons open
  until a single uninterrupted series passes the same checks.

- [x] 5.2 Verify that every `#### Scenario:` in `specs/crawl-performance/spec.md` has exactly one test named after it.
- [x] 5.3 Verify that the whole suite passes in CI on Windows, macOS and Linux × Python 3.12–3.14 with the coverage gate.
- [ ] 5.4 Review: run the code-review skill on the whole change against `specs/crawl-performance/spec.md`, and refactor during review with the required checks green.

## After v0.1 publication

- [ ] Repeat the in-process baseline and pool runs at ~500,000 URLs on the full pipeline. Verify all outcomes, record RSS, WAL, table sizes and concurrent Issues latency, and sweep worker counts as specified in D6. Record the machine and exact revision in `docs/benchmarks.md`.
