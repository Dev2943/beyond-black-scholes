# data/

Everything in this folder is git-ignored except this file, `licences.toml` and
the empty `synthetic/` folder. Licensed data (WRDS/OptionMetrics, any paid
vendor) must never be committed: `tests/integration/test_layering.py` checks
the ignore rules, and `amopt.data.licensing.require_use` refuses any dataset
not registered in `licences.toml` or used for an unpermitted purpose.
