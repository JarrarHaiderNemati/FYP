# How your geometric measurement module works

Automatic doorway widths are implemented in `automatic_doorways.py`.
After calibrating one reference, the page automatically displays supported opening
widths and green edge evidence. You do **not** select endpoints for each doorway.
The manual tool below remains available for independent checks or other dimensions.

The calibration/report module is `measure_geometry.py`; the endpoint picker is
`measurement_template.html`. Grounding creates the picker automatically for new
runs. For your current result, open:

```sh
open outputs/grounding_auto_check/measurements/index.html
```

## What to do

1. Measure a visible reference length with a tape. Use endpoints you can identify
   clearly in your photo. Enter metres, for example 75 cm as **0.75**.
2. Click those two endpoints on the image and choose **Use selected pair as reference**.
3. Select two other endpoints and give the measurement a name such as
   **doorway width**. Choose **Add measurement**.
4. To assess accuracy, measure that other dimension physically and enter the tape
   reading in the optional ground-truth field before adding it.
5. For an angle, switch to **Angle**, then select A, vertex B, C.
6. Download selections before closing or refreshing the page. Browser downloads
   normally go into Downloads; they are not automatically written into the project.

The original model's 518-pixel preprocessing grid is displayed, with excluded
pixels marked red. Every accepted pixel has a corresponding 3D point. You select
actual pixels; the tool does not move your click to a different surface. Select
near the intended surface, away from depth discontinuities and reflections.
A cropped-away endpoint cannot be measured from that view. Reconstruct with
`--preprocess-mode pad` if the full image field is needed.

The supplied `room.jpeg` has no known physical length, so we have not calibrated
it or reported its dimensions. Do not enter a guessed value and treat the result
as a validated measurement. For a useful FYP experiment, capture overlapping
photos of a room you can also measure physically.

## The calculation you should understand

Each selected pixel provides a point `(x, y, z)` in VGGT's shared scene coordinates.
The Euclidean distance between points A and B is:

```text
relative_distance = sqrt((Bx-Ax)^2 + (By-Ay)^2 + (Bz-Az)^2)
metres_per_unit = reference_length_in_metres / reference_relative_distance
measured_length_in_metres = relative_distance * metres_per_unit
```

Illustrative synthetic example: the reconstruction reference is 3 units long,
while the tape reading is 0.90 metres. The scale is 0.30 metres per unit.
A different reconstructed length of 4 units then estimates **1.20 metres**.
If its independent tape reading is 1.25 metres, the absolute error is
**0.05 metres**, or **4%**. These numbers illustrate the calculation, not your room.

For an angle at B, form vectors `u=A-B` and `v=C-B`, then compute:

```text
angle = arccos(dot(u, v) / (length(u) * length(v)))
```

The module converts radians to degrees. Scale cancels, so metric calibration is
not required for angles. Geometry errors can still affect the angle.

## What each function does

| Function | Purpose |
| --- | --- |
| `load_run()` | Load saved geometry, verify frame alignment, apply confidence and padding filters, identify the scene |
| `endpoint()` | Validate a clicked pixel and retain its 3D point, confidence and source-image coordinates |
| `distance()` | Calculate a nonzero straight-line distance |
| `angle_degrees()` | Calculate the angle at the middle selected point |
| `evaluate()` | Derive global scale, calculate measurements and held-out validation errors |
| `prepare_page()` | Generate the offline image picker with full-resolution geometry correspondence |
| `export_report()` | Recompute from original arrays and save the evidence report and scaled PLY scene |

## Verify and export

After downloading the selections:

```sh
.venv/bin/python measure_geometry.py outputs/grounding_auto_check \
  --selections "$HOME/Downloads/measurement_selections.json" \
  --output outputs/grounding_auto_check/metric_results
```

Use a new output folder for each export. Python validates the scene fingerprint
and recomputes from the original arrays. The browser preview uses float32 copies
for interactive feedback. `scene_metres.ply` uses metres and retains instance IDs
in its `label` field. A report without a reference marks metric distances
`NOT ASSESSABLE` and does not export a scaled scene.

Run automated checks:

```sh
.venv/bin/python -m unittest discover -s tests -v
node tests/test_measurement_ui.cjs
```

The checks validate known synthetic geometry and UI handlers. They do not prove
accuracy on your room or replace a real multi-view test.

## Limits to report in your FYP

- The measurements are selected endpoint distances, including selected widths,
  heights or gaps. They are not automatically inferred complete object dimensions
  or a guaranteed minimum clearance between objects.
- An object's axis-aligned 3D bounds cover observed surfaces and are not necessarily
  aligned with the floor, walls or physical object dimensions.
- One reference sets global scale. It does not correct local distortion, missing
  surfaces, depth errors or inaccurate endpoint selection.
- Reference tolerance propagates only supplied reference-length uncertainty.
  A zero tolerance means no tape uncertainty was supplied; it does not mean zero
  measurement error. Total uncertainty has not been statistically estimated.
- Use multiple independent held-out dimensions and report their measured errors.
  The software rejects reuse of the exact reference pixel pair as validation;
  you must also avoid selecting that same physical dimension from another view.
- Physical measurement accuracy and real multi-view grounding remain to be tested.

## Automatic doorway checks

The system measures a visible opening candidate, not the detector box's width.
It finds inner frame-edge pixels (or samples immediately outside a filled doorway
mask), lifts them into 3D, fits two jamb lines and measures perpendicular separation.
The geometry has to be sufficiently tall, straight, parallel and planar, with enough
valid samples and consistent widths over height. Background depth must lie behind
the jamb plane, using saved camera pose to establish the viewing side. A closed
planar door is rejected by that depth check. Supported multi-view observations must
agree within 10%; otherwise the result is NOT ASSESSABLE.

The checks are heuristics; they cannot prove that a segmented edge is the true
jamb or that nothing reduces clearance elsewhere. Review the overlays. A doorway
that is partially hidden, cropped or depth-poor will often be refused. The
single-frame output is marked as such rather than claiming multi-view verification.

The current sample room produced no supported opening detections. The synthetic
example can be opened without supplying a reference because its known demo
reference is explicitly preset:

```sh
open outputs/synthetic_doorway_demo/measurements/index.html
```

The known 0.82 m result demonstrates code behavior only; it is not a measured
real-world result or an evaluation of the neural models. Automated tests also check
closed-door rejection, crop/padding rejection, rotation invariance, cross-view
consistency and disagreement, calibration propagation, evidence exports and UI
updates without per-door endpoint selection.
