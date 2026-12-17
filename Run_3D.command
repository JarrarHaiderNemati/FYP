#!/bin/zsh
set -euo pipefail
cd "${0:A:h}"
if [[ $# -eq 0 ]]; then
  printf 'Drag a room video or folder of photos here, then press Return: '
  IFS= read -r image_folder
  image_folder="${(Q)image_folder}"
else
  image_folder="$1"
fi
export PYTORCH_ENABLE_MPS_FALLBACK=1
.venv/bin/python integrate_3d.py "$image_folder" --output "outputs/scene_$(date +%Y%m%d_%H%M%S)"
