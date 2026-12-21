# ADR-0004: Point-in-time data uses publication time for visibility

**Status:** Accepted (Phase 0) · **Date:** 2026-12-21

**Context.** Correction 4: a future dividend announced before the forecast origin is valid information. Filtering on effective time hides it; not filtering leaks unannounced events. The Trading Lab's corporate actions carry only an ex-date.

**Decision.** Every record carries `published_at` (when knowable) and `effective_at` (when it applies). Visibility at origin t is `published_at <= t`; all timestamps are timezone-aware UTC. Implemented in `amopt.data.adapters.base.visible_at` with a unit test (dividend declared before t with a future ex-date is visible; one declared after t is not). Vendor data lacking a publication time must be given a conservative proxy (documented per vendor) or treated as unavailable.

**Consequences.** + Announced dividends reach American pricing legitimately. − Every adapter must map or conservatively infer publication times.
