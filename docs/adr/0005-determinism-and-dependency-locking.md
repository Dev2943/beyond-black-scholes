# ADR-0005: Determinism scope and dependency locking

**Status:** Accepted (Phase 0) · **Date:** 2026-12-21

**Decision.** (1) uv with a committed `uv.lock`; installs use `--locked`. (2) One root seed per experiment, with named independent streams (`amopt.core.seeds`). (3) Immutable manifests with config/input hashes and package versions. (4) **Scope of the promise:** same lock, platform, seed and code give bit-identical results (tested for the RNG layer). Across operating systems, CPUs or BLAS builds, results are compared to stated tolerances, never claimed bit-identical.

**Consequences.** + Results are explainable after the fact. − Upgrading NumPy/SciPy/QuantLib is a deliberate, recorded change that re-runs reference and benchmark tests.

**Addendum (Phase 1A).** NumPy's SIMD transcendental loops can round the *same input*
differently depending on its position in an array: measured at 1.27 ulp (stability report F3).
Bit-identity is therefore promised per array layout, not per element position. Result
fingerprints must hash inputs and code, or compare outputs to tolerance.
