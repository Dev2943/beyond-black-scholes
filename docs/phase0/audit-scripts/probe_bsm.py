"""Edge-case probes of the existing bsm-pricer (read-only; imports the repo modules)."""
import sys, math, warnings
sys.path.insert(0, '/home/claude/bsm-pricer')
from black_scholes import BlackScholesInputs as I, OptionType as O, price
import greeks as g, implied_vol as iv
def fd(f, x, h): return (f(x + h) - f(x - h)) / (2 * h)
base = dict(S=100, K=100, T=1.0, r=0.05, sigma=0.2)
p = lambda **k: price(I(**{**base, **k}), O.CALL)
print("1. ATM call (S=K=100,T=1,r=.05,s=.2):", repr(p()))
# theta sign/convention: FD in T vs analytic theta
th = g.theta(I(**base), O.CALL); dVdT = fd(lambda T: p(T=T), 1.0, 1e-5)
print(f"2. theta analytic={th:.6f}  dV/dT(FD)={dVdT:.6f}  -> analytic equals -dV/dT: {abs(th + dVdT) < 1e-5}")
rho_fd = fd(lambda r: p(r=r), 0.05, 1e-6); print(f"3. rho analytic={g.rho(I(**base), O.CALL):.6f} FD={rho_fd:.6f}")
# IV with an absolute price tolerance on a tiny-premium option
tiny = price(I(S=100, K=200, T=0.1, r=0.0, sigma=0.5), O.CALL)
got = iv.implied_vol_newton(tiny, 100, 200, 0.1, 0.0, O.CALL)
print(f"4. deep-OTM: true sigma=0.5, premium={tiny:.3e}, Newton returned sigma={got:.6f}")
got_b = iv.implied_vol_bisection(tiny, 100, 200, 0.1, 0.0, O.CALL)
print(f"   bisection returned sigma={got_b:.6f}")
for name, kw in [("T=0", dict(T=0.0)), ("sigma=0", dict(sigma=0.0)), ("r=-0.01 (negative rate)", dict(r=-0.01)), ("S=1e-300", dict(S=1e-300)), ("T=1e-12", dict(T=1e-12))]:
    try:
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter('always'); v = p(**kw)
        print(f"5. {name}: price={v!r}{' warnings=' + str([str(x.message) for x in w]) if w else ''}")
    except Exception as e: print(f"5. {name}: {type(e).__name__}: {e}")
try:
    print("6. dividends supported in inputs:", 'q' in I.__dataclass_fields__)
except Exception as e: print(e)
# IV at intrinsic boundary (price exactly at lower bound)
lb = 100 - 90 * math.exp(-0.05 * 1.0)
for f in (iv.implied_vol_newton, iv.implied_vol_bisection):
    try: print(f"7. {f.__name__} at lower bound -> {f(lb, 100, 90, 1.0, 0.05, O.CALL)}")
    except Exception as e: print(f"7. {f.__name__} at lower bound -> {type(e).__name__}: {str(e)[:90]}")
# vectorisation
import numpy as np
try: print("8. vector S:", price(I(S=np.array([90., 100.]), K=100, T=1, r=.05, sigma=.2), O.CALL))
except Exception as e: print("8. vector S:", type(e).__name__, str(e)[:80])
