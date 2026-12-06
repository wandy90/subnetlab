"""Yuma math tests on hand-computable examples.

Runnable with both pytest and plain unittest:
    python -m unittest discover -s tests -v
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from subnetlab.yuma import (  # noqa: E402
    YumaParams,
    compute_dividends,
    compute_ranks,
    update_bonds,
    weighted_quantile,
    yuma_epoch,
)


class TestWeightedQuantile(unittest.TestCase):
    def test_stake_weighted_median(self):
        # Values 0.1 (stake 0.4) and 0.5 (stake 0.6): the median by stake
        # is 0.5, because 0.1 only carries 40% of stake.
        self.assertAlmostEqual(weighted_quantile([0.5, 0.1], [0.6, 0.4], 0.5), 0.5)
        # At q=0.3 the cumulative stake reaches 30% already at 0.1.
        self.assertAlmostEqual(weighted_quantile([0.5, 0.1], [0.6, 0.4], 0.3), 0.1)

    def test_zero_stake(self):
        self.assertEqual(weighted_quantile([0.7], [0.0], 0.5), 0.0)


class TestRankMath(unittest.TestCase):
    """3 miners x 2 validators, computed by hand.

    S = [0.6, 0.4]
    W = [[0.5, 0.3, 0.2],
         [0.1, 0.6, 0.3]]
    Stake-weighted median clips per miner: [0.5, 0.3, 0.2]
    Clipped W: [[0.5, 0.3, 0.2], [0.1, 0.3, 0.2]]
    R = [0.6*0.5 + 0.4*0.1,  0.6*0.3 + 0.4*0.3,  0.6*0.2 + 0.4*0.2]
      = [0.34, 0.30, 0.20],  sum 0.84.
    """

    S = [0.6, 0.4]
    W = [[0.5, 0.3, 0.2], [0.1, 0.6, 0.3]]

    def test_clips(self):
        _, _, clips = compute_ranks(self.W, self.S, 0.5)
        for got, want in zip(clips, [0.5, 0.3, 0.2]):
            self.assertAlmostEqual(got, want)

    def test_ranks_and_incentive(self):
        ranks, incentive, _ = compute_ranks(self.W, self.S, 0.5)
        for got, want in zip(ranks, [0.34, 0.30, 0.20]):
            self.assertAlmostEqual(got, want)
        for got, want in zip(incentive, [0.34 / 0.84, 0.30 / 0.84, 0.20 / 0.84]):
            self.assertAlmostEqual(got, want)
        self.assertAlmostEqual(sum(incentive), 1.0)

    def test_clipping_bounds_a_whale(self):
        # One validator with 90% stake loves miner 0 (weight 1.0); the
        # median clip is set by the small validator's 0.2, so miner 0's
        # rank is mostly the *clipped* contribution.
        ranks, _, clips = compute_ranks([[1.0, 0.0], [0.2, 0.8]], [0.9, 0.1], 0.5)
        self.assertAlmostEqual(clips[0], 1.0)  # 90% stake reaches median at 1.0
        self.assertAlmostEqual(ranks[0], 0.9 * 1.0 + 0.1 * 0.2)


class TestBondsAndDividends(unittest.TestCase):
    def test_bonds_ema_single_step(self):
        # dB target: W*R = [0.25*0.2, 0.75*0.8] = [0.05, 0.60], normalized
        # [1/13, 12/13]; with alpha=0.5 from zero bonds -> half of target.
        bonds = update_bonds([[0.0, 0.0]], [[0.25, 0.75]], [0.2, 0.8], 0.5)
        self.assertAlmostEqual(bonds[0][0], 0.5 * (0.05 / 0.65))
        self.assertAlmostEqual(bonds[0][1], 0.5 * (0.60 / 0.65))

    def test_bonds_converge_to_target(self):
        bonds = [[0.0, 0.0]]
        for _ in range(200):
            bonds = update_bonds(bonds, [[0.25, 0.75]], [0.2, 0.8], 0.1)
        self.assertAlmostEqual(bonds[0][0], 0.05 / 0.65, places=6)
        self.assertAlmostEqual(bonds[0][1], 0.60 / 0.65, places=6)

    def test_dividends_normalized(self):
        bonds = [[0.5, 0.5], [0.9, 0.1]]
        dividends = compute_dividends(bonds, [0.3, 0.7])
        self.assertAlmostEqual(sum(dividends), 1.0)
        # Validator 0: 0.5*0.3+0.5*0.7 = 0.50; validator 1: 0.9*0.3+0.1*0.7 = 0.34
        self.assertAlmostEqual(dividends[0], 0.50 / 0.84)
        self.assertAlmostEqual(dividends[1], 0.34 / 0.84)


class TestEmissionSplit(unittest.TestCase):
    def test_epoch_payouts_sum_to_emission(self):
        params = YumaParams(emission_per_epoch=2.0)
        outcome = yuma_epoch(
            TestRankMath.W, TestRankMath.S, [[0.0] * 3, [0.0] * 3], params
        )
        total = (
            outcome.owner_payout
            + sum(outcome.miner_payouts)
            + sum(outcome.validator_payouts)
        )
        self.assertAlmostEqual(total, 2.0)
        self.assertAlmostEqual(outcome.owner_payout, 0.18 * 2.0)
        self.assertAlmostEqual(sum(outcome.miner_payouts), 0.41 * 2.0)
        self.assertAlmostEqual(sum(outcome.validator_payouts), 0.41 * 2.0)

    def test_custom_split(self):
        params = YumaParams(
            owner_share=0.1, miner_share=0.5, validator_share=0.4,
            emission_per_epoch=1.0,
        )
        outcome = yuma_epoch([[1.0]], [1.0], [[0.0]], params)
        self.assertAlmostEqual(outcome.owner_payout, 0.1)
        self.assertAlmostEqual(outcome.miner_payouts[0], 0.5)
        self.assertAlmostEqual(outcome.validator_payouts[0], 0.4)


if __name__ == "__main__":
    unittest.main()
