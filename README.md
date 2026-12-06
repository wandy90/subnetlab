# SubnetLab

![SubnetLab — Bittensor Subnet Incentive Simulator](assets/subnetlab-banner.png)

**Stress-test your Bittensor subnet's incentive mechanism before mainnet
money does it for you.**

SubnetLab is a deterministic, zero-dependency simulator of Yuma Consensus.
You describe a subnet — honest participants plus the attackers you fear —
and SubnetLab runs the mechanism epoch by epoch and tells you, in emission
terms, exactly how much of the subnet's payout the attackers capture, how
much honest work keeps, and what the subnet paid per unit of quality it
actually received.

Mechanism design is the highest-weighted judging criterion in the 2026
Bittensor Global Hackathon (30%), and it is the criterion most teams can
only argue about in prose. SubnetLab turns the argument into numbers: run
the Sybil swarm, the weight-copycats, the validator cartel and the lazy
free-riders against *your* parameter choices — kappa, bonds moving
average, emission split — and sweep the parameters until the attacks stop
paying.

## Quickstart

Python 3.10+, standard library only. No install step:

```bash
python -m subnetlab list
python -m subnetlab run sybil_attack --out report.html
python -m subnetlab run validator_cartel --epochs 100 --seed 7
python -m subnetlab sweep validator_cartel --param kappa
python -m subnetlab sweep sybil_attack --param bonds_moving_average --out sweep.html
```

Reports are single self-contained HTML files (inline SVG charts, no
external assets): emission share by group over time, attacker capture vs
honest share, payout concentration (Gini / dividend HHI), and a verdict
table. A generated sample is in [`examples/`](examples/).

Run the tests with either runner:

```bash
python -m unittest discover -s tests -v   # or: pytest tests/
```

## Scenarios

| Scenario | What it tests |
|---|---|
| `baseline` | All honest. The control: attacker capture must be ~0. |
| `sybil_attack` | One operator, 6 identities, one quality signal delivered once but paid per identity. |
| `weight_copying` | Half the validators copy the top validator's last weights instead of measuring. |
| `validator_cartel` | 3 of 8 validators collude to boost 3 cartel miners, zeroing everyone else. |
| `lazy_miners` | 6 of 20 miners present but delivering near-zero quality. |
| `combined_stress` | All of the above at once, on a capacity-capped subnet with registration and pruning. |

Headline metric: **attacker capture** — the mean share of miner emission
flowing to Sybil / cartel / lazy / adaptive (observation-gaming) miners.
Supporting metrics: honest share, Gini of miner payouts, validator
dividend concentration (HHI), and **efficiency** — emission paid per unit
of *delivered* quality, which is where Sybil attacks hurt most (paid per
identity, delivered once).

**Reading a sweep.** `kappa` is the miner-capture lever: too low and any
bloc holding more than a kappa share of stake can clip honest miners to
zero (in `validator_cartel`, kappa = 0.1 hands the cartel ~100% of miner
emission); too high and clipping stops restraining outsized weights. The
chain default 0.5 sits near the optimum — verify that for *your* stake
distribution instead of assuming it. `bonds_moving_average` instead moves
validator-side dynamics (how fast dividends track rank changes); under
static miner quality it does not change miner capture, which the sweep
shows honestly as a flat line.

## How Yuma is modeled

Faithful at the specification level, following the public Yuma Consensus
documentation:

- Rank: `R_i = Σ_j S_j · min(W_ij, κ_i)`, where `κ_i` is the stake-weighted
  kappa-quantile of the weights on miner `i` (κ = 0.5 ⇒ stake-weighted
  median clipping).
- Bonds: per-validator target `ΔB_ij = W_ij · R_i` (row-normalized),
  tracked by EMA with the `bonds_moving_average` parameter.
- Dividends: `D_j = Σ_i B_ij · R_i`, normalized.
- Incentive: normalized rank. Emission split defaults to the classic
  18% owner / 41% miners / 41% validators and is configurable.
- Immunity & pruning: young miners are exempt from pruning; at capacity a
  registration prunes the lowest-incentive non-immune miner.

Validators never see true quality — they score noisy, lagged performance
samples, which is exactly the gap the adaptive-miner strategy exploits.

**Honest simplifications.** One epoch = one weights-and-rewards round (a
tempo on chain). Stake is static during a run. Weights are used as the
strategies produce them (the chain additionally normalizes and quantizes
to u16). Registration arrives on a fixed interval rather than via fees and
proof-of-work. This is a mechanism-design model, not a chain reimplementation
— it is built to compare mechanisms and parameters, not to predict a
specific subnet's payouts to the last rao.

## Project structure

```
subnetlab/
  yuma.py       Yuma Consensus math (ranks, clipping, bonds, dividends)
  agents.py     Miner & validator strategies (honest, sybil, cartel, ...)
  engine.py     Epoch loop: samples -> weights -> Yuma -> churn
  metrics.py    Attacker capture, Gini, HHI, efficiency
  scenarios.py  The six named scenarios
  report.py     Self-contained HTML reports (inline SVG)
  cli.py        list / run / sweep commands
tests/          Hand-computed Yuma tests + engine/scenario tests
examples/       A generated sample report (sybil_attack)
```

## Why this exists

Every subnet launches an economy. The question is never *whether* it will
be gamed — Sybil identities, copied weights and validator cartels are the
default environment — but whether the designer found the profitable
attacks before the attackers did. SubnetLab is the wind tunnel for that
question: cheap, deterministic, and honest about what it leaves out.
