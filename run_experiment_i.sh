#!/bin/bash
# Run Experiment I: Workload Scaling
#
# Convenience wrapper around:
#   python3 src/experiment.py [--max-k ...] [--step ...] [--models ...]
#
# Tip: disable the "same Whetstone WCET" policy with:
#   --no-use-same-whetstone-wcet

set -e

cd "$(dirname "$0")/src"

echo "================================================================================"
echo "EXPERIMENT I: Workload Scaling"
echo "================================================================================"
echo ""
echo "This experiment will:"
echo "  - Scale workload WCETs by k"
echo "  - Run MAST analysis for selected models"
echo "  - Generate an Excel report + graphs"
echo ""
echo "Default behavior: RTIC workload WCETs are forced to match Ada Whetstone WCETs."
echo "Disable with: --no-use-same-whetstone-wcet"
echo ""

if [[ " $* " == *" --help "* ]] || [[ " $* " == *" -h "* ]] || [[ ! -t 0 ]]; then
	:
else
	echo "Press Ctrl+C to cancel, or Enter to continue..."
	read
fi

python3 experiment.py "$@"
