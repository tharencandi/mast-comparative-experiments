# Architecture

## Why the refactor
The original implementation grew into a single monolithic script with duplicated logic per experiment.
To make new experiments easy to add, experiment orchestration is now split into a small package.

## Entry point
- `src/experiment.py` is a thin wrapper that delegates to `src/mast_experiments/cli.py`.

## Package layout
- `src/mast_experiments/experiment_i.py`: WCET scaling sweep
- `src/mast_experiments/experiment_ii.py`: config-driven per-workload sweep
- `src/mast_experiments/experiment_iii.py`: period sweep
- `src/mast_experiments/mast_analysis.py`: runs `mast_analysis offset_based -slack`
- `src/mast_experiments/graphs.py`: graph generation (lazy-imports optional deps)

## Adding a new experiment
1. Add `src/mast_experiments/experiment_iv.py` with a `run_experiment_iv()` function.
2. Add a CLI flag in `src/mast_experiments/cli.py`.
3. Prefer config-driven sweeps (JSON) instead of hard-coded parameter lists.
