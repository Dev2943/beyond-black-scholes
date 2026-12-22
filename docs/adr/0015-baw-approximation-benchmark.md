# ADR-0015: Barone-Adesi–Whaley as a labelled approximation (Phase 2)

Status: accepted (Phase 2), pending user approval
Date: 2026-12-21

## Context

The Phase 2 specification asks for BAW as an *approximation benchmark*, implemented only after
its formulas have been verified in the original paper. The user attached the 1987 paper
(J. Finance 42(2):301–320) in Phase 2.

## Decision

- `amopt.pricing.approx.baw` implements eqs (5)–(6), (9)–(13), (18)–(20) for calls and
  (23)–(25) for puts. The critical price is found by Newton iteration (26)–(28), seeded by
  (30)–(33) with the footnote-9 cap. Each formula is traced to its page in the module docstring.
- The engine is a *model approximation*, not a discretisation:
  - every result has `diagnostics["approximation"] = True`;
  - the harness reports BAW error as **model approximation error**, separately from
    lattice/PDE discretisation error;
  - BAW is never pass/fail against a discretisation tolerance.
- Applicability comes from the paper. These inputs are UNSUPPORTED:
  - European contracts;
  - discrete cash dividends;
  - r ≤ 0, because the derivation uses K(T) = 1 − e^{−rT} > 0;
  - non-positive σ, S or T.

  T > 1 is computed but flagged `outside_recommended_range` (p. 318).
- Tests reproduce every printed cell of Tables I, IV and V within the tables' 2-decimal
  rounding, except one illegible European cell (Table V), which is excluded and documented.

## Consequences

BAW is a fast benchmark for the size of the early-exercise premium. It must never be used as a
reference for an engine's discretisation error.
