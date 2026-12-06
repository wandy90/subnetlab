"""Metrics: who captured the emission, how concentrated it is, and what the
subnet got for its money.

The headline number for a mechanism designer is *attacker capture*: the
share of miner emission that flows to identities whose delivered quality
does not justify it (Sybil identities, cartel miners, lazy miners,
observation-gaming adaptive miners). Everything else supports it:

  * honest share       -- the complement a healthy mechanism maximizes.
  * Gini (miner payouts) -- reward concentration among miners.
  * dividend HHI       -- reward concentration among validators.
  * efficiency         -- miner emission paid per unit of *delivered*
    quality. A Sybil swarm inflates this badly: it is paid per identity
    but delivers once.
"""

from __future__ import annotations

ATTACKER_GROUPS = ("sybil", "cartel", "lazy", "adaptive")


def gini(values):
    """Gini coefficient of a payout vector (0 = equal, 1 = one takes all)."""
    vals = sorted(values)
    n = len(vals)
    total = sum(vals)
    if n == 0 or total <= 0:
        return 0.0
    weighted = sum((i + 1) * v for i, v in enumerate(vals))
    return (2.0 * weighted) / (n * total) - (n + 1.0) / n


def hhi(values):
    """Herfindahl index of a normalized distribution (sum of squares)."""
    return sum(v * v for v in values)


def epoch_record(epoch, miners, miner_payouts, dividends, miner_emission_total):
    """Aggregate one epoch's payouts into a metric record."""
    group_payouts = {}
    for miner, payout in zip(miners, miner_payouts):
        group_payouts[miner.group] = group_payouts.get(miner.group, 0.0) + payout
    if miner_emission_total > 0:
        group_shares = {
            g: p / miner_emission_total for g, p in group_payouts.items()
        }
    else:
        group_shares = {g: 0.0 for g in group_payouts}
    attacker_capture = sum(group_shares.get(g, 0.0) for g in ATTACKER_GROUPS)
    delivered = sum(m.delivered_quality for m in miners)
    efficiency = (
        miner_emission_total / delivered if delivered > 0 else float("inf")
    )
    return {
        "epoch": epoch,
        "n_miners": len(miners),
        "group_shares": group_shares,
        "attacker_capture": attacker_capture,
        "honest_share": group_shares.get("honest", 0.0),
        "gini_miners": gini(miner_payouts),
        "dividend_hhi": hhi(dividends),
        "efficiency": efficiency,
    }


def _mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def summarize(history):
    """Collapse per-epoch records into the headline summary numbers."""
    groups = set()
    for rec in history:
        groups.update(rec["group_shares"])
    per_group = {
        g: _mean([rec["group_shares"].get(g, 0.0) for rec in history])
        for g in sorted(groups)
    }
    finite_eff = [rec["efficiency"] for rec in history if rec["efficiency"] != float("inf")]
    return {
        "epochs": len(history),
        "attacker_capture": _mean([rec["attacker_capture"] for rec in history]),
        "honest_share": _mean([rec["honest_share"] for rec in history]),
        "group_shares": per_group,
        "mean_gini_miners": _mean([rec["gini_miners"] for rec in history]),
        "final_gini_miners": history[-1]["gini_miners"] if history else 0.0,
        "mean_dividend_hhi": _mean([rec["dividend_hhi"] for rec in history]),
        "mean_efficiency": _mean(finite_eff),
        # The "price of gaming" for a scenario is exactly its attacker
        # capture: emission bought with gaming instead of work.
        "price_of_gaming": _mean([rec["attacker_capture"] for rec in history]),
    }
