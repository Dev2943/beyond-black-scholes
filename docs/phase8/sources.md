# Phase 8 source-verification register

**Status key:**
- **used**: the implementation relies on a standard result that the cited work is commonly
  credited with, checked here only by the tests named;
- **not read**: the paper itself has not been read in this project. Reading it, and checking
  that it says what the "role" column assumes, is an **open verification task**.

No content of any paper is quoted or paraphrased beyond its commonly known subject. Nothing
here is a claim that a paper supports a result of this project.

| id | reference | role in Phase 8 | status | checked by |
|---|---|---|---|---|
| S8-1 | Heston, S. L. (1993). A closed-form solution for options with stochastic volatility with applications to bond and currency options. *Review of Financial Studies* 6(2). | the Q model of g_heston (characteristic function as implemented in Phase 6, Albrecher form) | not read (Phase 6 verified the implementation against QuantLib) | Phase 6 reference tests; `test_the_heston_filter_recovers_a_known_variance` |
| S8-2 | Fang, F., Oosterlee, C. W. (2008). A novel pricing method for European options based on Fourier-cosine series expansions. *SIAM Journal on Scientific Computing* 31(2). | COS pricing of the Heston smile table | not read (Phase 6 verified COS against QuantLib and Gil-Pelaez) | Phase 6 tests |
| S8-3 | Dumas, B., Fleming, J., Whaley, R. E. (1998). Implied volatility functions: empirical tests. *Journal of Finance* 53(6). | the idea of a low-order polynomial implied-volatility function in moneyness and maturity (the LSC form) | not read: open task | `test_lsc_recovers_its_parameters_and_refuses_unidentified_days` (the fit itself) |
| S8-4 | Gonçalves, S., Guidolin, M. (2006). Predictable dynamics in the S&P 500 index options implied volatility surface. *Journal of Business* 79(3). | modelling the coefficients of such a surface function with a VAR (the g_lsc_var design) | not read: open task | the Phase 8 experiments (synthetic) |
| S8-5 | Cont, R., da Fonseca, J. (2002). Dynamics of implied volatility surfaces. *Quantitative Finance* 2(1). | factor (PCA) dynamics of the surface (the Phase 7 pca/var benchmarks) | not read: open task | Phase 7 tests |
| S8-6 | Bernales, A., Guidolin, M. (2014). Can we forecast the implied volatility surface dynamics of equity options? *Journal of Banking & Finance* 46. | context for surface-dynamics forecasting | not read: open task | – |
| S8-7 | Derman, E. (1999). Regimes of volatility. *Risk* 12(4). | the sticky-strike / sticky-delta / sticky-moneyness rules | not read: open task | Phase 7 proof that sticky-delta equals sticky-moneyness in this parametrisation |
| S8-8 | Kilian, L. (1998). Small-sample confidence intervals for impulse response functions. *Review of Economics and Statistics* 80(2). | residual-bootstrap re-estimation of a VAR as a representation of parameter uncertainty (g_lsc_var_pu) | not read: open task | `diag["g_lsc_var_pu"]["IDX:stable_refits"]` in the tests |
| S8-9 | Gneiting, T., Raftery, A. E. (2007). Strictly proper scoring rules, prediction, and estimation. *Journal of the American Statistical Association* 102(477). | CRPS as the probabilistic loss | used (Phase 2V) | Phase 2V metric tests |
| S8-10 | Diebold, F. X., Mariano, R. S. (1995). Comparing predictive accuracy. *JBES* 13(3); Harvey, Leybourne, Newbold (1997). *IJF* 13(2); Holm, S. (1979). *Scand. J. Statist.* 6(2). | the DM test with the HLN correction, and Holm's adjustment | used (Phase 2V) | Phase 2V size studies (Holm FWER 6.1%, DM size 0.068 at h = 1) |

Phase 7's register (S7-1..S7-9) remains in force; its unread entries are still open.
