# Phase 2A/2B — unified validation harness and convergence study

All cases are synthetic numerical inputs; nothing here is market data.

- Protocol: `configs/phase2/harness.toml` v1, committed in 409ed63 *before* the full run. Two
  TOML structure bugs were fixed before any full run: keys had been caught under a table header.
- Code: `amopt.validation.harness`; runner `scripts/phase2/harness_study.py`.
- Outputs:
  - `data/harness.json`: every row, every reference, and a manifest with the config hash,
    `uv.lock` hash and versions;
  - `data/harness_summary.md`: generated tables, including the full list of failing results;
  - `figures/*.svg`.

## 1. Architecture

```
Case (VanillaContract + MarketState, tags)
  ├─ declared_support(engine, case) ── compared with the engine's own UNSUPPORTED status
  ├─ case_references(case) ─> [Reference(value, method, family, u_ref, greeks, ...)]
  │     European, no cash dividend : mpmath closed form, 60 digits
  │     European, cash dividends   : model-A quadrature (validation.model_a_reference)
  │     American call, q <= min(r,0): European identity (exact; derived in synthetic.py)
  │     American, no cash dividend : FD graded 4000x4000  AND  LR Richardson 8001/16001
  │     American, cash dividends   : FD graded only  -> self-consistency, flagged
  ├─ run_engine(spec, case, ladder) ─> rows: status, value, seconds, peak bytes, Greeks,
  │                                    European twin (for the premium), capability mismatch
  └─ score: pick_reference(refs, engine family) -> error, tol, scaled error, independence
```

- **Separation of error types.** Lattices and PDE carry *discretisation* error. BAW carries
  *model approximation* error, reported in its own section and never pass/fail. The closed
  form carries *floating-point* error and is scored against 64 ε × condition scale.
- **Tolerance.** tol = max(a K/100, b V) + 2 u_ref. The targets are fixed per quantity in the
  config: price a = 1e-3, b = 1e-4; delta 1e-3 / 1e-3; gamma 1e-4 / 1e-2; theta 1e-2 / 1e-3.
  There is no per-case tuning.
- **Independence.** An engine is scored against the reference from another method family.
  - The PDE engines are scored against the LR reference.
  - The lattices are scored against the PDE reference.
  - For American cases with cash dividends, only a PDE reference exists. Those 8 results are
    listed as self-consistency and excluded from every statistic.

## 2. Case set

The case set has 44 market points × {call, put} × {European, American} = **176 cases**:

- 40 points drawn with a seed from the factorial grid:
  - S/K ∈ {0.6, 0.8, 0.95, 1, 1.05, 1.25, 1.6};
  - T ∈ {0.02, 0.25, 1, 3, 10};
  - σ ∈ {0.05, 0.2, 0.45, 0.9};
  - r ∈ {−3%, 0, 3%, 8%};
  - q ∈ {0, 2%, 6%}.
- 4 mandatory points:
  - the benchmark put;
  - a double-continuation case (q < r < 0);
  - two cash-dividend schedules.

The ladders are CRR 100–1600 steps, LR 101–1601, and FD 100–1600 (space = time), both uniform
and graded. Greeks are computed at ladder levels ≥ 400. The run took 1027 s wall on two cores.

## 3. Results (finest level, independent references only)

| engine | n | median abs | p90 | p99 | max abs | pass |
|---|---|---|---|---|---|---|
| CRR (1600) | 168 | 3.1e-4 | 1.9e-3 | 4.8e-3 | 7.7e-3 | 139/168 |
| LR (1601) | 168 | 1.5e-7 | 1.4e-4 | 5.1e-3 | 1.3e-2 | 166/168 |
| FD uniform (1600) | 172 | 5.2e-5 | 2.8e-4 | 1.5e-2 | 3.9e-2 | 167/172 |
| FD graded (1600) | 171 | 5.2e-5 | 2.6e-4 | 1.5e-2 | 3.9e-2 | 166/171 |
| closed form | 83 | — | — | — | ≤ 0.03 × the 64 ε bound | 83/83 |
| BAW (approximation) | 40 | 4.4e-3 | 5.0e-1 | 2.3 | 2.5 | not pass/fail |

Every failing result is listed in `data/harness_summary.md`, and none is averaged away.

- **H-1. CRR is first order with odd/even oscillation.** Its 29 failures at 1600 steps are
  spread across regimes; the worst is 7.7e-3. The median observed order is 0.99, with an IQR
  of [−0.05, 1.50], which is the oscillation. This is expected CRR behaviour, not a defect.
  CRR at 1600 steps does not meet a 1e-3 absolute target in 17% of cases.
- **H-2. FD fails only at T = 10 with σ ≥ 0.45 (σ√T ≥ 1.4).**
  - Failing cases: p34 and p06 (σ = 0.9, call, European and American) and p33 (σ = 0.45,
    European call). The worst error is −3.9e-2.
  - The ladder converges at second order (p34: 10.6 → 1.89 → 0.47 → 0.21 → 0.039). The cause
    is node density: `space_steps` is fixed, while the domain width grows with σ√T.
  - This is a usage limitation of a fixed node count, not a bias. The remedy is to set
    `log_step` instead of `space_steps` for long-dated, high-volatility contracts. The default
    is unchanged, and the finding is recorded as R-2-01.
- **H-3. LR has 2 failures**, both American with T = 10 (p06 put with σ = 0.9; p33 call with
  σ = 0.45). LR American converges at first order (median order 0.96), so long-dated American
  options need more steps than 1601.
- **H-4. Observed orders** (median over cases of the last two ladder steps):

  | engine | European | American |
  |---|---|---|
  | CRR | 0.99 | 0.99 |
  | LR | 2.00 | 0.96 |
  | FD uniform | 2.00 | 2.00 |
  | FD graded | 2.00 | 2.00 |

  The FD ladder refines space and time together. At these levels the second-order *space*
  error dominates. That is consistent with Phase 2C, where the *time* error alone converges at
  order ≈ 1.25 for uniform CN-R4.
- **H-5. Greeks at the finest level.**
  - FD delta: median 1.4e-6, max 1.7e-4.
  - FD gamma: median 1.1e-7, max 1.7e-5.
  - FD theta: median 6e-5, max 7.6e-3.
  - All FD Greeks pass. CRR and LR each fail gamma and theta on the same case: p04, a deep ITM
    American put (S/K = 0.6, T = 1, σ = 0.45, r = 8%), with errors of about 1e-3 in gamma and
    2e-2 in theta. The spot there is close to the free boundary, where gamma jumps, and the
    lattice node Greeks do not resolve it at 1600 steps.
- **H-6. Early-exercise premium error** (American, independent references): median 2e-8 (FD)
  and 4–8e-6 (lattices). Every |error| above 5e-3 is a T = 10 case from H-2 or H-3 (p06, p33,
  p34); the maximum is 1.6e-2.
- **H-7. BAW model approximation error.**
  - Median 4.4e-3 overall.
  - Within the paper's recommended range (T ≤ 1, 32 cases) the maximum is 0.14.
  - Outside it, at T = 10 and σ = 0.9, the error reaches 2.5.
  - The relative error is meaningless for tiny prices (its maximum, 1.2e5, is on a near-zero
    price) and is reported for completeness only.
  - This is the size of BAW's *model* error. It is not comparable with the discretisation
    errors above, and it is never a reference for them.
- **H-8. Structured failures are counted, and none is a false success.**
  - Closed form: UNDERFLOW for one deep OTM put (S/K = 1.6, T = 0.02, σ = 0.05).
  - LR: INVALID_LATTICE at n = 101 only, in 4 cases with that same short-dated low-volatility
    point; it is fine at n ≥ 201.
  - FD graded: NOT_CONVERGED at 800 and 1600 steps for a deep ITM American call with
    r = q = 0 (p37). Policy iteration reaches its iteration cap while every iterate passes the
    residual test; holding and exercising tie at almost every node. The value (60.0) is
    correct; the status is conservative. Uniform passes. Recorded as R-2-02, with a proposed
    fix for review.
  - Declared capabilities matched the engines' own statuses in all 1056 engine–case pairs.
- **H-9. Runtime and memory** (report-only; 2-core container, two worker processes):
  - median per call at the finest level: CRR and LR 0.013 s; FD 0.10–0.13 s;
  - peak traced memory: lattices 0.16 MiB; FD 7 MiB at 1600 nodes.
  - These numbers gate nothing.

## 4. Figures

- `figures/convergence_median_{european,american}.svg`: median |error| against refinement.
- `figures/convergence_max_{european,american}.svg`: worst-case |error| against refinement.
- `figures/price_error_distribution.svg`: finest-level log10 |error| histogram per engine.
