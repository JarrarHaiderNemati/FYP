"""Turn a VGGT-Omega single-window result (omega/request_omega.py) into a run our tools understand.

    .venv/bin/python import_omega.py outputs/omega_raw_1520.npz inputs/omega_1520_2fps outputs/omega_1520_geometry
    .venv/bin/python integrate_3d.py --predictions outputs/omega_1520_geometry/predictions.npz \
        --output outputs/omega_1520_room

The first step writes predictions.npz in the original-VGGT layout plus input_manifest.json, so that
integrate_3d (DINO/SAM labels), diagnose_reconstruction, measure_geometry and the app all work unchanged.
The Omega network inputs are recreated locally from the same frame files and checked pixel-for-pixel.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from integrate_3d import OMEGA_MODES, apply_frame_transform, frame_transforms, original_rgb

IMAGE_SUFFIXES = {'.jpg', '.jpeg', '.png'}


def unproject(depth, extrinsic, intrinsic):
    """depth [S,H,W]; OpenCV camera-from-world 3x4 extrinsics -> world points [S,H,W,3]."""
    _, h, w = depth.shape
    y, x = np.indices((h, w), dtype=np.float32)
    fx, fy = intrinsic[:, 0, 0, None, None], intrinsic[:, 1, 1, None, None]
    cx, cy = intrinsic[:, 0, 2, None, None], intrinsic[:, 1, 2, None, None]
    camera = np.stack(((x - cx) / fx * depth, (y - cy) / fy * depth, depth), axis=-1)
    rotation, translation = extrinsic[:, :, :3], extrinsic[:, :, 3]
    return np.einsum('sji,shwj->shwi', rotation, camera - translation[:, None, None, :])


def import_omega(raw_path, frames_dir, output, mode='omega_balanced'):
    if mode not in OMEGA_MODES:
        raise ValueError(f'mode must be one of {sorted(OMEGA_MODES)}')
    output = Path(output).resolve()  # manifest paths must work from any folder
    if output.exists() and any(output.iterdir()):
        raise ValueError('Output folder is not empty; choose a new one.')
    with np.load(raw_path, allow_pickle=False) as raw:
        depth = raw['depth'].astype(np.float32)
        conf = raw['depth_conf'].astype(np.float32)
        extrinsic = raw['extrinsic'].astype(np.float32)
        intrinsic = raw['intrinsic'].astype(np.float32)
        where = f"local {raw['device']}" if 'device' in raw.files else 'Modal GPU'
    if depth.ndim == 4:
        depth = depth[..., 0]
    frames = sorted(p for p in Path(frames_dir).iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)
    if len(frames) != len(depth):
        raise ValueError(f'{len(frames)} frames on disk but Omega returned {len(depth)}; use the exact folder sent.')
    if conf.shape != depth.shape or extrinsic.shape != (len(depth), 3, 4) or intrinsic.shape != (len(depth), 3, 3):
        raise ValueError('Omega arrays have inconsistent shapes.')
    originals = [original_rgb(p) for p in frames]
    transforms = frame_transforms([im.size for im in originals], mode)
    geometry_w, geometry_h = transforms[0]['geometry_size']
    if depth.shape[1:] != (geometry_h, geometry_w):
        raise ValueError(f'Omega geometry is {depth.shape[2]}x{depth.shape[1]} but {mode} predicts '
                         f'{geometry_w}x{geometry_h}; check the server mode/resolution.')
    output.mkdir(parents=True, exist_ok=True)
    inputs = output / 'inputs'
    inputs.mkdir()
    normalized, images = [], []
    for i, (image, transform) in enumerate(zip(originals, transforms)):
        path = inputs / f'{i:04d}.png'
        image.save(path)
        normalized.append(str(path))
        images.append(np.asarray(apply_frame_transform(image, transform), dtype=np.float32) / 255)
    images = np.stack(images).transpose(0, 3, 1, 2)
    world = unproject(depth, extrinsic, intrinsic).astype(np.float32)
    np.savez_compressed(output / 'predictions.npz', depth=depth[..., None], depth_conf=conf,
                        extrinsic=extrinsic, intrinsic=intrinsic, world_points_from_depth=world, images=images)
    (output / 'input_manifest.json').write_text(json.dumps({
        'model': f'VGGT-Omega-1B-512 ({where}, single window)', 'raw': str(Path(raw_path).resolve()),
        'sources': [str(p.resolve()) for p in frames], 'normalized_images': normalized,
        'preprocess_mode': mode, 'transforms': transforms, 'video': None, 'video_selection': None,
    }, indent=2))
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('raw', type=Path, help='npz saved by omega/request_omega.py or the Kaggle notebook')
    parser.add_argument('frames', type=Path, help='the exact frame folder that was sent')
    parser.add_argument('output', type=Path)
    parser.add_argument('--mode', default='omega_balanced', choices=sorted(OMEGA_MODES))
    args = parser.parse_args()
    print(f'Wrote {import_omega(args.raw, args.frames, args.output, args.mode)}')
