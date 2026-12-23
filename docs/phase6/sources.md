# Phase 6 sources: what was read and what was used

| id | source | status | used for |
|---|---|---|---|
| S6-1 | Albrecher, Mayer, Schoutens, Tistaert (2007), "The little Heston trap", *Wilmott Magazine*, Jan., 83–92 (author version, Imperial College copy) | **read** 2026-12-22 | the Heston characteristic function in its "φ2" form, with g2 = (κ − ρλiu − d)/(κ − ρλiu + d). The paper shows this form is free of discontinuities over the whole parameter space, while Heston's original φ1 crosses the negative real axis at large maturities. The test `test_heston_cf_is_continuous_at_long_maturity` pins this |
| S6-2 | Heston (1993), *RFS* 6(2), 327–343 | **not read** | the model only; the formula comes from S6-1 |
| S6-3 | Fang and Oosterlee (2008), COS method, *SIAM J. Sci. Comput.* 31(2), 826–848 (MPRA 7700 version) | **read** | eq. 19 (COS sum), eqs. 22–23 (χk, ψk), eqs. 24–25 (Vk for calls and puts), the truncation discussion (eq. 49, L = 10, larger for fat tails). Calls priced via parity and the cumulant range L√(c2 + √\|c4\|) with refinement-based error estimates are **this project's choices**, not statements from the paper |
| S6-4 | Andersen (2006/2008), "Efficient simulation of the Heston stochastic volatility model" (author version) | **read** | QE scheme: m, s², ψ; quadratic branch for ψ ≤ ψc; exponential branch otherwise; ψc = 1.5; the log-asset step with K0…K4 and γ1 = γ2 = ½. The optional martingale correction is **not** applied. The paper's displayed K0* term differs from its general definition by a factor (1 − ρ²) (noted by the reader); it is irrelevant here because the correction is not used |
| S6-5 | Lord, Koekkoek, van Dijk (2010), *Quantitative Finance* 10(2) | **not read** | full-truncation Euler, used as the textbook form (v⁺ in drift and diffusion) and measured against COS (EXP-6-SYN-002) |
| S6-6 | Bates (1996), *RFS* 9(1), 69–107 | **read** | the risk-neutral dynamics (eq. 2, 4–5); the generating function of ln S_T (Appendix A6–A11), whose jump term is λT[(1 + k̄)^φ e^{½δ²(φ² − φ)} − 1]. Written here with μ_J = ln(1 + k̄) − ½δ²; QuantLib's Bates `nu` matches μ_J (agreement to ~1e-13) |
| S6-7 | Merton (1976), *JFE* 3, 125–144 | used since Phase 5 | the Poisson-mixture price |
| S6-8 | Longstaff and Schwartz (2001), *RFS* 14(1), 113–147 | **read in Phase 2** (L-LS-1) | LSM: ITM regression, Laguerre basis, Table 1 (paper's own LSM column is the comparison target) |
| S6-9 | Gatheral and Jacquier (2014), arXiv 1204.0646 | read in Phase 5 | g(k) (eq. 2.1), which is the denominator of the local variance in total-variance form |
| S6-10 | Dupire (1994), *Risk* 7(1); Gatheral (2006), *The Volatility Surface* | **not read** | the total-variance local-variance formula is **derived** in `docs/phase6/math-spec.md` §5 and checked against an independent finite-difference evaluation of Dupire's price form |
| S6-11 | In 't Hout and Foulon (2010), ADI for Heston | **not read** | not used: no own 2D Heston FD was built in Phase 6 (risk R-6-03) |
| S6-12 | QuantLib 1.40 | installed | references only: AnalyticHestonEngine, COSHestonEngine, BatesEngine, FdHestonVanillaEngine and FdBatesVanillaEngine (American). The bindings have no Merton jump-diffusion vanilla engine |

## Open verification tasks (owner decision, Phase 6 audit)

These primary sources have not been read. No production-level claim rests on them, and each
formula they would confirm was taken from a read source or derived here and checked
numerically. Each task is closed only by reading the original and recording the page or
equation in this table and in the code docstring.

| task | source | what to verify | current evidence |
|---|---|---|---|
| V6-1 | Heston (1993) | the model and the original characteristic function | the Albrecher et al. form (S6-1, read); agreement with QuantLib AnalyticHeston and COSHeston to 1e-13 |
| V6-2 | Lord, Koekkoek, van Dijk (2010) | the full-truncation Euler scheme and their bias comparisons | textbook form; measured bias against COS (EXP-6-SYN-002) |
| V6-3 | Dupire (1994); Gatheral (2006) | the total-variance local-variance formula | derived in math-spec §5; independent price-form check (relative ≤ 2.1e-3); FD and MC repricing of the surface |
| V6-4 | In 't Hout and Foulon (2010) | ADI schemes before an own 2D Heston FD is built (postponed) | none needed until then; QuantLib FD is the named external reference |
| V6-5 | Andersen and Broadie (2004) | the dual upper bound for LSM (postponed) | none; LSM is reported as an estimated lower bound only |
| V6-6 | Broadie and Kaya (2006) | exact Heston simulation (optional bias reference) | not used |
| V6-7 | Glasserman (2004) | variance-reduction and LSM-bias statements | the claims made in code are elementary (fixed-policy lower bound, Jensen's inequality) and are not attributed to the book |
