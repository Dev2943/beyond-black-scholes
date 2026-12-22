# Phase 2 — source verification and remaining blockers

This continues the Phase 1D literature log (`docs/phase1d/literature.md`), using the same status
labels:

- **V-SRC**: read in the original source.
- **V-IMPL**: checked against an independent implementation.
- **V-NUM**: checked numerically.
- **PENDING**: not verified.

Nothing below is claimed beyond what was read.

| id | source | how obtained | what was verified | status |
|---|---|---|---|---|
| L-BAW | Barone-Adesi & Whaley (1987), J. Finance 42(2):301–320 | PDF attached by the user (scan) | Eqs (5)–(6), (9)–(13), (18)–(20), (23)–(25), (26)–(29), (30)–(33) and footnote 9 read on pp. 303–310. Tables I, IV and V (pp. 311–317) transcribed. Appendix pp. 318–319 read, including the T > 1 caveat on p. 318. `amopt.pricing.approx.baw` reproduces all 95 printed quadratic-approximation cells within 0.005 (2-decimal rounding); max deviation 0.00499. It reproduces every printed European cell except one illegible cell (Table V, b = 0.04 put, S = 80: 14.39 or 14.59; closed form 14.589), which is excluded and documented in `tests/unit/test_baw.py` | **V-SRC + V-NUM**. Implemented as a labelled approximation (`diagnostics["approximation"] = True`) |
| L-LS-1 | Longstaff & Schwartz (2001), RFS 14(1):113–147 | PDF attached by the user. The user also verified it independently against the University of Chicago copy | Section 3, p. 126: exercisable 50 times per year up to and including expiry; constant plus three Laguerre polynomials; implicit FD with 40,000 time steps per year and 1,000 stock steps. Table 1, p. 127: all 20 rows (S 36–44, σ 0.2/0.4, T 1/2; K = 40, r = 0.06), with 100,000 paths (50,000 plus antithetic) | **V-SRC**. Register: the existing entry was revised to revision 2 (sources only). 19 rows were added: 14 independently reproduced and 5 provisional (S-3) |
| L-FV-1 | Forsyth & Vetzal (2002), SIAM J. Sci. Comput. 23(6); preprint con7.pdf | Fetch tool (Phase 1D), re-read in Phase 2 | Eq. (10.1) selector, D = 1, dt0 = 1e-3 and dnorm = 0.2 on the coarsest grid, ÷4 and ÷2 per refinement. Table 8.1 implicit ratios 3.2 / 3.0 / 2.8. Table 11.1 implicit: 3.07008 at 865 nodes and 239 steps; step counts 18/33/63/122/239 | **V-SRC** (formula, re-read). Our adaptive ladder reproduces the Table 11.1 step counts exactly (time-stepping.md §1) |
| L-LR-2 | Leisen & Reimer (1996), Applied Math. Finance 3(4):319–346 | **Not obtained** | — | **PENDING** (unchanged). The LR tree rests on the 1995 working paper plus QuantLib 1.40 source (L-LR-1, L-LR-3) |
| L-IE | Early-exercise-premium integral equation for the American put (Kim 1990; Jacka 1991; Carr, Jarrow & Myneni 1992) | **Not obtained**; used as a standard textbook representation | Nothing from these papers is quoted or used except the representation itself, which is written out in `amopt.validation.boundary_ie`. Its numerical solution converges (n = 1000 vs 2000: ≤ 2.4e-5 at the comparison dates). It is independent of the PDE and lattice code | **V-NUM** only. Papers PENDING |

## Findings from the verification

- **S-1. The BAW applicability conditions in the code come from the paper.**
  - r ≤ 0 gives UNSUPPORTED: the derivation uses K(T) = 1 − e^{−rT} > 0.
  - European contracts and cash dividends are UNSUPPORTED.
  - T > 1 is computed but flagged `outside_recommended_range` (p. 318).
  - In the harness, BAW is scored as *model approximation error*: BAW minus the converged
    American PDE value. That error is kept separate from the engines' discretisation errors.
- **S-2. The 50-date Bermudan benchmark is a different problem from the continuous American
  benchmark** (4.478 against 4.486674), and the two stay separate entries. Their difference,
  about 0.0089, is the value of continuous exercise between the dates.
- **S-3. Five Table 1 rows (all with σ = 0.40 and T = 2) are not reproduced within rounding.**
  - The printed FD values exceed two independent amopt lattices by 1.2e-3 to 5.8e-3. The
    lattices are restricted to the 100 exercise dates and agree with each other within 2.6e-5.
  - The printed values lie *between* those Bermudan values and amopt's continuous-exercise
    American value; the American minus printed difference ranges from −6.2e-3 to +2.9e-4.
  - The closed-form European column agrees with amopt BSM to 5e-4 in all 20 rows, so a
    transcription error is unlikely.
  - Hypothesis, not verified: discretisation error in the paper's FD scheme (1,000 stock steps).
    The paper says only that implicit and explicit FD agree "generally within one cent".
  - LSM is within 1.7 standard errors of the lattice value in every row and does not decide the
    question.
  - Following the predefined rule (`configs/phase2/ls_table1.toml`), the five rows are
    registered as **provisional**, with their printed values **unchanged**.

## Remaining blockers

| id | blocker | status |
|---|---|---|
| B-2 | Leisen-Reimer 1996 journal version | Open, non-blocking (the working paper and QuantLib are used) |
| B-7 | WRDS / OptionMetrics access | Open; Phase 2V and later only. Not needed for Phase 2 |
| B-11 | BAW benchmark | **Resolved** (L-BAW) |
| B-12 | LS Table 1 transcription | **Resolved** (L-LS-1); new open item S-3 (five provisional rows) |
| B-13 | Integral-equation papers (L-IE) | Open, non-blocking: the representation is standard and the solver is checked numerically |
