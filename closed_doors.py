"""Automatic width and height of CLOSED doors (single or double leaf).

The opening estimator in automatic_doorways.py refuses door leaves because a leaf is
not a clear passage. A closed door's leaf set is still a useful, checkable dimension:
the visible leaf width (both leaves for a double door) and leaf height.

Method per frame:
1. Leaf masks: detections whose label contains 'door' but not 'doorway' (the
   'doorway' masks usually include the frame and transom glass). Horizontally adjacent
   leaves with matching vertical extent are joined into one door set.
2. Door plane: robust plane fit to confident 3D points well inside the mask.
3. Edges: mask boundaries from the ORIGINAL-resolution mask (sub-pixel in geometry
   coordinates), cast as camera rays onto the door plane. This avoids the depth
   smearing that VGGT produces exactly at object boundaries.
4. Width = separation of the fitted left/right 3D edge lines; height = separation of
   the top/bottom lines. Straightness, parallelism, squareness and aspect ratio gates
   return NOT ASSESSABLE instead of guessing.
Across views, sets with the same leaf count must agree within 10% before a median
is reported. Values are in relative units until one physical calibration is applied.
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image

from integrate_3d import apply_frame_transform

MAX_VIEW_DISAGREEMENT = .10


def is_leaf_label(label):
    """'door', 'door door', 'door door frame' are leaves; 'door frame' or anything with 'doorway' is not."""
    label = ' '.join(label.lower().strip(' .').split())
    if 'doorway' in label:
        return False
    return 'door' in label.replace('door frame', '').split()


def reject(reason, **details):
    return dict(status='NOT ASSESSABLE', reason=reason, **details)


def original_to_geometry(transform):
    """Return f(x, y) mapping continuous original pixel coords to geometry coords."""
    ow, oh = transform['original_size']
    rw, rh = transform['resized_size']
    cx, cy = transform['crop_xyxy'][:2]
    pl, pt = transform['padding_ltrb'][:2]
    sx, sy = rw / ow, rh / oh
    return lambda x, y: ((np.asarray(x) + .5) * sx - .5 - cx + pl, (np.asarray(y) + .5) * sy - .5 - cy + pt)


def join_leaves(boxes, image_width):
    """Group leaf boxes [x0,y0,x1,y1] that sit side by side with matching heights."""
    order = sorted(range(len(boxes)), key=lambda i: boxes[i][0])
    groups = []
    for i in order:
        x0, y0, x1, y1 = boxes[i]
        if groups:
            g = groups[-1]
            gx1 = max(boxes[j][2] for j in g)
            gy0 = min(boxes[j][1] for j in g)
            gy1 = max(boxes[j][3] for j in g)
            overlap = min(y1, gy1) - max(y0, gy0)
            if (x0 - gx1) < .03 * image_width and overlap > .8 * max(y1 - y0, gy1 - gy0) and len(g) < 2:
                g.append(i)
                continue
        groups.append([i])
    return groups


def fit_plane(points):
    center = np.median(points, axis=0)
    for _ in range(3):
        _, _, axes = np.linalg.svd(points - center, full_matrices=False)
        normal = axes[-1]
        residual = np.abs((points - center) @ normal)
        keep = residual <= max(3 * np.median(residual), 1e-12)
        if keep.sum() < 50:
            break
        points = points[keep]
        center = points.mean(axis=0)
    _, _, axes = np.linalg.svd(points - center, full_matrices=False)
    normal = axes[-1]
    return center, normal, np.abs((points - center) @ normal)


def rays_to_plane(u, v, extrinsic, intrinsic, center, normal):
    """Intersect camera rays through geometry pixels (u, v) with a plane."""
    R, t = extrinsic[:, :3], extrinsic[:, 3]
    origin = -R.T @ t
    directions = np.stack([(u - intrinsic[0, 2]) / intrinsic[0, 0],
                           (v - intrinsic[1, 2]) / intrinsic[1, 1], np.ones_like(u)], axis=-1) @ R
    denominator = directions @ normal
    s = ((center - origin) @ normal) / np.where(np.abs(denominator) < 1e-12, np.nan, denominator)
    return origin + s[:, None] * directions


def fit_line(points):
    center = np.median(points, axis=0)
    _, _, axes = np.linalg.svd(points - center, full_matrices=False)
    direction = axes[0]
    return center, direction, np.linalg.norm(np.cross(points - center, direction), axis=1)


def line_separation(a_points, b_points):
    """Perpendicular separation of two roughly parallel 3D lines, plus diagnostics."""
    ac, ad, ar = fit_line(a_points)
    bc, bd, br = fit_line(b_points)
    angle = float(np.degrees(np.arccos(np.clip(abs(ad @ bd), 0, 1))))
    if ad @ bd < 0:
        bd = -bd
    direction = (ad + bd) / np.linalg.norm(ad + bd)
    delta = bc - ac
    separation = float(np.linalg.norm(delta - (delta @ direction) * direction))
    straightness = float(max(np.percentile(ar, 90), np.percentile(br, 90)))
    return separation, direction, angle, straightness, (ac, bc)


def straight_inliers(position, coordinate, size):
    """Robust 2D line fit; returns the inlier mask (small bumps from frame pieces are dropped)."""
    tolerance = max(1.5, .01 * size)
    keep = np.ones(len(position), bool)
    for step in range(5):
        if keep.sum() < 10:
            break
        coefficients = np.polyfit(coordinate[keep], position[keep], 1)
        residual = np.abs(position - np.polyval(coefficients, coordinate))
        # Loose passes find the dominant line; the last pass applies the fixed tolerance.
        limit = tolerance if step == 4 else max(tolerance, 2.5 * np.median(residual[keep]))
        keep = residual <= limit
    return keep


def measure_door_set(original_mask, transform, xyz, valid, extrinsic, intrinsic):
    """Measure one joined leaf mask (original resolution). Returns a result dict."""
    ys, xs = np.nonzero(original_mask)
    if len(xs) < 2000:
        return reject('Door mask is too small.')
    to_geo = original_to_geometry(transform)
    oh, ow = original_mask.shape
    top, bottom, left, right = ys.min(), ys.max(), xs.min(), xs.max()
    if left <= 2 or top <= 2 or right >= ow - 3 or bottom >= oh - 3:
        return reject('Door touches the image boundary; all four edges must be visible.')
    # Crop mode can remove rows/columns: every edge must survive the transform.
    gx0, gy0 = to_geo(left, top)
    gx1, gy1 = to_geo(right, bottom)
    gh, gw = valid.shape
    pl, pt, pr, pb = transform['padding_ltrb']
    if gx0 < pl + 1 or gy0 < pt + 1 or gx1 > gw - pr - 2 or gy1 > gh - pb - 2:
        return reject('Part of the door was cropped out of the reconstruction image.')
    height_px, width_px = bottom - top + 1, right - left + 1
    # Interior points for the plane: shrink the mask by 12% on each side.
    geometry_mask = np.array(apply_frame_transform(Image.fromarray(original_mask.astype(np.uint8) * 255),
                                                   transform, mask=True)) > 0
    yy, xx = np.nonzero(geometry_mask & valid)
    gy_lo, gy_hi = np.percentile(yy, [12, 88]) if len(yy) else (0, 0)
    gx_lo, gx_hi = np.percentile(xx, [12, 88]) if len(xx) else (0, 0)
    inner = (yy >= gy_lo) & (yy <= gy_hi) & (xx >= gx_lo) & (xx <= gx_hi)
    if inner.sum() < 300:
        return reject('Too few confident 3D points on the door surface.')
    center, normal, plane_residual = fit_plane(xyz[yy[inner], xx[inner]])
    # Boundaries in the original mask (pixel edges, i.e. +/- 0.5).
    rows = np.arange(top + int(.15 * height_px), top + int(.85 * height_px), 2)
    cols = np.arange(left + int(.15 * width_px), left + int(.85 * width_px), 2)
    lefts, rights, row_keep = [], [], []
    for y in rows:
        idx = np.flatnonzero(original_mask[y])
        if len(idx) > .5 * width_px:
            lefts.append(idx[0] - .5)
            rights.append(idx[-1] + .5)
            row_keep.append(y)
    tops, bottoms, col_keep = [], [], []
    for x in cols:
        idx = np.flatnonzero(original_mask[:, x])
        if len(idx) > .5 * height_px:
            tops.append(idx[0] - .5)
            bottoms.append(idx[-1] + .5)
            col_keep.append(x)
    if len(row_keep) < 20 or len(col_keep) < 20:
        return reject('Door outline is fragmented; edges could not be traced.')
    row_keep, col_keep = np.array(row_keep), np.array(col_keep)
    lefts, rights, tops, bottoms = map(np.array, (lefts, rights, tops, bottoms))
    traced = dict(left=(lefts, row_keep, width_px), right=(rights, row_keep, width_px),
                  top=(tops, col_keep, height_px), bottom=(bottoms, col_keep, height_px))
    inliers = {}
    for name, (position, coordinate, size) in traced.items():
        inliers[name] = straight_inliers(position, coordinate, size)
        if inliers[name].mean() < .7:
            return reject(f'The {name} door edge is not straight in the image (occlusion or poor mask).')
    edges = {}
    for name, (position, coordinate, _) in traced.items():
        keep = inliers[name]
        u, v = (to_geo(position[keep], coordinate[keep]) if name in ('left', 'right')
                else to_geo(coordinate[keep], position[keep]))
        edges[name] = rays_to_plane(np.asarray(u, float), np.asarray(v, float), extrinsic, intrinsic, center, normal)
        if not np.isfinite(edges[name]).all():
            return reject('Camera rays are parallel to the door plane; view is too oblique.')
    width, vertical, angle_w, straight_w, (lc, rc) = line_separation(edges['left'], edges['right'])
    height, horizontal, angle_h, straight_h, (tc, bc) = line_separation(edges['top'], edges['bottom'])
    if width <= 0 or height <= 0:
        return reject('Degenerate door geometry.')
    squareness = float(abs(90 - np.degrees(np.arccos(np.clip(abs(vertical @ horizontal), 0, 1)))))
    checks = dict(edge_inlier_fraction=float(min(k.mean() for k in inliers.values())),
                  parallel_vertical_degrees=angle_w, parallel_horizontal_degrees=angle_h,
                  corner_squareness_degrees=squareness,
                  plane_residual_fraction=float(np.percentile(plane_residual, 90) / width),
                  edge_straightness_fraction=float(max(straight_w / height, straight_h / width)))
    if angle_w > 5 or angle_h > 5:
        return reject('Opposite door edges are not parallel in 3D.', **checks)
    if squareness > 6:
        return reject('Door corners are not square in 3D; reconstruction or mask is distorted.', **checks)
    if checks['plane_residual_fraction'] > .03:
        return reject('Door surface is not planar; it may be open or occluded.', **checks)
    if not .25 < width / height < 1.3:
        return reject('Width/height ratio is not that of a door.', **checks)
    # Overlay evidence in geometry pixels: [y, left_x, right_x] rows like the opening tool.
    lu, lv = to_geo(lefts, row_keep)
    ru, _ = to_geo(rights, row_keep)
    tu, tv = to_geo(col_keep, tops)
    _, bv = to_geo(col_keep, bottoms)
    door_center = (lc + rc) / 2
    door_center = door_center + ((tc + bc) / 2 - door_center) @ vertical * vertical
    return dict(status='CANDIDATE', width_relative=width, height_relative=height,
                center_relative=door_center.tolist(),
                reason='Geometric gates passed; review whether the outline follows the leaves or the outer frame.',
                edge_pixels=[[float(a), float(b), float(c)] for a, b, c in zip(lv, lu, ru)],
                top_bottom_pixels=[[float(a), float(b), float(c)] for a, b, c in zip(tu, tv, bv)],
                bound='upper',
                measure=('outer outline of the segmented dark door region, cast onto the fitted door plane. '
                         'SAM includes a same-coloured jamb/frame, so this is an UPPER BOUND on the leaf size '
                         '(on the test door: 1.94 m outline vs 1.75 m taped leaves). Leaf-edge detection inside '
                         'the outline was tried and was not reliable, so rules treat this value as a bound.'),
                **checks)


def load_cameras(data):
    path = Path(data['scene']['predictions'])
    path = path if path.is_absolute() else data['run'] / path
    with np.load(path, allow_pickle=False) as archive:
        if 'extrinsic' not in archive or 'intrinsic' not in archive:
            return None, None
        return archive['extrinsic'], archive['intrinsic']


def find_closed_doors(data):
    run = data['run']
    extrinsic, intrinsic = load_cameras(data)
    observations = []
    for i, frame in enumerate(data['scene']['frames']):
        if 'detections' not in frame:
            continue
        detection_path = run / frame['detections']
        records = json.loads(detection_path.read_text())['detections']
        leaves = [(k, r) for k, r in enumerate(records) if is_leaf_label(r['label'])
                  and r['confidence'] >= .3 and r.get('mask_score', 1) >= .8]
        if not leaves:
            continue
        width = frame['transform']['original_size'][0]
        groups = join_leaves([r['box_xyxy'] for _, r in leaves], width)
        for group in groups:
            members = [leaves[j] for j in group]
            union = None
            for _, record in members:
                with Image.open(detection_path.parent / record['mask']) as image:
                    m = np.array(image.convert('L')) > 0
                union = m if union is None else union | m
            item = dict(frame=i, detection_indices=[k for k, _ in members], leaves=len(members),
                        labels=[r['label'] for _, r in members], source=frame['source'], image=frame['image'],
                        confidence=float(min(r['confidence'] for _, r in members)),
                        masks=[str((detection_path.parent / r['mask']).relative_to(run)) for _, r in members])
            if extrinsic is None:
                item.update(reject('Camera poses are unavailable for ray casting.'))
            else:
                item.update(measure_door_set(union, frame['transform'], data['points'][i], data['valid'][i],
                                             extrinsic[i], intrinsic[i]))
            observations.append(item)
    results = []
    for leaves in sorted({o['leaves'] for o in observations}):
        kind = 'double door' if leaves == 2 else 'single door leaf'
        views = [o for o in observations if o['leaves'] == leaves]
        good = [v for v in views if v['status'] == 'CANDIDATE']
        # Cluster candidate views by 3D position: different doors (or a mislabelled
        # object) must not be averaged together.
        clusters = []
        for view in sorted(good, key=lambda v: -v['width_relative']):
            c = np.array(view['center_relative'])
            for cluster in clusters:
                ref = cluster[0]
                if (np.linalg.norm(c - np.array(ref['center_relative'])) < .5 * ref['width_relative']
                        and abs(view['height_relative'] / ref['height_relative'] - 1) < .25):
                    cluster.append(view)
                    break
            else:
                clusters.append([view])
        rejected = [v for v in views if v['status'] != 'CANDIDATE']
        if not clusters:
            results.append(dict(id=f'closed_{kind.replace(" ", "_")}', name=f'Closed {kind}', kind='closed door',
                                leaves=leaves, observations=views, status='NOT ASSESSABLE', width_relative=None,
                                height_relative=None, reason=views[0]['reason']))
            continue
        clusters.sort(key=len, reverse=True)
        for n, cluster in enumerate(clusters, 1):
            w = np.array([v['width_relative'] for v in cluster])
            h = np.array([v['height_relative'] for v in cluster])
            agree = (np.abs(w / np.median(w) - 1) <= MAX_VIEW_DISAGREEMENT / 2) & \
                    (np.abs(h / np.median(h) - 1) <= MAX_VIEW_DISAGREEMENT / 2)
            result = dict(id=f'closed_{kind.replace(" ", "_")}_{n}', name=f'Closed {kind} {n}', kind='closed door',
                          leaves=leaves, observations=cluster + (rejected if n == 1 else []),
                          status='NOT ASSESSABLE', width_relative=None, height_relative=None)
            if agree.sum() >= max(1, len(cluster) // 2 + 1) or len(cluster) == 1:
                result.update(status='CANDIDATE', width_relative=float(np.median(w[agree])),
                              height_relative=float(np.median(h[agree])), consistent_views=int(agree.sum()),
                              views_considered=len(cluster), single_view=int(agree.sum()) == 1,
                              cross_view_relative_spread=float(max(np.ptp(w[agree]) / np.median(w[agree]),
                                                                   np.ptp(h[agree]) / np.median(h[agree]))),
                              reason='Review the traced outline. Metric size requires one scene calibration.')
            else:
                result['reason'] = 'Views of this door disagree by more than 10%; no size accepted.'
            results.append(result)
    return results
