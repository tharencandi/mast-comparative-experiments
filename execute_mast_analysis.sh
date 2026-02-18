#!/bin/bash

# DEPRECATED: use ./run_baseline.sh instead.
#
# Kept for backwards compatibility.
# This wrapper delegates to run_baseline.sh, which:
#  - generates baseline models
#  - runs one analysis pass per model
#  - compiles an Excel report

set -e  # Exit on error

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${script_dir}/run_baseline.sh" "$@"