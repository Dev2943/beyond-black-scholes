# Phase 7 sources: status

No primary source was re-read in this phase. Each method uses the textbook form stated in
`docs/phase7/specification.md`. Each implementation is checked by recovery on simulated data
(`tests/unit/test_phase7_forecasting.py`) or by construction. Every row is an open
**source-verification task**. No production-level claim rests on any of them.

| id | source | used for | status | evidence now |
|---|---|---|---|---|
| S7-1 | Bollerslev (1986), *J. Econometrics* 31(3) | GARCH(1,1) | not read | α, β recovered within 0.03/0.04 on 4,000 simulated returns |
| S7-2 | Corsi (2009), *J. Financial Econometrics* 7(2) | HAR-RV (here in logs, direct h-step) | not read | coefficient sum recovered within 0.05 on a simulated log-HAR process |
| S7-3 | Derman (1999), "Regimes of volatility", *Risk* | sticky-strike, sticky-moneyness and sticky-delta rules | not read | identities: the three rules coincide when spot and maturity are unchanged; flat surfaces give flat values |
| S7-4 | Cont and da Fonseca (2002), *Quantitative Finance* 2(1) | PCA of implied-volatility surface changes | not read | two-factor structure recovered (> 99% explained) |
| S7-5 | Lütkepohl (2005), *New Introduction to Multiple Time Series Analysis* | VAR, BIC, stability | not read | VAR(1) recovered; explosive process flagged unstable |
| S7-6 | Diebold and Mariano (1995); Harvey, Leybourne and Newbold (1997) | DM test with the HLN correction | implemented in Phase 2V (size study) | Phase 2V-D size and power studies |
| S7-7 | Gneiting and Raftery (2007), *JASA* 102(477) | CRPS, interval score | implemented in Phase 2V | registered CRPS references reproduced by mpmath |
| S7-8 | Heston (1993) | the synthetic DGP A | not read (Phase 6 V6-1) | Albrecher form; QuantLib agreement (Phase 6) |
| S7-9 | Barone-Adesi and Whaley; Phase 1D FD | American repricing | Phase 1D FD (verified) | table vs direct FD (max 0.0105) |
