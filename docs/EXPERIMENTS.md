# Experiments

This repo contains a small pipeline:

1) generate MAST models from templates (`src/generate_mast_models.py`)
2) run MAST analysis (`mast_analysis ... -slack`)
3) parse outputs + write Excel (`src/generate_csv.py`)
4) generate graphs (optional; requires `matplotlib`)

The CLI entrypoint is `python3 src/experiment.py`.

## Experiment I: Workload scaling

**Goal:** sensitivity to increasing computational load.

**How:** scale workload WCETs by a single factor $k$ (system overhead WCET stays constant).

Run:
- `python3 src/experiment.py --max-k 30 --step 5`
- Optional: `--models rtic_independent,ada_independent`

Outputs:
- Analysis: `out/<model>/k*_analysis.txt`
- Report: `out/reports/experiment_results.xlsx`
- Graphs: `out/reports/graphs/`

## Experiment II: Maximum sustainable utilisation

**Goal:** maximum CPU utilisation before a deadline miss.

**How:** per-workload scaling factors (RP/OCP/ALR) defined in `experiment_ii_config.json`.

Run:
- `python3 src/experiment.py --experiment-ii-config experiment_ii_config.json`

Outputs:
- Analysis: `out/<model>/<round>_analysis.txt`
- Report: `out/reports/<output-from-config>.xlsx`

## Experiment III: Overhead efficiency comparison

**Goal:** compare runtime overhead efficiency (RTIC vs Ada Ravenscar).

**How:** keep workload minimal (no WCET scaling) and decrease the RP period from `initial_period` down to `final_period`.
Periods, deadlines, and `Min_Interarrival` are scaled proportionally.

Run:
- `./run_experiment_iii.sh`
- or `python3 src/experiment.py --experiment-iii-config experiment_iii_config.json`

Outputs:
- Analysis: `out/<model>/p*_analysis.txt`
- Report: `out/reports/<output-from-config>.xlsx`
- Graphs: `out/reports/graphs/`

More details: docs/EXPERIMENT_III.md
