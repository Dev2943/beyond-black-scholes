# ADR-0003: QuantLib is an independent reference, never the source of truth or a runtime dependency

**Status:** Accepted (Phase 0) · **Date:** 2026-12-21

**Context.** Correction 3: QuantLib must not be the sole source of truth. Library defaults (day counts, compounding, calendars, tree variants) can differ silently from the intended model.

**Decision.** QuantLib is a dev dependency only (pinned 1.40), used in `tests/reference` with every convention stated explicitly. A benchmark becomes `independently_reproduced` only when at least two *different methods* agree; several QuantLib engines count as one source. Analytical limits, mathematical properties and convergence-order checks are required alongside library comparisons.

**Consequences.** + Disagreements become findings, not silent overrides. − More work per benchmark (e.g. the American put stays provisional until amopt's own tree and PDE reproduce it).
