# Phase 4 adapter fixtures (hand-written, NOT market data)

Every file here was written by hand in the response shape a provider documents (Massive option
chain snapshot, Tradier quotes/expirations/chains, Cboe DataShop Option EOD Summary). All prices,
sizes, open interest and timestamps are invented for tests. They are registered as the dataset
`sample_fixtures` with provenance `sample` in `data/licences.toml`; the Parquet store refuses to
put them in any observed dataset. They test parsing and the schema mapping only: they say nothing
about markets and nothing about whether a provider's real responses match its documentation
(that is gate G1, checked on the first licensed response).
