"""Self-contained HTML reports: inline SVG only, no external assets.

A report shows, for one scenario run:
  * emission share by miner group over epochs (who is capturing what),
  * attacker capture % and honest share over epochs,
  * the miner-payout Gini curve,
  * a verdict table with the headline summary numbers,
and, when sweep rows are supplied, attacker capture vs the swept parameter.
"""

from __future__ import annotations

import html

GROUP_COLORS = {
    "honest": "#2e7d32",
    "sybil": "#c62828",
    "cartel": "#6a1b9a",
    "lazy": "#ef6c00",
    "adaptive": "#00838f",
    "random": "#757575",
}
_FALLBACK_COLORS = ["#1565c0", "#ad1457", "#4527a0", "#00695c", "#795548"]


def _color(name, idx=0):
    return GROUP_COLORS.get(name, _FALLBACK_COLORS[idx % len(_FALLBACK_COLORS)])


def _chart(series, title, width=720, height=220, y_max=None):
    """Generic XY line chart as inline SVG.

    ``series`` is a list of ``{"label", "color", "points": [(x, y), ...]}``.
    """
    pad_l, pad_r, pad_t, pad_b = 46, 10, 26, 24
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    xs = [x for s in series for x, _ in s["points"]]
    ys = [y for s in series for _, y in s["points"]]
    if not xs or not ys:
        return ""
    x_min, x_max = min(xs), max(xs)
    if y_max is None:
        y_max = max(ys) * 1.1 if max(ys) > 0 else 1.0
    y_min = 0.0
    if x_max == x_min:
        x_max = x_min + 1

    def px(x):
        return pad_l + (x - x_min) / (x_max - x_min) * plot_w

    def py(y):
        return pad_t + plot_h - (y - y_min) / (y_max - y_min) * plot_h

    parts = [
        f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        f'xmlns="http://www.w3.org/2000/svg" role="img">',
        f'<text x="{pad_l}" y="16" font-size="13" font-weight="bold" '
        f'fill="#212121">{html.escape(title)}</text>',
    ]
    # Gridlines + y labels at 0, 1/2, 1 of range.
    for frac in (0.0, 0.5, 1.0):
        yv = y_min + frac * (y_max - y_min)
        y = py(yv)
        parts.append(
            f'<line x1="{pad_l}" y1="{y:.1f}" x2="{width - pad_r}" y2="{y:.1f}" '
            f'stroke="#e0e0e0" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{pad_l - 6}" y="{y + 4:.1f}" font-size="10" '
            f'text-anchor="end" fill="#616161">{yv:.2f}</text>'
        )
    parts.append(
        f'<text x="{pad_l}" y="{height - 6}" font-size="10" fill="#616161">'
        f"{x_min:g}</text>"
    )
    parts.append(
        f'<text x="{width - pad_r}" y="{height - 6}" font-size="10" '
        f'text-anchor="end" fill="#616161">{x_max:g}</text>'
    )
    for s in series:
        pts = " ".join(f"{px(x):.1f},{py(y):.1f}" for x, y in s["points"])
        parts.append(
            f'<polyline points="{pts}" fill="none" stroke="{s["color"]}" '
            f'stroke-width="2"/>'
        )
    # Legend.
    lx = pad_l
    for s in series:
        parts.append(
            f'<rect x="{lx}" y="{height - 20}" width="10" height="10" '
            f'fill="{s["color"]}"/>'
            f'<text x="{lx + 14}" y="{height - 11}" font-size="10" '
            f'fill="#424242">{html.escape(s["label"])}</text>'
        )
        lx += 14 + 7 * len(s["label"]) + 26
    parts.append("</svg>")
    return "".join(parts)


def _verdict(attacker_capture):
    if attacker_capture < 0.02:
        return "PASS — capture at the noise floor"
    if attacker_capture < 0.10:
        return "MINOR LEAK — acceptable for most designs"
    if attacker_capture < 0.25:
        return "MATERIAL LEAK — mechanism needs hardening"
    return "SEVERE — the attack pays; mechanism fails this scenario"


def _pct(x):
    return f"{100.0 * x:.1f}%"


def render_report(result, sweep=None):
    """Render a RunResult (plus optional sweep rows) to one HTML string."""
    history = result.history
    summary = result.summary
    groups = sorted({g for rec in history for g in rec["group_shares"]})

    group_series = [
        {
            "label": g,
            "color": _color(g, i),
            "points": [
                (rec["epoch"], rec["group_shares"].get(g, 0.0)) for rec in history
            ],
        }
        for i, g in enumerate(groups)
    ]
    capture_series = [
        {
            "label": "attacker capture",
            "color": "#c62828",
            "points": [(rec["epoch"], rec["attacker_capture"]) for rec in history],
        },
        {
            "label": "honest share",
            "color": "#2e7d32",
            "points": [(rec["epoch"], rec["honest_share"]) for rec in history],
        },
    ]
    gini_series = [
        {
            "label": "Gini (miner payouts)",
            "color": "#37474f",
            "points": [(rec["epoch"], rec["gini_miners"]) for rec in history],
        },
        {
            "label": "dividend HHI",
            "color": "#8e24aa",
            "points": [(rec["epoch"], rec["dividend_hhi"]) for rec in history],
        },
    ]

    group_rows = "".join(
        f"<tr><td>{html.escape(g)}</td><td>{_pct(summary['group_shares'].get(g, 0.0))}</td></tr>"
        for g in groups
    )
    verdict = _verdict(summary["attacker_capture"])

    sweep_html = ""
    if sweep:
        rows = sweep["rows"]
        sweep_series = [
            {
                "label": "attacker capture",
                "color": "#c62828",
                "points": [(v, cap) for v, cap, _, _ in rows],
            },
            {
                "label": "honest share",
                "color": "#2e7d32",
                "points": [(v, hon) for v, _, hon, _ in rows],
            },
        ]
        sweep_rows = "".join(
            f"<tr><td>{v:g}</td><td>{_pct(cap)}</td><td>{_pct(hon)}</td>"
            f"<td>{g:.3f}</td></tr>"
            for v, cap, hon, g in rows
        )
        sweep_html = f"""
<h2>Parameter sweep: {html.escape(sweep['param'])}</h2>
{_chart(sweep_series, f"Attacker capture vs {html.escape(sweep['param'])}")}
<table>
<tr><th>{html.escape(sweep['param'])}</th><th>Attacker capture</th>
<th>Honest share</th><th>Mean Gini</th></tr>
{sweep_rows}
</table>"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>SubnetLab report — {html.escape(result.scenario)}</title>
<style>
body {{ font-family: system-ui, sans-serif; margin: 2em auto; max-width: 780px;
       color: #212121; padding: 0 1em; }}
table {{ border-collapse: collapse; margin: 1em 0; }}
th, td {{ border: 1px solid #bdbdbd; padding: 4px 12px; text-align: left; }}
th {{ background: #f5f5f5; }}
.verdict {{ font-size: 1.15em; font-weight: bold; }}
svg {{ background: #fff; border: 1px solid #e0e0e0; margin: 0.5em 0; }}
</style>
</head>
<body>
<h1>SubnetLab — {html.escape(result.scenario)}</h1>
<p>{html.escape(result.description)}</p>
<p>Epochs: {summary['epochs']} &middot; seed: {result.config.seed} &middot;
stake: {html.escape(result.config.stake_mode)} &middot;
kappa: {result.config.params.kappa} &middot;
bonds moving average: {result.config.params.bonds_moving_average}</p>
<p class="verdict">Verdict: {html.escape(verdict)}</p>
<h2>Headline numbers</h2>
<table>
<tr><th>Metric</th><th>Value</th></tr>
<tr><td>Attacker capture (mean share of miner emission)</td>
<td>{_pct(summary['attacker_capture'])}</td></tr>
<tr><td>Honest miner share</td><td>{_pct(summary['honest_share'])}</td></tr>
<tr><td>Mean Gini of miner payouts</td><td>{summary['mean_gini_miners']:.3f}</td></tr>
<tr><td>Mean dividend HHI (validators)</td><td>{summary['mean_dividend_hhi']:.3f}</td></tr>
<tr><td>Mean efficiency (emission per unit delivered quality)</td>
<td>{summary['mean_efficiency']:.4f}</td></tr>
<tr><td>Price of gaming</td><td>{_pct(summary['price_of_gaming'])}</td></tr>
</table>
<h2>Emission share by group</h2>
<table>
<tr><th>Group</th><th>Mean share of miner emission</th></tr>
{group_rows}
</table>
<h2>Charts</h2>
{_chart(group_series, "Emission share by group over epochs", y_max=1.0)}
{_chart(capture_series, "Attacker capture vs honest share", y_max=1.0)}
{_chart(gini_series, "Concentration: Gini and dividend HHI", y_max=1.0)}
{sweep_html}
<p><small>Generated by SubnetLab. Yuma Consensus is modeled at the
specification level; see the project README for the simplification
notes.</small></p>
</body>
</html>
"""
