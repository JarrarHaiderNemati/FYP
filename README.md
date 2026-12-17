# VGGT + Grounding DINO + MobileSAM

## Review app (start here)

```sh
.venv/bin/streamlit run app.py
```

Opens in the browser (http://localhost:8501). The MVP flow:

1. **Process a new video**: upload a phone walkthrough and choose residential or commercial. The app runs
   `pipeline_video.py`: 36 sharpest frames → VGGT-Omega on this Mac (about 2 min) → Grounding DINO + SAM labels
   on the 3D points (about 3 min). The new run is selected automatically.
2. **Measurements → Set the scale with one known size**: pick the automatically traced door, type its real
   height or width in cm, and every measurement becomes metric (automatic door size, room height lower bound).
   The measurement page is still there for clicking any other distance.
3. **Assessment**: the standards rule pack (ADA / HUD NSPIRE / CDA) gives PASS / FAIL / NOT ASSESSABLE with the
   clause, severity and condition rating for each check; rules for the other space type are "not applicable".
   Visual checks use Qwen-VL when `VLM_BASE_URL` and `VLM_MODEL` are set before starting the app; otherwise they
   stay NOT ASSESSABLE. Download the report as HTML or JSON.

Command-line equivalent of step 1:

```sh
.venv/bin/python pipeline_video.py room.mov --output outputs/my_room --space residential
```

Creates a 3D room point cloud with object category labels. It uses the existing
SAM/DINO environment here and the existing VGGT environment in `~/Downloads/vggt`.
No new model weights or Python packages are needed for the integration.

The two branches receive the same original images: VGGT reconstructs the scene,
while Grounding DINO + MobileSAM detect and segment objects at the original
resolution. The pipeline then transforms the masks into VGGT's pixel coordinates
and associates those pixels with 3D points.

## Run on room photos

Put 2–12 overlapping JPG/PNG photos of the **same stationary room** in a folder.
Start small on the Mac; VGGT memory usage grows with the number of views.

```sh
.venv/bin/python integrate_3d.py /path/to/room_photos --output outputs/my_room
```

You can also supply a phone video (`.mp4`, `.mov`, `.m4v`, `.avi`, `.mkv`, or `.webm`):

```sh
.venv/bin/python integrate_3d.py /path/to/walkthrough.mp4 --output outputs/video_room
```

The command samples the video timeline, chooses up to twelve sharp, visually distinct
frames in chronological order, and saves the selected PNGs plus frame numbers and
timestamps in `selected_video_frames/` and `input_manifest.json`. Use
`--video-frames 4` to select fewer frames, or raise `--max-images` first if selecting
more than twelve. The selector is a lightweight heuristic; review the saved frames for
overlap and coverage before relying on a reconstruction. Videos need a valid frame
rate and frame count reported by OpenCV. The original video is not copied into the
output folder.

For a single-image smoke test using the supplied photo:

```sh
.venv/bin/python integrate_3d.py room.jpeg --output outputs/original_room
open outputs/original_room/viewer.html
```

Alternatively run `Run_3D.command` and enter the folder path when prompted.
For terminal paths containing spaces, quote the folder path.

Open the resulting `viewer.html` in your browser, drag to rotate, scroll to zoom,
and choose an object category to show just its points. The viewer works offline.

## Clean a saved reconstruction

```sh
.venv/bin/python refine_geometry.py outputs/proper_class_24frames_fullframe --output outputs/proper_class_24frames_cleaned
```

Open the new folder's `viewer.html`. This separate experiment reuses saved geometry
and category labels, without running VGGT, DINO, or SAM again. It samples every
second pixel in each direction, requires agreement in at least two other nearby
views, and averages retained points in small voxels. The report records counts and
thresholds. Original results remain unchanged. The cleaned PLY uses relative units;
it is not a calibrated measurement or a replacement for the original grounding data.
This can remove surfaces visible in too few views and leave holes. It does not
correct camera poses or wrong shapes, create unseen surfaces, or fill holes.

## Reuse a reconstruction from the VGGT demo

```sh
.venv/bin/python integrate_3d.py /path/to/original_frames --predictions /path/to/predictions.npz --output outputs/labelled_room
```

This skips VGGT inference. Supply the **original frames in the same sorted order**
used for reconstruction. If the archive was made by this pipeline, the image
argument can be omitted: originals are recovered from its adjacent
`input_manifest.json`. An archive alone is insufficient for original-frame detection.
Before detection, the pipeline checks the preprocessed originals against VGGT's
saved image tensors and rejects a frame or preprocessing mismatch.

Useful options:

- `--prompt 'chair. table. window. door.'` selects categories to look for.
- `--threshold 0.4` increases DINO's detection threshold (default 0.3).
- `--confidence-percentile 25` discards the bottom 25% of valid VGGT confidence scores.
- `--vggt-root /path/to/vggt` selects another local installation.
- `--checkpoint /path/to/model.pt` selects local VGGT weights.
- `--device cpu` forces CPU inference; `auto` prefers CUDA, then Apple MPS.
- `--video-frames 20 --max-images 20` raises the default twelve-frame limit if memory permits.
- `--preprocess-mode crop` (default) uses VGGT's centre-crop; `--preprocess-mode pad`
  keeps the entire frame by letterboxing. On portrait video pad mode wastes ~43% of
  the input on padding and tripled multi-view error in our classroom test (1.2% vs 4.0%),
  so use it only when an object near the top/bottom edge must be grounded. When reusing external geometry, choose the mode that
  was used to reconstruct it.

Choose a new output directory for each run. Existing results are never overwritten.
If a run fails, its partial outputs remain available for diagnosis.

## Outputs and alignment

- `room_rgb.ply`: all retained 3D points in their original colours, with label IDs.
- `room_labelled.ply`: the same points coloured by category, with label IDs.
- `viewer.html`: standalone sampled interactive preview (up to 200,000 points).
- `scene.json`: category IDs, per-view detections, confidence and relative 3D bounds.
- `inputs/`: full-resolution original RGB frames, with EXIF orientation normalized.
- `frames/frame_NNNN.png`: VGGT's processed frame for inspecting the 3D correspondence.
- `frames/frame_NNNN/annotated.jpg`: detection overlay at **original resolution**.
- `frames/frame_NNNN/mask_XX.png`: original-resolution object masks.
- `frames/frame_NNNN/aligned_masks/`: masks transformed to VGGT's geometry resolution.
- `frames/frame_NNNN/transform.json`: recorded resize, crop and padding coordinates.
- `frames/frame_NNNN/semantic.png` and `label_ids.npy`: labels in geometry pixel coordinates.
- `predictions.npz`: geometry archive when running VGGT from photos.

DINO/SAM operate on the **original-resolution frames**, not the resized VGGT images
or the point cloud. The models may resize internally, but their saved boxes and masks
are returned in original image coordinates. Only those masks are transformed using
VGGT's exact resize, centre-crop and batch-padding coordinates. Nearest-neighbour
mask resizing preserves category boundaries; padded pixels have no object label
and are excluded from the geometry exports. Pixels cropped out by VGGT cannot be
grounded in 3D; use `--preprocess-mode pad` to retain the entire field of view.
Higher-confidence detections own overlapping mask pixels. Invalid and low-confidence
geometry is removed before export. Both original and aligned evidence is retained.

The main category exports give two chairs the same category label. The additional
`grounding/` exports assign separate instance IDs and conservatively associate
same-label observations across views using occupied 3D voxel overlap.
Undetected points remain grey. DINO and SAM may make detection or boundary errors.
The PLY clouds include observations from each view and do not deduplicate them.
Bounds describe visible retained surfaces, not necessarily complete physical objects.

Coordinates use **relative VGGT units**, not calibrated metres. Establish a known
reference length before using the result for metric measurements or housing scores.
One photo is supported for testing, but multiple overlapping views are needed to
assess a room reconstruction properly.

## Reconstruction quality numbers

```sh
.venv/bin/python diagnose_reconstruction.py outputs/run_a outputs/run_b
```

Reports multi-view depth consistency (frame i's points reprojected into frame j),
depth-head vs point-head agreement, floor flatness, and how much of the input was
real image rather than padding. Percentages are scale-free, so runs can be compared.
Rough guide from our runs: the official kitchen example is ~0.3%; our best classroom
run (24 frames, crop mode) is ~1.2%; above ~5% the geometry is not usable for measurement.

## Verification

```sh
.venv/bin/python -m unittest discover -s tests -v
```

The tests check original-mask-to-point alignment, centre crops, mixed-aspect padding,
binary mask interpolation, EXIF orientation, cached-frame mismatches, overlap
resolution, confidence filtering, archive validation, PLY export and viewer data.

The input can be an image, a folder of photos, or a video. Video frame selection
does not assess reconstruction quality; movement blur, repeated views, or missed
fixtures may require a new capture or manually selected frames.

## Object-instance grounding

Grounding now runs automatically at the end of `integrate_3d.py`. Open
`grounding/viewer.html` to select individual objects rather than categories.
The proposal's 2D-to-3D association uses aligned original-frame masks and VGGT's
world point map (unprojected from depth and camera geometry during reconstruction).

For an existing completed run, without repeating model inference:

```sh
.venv/bin/python ground_objects.py outputs/grounding_verified
```

This requires a run that has not already generated its `grounding/` directory.
It preserves existing results and refuses to overwrite that directory.

- `grounding/instances.json`: instance IDs, centroids, bounds, source images,
  detection boxes, masks, confidence scores, and rejected observations.
- `grounding/object_NNN.ply`: each instance's voxel-averaged surface points.
- `grounding/instance_ids.npy`: per-frame instance ID at each geometry pixel;
  zero means unassigned, rejected, invalid, or outside the original image.
- `grounding/room_instances.ply`: all valid scene points with instance IDs in
  the PLY `label` property.
- `grounding/viewer.html`: offline instance-coloured interactive preview.

Association requires equal labels and at least 30% occupied-voxel overlap relative
to the smaller set. Same-frame detections cannot merge; near-tied associations stay
separate. Observations with fewer than 30 retained points are reported as
`insufficient_geometry`. The default voxel width is 1% of the robust scene diagonal,
in relative units; tune `--voxel-size`, `--min-overlap`, and `--min-points` with the
standalone command for a particular capture.

This is heuristic association, not a trained identity tracker: disjoint views can
split one object, adjacent same-label objects can merge, and label changes prevent
matching. Voxel averaging reduces duplicate observations within each instance.
Centroids and bounds describe observed surfaces, not complete object geometry.
Metric calibration is implemented separately in `measure_geometry.py`, described below.

## Automatic doorway-width estimates

The pipeline now runs `automatic_doorways.py` as part of measurement-page generation.
After **one physical reference calibration**, doorway-width candidates update in the
**Automatic doorway widths** table without selecting each doorway's endpoints.
Manual measurements remain under an optional expandable section.

The detector prompt now includes `doorway` and `door frame`. Only exact supported
labels with sufficient detector/SAM scores are measured. A plain `door` mask might
be a door leaf; it is rejected rather than called an opening.

The estimator transforms each original mask to geometry pixels, finds paired inner
frame boundaries (or the rim outside a filled opening), fits 3D jamb lines, and
calculates their separation perpendicular to the jamb direction. It checks edge
coverage, straightness, parallelism, coplanarity, aspect ratio, depth behind the
aperture, and width consistency. Cropped, padded, low-confidence, occluded or
inconsistent candidates return `NOT ASSESSABLE`. Camera extrinsics are required for
the aperture-depth check. Associated multi-view widths must agree within 10%.

Green edge overlays show the supporting pixels. `automatic_doorways.json` retains
source frames, masks, pixel rows, fitted 3D endpoints, diagnostics and refusal
reasons. Exporting downloaded selections also writes calibrated automatic results
and PNG overlays into the chosen report folder.

These are heuristic **visible jamb-separation estimates**, not certified minimum
clear-passage widths. They can still be wrong if the detector or reconstruction is
wrong. Review the highlighted edges and validate against independent tape readings.
No automatic furniture measurements, floor clearance or regulatory verdicts are
included in this doorway-specific step.

A new real-photo run with the doorway prompt succeeded in
`outputs/automatic_doorway_check/`; no doorway was detected in `room.jpeg`, so no
width was fabricated. The previous measurement page is also refreshed.

To see a working example immediately:

```sh
open outputs/synthetic_doorway_demo/measurements/index.html
```

This is explicitly **synthetic**, with generated masks/geometry and a preset demo
reference. It automatically reports the known 0.82 m jamb separation. It does not
validate DINO, SAM, VGGT or real-room accuracy. Recreate it using
`make_doorway_demo.py` in a workspace without that existing demo output.

For a real run, capture overlapping images containing a fully visible open doorway:

```sh
.venv/bin/python integrate_3d.py /path/to/room_photos \
  --preprocess-mode pad --output outputs/doorway_room
open outputs/doorway_room/measurements/index.html
```

Provide one known reference length on that page; all accepted opening candidates
then show estimated widths. If no supported opening is detected, the reason is shown.

## Automatic closed-door width and height

`closed_doors.py` runs as part of the measurement page (no extra command). For door
leaves (labels like `door`, `door door frame`, but not `doorway`), it joins the two
leaves of a double door, fits the door plane in 3D, traces the mask outline on the
full-resolution mask and casts those edges as camera rays onto the plane. This avoids
the smeared depth at object borders. Width and height then appear in the
**Automatic doorway widths** table as `W × H` after one reference calibration.
Views are grouped by 3D position, so different doors (or a mislabelled object)
are reported separately. Views of the same door must agree within 10%.

**What it measures:** the outline SAM segments. On dark doors with a same-coloured
frame, that is the **outer edge of the frame**, not the leaves alone. On the test
classroom door this gave 1.94 × 2.13 m (outer frame, single view), while the taped
leaves were 1.75 × 2.10 m. Tape the same outline before using it as an accuracy
result. Gates (edge straightness, parallel edges, square corners, a flat surface,
door-like proportions, all four edges visible) return NOT ASSESSABLE otherwise.

## Assessment: VLM observations + rule engine

The full chain for one capture:

```sh
# 1. calibrated measurements (selections downloaded from the measurement page)
.venv/bin/python measure_geometry.py outputs/RUN --selections selections.json --output outputs/RUN/metric_results
# 2. visual observations from Qwen-VL (optional; needs your endpoint in environment variables)
export VLM_BASE_URL=https://.../v1 VLM_MODEL=Qwen/Qwen2.5-VL-7B-Instruct VLM_API_KEY=...
.venv/bin/python vlm_observe.py outputs/RUN --rules rule_packs/classroom_demo.json --output outputs/RUN/vlm_observations.json
# 3. PASS / FAIL / NOT ASSESSABLE report
.venv/bin/python rules.py --rules rule_packs/classroom_demo.json \
  --measurements outputs/RUN/metric_results/measurements.json \
  --observations outputs/RUN/vlm_observations.json --run outputs/RUN --output outputs/RUN/assessment
open outputs/RUN/assessment/report.html
```

- `rule_packs/classroom_demo.json` holds the demo rules (door width ≥ 0.90 m,
  height ≥ 2.00 m, not obstructed, exit sign visible, no visible damage) and the VLM
  questions. **The limits are demo values, not a named building code.**
- The VLM answers yes/no/unclear per frame, only for frames where the object was
  detected; the answer counts only if ≥75% of frames agree confidently. It is never
  used for measurements.
- A measurement within ±4% (`relative_uncertainty`) of its limit is NOT ASSESSABLE;
  missing or unclear evidence is never a PASS. `"select": "largest"` makes a rule
  judge the largest matching object (the exit door) instead of every door-labelled
  detection — on the test run a podium was mislabelled as a door.
- Each finding lists its source frames and video timestamps; the HTML report shows them.

## Geometric measurements

New pipeline runs automatically generate `measurements/index.html`, linked from
the object viewer. To add measurements to an existing run without repeating inference:

```sh
.venv/bin/python measure_geometry.py outputs/grounding_auto_check
open outputs/grounding_auto_check/measurements/index.html
```

Select two endpoints of a physically measured reference and enter its length in
metres. Then select a different pair for a distance, width, height or selected gap.
For an angle, select endpoint A, vertex B, endpoint C. Points can come from
different frames in the same reconstruction. Red shading shows rejected geometry;
those pixels cannot be selected. The picker uses full geometry-resolution images,
not randomly sampled points from the 3D preview.

Reference scale = known metres / reconstructed reference length. All subsequent
distances are multiplied by this global scale. Three-point angles are calculated
from the vectors' dot product and do not need metric scale.

An optional held-out tape reading produces absolute and percentage error. Do not
use the calibration dimension to validate accuracy. Optional reference tolerance
propagates only the supplied tape uncertainty, not reconstruction or picking error.

Use **Download selections** to keep your calibration and endpoint evidence.
The browser also offers a preview report; use Python to recalculate with the
original geometry arrays and export a metric scene:

```sh
.venv/bin/python measure_geometry.py outputs/grounding_auto_check \
  --selections "$HOME/Downloads/measurement_selections.json" \
  --output outputs/grounding_auto_check/metric_results
```

Outputs: `measurements.json` (scale, endpoints, source frames, estimates, validation
errors and limitations), `selections.json`, and `scene_metres.ply` if calibrated.
Selections are tied to a scene fingerprint to reject use with another reconstruction.
Choose a new output directory for another report. Browser selections stay in memory
until downloaded; reloading clears them.

The module measures selected endpoint distances, not automatic complete-object
dimensions or minimum clearances between surfaces. The scene has no gravity
alignment, so axis extents should not be called physical width/height. A single
scale cannot correct local reconstruction distortion. Metric distances without a
reference are `NOT ASSESSABLE`. Estimates are not compliance verdicts, and actual
accuracy must be evaluated on different physically measured lengths.

See `GEOMETRY_GUIDE.md` for a worked calculation and a practical test procedure.

### Accuracy evaluation across captures

On each capture's measurement page, pick 3–5 tape-measured distances: one as the
reference, the rest with their tape reading in the ground-truth field. Download the
selections, then:

```sh
.venv/bin/python evaluate_measurements.py \
  --case outputs/room1 ~/Downloads/room1_selections.json "VGGT crop" \
  --case outputs/room2 ~/Downloads/room2_selections.json "VGGT crop" \
  --output outputs/eval_measurements
```

It reports MAE, median and max error in cm and %, per capture, per dimension and per
method label. **Leave-one-out** makes every tape-measured distance the reference in
turn, so the result doesn't depend on a lucky choice of reference. **Scale CV** is the
spread of metres-per-unit across references and shows distortion that one global
scale cannot fix. Writes `estimates.csv`, `summary.json` and `summary.md` (tables
ready for the report). Use the same labels to compare settings, e.g. crop vs pad.
Omega runs need grounding integration before they can be evaluated here.

## Current local verification (26 November 2026)

All 25 Python tests pass, plus the offline UI-handler test:

```sh
.venv/bin/python -m unittest discover -s tests -v
node tests/test_measurement_ui.cjs
```

Measurement tests use known synthetic geometry to verify scale, a held-out length,
angle, invalid-point rejection, scene identity, calibration-reference reuse
rejection, metric PLY coordinates and export preservation. UI handlers are tested
without external browser dependencies; visual browser automation was unavailable.
The real room's offline measurement page has been generated, but no physical
reference length was supplied, so no room dimensions or accuracy claim are made.

Grounding tests cover separate same-frame instances, cross-view
association, ambiguous matches, sparse geometry rejection, voxel deduplication,
and source-frame evidence in an exported two-view synthetic scene.

A fresh Grounding DINO + MobileSAM run on `room.jpeg` succeeded using the saved
VGGT reconstruction in `outputs/original_frame_room/predictions.npz`. Its original
image alignment was checked before grounding. The result in
`outputs/grounding_verified/grounding/` contains seven grounded instances from eight
detections. This is a single-photo check; real multi-view association still requires
overlapping photos of the same room. The earlier iCloud-offloading block was not
present in this run.

### Earlier checks

All 10 unit tests pass. The transform has also been compared with the installed
VGGT loader on five image sizes in both crop and pad mode. A fresh reconstruction
of `room.jpeg` succeeded. Original-mask mapping was verified with 16 locally
available cached DINO/SAM masks: 77,278 points received labels out of 201,243
retained points. See `outputs/original_mask_mapping_check/viewer.html` and its
`verification.json`. Three other cached masks were offloaded and were not used.

A fresh DINO/SAM run was previously blocked because macOS had offloaded some Python
dependencies and model configuration files to iCloud. Download the project files
in Finder before rerunning. The command checks these assets and reports this
condition before starting expensive model inference. Cached-mask verification is
not a claim that fresh detection inference completed in this session.

## VGGT-Omega (GPU) runs

Omega runs on a Modal GPU and comes back as one window (no stitching). Full steps: `omega/RUN_OMEGA.md`.

* `extract_frames_fps.py VIDEO OUT --fps 2` – sharpest frame per half-second (`inputs/omega_1520_2fps`, 115 frames).
* `omega/modal_vggt_omega.py` – server copy with `return_full` (full-size depth, confidence, cameras).
* `omega/request_omega.py` or `omega/notebook_omega_single_window.ipynb` – send all frames in one request.
* `import_omega.py RAW FRAMES OUT` – rebuilds Omega's exact inputs locally (checked pixel-for-pixel against
  the official loader) and writes `predictions.npz` + `input_manifest.json` with preprocess mode
  `omega_balanced`, so `integrate_3d.py --predictions`, diagnostics, measurement and the app work unchanged.
* `compare_runs.py RUN...` – table of multi-view depth error, share of each frame seen, and grounded objects.

### Running the VLM locally (no server needed)
Qwen2.5-VL-7B through Ollama works with the same scripts:

    export VLM_BASE_URL=http://localhost:11434/v1 VLM_MODEL=qwen2.5vl:7b VLM_API_KEY=ollama
    .venv/bin/python vlm_observe.py outputs/door_1521_pad21_v2 --rules rule_packs/classroom_demo.json --output OUT.json

Door run results: `outputs/door_1521_pad21_v2/vlm_observations_qwen25vl7b.json`, `assessment_qwen25vl7b/`, `baseline_qwen25vl7b.json`.
