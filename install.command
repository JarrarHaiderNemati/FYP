#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export PIP_CACHE_DIR="$PWD/.cache/pip"
export HF_HOME="$PWD/.cache/huggingface"
export TORCH_HOME="$PWD/.cache/torch"
PYTHON="${PYTHON:-/opt/homebrew/bin/python3.11}"
"$PYTHON" -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install 'torch>=2.6' torchvision 'numpy<3' pillow opencv-python 'timm==0.9.12' 'transformers>=4.44,<5' matplotlib
mkdir -p vendor weights
if [ ! -d vendor/MobileSAM ]; then
  git clone --depth 1 https://github.com/ChaoningZhang/MobileSAM.git vendor/MobileSAM
fi
.venv/bin/python -m pip install --no-deps -e vendor/MobileSAM
if [ ! -s weights/mobile_sam.pt ]; then
  curl --fail --location --retry 3 https://raw.githubusercontent.com/ChaoningZhang/MobileSAM/master/weights/mobile_sam.pt -o weights/mobile_sam.pt.part
  mv weights/mobile_sam.pt.part weights/mobile_sam.pt
fi
.venv/bin/python verify_setup.py
printf '\nInstallation and model checks completed.\n'
