# project_mast_model

Scripts to generate MAST models, run `mast_analysis`, and post-process results for the experiments in this project.

## Quick start

- Experiment I (WCET scaling):
  - `python3 src/experiment.py --max-k 30 --step 5`

- Experiment II (max sustainable utilisation):
  - `python3 src/experiment.py --experiment-ii-config experiment_ii_config.json`

- Experiment III (overhead efficiency vs period):
  - `./run_experiment_iii.sh`
  - or `python3 src/experiment.py --experiment-iii-config experiment_iii_config.json`

## Project layout (important bits)

- src/generate_mast_models.py: template substitution + WCET/period scaling
- src/generate_csv.py: parses MAST output + writes Excel
- src/experiment.py: entrypoint (delegates to src/mast_experiments)
- docs/: consolidated experiment documentation

See docs/EXPERIMENTS.md for the experiment definitions and outputs.
