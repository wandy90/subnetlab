"""Command-line interface.

    python -m subnetlab list
    python -m subnetlab run <scenario> [--epochs N] [--seed S]
                                       [--kappa Q] [--bma A] [--out report.html]
    python -m subnetlab sweep <scenario> --param kappa|bonds_moving_average
                                         [--values 0.1,0.3,0.5] [--epochs N]
                                         [--seed S] [--out report.html]
"""

from __future__ import annotations

import argparse
import sys

from .engine import Engine, EngineConfig
from .report import render_report
from .scenarios import SCENARIOS, get_scenario

_PARAM_ALIASES = {
    "kappa": "kappa",
    "kappa_quantile": "kappa",
    "bonds_moving_average": "bonds_moving_average",
    "bma": "bonds_moving_average",
}
_DEFAULT_SWEEP_VALUES = {
    "kappa": [0.1, 0.25, 0.5, 0.75, 0.9],
    "bonds_moving_average": [0.02, 0.05, 0.1, 0.2, 0.4, 0.8],
}


def _print_summary(result):
    s = result.summary
    print(f"Scenario: {result.scenario} — {result.description}")
    print(
        f"Epochs: {s['epochs']}  seed: {result.config.seed}  "
        f"kappa: {result.config.params.kappa}  "
        f"bonds_moving_average: {result.config.params.bonds_moving_average}"
    )
    print(f"Attacker capture : {100.0 * s['attacker_capture']:.1f}% of miner emission")
    print(f"Honest share     : {100.0 * s['honest_share']:.1f}%")
    for group, share in sorted(s["group_shares"].items()):
        print(f"  {group:<10} {100.0 * share:5.1f}%")
    print(f"Mean Gini (miner payouts): {s['mean_gini_miners']:.3f}")
    print(f"Mean dividend HHI        : {s['mean_dividend_hhi']:.3f}")
    print(f"Mean efficiency          : {s['mean_efficiency']:.4f} emission / delivered quality")
    print(f"Price of gaming          : {100.0 * s['price_of_gaming']:.1f}%")
    if result.registrations_accepted or result.registrations_rejected:
        print(
            f"Registrations: {result.registrations_accepted} accepted, "
            f"{result.registrations_rejected} rejected, "
            f"{result.miners_pruned} miners pruned"
        )


def _run_engine(scenario, epochs, seed, param_overrides=None):
    config = EngineConfig()
    if epochs is not None:
        config.epochs = epochs
    if seed is not None:
        config.seed = seed
    return Engine(scenario, config=config, param_overrides=param_overrides).run()


def cmd_list(args):
    for name in sorted(SCENARIOS):
        sc = SCENARIOS[name]
        print(f"{name:<18} {sc.title}")
    return 0


def cmd_run(args):
    scenario = get_scenario(args.scenario)
    overrides = {}
    if args.kappa is not None:
        overrides["kappa"] = args.kappa
    if args.bma is not None:
        overrides["bonds_moving_average"] = args.bma
    result = _run_engine(scenario, args.epochs, args.seed, overrides)
    _print_summary(result)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(render_report(result))
        print(f"Report written to {args.out}")
    return 0


def cmd_sweep(args):
    scenario = get_scenario(args.scenario)
    param = _PARAM_ALIASES.get(args.param)
    if param is None:
        print(
            f"error: --param must be one of {sorted(_PARAM_ALIASES)}",
            file=sys.stderr,
        )
        return 2
    if args.values:
        values = [float(v) for v in args.values.split(",") if v.strip()]
    else:
        values = _DEFAULT_SWEEP_VALUES[param]
    rows = []
    base_result = None
    for value in values:
        result = _run_engine(
            scenario, args.epochs, args.seed, {param: value}
        )
        if base_result is None:
            base_result = result
        s = result.summary
        rows.append(
            (value, s["attacker_capture"], s["honest_share"], s["mean_gini_miners"])
        )
    print(f"Sweep: scenario={scenario.name} param={param}")
    print(f"{param:>22} {'attacker%':>10} {'honest%':>10} {'gini':>8}")
    for value, cap, hon, gini_v in rows:
        print(f"{value:>22g} {100.0 * cap:>9.1f}% {100.0 * hon:>9.1f}% {gini_v:>8.3f}")
    if args.out:
        sweep = {"param": param, "rows": rows}
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(render_report(base_result, sweep=sweep))
        print(f"Report written to {args.out}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="subnetlab",
        description="SubnetLab — stress-test Bittensor subnet incentive mechanisms.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="list scenarios")
    p_list.set_defaults(func=cmd_list)

    p_run = sub.add_parser("run", help="run one scenario")
    p_run.add_argument("scenario")
    p_run.add_argument("--epochs", type=int, default=None)
    p_run.add_argument("--seed", type=int, default=None)
    p_run.add_argument("--kappa", type=float, default=None)
    p_run.add_argument("--bma", type=float, default=None,
                       help="bonds_moving_average override")
    p_run.add_argument("--out", default=None, help="write an HTML report here")
    p_run.set_defaults(func=cmd_run)

    p_sweep = sub.add_parser("sweep", help="sweep one mechanism parameter")
    p_sweep.add_argument("scenario")
    p_sweep.add_argument("--param", required=True,
                         help="kappa or bonds_moving_average")
    p_sweep.add_argument("--values", default=None,
                         help="comma-separated values (defaults per param)")
    p_sweep.add_argument("--epochs", type=int, default=None)
    p_sweep.add_argument("--seed", type=int, default=None)
    p_sweep.add_argument("--out", default=None, help="write an HTML report here")
    p_sweep.set_defaults(func=cmd_sweep)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except KeyError as exc:
        print(f"error: {exc.args[0]}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
