# ADR-0006: Licensed data never enters git; repository visibility is the owner's decision

**Status:** Accepted (Phase 0) · **Date:** 2026-12-21

**Decision.** Licensed or vendor data (branches B and C) and credentials are git-ignored and checked by a test; datasets must be registered in `data/licences.toml` and requested through `require_use` with a purpose (research, publish aggregates, redistribute, commit to git). Synthetic data (branch A, own work) may be committed. Whether the repository is public, and under what licence the code is released, is deferred to the owner before the first push; until then `pyproject.toml` says "all rights reserved".

**Consequences.** + A public portfolio repo can't accidentally publish OptionMetrics rows. − Results that depend on licensed data must be reproducible from a private data path plus the public code and manifests.
