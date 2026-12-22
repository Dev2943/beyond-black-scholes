# Task 0.3: Mathematical specification register

**Rule:** nothing in Phase 1+ is implemented from a formula whose status is below `V-NUM` for its exact form, and nothing is cited externally while its citation is `UNVERIFIED`.

| Status | Meaning |
|---|---|
| `V-SRC` | Formula checked against the original publication's text. |
| `V-SRC-partial` | Structure checked against the original (or its working-paper version); some constants not. |
| `V-META` | Citation details (authors, journal, volume, pages) confirmed from an index/publisher page; formula not yet checked against the text. |
| `V-NUM` | Formula confirmed numerically against independent implementations and known limits. |
| `UNVERIFIED` | From memory; must be checked before use. |

**Conventions for all entries.** S spot, K strike, T time to expiry in years (day count recorded with every dataset: ACT/365F unless stated), r and q continuously compounded risk-free rate and dividend yield, σ annualised volatility, prices per unit of underlying (the contract multiplier is applied only in accounting), discrete dividends D_i in currency at ex-times t_i.

---

### R1. Black-Scholes-Merton European price (with continuous yield q)

* **Sources:** Black & Scholes (1973), "The Pricing of Options and Corporate Liabilities", *J. Political Economy*; Merton (1973), "Theory of Rational Option Pricing", *Bell J. Econ. Mgmt Sci.* Titles, journals and years confirmed through the reference list of the CRR (1979) index record; volume/pages `UNVERIFIED`.
* **Formula:** d1 = [ln(S/K) + (r − q + σ²/2)T]/(σ√T), d2 = d1 − σ√T; C = S e^{−qT} N(d1) − K e^{−rT} N(d2); P = K e^{−rT} N(−d2) − S e^{−qT} N(−d1).
* **Status:** `V-NUM`. QuantLib 1.40, float64 closed form and a 50-digit mpmath closed form agree to ≤ 1.4e-14 on 6 cases including q = 2%; risk-neutral quadrature agrees to ≤ 4.3e-14 (docs/phase0/04-environment.md).
* **Assumptions:** GBM, constant r, q, σ, frictionless, European exercise.
* **Limits to test:** σ→0 gives discounted intrinsic on the forward; T→0 gives intrinsic; S→∞ gives call → S e^{−qT} − K e^{−rT}; put-call parity C − P = S e^{−qT} − K e^{−rT}; monotone in σ, convex in K.
* **Required tests:** parity (property), limits, homogeneity V(λS, λK) = λV(S, K), Greeks by finite differences for all five (the old project skipped theta and rho), benchmark-register anchors.
* **Open questions:** none for the formula; extreme-argument evaluation (|d| > 37, tiny premiums) needs a normalised-price implementation (see R2).

### R2. Implied-volatility inversion

* **Source:** Jäckel, "Let's be rational" (first version 24 Nov 2013; version of 25 Mar 2016 publicly available), which reports reaching maximum attainable float64 precision in two iterations for all inputs. Journal publication details `UNVERIFIED`.
* **Method choice:** Phase 1 implements a safeguarded solver on the **normalised** price (Newton/Householder with a bracketing fallback); Jäckel's algorithm is the target, and a 50-digit mpmath bisection is the test oracle. Brenner-Subrahmanyam-type starting guesses `UNVERIFIED`; not needed if the Jäckel guess is used.
* **Status:** `V-META` (source located and readable); algorithm not yet implemented or checked.
* **Known failure that motivates it:** the existing project returns its initial guess for premiums below 1e-8 (docs/phase0/01-bs-audit.md, bug 1).
* **Required tests:** price → σ → price round trips across |ln(F/K)|/(σ√T) up to ~30; premiums down to 1e-300 relative; explicit "not identifiable" result at the no-arbitrage bounds; American-price inversion must state which (European or American) model is inverted.
* **Open question:** for American quotes, IV is model-dependent (needs a dividend and exercise model). Decide in the Phase 2 ADR whether the surface is built from de-Americanised prices or American IV.

### R3. Cox-Ross-Rubinstein binomial tree

* **Source:** Cox, Ross & Rubinstein (1979), "Option pricing: A simplified approach", *J. Financial Economics* 7(3):229–263, doi 10.1016/0304-405X(79)90015-1: `V-META` (EconPapers, Scilit). A public preprint copy exists (OSU), so `V-SRC` is achievable in Phase 1.
* **Formula (to verify against the text):** Δt = T/n, u = e^{σ√Δt}, d = 1/u, p = (e^{(r−q)Δt} − d)/(u − d); backward induction with early-exercise max for American.
* **Status:** `V-NUM` for the European limit only (QuantLib CRR used in the register); own implementation pending.
* **Known properties:** order-1 convergence with odd/even oscillation (proved in Leisen & Reimer 1996 for CRR, per their abstract); requires p ∈ (0, 1), i.e. σ√Δt > |(r − q)Δt|.
* **Required tests:** European convergence to R1 at rate O(1/n), p ∈ (0, 1) check with a clear error, American ≥ European, American call = European call when q = 0 and no dividends.

### R4. Leisen-Reimer binomial tree (correction 2)

* **Source:** Leisen & Reimer (1996), "Binomial models for option valuation - examining and improving convergence", *Applied Mathematical Finance* 3(4):319–346: `V-META` (EconPapers, IDEAS, EconBiz). Working-paper version: Bonn SFB 303 Discussion Paper B-309 (1995), public PDF.
* **What was checked against B-309:** model structure. p′ = f(d1; n) and p = f(d2; n) with f a binomial-to-normal **inversion function**; u = e^{rΔt} p′/p; d = (e^{rΔt} − p u)/(1 − p); the refinements are restricted to **odd n** for the Peizer-Pratt inversions (the Camp-Paulson variant allows any n). The paper defines two Peizer-Pratt inversions ("method 1" and "method 2").
* **Not verified:** the exact constants of Peizer-Pratt method 2. The commonly quoted form h⁻¹(z) = ½ + sign(z)·½·√(1 − exp(−(z/(n + ⅓ + 0.1/(n+1)))²·(n + ⅙))) could not be read in the public PDF because the text extraction garbles roots and exponents, and the 1996 published version was not accessed.
* **Status:** `V-SRC-partial`. **Blocked for implementation** until the published PDF is checked (request through the UMass library), and the 1995 vs 1996 versions are compared.
* **Peizer & Pratt (1968)**, "A normal approximation for binomial, F, beta, and other common, related tail probabilities, I", *JASA* 63:1416–1456: `V-META`.
* **Independent check once implemented:** QuantLib's `BinomialVanillaEngine("lr")`; second-order convergence for Europeans with odd n; smooth (non-oscillating) error sequence. B-309's abstract states American options converge at order one with a smaller initial error.

### R5. American options by finite differences (linear complementarity)

* **Formulation:** in x = ln S (constant coefficients), find V with V ≥ payoff, ∂_tV + L V − rV ≤ 0 and complementarity, on a truncated domain with Dirichlet/linearity boundaries.
* **Sources:** Brennan & Schwartz (1977), "The Valuation of American Put Options", *J. Finance* (title, journal and year confirmed via the CRR index record's reference list; pages `UNVERIFIED`); Crank & Nicolson (1947) `UNVERIFIED`.
* **Status:** `UNVERIFIED` (to be written from the sources and checked against QuantLib's `FdBlackScholesVanillaEngine` and independent trees).
* **Known properties:** the payoff kink limits Crank-Nicolson to order < 2 near the strike, and spurious oscillations appear in Γ without smoothing (R7). The early-exercise boundary must be monotone in time (put).
* **Required tests:** American put ≥ European put and ≥ intrinsic everywhere; free-boundary monotonicity; grid convergence study in space and time separately; agreement with LR and CRR + Richardson to a tolerance set by the observed convergence (not a fixed 1e-4).

### R6. Projected SOR (PSOR)

* **Source:** Cryer (1971), "The solution of a quadratic programming problem using systematic overrelaxation", *SIAM J. Control* 9(3):385–392, doi 10.1137/0309028: `V-META` (Scilit, SIAM). An earlier 1969 technical report (Univ. of Wisconsin TR 73) is public.
* **Status:** `V-META`.
* **Open mathematical question (record, do not ignore):** Cryer's convergence result is for a symmetric positive-definite problem. The Black-Scholes Crank-Nicolson matrix is generally **non-symmetric** (the drift term). Before relying on PSOR, either (a) cite a convergence result for the non-symmetric M-matrix case, or (b) symmetrise the problem with a change of variables, and in all cases (c) cross-check PSOR against the Brennan-Schwartz direct algorithm (valid when the exercise region is a single interval) and a penalty/policy-iteration method. Stopping rule: on the complementarity residual, not just successive differences.

### R7. Rannacher time-stepping

* **Source:** Rannacher (1984), "Finite element solution of diffusion problems with irregular data", *Numerische Mathematik* 43: `V-META` (EuDML, Springer, MaRDI). **Citation conflict recorded:** EuDML and the Springer record give pp. 309–328; some secondary sources print 309–327. Use 309–328 (EuDML/zbMATH 0512.65082).
* **Method:** replace the first Crank-Nicolson step(s) after the payoff by implicit-Euler steps to damp the non-smooth initial data. The number and size of the start-up steps (commonly "two or four half-steps") is `UNVERIFIED` and must be taken from the paper or from a verified secondary source before implementation.
* **Required tests:** Γ free of oscillation near the strike at expiry-adjacent times; overall order recovered to ~2 in Δt on European puts.

### R8. Discrete cash dividends

* **Sources:** Haug, Haug & Lewis (2003), "Back to basics: a new approach to the discrete dividend problem", *Wilmott Magazine*, Sept., pp. 37–47: `V-META` (secondary: the reference lists of two later papers). Vellekoop & Nieuwenhuis (2006), *Applied Mathematical Finance*: title and pages `UNVERIFIED`.
* **Model decision required (ADR in Phase 2):** the escrowed-dividend model (replace S by S − PV(D)) is a different model from piecewise-lognormal dynamics with a jump S(t_i⁺) = S(t_i⁻) − D_i. They give different prices and different implied volatilities. For American options the PDE/tree must apply the jump condition V(S, t_i⁻) = V(S − D_i, t_i⁺) and allow exercise just before the ex-date.
* **Data link (correction 4):** dividends enter with `published_at` (declaration) and `effective_at` (ex-date); an announced future dividend is visible at the forecast origin (implemented as `amopt.data.adapters.base.visible_at`, with a unit test).
* **Required tests:** zero-dividend limit equals R1/R5; call early exercise only just before ex-dates when q = 0; continuity in D; agreement between the tree and the PDE with the same jump model.

### R9. Merton (1976) jump-diffusion (correction 1)

* **Source:** Merton (1976), "Option pricing when underlying stock returns are discontinuous", *J. Financial Economics* 3(1–2):125–144, doi 10.1016/0304-405X(76)90022-2: `V-META`. A public scan exists (NYU Stern), so `V-SRC` is achievable in Phase 3.
* **Standard representation to verify against the paper (`UNVERIFIED` until then):** log-normal jumps J with ln J ~ N(μ_J, δ²), κ = E[J − 1] = e^{μ_J + δ²/2} − 1; risk-neutral drift r − q − λκ; price = Σ_n e^{−λ′T}(λ′T)^n/n! · BSM(σ_n, r_n) with λ′ = λ(1 + κ), σ_n² = σ² + nδ²/T, r_n = r − λκ + n ln(1 + κ)/T.
* **Benchmark 11.6617:** registered as `provisional` with **no inputs**: the parameters and their conventions (is μ_J a log-jump mean or a mean jump size?) are in research documents not yet provided. Reproduce with the series, a characteristic-function integral and an exact-jump Monte Carlo before promoting.

### R10. Not yet verified (later phases)

| Item | Status | Needed by |
|---|---|---|
| Heston (1993) stochastic volatility; characteristic function, "little trap" formulation | `UNVERIFIED` | Phase 3 |
| Bates (1996) SVJ | `UNVERIFIED` | Phase 3, conditional |
| Barone-Adesi & Whaley (1987) quadratic approximation (approximation benchmark only) | `UNVERIFIED` | Phase 1, optional |
| Ikonen & Toivanen operator splitting (alternative to PSOR) | `UNVERIFIED` | Phase 2, optional |
| Arbitrage-free surface conditions (calendar, butterfly; SVI/SSVI) | `UNVERIFIED` | Phase 4 |

Correction 10, recorded here: a European implied-volatility surface does not determine the dynamics needed for American optimal stopping (many dynamics fit the same marginals and give different early-exercise values). Every American price must name its dynamic model: BSM with term structure, local volatility, Heston, and so on.

---

## Phase 1A/1B status update (2026-12-21)

| Entry | Old status | New status | Evidence |
|---|---|---|---|
| R1 BSM price | `V-NUM` | `V-NUM`, extended to all five Greeks with conventions pinned | docs/phase1ab/03-greeks-verification.md (80-digit FD ≤ 6e-15) |
| R2 IV inversion | `V-META` | **`V-NUM` for amopt's formulation** (normalised OTM, ln s, Brent). Jäckel's algorithm itself is still `V-META`, not implemented | docs/phase1ab/05-iv-regression.md |
| R9 Merton series | `UNVERIFIED`, no inputs | **`V-NUM`** (series = Lewis to 2.4e-49). The paper's text is still `V-META`: no citation claim beyond the register's | docs/phase1ab/09-benchmark-register.md |
| **R11 (new)** kernel identities (K1) b = ½e^{−x²/2s²−s²/8}[erfcx(a) − erfcx(a+h)] and (K2) D = (2/√π)∫e^{−u²−2au}(1−e^{−2hu})du | — | `V-NUM`; my own derivation, not checked against literature | docs/phase1ab/mathematics.md §1.2; kernel study, 6,000 points |
| **R12 (new)** Lewis (2001) single-integral call formula | — | `V-NUM` (reproduces BSM at λ = 0 and the Merton series). The citation is **unverified**: written from memory | merton_benchmark.py |
| R3 CRR | `V-META` / `V-NUM` (European) | unchanged; specification in docs/phase1ab/06-crr-spec.md | — |
| R4–R8, R10 | unchanged | unchanged | blockers B-2 to B-5 |

## Phase 1C status update (2026-12-21)

| Entry | New status | Evidence |
|---|---|---|
| R3 CRR | **`V-SRC`** for u, d, p, u > r̂ > d and the American recursion. Checked against the revised working paper of July 1979, which states it was published under the same title in JFE 7(3). The journal typeset version was not read (U-1). The continuous-yield form is **derived**, not sourced: the paper uses proportional ex-date dividends | docs/phase1c/crr-math.md §§1–2 |
| R11 kernel | identities (I1)–(I5) **proved**. Truncation **bounded**. Quadrature discretisation **measured**. Domain documented. Three edge defects fixed | docs/phase1c/kernel-derivation.md |
| **R13 (new)** deterministic σ = 0 American stopping | **proved**: at most one stationary point, so the optimum lies in {0, T, τ*}. Continuous-time and discrete-date versions are distinguished | crr-math.md §4; Z1–Z5 in the register |
| **R14 (new)** lattice-exact properties (domination, monotone in S, convex in K, homogeneity, no early call exercise for q ≤ 0 and r ≥ 0, put-call symmetry, maturity monotone at fixed Δt) | proved, with the symmetry as a proof sketch, plus property tests | crr-math.md §3 |
| QuantLib "crr" probability | **measured**: log-drift p, matched to 5e-11. Not read from source | crr-math.md §5 |

## Phase 1D status update (2026-12-21)

| Entry | New status | Evidence |
|---|---|---|
| R3 CRR (LOG_DRIFT admissibility) | corrected to n > (r − q − σ²/2)² T/σ² (Phase 1C used σ⁴) | docs/phase1c/crr-math.md §5; docs/phase1d/01-audit-resolution.md |
| R4 Leisen-Reimer | **`V-SRC`** working paper SFB 303 B-309 (1995): tree (24:1)–(24:4), odd n. **`V-IMPL`** QuantLib 1.40 Peizer-Pratt method 2. **`V-NUM`** inversion O(n⁻²). Journal version (1996) **not read** | docs/phase1d/literature.md, lr-math.md |
| R5 American FD (LCP) | implemented. Policy iteration **`V-SRC`** Reisinger & Witte (2012), with the M-matrix assumption checked numerically | docs/phase1d/pde-math.md §5 |
| R6 PSOR | not implemented (closed by policy iteration) | ADR-0013 |
| R7 Rannacher | **`V-SRC`** Giles & Carter (2006) for European payoffs: four half-steps. American effect measured only | pde-math.md §3, §8 |
| R8 discrete cash dividends | model A (spot drop) with a **derived** jump condition and conventions; no literature formula used | ADR-0014 |
| R15 (new) double continuation region | **`V-SRC`** Battauz, De Donno & Sbuelz (2015), statements; near-expiry region derived | crr-math.md §3.6 |
