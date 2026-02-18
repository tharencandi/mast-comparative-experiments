#!/bin/bash
# Baseline run: original WCET values, single analysis pass, compile results.
#
# What this does:
#  1) Generate baseline models (base.txt) from wcet_values.json (no scaling)
#  2) Run MAST analysis once per model
#  3) Compile an Excel report from the *_analysis.txt outputs

set -e

project_dir="$(cd "$(dirname "$0")" && pwd)"
src_dir="$project_dir/src"
models_dir="$project_dir/models"
out_dir="$project_dir/out"

# Keep baseline outputs separate from experiments
out_dir="$project_dir/out/experiments/baseline"

cd "$src_dir"

echo "================================================================================"
echo "BASELINE: original WCET values + single analysis run"
echo "================================================================================"
echo ""
echo "This will generate base models and run MAST once per model."
echo ""
if [[ ! -t 0 ]]; then
	:
else
	echo "Press Ctrl+C to cancel, or Enter to continue..."
	read
fi

echo ""
echo "========================================"
echo "Generating baseline MAST models"
echo "========================================"
python3 generate_mast_models.py

echo ""
echo "========================================"
echo "Running MAST analysis"
echo "========================================"

mkdir -p "$out_dir/ada_independent" "$out_dir/ada_offset" "$out_dir/rtic_independent" "$out_dir/rtic_offset"

# Independent models: classic RM
mast_analysis classic_rm -slack "$models_dir/ada_independent/base.txt"  "$out_dir/ada_independent/base_analysis.txt"
mast_analysis classic_rm -slack "$models_dir/rtic_independent/base.txt" "$out_dir/rtic_independent/base_analysis.txt"

# Offset models: offset-based analysis
mast_analysis offset_based -slack "$models_dir/ada_offset/base.txt"  "$out_dir/ada_offset/base_analysis.txt"
mast_analysis offset_based -slack "$models_dir/rtic_offset/base.txt" "$out_dir/rtic_offset/base_analysis.txt"

echo ""
echo "========================================"
echo "Compiling Excel report"
echo "========================================"
python3 generate_csv.py --out-dir "$out_dir" --output baseline_results.xlsx

echo ""
echo "================================================================================"
echo "BASELINE COMPLETE"
echo "================================================================================"
echo "Excel: $out_dir/reports/baseline_results.xlsx"
echo "Raw outputs: $out_dir/<model>/base_analysis.txt"
