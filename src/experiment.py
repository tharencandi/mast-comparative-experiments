#!/usr/bin/env python3
"""MAST experiment entrypoint.

This file is intentionally kept small.

Historically, all experiment logic lived in this script and it became difficult
to extend safely. The implementation has been moved into the
`mast_experiments/` package, while keeping this file as a compatibility wrapper
so existing shell scripts (e.g. `run_experiment_iii.sh`) still work.
"""

from mast_experiments.cli import main

# Backwards-compatible re-exports (for any ad-hoc imports).
from mast_experiments.logging_utils import setup_logging  # noqa: F401
from mast_experiments.experiment_i import run_experiment  # noqa: F401
from mast_experiments.experiment_ii import run_experiment_ii  # noqa: F401
from mast_experiments.experiment_iii import run_experiment_iii  # noqa: F401
from mast_experiments.graphs import generate_graphs  # noqa: F401
from mast_experiments.graphs import generate_graphs_experiment_iii  # noqa: F401


if __name__ == "__main__":
    raise SystemExit(main())





