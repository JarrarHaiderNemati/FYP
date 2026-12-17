"""Run VGGT-Omega on this Mac (MPS or CPU) and save the SAME raw format as the Modal server's return_full.

    .venv/bin/python omega/run_local.py inputs/omega_1521_2fps outputs/omega_raw_1521_local.npz \
        --every 3 --keep 90,91,94,96 --subset-dir inputs/omega_1521_local

Frames are subsampled (every Nth, plus --keep), copied to --subset-dir, and that folder is what you then pass to
import_omega.py. Slow without a CUDA GPU, but free.
"""
import argparse
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'vendor/vggt-omega'))

import numpy as np
import torch

from vggt_omega.models import VGGTOmega
from vggt_omega.utils.load_fn import load_and_preprocess_images
from vggt_omega.utils.pose_enc import encoding_to_camera

WEIGHTS = ROOT / 'weights/omega/vggt_omega_1b_512.pt'


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('frames', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--every', type=int, default=1)
    parser.add_argument('--keep', default='', help='frame indices always included, e.g. 90,94')
    parser.add_argument('--limit', type=int, help='use only the first N selected frames (for timing)')
    parser.add_argument('--subset-dir', type=Path, required=True)
    parser.add_argument('--device', choices=['mps', 'cpu'], default='mps' if torch.backends.mps.is_available() else 'cpu')
    args = parser.parse_args()
    if args.output.exists() or args.subset_dir.exists():
        parser.error('Output or subset folder exists; choose new names.')
    paths = sorted(p for p in args.frames.iterdir() if p.suffix.lower() in {'.jpg', '.jpeg', '.png'})
    keep = {int(k) for k in args.keep.split(',') if k}
    chosen = [p for i, p in enumerate(paths) if i % args.every == 0 or i in keep]
    if args.limit:
        chosen = chosen[:args.limit]
    args.subset_dir.mkdir(parents=True)
    for p in chosen:  # keep original names so the source index stays visible
        shutil.copy(p, args.subset_dir / p.name)
    subset = sorted(args.subset_dir.iterdir())
    images = load_and_preprocess_images([str(p) for p in subset], mode='balanced', image_resolution=512)
    print(f'{len(subset)} frames {tuple(images.shape)} on {args.device}', flush=True)
    model = VGGTOmega(autocast=False)
    state = torch.load(WEIGHTS, map_location='cpu', weights_only=True, mmap=True)
    model.load_state_dict(state, strict=True)
    del state
    model.eval().to(args.device)
    start = time.time()
    with torch.inference_mode():
        predictions = model(images.to(args.device))
        extrinsic, intrinsic = encoding_to_camera(predictions['pose_enc'], images.shape[-2:])
    depth = predictions['depth'][0].float().cpu().numpy()
    if depth.ndim == 4:
        depth = depth[..., 0]
    conf = predictions['depth_conf'][0].float().cpu().numpy()
    elapsed = time.time() - start
    args.output.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(args.output, depth=depth.astype(np.float16), depth_conf=conf.astype(np.float16),
                        extrinsic=extrinsic[0].float().cpu().numpy(), intrinsic=intrinsic[0].float().cpu().numpy(),
                        image_hw=np.array(depth.shape[1:]), seconds=np.array(elapsed),
                        device=np.array(args.device), frames=np.array([p.name for p in subset]))
    print(f'Saved {args.output}: {len(subset)} frames in {elapsed:.0f}s ({elapsed / len(subset):.1f}s/frame)')


if __name__ == '__main__':
    main()
