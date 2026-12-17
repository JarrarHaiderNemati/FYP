"""Automatic room height from the labelled 3D points: floor plane -> ceiling.

The floor plane is fitted (RANSAC) to points labelled "floor".
Ceiling labels were unreliable in tests (curtain tops and upper walls labelled "ceiling"), so the
height is always a LOWER BOUND: the highest confident points above the floor plane. The rule
engine can then PASS a minimum-height rule but never FAIL it.
"""
import json

import numpy as np


def fit_plane(points, threshold, iterations=300, seed=0):
    rng = np.random.default_rng(seed)
    best, best_count = None, -1
    for _ in range(iterations):
        a, b, c = points[rng.choice(len(points), 3, replace=False)]
        normal = np.cross(b - a, c - a)
        if np.linalg.norm(normal) < 1e-12:
            continue
        normal /= np.linalg.norm(normal)
        count = int((np.abs((points - a) @ normal) < threshold).sum())
        if count > best_count:
            best, best_count = (a, normal), count
    a, normal = best
    inliers = points[np.abs((points - a) @ normal) < threshold]
    centre = inliers.mean(0)
    _, _, vt = np.linalg.svd(inliers - centre, full_matrices=False)
    return centre, vt[2], len(inliers) / len(points)


def labelled_points(data, names):
    run = data['run']
    ids_path, info_path = run / 'grounding/instance_ids.npy', run / 'grounding/instances.json'
    if not ids_path.is_file() or not info_path.is_file():
        return np.zeros((0, 3)), []
    instances = json.loads(info_path.read_text())['instances']
    wanted = [i['id'] for i in instances if i['label'] in names]
    ids = np.load(ids_path, allow_pickle=False)
    mask = np.isin(ids, wanted) & data['valid']
    frames = sorted({int(f) for f in np.nonzero(mask.any(axis=(1, 2)))[0]})
    return data['points'][mask], frames


def room_height(data, metres_per_unit=None, min_points=2000):
    rng = np.random.default_rng(0)
    floor, floor_frames = labelled_points(data, {'floor'})
    if len(floor) < min_points:
        return dict(name='room height (automatic)', kind='distance', status='NOT ASSESSABLE', value=None, unit='m',
                    reason='Too little floor was detected to fit the floor plane.')
    everything = data['points'][data['valid']]
    scale = float(np.percentile(np.linalg.norm(everything - np.median(everything, 0), axis=1), 90))
    sample = floor[rng.choice(len(floor), min(len(floor), 40000), replace=False)]
    centre, normal, inlier_fraction = fit_plane(sample, .01 * scale)
    if np.median((everything - centre) @ normal) < 0:
        normal = -normal                      # point "up", towards the rest of the room
    # Ceiling labels proved unreliable (curtain tops, upper walls), so the height is always reported as
    # a LOWER BOUND: the 97th percentile of confident points above the floor plane.
    raw = float(np.percentile((everything - centre) @ normal, 97))
    result = dict(name='room height (automatic)', kind='distance', unit='m', floor_inlier_fraction=round(inlier_fraction, 3),
                  endpoints=[dict(frame=f, source=data['scene']['frames'][f]['source']) for f in floor_frames[:3]])
    result.update(length_relative=raw, bound='lower',
                  method='floor plane to the highest confident points (97th percentile): the room is at least this high')
    if metres_per_unit:
        result.update(status='ESTIMATED', value=raw * metres_per_unit)
    else:
        result.update(status='NOT ASSESSABLE', value=None, reason='A known physical reference is required.')
    return result


STRUCTURE = {'floor', 'wall', 'ceiling'}


def up_direction(data, min_points=2000):
    """Unit normal of the fitted floor plane, pointing into the room (None if too little floor)."""
    floor, _ = labelled_points(data, {'floor'})
    if len(floor) < min_points:
        return None
    rng = np.random.default_rng(0)
    everything = data['points'][data['valid']]
    scale = float(np.percentile(np.linalg.norm(everything - np.median(everything, 0), axis=1), 90))
    sample = floor[rng.choice(len(floor), min(len(floor), 40000), replace=False)]
    centre, normal, _ = fit_plane(sample, .01 * scale)
    return normal if np.median((everything - centre) @ normal) >= 0 else -normal


def object_sizes(data, metres_per_unit=None, min_pixels=500, trim=1):
    """Approximate size of every detected object: a box aligned with the floor around its 3D points.

    Height is measured along the floor normal; width and depth along the two main horizontal
    directions of the points (PCA). The 1st-99th percentiles are used so stray points do not
    inflate the box. Objects seen in only one view, or with few points, are flagged as less reliable.
    """
    run = data['run']
    ids_path, info_path = run / 'grounding/instance_ids.npy', run / 'grounding/instances.json'
    if not ids_path.is_file() or not info_path.is_file():
        return []
    instances = json.loads(info_path.read_text())['instances']
    ids = np.load(ids_path, allow_pickle=False)
    up = up_direction(data)
    if up is None:
        up = np.array([0.0, 1.0, 0.0])
        if np.median(data['points'][data['valid']] @ up) < 0:
            up = -up
    helper = np.array([1.0, 0, 0]) if abs(up[0]) < .9 else np.array([0, 0, 1.0])
    e1 = np.cross(up, helper); e1 /= np.linalg.norm(e1)
    e2 = np.cross(up, e1)
    rows = []
    for inst in instances:
        if inst['label'] in STRUCTURE:
            continue
        mask = (ids == inst['id']) & data['valid']
        pixels = int(mask.sum())
        if pixels < min_pixels:
            continue
        pts = data['points'][mask]
        pts = pts - np.median(pts, 0)
        h = pts @ up
        flat = np.stack([pts @ e1, pts @ e2], 1)
        _, _, vt = np.linalg.svd(flat - flat.mean(0), full_matrices=False)
        a, b = flat @ vt[0], flat @ vt[1]
        span = lambda v: float(np.percentile(v, 100 - trim) - np.percentile(v, trim))
        size = dict(width=span(a), depth=span(b), height=span(h))
        views = int(mask.any(axis=(1, 2)).sum())
        row = dict(id=inst['id'], label=inst['label'], views=views, pixels=pixels,
                   reliability='multi-view' if views >= 2 else 'single view (less reliable)',
                   **{f'{k}_relative': v for k, v in size.items()})
        if metres_per_unit:
            row.update({f'{k}_m': v * metres_per_unit for k, v in size.items()})
        rows.append(row)
    return sorted(rows, key=lambda r: (r['label'], -r['pixels']))
