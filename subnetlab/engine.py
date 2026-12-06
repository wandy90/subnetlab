"""Simulation engine: runs agent strategies through Yuma epoch by epoch.

Information model (deliberately realistic): validators never see true
quality. Each epoch every miner produces a performance *sample*; validator
``j`` scores miners from samples lagged by ``obs_lag`` epochs plus its own
observation noise. Bonds, ranks and payouts then follow Yuma exactly as
implemented in :mod:`subnetlab.yuma`.

Registration & pruning (simple level, as on chain): if ``capacity`` is set
and a registration arrives (every ``registration_interval`` epochs), the
subnet accepts it when below capacity; at capacity it prunes the
lowest-incentive miner whose age exceeds ``immunity_period`` -- young
miners are immune, as on chain. If every miner is immune, the registration
is rejected.

Everything is driven by one ``random.Random(seed)`` consumed in a fixed
order, so a run is fully deterministic for a given seed and config.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from . import metrics
from .agents import HonestMiner, clip01
from .yuma import YumaParams, yuma_epoch


@dataclass
class EngineConfig:
    epochs: int = 50
    seed: int = 42
    stake_mode: str = "zipf"  # "zipf" (top validator holds most) or "equal"
    obs_noise: float = 0.05
    obs_lag: int = 1
    capacity: int | None = None
    immunity_period: int = 10
    registration_interval: int | None = None
    params: YumaParams = field(default_factory=YumaParams)


@dataclass
class RunResult:
    scenario: str
    description: str
    config: EngineConfig
    history: list
    summary: dict
    registrations_accepted: int = 0
    registrations_rejected: int = 0
    miners_pruned: int = 0


def _stake_vector(n, mode):
    if mode == "equal":
        raw = [1.0] * n
    elif mode == "zipf":
        raw = [1.0 / (j + 1) for j in range(n)]
    else:
        raise ValueError(f"unknown stake_mode: {mode!r}")
    total = sum(raw)
    return [x / total for x in raw]


class Engine:
    def __init__(self, scenario, config=None, param_overrides=None):
        self.scenario = scenario
        cfg = EngineConfig()
        # Scenario overrides define the world (capacity, churn, ...).
        for key, value in (scenario.engine_overrides or {}).items():
            setattr(cfg, key, value)
        # Caller config wins for every field it sets to a non-default
        # value (the CLI only ever sets epochs/seed this way).
        if config is not None:
            defaults = EngineConfig()
            for key in (
                "epochs",
                "seed",
                "stake_mode",
                "obs_noise",
                "obs_lag",
                "capacity",
                "immunity_period",
                "registration_interval",
            ):
                if getattr(config, key) != getattr(defaults, key):
                    setattr(cfg, key, getattr(config, key))
        params = YumaParams()
        for source in (scenario.param_overrides, param_overrides):
            for key, value in (source or {}).items():
                setattr(params, key, value)
        cfg.params = params
        self.config = cfg

    # -- registration / pruning -------------------------------------------

    def _try_registration(self, miners, bonds, incentive, rng, epoch, stats):
        capacity = self.config.capacity
        candidate = HonestMiner(true_quality=rng.uniform(0.3, 0.85))
        if capacity is None or len(miners) < capacity:
            miners.append(candidate)
            for row in bonds:
                row.append(0.0)
            stats["accepted"] += 1
            return
        # At capacity: prune the lowest-incentive non-immune miner.
        victim = None
        for idx, miner in enumerate(miners):
            if miner.age > self.config.immunity_period:
                if victim is None or incentive[idx] < incentive[victim]:
                    victim = idx
        if victim is None:
            stats["rejected"] += 1
            return
        del miners[victim]
        for row in bonds:
            del row[victim]
        miners.append(candidate)
        for row in bonds:
            row.append(0.0)
        stats["accepted"] += 1
        stats["pruned"] += 1

    # -- main loop ----------------------------------------------------------

    def run(self):
        cfg = self.config
        rng = random.Random(cfg.seed)
        miners = self.scenario.build_miners(rng)
        validators = self.scenario.build_validators(rng)
        for idx, validator in enumerate(validators):
            validator.index = idx
        stakes = _stake_vector(len(validators), cfg.stake_mode)
        next_uid = 0
        for miner in miners:
            miner.uid = next_uid
            next_uid += 1
            miner.age = 0
            miner.registered_epoch = 0
        bonds = [[0.0] * len(miners) for _ in validators]
        sample_history = []  # list of {uid: sample}
        prev_weights = None
        history = []
        stats = {"accepted": 0, "rejected": 0, "pruned": 0}

        for epoch in range(cfg.epochs):
            # 1. Miners perform; the engine records samples by uid.
            samples = {}
            for miner in miners:
                samples[miner.uid] = miner.sample(rng)
            sample_history.append(samples)
            lag_idx = max(0, epoch - cfg.obs_lag)
            base_samples = sample_history[lag_idx]

            # 2. Validators set weights from lagged, noisy observations.
            cartel_indices = {
                i for i, m in enumerate(miners) if m.group == "cartel"
            }
            weights = []
            for validator in validators:
                observations = [
                    clip01(
                        base_samples.get(miner.uid, samples[miner.uid])
                        + rng.gauss(0.0, cfg.obs_noise)
                    )
                    for miner in miners
                ]
                ctx = {
                    "prev_weights": prev_weights,
                    "stakes": stakes,
                    "cartel_indices": cartel_indices,
                    "epoch": epoch,
                    "rng": rng,
                }
                weights.append(validator.weights(observations, ctx))

            # 3. Yuma round: ranks, bonds, dividends, payouts.
            outcome = yuma_epoch(weights, stakes, bonds, cfg.params)
            bonds = outcome.bonds
            miner_emission_total = sum(outcome.miner_payouts)
            history.append(
                metrics.epoch_record(
                    epoch,
                    miners,
                    outcome.miner_payouts,
                    outcome.dividends,
                    miner_emission_total,
                )
            )
            prev_weights = weights

            # 4. Aging, then registration / pruning for the next epoch.
            for miner in miners:
                miner.age += 1
            if (
                cfg.registration_interval
                and epoch > 0
                and epoch % cfg.registration_interval == 0
            ):
                self._try_registration(
                    miners, bonds, outcome.incentive, rng, epoch, stats
                )
                for miner in miners:
                    if miner.uid < 0:
                        miner.uid = next_uid
                        next_uid += 1
                        miner.age = 0
                        miner.registered_epoch = epoch

        return RunResult(
            scenario=self.scenario.name,
            description=self.scenario.description,
            config=cfg,
            history=history,
            summary=metrics.summarize(history),
            registrations_accepted=stats["accepted"],
            registrations_rejected=stats["rejected"],
            miners_pruned=stats["pruned"],
        )
