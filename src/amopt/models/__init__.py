"""Risk-neutral (Q) dynamic models for pricing and calibration (Phase 6).

Every model here is a **Q-measure** object: its drift is the carry (r - q), and its
parameters are what calibration to option prices recovers. None of them is a forecast of the
underlying or of future option prices; real-world (P) dynamics and their link to Q are Phase 7-8
(docs/phase6/specification.md, principle 2). Each model carries ``measure = "Q"`` and the
forecasting code (when it exists) must refuse Q objects.
"""
