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
