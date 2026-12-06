"""Yuma Consensus, modeled at the specification level.

This module implements the parts of Bittensor's Yuma Consensus that matter
for incentive-mechanism design, following the public specification
(https://docs.bittensor.com/validators/yuma-consensus):

  * Validators hold stake ``S`` (normalized to sum to 1) and publish a weight
    matrix ``W`` where ``W[j][i]`` is validator ``j``'s weight on miner ``i``.
  * Each miner's weights are *clipped* at ``kappa``: the value at which the
    cumulative stake of validators, sorted by the weight they gave that
    miner, reaches the ``kappa`` quantile of total stake. With the chain
    default ``kappa = 0.5`` this is the stake-weighted median weight.
    Clipping is what stops a single high-stake validator (or a cartel) from
    unilaterally deciding a miner's rank.
  * Miner rank: ``R_i = sum_j S_j * min(W[j][i], kappa_i)``.
    Incentive is the normalized rank: ``I_i = R_i / sum(R)``.
  * Bonds reward validators whose weights agree with the consensus rank.
    The per-epoch bond target is ``dB[j][i] = W[j][i] * R_i``, normalized
    per validator, and bonds move toward it by exponential moving average:
    ``B <- (1 - alpha) * B + alpha * dB`` with ``alpha`` the
    ``bonds_moving_average`` parameter.
  * Validator dividends: ``D_j = sum_i B[j][i] * R_i``, normalized.
  * Emission: each epoch's emission is split between the subnet owner,
    miners (by incentive) and validators (by dividends). The classic split
    is 18% / 41% / 41%.

Honest simplifications (this is a spec-level model, not the Rust chain):

  * One "epoch" here is one weights-and-rewards round (a *tempo* on chain).
  * Stake is static during a run; on chain it changes as holders delegate.
  * Weights are used exactly as the strategies produce them (rows are
    expected to be normalized by the strategies); the chain additionally
    normalizes and quantizes weights to u16.
  * Bonds are computed from the *raw* weight matrix, as specified in the
    task spec for this simulator; the dividends therefore lag rank changes
    by the bonds EMA, which is the effect designers care about.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class YumaParams:
    """Configurable mechanism parameters."""

    kappa: float = 0.5  # stake quantile for weight clipping (0.5 = median)
    bonds_moving_average: float = 0.1  # alpha of the bonds EMA
    owner_share: float = 0.18
    miner_share: float = 0.41
    validator_share: float = 0.41
    emission_per_epoch: float = 1.0  # normalized emission units per epoch

    def validate(self) -> None:
        if not (0.0 < self.kappa <= 1.0):
            raise ValueError("kappa must be in (0, 1]")
        if not (0.0 <= self.bonds_moving_average <= 1.0):
            raise ValueError("bonds_moving_average must be in [0, 1]")
        total = self.owner_share + self.miner_share + self.validator_share
        if abs(total - 1.0) > 1e-9:
            raise ValueError("emission shares must sum to 1")


def weighted_quantile(values, weights, q):
    """Smallest value at which cumulative weight reaches ``q`` of the total.

    This is the clipping statistic of Yuma Consensus: for ``q = kappa`` it
    returns the weight level supported by a ``kappa`` fraction of stake.
    """
    pairs = sorted(zip(values, weights))
    total = float(sum(weights))
    if total <= 0.0 or not pairs:
        return 0.0
    threshold = q * total
    cumulative = 0.0
    for value, weight in pairs:
        cumulative += weight
        if cumulative >= threshold:
            return value
    return pairs[-1][0]


def clip_weights(weights, stake, kappa_q):
    """Clip every miner's weights at its stake-weighted ``kappa_q`` level.

    Returns ``(clipped_weights, clip_levels)``.
    """
    n_validators = len(weights)
    n_miners = len(weights[0]) if n_validators else 0
    clips = [
        weighted_quantile([weights[j][i] for j in range(n_validators)], stake, kappa_q)
        for i in range(n_miners)
    ]
    clipped = [
        [min(weights[j][i], clips[i]) for i in range(n_miners)]
        for j in range(n_validators)
    ]
    return clipped, clips


def compute_ranks(weights, stake, kappa_q):
    """Miner ranks and normalized incentive from a weight matrix.

    ``R_i = sum_j S_j * min(W[j][i], kappa_i)``; incentive is ``R`` normalized.
    Returns ``(ranks, incentive, clip_levels)``.
    """
    clipped, clips = clip_weights(weights, stake, kappa_q)
    n_miners = len(clips)
    ranks = [
        sum(stake[j] * clipped[j][i] for j in range(len(stake)))
        for i in range(n_miners)
    ]
    total = sum(ranks)
    incentive = [r / total if total > 0 else 0.0 for r in ranks]
    return ranks, incentive, clips


def update_bonds(bonds, weights, ranks, alpha):
    """One EMA step of the bonds matrix toward ``W * R`` (per-validator rows).

    ``dB[j][i] = W[j][i] * R_i`` normalized so each validator's row sums to
    1 (a validator with an all-zero target row keeps a zero target row).
    """
    new_bonds = []
    for j, row in enumerate(weights):
        raw = [row[i] * ranks[i] for i in range(len(row))]
        total = sum(raw)
        delta = [x / total if total > 0 else 0.0 for x in raw]
        new_bonds.append(
            [(1.0 - alpha) * bonds[j][i] + alpha * delta[i] for i in range(len(row))]
        )
    return new_bonds


def compute_dividends(bonds, ranks):
    """Validator dividends ``D_j = sum_i B[j][i] * R_i``, normalized to sum 1.

    Returns all zeros if every dividend is zero (e.g. zero ranks), in which
    case the caller decides how to split the validator emission.
    """
    raw = [
        sum(bonds[j][i] * ranks[i] for i in range(len(ranks)))
        for j in range(len(bonds))
    ]
    total = sum(raw)
    if total <= 0:
        return [0.0 for _ in raw]
    return [d / total for d in raw]


@dataclass
class EpochOutcome:
    ranks: list
    incentive: list
    clip_levels: list
    bonds: list
    dividends: list
    miner_payouts: list
    validator_payouts: list
    owner_payout: float


def yuma_epoch(weights, stake, bonds, params):
    """Run one full Yuma round: ranks -> bonds EMA -> dividends -> payouts."""
    params.validate()
    ranks, incentive, clips = compute_ranks(weights, stake, params.kappa)
    new_bonds = update_bonds(bonds, weights, ranks, params.bonds_moving_average)
    dividends = compute_dividends(new_bonds, ranks)
    emission = params.emission_per_epoch
    miner_payouts = [params.miner_share * emission * inc for inc in incentive]
    validator_payouts = [
        params.validator_share * emission * div for div in dividends
    ]
    return EpochOutcome(
        ranks=ranks,
        incentive=incentive,
        clip_levels=clips,
        bonds=new_bonds,
        dividends=dividends,
        miner_payouts=miner_payouts,
        validator_payouts=validator_payouts,
        owner_payout=params.owner_share * emission,
    )
