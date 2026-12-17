# VGGT-Omega setup

The official source is installed under `vendor/vggt-omega`, using `.venv-omega`.
The environment has its own NumPy 1.26.4, OpenCV and Omega package. It reuses
the existing PyTorch installation read-only from `~/Downloads/vggt/.venv`.
Keep that installation available. Original VGGT source and weights are unchanged.

## Remaining requirement: approved checkpoint access

The official checkpoint is gated at <https://huggingface.co/facebook/VGGT-Omega>.
Sign in there, review the terms/data-sharing notice, and request access yourself.
Once approved, download **vggt_omega_1b_512.pt** (about 4.6 GB). Leave it in
Downloads or save it as `weights/omega/vggt_omega_1b_512.pt` in this project.
Do not use the old VGGT-1B checkpoint: it is a different architecture.
Never paste account tokens into chat.

## Check installation

```sh
.venv-omega/bin/python run_omega.py --check
```

This checks imports and constructs the genuine 1.14-billion-parameter architecture
on the meta device, without allocating all the model weights. It does not validate
pretrained inference. The checkpoint was unavailable during initial setup (HTTP
401, no saved approved Hugging Face login).

## Test the five dining photos

Double-click `Run_Omega.command`, or run:

```sh
.venv-omega/bin/python run_omega.py inputs/dining_test_5photos --output outputs/omega_dining_5photos
```

Use `--checkpoint /path/to/vggt_omega_1b_512.pt` for another checkpoint location.
An approved saved Hugging Face login also allows `--download` to fetch the weights.
No token is stored by this runner itself.

The default is at most six photos, 512-pixel longest-side preprocessing and two
CPU threads on this Mac. CUDA is preferred when available; MPS is experimental
and opt-in. The upstream Gradio demo requires CUDA, so this separate geometry
runner uses the model's supported `autocast=False` option for a CPU attempt.
CPU inference has not yet been tested with trained Omega weights here.
`--resize-mode balanced` selects the upstream default with more image tokens.

## Outputs and limits

`predictions.npz`, `room_rgb.ply`, `viewer.html`, original normalized images and
`omega_run.json` are saved in a new output directory. Existing outputs are refused.
This is a geometry-only comparison. DINO/SAM grounding, metric calibration and
assessment are not yet integrated for Omega; its resize/coordinate transforms
differ from original VGGT and must be adapted before masks are reused.
Coordinates are relative model units, not metres. Pretrained reconstruction quality
and numerical accuracy remain untested until the official checkpoint is available.
