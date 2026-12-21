"""Derivatives Pricing Engine (empty until Phase 1).

Boundary rule (ADR-0002, enforced by tests/integration/test_layering.py):
modules under ``amopt.pricing`` may import only ``amopt.core``, NumPy and
SciPy. They must never import market data, forecasting, validation,
integration, vendor SDKs, QuantLib, or any API/frontend code. A pricing
function is a pure function of explicitly passed model parameters.
"""
