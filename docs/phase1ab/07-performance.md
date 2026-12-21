# Performance report (Phase 1A/1B)

**Script:** `scripts/phase1ab/perf.py`. **Data:** `data/performance.json` and
`data/iv_solver_study.json`.

## Environment and method

| Item | Value |
|---|---|
| CPU | Intel Xeon @ 2.10 GHz, 2 logical CPUs (shared cloud VM) |
| OS | Linux 6.18 x86_64, glibc 2.39 (Ubuntu 24.04 workspace) |
| Python / NumPy / SciPy | 3.12.3 / 2.5.5 / 1.18.1 |
| BLAS threads | `OPENBLAS_NUM_THREADS=1` |
| Method | 3 warm-up calls, 7 timed repeats, median and minimum; `time.perf_counter`; single process. IV latencies are per call after one warm-up call on the same inputs |

**Caveats:**
- A shared VM has noisy timings; treat differences under 20% as noise.
- These are research measurements. **No production-grade claim is made.**

## Scalar latency

| Call | median | min |
|---|---|---|
| `bsm_price` (one option) | 179 µs | 163 µs |
| `bsm_greeks` (one option) | 143 µs | 140 µs |

Scalar calls are dominated by NumPy dispatch over about 40 small array operations. Batches are
the intended use.

The IV engine therefore does not call `bsm_price` inside the root finder. It uses the scalar
kernel `log_norm_otm_scalar`, which the kernel property test checks to ≤ 8 ulps against the
vector path. It also rebuilds the residual price in scalar form, checked against `bsm_price` by
a unit test. That change cut the median IV latency from about 300 µs to about 120 µs.

## Vectorised throughput (million options per second, median)

| Batch | Distribution | `bsm_price` | `bsm_greeks` (all 5) | Textbook call formula (baseline) |
|---|---|---|---|---|
| 100 | near-money | 0.37 | 0.64 | 9.1 |
| 100 | tail-heavy | 0.43 | 0.62 | 8.4 |
| 1,000 | near-money | 1.20 | 3.89 | 24.9 |
| 1,000 | tail-heavy | 1.05 | 3.70 | 21.4 |
| 10,000 | near-money | 1.56 | 6.37 | 22.2 |
| 10,000 | tail-heavy | 1.47 | 5.43 | 18.0 |
| 100,000 | near-money | 1.48 | 6.42 | 20.9 |
| 100,000 | tail-heavy | 1.57 | 4.39 | 15.2 |

**Interpretation.** The robust pricer is about 14× slower than the bare textbook formula. The
cost is the kernel:
- two `erfcx` calls;
- 48-node quadrature for the elements in the cancellation regions, which near the money
  includes most moderate-s options;
- regime masks;
- validation.

`bsm_greeks` does not need the kernel. Each Greek is a single tail-safe term, which is why it is
faster than the price.

**Accuracy vs cost (measured).** The quadrature switch ratio controls the trade-off:

| Switch ratio | Max relative price error (3,000 points) | Near-money throughput (100k) | Worst kernel excess |
|---|---|---|---|
| 0.5 (chosen) | 4.1e-13 | 1.03 M/s | 9.4ε |
| 0.9 | 4.1e-13 | 1.49 M/s | 26ε |
| 0.95 | 4.1e-13 | 2.05 M/s | not measured (likely beyond the 32ε IV budget) |

0.5 was kept:
- it uses the least of the error budget the IV engine relies on;
- no workload in this phase is throughput-bound.

0.9 is a measured option if profiling later shows a need.

## Implied volatility (2,000 near-money options; ln K/S ∈ [−0.4, 0.4], T ∈ [0.01, 5], σ ∈ [8%, 80%])

| Method | Latency median / p95 / max | Iterations median / p95 / max | SUCCESS share | Max rel. error |
|---|---|---|---|---|
| Brent (default) | 123 / 210 / 557 µs | 9 / 11 / 12 | 96.5% | 3.7e-7 |
| Safeguarded Newton | 125 / 452 / 1,372 µs | 6 / 31 / 56 | 96.5% | 3.7e-7 |
| Bisection | 476 / 761 / 2,087 µs | 52 / 53 / 54 | 96.5% | 3.7e-7 |

The other 3.5% are BOUNDARY_SOLUTION cases: short-dated, low-vol, deep-ITM quotes whose time
value is below rounding. The max error 3.7e-7 is a deep-ITM SUCCESS case inside its reported
uncertainty.

Brent iteration histogram: {6: 10, 7: 162, 8: 537, 9: 490, 10: 506, 11: 237, 12: 2}, plus 56
boundary cases with 0 iterations. Each IV also runs a bracket search, roughly 2–4 kernel
evaluations, and the precision-interval step, which is first-order unless the interval is wide.

## Difficult regimes (from the 6,000-case solver study)

Brent's median latency is 67–134 µs in every regime. The worst is the tiny-s and deep-tail
groups, where each kernel call does quadrature. Its iteration p95 is 34 for s > 3 (near
saturation), compared with 11–12 elsewhere.

## Native code decision

There is no C++ and no Numba. Nothing in Phase 1A/1B is bottlenecked by these numbers. A 120 µs
IV is fine for research-scale surfaces of about 10⁴ quotes: about 1.2 s per surface.

The profile (cProfile, 2,000 calls, after removing the vectorised residual) shows where a future
speed-up would come from, if a later phase measures a need. About 60% of IV time is in the
roughly 12 scalar kernel evaluations per inversion. Inside those, most of the time goes to
SciPy's scalar `erfcx` ufunc dispatch and the small NumPy quadrature arrays. Brent's own Python
bookkeeping is about 10%.

That would justify a compiled scalar kernel. The trigger, per the master prompt, is profiling
evidence in a phase that needs it, not this report.
