#!/bin/zsh
set -euo pipefail
cd "${0:A:h}"
image_folder="${1:-inputs/dining_test_5photos}"
output_folder="outputs/omega_$(date +%Y%m%d_%H%M%S)"
.venv-omega/bin/python -u run_omega.py "$image_folder" --output "$output_folder"
