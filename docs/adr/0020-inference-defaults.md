# ADR-0020: HAC kernel and bootstrap block defaults (Phase 2V-D)

Status: accepted (Phase 2V), pending review
Date: 2026-12-22

## Context

The handover gives minimums: a Newey–West lag of at least h − 1 and a block length of at least
h for overlapping h-day targets. The predefined Phase 2V size study (T = 500, chains of 20–200
contracts, overlapping common factor) found those minimums oversized at h = 5:

- Bartlett at lag h − 1: 0.091;
- blocks of h: 0.100;
- Holm FWER: 0.122.

## Decision

- `dm_test` defaults to the truncated (rectangular) kernel at lag h − 1, Diebold and Mariano's
  original proposal. It falls back to Bartlett when the estimate is not positive, and reports
  the fallback.
- `default_block(h) = max(3h, 5)`.
- The registration validator requires these settings, or an explicit justification for
  Bartlett.

The policy was selected on a new seed by a rule fixed in advance (v2), then confirmed on a
third seed with v1's full design (v3):

| check (v3) | result |
|---|---|
| DM size at h = 5 | 0.055 |
| bootstrap size at h = 5 | 0.055 |
| power at the MDE | 0.81 |
| Holm FWER | 0.061, a marginal fail of the 0.0597 bound |
| bootstrap CI coverage | 0.926 |
| h = 20 | DM 0.067, bootstrap 0.10 |

## Consequences

- A 20-day horizon needs a longer sample: at least 5 years is recommended.
- The primary family's realised FWER is about 0.06 at T = 500. The real-data protocol must
  either accept that or use a longer sample.
- v1 is kept in the record (`docs/phase2v/inference.md`), including two mistaken runs that
  replicated v1 on the v3 seed.

## Amendment (review 2)

- **Lag h − 1 at every horizon.** At h = 1 this is lag 0, the date-level t-test (measured
  0.052 and 0.058 on two seeds). v3's automatic lag of 5 at h = 1 was oversized: 0.068, interval
  [0.057, 0.080].
- **Holm FWER of 0.061 (interval [0.051, 0.072]) is not accepted** as a validated 5%
  procedure. Re-validation on real development differentials is required before any family-wise
  claim.
- **20-day inference is provisional. 1- and 5-day horizons are primary.**
