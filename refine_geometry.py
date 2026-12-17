"""Filter a cached reconstruction using agreement between views, then fuse voxels.

This does not change camera poses, rerun models, fill holes, or establish metric scale.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from integrate_3d import apply_frame_transform, load_geometry, valid_points, write_ply, write_viewer


def support_counts(frame, xyz, pixels, points, depth, extrinsic, intrinsic, valid,
                   neighbours=4, depth_tolerance=.04, pixel_tolerance=3.):
    """Count other views agreeing in depth and round-trip source pixel position.

    Projected points outside image support, behind cameras, or at invalid target
    pixels provide no evidence. Occluded points are not counted as agreements.
    A view can contribute at most one vote; the source view never contributes.
    """
    votes = np.zeros(len(xyz), dtype=np.uint16)
    if not len(xyz):
        return votes
    _, height, width = depth.shape
    source_e, source_k = extrinsic[frame], intrinsic[frame]
    for target in range(max(0, frame - neighbours), min(len(depth), frame + neighbours + 1)):
        if target == frame:
            continue
        e, k = extrinsic[target], intrinsic[target]
        camera = xyz @ e[:, :3].T + e[:, 3]
        projected = camera @ k.T
        z = camera[:, 2]
        visible = np.isfinite(projected).all(1) & (z > 1e-8)
        uv = np.zeros((len(xyz), 2))
        np.divide(projected[:, :2], projected[:, 2:3], out=uv, where=visible[:, None])
        # Bound floating-point coordinates before converting to integer indices.
        visible &= (uv[:, 0] >= 0) & (uv[:, 0] <= width - 1)
        visible &= (uv[:, 1] >= 0) & (uv[:, 1] <= height - 1)
        indices = np.flatnonzero(visible)
        x, y = np.rint(uv[indices]).astype(np.int64).T
        usable = valid[target, y, x]
        indices, x, y = indices[usable], x[usable], y[usable]
        observed = depth[target, y, x]
        agrees = np.abs(z[indices] - observed) <= depth_tolerance * np.maximum(z[indices], observed)
        indices, x, y = indices[agrees], x[agrees], y[agrees]
        # Back-project the target's own surface into the source image. This rejects
        # matches that have similar depth but refer to a different source pixel.
        back_camera = points[target, y, x] @ source_e[:, :3].T + source_e[:, 3]
        back = back_camera @ source_k.T
        positive = np.isfinite(back).all(1) & (back_camera[:, 2] > 1e-8)
        indices, back = indices[positive], back[positive]
        back_uv = back[:, :2] / back[:, 2:3]
        error = np.linalg.norm(back_uv - pixels[indices], axis=1)
        votes[indices[error <= pixel_tolerance]] += 1
    return votes


def fuse_voxels(xyz, rgb, labels, confidence, size):
    """Average positions/colours by confidence; keep the strongest sample's label."""
    if not np.isfinite(size) or size <= 0:
        raise ValueError('Voxel size must be finite and positive.')
    if not len(xyz):
        raise ValueError('No supported points remain; inspect the input or loosen filtering.')
    keys = np.floor(xyz / size).astype(np.int64)
    _, inverse = np.unique(keys, axis=0, return_inverse=True)
    weight = np.asarray(confidence, dtype=np.float64)
    total = np.bincount(inverse, weights=weight)
    out_xyz = np.column_stack([np.bincount(inverse, weights=xyz[:, j] * weight) / total
                               for j in range(3)])
    out_rgb = np.rint(np.column_stack([np.bincount(inverse, weights=rgb[:, j] * weight) / total
                                       for j in range(3)])).clip(0, 255).astype(np.uint8)
    best = np.full(len(total), -1, dtype=np.int64)
    # Highest-confidence sample wins each voxel (stable ordering resolves ties).
    order = np.argsort(weight, kind='stable')
    np.maximum.at(best, inverse[order], np.arange(len(order)))
    return out_xyz, out_rgb, labels[order[best]]


def refine(run, output, min_support=2, neighbours=4, depth_tolerance=.04,
           pixel_tolerance=3., stride=2, voxel_size=None):
    run, output = Path(run).resolve(), Path(output).resolve()
    if output.exists():
        raise ValueError('Output already exists; choose a new folder to preserve results.')
    if min_support < 1 or neighbours < 1 or stride < 1 or not 0 < depth_tolerance < 1 or pixel_tolerance <= 0:
        raise ValueError('Invalid filter settings.')
    scene = json.loads((run / 'scene.json').read_text())
    prediction = Path(scene['predictions'])
    if not prediction.is_absolute():
        prediction = run / prediction
    points, confidence, rgb = load_geometry(prediction)
    with np.load(prediction, allow_pickle=False) as data:
        depth = data['depth'][..., 0]
        extrinsic, intrinsic = data['extrinsic'], data['intrinsic']
    if len(depth) <= min_support:
        raise ValueError('Not enough other views for the required support count.')
    valid, _ = valid_points(points, confidence, scene['confidence_percentile'])
    valid &= np.isfinite(depth) & (depth > 0)
    for i, record in enumerate(scene['frames']):
        transform = record['transform']
        support = Image.new('L', tuple(transform['original_size']), 255)
        valid[i] &= np.array(apply_frame_transform(support, transform, mask=True)) > 0
    sampled = np.zeros(valid.shape[1:], bool)
    sampled[::stride, ::stride] = True
    collected, colours, identities, weights, reports = [], [], [], [], []
    for i, record in enumerate(scene['frames']):
        y, x = np.nonzero(valid[i] & sampled)
        xyz = points[i, y, x]
        votes = support_counts(i, xyz, np.column_stack((x, y)), points, depth,
                               extrinsic, intrinsic, valid, neighbours,
                               depth_tolerance, pixel_tolerance)
        keep = votes >= min_support
        labels = np.load(run / 'frames' / f'frame_{i:04d}' / 'label_ids.npy')
        collected.append(xyz[keep])
        colours.append(rgb[i, y[keep], x[keep]])
        identities.append(labels[y[keep], x[keep]])
        weights.append(confidence[i, y[keep], x[keep]])
        reports.append(dict(frame=i, candidates=len(xyz), supported=int(keep.sum())))
        print(f'View {i + 1}/{len(depth)}: {keep.sum():,}/{len(xyz):,} points supported', flush=True)
    xyz, color, ids, conf = map(np.concatenate, (collected, colours, identities, weights))
    if not len(xyz):
        raise ValueError('No points passed cross-view checks. Original reconstruction preserved.')
    extent = np.percentile(xyz, 95, axis=0) - np.percentile(xyz, 5, axis=0)
    size = voxel_size if voxel_size is not None else float(np.linalg.norm(extent) / 600)
    fused, fused_rgb, fused_ids = fuse_voxels(xyz, color, ids, conf, size)
    legend = scene['labels']
    palette = {item['id']: item['color'] for item in legend}
    semantic = np.asarray([palette[int(value)] for value in fused_ids], np.uint8)
    output.mkdir(parents=True)
    write_ply(output / 'room_cleaned.ply', fused, fused_rgb, fused_ids)
    write_viewer(output / 'viewer.html', fused, fused_rgb, semantic, fused_ids, legend)
    report = dict(source=str(run), source_valid_points=int(valid.sum()),
                  sampled_candidates=sum(item['candidates'] for item in reports),
                  supported_points=len(xyz), fused_points=len(fused), min_other_view_support=min_support,
                  neighbouring_views_each_side=neighbours, relative_depth_tolerance=depth_tolerance,
                  round_trip_pixel_tolerance=pixel_tolerance, stride=stride, voxel_size=size,
                  units=scene['units'], frames=reports,
                  limitations='Filtering and local averaging only; camera poses and predicted shapes '
                  'are unchanged. Surfaces visible in too few views are removed. Correlated prediction '
                  'errors can survive. Category labels are inherited, not re-detected. No holes are filled.')
    (output / 'report.json').write_text(json.dumps(report, indent=2))
    print(f'Finished: {len(fused):,} fused points. Open {output / "viewer.html"}', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--min-support', type=int, default=2)
    parser.add_argument('--neighbours', type=int, default=4)
    parser.add_argument('--depth-tolerance', type=float, default=.04)
    parser.add_argument('--pixel-tolerance', type=float, default=3.)
    parser.add_argument('--stride', type=int, default=2)
    parser.add_argument('--voxel-size', type=float)
    args = parser.parse_args()
    refine(args.run, args.output, args.min_support, args.neighbours,
           args.depth_tolerance, args.pixel_tolerance, args.stride, args.voxel_size)
