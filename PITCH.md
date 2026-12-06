# SubnetLab — Pitch

**Project:** SubnetLab — a local incentive-mechanism stress-test simulator for Bittensor subnets
**Track:** Track 2 — Tools and Infrastructure (testing frameworks / performance evaluation)
**Repository:** https://github.com/wandy90/subnetlab
**One-liner:** Before a subnet launches, SubnetLab shows its creators exactly how much emission their incentive mechanism loses to Sybil swarms, weight-copying validators, and validator cartels — and which parameter settings stop it.

## The problem

Every Bittensor subnet is an economy designed before it is a network launched. Its creator picks a scoring rule and lives inside Yuma Consensus parameters — the clipping quantile (kappa), the bonds moving average, the emission split, the immunity period — and those choices decide whether honest miners earn the emission or gamers take it. Today there is no cheap way to test those choices: the first real stress test is mainnet, with real TAO, against real adversaries. Mechanism failures are discovered after launch, when they are most expensive to fix.

## What SubnetLab does

SubnetLab is a deterministic, dependency-free Python simulator of a Bittensor subnet at the mechanism level:

- A spec-level model of **Yuma Consensus**: validator stake and weight matrix, stake-weighted kappa-quantile clipping, rank computation, bonds as an exponential moving average, dividends, incentive, and the configurable emission split (default 18% owner / 41% miners / 41% validators), with registration, immunity period, and pruning at capacity.
- **Adversary strategies built in**: Sybil swarms (one operator, many identities, one delivered signal), weight-copying validators (dividends without measuring), validator cartels (boost insiders, zero outsiders), lazy miners (presence over work), and adaptive miners that game the observation process — alongside honest controls.
- **Metrics that price the gaming**: attacker capture of miner emission, honest share, reward Gini, validator dividend concentration (HHI), and emission paid per unit of delivered quality.
- **Parameter sweeps**: vary one mechanism parameter and watch attacker capture move — turning "is our kappa safe?" into a number, per stake distribution.
- Self-contained HTML reports (inline SVG, no external assets) a creator can attach to a design review.

A default 50-epoch scenario runs in ~0.1 seconds; the full test suite (19 tests, including hand-computed consensus examples) runs anywhere Python 3.10+ runs. No dependencies, no network, fully seeded and reproducible.

## What it found on its first runs (seed 42, 50 epochs)

| Scenario | Attacker capture of miner emission |
|---|---|
| Baseline (all honest) | 0.0% |
| Sybil attack (6 identities, work delivered once) | 38.9% |
| Validator cartel | 26.6% |
| Lazy miners | 3.1% |
| Combined stress (all attacks + churn) | 53.9% |

And the finding that sells the tool: sweeping kappa against a validator cartel is **U-shaped** — at κ = 0.1 the cartel captures **100%** of miner emission (any bloc above the kappa stake share clips honest miners to zero), at κ = 0.5 capture falls to 26.6%, and at κ = 0.9 it rises again to 34.8%. The chain's default sits near the optimum — and SubnetLab can prove that numerically for *your* subnet's stake distribution instead of assuming it. Equally important, it reports negative results honestly: the bonds moving average, for example, moves validator dividend dynamics but not miner capture under static quality, and the documentation says so.

## Why Bittensor (suitability)

SubnetLab exists only because Bittensor makes mechanism design a first-class, per-subnet decision. The commodity a subnet sells is only as good as its incentive mechanism's resistance to gaming; a tool that prices that resistance before launch strengthens every subnet built on the network and raises the quality bar for new ones. It models Yuma Consensus specifically — its clipping, bonds, and immunity mechanics — rather than offering a generic agent-based toy.

## Technical execution

- ~1,700 lines of standard-library-only Python; layered design (`yuma` consensus core, `agents` strategies, `engine` runner, `metrics`, `scenarios`, `report`, `cli`).
- 19 unit tests: hand-computable rank/clipping examples, bonds EMA convergence, emission conservation, determinism (same seed → same numbers), immunity/pruning invariants, and scenario sanity (Sybil capture above the baseline floor; Sybil efficiency worse than honest).
- Honest modeling: simplifications relative to the Rust chain implementation are documented in the code and README, not hidden.

## Scalability and sustainability

The simulator is deliberately cheap: sub-second scenarios mean creators can sweep whole parameter grids in CI before registering a subnet. The architecture extends by adding strategies and consensus variants, not by rewriting the core. As a free open-source tool it needs no emissions or revenue to survive; the roadmap below is ordered by what subnet creators ask for, and a hosted report-sharing service for teams is the natural commercial layer if demand appears.

## Go-to-market

- **Target users:** subnet creators preparing a launch (mechanism design review), validator groups evaluating where to validate, and researchers studying Yuma Consensus.
- **Channels:** the Bittensor Discord and subnet-creator community, documentation-driven discovery (the README is the landing page), and worked example reports (like the kappa U-curve) that creators can cite in their own design docs.
- **Roadmap:** (1) import real subnet parameters and stake distributions from chain data so simulations start from a live subnet's actual state; (2) more consensus/mechanism variants and scoring rules; (3) a small hosted gallery of shareable reports for design reviews; (4) mainnet case studies re-running historical gaming patterns.

## Team

Solo builder project (team of 1), built for the 2026 Bittensor Global Hackathon. All code in this repository was written during the hackathon period; no pre-existing project code is included.
