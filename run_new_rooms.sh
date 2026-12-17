#!/bin/zsh
# Process the 2026-12-15 house videos: 36 sharp frames -> VGGT-Omega (local) -> DINO+SAM labels.
# One video at a time, low priority. Skips anything already done.
cd "$(dirname "$0")"
export PYTORCH_ENABLE_MPS_FALLBACK=1
P=.venv/bin/python
HOME_PROMPT='bed. sofa. chair. table. door. window. curtain. cabinet. lamp. television. ceiling fan. air conditioner. picture frame. rug. stairs. railing. switch board. wall. floor. ceiling.'
for spec in "bedroom_v2:upper_room - 2.mov" "drawing_v1:drawing_new - 1.mov" "lounge_v2:upper_lounge - 2.mov" "bedroom_v1:upper_room - 1.mov" "lounge_v1:upper_lounge - 1.mov"; do
  name=${spec%%:*}; video=${spec#*:}
  echo "=== $name ($video) $(date +%H:%M:%S)"
  dur=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$video")
  fps=$($P -c "print(round(36/float('$dur'),3))")
  [ -f inputs/new_2026-12-15/${name}_all/frames.json ] || nice -n 15 $P extract_frames_fps.py "$video" inputs/new_2026-12-15/${name}_all --fps $fps
  [ -f outputs/omega_raw_${name}.npz ] || nice -n 15 $P omega/run_local.py inputs/new_2026-12-15/${name}_all outputs/omega_raw_${name}.npz \
      --limit 36 --subset-dir inputs/new_2026-12-15/${name}_36f || { echo "OMEGA FAILED $name"; continue; }
  [ -d outputs/house_${name}_geometry ] || $P import_omega.py outputs/omega_raw_${name}.npz inputs/new_2026-12-15/${name}_36f outputs/house_${name}_geometry
  [ -f outputs/house_${name}/scene.json ] || nice -n 15 $P integrate_3d.py --predictions outputs/house_${name}_geometry/predictions.npz \
      --prompt "$HOME_PROMPT" --output outputs/house_${name} || echo "LABEL FAILED $name"
  echo "=== done $name $(date +%H:%M:%S)"
done
echo ALL DONE
