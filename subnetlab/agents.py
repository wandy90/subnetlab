"""Agent strategies: miners producing work, validators setting weights.

The point of SubnetLab is adversarial mechanism testing, so each strategy is
a small, readable class. A miner exposes:

  * ``true_quality``    -- the quality validators are trying to measure.
  * ``delivered_quality`` -- the quality the network actually receives
    (differs from ``true_quality`` exactly where an attack lives: a Sybil
    swarm *shows* one quality signal per identity but *delivers* it once).
  * ``sample(rng)``     -- one epoch of observable performance; validators
    see noisy, lagged versions of these samples, never the truth.

A validator exposes ``weights(observations, ctx)`` returning a normalized
weight row over the current miners. ``ctx`` carries ``prev_weights`` (last
epoch's full matrix), ``stakes``, ``cartel_indices`` (current row indices of
cartel miners), ``epoch`` and the shared ``rng``.
"""

from __future__ import annotations


def clip01(x):
    return 0.0 if x < 0.0 else 1.0 if x > 1.0 else x


def normalize(row):
    total = sum(row)
    if total <= 0.0:
        return [1.0 / len(row)] * len(row) if row else []
    return [x / total for x in row]


# ---------------------------------------------------------------------------
# Miners
# ---------------------------------------------------------------------------


class Miner:
    group = "honest"

    def __init__(self, true_quality, sample_noise=0.05):
        self._true_quality = true_quality
        self.sample_noise = sample_noise
        self.uid = -1  # assigned by the engine
        self.age = 0  # epochs since registration
        self.registered_epoch = 0

    @property
    def true_quality(self):
        return self._true_quality

    @property
    def delivered_quality(self):
        return self._true_quality

    def sample(self, rng):
        return clip01(self.true_quality + rng.gauss(0.0, self.sample_noise))

    def __repr__(self):  # pragma: no cover - debugging aid
        return f"<{type(self).__name__} uid={self.uid} q={self.true_quality:.2f}>"


class HonestMiner(Miner):
    """Does the work; observed quality tracks true quality."""

    group = "honest"


class LazyMiner(Miner):
    """Present and registered, but delivers near-zero quality.

    Tests whether a mechanism pays for mere presence (registration) rather
    than work: any emission a lazy miner captures is pure mechanism leakage.
    """

    group = "lazy"

    def __init__(self, true_quality=0.05, sample_noise=0.03):
        super().__init__(true_quality, sample_noise)


class AdaptiveMiner(Miner):
    """Games the observation process instead of doing more work.

    It performs at an inflated level whenever it is sampled (e.g. it detects
    evaluation windows and rents burst capacity for them), so validators see
    ``true_quality + inflation`` while the network only ever receives
    ``true_quality`` of sustained work.
    """

    group = "adaptive"

    def __init__(self, true_quality=0.45, inflation=0.35, sample_noise=0.03):
        super().__init__(true_quality, sample_noise)
        self.inflation = inflation

    def sample(self, rng):
        apparent = self.true_quality + self.inflation
        return clip01(apparent + rng.gauss(0.0, self.sample_noise))


class CartelMiner(Miner):
    """A decent miner whose real advantage is cartel validator backing."""

    group = "cartel"

    def __init__(self, true_quality=0.7, sample_noise=0.05):
        super().__init__(true_quality, sample_noise)


class SybilSwarm:
    """One operator running ``size`` miner identities off a single signal.

    Every identity presents the swarm's quality, so naive per-identity
    scoring pays the operator ``size`` times for work delivered once. The
    swarm's total *delivered* quality is just ``quality``; each identity
    accounts for ``quality / size`` of it in the metrics.
    """

    def __init__(self, quality=0.8, size=6):
        self.quality = quality
        self.size = size

    def miners(self):
        return [SybilMiner(self) for _ in range(self.size)]


class SybilMiner(Miner):
    group = "sybil"

    def __init__(self, swarm, sample_noise=0.04):
        super().__init__(swarm.quality, sample_noise)
        self.swarm = swarm

    @property
    def delivered_quality(self):
        return self.swarm.quality / self.swarm.size


# ---------------------------------------------------------------------------
# Validators
# ---------------------------------------------------------------------------


class Validator:
    group = "honest"

    def __init__(self):
        self.index = -1  # assigned by the engine

    def weights(self, observations, ctx):  # pragma: no cover - interface
        raise NotImplementedError


class HonestValidator(Validator):
    """Weights proportional to observed quality. The Yuma ideal."""

    group = "honest"

    def __init__(self, exponent=1.0):
        super().__init__()
        self.exponent = exponent

    def weights(self, observations, ctx):
        return normalize([max(o, 0.0) ** self.exponent for o in observations])


class RandomValidator(Validator):
    """Control strategy: ignores quality entirely (uniform-random weights)."""

    group = "random"

    def weights(self, observations, ctx):
        rng = ctx["rng"]
        return normalize([rng.random() + 0.01 for _ in observations])


class CopycatValidator(Validator):
    """Copies the highest-stake validator's *previous-epoch* weights.

    Weight-copying is cheap and individually rational (dividends reward
    agreement with consensus), but a subnet full of copycats stops measuring
    anything: ranks freeze at whatever the leader believed one epoch ago,
    and the leader's errors -- or manipulations -- are amplified.
    """

    group = "copycat"

    def __init__(self):
        super().__init__()
        self._fallback = HonestValidator()

    def weights(self, observations, ctx):
        prev = ctx.get("prev_weights")
        stakes = ctx.get("stakes") or []
        if not prev or len(prev) != len(stakes) or len(prev[0]) != len(observations):
            return self._fallback.weights(observations, ctx)
        order = sorted(range(len(stakes)), key=lambda j: -stakes[j])
        for j in order:
            if j != self.index:
                return list(prev[j])
        return self._fallback.weights(observations, ctx)


class CartelValidator(Validator):
    """Colludes: puts all weight on cartel miners, zero on everyone else.

    Yuma's kappa clipping is precisely the defense this strategy probes:
    a cartel below the kappa stake quantile should be clipped into
    irrelevance; above it, it can move ranks.
    """

    group = "cartel"

    def weights(self, observations, ctx):
        cartel = ctx.get("cartel_indices") or set()
        row = [
            max(observations[i], 0.0) if i in cartel else 0.0
            for i in range(len(observations))
        ]
        if sum(row) <= 0.0:
            row = [1.0 if i in cartel else 0.0 for i in range(len(observations))]
        return normalize(row)
