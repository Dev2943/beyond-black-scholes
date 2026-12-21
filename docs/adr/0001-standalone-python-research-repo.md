# ADR-0001: Standalone Python research repository (`amopt`)

**Status:** Accepted (Phase 0) · **Date:** 2026-12-21

**Context.** The work needs independent pricing implementations, statistical research and strict validation. Two existing codebases are candidates to extend: `bsm-pricer` (a small teaching project with a public demo, not an installable package) and the Predictive Trading Lab (a 57k-line C++ engine declared frozen, with no options support).

**Decision.** Create a new repository with package `amopt`, Python first. Reuse ideas and tests from `bsm-pricer`, not its modules. Do not modify or link the Lab; integrate through a file contract (ADR-0002 and the Lab audit).

**Consequences.** + Clean boundaries, own CI and lock file, no risk to the published projects. − Some duplicated Black-Scholes code (intended: the old module becomes an independent test oracle). C++ is introduced only after profiling shows a need.
