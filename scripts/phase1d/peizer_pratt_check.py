"""Numerical check of the Peizer-Pratt method-2 inversion used by Leisen-Reimer.

Candidate (QuantLib 1.40 PeizerPrattMethod2Inversion, attachment text):
    a = z / (n + 1/3 + 0.1/(n+1)),   h(z, n) = 1/2 + sign(z) * 1/2 * sqrt(1 - exp(-a^2 (n + 1/6)))
Property to verify: with n odd and j = (n+1)/2, the exact binomial tail
    P[X >= j],  X ~ Bin(n, h(z, n))
approximates Phi(z).  Exact tails via mpmath at 50 digits (regularised incomplete beta).
Also compares against the same formula without the 0.1/(n+1) correction.
"""

from __future__ import annotations

import math

import mpmath as mp

mp.mp.dps = 50


def h(z: float, n: int, corr: float = 0.1) -> float:
    a = z / (n + 1.0 / 3.0 + corr / (n + 1.0))
    e = math.exp(-a * a * (n + 1.0 / 6.0))
    return 0.5 + math.copysign(0.5, z) * math.sqrt(1.0 - e) if z != 0 else 0.5


def tail(n: int, p: float) -> mp.mpf:
    j = (n + 1) // 2
    # P[X >= j] = I_p(j, n - j + 1)
    return mp.betainc(j, n - j + 1, 0, mp.mpf(p), regularized=True)


def main() -> None:
    zs = [-3.0, -1.5, -0.5, -0.1, 0.1, 0.5, 1.5, 3.0]
    print(f"{'n':>6} {'max|tail-Phi| (0.1 corr)':>26} {'(no corr)':>12} {'max rel tail err':>18}")
    for n in (3, 11, 51, 101, 501, 1001, 5001):
        e1 = e0 = rel = 0.0
        for z in zs:
            phi = mp.ncdf(z)
            t1 = tail(n, h(z, n))
            t0 = tail(n, h(z, n, 0.0))
            e1 = max(e1, float(abs(t1 - phi)))
            e0 = max(e0, float(abs(t0 - phi)))
            rel = max(rel, float(abs(t1 - phi) / min(phi, 1 - phi)))
        print(f"{n:>6} {e1:>26.3e} {e0:>12.3e} {rel:>18.3e}")
    # symmetry: h(-z) = 1 - h(z)
    print("symmetry max |h(-z)+h(z)-1|:", max(abs(h(-z, 101) + h(z, 101) - 1) for z in zs))


if __name__ == "__main__":
    main()
