"""Run genuine VGGT-Omega camera/depth inference in a separate environment.

This geometry baseline does not run DINO/SAM or claim calibrated measurements.
"""
import argparse
import gc
import json
from pathlib import Path
import subprocess
import sys

# Reuse the existing PyTorch binaries without modifying the old environment.
# Explicit paths also support runners that do not process editable/.pth files.
ROOT = Path(__file__).resolve().parent
sys.path.extend([
    str(Path.home() / 'Downloads/vggt/.venv/lib/python3.11/site-packages'),
    str(ROOT / '.reference_dependencies'),
    str(ROOT / 'vendor/vggt-omega'),
])

import numpy as np
import torch
from PIL import Image, ImageOps

from vggt_omega.models import VGGTOmega
from vggt_omega.utils.load_fn import load_and_preprocess_images
from vggt_omega.utils.pose_enc import encoding_to_camera

OMEGA = ROOT / 'vendor/vggt-omega'
WEIGHTS = ROOT / 'weights/omega/vggt_omega_1b_512.pt'
MODEL_PAGE = 'https://huggingface.co/facebook/VGGT-Omega'


def unproject_depth(depth, extrinsic, intrinsic):
    """OpenCV camera-from-world extrinsics; return [N,H,W,3] world points."""
    depth = depth[..., 0]
    y, x = np.indices(depth.shape[1:])
    fx, fy = intrinsic[:, 0, 0, None, None], intrinsic[:, 1, 1, None, None]
    cx, cy = intrinsic[:, 0, 2, None, None], intrinsic[:, 1, 2, None, None]
    camera = np.stack(((x - cx) / fx * depth, (y - cy) / fy * depth, depth), axis=-1)
    return np.einsum('sji,shwj->shwi', extrinsic[:, :, :3],
                     camera - extrinsic[:, None, None, :, 3])


def check_setup():
    # Validate the real model architecture without allocating a full model's RAM.
    with torch.device('meta'):
        model = VGGTOmega(autocast=False)
    count = sum(p.numel() for p in model.parameters())
    del model
    print(f'Omega imports and architecture OK: {count:,} parameters.')
    print(f'PyTorch {torch.__version__}; NumPy {np.__version__}; CUDA {torch.cuda.is_available()}')
    print(f'Checkpoint present: {WEIGHTS.is_file()}')
    print('This check does not validate pretrained inference or reconstruction quality.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('images', nargs='?', type=Path)
    parser.add_argument('--checkpoint', type=Path)
    parser.add_argument('--download', action='store_true', help='Download official weights using an approved saved HF login')
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--output', type=Path, default=ROOT / 'outputs/omega_dining_5photos')
    parser.add_argument('--device', choices=['auto', 'cpu', 'mps', 'cuda'], default='auto')
    parser.add_argument('--threads', type=int, default=2)
    parser.add_argument('--max-images', type=int, default=6)
    parser.add_argument('--resolution', type=int, default=512)
    parser.add_argument('--resize-mode', choices=['balanced', 'max_size'], default='max_size')
    parser.add_argument('--confidence-percentile', type=float, default=25)
    args = parser.parse_args()
    if args.check:
        check_setup()
        return
    if args.threads < 1 or args.max_images < 1 or args.resolution < 16 or args.resolution % 16:
        parser.error('Threads and image limit must be positive; resolution must be a positive multiple of 16.')
    if not 0 <= args.confidence_percentile < 100:
        parser.error('Confidence percentile must be in [0,100).')
    checkpoint = args.checkpoint or WEIGHTS
    if args.download and not checkpoint.is_file():
        from huggingface_hub import hf_hub_download
        checkpoint = Path(hf_hub_download('facebook/VGGT-Omega', 'vggt_omega_1b_512.pt',
                                         local_dir=WEIGHTS.parent))
    if not checkpoint.is_file() and args.checkpoint is None:
        downloaded = Path.home() / 'Downloads/vggt_omega_1b_512.pt'
        if downloaded.is_file():
            checkpoint = downloaded
    if not checkpoint.is_file():
        parser.error(f'Official Omega weights are missing. Request access at {MODEL_PAGE}, '
                     'download vggt_omega_1b_512.pt, and pass --checkpoint PATH. '
                     'Original VGGT-1B weights cannot be substituted.')
    if not args.images or not args.images.is_dir():
        parser.error('Provide a directory containing overlapping JPG/PNG photos.')
    paths = sorted(p.resolve() for p in args.images.iterdir()
                   if p.suffix.lower() in {'.jpg', '.jpeg', '.png', '.webp'})
    if not 1 <= len(paths) <= args.max_images:
        parser.error(f'Expected 1–{args.max_images} images, found {len(paths)}.')
    if args.output.exists():
        parser.error('Output directory already exists; choose a new one to preserve results.')
    device = args.device
    if device == 'auto':
        # CPU is the tested fallback; MPS support is experimental and opt-in.
        device = 'cuda' if torch.cuda.is_available() else 'cpu'
    torch.set_num_threads(args.threads)
    torch.set_num_interop_threads(1)
    output = args.output.resolve()
    output.mkdir(parents=True)
    originals = output / 'inputs'
    originals.mkdir()
    normalized = []
    for i, path in enumerate(paths):
        destination = originals / f'{i:04d}.png'
        with Image.open(path) as image:
            ImageOps.exif_transpose(image).convert('RGB').save(destination)
        normalized.append(str(destination))
    images = load_and_preprocess_images(normalized, mode=args.resize_mode,
                                        image_resolution=args.resolution).to(device)
    print(f'Loading genuine VGGT-Omega-1B-512 on {device}; {len(paths)} images {tuple(images.shape)}...', flush=True)
    model = VGGTOmega(autocast=(device == 'cuda'))
    # mmap avoids loading a second complete checkpoint copy into RAM.
    state = torch.load(checkpoint, map_location='cpu', weights_only=True, mmap=True)
    model.load_state_dict(state, strict=True)
    del state
    model.eval().to(device)
    with torch.inference_mode():
        predictions = model(images)
        extrinsic, intrinsic = encoding_to_camera(predictions['pose_enc'], images.shape[-2:])
    predictions['extrinsic'], predictions['intrinsic'] = extrinsic, intrinsic
    arrays = {k: v.detach().float().cpu().numpy()[0] for k, v in predictions.items()
              if isinstance(v, torch.Tensor) and k != 'camera_and_register_tokens'}
    arrays['world_points_from_depth'] = unproject_depth(arrays['depth'], arrays['extrinsic'], arrays['intrinsic'])
    np.savez_compressed(output / 'predictions.npz', **arrays)
    del model, predictions, images, extrinsic, intrinsic
    gc.collect()
    if device == 'cuda':
        torch.cuda.empty_cache()
    from integrate_3d import valid_points, write_ply, write_viewer
    valid, cutoff = valid_points(arrays['world_points_from_depth'], arrays['depth_conf'], args.confidence_percentile)
    xyz = arrays['world_points_from_depth'][valid]
    if not len(xyz):
        raise ValueError('No finite confident geometry was predicted.')
    rgb = np.rint(arrays['images'].transpose(0, 2, 3, 1).clip(0, 1) * 255).astype(np.uint8)[valid]
    labels = np.zeros(len(xyz), dtype=np.int32)
    legend = [dict(id=0, label='geometry only', color=[130, 130, 130])]
    write_ply(output / 'room_rgb.ply', xyz, rgb, labels)
    write_viewer(output / 'viewer.html', xyz, rgb, np.full_like(rgb, 130), labels, legend)
    commit = subprocess.check_output(['git', '-C', str(OMEGA), 'rev-parse', 'HEAD'], text=True).strip()
    report = dict(model='VGGT-Omega-1B-512', checkpoint=str(checkpoint.resolve()), source_commit=commit,
                  sources=[str(p) for p in paths], device=device, threads=args.threads,
                  resolution=args.resolution, resize_mode=args.resize_mode,
                  processed_shape=list(arrays['images'].shape), point_count=len(xyz), confidence_cutoff=cutoff,
                  units='relative model units, not calibrated metres',
                  limitations='Geometry-only baseline. No DINO/SAM grounding, assessment, or measurement validation. '
                  'Omega preprocessing differs from original VGGT; existing grounding transforms must not be reused.')
    (output / 'omega_run.json').write_text(json.dumps(report, indent=2))
    print(f'Finished. Open {output / "viewer.html"}', flush=True)


if __name__ == '__main__':
    main()
