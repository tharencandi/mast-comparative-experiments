#!/bin/bash

# Script to generate MAST models and run analysis
# Usage: ./execute_mast_analysis.sh

set -e  # Exit on error

# Get the project root directory (where this script is located)
project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Define paths
src_dir="${project_dir}/src"
models_dir="${project_dir}/models"
out_dir="${project_dir}/out"

# Model file names (using new directory structure)
ada_independent_file="ada_independent/base.txt"
ada_offset_file="ada_offset/base.txt"
rtic_independent_file="rtic_independent/base.txt"
rtic_offset_file="rtic_offset/base.txt"

# Create output directory if it doesn't exist
mkdir -p "${out_dir}"

echo "========================================"
echo "Generating MAST Models"
echo "========================================"

# Run the model generator
cd "${src_dir}"
python3 generate_mast_models.py

echo ""
echo "========================================"
echo "Running MAST Analysis"
echo "========================================"

# Run analysis for Ada independent model
echo ""
echo "Analyzing Ada Independent Model..."
mkdir -p "${out_dir}/ada_independent"
if [ -f "${models_dir}/${ada_independent_file}" ]; then
    mast_analysis classic_rm -slack "${models_dir}/${ada_independent_file}" "${out_dir}/ada_independent/base_analysis.txt"
    echo "✓ Ada independent analysis complete"
else
    echo "✗ Ada independent model not found: ${models_dir}/${ada_independent_file}"
fi

# Run analysis for Ada offset model
echo ""
echo "Analyzing Ada Offset Model..."
mkdir -p "${out_dir}/ada_offset"
if [ -f "${models_dir}/${ada_offset_file}" ]; then
    mast_analysis offset_based -slack "${models_dir}/${ada_offset_file}" "${out_dir}/ada_offset/base_analysis.txt"
    echo "✓ Ada offset analysis complete"
else
    echo "✗ Ada offset model not found: ${models_dir}/${ada_offset_file}"
fi

# Run analysis for RTIC independent model
echo ""
echo "Analyzing RTIC Independent Model..."
mkdir -p "${out_dir}/rtic_independent"
if [ -f "${models_dir}/${rtic_independent_file}" ]; then
    mast_analysis classic_rm -slack "${models_dir}/${rtic_independent_file}" "${out_dir}/rtic_independent/base_analysis.txt"
    echo "✓ RTIC independent analysis complete"
else
    echo "✗ RTIC independent model not found: ${models_dir}/${rtic_independent_file}"
fi

# Run analysis for RTIC offset model
echo ""
echo "Analyzing RTIC Offset Model..."
mkdir -p "${out_dir}/rtic_offset"
if [ -f "${models_dir}/${rtic_offset_file}" ]; then
    mast_analysis classic_rm -slack "${models_dir}/${rtic_offset_file}" "${out_dir}/rtic_offset/base_analysis.txt"
    echo "✓ RTIC offset analysis complete"
else
    echo "✗ RTIC offset model not found: ${models_dir}/${rtic_offset_file}"
fi

echo ""
echo "========================================"
echo "Analysis Complete"
echo "========================================"
echo "Results are in: ${out_dir}"
echo ""
echo "Ada Independent:  ${out_dir}/ada_independent/base_analysis.txt"
echo "Ada Offset:       ${out_dir}/ada_offset/base_analysis.txt"
echo "RTIC Independent: ${out_dir}/rtic_independent/base_analysis.txt"
echo "RTIC Offset:      ${out_dir}/rtic_offset/base_analysis.txt"