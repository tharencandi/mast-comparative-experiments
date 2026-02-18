# project_mast_model

Scripts to generate MAST models, run `mast_analysis`, and post-process results for the experiments in this project.

## Quick start

- Baseline (original WCET values, single analysis run, compiled report):
  - `./run_baseline.sh`

- Experiment I (WCET scaling):
  - `python3 src/experiment.py --max-k 30 --step 5`
  - Defaults to consistent Whetstone WCET across RTIC/Ada; disable with `--no-use-same-whetstone-wcet`
  - Convenience: `./run_experiment_i.sh`

- Experiment II (max sustainable utilisation):
  - `python3 src/experiment.py --experiment-ii-config experiment_ii_config.json`
  - Convenience: `./run_experiment_ii.sh`

- Experiment III (overhead efficiency vs period):
  - `./run_experiment_iii.sh`
  - or `python3 src/experiment.py --experiment-iii-config experiment_iii_config.json`
  - You can disable consistent Whetstone WCET with `--no-use-same-whetstone-wcet` (or config)

## Project layout (important bits)

- src/generate_mast_models.py: template substitution + WCET/period scaling
- src/generate_csv.py: parses MAST output + writes Excel
- src/experiment.py: entrypoint (delegates to src/mast_experiments)
- docs/: consolidated experiment documentation

## Where results go

- Excel: out/experiments/<exp>/[<variant>/]reports/*.xlsx
- Graphs: out/experiments/<exp>/[<variant>/]reports/graphs/
- Raw analysis: out/experiments/<exp>/[<variant>/]<model>/*_analysis.txt

Notes:
- `<variant>` is used for experiments where workload can be forced to match Ada Whetstone WCET.
  - workload_same_wcet (default)
  - workload_native_wcet (when `--no-use-same-whetstone-wcet`)

See docs/EXPERIMENTS.md for the experiment definitions and outputs.
