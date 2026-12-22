"""Minimal, dependency-free SVG plots for the Phase 2 study reports (log-log lines and
histograms). Kept deliberately small: matplotlib is not a project dependency, and adding it
to the locked environment (CI installs every group) only for static report figures was not
justified."""

from __future__ import annotations

import math
from pathlib import Path

PALETTE = ["#2f6fb0", "#c0504d", "#4e9a06", "#8064a2", "#d08a00", "#3a3a3a"]
W, H, ML, MR, MT, MB = 640, 400, 70, 150, 40, 50


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _ticks(lo: float, hi: float) -> list[int]:
    return list(range(math.floor(lo), math.ceil(hi) + 1))


def loglog(
    path: Path, title: str, xlabel: str, ylabel: str, series: dict[str, list[tuple[float, float]]]
) -> None:
    pts = [(x, y) for s in series.values() for x, y in s if x > 0 and y > 0]
    if not pts:
        return
    lx = [math.log10(x) for x, _ in pts]
    ly = [math.log10(y) for _, y in pts]
    x0, x1 = math.floor(min(lx)), math.ceil(max(lx))
    y0, y1 = math.floor(min(ly)), math.ceil(max(ly))
    x1, y1 = max(x1, x0 + 1), max(y1, y0 + 1)

    def px(x: float) -> float:
        return ML + (math.log10(x) - x0) / (x1 - x0) * (W - ML - MR)

    def py(y: float) -> float:
        return H - MB - (math.log10(y) - y0) / (y1 - y0) * (H - MT - MB)

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
        f'font-family="sans-serif" font-size="11">',
        f'<text x="{W / 2}" y="20" text-anchor="middle" font-size="13">{_esc(title)}</text>',
    ]
    for t in _ticks(x0, x1):
        X = ML + (t - x0) / (x1 - x0) * (W - ML - MR)
        out.append(f'<line x1="{X}" y1="{MT}" x2="{X}" y2="{H - MB}" stroke="#e5e5e5"/>')
        out.append(f'<text x="{X}" y="{H - MB + 15}" text-anchor="middle">1e{t}</text>')
    for t in _ticks(y0, y1):
        Y = H - MB - (t - y0) / (y1 - y0) * (H - MT - MB)
        out.append(f'<line x1="{ML}" y1="{Y}" x2="{W - MR}" y2="{Y}" stroke="#e5e5e5"/>')
        out.append(f'<text x="{ML - 6}" y="{Y + 4}" text-anchor="end">1e{t}</text>')
    out.append(
        f'<rect x="{ML}" y="{MT}" width="{W - ML - MR}" height="{H - MT - MB}" '
        f'fill="none" stroke="#888"/>'
    )
    for i, (name, s) in enumerate(series.items()):
        c = PALETTE[i % len(PALETTE)]
        good = [(x, y) for x, y in s if x > 0 and y > 0]
        if len(good) > 1:
            d = " ".join(f"{px(x):.1f},{py(y):.1f}" for x, y in good)
            out.append(f'<polyline points="{d}" fill="none" stroke="{c}" stroke-width="2"/>')
        for x, y in good:
            out.append(f'<circle cx="{px(x):.1f}" cy="{py(y):.1f}" r="3" fill="{c}"/>')
        ly_ = MT + 14 + 16 * i
        out.append(
            f'<line x1="{W - MR + 10}" y1="{ly_}" x2="{W - MR + 30}" y2="{ly_}" '
            f'stroke="{c}" stroke-width="2"/>'
        )
        out.append(f'<text x="{W - MR + 35}" y="{ly_ + 4}">{_esc(name)}</text>')
    out.append(
        f'<text x="{(ML + W - MR) / 2}" y="{H - 12}" text-anchor="middle">{_esc(xlabel)}</text>'
    )
    out.append(
        f'<text x="16" y="{(MT + H - MB) / 2}" text-anchor="middle" '
        f'transform="rotate(-90 16 {(MT + H - MB) / 2})">{_esc(ylabel)}</text>'
    )
    out.append("</svg>")
    path.write_text("\n".join(out))


def histogram(
    path: Path,
    title: str,
    xlabel: str,
    groups: dict[str, list[float]],
    lo: float,
    hi: float,
    bins: int = 24,
) -> None:
    """Overlaid step histograms of already-transformed values (e.g. log10 errors)."""
    width = (hi - lo) / bins
    counts = {}
    for name, vals in groups.items():
        c = [0] * bins
        for v in vals:
            if math.isfinite(v):
                c[min(max(int((v - lo) / width), 0), bins - 1)] += 1
        counts[name] = c
    cmax = max([max(c) for c in counts.values()] + [1])

    def px(v: float) -> float:
        return ML + (v - lo) / (hi - lo) * (W - ML - MR)

    def py(n: float) -> float:
        return H - MB - n / cmax * (H - MT - MB)

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
        f'font-family="sans-serif" font-size="11">',
        f'<text x="{W / 2}" y="20" text-anchor="middle" font-size="13">{_esc(title)}</text>',
        f'<rect x="{ML}" y="{MT}" width="{W - ML - MR}" height="{H - MT - MB}" '
        f'fill="none" stroke="#888"/>',
    ]
    for t in range(math.ceil(lo), math.floor(hi) + 1):
        out.append(f'<text x="{px(t)}" y="{H - MB + 15}" text-anchor="middle">{t}</text>')
    for k in range(5):
        n = cmax * k / 4
        out.append(f'<text x="{ML - 6}" y="{py(n) + 4}" text-anchor="end">{n:.0f}</text>')
    for i, (name, c) in enumerate(counts.items()):
        col = PALETTE[i % len(PALETTE)]
        pts = [f"{px(lo):.1f},{py(0):.1f}"]
        for b, n in enumerate(c):
            pts += [
                f"{px(lo + b * width):.1f},{py(n):.1f}",
                f"{px(lo + (b + 1) * width):.1f},{py(n):.1f}",
            ]
        pts.append(f"{px(hi):.1f},{py(0):.1f}")
        out.append(
            f'<polyline points="{" ".join(pts)}" fill="none" stroke="{col}" stroke-width="1.8"/>'
        )
        ly_ = MT + 14 + 16 * i
        out.append(
            f'<line x1="{W - MR + 10}" y1="{ly_}" x2="{W - MR + 30}" y2="{ly_}" '
            f'stroke="{col}" stroke-width="2"/>'
        )
        out.append(f'<text x="{W - MR + 35}" y="{ly_ + 4}">{_esc(name)} (n={sum(c)})</text>')
    out.append(
        f'<text x="{(ML + W - MR) / 2}" y="{H - 12}" text-anchor="middle">{_esc(xlabel)}</text>'
    )
    out.append("</svg>")
    path.write_text("\n".join(out))
