# A12 — Exact rolling signals (increment 1)

The public A01 and A08 financial semantics are unchanged. The former implementation computed SMA by repeatedly slicing prefixes and summing the last window as Fractions. The new implementation maintains an exact rolling Fraction sum and a queue of at most the SMA window length. Cash and buy-and-hold targets are constant. The existing slow prefix function remains as a test oracle. The optimized loop uses the prior target for execution, not the current one. This reduces signal arithmetic from O(n*w) to O(n) operations (excluding integer arithmetic cost) and removes repeated prefix copying. The output targets still require O(n) storage.

## VM benchmark

Synthetic fixture: 2,048 candles, SMA512, random seed 12026; identical fixture and parameters before/after. Median of three wall-clock executions; separate tracemalloc run for peak Python allocations, not process RSS. Baseline commit e597cd8.

| Engine | Baseline seconds | Optimized seconds | Baseline peak bytes | Optimized peak bytes |
|---|---:|---:|---:|---:|
| A01 | 0.961061 | 0.027016 | 921644 | 922172 |
| A08 | 1.006170 | 0.073626 | 2971022 | 2969488 |

SHA-256 of result repr matched in both runs. These are local diagnostic digests, not portable receipt encodings. Timings are fixture- and machine-specific. No material memory reduction demonstrated. All 148 tests passed locally, including rolling/slow signal equivalence and complete financial output equality across deterministic fixtures.

Reproduce with PYTHONPATH=src python3 examples/performance_benchmark.py from the candidate and baseline, copying the benchmark script to the baseline separately. No internet, real data or orders required.

Replay optimization, resource limits and larger horizons are not part of this increment. Existing replay limits are preserved.

Read-only external-model review found no active defect for valid inputs. Added defensive rejection of malformed strategy names/windows and an exact large-window comparison at 2,048 bars.

## Increment 2 — single-pass receipt reconstruction

The A08 batch simulator and synthetic receipt replay now share a single private exact ledger iterator. Replay validates the input chronology and each candle before calculating the full sequence. The prior per-prefix replay remains represented in regression tests: complete receipt equality, including hashes, is checked for multiple strategies and randomized fixtures. The existing independent arithmetic reconciliation and caller-held anchor requirements remain unchanged. The batch comparison now shares the ledger iterator, so it is a consistency check, not an independent execution implementation.

Each reconstruction is O(n) ledger steps (excluding numeric bit complexity); repeated append still reconstructs and verifies prefixes, with O(n²) total ledger steps over a whole chain. There is no persistent cache, trusted clock or durable journal.

Benchmark on the development VM, 64 synthetic observations, SMA8, seed 12028, identical parameters:

| Metric | Baseline 22605a7 | Optimized |
|---|---:|---:|
| Complete sequential append chain (seconds) | 3.780760 | 0.382116 |
| Complete verification, median of three (seconds) | 0.085977 | 0.007427 |
| Verification peak Python allocation bytes | 200789 | 71650 |

Final head unchanged: b29648566e0265eef9ef0b0957fcd3f88e00a389c3377b340a4090e9c11b6e26.

The bounded replay horizon is raised to 256 bars; the 256-bar sequential append chain was executed in 7.442484 seconds, verification median 0.033818 seconds, peak Python allocations 361415 bytes. The 257-bar plan is rejected. Measurements are specific to this fixture and machine, not process RSS or guarantees of real-time throughput. Reproduce using PYTHONPATH=src python3 examples/replay_benchmark.py --bars 64 or --bars 256. The baseline uses the same script at 64 bars.

All 153 regression tests passed locally after the change. Synthetic data only.

Read-only model review conditionally supported the expanded horizon; it overlapped the horizon edit, so the final candidate is verified by local regressions, not a second complete external review. Added a 255-window / 256-bar differential check and midchain tampering rejection.
