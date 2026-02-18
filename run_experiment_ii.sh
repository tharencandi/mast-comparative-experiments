#!/bin/bash
# Run Experiment II: Maximum Sustainable Utilisation
#
# Convenience wrapper around:
#   python3 src/experiment.py --experiment-ii-config <config.json>
#
# Usage:
#   ./run_experiment_ii.sh                  # uses ../experiment_ii_config.json
#   ./run_experiment_ii.sh path/to/config.json

set -e

script_dir="$(cd "$(dirname "$0")" && pwd)"

config_path="${script_dir}/experiment_ii_config.json"
if [ -n "$1" ]; then
  config_path="$1"
  shift
fi

cd "${script_dir}/src"

echo "================================================================================"
echo "EXPERIMENT II: Maximum Sustainable Utilisation"
echo "================================================================================"
echo ""
echo "Configuration: ${config_path}"
echo ""
if [[ " $* " == *" --help "* ]] || [[ " $* " == *" -h "* ]] || [[ ! -t 0 ]]; then
  :
else
  echo "Press Ctrl+C to cancel, or Enter to continue..."
  read
fi

python3 experiment.py --experiment-ii-config "${config_path}" "$@"
