# Running VGGT-Omega on the room video (single window)

Why: the earlier Kaggle notebook split the video into overlapping windows and stitched them
(Umeyama + ICP + pose graph). Stitching errors are what made the map look ghosted. Omega can take
all 115 frames (2 per second of IMG_1520) in ONE pass on a 24 GB GPU, so no stitching is needed.
It also sees the whole portrait frame (688×384), while our CPU VGGT run saw only the middle 56%.

## 1. Redeploy the server (whoever owns the Modal account)
Replace your `src/modal_vggt_omega.py` with `omega/modal_vggt_omega.py` from this folder
(only change: a `return_full` option and sorted frame order), then:

    uv run modal deploy src/modal_vggt_omega.py

## 2. Send the frames — pick ONE

**A. From this Mac** (simplest). In your own terminal — never paste tokens into chat or files:

    export MODAL_ENDPOINT_URL=https://<workspace>--vggt-omega-recon-reconstruct-window.modal.run
    export MODAL_PROXY_TOKEN_ID=wk-...
    export MODAL_PROXY_TOKEN_SECRET=ws-...
    .venv/bin/python omega/request_omega.py inputs/omega_1520_2fps outputs/omega_raw_1520.npz

**B. From Kaggle.** Upload `inputs/omega_1520_2fps.zip` as a dataset, open
`omega/notebook_omega_single_window.ipynb`, set `FRAMES_DIR`, run all, download
`omega_raw_1520.npz` into `outputs/`.

Expect a few minutes on a cold start and a ~100 MB download.

## 3. Bring it into our pipeline (Mac, ~12 min for 115 frames)

    .venv/bin/python import_omega.py outputs/omega_raw_1520.npz inputs/omega_1520_2fps outputs/omega_1520_geometry
    .venv/bin/python integrate_3d.py --predictions outputs/omega_1520_geometry/predictions.npz --output outputs/omega_1520_room
    .venv/bin/python compare_runs.py outputs/door_1520_crop32 outputs/omega_1520_room --output outputs/compare_1520.md

Then open the app (`Review a run` → `omega_1520_room`) for the 3D map, measurements and assessment.
