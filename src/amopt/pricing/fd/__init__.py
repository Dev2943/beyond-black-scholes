"""Finite-difference engines (Phase 1D-B: Black-Scholes-Merton PDE in log spot)."""

from amopt.pricing.fd.bsm_pde import (
    Convection,
    FDConfig,
    FDEngine,
    Grid,
    MMatrixCheck,
    TimeScheme,
    build_grid,
    check_m_matrix,
    fd_price,
    operator,
    solve,
)

__all__ = [
    "Convection",
    "FDConfig",
    "FDEngine",
    "Grid",
    "MMatrixCheck",
    "TimeScheme",
    "build_grid",
    "check_m_matrix",
    "fd_price",
    "operator",
    "solve",
]
