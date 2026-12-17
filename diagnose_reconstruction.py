"""Objective quality numbers for a saved VGGT / VGGT-Omega reconstruction.

Instead of judging a point cloud by eye, this reports numbers you can put in the
evaluation chapter and compare between captures, models and settings:

* multi-view depth consistency: points from frame i, projected into frame j,
  compared with frame j's own predicted depth (relative error, robust median)
* depth-head vs point-head agreement (original VGGT only; Omega has no point head)
* flatness of the dominant plane (usually the floor)
* effective image area actually used (padding wasted on portrait video)

Usage:
    .venv/bin/python diagnose_reconstruction.py outputs/proper_class_24frames_fullframe [more runs...]

All distances are relative model units; percentages are scale-free, so runs are comparable.
"""
import argparse
import json
from pathlib import Path

import numpy as np


def camera_center(extrinsic):
    return -extrinsic[:, :3].T @ extrinsic[:, 3]


def unproject(depth, extrinsic, intrinsic):
    """camera-from-world OpenCV extrinsics -> [S,H,W,3] world points."""
    S, H, W = depth.shape
    y, x = np.indices((H, W))
    out = np.empty((S, H, W, 3), np.float32)
    for s in range(S):
        K, E = intrinsic[s], extrinsic[s]
        cam = np.stack(((x - K[0, 2]) / K[0, 0] * depth[s], (y - K[1, 2]) / K[1, 1] * depth[s], depth[s]), -1)
        out[s] = (cam - E[:, 3]) @ E[:, :3]
    return out


def valid_image_area(images):
    """Fraction of pixels that are real image content rather than constant padding."""
    imgs = images.transpose(0, 2, 3, 1)
    flat_rows = np.all(np.ptp(imgs, axis=2) < 1e-4, axis=-1)   # [S,H] rows with no variation
    flat_cols = np.all(np.ptp(imgs, axis=1) < 1e-4, axis=-1)   # [S,W]
    content = (~flat_rows[:, :, None]) & (~flat_cols[:, None, :])
    return float(content.mean())


def multiview_consistency(depth, conf, extrinsic, intrinsic, world, keep, max_pairs=200, rng=None):
    """Median relative depth error when frame i's points are reprojected into frame j.

    Occluded points create large errors, so we use medians and only count points
    whose projected depth is not far behind j's surface (visibility test, 10%)."""
    rng = rng or np.random.default_rng(0)
    S, H, W = depth.shape
    centers = np.array([camera_center(e) for e in extrinsic])
    pairs = [(i, j) for i in range(S) for j in range(S) if i != j]
    rng.shuffle(pairs)
    per_pair, overlaps = [], []
    for i, j in pairs[:max_pairs]:
        m = keep[i]
        idx = np.flatnonzero(m.ravel())
        if len(idx) > 20000:
            idx = rng.choice(idx, 20000, replace=False)
        X = world[i].reshape(-1, 3)[idx]
        E, K = extrinsic[j], intrinsic[j]
        cam = X @ E[:, :3].T + E[:, 3]
        z = cam[:, 2]
        front = z > 1e-6
        u = K[0, 0] * cam[:, 0] / np.where(front, z, 1) + K[0, 2]
        v = K[1, 1] * cam[:, 1] / np.where(front, z, 1) + K[1, 2]
        ui, vi = np.rint(u).astype(int), np.rint(v).astype(int)
        inside = front & (ui >= 0) & (ui < W) & (vi >= 0) & (vi < H)
        if inside.sum() < 500:
            continue
        ui, vi, z = ui[inside], vi[inside], z[inside]
        ok = keep[j][vi, ui]
        dj = depth[j][vi, ui]
        visible = ok & (z < dj * 1.10)          # not hidden behind j's surface
        if visible.sum() < 500:
            continue
        rel = np.abs(z[visible] - dj[visible]) / dj[visible]
        per_pair.append(float(np.median(rel)))
        overlaps.append(float(visible.sum() / len(idx)))
    if not per_pair:
        return None
    per_pair = np.array(per_pair)
    return dict(pairs_evaluated=len(per_pair),
                median_rel_depth_error_pct=round(100 * float(np.median(per_pair)), 2),
                p90_pair_rel_depth_error_pct=round(100 * float(np.percentile(per_pair, 90)), 2),
                median_overlap=round(float(np.median(overlaps)), 3))


def dominant_plane(points, scale, rng, iters=1500):
    best = (0, None, None)
    for _ in range(iters):
        a, b, c = points[rng.choice(len(points), 3, replace=False)]
        n = np.cross(b - a, c - a)
        nn = np.linalg.norm(n)
        if nn < 1e-12:
            continue
        n /= nn
        inl = np.abs((points - a) @ n) < 0.01 * scale
        if inl.sum() > best[0]:
            best = (int(inl.sum()), n, a)
    _, n, a = best
    q = points[np.abs((points - a) @ n) < 0.01 * scale]
    _, _, vt = np.linalg.svd(q - q.mean(0), full_matrices=False)
    res = (q - q.mean(0)) @ vt[2]
    return dict(inlier_fraction=round(len(q) / len(points), 3),
                rms_residual_pct_of_scene=round(100 * float(res.std()) / scale, 3))


def predictions_path(run):
    """predictions.npz of a run; runs made with --predictions point to it from scene.json."""
    run = Path(run)
    if not (run / 'predictions.npz').is_file() and (run / 'scene.json').is_file():
        path = Path(json.loads((run / 'scene.json').read_text())['predictions'])
        return path if path.is_absolute() else run / path
    return run / 'predictions.npz'


def diagnose(run, percentile=50):
    run = Path(run)
    z = np.load(predictions_path(run))
    depth = z['depth'][..., 0] if z['depth'].ndim == 4 else z['depth']
    conf = z['depth_conf']
    extrinsic, intrinsic = z['extrinsic'], z['intrinsic']
    world = z['world_points_from_depth'] if 'world_points_from_depth' in z.files else unproject(depth, extrinsic, intrinsic)
    keep = (conf > np.percentile(conf, percentile)) & np.isfinite(depth) & (depth > 0)
    pts = world[keep]
    scale = float(np.percentile(np.linalg.norm(pts - np.median(pts, 0), axis=1), 90))
    rng = np.random.default_rng(0)
    sample = pts[rng.choice(len(pts), min(200000, len(pts)), replace=False)]
    centers = np.array([camera_center(e) for e in extrinsic])
    report = dict(
        run=str(run),
        frames=int(depth.shape[0]),
        geometry_resolution=list(depth.shape[1:]),
        real_image_area_fraction=round(valid_image_area(z['images']), 3) if 'images' in z.files else None,
        scene_radius_units=round(scale, 4),
        camera_path_length_over_scene_radius=round(float(np.linalg.norm(np.diff(centers, axis=0), axis=1).sum() / scale), 2),
        multiview_consistency=multiview_consistency(depth, conf, extrinsic, intrinsic, world, keep, rng=rng),
        dominant_plane=dominant_plane(sample, scale, rng),
    )
    if 'world_points' in z.files:
        d = np.linalg.norm(z['world_points'][keep] - world[keep], axis=1)
        report['depth_head_vs_point_head_pct'] = dict(median=round(100 * float(np.median(d)) / scale, 2),
                                                       p90=round(100 * float(np.percentile(d, 90)) / scale, 2))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('runs', nargs='+', type=Path)
    parser.add_argument('--confidence-percentile', type=float, default=50)
    parser.add_argument('--json', type=Path, help='Also save all reports to this JSON file')
    args = parser.parse_args()
    reports = []
    for run in args.runs:
        if not predictions_path(run).is_file():
            print(f'skip {run}: no predictions.npz')
            continue
        r = diagnose(run, args.confidence_percentile)
        reports.append(r)
        print(json.dumps(r, indent=2))
    if args.json:
        args.json.write_text(json.dumps(reports, indent=2))


if __name__ == '__main__':
    main()
