#!/bin/zsh
# Deploy, run Omega on both class videos, import, label and compare. Needs `modal setup` and an HF token first.
set -e
cd "$(dirname "$0")/.."
M=omega/.venv/bin
$M/modal deploy omega/modal_vggt_omega.py
for clip in 1521 1520; do
  [ -f outputs/omega_raw_$clip.npz ] || $M/python omega/run_remote.py inputs/omega_${clip}_2fps outputs/omega_raw_$clip.npz
done
for clip in 1521 1520; do
  [ -d outputs/omega_${clip}_geometry ] || .venv/bin/python import_omega.py outputs/omega_raw_$clip.npz inputs/omega_${clip}_2fps outputs/omega_${clip}_geometry
  [ -d outputs/omega_${clip}_room ] || .venv/bin/python integrate_3d.py --predictions outputs/omega_${clip}_geometry/predictions.npz --output outputs/omega_${clip}_room
done
.venv/bin/python compare_runs.py outputs/door_1521_pad21_v2 outputs/omega_1521_room outputs/door_1520_crop32 outputs/omega_1520_room --output outputs/compare_vggt_omega.md
# Door accuracy against tape, same clicked pixels on both models
[ -f outputs/omega_1521_room/door_selections.json ] || .venv/bin/python transfer_selections.py outputs/door_1521_pad21_v2 \
  outputs/door_1521_pad21_v2/door_selections.json outputs/omega_1521_room --frame-map 12:90,13:91,14:94,15:96 \
  --output outputs/omega_1521_room/door_selections.json
[ -d outputs/eval_door_vggt_vs_omega ] || .venv/bin/python evaluate_measurements.py \
  --case outputs/door_1521_pad21_v2 outputs/door_1521_pad21_v2/door_selections.json "VGGT-1B CPU (pad, 21 frames)" \
  --case outputs/omega_1521_room outputs/omega_1521_room/door_selections.json "VGGT-Omega GPU (balanced, 132 frames)" \
  --output outputs/eval_door_vggt_vs_omega
echo "Done: outputs/compare_vggt_omega.md and outputs/eval_door_vggt_vs_omega/summary.md"
