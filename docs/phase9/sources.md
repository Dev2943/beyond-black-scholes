# Phase 9 source-verification register

Status meanings:
- **verified (bibliographic)**: the citation and abstract were checked against the
  publisher's or an institutional record on 2026-12-23; the full text was not read;
- **not read**: a bibliographic entry from the author's knowledge, not checked in this
  project.

**No Phase 9 claim rests on the contents of a source marked "not read".** Every method here
is specified in full in `specification.md` and tested directly.

| id | source | used for | status |
|---|---|---|---|
| S9-1 | Bali, T. G., Beckmeyer, H., Mörke, M., Weigert, F. (2023). Option return predictability with machine learning and big data. *Review of Financial Studies* 36(9), 3548–3602. doi:10.1093/rfs/hhad017 | context: on more than 12 million equity-option observations (1996–2020), the authors report that nonlinear models improve out-of-sample prediction of option RETURNS. This motivates testing nonlinear learners; it is not evidence about our target (index and ETF option PRICES at fixed horizons, against repricing benchmarks) | verified (bibliographic; abstract only) |
| S9-2 | Friedman, J. H. (2001). Greedy function approximation: a gradient boosting machine. *Annals of Statistics* 29(5) | gradient boosting with squared loss and shrinkage (`learners.GBDT`) | not read |
| S9-3 | Ke, G. et al. (2017). LightGBM: a highly efficient gradient boosting decision tree. *NeurIPS* | histogram-binned split finding | not read |
| S9-4 | Hoerl, A. E., Kennard, R. W. (1970). Ridge regression: biased estimation for nonorthogonal problems. *Technometrics* 12(1) | ridge regression | not read |
| S9-5 | Gneiting, T., Raftery, A. E. (2007). Strictly proper scoring rules, prediction, and estimation. *JASA* 102(477) | CRPS as the primary score; the sample CRPS estimator | not read (CRPS already used and tested since Phase 7) |
| S9-6 | Hutchinson, J. M., Lo, A. W., Poggio, T. (1994). A nonparametric approach to pricing and hedging derivative securities via learning networks. *Journal of Finance* 49(3) | context: learning option prices from data, an early reference | not read |
| S9-7 | Ruf, J., Wang, W. (2020). Neural networks for option pricing and hedging: a literature review. *Journal of Computational Finance* 24(1) | context for the "why no neural network" decision (specification §4); in particular the leakage pitfalls of random train/test splits of option panels | not read |
| S9-8 | Vovk, V., Gammerman, A., Shafer, G. (2005). *Algorithmic Learning in a Random World*. Springer | split-conformal residual pools (the location-scale wrapper uses held-out residuals in that spirit; no conformal guarantee is claimed under serial dependence) | not read |
| S9-9 | Diebold, F. X., Mariano, R. S. (1995); Holm, S. (1979) | inference (unchanged from Phases 2V–8; ADR-0027) | as in the Phase 7 register |

**Open verification tasks:** read S9-2, S9-3 and S9-7 before any real-data claim depends on
the GBDT design or on the neural-network decision.
