"""Dependency-free inline-SVG chart builders for the executive report.

Each function returns an SVG string sized with a ``viewBox`` so it scales
responsively inside the HTML report (and prints cleanly to PDF). No external
libraries, fonts or assets — everything is self-contained.
"""

from __future__ import annotations

import html

# Brand palette (espresso + gold, with supporting categorical colours).
INK = "#2B2118"
GOLD = "#C8A24B"
GREEN = "#2E7D62"
RED = "#C0503F"
MUTED = "#8A7F72"
GRID = "#E7E0D5"
CATEGORICAL = [
    "#C8A24B", "#2E7D62", "#4A6FA5", "#B4656F",
    "#7B6CA6", "#D98E45", "#5AA9A3", "#9C7A4D",
]


def _esc(s) -> str:
    return html.escape(str(s))


def _nice_max(v: float) -> float:
    """Round an axis maximum up to a clean number."""
    if v <= 0:
        return 1.0
    import math
    exp = math.floor(math.log10(v))
    base = 10 ** exp
    for m in (1, 1.5, 2, 2.5, 3, 4, 5, 7.5, 10):
        if v <= m * base:
            return m * base
    return 10 * base


def line_chart(series: list[tuple[str, list[float]]], labels: list[str],
               *, height: int = 300, fmt=lambda v: f"{v:,.0f}") -> str:
    """Multi-series line chart. ``series`` = [(name, values)], aligned to labels."""
    w, h = 900, height
    pad_l, pad_r, pad_t, pad_b = 70, 20, 30, 60
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    all_vals = [v for _, vals in series for v in vals if v is not None]
    ymax = _nice_max(max(all_vals) if all_vals else 1)
    n = len(labels)
    xstep = plot_w / max(1, n - 1)

    def x(i):
        return pad_l + i * xstep

    def y(v):
        return pad_t + plot_h - (v / ymax) * plot_h

    parts = [f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" '
             f'font-family="Segoe UI, Helvetica, Arial, sans-serif">']

    # gridlines + y labels
    for g in range(5):
        gv = ymax * g / 4
        gy = y(gv)
        parts.append(f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{w - pad_r}" y2="{gy:.1f}" '
                     f'stroke="{GRID}" stroke-width="1"/>')
        parts.append(f'<text x="{pad_l - 10}" y="{gy + 4:.1f}" text-anchor="end" '
                     f'font-size="12" fill="{MUTED}">{_esc(fmt(gv))}</text>')

    # x labels (thinned to avoid crowding)
    step = max(1, n // 12)
    for i, lab in enumerate(labels):
        if i % step == 0 or i == n - 1:
            parts.append(f'<text x="{x(i):.1f}" y="{h - pad_b + 20}" text-anchor="middle" '
                         f'font-size="11" fill="{MUTED}" transform="rotate(0 {x(i):.1f} {h - pad_b + 20})">{_esc(lab)}</text>')

    colors = [GOLD, GREEN, RED, "#4A6FA5"]
    for si, (name, vals) in enumerate(series):
        color = colors[si % len(colors)]
        pts = [(x(i), y(v)) for i, v in enumerate(vals) if v is not None]
        if not pts:
            continue
        path = "M " + " L ".join(f"{px:.1f},{py:.1f}" for px, py in pts)
        parts.append(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="2.5" '
                     f'stroke-linejoin="round"/>')
        for px, py in pts:
            parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="2.6" fill="{color}"/>')

    # legend
    lx = pad_l
    ly = 16
    for si, (name, _) in enumerate(series):
        color = colors[si % len(colors)]
        parts.append(f'<rect x="{lx}" y="{ly - 9}" width="12" height="12" rx="2" fill="{color}"/>')
        parts.append(f'<text x="{lx + 18}" y="{ly + 1}" font-size="12" fill="{INK}">{_esc(name)}</text>')
        lx += 22 + len(name) * 7.5
    parts.append("</svg>")
    return "".join(parts)


def hbar_chart(data: list[tuple[str, float]], *, height: int | None = None,
               fmt=lambda v: f"{v:,.0f}", color: str = GOLD) -> str:
    """Horizontal bar chart, good for ranked category names."""
    rows = len(data)
    row_h = 34
    w = 900
    h = height or (rows * row_h + 20)
    pad_l, pad_r = 220, 90
    plot_w = w - pad_l - pad_r
    vmax = max((v for _, v in data), default=1) or 1
    parts = [f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" '
             f'font-family="Segoe UI, Helvetica, Arial, sans-serif">']
    for i, (label, value) in enumerate(data):
        cy = 10 + i * row_h
        bw = (value / vmax) * plot_w
        parts.append(f'<text x="{pad_l - 12}" y="{cy + row_h / 2 + 4:.1f}" text-anchor="end" '
                     f'font-size="13" fill="{INK}">{_esc(label)}</text>')
        parts.append(f'<rect x="{pad_l}" y="{cy:.1f}" width="{bw:.1f}" height="{row_h - 12}" '
                     f'rx="4" fill="{color}"/>')
        parts.append(f'<text x="{pad_l + bw + 8:.1f}" y="{cy + row_h / 2 + 4:.1f}" '
                     f'font-size="12" fill="{MUTED}">{_esc(fmt(value))}</text>')
    parts.append("</svg>")
    return "".join(parts)


def vbar_chart(data: list[tuple[str, float]], *, height: int = 280,
               fmt=lambda v: f"{v:,.0f}", color: str = GREEN) -> str:
    """Vertical bar chart for small category sets (segments, day-of-week)."""
    w, h = 900, height
    pad_l, pad_r, pad_t, pad_b = 60, 20, 20, 50
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    n = len(data)
    vmax = _nice_max(max((v for _, v in data), default=1))
    slot = plot_w / max(1, n)
    bw = slot * 0.6
    parts = [f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" '
             f'font-family="Segoe UI, Helvetica, Arial, sans-serif">']
    for g in range(5):
        gv = vmax * g / 4
        gy = pad_t + plot_h - (gv / vmax) * plot_h
        parts.append(f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{w - pad_r}" y2="{gy:.1f}" stroke="{GRID}"/>')
        parts.append(f'<text x="{pad_l - 8}" y="{gy + 4:.1f}" text-anchor="end" font-size="11" '
                     f'fill="{MUTED}">{_esc(fmt(gv))}</text>')
    for i, (label, value) in enumerate(data):
        cx = pad_l + i * slot + (slot - bw) / 2
        bh = (value / vmax) * plot_h
        cy = pad_t + plot_h - bh
        c = CATEGORICAL[i % len(CATEGORICAL)] if color is None else color
        parts.append(f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="3" fill="{c}"/>')
        parts.append(f'<text x="{cx + bw / 2:.1f}" y="{pad_t + plot_h + 18:.1f}" text-anchor="middle" '
                     f'font-size="11" fill="{INK}">{_esc(label)}</text>')
        parts.append(f'<text x="{cx + bw / 2:.1f}" y="{cy - 6:.1f}" text-anchor="middle" '
                     f'font-size="11" fill="{MUTED}">{_esc(fmt(value))}</text>')
    parts.append("</svg>")
    return "".join(parts)


def donut_chart(data: list[tuple[str, float]], *, size: int = 300,
                fmt=lambda v: f"{v:,.0f}") -> str:
    """Donut chart with a side legend."""
    import math
    total = sum(v for _, v in data) or 1
    cx, cy, r, rin = 150, 150, 120, 70
    parts = [f'<svg viewBox="0 0 620 300" xmlns="http://www.w3.org/2000/svg" '
             f'font-family="Segoe UI, Helvetica, Arial, sans-serif">']
    angle = -math.pi / 2
    for i, (label, value) in enumerate(data):
        frac = value / total
        a2 = angle + frac * 2 * math.pi
        large = 1 if frac > 0.5 else 0
        x1, y1 = cx + r * math.cos(angle), cy + r * math.sin(angle)
        x2, y2 = cx + r * math.cos(a2), cy + r * math.sin(a2)
        xi1, yi1 = cx + rin * math.cos(a2), cy + rin * math.sin(a2)
        xi2, yi2 = cx + rin * math.cos(angle), cy + rin * math.sin(angle)
        color = CATEGORICAL[i % len(CATEGORICAL)]
        d = (f"M {x1:.1f} {y1:.1f} A {r} {r} 0 {large} 1 {x2:.1f} {y2:.1f} "
             f"L {xi1:.1f} {yi1:.1f} A {rin} {rin} 0 {large} 0 {xi2:.1f} {yi2:.1f} Z")
        parts.append(f'<path d="{d}" fill="{color}"/>')
        angle = a2
    parts.append(f'<text x="{cx}" y="{cy - 4}" text-anchor="middle" font-size="13" fill="{MUTED}">Total</text>')
    parts.append(f'<text x="{cx}" y="{cy + 18}" text-anchor="middle" font-size="18" '
                 f'font-weight="700" fill="{INK}">{_esc(fmt(total))}</text>')
    # legend
    ly = 40
    for i, (label, value) in enumerate(data):
        color = CATEGORICAL[i % len(CATEGORICAL)]
        pct = value / total * 100
        parts.append(f'<rect x="330" y="{ly - 11}" width="13" height="13" rx="3" fill="{color}"/>')
        parts.append(f'<text x="352" y="{ly}" font-size="13" fill="{INK}">{_esc(label)}</text>')
        parts.append(f'<text x="600" y="{ly}" text-anchor="end" font-size="13" fill="{MUTED}">'
                     f'{pct:.1f}%</text>')
        ly += 30
    parts.append("</svg>")
    return "".join(parts)
