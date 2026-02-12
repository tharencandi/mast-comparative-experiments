# Experiments

This repo contains a small pipeline:

1) generate MAST models from templates (`src/generate_mast_models.py`)
2) run MAST analysis (`mast_analysis ... -slack`)
3) parse outputs + write Excel (`src/generate_csv.py`)
4) generate graphs (optional; requires `matplotlib`)

The CLI entrypoint is `python3 src/experiment.py`.

## Analysis type mapping

- Independent models (`*_independent`) are analyzed with `mast_analysis classic_rm -slack`.
- Offset models (`*_offset`) are analyzed with `mast_analysis offset_based -slack`.

## Baseline (single-pass analysis)

**Goal:** generate baseline models with the original WCET values and run a single MAST analysis pass.

Run:
- `./run_baseline.sh`

Outputs:
- Analysis: `out/experiments/baseline/<model>/base_analysis.txt`
- Report: `out/experiments/baseline/reports/baseline_results.xlsx`

Reports include:
- `metadata` sheet (config/flags, git commit when available)

## Experiment I: Workload scaling

**Goal:** sensitivity to increasing computational load.

**How:** scale workload WCETs by a single factor $k$ (system overhead WCET stays constant).

**Important:** to assess *runtime overhead* (rather than differences in math libraries),
Experiment I defaults to using the same Whetstone WCET across RTIC and Ada.
By policy we take Ada’s measured Whetstone WCET as the canonical workload and overwrite
RTIC’s `rp_workload`/`ocp_workload`/`alr_workload` accordingly.

Toggle:
- `--use-same-whetstone-wcet` / `--no-use-same-whetstone-wcet`

Run:
- `python3 src/experiment.py --max-k 30 --step 5`
- Optional: `--models rtic_independent,ada_independent`

Outputs:
- Analysis: `out/experiments/exp_i/<variant>/<model>/k*_analysis.txt`
- Report: `out/experiments/exp_i/<variant>/reports/experiment_i_results.xlsx`
- Graphs: `out/experiments/exp_i/<variant>/reports/graphs/`

Reports include:
- `metadata` sheet
- `failure_summary` sheet (first failing sweep point + critical transaction/event)
- `comparison_summary` sheet (RTIC vs Ada thresholds)
- `compare_independent` / `compare_offset` sheets (paired tables + deltas)

## Experiment II: Maximum sustainable utilisation

**Goal:** maximum CPU utilisation before a deadline miss.

**How:** per-workload scaling factors (RP/OCP/ALR) defined in `experiment_ii_config.json`.

Run:
- `python3 src/experiment.py --experiment-ii-config experiment_ii_config.json`

Outputs:
- Analysis: `out/experiments/exp_ii/<model>/<round>_analysis.txt`
- Report: `out/experiments/exp_ii/reports/<output-from-config>.xlsx`

Reports include:
- `metadata` sheet
- `experiment_ii_summary` sheet

## Experiment III: Overhead efficiency comparison

**Goal:** compare runtime overhead efficiency (RTIC vs Ada Ravenscar).

**How:** keep workload minimal (no WCET scaling) and decrease the RP period from `initial_period` down to `final_period`.
Periods, deadlines, and `Min_Interarrival` are scaled proportionally.

**Important:** Experiment III also defaults to the same Whetstone workload policy (Ada as canonical).
You can control this via CLI or config.

Run:
- `./run_experiment_iii.sh`
- or `python3 src/experiment.py --experiment-iii-config experiment_iii_config.json`

Outputs:
- Analysis: `out/experiments/exp_iii/<variant>/<model>/p*_analysis.txt`
- Report: `out/experiments/exp_iii/<variant>/reports/<output-from-config>.xlsx`
- Graphs: `out/experiments/exp_iii/<variant>/reports/graphs/`

Reports include:
- `metadata` sheet
- `failure_summary` sheet
- `comparison_summary` sheet
- `compare_independent` / `compare_offset` sheets

Where `<variant>` is:
- `workload_same_wcet` (default)
- `workload_native_wcet` (when `--no-use-same-whetstone-wcet`)

More details: docs/EXPERIMENT_III.md
