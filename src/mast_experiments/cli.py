from __future__ import annotations

import argparse

from .experiment_i import run_experiment
from .experiment_ii import run_experiment_ii
from .experiment_iii import run_experiment_iii


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description='Run MAST experiments',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Run Experiment I (k=1, 6, 11, 16, 21 with default step=5)
  python experiment.py

  # Run Experiment I with smaller steps
  python experiment.py --max-k 25 --step 1

  # Analyze only independent models
  python experiment.py --models rtic_independent,ada_independent

  # Run Experiment II from config
  python experiment.py --experiment-ii-config ../experiment_ii_config.json

  # Run Experiment III from config
  python experiment.py --experiment-iii-config ../experiment_iii_config.json
""",
    )

    parser.add_argument('--max-k', type=int, default=30, help='Maximum k-factor value (default: 30)')
    parser.add_argument('--step', type=int, default=5, help='Step size for k-factor (default: 5)')
    parser.add_argument('--models', type=str, default=None, help='Comma-separated list of models (default: all 4 models)')

    parser.add_argument('--experiment-ii-config', type=str, default=None, help='Run Experiment II using the specified config JSON')
    parser.add_argument('--experiment-iii-config', type=str, default=None, help='Run Experiment III using the specified config JSON')

    # Overhead-focused policy switch: keep computational workload identical.
    # Default is None so Experiment III can fall back to config, while Experiment I defaults to True.
    parser.add_argument(
        '--use-same-whetstone-wcet',
        action=argparse.BooleanOptionalAction,
        default=None,
        help='Force RTIC workload WCETs to match Ada whetstone WCETs (removes workload as a factor).',
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.experiment_ii_config:
        return run_experiment_ii(args.experiment_ii_config)

    if args.experiment_iii_config:
        return run_experiment_iii(args.experiment_iii_config, use_same_whetstone_wcet=args.use_same_whetstone_wcet)

    models = None
    if args.models:
        models = [m.strip() for m in args.models.split(',') if m.strip()]

    use_same = True if args.use_same_whetstone_wcet is None else bool(args.use_same_whetstone_wcet)
    return run_experiment(max_k=args.max_k, step=args.step, models=models, use_same_whetstone_wcet=use_same)
