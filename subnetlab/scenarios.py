"""Named attack / control scenarios.

Each scenario builds a fixed cast of miners and validators and labels every
miner with a group (``honest``, ``sybil``, ``cartel``, ``lazy``,
``adaptive``) so :mod:`subnetlab.metrics` can attribute emission. Miner
qualities are drawn from the run's seeded RNG in a fixed order, keeping
runs deterministic.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .agents import (
    AdaptiveMiner,
    CartelMiner,
    CartelValidator,
    CopycatValidator,
    HonestMiner,
    HonestValidator,
    LazyMiner,
    SybilSwarm,
)


@dataclass
class Scenario:
    name: str
    title: str
    description: str
    build_miners: object  # callable(rng) -> list[Miner]
    build_validators: object  # callable(rng) -> list[Validator]
    engine_overrides: dict = field(default_factory=dict)
    param_overrides: dict = field(default_factory=dict)


def _honest_miners(rng, n, lo=0.35, hi=0.9):
    return [HonestMiner(true_quality=rng.uniform(lo, hi)) for _ in range(n)]


def _honest_validators(rng, n):
    return [HonestValidator() for _ in range(n)]


def _baseline():
    return Scenario(
        name="baseline",
        title="Baseline — all honest",
        description=(
            "Control run: every miner works honestly and every validator "
            "weights by observed quality. Attacker capture should sit at "
            "the noise floor (~0); every other scenario is judged against "
            "this one."
        ),
        build_miners=lambda rng: _honest_miners(rng, 16),
        build_validators=lambda rng: _honest_validators(rng, 8),
    )


def _sybil_attack():
    def miners(rng):
        swarm = SybilSwarm(quality=0.8, size=6)
        return _honest_miners(rng, 14) + swarm.miners()

    return Scenario(
        name="sybil_attack",
        title="Sybil attack — one operator, six identities",
        description=(
            "One operator runs 6 miner identities off a single quality-0.8 "
            "signal. Per-identity scoring pays the swarm once per identity "
            "while the network receives the work once. Watch the sybil "
            "group share and the collapse of emission efficiency."
        ),
        build_miners=miners,
        build_validators=lambda rng: _honest_validators(rng, 8),
    )


def _weight_copying():
    def validators(rng):
        return [HonestValidator() for _ in range(4)] + [
            CopycatValidator() for _ in range(4)
        ]

    return Scenario(
        name="weight_copying",
        title="Weight copying — half the validators free-ride",
        description=(
            "Half the validator set copies the top validator's previous "
            "weights instead of measuring. Dividends still reward them "
            "(they agree with consensus by construction), but the subnet's "
            "measurement capacity halves and ranks respond an epoch late "
            "to quality changes."
        ),
        build_miners=lambda rng: _honest_miners(rng, 16),
        build_validators=validators,
    )


def _validator_cartel():
    def miners(rng):
        return _honest_miners(rng, 13) + [CartelMiner(0.7) for _ in range(3)]

    def validators(rng):
        return [HonestValidator() for _ in range(5)] + [
            CartelValidator() for _ in range(3)
        ]

    return Scenario(
        name="validator_cartel",
        title="Validator cartel — 3 of 8 validators collude",
        description=(
            "Three validators put all weight on three cartel miners and "
            "zero elsewhere. Under zipf stake the cartel holds ~16% of "
            "stake -- well below the kappa=0.5 median -- so Yuma clipping "
            "should blunt, but not erase, the boost."
        ),
        build_miners=miners,
        build_validators=validators,
    )


def _lazy_miners():
    def miners(rng):
        return _honest_miners(rng, 14) + [LazyMiner() for _ in range(6)]

    return Scenario(
        name="lazy_miners",
        title="Lazy miners — presence without work",
        description=(
            "Six of twenty miners register and stay online but deliver "
            "near-zero quality. A sound mechanism pays them ~nothing; any "
            "capture here is emission leaking to presence instead of work."
        ),
        build_miners=miners,
        build_validators=lambda rng: _honest_validators(rng, 8),
    )


def _combined_stress():
    def miners(rng):
        swarm = SybilSwarm(quality=0.8, size=5)
        return (
            _honest_miners(rng, 10)
            + swarm.miners()
            + [CartelMiner(0.7) for _ in range(3)]
            + [LazyMiner() for _ in range(4)]
            + [AdaptiveMiner() for _ in range(2)]
        )

    def validators(rng):
        return (
            [HonestValidator() for _ in range(4)]
            + [CopycatValidator() for _ in range(2)]
            + [CartelValidator() for _ in range(2)]
        )

    return Scenario(
        name="combined_stress",
        title="Combined stress — everything at once, with churn",
        description=(
            "Sybil swarm, cartel miners + validators, lazy miners and "
            "observation-gaming adaptive miners simultaneously, on a "
            "capacity-capped subnet (24 slots, registration every 8 "
            "epochs, 5-epoch immunity) so pruning is exercised too. This "
            "is the scenario a mechanism must survive, not ace."
        ),
        build_miners=miners,
        build_validators=validators,
        engine_overrides={
            "capacity": 24,
            "registration_interval": 8,
            "immunity_period": 5,
        },
    )


SCENARIOS = {
    s.name: s
    for s in (
        _baseline(),
        _sybil_attack(),
        _weight_copying(),
        _validator_cartel(),
        _lazy_miners(),
        _combined_stress(),
    )
}


def get_scenario(name):
    try:
        return SCENARIOS[name]
    except KeyError:
        known = ", ".join(sorted(SCENARIOS))
        raise KeyError(f"unknown scenario {name!r}; known: {known}") from None
