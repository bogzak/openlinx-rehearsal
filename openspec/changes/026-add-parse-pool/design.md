The default pool prepares Pages in separate processes. `linx crawl --in-process` uses the same Page preparation in the Crawl process for reference runs.

## Context

See proposal.md (Why) for the motivation. The approach is shaped by these constraints:

- **`020-add-crawl-core`** provides the following interfaces.
  - **Page preparation** (`020` D9) is `prepare_page(url, response, settings)` in `openlinx.crawl.pages.preparation`, one pure, module-level function of a URL, its `FetchResult` and the settings snapshot, `PageSettings`, that its worker received once at start (the robots token, `--strip-params`, the `ScopeRules`, and registered extractors with their settings, such as `030`'s `content_area`). It decodes, parses once, runs the link extractor, the registered extractors and the robots directives parser, and returns one frozen msgspec record, `PreparedPage`. `PageInput` sits beside it.
  - **The executor seam.** The Engine calls `start(settings)` on the `CrawlContext`'s `PageExecutor` once the Seed's Scope is settled, then `prepare(url, response)` for each response to parse. The Crawl closes the executor on exit. Both the pool and `InProcessExecutor` implement the Protocol in `openlinx.crawl.pages.preparation` (`020` D15).
  - **`Hooks`** (`020` D9) is a frozen dataclass of tuples in the `CrawlContext`: extractors, per-response handlers and post-crawl passes, listed by `default_hooks()`. Extractors are module-level functions from the parsed tree, a `PageInput` and their own configuration to a msgspec struct, so a worker process imports them by name. Per-response handlers turn a `UrlResult` into store rows; they run in the crawl process for every URL that reaches a final state, so they stay there. A test adds its own extractors and handlers to `default_hooks()` and passes them to the Crawl Service.
  - **The link extractor** returns `DiscoveredLink` values with a non-nullable normalised target (a malformed reference is dropped) and an `ordinal`, the Link's place in document order. It takes an `is_internal: Callable[[NormalizedUrl], bool]` and imports nothing of the Scope; page preparation passes the one built from the snapshot's `ScopeRules`.
  - **`ScopeRules`** can include compiled patterns for `--include` and `--exclude`. The strings-only snapshot measured about 134 bytes when pickled. The Public Suffix List behind `subdomains` is loaded lazily, once per process, on the first lookup (about 56 ms), so each worker that needs it loads it once.
  - **`parse_error`** already lists `worker_crashed` and `parse_timeout` for this change (`020` D18). Both keep `parsed` = 0, because nothing came out of the worker; a registered extractor that raises inside page preparation is not a crash, and `020` records it as `parsed` = 1 with `extractor_error`, following the Page's Links (the user's decision of 2026-10-14), and the `StopSignal` gives requests in flight a grace period of 10 seconds.
- **ADR-0006:** page preparation's per-response records, which cross the pool (`DiscoveredLink`, extractor outputs, the page-preparation record) or are built beside them in the worker (`PageInput`), are frozen `msgspec.Struct`s. They cross the process boundary as they are, and pickle about twice as fast as slotted dataclasses.
- **Platforms:** Windows only has `spawn`. Python 3.14 changes the default start method on Linux to `forkserver`. `fork` in a process with threads is unsafe on macOS.
- **`060-add-crawl-control`** starts background Crawls with CREATE_NO_WINDOW, which is approved.
- **The pool is unconditional in v0.1** (the user's decision of 2026-10-11). The benchmark measures and sizes it; it does not decide whether it is built.

## Goals / Non-Goals

**Goals:**
- Compare the in-process executor with the pool on the seeded 10k HTTP release fixture. Repeat both at ~500k URLs after v0.1.
- The same page preparation and extractor code runs in workers, unchanged, and behaves identically on every OS.
- Bounded memory, crash containment, and a clean shutdown.

**Non-Goals:**
- Parallel fetching, which is already asyncio.
- Tuning flags. The worker count is automatic in v0.1.

## Decisions

### D1. Own `spawn` worker processes behind `020`'s seam
- **The workers** use `spawn` on every platform. Each of the `n` workers has its own work socket and prepares one Page at a time.
- **Their number:** `n = max(1, cores − 2)`, the verdict of the writer prototype of 2026-10-11 on the maintainer's laptop (8 physical cores, 6 workers). `cores` is `psutil.cpu_count(logical=False)`, or `os.cpu_count() // 2` when `psutil` cannot tell. On Python 3.13 and later, `os.process_cpu_count()` caps `cores` when available. If both physical and logical counts are unknown, the pool starts one worker. On Windows before Python 3.13 the wait-handle limit caps the resulting `n` at 62. The post-release re-run at ~500k URLs sweeps smaller counts and may lower the default (D6).
- **Runtime dependency.** In `openlinx.crawl.pages`, `parse_pool` uses `psutil` for the physical core count and `parse_guard` uses it to identify the owner and workers independently of open channels. `default_page_executor()` imports the pool lazily to keep `psutil` off the CLI startup path (`tests/cli/test_startup.py`).
- **The pool executor** implements `020`'s `PageExecutor.prepare(url, response)`: it hands the URL and its response to an idle worker, or queues it until one is idle, and awaits the page-preparation record. A separate asyncio task reads each worker's notices and result over its socket, so a slow transfer cannot delay another worker's deadline (D8). The engine and the extractors do not change.
- **The settings snapshot (`PageSettings`)** includes the registered extractors. The pool sends it once over each worker's socket at startup, including for replacements. Each work item then carries only the URL and its `FetchResult`. The worker's loop keeps the settings in local variables for its life, so the worker module holds no state. POSIX workers ignore SIGINT. Windows children are isolated from the Crawl's console at creation (D5).
  - *Alternative:* `functools.partial(prepare, snapshot)` per submit. It pickles the snapshot, its compiled patterns and the extractor list with every response. Rejected.
- **Why own workers rather than `concurrent.futures.ProcessPoolExecutor`:** the executor knows which worker holds which Page and since when, so it can end exactly the worker over its deadline (D8) and charge a crash to exactly one URL (D3).
  - *Alternative:* `ProcessPoolExecutor`, recreated after a crash or a deadline. It needs less code of ours, but it cannot end one worker (3.14's `kill_workers()` ends them all), so every timeout would end every worker and resubmit their Pages, paying about 1 second of `spawn` on Windows each time; it marks a future as running when the item enters its call queue, not when a worker takes it, so a deadline could not start at the take; and one dead worker fails every pending future, which needs a serial phase to find the culprit. Rejected: the code it saves moves into workarounds.
- **Why `spawn` everywhere:** one start method means one behaviour to test. The cost is paid once per Crawl, and once per replaced worker: about 1 second on Windows while a worker imports selectolax and the extractors. The initial workers start after the Seed's Redirect Chain settles the Scope.
- *Alternative:* `forkserver` on POSIX. It is faster to start, but it behaves differently per OS. Rejected.
- *Alternative:* threads. selectolax releases the GIL only partly, and pure-Python extractors would still contend. Rejected.

### D2. The work item and the bounded queue
- **The work item:** the URL and its `FetchResult`, as `prepare_page` takes them. The result is the `PreparedPage`, as the in-process executor returns it, which the engine hands to the per-response handlers in the crawl process.
- **Bounded queue.** `RequestLimits` gives the Engine `cap + 2 × n` permits globally, where `cap = min(100, max(20, 4 × concurrency))`. With the pool, each host also has room for `concurrency + 2 × n` tasks. A task keeps its room through Page preparation until submission to the Writer, even though its HTTP request slot is already free. During retry backoff it keeps its global permit and releases its host reservation until it retries.

### D3. Crash containment
A crash (a segfault in a native parser, or `os._exit`) normally closes the worker's socket. On POSIX, the executor also checks for process exit because a descendant can keep the socket and sentinel open. If a worker dies with a Page assigned, the executor takes these steps.
1. records the one Page that worker held as `worker_crashed`
2. starts a replacement worker with the same arguments
3. goes on; no other Page is touched, because each worker holds one Page at a time

Each crash therefore costs one URL and one worker start.
- *Alternative:* recording every Page in flight as `worker_crashed`, as a broken `ProcessPoolExecutor` would. That punishes innocent URLs. Rejected.

### D4. Shutdown
- **Normal end and stop:** on a normal end, and on a stop (an interrupt, or `060`'s stop request), the engine stops submitting and waits for the Pages in flight, as part of the grace period `020`'s `StopSignal` gives requests in flight. The executor then closes the workers' work sockets and joins the workers. A worker still preparing a Page when the grace period ends is killed, and that URL stays `queued`, as `020` leaves a request cancelled before its submit. The Crawl handles the interrupt and ends the workers in order.
- **A second interrupt** can end the Crawl process immediately. On POSIX the guardian observes the owner's exit independently of the work channels and ends the workers. On Windows the owner's Job handles close (D5). The spec gives the children 10 seconds after the Crawl exits.

### D5. Windows consoles
- **Window and interrupt isolation:** the guardian, initial workers and replacements start with `CREATE_NO_WINDOW`, outside the Crawl's console. A console-wide Ctrl+Break reaches every process group attached to that console, so a separate process group alone leaves children exposed to broadcasts during bootstrap. The foreground Crawl handles both targeted and broadcast Ctrl+Break. `060` also uses `CREATE_NO_WINDOW` for the background Crawl itself.
- **Ownership from creation:** `CreateProcessW` assigns each child to a kill-on-close Job through `PROC_THREAD_ATTRIBUTE_JOB_LIST`. The owner holds the Job handle, so abrupt owner exit terminates the child even before Python reads the bootstrap data. The launcher passes only its selected bootstrap handles and standard streams. File and pipe streams stay usable, and missing or console-backed streams use the null device.
- **Native checks:** enumerate visible child windows for a Crawl without a visible console. While bootstrapping the guardian, an initial worker or a replacement, verify console membership and redirected streams, exercise targeted and broadcast Ctrl+Break, and check child termination on abrupt owner exit as well as an orderly stop.

### D6. The 10k HTTP release fixture and post-release scale measurements
- **The HTTP fixture** serves a synthetic site of a specified size (10,000 Pages for release qualification and 500,000 for the post-release run). `scripts/crawl_500k.py` runs `linx crawl --in-process` and `scripts/crawl_pool_cli.py` runs the default pool against the same fixture. Both leave `--max-urls` uncapped.
- **The site is seeded:** one seed gives the same pages, Links and faults on every run, and the script records how many Pages carry each injected fault and each Issue of `040`'s v0.1 Rules, so a run is checked by counts, not only timed. An option adds a response latency per request.
- **The planned direct mode** writes the same site into a crawl file through the store's units, with no HTTP, so `040`'s Rule queries and `050`'s `summary` can be measured on 500k URLs in minutes instead of hours.
- **Post-release scale soak test** (ROADMAP, Robustness rule): the site injects a share of the hostile fixtures' faults, including deeply nested `<div>` Pages over the deadline (D8) and Pages that end their worker, and a run passes only if it ends with no crash, flat memory, and every URL accounted for in `urls`.
- **What it records:** URLs per second, peak memory of the crawl process and of each worker, machine-wide CPU and clock frequency, the crawl file's size with each table's share, the WAL peak, and the share of the crawl process's CPU time spent in page preparation.
- **Where it runs:** by hand, on a stated machine, never in CI or `scripts/check.py` (`docs/benchmarks.md`).
- **The runs:**
  - the v0.1 in-process baseline and default pool run on the same 10k HTTP fixture, both with `nested_divs` and `ends_worker` disabled because the in-process executor cannot contain them. The paired results use Links layout A. The [full-pipeline qualification](../../../docs/benchmarks.md#v01-full-pipeline-http-qualification) with layout C and live readers is separate.
  - the crawl-file layout variants the store benchmark of 2026-10-10 left out (task 1.3, ROADMAP 026): the `links` layout, unless `030`'s task 10.1 has chosen it already, by 10.1's four layouts and decision rule, so that whichever runs first settles it once; a 16 KB page size; a zstd dictionary for stored HTML; and the WAL size of a ~100k-Page run without a concurrent reader
  - the **deferred** 10k HTTP comparison (task 5.1) of these pool variants, each against the same run without it (decided 2026-10-14: measured here, not built in `020`):
    - a bounded `url` → id LRU cache in the writer (for example 50,000 entries, cleared when a batch rolls back), which skips the `urls_url` lookup for the navigation and footer Links every Page repeats. If it wins, `030`'s group 10 builds it, sharing the writer's rollback hook of `030`'s task 10.2 (ruled 2026-10-14)
    - in the link extractor: a cheap `//` check before `urlsplit`, skipping `urljoin` for an absolute reference already in `020`'s `NORMAL_FORM`, and `gc=False` on `DiscoveredLink`
  - **after publication**, repeat the in-process baseline and pool run at ~500k URLs on the full pipeline (ROADMAP, Build order), with the same script: it sweeps the worker count up to physical cores − 2, subject to the limits in D1, and keeps the count that gives the most Pages/s while the writer is never short of CPU; reports `response_headers`' share of the file, which over 10% limits that table to Internal URLs; and measures `040`'s live Issues during the Crawl (`040` D16: the full list under 30 s, `page <url>` under 1 s) and their effect on WAL checkpoints.
- **Method:** runs of variants are interleaved and the minimum is kept, each stage starts from a fresh crawl file, counts are preferred to wall time, and the rows of retracted runs stay in `docs/benchmarks.md`. The maintainer's laptop varies by up to half between runs made at different times, and its absolute numbers by about six times with its CPU state, so the script records and pins that state (power plan, clock frequency) for every run.
- **Results:** recorded in `docs/benchmarks.md`, with the machine and the commit, so later changes can compare.

### D7. The benchmark sizes the pool; it does not gate it
- The pool is built in groups 2–4 whatever the baseline shows (the user's decision of 2026-10-11). The baseline is the number the pool is compared with, and the post-release worker-count sweep tunes it (D6).
- *Alternative:* the earlier draft's gate, building the pool only if the baseline showed page preparation as the bottleneck. Rejected by the user's decision: in the writer prototype, preparing one Page in the loop took about 26 ms, which alone caps a Crawl at a few dozen Pages per second, and the pool must land before the slice's end-to-end test.

### D8. A deadline for preparing one Page
- **Why:** lexbor parses deeply nested `<div>` elements super-linearly: 20,000 levels take 0.44 s, 100,000 levels about 80 s of CPU for a 1.1 MB page, while `<span>`, `<p>` and `<li>` stay linear (measured during `020`'s group 3, 2026-10-14). One hostile Page would hold a worker for minutes. The user chose this generic deadline over a depth pre-scan in `020` (2026-10-14), because it also covers any other slow input.
- **The deadline:** `PREPARE_DEADLINE_SECONDS = 30`, a constant of `openlinx.crawl.pages.parse_pool`, with no flag, documented in `docs/architecture.md`. The worker reports monotonic timestamps when it takes the Page and when preparation ends. The executor uses these to enforce the deadline independently of the Crawl's `Clock`. Queue time and result transfer are outside the preparation budget. Thirty seconds is more than a thousand times a typical Page (about 26 ms in the writer prototype), lets 20,000 nested levels through, and stops 100,000. It is the same 30 seconds as the watchdog's margin over the Fetcher's deadline (`020` D16).
- **The watchdog:** it races the request only, which ends before page preparation starts, so the two never add up. If `020`'s engine ever awaits page preparation under the watchdog, its watchdog function must add this deadline.
- **Over the deadline:** the executor kills that one worker, records the URL with `parsed` = 0 and `parse_error` = `parse_timeout`, a value `020` lists (D18), and starts a replacement. The other workers and their Pages are not touched (D1).
- **The stop grace period** stays `020`'s 10 seconds: a stop ends a slow Page with its worker (D4) and does not wait for its deadline.
- *Alternative:* a regex pre-scan of the nesting depth in `020`, refusing a page above a limit before the parse. It covers one known shape only. Rejected by the user's decision.

## Test seams

The benchmark (group 1) is a script, not a test seam.

- **HTTP (local fixture site) (3) and seam 3+6:** the Crawl through the Crawl Service, with test extractors added to `default_hooks()` (`020` D9): one records its process id, one is slow, one never returns, one ends its worker. They are module-level in a test module, which a `spawn` worker imports by name. The results are read from `urls`. A test shortens the preparation deadline through the pool executor's parameter, whose default is the constant (D8).
- **CLI (1), subprocess runs on each OS:**
  - the Windows `spawn` scenario
  - worker shutdown after completion and after SIGINT (CTRL_BREAK_EVENT to a new process group on Windows), with child processes listed through `psutil`
  - the Windows console scenario, under CREATE_NO_WINDOW, checked by listing visible top-level windows per process id
- **Concurrent preparation timeout:** `PoolExecutor` accepts a wait function for the deadline that starts when a worker takes a Page. A test can release one deadline after both workers enter their extractors, so the real pool handles the timeout while a second Page is held in its worker. Readiness, transport and shutdown still use real time. The ordinary timeout scenario also exercises the default real-time preparation deadline.

## Risks / Trade-offs

- [Pickling large bodies to workers costs CPU] → Bodies are bytes of up to 20 MiB (`022`'s cap), and pickling bytes is a memory copy. The settings snapshot is not pickled per response (D1). The benchmark measures the overhead.
- [Worker replacements on a hostile site] → Each crash or timeout costs one worker start, about 1 second on Windows, during which the other workers go on. The post-release soak test's hostile share includes crashing and deeply nested Pages, so it measures the cost.
- [Worker start-up time on Windows] → Initial startup waits for the Seed's final Scope so each worker receives a single snapshot. A worker that needs the Public Suffix List loads it once, on its first lookup.
- [Too many workers for the writer] → D1 subtracts two cores for the Crawl process and the Writer before applying the worker limits. The post-release ~500k-URL sweep lowers the default if fewer workers give more Pages/s. The queue bound follows the worker count, not the core count.

## Migration Plan

This change has no schema changes: `020` already lists the `parse_error` values `worker_crashed` and `parse_timeout`.

## Open Questions

These are deferrable, and each is additive:
- A `--parse-workers <n>` flag for machines with many cores, or for constrained containers.
- Reusing one pool across several Crawls in a long-lived MCP server.
