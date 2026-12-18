# R2.1.1 — Final Real Clash of Clans Capture Validation

Source: `0fc6d353d958f0808cbcab3ca85b53116af5e0a0` on `rust-migration`; Windows MSVC x64 Release SHA-256 `47124635C39C4B3AEE032BE834EDBF683FD8210722CE4699E797CBC12A95D428`.
Baseline source `79f78f4f853b18a548a9b54917e15782ffff4cae`, baseline report `9a5bb4d2c57ce2e61dfe2075767ff0e98bee9469`. Windows 10 build 19045.6466, Ryzen 5 PRO 3400GE (8 logical CPUs), Vega 11, MEmu 9.5.6.1 / Android 9. Direct game capture and QA boot use the existing Win32 Device/Capture backend.

## Fixes and regressions

- Old `max_unchanged` included the interval from the duplicate run start to the next different signature (even when there were no duplicates). New `max_frame_interval_ms` considers only adjacent valid frames in one continuous source chain; `max_duplicate_duration_ms` extends only upon an actual equal sampled BGR signature. No cross-HWND, pause, invalid, failure, or recovery comparisons. Chain resets preserve maxima for the current session; Start begins a new monitor session. The absolute number of consecutive duplicate observations is reported separately. Signatures skip X and do not imply frozen content.
- Warm-up formerly returned a generic failure for any non-flat error. It now logs the first retry reason and terminal reason, retries temporary link/API/flat cases only within the existing 20 s deadline, and still stops at fatal configuration, wrong initial resolution, invalid layout, or cancellation. No frame logging, backend, resource-lifetime, or timeout change.
- 33/33 Windows tests passed including separate duplicate runs, different frames, unequal intervals, first observation, X-only changes, disruption, source switch, and accepted Start reset. The previous 31 tests remain. Cargo fmt/check/Clippy (-D warnings)/test/release, git diff --check passed. Standalone QA probe is not part of production and uses exactly `Device::sample` and the production backend.

## R2.1 comparison recalculated from the original CSV

All latency statistics below are medians of run statistics except Absolute Max (maximum across all runs). Aggregate throughput divides the total successful samples by total timed seconds. No global percentile was inferred. MyBot counts successful bitmap handles, not full pixel validation.

| Engine | Runs | Samples | Median mean ms | Median P50 | Median P95 | Median P99 | Median run max | Absolute Max | Median capture/s | Aggregate capture/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Rust | 3 | 3000 | 1.8685 | 1.6259 | 3.1604 | 3.9312 | 5.4045 | 33.1699 | 471.221 | 479.182 |
| Python | 3 | 3000 | 2.6310 | 2.4616 | 3.9873 | 4.5303 | 6.1078 | 8.6545 | 354.666 | 352.678 |
| MyBot | 3 | 3000 | 8.3919 | 7.8527 | 12.3454 | 13.4591 | 15.4788 | 18.0054 | 118.958 | 118.264 |

The R2.1 stability run had 18,002 valid and 18,001 sampled changes in one continuous valid chain; the reported 0.481979 s was inter-frame delay, not observed duplicate duration. The original CSV was not changed.

## REAL G01 / G02 / G03

- Expected: exactly the Clash of Clans main VM, 860×732, final Release production capture path at target 10 FPS, each condition valid for ≥300 continuous seconds. G01 foreground/uncovered, G02 background/uncovered, G03 background/opaque patterned overlay covering the full physical render rectangle.
- Evidence: every 2 s the independent Rust Release probe transfers BGRX through an in-memory pipe and verifies HWND, village template, inner-scene BGR change, plus a Win32 121-point grid. The observer checks focus/minimize between probes. For G03 it verifies cover rectangle, z-order at all probes, four-color desktop checkerboard and absence of the marker in the Rust image. No screen image is written or shared. Android resumed package and scene are independently verified; sparse updates are not source-game FPS.

| Test | Result | Timed seconds | Valid / attempts | Invalid / failed | Actual / changed FPS | Duplicate | Max interval / duplicate ms | P50 / P95 / P99 / max ms |
|---|---|---:|---|---|---|---:|---|---|
| G01 | BLOCKED | N/A | N/A | N/A | N/A/N/A | N/A | N/A/N/A | N/A/N/A/N/A/N/A |
| G02 | BLOCKED | N/A | N/A | N/A | N/A/N/A | N/A | N/A/N/A | N/A/N/A/N/A/N/A |
| G03 | BLOCKED | N/A | N/A | N/A | N/A/N/A | N/A | N/A/N/A | N/A/N/A/N/A/N/A |

- **G01:** No independent continuous trial yet; need scheduled access to the desktop. No five-point-only or short benchmark substituted.
- **G02:** No independent continuous trial yet; need scheduled access to the desktop. No five-point-only or short benchmark substituted.
- **G03:** No independent continuous trial yet; need scheduled access to the desktop. No five-point-only or short benchmark substituted.

## Rust QA boot and warm-up

- The baseline warm-up failure had no detailed log; it is not retroactively assigned a cause. A real cold boot in this milestone showed unready main/renderer and one initial 100×30 render. The latter was correctly rejected rather than captured. QA retry instrumentation can wait for 860×732 without loosening the production Start resolution guarantee. An initial harness bench omitted the QA index in its child environment; the new log correctly diagnosed ambiguous instances. That harness error is separate from the baseline.
- QA only: `AutoClash-Test`, discovered by name from MEMUC. First valid is from a separate Release probe using the same production `Device::sample`, not a Python timestamp. First observed success is not an OS event timestamp; separate GetDC/first BitBlt timestamps are not directly instrumented. Android boot completion is measured separately; it is not a requirement for valid capture.

| Set / trial | Running s | Rust first valid s | Android boot completed s | Pending / invalid / API fail | Bench exit | Off after stop s | Status |
|---|---:|---:|---:|---|---:|---:|---|
| initial / 1 | 0.740 | 1.892 | 20.225 | 4/0/0 | 1 | 6.605 | NOT_VERIFIED |
| initial / 2 | 0.256 | N/A | 18.964 | N/A/N/A/N/A | 1 | N/A | STOP_TIMEOUT |

The 20 s capture timeout is retained. The partial cold-boot evidence differentiates renderer readiness from Android boot; it does not independently prove recovery for all warm-up failure modes. When MEMUC stop timed out, the native manager was queried for exact QA backend identity and used only against that VM. Main was never restarted, resized, or given input.

## Ponytail Audit and acceptance

| Metric | R2.1 | R2.1.1 |
|---|---:|---:|
| Production LOC (excludes benchmark and tests) | 1782 | 1788 |
| Benchmark LOC (excludes tests) | 254 | 274 |
| Test LOC | 535 | 580 |
| Rust files | 12 | 12 |
| Direct dependencies | 1 | 1 |
| Unsafe blocks | 36 | 36 |
| Unit tests | 31 | 33 |

One frame signature, no new abstraction or dependency, no copies added to the production frame path, no per-frame logs or benchmark harness in production. Exceptions: `bench.rs` includes 48 existing inline test lines (322 physical lines); `capture_stats.rs` includes regression tests (341 physical lines). Kept cohesive with no module solely for line-count compliance. The actual capture backend is unchanged; the 30-minute R2.1 stability test was not repeated unnecessarily.

**Acceptance: NOT FINAL.** Do not advance to R3. Any G01–G03 or QA cycles marked BLOCKED/NOT VERIFIED require further real evidence, not substitution.

- [Game validation CSV](benchmarks/R2_1_1_game_validation.csv)
- [QA boot validation CSV](benchmarks/R2_1_1_boot_validation.csv)
