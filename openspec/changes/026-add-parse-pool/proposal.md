## Why

`020-add-crawl-core` prepares each Page in the crawl process: it decodes, parses, runs the link extractor and the registered extractors, and normalises the discovered targets. At the scale target of about 500k URLs, that CPU work blocks the event loop (`030` adds many extractors), and the Crawl stalls while sockets sit idle. So v0.1 includes the pool unconditionally and uses it by default (the user's decision of 2026-10-11): in the writer prototype of 2026-10-11, preparing one Page in the loop (about 474 Links resolved and normalised, plus the parse) took about 26 ms, which alone caps a Crawl at a few dozen Pages per second, whatever the writer does. `020` already calls page preparation through an executor seam, so the pool plugs in without changing the engine or the extractors. This change also makes the pool safe:
- memory stays bounded when page preparation falls behind
- a crashing worker costs one URL, not the Crawl
- a Page that takes too long to prepare, such as deeply nested HTML, costs one URL and one worker, not the Crawl
- workers never outlive their Crawl
- no console windows appear on Windows

## What Changes

- **Release qualification** uses the seeded 10,000-Page HTTP fixture. Run the in-process baseline and the pool, verify the recorded outcomes, Store integrity and memory bounds, and record the machine and commit in `docs/benchmarks.md`. Both full ~500k-URL Crawls follow v0.1.
- **By default, our own `spawn` workers prepare Pages** behind `020`'s executor seam, one Page per worker at a time. The default is the available core count from D1 minus two, with a minimum of one worker and a maximum of 62 on Windows before Python 3.13. The extractors run unchanged in the workers. Per-response handlers stay in the Crawl process and get the records back.
- **Each worker receives one settings snapshot** with the registered extractors at startup. A work item carries the URL and its fetched response.
- **The `crawl_started` event** reports the number of workers as `data.parse_workers`, including `0` for `--in-process`.
- **A bounded queue:** when page preparation falls behind, fetching waits. At most `020`'s global request cap + 2 × `parse_workers` Pages are requested but not yet prepared (`--concurrency` + 2 × `parse_workers` on one host).
- **A crashed worker is replaced.** The URL it was preparing gets `parse_error` = `worker_crashed`, a value `020` already lists, and the Crawl goes on.
- **A deadline of 30 seconds per Page,** from the moment a worker takes it: a worker over it is killed and replaced, the URL gets `parse_error` = `parse_timeout`, a value `020` lists, and no other Page is charged. It is a constant, with no flag (the user's decision of 2026-10-14, over a depth pre-scan in `020`).
- **Workers end with their Crawl,** after a normal end, a stop or an interrupt.
- **Windows:** the guardian, initial workers and replacements start outside the Crawl's console without visible windows. The foreground Crawl handles Ctrl+Break, including console broadcasts during child bootstrap. The Crawl owner owns the children through Job Objects from process creation.
- **The pool and in-process results** are recorded side by side. The D6 cache and Link extractor comparison is deferred. The ~500k-URL comparison after publication uses the same script to tune the worker count.
- **`linx crawl --in-process`** runs the same Page preparation in the Crawl process for comparison. No new MCP tools.

## Capabilities

### New Capabilities
- `crawl-performance`: covers page preparation in worker processes and the reported worker count, the bounded queue, worker crash recovery, the preparation deadline, worker shutdown, and console behaviour on Windows.

### Modified Capabilities
- None. The archived `020-add-crawl-core` already defines `crawl_started.data.parse_workers` and the `parse_error` values `worker_crashed` and `parse_timeout` in `crawling`.

## Non-goals

- A `--parse-workers` flag: see design.md, Open Questions.
- JavaScript rendering: **v1.1**.
- Distributed Crawls: **backlog**.

## Impact

- **Depends on:**
  - `020-add-crawl-core`: page preparation, its settings snapshot and the executor seam of the `CrawlContext` (D9, D15), the `Hooks` with their extractors and per-response handlers, `PageInput` and `DiscoveredLink`, `parse_error`, the engine and its `StopSignal` with the grace period, and the events.
  - `000-scaffold-project`: CI on three OSes and the fixture site.
- **Used by:**
  - `030-add-page-data`, whose Page extractor runs in the pool and which shares the [Links layout decision](../../../docs/benchmarks.md#links-layout) with this change.
  - `040-add-rules`, whose live Issues latency the 500k run measures (`040` D16).
  - `060-add-crawl-control`, whose background process uses `CREATE_NO_WINDOW` for the Crawl itself.
- **Code.** `scripts/crawl_500k.py` and `scripts/crawl_pool_cli.py` share the synthetic site. `openlinx.crawl.pages.parse_pool` provides the pool executor and its workers behind `020`'s seam.
- **Runtime dependency.** `openlinx.crawl.pages.parse_pool` uses `psutil` to count physical cores and `openlinx.crawl.pages.parse_guard` uses it to identify processes. CLI startup loads neither module.
- **Docs:** the benchmark results in `docs/benchmarks.md`, and the parse pool in `docs/architecture.md`.
