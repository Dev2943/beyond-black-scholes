# Data-quality report

> **Provenance: synthetic.** Rows marked synthetic or sample are NOT market data; nothing in them is evidence about markets.

## Dataset `synthetic_chains`

- provenance: {'synthetic': 600} (registered: synthetic, licence status: available)
- fingerprint: `85d506d355255aeced5b8e173e4022ade0bbb688ea237fdc5ea0f9e891457662`
- collection log: {'runs': 0, 'status': {}, 'duplicates': 0, 'conflicts': 0}

### SPX

- trade dates 2026-03-02 .. 2026-03-13: 10 of 10 sessions; missing: none; non-session dates: none
- rows 300, per session {'n': 10, 'p10': 30.0, 'p50': 30.0, 'p90': 30.0}; rejected 0
- clock checks: {'quote_after_retrieval': 0, 'published_before_event': 0, 'underlying_desync_s': {'n': 300, 'p10': 2.219362, 'p50': 13.957117, 'p90': 26.595739}}

| reason | count |
|---|---|
| zero_bid | 4 |

| tenor | n | p10 | p50 | p90 (relative spread, accepted quotes) |
|---|---|---|---|---|
| 0-7d | 10 | 0.039962 | 0.040017 | 0.8 |
| 8-30d | 90 | 0.03987 | 0.040006 | 0.133333 |
| 31-90d | 100 | 0.039924 | 0.040001 | 0.040151 |
| 91-365d | 100 | 0.039968 | 0.040002 | 0.040047 |

### SPY

- trade dates 2026-03-02 .. 2026-03-13: 10 of 10 sessions; missing: none; non-session dates: none
- rows 300, per session {'n': 10, 'p10': 30.0, 'p50': 30.0, 'p90': 30.0}; rejected 0
- clock checks: {'quote_after_retrieval': 0, 'published_before_event': 0, 'underlying_desync_s': {'n': 300, 'p10': 1.462557, 'p50': 12.494723, 'p90': 26.258544}}

| reason | count |
|---|---|
| zero_bid | 11 |

| tenor | n | p10 | p50 | p90 (relative spread, accepted quotes) |
|---|---|---|---|---|
| 0-7d | 10 | 0.039906 | 0.040387 | 2.0 |
| 8-30d | 90 | 0.039511 | 0.040078 | 1.0 |
| 31-90d | 100 | 0.039585 | 0.040009 | 0.042211 |
| 91-365d | 100 | 0.039735 | 0.039974 | 0.04022 |

