# Results (draft — ⏳ rows need the next filming day)

All numbers below come from files in `outputs/`; each table names its source so it can be re-checked.

## 1. Test captures

| Capture | Content | Frames used | Ground truth |
|---|---|---|---|
| IMG_1520.MOV (57 s, portrait 1080×1920) | Classroom walkthrough | 32 (VGGT); 36 for Omega (every 3rd of 2 fps) | none |
| IMG_1521.MOV (65 s, portrait) | Classroom double door | 21 at 1 fps, 33–53 s (VGGT); 36 for Omega (every 4th of 2 fps + the 4 taped frames) | Tape: door leaves 1.75 m wide, 2.10 m high (glass transom excluded) |
| upper_room – 1/2.mov (37 s, 48 s; 720×1280) + 18 photos | House bedroom | 36 sharpest frames per video | Defect labels on photos (to confirm) |
| upper_lounge – 1/2.mov (56 s, 58 s) + 13 photos | House lounge and stair landing | 36 per video | Damp stains labelled on photos 4–5 |
| drawing_new – 1.mov (41 s) + 15 photos | House drawing room | 36 | Defect labels on photos (to confirm) |

## 2. Reconstruction quality

Metric: **multi-view depth consistency**. Each frame's 3D points are re-projected into the other frames and compared
with those frames' own depth; we report the median relative error. Lower means the views agree, i.e. fewer
doubled or ghosted surfaces. Source: `diagnose_reconstruction.py`, `compare_runs.py`.

| Run | Model / preprocessing | Share of each frame seen | Median depth error |
|---|---|---|---|
| Reference kitchen example (official demo images) | VGGT-1B | 100% | 0.28% |
| door_1521_pad21 | VGGT-1B, pad | 100% | 1.27% |
| door_1520_crop32 | VGGT-1B, crop | 56% | 2.65% |
| IMG_1520 rotated to landscape | VGGT-1B | — | 5.76% |
| omega_1521_36f_room | VGGT-Omega, balanced 688×384, 36 frames, one window | 100% | 0.79% |
| omega_1520_36f_room | VGGT-Omega, balanced 688×384, 36 frames, one window | 100% | 1.51% |
| house_bedroom_v1 | VGGT-Omega, 36 frames | 100% | 1.23% |
| house_bedroom_v2 | VGGT-Omega, 36 frames (blurrier video of the same room) | 100% | 4.25% |
| house_drawing_v1 | VGGT-Omega, 36 frames | 100% | **0.54%** |
| house_lounge_v1 | VGGT-Omega, 36 frames | 100% | 2.08% |
| house_lounge_v2 | VGGT-Omega, 36 frames (faster turns) | 100% | 3.08% |

Findings so far:
* House rooms (2026-12-15, `outputs/compare_all_rooms.md`): the drawing room is the best reconstruction in the project
  (0.54%). The same bedroom filmed twice gives 1.23% and 4.25%: the second video is blurrier, so capture quality
  matters more than the model. Each run takes about 2 minutes for 36 frames on the MacBook Air M4.
* The main cause of poor results was the **capture and preprocessing, not the model**: portrait video in VGGT's
  pad mode tripled the error compared with crop mode, and rotating to landscape was worse. Contributing
  factors were little sideways camera movement (parallax), WhatsApp re-compression and the 0.5× ultra-wide lens.
  The capture protocol was updated accordingly (walk sideways, 1× lens, original files).
* Earlier Omega runs looked ghosted because the video was split into overlapping windows that were stitched
  together (Umeyama + ICP + pose graph). The final setup runs all frames in **one window**, so no stitching is needed.

## 3. Capability 1 — locating fixtures in 3D

Grounding DINO + MobileSAM detect objects in the full-resolution frames, and the masks are lifted onto the 3D points.
A fix that keeps only the single best-matching phrase per box removed merged labels (e.g. "door chair").
The room map (`outputs/room_1520_clean_labels_v2`) labels doors, chairs, desks, whiteboard, walls, floor and ceiling.
Omega room map (`outputs/omega_1520_36f_room`, 36 frames): 126 grounded instances, including ceiling, walls, floor, chairs, door, podium, air conditioner and ceiling fan. Some labels are wrong (e.g. a "sofa" in a classroom with no sofa), so label correctness (L4) still needs a manual check.

Bedroom object counts (`outputs/house_bedroom_v1/grounding/instances.json`) against what is in the room:
bed 1/1, sofa 1/1, television 2 (1 real), doors 8 (2 real), lamps 6 (3 real), ceiling fans 8 (0 real), 87 instances in total.
Large furniture is found reliably; views of one object are often not merged, and some labels are wrong.

## 4. Capability 2 — calibrated measurement against tape

One known length sets the metric scale, and the other lengths are then predicted. Source: `outputs/eval_door_1521/`.

| Protocol | Result |
|---|---|
| 5×5-patch picks, frames 12 + 14: width calibrates height | 2.066 m vs 2.10 m tape (−3.4 cm, 1.6%) |
| 5×5-patch picks: height calibrates width | 1.779 m vs 1.75 m tape (+2.9 cm, 1.7%) |
| Single-pixel picks, leave-one-out (12 estimates) | MAE 7.5 cm, median 3.7%, scale CV 2.7% |

VGGT vs Omega on the **same clicked pixels**: the Omega input includes the exact taped frames, and
`transfer_selections.py` maps the clicks. Source: `outputs/eval_door_vggt_vs_omega/summary.md`.

| Model | LOO MAE (cm) | Median % | Scale CV % |
|---|---|---|---|
| VGGT-1B CPU (pad, 21 frames) | 7.53 | 3.65 | 2.74 |
| VGGT-Omega (balanced, 36 frames, run on a MacBook Air M4) | **2.74** | **1.37** | **1.04** |

Omega cuts the average door error from 7.5 cm to 2.7 cm on the same clicked pixels, and every one of the 12 estimates is within 5% (VGGT: 67%). Source: `outputs/eval_door_vggt_vs_omega_36f/summary.md`. One door, four taped dimensions, so this needs repeating on more rooms.

**Automatic door sizing** (`closed_doors.py`, no clicks) measures the closed double door as 1.94 × 2.13 m. This traces
the outer black frame, not the leaves, so it is larger than the leaf tape reading and has not yet been tape-validated.

## 5. Capability 3 — visible condition with VLM evidence; rule engine

The rule engine returns PASS / FAIL / NOT ASSESSABLE with the source frames as evidence. It applies a ±4% uncertainty band,
and missing evidence never counts as a PASS. The VLM is Qwen2.5-VL-7B, run locally through Ollama's OpenAI-compatible API (the same code path as the team's
Qwen server). Each question is asked on 5 frames, and an answer is accepted only when ≥75% of the frames agree.
Source: `outputs/door_1521_pad21_v2/vlm_observations_qwen25vl7b.json`.

| Question | Per-frame answers | Final | Checked by eye |
|---|---|---|---|
| Is anything blocking the door? | no ×5 | **no** (100%) | correct |
| Is an EXIT sign visible? | yes ×4, no ×1 | **yes** (80%) | correct (green EXIT sign above the door; the close-up frame does not show it) |
| Is the door visibly damaged? | no ×2, yes ×3 | **unclear** (60%) | partly: scuffed paint on the edge is real, but the "broken handle" in the explanations is a hallucination |

Rule engine on the door run (demo pack):

| Rule | Without VLM | With VLM (`assessment_qwen25vl7b/report.json`) |
|---|---|---|
| Door width ≥ 0.90 m (automatic, 1.94 m) | PASS | PASS |
| Door height ≥ 2.00 m (automatic, 2.13 m) | PASS | PASS |
| Door not obstructed | NOT ASSESSABLE | PASS |
| Exit sign visible | NOT ASSESSABLE | PASS |
| Door free of damage | NOT ASSESSABLE | NOT ASSESSABLE (views disagreed) |
| Exit door overall | NOT ASSESSABLE | NOT ASSESSABLE |

The agreement rule turned an unreliable answer, a hallucinated broken handle, into NOT ASSESSABLE instead of a false FAIL.
This is the intended behaviour: uncertain evidence goes to a human rather than becoming a verdict.

**Baseline: the VLM alone, measuring from video.** The same frames plus the 1.75 m width are given to the VLM, which is asked for
the door height (`baseline_qwen25vl7b.json`):

| Method | Door height | Error vs 2.10 m tape |
|---|---|---|
| VLM only (Qwen2.5-VL-7B, 4 frames) | 2.00 m on every frame | 10.0 cm (4.8%) |
| Our pipeline (3D + one reference) | 2.066 m | 3.4 cm (1.6%) |

The VLM's explanations show it does not measure; it recalls that "a standard door is around 2 m". Against a 2.00 m rule,
that guess sits exactly on the limit and cannot support a decision, while the 3D measurement can. A stronger test of this
point would use a non-standard object (e.g. whiteboard or window width), where "typical size" knowledge does not help.

The demo limits are illustrative values, not a building code.

## 6. Limitations

* One room has tape ground truth. More rooms with 4–5 taped dimensions each are needed for general claims.
* The automatic door size follows the outer frame and has not been validated against tape.
* VLM results use a local 7B model on one door; the team's larger Qwen3-VL may do better. The VLM also hallucinated a detail (a broken handle), so its answers are kept as evidence for a human to review, never as a measurement.
