#!/bin/bash
# Run Experiment III: Overhead Efficiency Comparison
# 
# This script runs the experiment that tests how efficiently each framework
# (RTIC vs Ada) handles increasing task frequency by progressively
# decreasing the period of the regular producer task.

set -e

cd "$(dirname "$0")/src"

echo "================================================================================"
echo "EXPERIMENT III: Overhead Efficiency Comparison"
echo "================================================================================"
echo ""
echo "This experiment will:"
echo "  - Keep computational workload at minimum (k=1)"
echo "  - Progressively decrease the period of the regular producer task"
echo "  - Maintain proportional deadlines"
echo "  - Test how efficiently each framework handles increasing frequency"
echo ""
echo "Configuration: ../experiment_iii_config.json"
echo ""
echo "Press Ctrl+C to cancel, or Enter to continue..."
read

python3 experiment.py --experiment-iii-config ../experiment_iii_config.json

echo ""
echo "================================================================================"
echo "EXPERIMENT III COMPLETE!"
echo "================================================================================"
echo ""
echo "Results are in:"
echo "  - ../out/reports/experiment_iii_results.xlsx"
echo "  - ../out/reports/graphs/"
echo ""
