# Experiment III: Overhead Efficiency Comparison

## Objective
Quantify and compare the relative efficiency of the runtime overheads in each framework (RTIC vs Ada Ravenscar).

## Method
- Workload fixed at minimum ($k=1$)
- Decrease the regular-producer period
- Maintain proportional timing constraints by scaling:
  - `Period`
  - `Deadline`
  - `Min_Interarrival`

## Configuration
Edit `experiment_iii_config.json`:

- `initial_period` (seconds)
- `final_period` (seconds)
- `step` (seconds)
- `models` (any of `rtic_independent`, `rtic_offset`, `ada_independent`, `ada_offset`)
- `output` (Excel filename)

Optional:
- `use_same_whetstone_wcet` (default: true)
  - If true, RTIC workload WCETs are overwritten with Ada’s measured Whetstone WCETs.
  - This removes “math library WCET differences” as a confounding factor.

## Run
- `./run_experiment_iii.sh`
- or `python3 src/experiment.py --experiment-iii-config experiment_iii_config.json`

Override the config from CLI:
- `python3 src/experiment.py --experiment-iii-config experiment_iii_config.json --no-use-same-whetstone-wcet`

## Interpretation
As period decreases, activation frequency increases and overhead dominates sooner.
The smallest period where slack is still non-negative is a practical “efficiency” indicator (smaller is better).

## Implementation notes
- Period scaling happens in `src/generate_mast_models.py` via `modify_periods_and_deadlines()`.
- The experiment runner lives in `src/mast_experiments/experiment_iii.py`.
