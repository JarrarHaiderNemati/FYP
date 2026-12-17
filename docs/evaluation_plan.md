# How we evaluate the system — parameters and protocol

System: phone video → 3D reconstruction (VGGT / VGGT-Omega) → object grounding (Grounding DINO + SAM) →
calibrated measurement → visual checks (Qwen-VL) → rule engine (PASS / FAIL / NOT ASSESSABLE).

Each stage is evaluated on its own, then end-to-end, and finally against a **VLM-only baseline**
(the same video given straight to Qwen-VL with no 3D). ✅ = measured already, ⏳ = planned.

---

## 1. 3D reconstruction quality

| # | Parameter | What it tells us | How it is measured | Ground truth needed | Current value |
|---|---|---|---|---|---|
| R1 | **Multi-view depth consistency** (median % error) | Do the frames agree on the 3D shape? Low = no ghost/double surfaces | Re-project each frame's 3D points into the other frames and compare with their predicted depth (`diagnose_reconstruction.py`) | None (self-consistency) | ✅ door: VGGT 1.27% → Omega 0.79%; room: VGGT 2.65% → Omega 1.51% (36 frames) |
| R2 | **Scale consistency** (CV % of metres-per-unit) | Does one real length give the same scale everywhere in the scene? | Calibrate with each taped length in turn and compare the scales (`evaluate_measurements.py`) | 2+ taped lengths per room | ✅ door: VGGT 2.74% → Omega 1.04% |
| R3 | **Planarity** of walls/floor (RMS residual, % of scene size) | Are flat surfaces actually flat? | Fit a plane to the dominant surface (`diagnose_reconstruction.py`) | None | ✅ reported per run |
| R4 | **Coverage** | How much of each frame the model saw, and how many confident points survive | Share of the original frame inside the model input; share of pixels above the confidence cut | None | ✅ VGGT crop 56%, pad/Omega 100% |
| R5 | **Runtime and memory** | Is it practical on available hardware? | Wall-clock seconds per frame, peak memory | None | ✅ Omega on M4: 8 frames 12 s, 36 frames 109 s (~5 GB); 67 frames exceeded laptop memory |

## 2. Capability 1 — locating fixtures in 3D

| # | Parameter | What it tells us | How it is measured | Ground truth needed | Current value |
|---|---|---|---|---|---|
| L1 | **Detection precision / recall** per class (door, chair, window, exit sign…) | Does it find the objects, and only real ones? | Compare detections with hand-drawn boxes on ~20 frames per room (IoU ≥ 0.5 = match) | Box annotations | ⏳ |
| L2 | **Mask IoU** | Are object outlines accurate? | SAM mask vs hand-drawn mask on a small subset | Masks on ~10 frames | ⏳ |
| L3 | **3D instance count accuracy** | One chair in reality = one chair in 3D (no duplicates across frames)? | Count grounded instances per class vs the real count in the room | Real counts (e.g. 24 chairs, 1 door) | ⏳ |
| L4 | **Label correctness** | Is each 3D instance correctly named? | Manually check every grounded instance (`grounding/instances.json`) | Manual review | ⏳ (podium once mislabelled as door, now handled by `select: largest`) |

## 3. Capability 2 — calibrated measurement

| # | Parameter | What it tells us | How it is measured | Ground truth needed | Current value |
|---|---|---|---|---|---|
| M1 | **Absolute error** (cm) — MAE, median, max | How far off the measurements are | Estimate − tape, for every taped dimension | Tape / laser readings | ✅ door, single-pixel, leave-one-out: VGGT MAE 7.5 cm → **Omega 2.7 cm** (max 13.7 → 5.7 cm) |
| M2 | **Relative error** (%) and **% within 5%** | Error independent of object size | \|estimate − tape\| / tape | Same | ✅ median: VGGT 3.7% → **Omega 1.4%**; within 5%: VGGT 67% → **Omega 100%** |
| M3 | **Bias** (cm) | Systematic over/under-estimate? | Mean signed error | Same | ✅ VGGT −0.4 cm, Omega −0.2 cm |
| M4 | **Leave-one-out protocol** | Removes luck in choosing the reference length | Each taped length takes a turn as the reference | 3+ taped lengths per room | ✅ implemented |
| M5 | **Repeatability** | Same object, different frames/captures → same answer? | Std. dev. of the same dimension over frames and over 2 recordings | Same | ⏳ |
| M6 | **Automatic vs manual** | Can the system size doors without clicks? | Automatic closed-door size vs tape | Tape of the outer frame | ⏳ (auto gives 1.94 × 2.13 m outer frame; outer frame not yet taped) |

## 4. Capability 3 — visible condition (VLM evidence)

| # | Parameter | What it tells us | How it is measured | Ground truth needed | Current value |
|---|---|---|---|---|---|
| V1 | **Answer accuracy** per question | Is "door blocked? / exit sign? / damaged?" answered correctly? | Compare the final answer with a human label | Human yes/no per question per room | ✅ 2/2 decided answers correct on the door; 1 unclear |
| V2 | **Abstention rate** ("unclear") | How often the system refuses to decide | Share of questions below 75% frame agreement | — | ✅ 1/3 |
| V3 | **Hallucination rate** | Does the VLM invent details? | Check each explanation against the frames | Manual check | ✅ 1 hallucinated detail ("broken handle") in 15 answers |
| V4 | **Detection of real violations** (recall) | Will it catch a blocked door / missing sign? | Stage violations (chair in front of door, sign covered) and count how many are caught | Staged scenes | ⏳ needed: all current cases are compliant |

## 5. Rule engine / end-to-end

| # | Parameter | What it tells us | How it is measured | Ground truth needed | Current value |
|---|---|---|---|---|---|
| E1 | **Verdict accuracy** (confusion matrix PASS / FAIL / NOT ASSESSABLE) | Does the final report match a human inspector? | System verdicts vs human verdicts for every rule in every room | Human inspector verdicts | ⏳ |
| E2 | **False-PASS rate** (most important) | Does it ever say PASS when the item actually fails? Must be 0 | Count of PASS verdicts where the human says FAIL | Staged violations | ⏳ |
| E3 | **Assessable rate** | Share of rules the system can decide | (PASS + FAIL) / all rules | — | ✅ 2/6 without VLM → 4/6 with VLM |
| E4 | **Evidence traceability** | Can a reviewer check every verdict? | Share of findings with source frames attached | — | ✅ 100% by design |
| E5 | **End-to-end time per room** | Practical speed | Video in → report out, minutes | — | ⏳ (door clip: ~3 min labelling + reconstruction) |

## 6. Comparison with the VLM-only baseline (proposal requirement)

| # | Parameter | Pipeline | VLM only (Qwen2.5-VL-7B) |
|---|---|---|---|
| B1 | Door height error vs tape (given the width) | ✅ 3.4 cm (1.6%) | ✅ 10.0 cm (4.8%), a "standard door" guess, not a measurement |
| B2 | Verdict accuracy on the same rules | ⏳ | ⏳ |
| B3 | Can it say *where* an object is / give evidence frames? | ✅ yes | no |

## 7. Ablations (what affects quality)

| # | Factor varied | Metric | Current value |
|---|---|---|---|
| A1 | VGGT-1B vs VGGT-Omega | R1, M1 | ✅ door R1: 1.27% → 0.79%; M1 MAE 7.5 → 2.7 cm (same clicked pixels) |
| A2 | Preprocessing: crop vs pad vs landscape | R1 | ✅ pad on portrait 3× worse than crop; landscape 5.76% |
| A3 | Number of frames (8 / 36 / 67 / 132) | R1, M1, runtime | ✅ 8: 0.33%, 36: 0.79% (different views, not yet like-for-like) ⏳ larger |
| A4 | Capture: 0.5× vs 1× lens, slow vs fast walk | R1, M1 | ⏳ needs new recording |

---

## Test set needed to complete the table

* **3 rooms** (at least), each filmed with the capture protocol: 1× lens, slow sideways walk, original file (not WhatsApp).
* **4–5 taped dimensions per room**: door width and height, window width, whiteboard width, room width.
* **Real object counts** per room (chairs, doors, windows).
* **Staged violations** in one recording per room: chair blocking the door, exit sign covered. Without these, false-PASS and violation recall cannot be measured.
* **Human verdict sheet**: for each rule in each room, what a human inspector would say.
* **~20 frames per room** with object boxes for detection precision/recall (can be drawn in a free tool such as CVAT or Label Studio).

Headline numbers for the report: **M1/M2** (measurement error), **E2** (false-PASS rate = 0), **E1** (verdict accuracy), **B1/B2** (vs VLM-only), **R1** (VGGT vs Omega).
