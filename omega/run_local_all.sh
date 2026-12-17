#!/bin/zsh
# Free local version of run_all.sh: Omega on this Mac (MPS), every 2nd frame, low priority.
set -e
cd "$(dirname "$0")/.."
export PYTORCH_ENABLE_MPS_FALLBACK=1
P=".venv/bin/python"
[ -f outputs/omega_raw_1521_local.npz ] || nice -n 15 $P omega/run_local.py inputs/omega_1521_2fps outputs/omega_raw_1521_local.npz \
  --every 2 --keep 90,91,94,96 --subset-dir inputs/omega_1521_local
[ -f outputs/omega_raw_1520_local.npz ] || nice -n 15 $P omega/run_local.py inputs/omega_1520_2fps outputs/omega_raw_1520_local.npz \
  --every 2 --subset-dir inputs/omega_1520_local
for clip in 1521 1520; do
  [ -d outputs/omega_${clip}_geometry ] || $P import_omega.py outputs/omega_raw_${clip}_local.npz inputs/omega_${clip}_local outputs/omega_${clip}_geometry
  [ -d outputs/omega_${clip}_room ] || nice -n 15 $P integrate_3d.py --predictions outputs/omega_${clip}_geometry/predictions.npz --output outputs/omega_${clip}_room
done
# Map VGGT door frames 12-15 (taped) to their positions in the Omega subset
MAP=$($P -c "
from pathlib import Path
names = sorted(p.name for p in Path('inputs/omega_1521_local').iterdir())
pos = {n.split('.')[0]: i for i, n in enumerate(names)}
print(','.join(f'{v}:{pos[k]}' for v, k in [(12, '0090'), (13, '0091'), (14, '0094'), (15, '0096')]))")
echo "frame map $MAP"
[ -f outputs/omega_1521_room/door_selections.json ] || $P transfer_selections.py outputs/door_1521_pad21_v2 \
  outputs/door_1521_pad21_v2/door_selections.json outputs/omega_1521_room --frame-map $MAP \
  --output outputs/omega_1521_room/door_selections.json
[ -d outputs/eval_door_vggt_vs_omega ] || $P evaluate_measurements.py \
  --case outputs/door_1521_pad21_v2 outputs/door_1521_pad21_v2/door_selections.json "VGGT-1B (pad, 21 frames)" \
  --case outputs/omega_1521_room outputs/omega_1521_room/door_selections.json "VGGT-Omega (balanced, local M4)" \
  --output outputs/eval_door_vggt_vs_omega
$P compare_runs.py outputs/door_1521_pad21_v2 outputs/omega_1521_room outputs/door_1520_crop32 outputs/omega_1520_room \
  --output outputs/compare_vggt_omega.md
echo ALL DONE
