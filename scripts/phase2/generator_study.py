"""Phase 2E: properties of the synthetic generator over many seeded chains (synthetic only).
Output: docs/phase2/data/generator.json and generator_summary.txt.
    uv run --no-sync python -I scripts/phase2/generator_study.py
"""

from __future__ import annotations

import json
import math
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from amopt.validation.synthetic import (  # noqa: E402
    NoiseSpec,
    QuoteFlag,
    ScenarioSpec,
    generate_chain,
    reference_for,
    screen_quote,
)

SCEN = {
    "base": {},
    "negative_rates": {"rate": -0.01, "dividend_yield": -0.02},
    "high_q": {"rate": 0.03, "dividend_yield": 0.07, "volatility": 0.4},
    "cash_dividends": {"cash_dividends": ((0.3, 1.5), (0.8, 1.5))},
}


def main() -> None:
    noise = NoiseSpec(
        p_missing=0.08,
        p_stale=0.08,
        p_crossed=0.04,
        p_negative_bid=0.04,
        p_below_bound=0.04,
        p_nonfinite=0.04,
    )
    out: dict[str, object] = {"noise": noise.__repr__(), "scenarios": {}}
    flags: Counter[str] = Counter()
    confusion: Counter[tuple[str, str]] = Counter()
    lines = []
    for name, kw in SCEN.items():
        for seed in range(3):
            t0 = time.perf_counter()
            ch = generate_chain(ScenarioSpec(seed=100 + seed, noise=noise, **kw))  # type: ignore[arg-type]
            secs = time.perf_counter() - t0
            unc = [q.truth.uncertainty for q in ch.quotes if math.isfinite(q.truth.uncertainty)]
            single = sum(1 for q in ch.quotes if q.truth.secondary_value is None)
            dep = sum(1 for q in ch.quotes if not reference_for(q, "fd_bsm")[2])
            inside = sum(
                1
                for q in ch.quotes
                if q.flag is QuoteFlag.VALID and q.bid <= q.truth.value <= q.ask
            )
            nvalid = sum(1 for q in ch.quotes if q.flag is QuoteFlag.VALID)
            for q in ch.quotes:
                flags[q.flag.value] += 1
                confusion[
                    (q.flag.value, screen_quote(q.bid, q.ask, q.lower_bound, noise.tick).value)
                ] += 1
            rec = {
                "seconds": secs,
                "n": len(ch.quotes),
                "max_truth_unc": max(unc),
                "median_truth_unc": sorted(unc)[len(unc) // 2],
                "single_method": single,
                "not_independent_for_fd": dep,
                "valid_with_truth_inside_spread": inside,
                "valid": nvalid,
                "american_below_european": ch.manifest["american_below_european"],
                "methods": Counter(q.truth.method for q in ch.quotes),
            }
            out["scenarios"][f"{name}-{seed}"] = rec  # type: ignore[index]
            lines.append(
                f"{name:15s} seed {seed}: {len(ch.quotes)} quotes in {secs:.1f}s, "
                f"truth unc max {max(unc):.1e} median {rec['median_truth_unc']:.1e}, "
                f"single-method {single}, truth inside spread {inside}/{nvalid}, "
                f"Am<Eu {rec['american_below_european']}"
            )
    lines.append(
        "\n(defect draws depend only on the seed and quote position, so the four "
        "scenarios share defect patterns per seed; frequencies are tested separately "
        "below on large independent chains)"
    )
    total = sum(flags.values())
    nominal = {
        "missing": 0.08,
        "stale": 0.08,
        "crossed": 0.04,
        "negative_bid": 0.04,
        "below_no_arbitrage_bound": 0.04,
        "nonfinite": 0.04,
        "valid": 0.68,
    }
    lines.append(
        "\nflag frequencies (observed vs nominal; below-bound falls back to crossed "
        "when no bound exceeds 2 ticks):"
    )
    for f, p in nominal.items():
        lines.append(f"  {f:26s} {flags[f] / total:.3f}  nominal {p:.3f}  (n={flags[f]})")
    lines.append("\nscreen confusion (generated -> screened):")
    for (g, s_), n in sorted(confusion.items()):
        lines.append(f"  {g:26s} -> {s_:26s} {n}")
    # frequency test: 10 seeds x 400 European quotes (closed-form truth, fast)
    from scipy.stats import chi2

    big: Counter[str] = Counter()
    for seed in range(10):
        ch = generate_chain(
            ScenarioSpec(
                seed=1000 + seed,
                noise=noise,
                exercises=("european",),
                strikes_rel=tuple(0.5 + 0.05 * i for i in range(20)),
                expiries=tuple(0.1 * (i + 1) for i in range(10)),
            )
        )
        big.update(q.flag.value for q in ch.quotes)
    big["crossed_or_below"] = big.pop("crossed", 0) + big.pop("below_no_arbitrage_bound", 0)
    nom = {
        "missing": 0.08,
        "stale": 0.08,
        "crossed_or_below": 0.08,
        "negative_bid": 0.04,
        "nonfinite": 0.04,
        "valid": 0.68,
    }
    n_big = sum(big.values())
    stat = sum((big[k] - n_big * p_) ** 2 / (n_big * p_) for k, p_ in nom.items())
    pval = float(chi2.sf(stat, len(nom) - 1))
    lines.append(
        f"\nfrequency test, {n_big} quotes over 10 seeds (chi-square, 5 dof): "
        f"stat {stat:.2f}, p = {pval:.3f}"
    )
    for k, p_ in nom.items():
        lines.append(f"  {k:18s} {big[k] / n_big:.4f}  nominal {p_:.3f}")
    out["frequency_test"] = {"counts": dict(big), "nominal": nom, "chi2": stat, "p": pval}
    out["flags"] = dict(flags)
    out["confusion"] = {f"{g}->{s_}": n for (g, s_), n in confusion.items()}
    (ROOT / "docs" / "phase2" / "data" / "generator.json").write_text(
        json.dumps(out, indent=1, default=str)
    )
    txt = "\n".join(lines)
    (ROOT / "docs" / "phase2" / "data" / "generator_summary.txt").write_text(txt + "\n")
    print(txt)


if __name__ == "__main__":
    main()
