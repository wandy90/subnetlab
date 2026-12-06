"""Engine-level tests: scenario attribution, determinism, pruning.

Runnable with both pytest and plain unittest:
    python -m unittest discover -s tests -v
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from subnetlab.agents import HonestMiner, HonestValidator  # noqa: E402
from subnetlab.engine import Engine, EngineConfig  # noqa: E402
from subnetlab.scenarios import Scenario, get_scenario  # noqa: E402


def run(name, epochs=30, seed=7):
    return Engine(
        get_scenario(name), config=EngineConfig(epochs=epochs, seed=seed)
    ).run()


class TestScenarios(unittest.TestCase):
    def test_baseline_has_no_attacker_capture(self):
        result = run("baseline")
        self.assertAlmostEqual(result.summary["attacker_capture"], 0.0)
        self.assertAlmostEqual(result.summary["honest_share"], 1.0)

    def test_sybil_captures_more_than_noise_floor(self):
        baseline = run("baseline")
        sybil = run("sybil_attack")
        sybil_share = sybil.summary["group_shares"]["sybil"]
        # The swarm must beat the baseline capture by a wide margin, and
        # clear an absolute floor: 6 identities at quality 0.8 among 14
        # honest miners cannot be a rounding error.
        self.assertGreater(
            sybil.summary["attacker_capture"],
            baseline.summary["attacker_capture"] + 0.10,
        )
        self.assertGreater(sybil_share, 0.15)

    def test_sybil_efficiency_is_worse_than_baseline(self):
        # Paid per identity, delivers once: emission per unit of delivered
        # quality must rise versus the honest baseline.
        baseline = run("baseline")
        sybil = run("sybil_attack")
        self.assertGreater(
            sybil.summary["mean_efficiency"], baseline.summary["mean_efficiency"]
        )

    def test_lazy_miners_capture_little(self):
        lazy = run("lazy_miners")
        self.assertLess(lazy.summary["group_shares"]["lazy"], 0.05)

    def test_cartel_capture_is_positive_but_clipped(self):
        cartel = run("validator_cartel")
        share = cartel.summary["group_shares"]["cartel"]
        self.assertGreater(share, 0.05)
        # 3 of 24 miners, even boosted, must not take the majority under
        # kappa=0.5 clipping with ~26% cartel stake.
        self.assertLess(share, 0.5)


class TestDeterminism(unittest.TestCase):
    def test_same_seed_same_summary(self):
        a = run("combined_stress", epochs=25, seed=123)
        b = run("combined_stress", epochs=25, seed=123)
        self.assertEqual(a.summary, b.summary)

    def test_different_seed_differs(self):
        a = run("baseline", epochs=25, seed=1)
        b = run("baseline", epochs=25, seed=2)
        self.assertNotEqual(a.summary, b.summary)


def _tiny_scenario(immunity_period):
    return Scenario(
        name="tiny",
        title="tiny",
        description="tiny test subnet",
        build_miners=lambda rng: [HonestMiner(0.5 + 0.1 * i) for i in range(3)],
        build_validators=lambda rng: [HonestValidator() for _ in range(2)],
        engine_overrides={
            "capacity": 3,
            "registration_interval": 1,
            "immunity_period": immunity_period,
        },
    )


class TestRegistrationAndPruning(unittest.TestCase):
    def test_immune_miners_are_never_pruned(self):
        result = Engine(
            _tiny_scenario(immunity_period=1000),
            config=EngineConfig(epochs=6, seed=3),
        ).run()
        self.assertEqual(result.miners_pruned, 0)
        self.assertGreater(result.registrations_rejected, 0)
        self.assertTrue(all(rec["n_miners"] == 3 for rec in result.history))

    def test_pruning_keeps_subnet_at_capacity(self):
        result = Engine(
            _tiny_scenario(immunity_period=0),
            config=EngineConfig(epochs=8, seed=3),
        ).run()
        self.assertGreater(result.miners_pruned, 0)
        self.assertTrue(all(rec["n_miners"] == 3 for rec in result.history))


if __name__ == "__main__":
    unittest.main()
