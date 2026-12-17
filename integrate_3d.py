"""Combine local VGGT geometry with Grounding DINO + MobileSAM masks."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import sysconfig

import numpy as np
from PIL import Image, ImageOps
from video_frames import VIDEO_EXTENSIONS, select_video_frames

ROOT = Path(__file__).resolve().parent
DEFAULT_VGGT = Path.home() / 'Downloads/vggt'
# wall/floor/ceiling give plain surfaces a correct label; without them DINO forces the
# nearest object name (e.g. 'projector screen') onto large white walls.
DEFAULT_PROMPT = ('chair. desk. table. door. doorway. window. whiteboard. projector screen. '
                  'podium. air conditioner. ceiling fan. cabinet. sofa. wall. floor. ceiling.')


def ensure_local_model_files():
    """Fail clearly instead of hanging when macOS has offloaded required assets."""
    if sys.platform != 'darwin':
        return
    site_packages = Path(sysconfig.get_paths()['purelib'])
    candidates = list((site_packages / 'torch/lib').glob('*.dylib'))
    candidates += list((site_packages / 'PIL/.dylibs').glob('*.dylib'))
    snapshots = ROOT / '.cache/huggingface/hub/models--IDEA-Research--grounding-dino-tiny/snapshots'
    candidates += list(snapshots.glob('*/*')) + [ROOT / 'weights/mobile_sam.pt']
    # SF_DATALESS from the macOS SDK sys/stat.h means bytes exist only in the cloud.
    offloaded = [p for p in candidates if p.exists() and getattr(p.stat(), 'st_flags', 0) & 0x40000000]
    if offloaded:
        raise ValueError(f'{len(offloaded)} required runtime/model files are offloaded to iCloud '
                         f'(including {offloaded[0].name}). Download the sam+dino project files '
                         'in Finder, then rerun. No model inference has been started.')


def source_images(path):
    """Use a deterministic order for a photo or a folder of selected video frames."""
    extensions = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff'}
    if path.is_file() and path.suffix.lower() in extensions:
        return [path.resolve()]
    if not path.is_dir():
        raise ValueError(f'Expected an image or image folder: {path}')
    return sorted(p.resolve() for p in path.iterdir() if p.is_file() and p.suffix.lower() in extensions)


def original_rgb(path):
    """Keep the full resolution; normalize only orientation and colour format."""
    with Image.open(path) as image:
        return ImageOps.exif_transpose(image).convert('RGB')


OMEGA_MODES = {'omega_balanced', 'omega_max_size'}
PREPROCESS_MODES = ['crop', 'pad', *sorted(OMEGA_MODES)]


def omega_frame_transforms(sizes, mode, resolution=512, patch=16):
    """Mirror vggt_omega.utils.load_fn: per-image resize to a patch grid, then pad to a common size."""
    transforms = []
    for width, height in sizes:
        if width <= 0 or height <= 0:
            raise ValueError('Image dimensions must be positive.')
        aspect = height / width
        if not 0.5 <= aspect <= 2.0:
            raise ValueError('VGGT-Omega centre-crops aspect ratios outside [0.5, 2]; crop frames first.')
        if mode == 'omega_balanced':
            tokens = (resolution // patch) ** 2
            w_patches = np.sqrt(tokens / aspect)
            h_patches = tokens / w_patches
            resized_w = max(1, int(np.round(w_patches))) * patch
            resized_h = max(1, int(np.round(h_patches))) * patch
        elif aspect >= 1:
            resized_h = resolution
            resized_w = max(patch, int(np.round(resolution / aspect / patch)) * patch)
        else:
            resized_w = resolution
            resized_h = max(patch, int(np.round(resolution * aspect / patch)) * patch)
        transforms.append({'original_size': [width, height], 'resized_size': [resized_w, resized_h],
                           'crop_xyxy': [0, 0, resized_w, resized_h], 'mode': mode})
    target_w = max(t['resized_size'][0] for t in transforms)
    target_h = max(t['resized_size'][1] for t in transforms)
    for transform in transforms:
        dw, dh = target_w - transform['resized_size'][0], target_h - transform['resized_size'][1]
        transform['padding_ltrb'] = [dw // 2, dh // 2, dw - dw // 2, dh - dh // 2]
        transform['geometry_size'] = [target_w, target_h]
    return transforms


def frame_transforms(sizes, mode='crop'):
    """Mirror the installed VGGT loader's 518px / 14px resize, crop and batch padding."""
    if sizes and mode in OMEGA_MODES:
        return omega_frame_transforms(sizes, mode)
    if not sizes or mode not in {'crop', 'pad'}:
        raise ValueError('Provide original image sizes and crop, pad or omega_* mode.')
    transforms = []
    for width, height in sizes:
        if width <= 0 or height <= 0:
            raise ValueError('Image dimensions must be positive.')
        if mode == 'pad' and height > width:
            resized_h = 518
            resized_w = round(width * (518 / height) / 14) * 14
        else:
            resized_w = 518
            resized_h = round(height * (518 / width) / 14) * 14
        if min(resized_w, resized_h) < 1:
            raise ValueError('Image aspect ratio is too extreme for VGGT preprocessing.')
        cropped_h = min(resized_h, 518) if mode == 'crop' else resized_h
        top = (resized_h - cropped_h) // 2
        transforms.append({
            'original_size': [width, height], 'resized_size': [resized_w, resized_h],
            'crop_xyxy': [0, top, resized_w, top + cropped_h], 'mode': mode,
        })
    target_w = 518 if mode == 'pad' else max(t['resized_size'][0] for t in transforms)
    target_h = 518 if mode == 'pad' else max(t['crop_xyxy'][3] - t['crop_xyxy'][1] for t in transforms)
    for transform in transforms:
        left, top, right, bottom = transform['crop_xyxy']
        dw, dh = target_w - (right - left), target_h - (bottom - top)
        transform['padding_ltrb'] = [dw // 2, dh // 2, dw - dw // 2, dh - dh // 2]
        transform['geometry_size'] = [target_w, target_h]
    return transforms


def apply_frame_transform(image, transform, *, mask=False):
    """RGB uses the loader's bicubic resize; categorical masks use nearest neighbour."""
    if list(image.size) != transform['original_size']:
        raise ValueError('Original image/mask size does not match its recorded transform.')
    image = image.resize(tuple(transform['resized_size']),
                         Image.Resampling.NEAREST if mask else Image.Resampling.BICUBIC)
    image = image.crop(tuple(transform['crop_xyxy']))
    fill = 0 if mask else ((255, 255, 255) if image.mode == 'RGB' else 255)
    return ImageOps.expand(image, border=tuple(transform['padding_ltrb']), fill=fill)


def validate_alignment(paths, transforms, rgb):
    """Reject wrong frames, ordering or preprocessing before assigning any 3D labels."""
    if len(paths) != len(rgb) or len(transforms) != len(paths):
        raise ValueError(f'Original frame count ({len(paths)}) differs from geometry ({len(rgb)}).')
    for i, (path, transform) in enumerate(zip(paths, transforms)):
        expected = np.array(apply_frame_transform(original_rgb(path), transform))
        if expected.shape != rgb[i].shape or np.max(np.abs(expected.astype(np.int16) - rgb[i])) > 1:
            raise ValueError(f'Frame {i} does not match VGGT inputs: {path}. '
                             'Check original frame order and --preprocess-mode, or reconstruct again.')


def reconstruct(args, output):
    """Run in VGGT's own environment so its dependencies stay isolated."""
    repo = args.vggt_root.resolve()
    sys.path.insert(0, str(repo))
    os.environ.setdefault('TORCH_HOME', str(repo / '.cache/torch'))
    os.environ.setdefault('PYTORCH_ENABLE_MPS_FALLBACK', '1')
    import torch
    from vggt.models.vggt import VGGT
    from vggt.utils.load_fn import load_and_preprocess_images
    from vggt.utils.pose_enc import pose_encoding_to_extri_intri
    from vggt.utils.geometry import unproject_depth_map_to_point_map
    from contextlib import nullcontext

    manifest = json.loads((output / 'input_manifest.json').read_text())
    images = load_and_preprocess_images(manifest['normalized_images'], mode=manifest['preprocess_mode'])
    device = args.device
    if device == 'auto':
        device = 'cuda' if torch.cuda.is_available() else ('mps' if torch.backends.mps.is_available() else 'cpu')
    checkpoint = args.checkpoint or repo / '.cache/torch/hub/checkpoints/model.pt'
    if not checkpoint.is_file():
        raise ValueError(f'VGGT checkpoint missing: {checkpoint}. Supply --checkpoint PATH.')
    print(f'Loading VGGT on {device}; {len(images)} images...', flush=True)
    model = VGGT()
    model.load_state_dict(torch.load(checkpoint, map_location='cpu', weights_only=True))
    model.eval().to(device)
    images = images.to(device)
    context = nullcontext()
    if device == 'cuda':
        dtype = torch.bfloat16 if torch.cuda.get_device_capability()[0] >= 8 else torch.float16
        context = torch.autocast('cuda', dtype=dtype)
    with torch.inference_mode(), context:
        predictions = model(images)
        extrinsic, intrinsic = pose_encoding_to_extri_intri(predictions['pose_enc'], images.shape[-2:])
    arrays = {key: value.float().cpu().numpy()[0] for key, value in predictions.items()
              if isinstance(value, torch.Tensor)}
    arrays['extrinsic'] = extrinsic.float().cpu().numpy()[0]
    arrays['intrinsic'] = intrinsic.float().cpu().numpy()[0]
    arrays['world_points_from_depth'] = unproject_depth_map_to_point_map(
        arrays['depth'], arrays['extrinsic'], arrays['intrinsic'])
    np.savez_compressed(output / 'predictions.npz', **arrays)


def load_geometry(path):
    # Never load pickle/object arrays from a demo's optional pose_enc_list.
    with np.load(path, allow_pickle=False) as archive:
        if 'world_points_from_depth' in archive:
            points = archive['world_points_from_depth']
            confidence = archive['depth_conf']
        else:
            points = archive['world_points']
            confidence = archive['world_points_conf']
        images = archive['images']
    if points.ndim != 4 or points.shape[-1] != 3:
        raise ValueError('Expected VGGT points shaped [frames, height, width, 3].')
    n, h, w, _ = points.shape
    if images.shape != (n, 3, h, w) or confidence.shape != (n, h, w):
        raise ValueError('VGGT image, point and confidence dimensions do not match.')
    rgb = np.rint(np.clip(images.transpose(0, 2, 3, 1), 0, 1) * 255).astype(np.uint8)
    return points, confidence, rgb


def valid_points(points, confidence, percentile):
    finite = np.isfinite(points).all(axis=-1) & np.isfinite(confidence) & (confidence > 0)
    if not finite.any():
        raise ValueError('VGGT produced no finite points with positive confidence.')
    threshold = float(np.percentile(confidence[finite], percentile))
    return finite & (confidence >= threshold), threshold


def fuse_frame(points, valid, records, directory, label_ids, colors, transform=None):
    """Assign an overlapping pixel to the highest-confidence detection."""
    ids = np.zeros(valid.shape, dtype=np.int32)
    semantic = np.full((*valid.shape, 3), 130, dtype=np.uint8)
    objects = []
    # Semantic category IDs are shared across views; detections remain per-frame.
    for record in sorted(records, key=lambda d: d['confidence'], reverse=True):
        label = record['label']
        if label not in label_ids:
            label_ids[label] = len(label_ids) + 1
            colors[label] = np.random.default_rng(label_ids[label] + 10).integers(50, 240, 3).tolist()
        with Image.open(directory / record['mask']) as image:
            mask_image = image.convert('L')
        if transform is not None:
            mask_image = apply_frame_transform(mask_image, transform, mask=True)
            aligned_directory = directory / 'aligned_masks'
            aligned_directory.mkdir(exist_ok=True)
            mask_image.save(aligned_directory / Path(record['mask']).name)
        mask = np.array(mask_image) > 0
        if mask.shape != valid.shape:
            raise ValueError(f'Mask {record["mask"]} is not aligned with VGGT pixels.')
        selected = mask & valid & (ids == 0)
        ids[selected] = label_ids[label]
        semantic[selected] = colors[label]
        selected_points = points[selected]
        objects.append({
            'label': label, 'label_id': label_ids[label],
            'original_mask': record['mask'], 'original_box_xyxy': record.get('box_xyxy'),
            'aligned_mask': f'aligned_masks/{Path(record["mask"]).name}' if transform else record['mask'],
            'detection_confidence': record['confidence'], 'mask_score': record['mask_score'],
            'point_count': int(selected.sum()),
            'bbox_min': selected_points.min(0).tolist() if len(selected_points) else None,
            'bbox_max': selected_points.max(0).tolist() if len(selected_points) else None,
        })
    return ids, semantic, objects


def write_ply(path, points, rgb, labels):
    # Binary little-endian PLY keeps full-resolution exports small.
    data = np.empty(len(points), dtype=[('x', '<f4'), ('y', '<f4'), ('z', '<f4'),
                                       ('red', 'u1'), ('green', 'u1'), ('blue', 'u1'), ('label', '<i4')])
    for i, axis in enumerate(('x', 'y', 'z')):
        data[axis] = points[:, i]
    for i, channel in enumerate(('red', 'green', 'blue')):
        data[channel] = rgb[:, i]
    data['label'] = labels
    header = ('ply\nformat binary_little_endian 1.0\n'
              f'element vertex {len(points)}\nproperty float x\nproperty float y\nproperty float z\n'
              'property uchar red\nproperty uchar green\nproperty uchar blue\nproperty int label\nend_header\n')
    with path.open('wb') as file:
        file.write(header.encode('ascii'))
        file.write(data.tobytes())


def write_viewer(path, points, rgb, semantic, labels, legend):
    # Deterministic preview sampling; PLY exports retain all valid points.
    chosen = np.random.default_rng(0).choice(len(points), min(len(points), 200000), replace=False)
    sample = points[chosen].astype(np.float64)
    center = np.median(sample, axis=0)
    scale = float(np.percentile(np.linalg.norm(sample - center, axis=1), 95)) or 1.0
    sample = np.round((sample - center) / scale, 4)
    payload = json.dumps(dict(points=sample.tolist(), rgb=rgb[chosen].tolist(),
                              semantic=semantic[chosen].tolist(), labels=labels[chosen].tolist(),
                              legend=legend), separators=(',', ':')).replace('<', '\\u003c')
    template = (ROOT / 'viewer_template.html').read_text()
    path.write_text(template.replace('/*POINT_DATA*/', payload))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('images', nargs='?', type=Path, help='Original image, video, or folder of overlapping photos')
    parser.add_argument('--predictions', type=Path, help='Reuse an existing VGGT predictions.npz instead')
    parser.add_argument('--preprocess-mode', choices=PREPROCESS_MODES,
                        help='VGGT image preprocessing (default crop; reuse mode from saved manifest)')
    parser.add_argument('--vggt-root', type=Path, default=DEFAULT_VGGT)
    parser.add_argument('--checkpoint', type=Path)
    parser.add_argument('--device', choices=['auto', 'cpu', 'mps', 'cuda'], default='auto')
    parser.add_argument('--output', type=Path, default=ROOT / 'outputs/integrated')
    parser.add_argument('--prompt', default=DEFAULT_PROMPT)
    parser.add_argument('--threshold', type=float, default=0.30)
    parser.add_argument('--confidence-percentile', type=float, default=25,
                        help='Discard this bottom percentage of VGGT confidence scores (default 25)')
    parser.add_argument('--max-images', type=int, default=12, help='Safety limit for local memory use (default 12)')
    parser.add_argument('--video-frames', type=int, default=12,
                        help='Maximum automatically selected video frames (default 12)')
    parser.add_argument('--worker', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not 0 <= args.confidence_percentile < 100 or not 0 <= args.threshold <= 1:
        parser.error('Confidence percentile must be in [0,100); detection threshold in [0,1].')
    if args.max_images < 1:
        parser.error('--max-images must be positive.')
    if args.video_frames < 1 or args.video_frames > args.max_images:
        parser.error('--video-frames must be between 1 and --max-images.')
    output = args.output.resolve()
    if args.worker:
        reconstruct(args, output)
        return
    if not args.predictions and not args.images:
        parser.error('Provide an image folder or --predictions PATH.')
    if output.exists() and any(output.iterdir()):
        parser.error('Output folder is not empty. Choose a new --output folder to preserve previous results.')
    mode = args.preprocess_mode or 'crop'
    previous = None
    if args.predictions:
        manifest_path = args.predictions.resolve().parent / 'input_manifest.json'
        if manifest_path.is_file():
            previous = json.loads(manifest_path.read_text())
            mode = args.preprocess_mode or previous.get('preprocess_mode', 'crop')
    sources = None
    video_selection = None
    if args.images:
        if args.images.is_file() and args.images.suffix.lower() in VIDEO_EXTENSIONS:
            output.mkdir(parents=True, exist_ok=True)
            video_selection = select_video_frames(args.images.resolve(), output / 'selected_video_frames',
                                                   args.video_frames)
            paths = [Path(record['path']) for record in video_selection]
            sources = [f'{args.images.resolve()}#t={record["time_seconds"]:.3f}s'
                       for record in video_selection]
        else:
            paths = source_images(args.images)
            sources = [str(p) for p in paths]
    elif args.predictions:
        if previous is None:
            parser.error('Cached geometry needs original images. Provide an image/folder before --predictions.')
        paths = [Path(p) if Path(p).is_absolute() else manifest_path.parent / p
                 for p in previous['normalized_images']]
        sources = previous.get('sources', [str(p) for p in paths])
    if not paths or not all(p.is_file() for p in paths):
        parser.error('Original images are empty or missing. Provide the correct image/folder.')
    transforms = frame_transforms([original_rgb(p).size for p in paths], mode)
    if not args.predictions and mode in OMEGA_MODES:
        parser.error('VGGT-Omega geometry is made on a GPU; import it with import_omega.py and pass --predictions.')
    if not args.predictions:
        repo = args.vggt_root.resolve()
        python = repo / '.venv/bin/python'
        checkpoint = args.checkpoint or repo / '.cache/torch/hub/checkpoints/model.pt'
        if not python.is_file() or not (repo / 'vggt/models/vggt.py').is_file():
            parser.error('VGGT installation not found. Set --vggt-root to its repository folder.')
        if not checkpoint.is_file():
            parser.error(f'VGGT weights not found: {checkpoint}. Set --checkpoint.')
        if len(paths) > args.max_images:
            parser.error(f'Found {len(paths)} photos. Use 1–{args.max_images}, or increase --max-images explicitly.')
    ensure_local_model_files()
    # Save full-resolution originals for evidence and repeatable cached-geometry runs.
    output.mkdir(parents=True, exist_ok=True)
    normalized = output / 'inputs'
    normalized.mkdir()
    normalized_paths = [normalized / f'{i:04d}.png' for i in range(len(paths))]
    for source, destination in zip(paths, normalized_paths):
        original_rgb(source).save(destination)
    (output / 'input_manifest.json').write_text(json.dumps({
        'sources': sources, 'normalized_images': [str(p) for p in normalized_paths],
        'preprocess_mode': mode, 'transforms': transforms,
        'video': str(args.images.resolve()) if video_selection else None,
        'video_selection': video_selection,
    }, indent=2))
    if not args.predictions:
        command = [str(python), str(Path(__file__).resolve()), '--worker', '--output', str(output),
                   '--vggt-root', str(repo), '--device', args.device]
        if args.checkpoint:
            command += ['--checkpoint', str(args.checkpoint.resolve())]
        subprocess.run(command, check=True)
        prediction_path = output / 'predictions.npz'
    else:
        prediction_path = args.predictions.resolve()
    points, confidence, rgb = load_geometry(prediction_path)
    validate_alignment(normalized_paths, transforms, rgb)
    valid, cutoff = valid_points(points, confidence, args.confidence_percentile)
    for i, transform in enumerate(transforms):
        # Model predictions in padded borders have no corresponding original pixels.
        support = Image.new('L', tuple(transform['original_size']), 255)
        valid[i] &= np.array(apply_frame_transform(support, transform, mask=True)) > 0
    if not valid.any():
        raise ValueError('No valid geometry remains inside the original image regions.')
    frames = output / 'frames'
    frames.mkdir()
    label_ids, colors, frame_objects, all_labels, all_semantic = {}, {}, [], [], []
    for i in range(len(points)):
        print(f'Detecting and segmenting original frame {i + 1}/{len(points)} '
              f'({transforms[i]["original_size"]})...', flush=True)
        image_path = frames / f'frame_{i:04d}.png'
        Image.fromarray(rgb[i]).save(image_path)
        directory = frames / f'frame_{i:04d}'
        subprocess.run([sys.executable, str(ROOT / 'detect_segment.py'), str(normalized_paths[i]),
                        '--prompt', args.prompt, '--threshold', str(args.threshold),
                        '--output', str(directory)], check=True)
        records = json.loads((directory / 'detections.json').read_text())['detections']
        (directory / 'transform.json').write_text(json.dumps(transforms[i], indent=2))
        ids, semantic, objects = fuse_frame(points[i], valid[i], records, directory, label_ids, colors,
                                            transforms[i])
        Image.fromarray(semantic).save(directory / 'semantic.png')
        np.save(directory / 'label_ids.npy', ids)
        all_labels.append(ids[valid[i]])
        all_semantic.append(semantic[valid[i]])
        frame_objects.append({
            'frame': i, 'source': sources[i], 'image': str(normalized_paths[i].relative_to(output)),
            'geometry_image': str(image_path.relative_to(output)),
            'transform': transforms[i], 'detections': str((directory / 'detections.json').relative_to(output)),
            'objects': objects,
        })
    xyz, rgb_flat = points[valid], rgb[valid]
    labels, semantic_flat = np.concatenate(all_labels), np.concatenate(all_semantic)
    legend = [{'id': 0, 'label': 'unlabelled', 'color': [130, 130, 130]}] + [
        {'id': id_, 'label': label, 'color': colors[label]} for label, id_ in label_ids.items()]
    write_ply(output / 'room_rgb.ply', xyz, rgb_flat, labels)
    write_ply(output / 'room_labelled.ply', xyz, semantic_flat, labels)
    write_viewer(output / 'viewer.html', xyz, rgb_flat, semantic_flat, labels, legend)
    (output / 'scene.json').write_text(json.dumps({
        'predictions': str(prediction_path), 'frames': frame_objects, 'labels': legend,
        'recognition_input': 'original-resolution RGB frames, EXIF orientation normalized',
        'units': 'relative VGGT units; metric scale is not calibrated',
        'instances': 'See grounding/instances.json for spatial instance association and source-frame evidence.',
        'confidence_percentile': args.confidence_percentile, 'confidence_cutoff': cutoff,
        'point_count': len(xyz),
    }, indent=2))
    from ground_objects import ground_run
    ground_run(output)
    print(f'Finished. Open {output / "grounding/viewer.html"}', flush=True)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as error:
        print(f'Pipeline error: {error}', file=sys.stderr)
        sys.exit(1)
