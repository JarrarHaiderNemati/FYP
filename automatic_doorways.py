"""Conservative doorway-width candidates from aligned masks and visible 3D jamb edges.

A mask labelled 'door' may be a leaf, not an opening, so it is never measured as
clear opening width. Accepted doorway/frame masks still require human edge review.
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from integrate_3d import apply_frame_transform

SUPPORTED_LABELS = {'doorway', 'door frame'}


def fit_line(points):
    center = np.median(points, axis=0)
    _, _, axes = np.linalg.svd(points - center, full_matrices=False)
    direction = axes[0]
    residual = np.linalg.norm(np.cross(points - center, direction), axis=1)
    return center, direction, residual


def estimate_opening(mask, xyz, valid, camera_center=None, padding=(0, 0, 0, 0)):
    """Return relative perpendicular jamb separation, with explicit refusal gates."""
    def reject(reason, **details):
        return dict(status='NOT ASSESSABLE', reason=reason, **details)
    ys, xs = np.nonzero(mask)
    if len(xs) < 100:
        return reject('Mask is too small to resolve opening edges.')
    top, bottom, left, right = int(ys.min()), int(ys.max()), int(xs.min()), int(xs.max())
    height, width = bottom - top + 1, right - left + 1
    if height < 50 or width < 25:
        return reject('Opening is too small in the reconstruction image.')
    # A crop/padding boundary cannot serve as an observed doorway edge.
    pl, pt, pr, pb = padding
    if (left <= pl + 2 or right >= mask.shape[1] - pr - 3
            or top <= pt + 2 or bottom >= mask.shape[0] - pb - 3):
        return reject('Opening touches an image boundary; complete edges are not visible.')
    rows = []
    modes = []
    for y in range(top + int(.15 * height), top + int(.85 * height)):
        indices = np.flatnonzero(mask[y])
        if len(indices) < 4:
            continue
        splits = np.split(indices, np.flatnonzero(np.diff(indices) > 1) + 1)
        if len(splits) == 2 and min(map(len, splits)) >= 2:
            # Frame ring: use its inner aperture-facing pixels.
            a, b = int(splits[0][-1]), int(splits[1][0])
            mode = 'inner frame edges'
        elif len(splits) == 1:
            # Filled opening: sample immediately outside its silhouette, on jambs.
            a, b = int(indices[0]) - 1, int(indices[-1]) + 1
            mode = 'outer rim of filled doorway mask'
        else:
            continue
        if b - a < 25 or a < 1 or b >= mask.shape[1] - 1:
            continue
        if valid[y, a] and valid[y, b]:
            rows.append((y, a, b))
            modes.append(mode)
    if len(rows) < 20:
        return reject('Insufficient valid paired jamb pixels; depth may be missing or occluded.')
    # Do not silently mix frame inner edges with outer-silhouette measurements.
    mode = max(set(modes), key=modes.count)
    rows = np.asarray([r for r, m in zip(rows, modes) if m == mode])
    if len(rows) < 20 or np.ptp(rows[:, 0]) < .45 * height:
        return reject('Paired edges do not cover enough of the visible doorway height.')
    y, lx, rx = rows.T
    for edge in (lx, rx):
        coefficients = np.polyfit(y, edge, 1)
        residual = np.abs(edge - np.polyval(coefficients, y))
        if np.percentile(residual, 90) > max(2, .025 * width):
            return reject('Mask edges are irregular; a clear rectangular opening was not found.')
    lpoints, rpoints = xyz[y, lx], xyz[y, rx]
    lc, ld, lr = fit_line(lpoints)
    rc, rd, rr = fit_line(rpoints)
    # Robustly discard sparse geometric outliers, then refit both lines.
    keep = (lr <= max(np.median(lr) * 4, 1e-8)) & (rr <= max(np.median(rr) * 4, 1e-8))
    if keep.sum() < 20 or np.ptp(y[keep]) < .45 * height:
        return reject('Too few consistent 3D jamb samples remain.')
    rows, lpoints, rpoints = rows[keep], lpoints[keep], rpoints[keep]
    lc, ld, lr = fit_line(lpoints)
    rc, rd, rr = fit_line(rpoints)
    parallel_degrees = float(np.degrees(np.arccos(np.clip(abs(np.dot(ld, rd)), 0, 1))))
    if parallel_degrees > 8:
        return reject('The two 3D edges are not sufficiently parallel.', parallel_degrees=parallel_degrees)
    if np.dot(ld, rd) < 0:
        rd = -rd
    direction = ld + rd
    direction /= np.linalg.norm(direction)
    delta = rc - lc
    separation = delta - np.dot(delta, direction) * direction
    opening_width = float(np.linalg.norm(separation))
    if not np.isfinite(opening_width) or opening_width <= 1e-9:
        return reject('Degenerate opening geometry.')
    straightness = float(max(np.percentile(lr, 90), np.percentile(rr, 90)) / opening_width)
    if straightness > .025:
        return reject('Depth edges are not straight enough for a stable estimate.', straightness=straightness)
    heights = [float(np.ptp(p @ direction)) for p in (lpoints, rpoints)]
    # Tall doorway geometry, rather than a wide tabletop/window-like rectangle.
    visible_height = min(heights) / .7
    if not .18 < opening_width / max(visible_height, 1e-9) < .9:
        return reject('3D aspect ratio is inconsistent with a fully visible tall doorway.')
    widths = np.linalg.norm((rpoints - lpoints) - np.outer((rpoints - lpoints) @ direction, direction), axis=1)
    relative_spread = float((np.percentile(widths, 90) - np.percentile(widths, 10)) / opening_width)
    if relative_spread > .08:
        return reject('Width varies too much across sampled heights.', relative_spread=relative_spread)
    # A pair of skew lines can be parallel-looking in projection: test coplanarity.
    all_points = np.concatenate([lpoints, rpoints])
    _, _, axes = np.linalg.svd(all_points - np.median(all_points, axis=0), full_matrices=False)
    plane_residual = float(np.percentile(np.abs((all_points - np.median(all_points, axis=0)) @ axes[-1]), 90) / opening_width)
    if plane_residual > .025:
        return reject('Edges do not form a consistent doorway plane.', plane_residual=plane_residual)
    if camera_center is None:
        return reject('Camera pose is unavailable; cannot check whether geometry lies behind an open aperture.')
    plane_center = np.median(all_points, axis=0)
    normal = axes[-1]
    if np.dot(plane_center - camera_center, normal) < 0:
        normal = -normal
    interior = []
    for y, a, b in rows:
        lo, hi = int(a + .25 * (b-a)), int(a + .75 * (b-a))
        interior.extend(xyz[y, lo:hi][valid[y, lo:hi]])
    if len(interior) < 50:
        return reject('Insufficient depth inside the opening to distinguish an aperture from a door leaf.')
    behind = (np.asarray(interior) - plane_center) @ normal
    behind_fraction = float(np.mean(behind > .08 * opening_width))
    if behind_fraction < .7:
        return reject('Interior does not show enough geometry behind the jamb plane; door may be closed or obstructed.', behind_fraction=behind_fraction)
    origin = (lc + rc) / 2
    a = lc + np.dot(origin - lc, direction) * direction
    b = rc + np.dot(origin - rc, direction) * direction
    return dict(status='CANDIDATE', reason='Geometric gates passed; review that highlighted edges are the actual opening jambs.',
        width_relative=opening_width, endpoints_relative=[a.tolist(), b.tolist()],
        edge_pixels=rows.tolist(), edge_mode=mode, paired_rows=len(rows),
        parallel_degrees=parallel_degrees, relative_width_spread=relative_spread,
        normalized_straightness=straightness, normalized_plane_residual=plane_residual,
        interior_behind_fraction=behind_fraction,
        measure='visible jamb separation perpendicular to their fitted 3D direction')


def find_doorways(data):
    run = data['run']
    identity = {}
    instance_path = run / 'grounding/instances.json'
    if instance_path.is_file():
        for instance in json.loads(instance_path.read_text())['instances']:
            for item in instance['evidence']:
                identity[(item['frame'], item['mask'])] = instance['id']
    observations = []
    prediction_path = Path(data['scene']['predictions'])
    if not prediction_path.is_absolute():
        prediction_path = run / prediction_path
    camera_centers = None
    with np.load(prediction_path, allow_pickle=False) as archive:
        if 'extrinsic' in archive:
            extrinsic = archive['extrinsic']
            if extrinsic.shape == (len(data['scene']['frames']), 3, 4) and np.isfinite(extrinsic).all():
                camera_centers = -np.einsum('nji,nj->ni', extrinsic[:, :3, :3], extrinsic[:, :3, 3])
    for i, frame in enumerate(data['scene']['frames']):
        if 'detections' not in frame:
            continue
        detection_path = run / frame['detections']
        records = json.loads(detection_path.read_text())['detections']
        for index, record in enumerate(records):
            label = ' '.join(record['label'].lower().strip(' .').split())
            if not any(word in label for word in ('door', 'entryway')):
                continue
            item = dict(frame=i, detection_index=index, label=record['label'],
                source=frame['source'], image=frame['image'], confidence=record['confidence'],
                mask=str((detection_path.parent / record['mask']).relative_to(run)))
            item['instance_id'] = identity.get((i, item['mask']))
            if label not in SUPPORTED_LABELS:
                item.update(status='NOT ASSESSABLE', reason='A door leaf or ambiguous label does not identify the clear opening. Detect doorway or door frame.')
            elif record['confidence'] < .35 or record.get('mask_score', 0) < .8:
                item.update(status='NOT ASSESSABLE', reason='Detection or segmentation confidence is insufficient.')
            else:
                with Image.open(detection_path.parent / record['mask']) as image:
                    mask = np.array(apply_frame_transform(image.convert('L'), frame['transform'], mask=True)) > 0
                item.update(estimate_opening(mask, data['points'][i], data['valid'][i],
                    None if camera_centers is None else camera_centers[i], frame['transform']['padding_ltrb']))
            observations.append(item)
    groups = {}
    for item in observations:
        key = f'instance_{item["instance_id"]}' if item['instance_id'] else f'frame_{item["frame"]}_detection_{item["detection_index"]}'
        groups.setdefault(key, []).append(item)
    results = []
    for key, views in groups.items():
        good = [v for v in views if v['status'] == 'CANDIDATE']
        result = dict(id=key, name=f'Doorway {key}', observations=views, status='NOT ASSESSABLE', width_relative=None)
        if good:
            widths = np.array([v['width_relative'] for v in good])
            median = float(np.median(widths))
            disagreement = float(np.ptp(widths) / median)
            if disagreement <= .1:
                result.update(status='CANDIDATE', width_relative=median, consistent_views=len(good),
                    cross_view_relative_spread=disagreement,
                    reason='Review highlighted jamb edges. Metric width requires one scene calibration.',
                    single_view=len(good) == 1)
            else:
                result['reason'] = 'Matched views disagree by more than 10%; no width estimate accepted.'
        else:
            result['reason'] = views[0]['reason']
        results.append(result)
    from closed_doors import find_closed_doors
    results += find_closed_doors(data)
    return dict(scene_id=data['scene_id'], results=results,
        message=None if results else 'No doorway or door-frame detections. Run detection with doorway and door frame in the prompt.',
        limitations='Heuristic visible-opening candidates, not certified clear-passage measurements. '
        'Wrong masks, occlusion or reconstruction distortion can pass geometric gates. '
        'Review edges and validate against tape measurements. No automatic leaf/frame deduction or hidden minimum clearance.')


def calibrated_automatic(automatic, calibration):
    # Clone: never mutate the relative evidence embedded in the page.
    result = json.loads(json.dumps(automatic))
    for item in result['results']:
        if item['status'] == 'CANDIDATE' and calibration:
            item.update(status='ESTIMATED', width_m=item['width_relative'] * calibration['metres_per_unit'],
                reference_tolerance_contribution_m=item['width_relative'] * calibration['scale_tolerance'],
                reason='Automatically fitted jamb separation; review source edges and physically validate.')
            if item.get('height_relative') is not None:
                item.update(height_m=item['height_relative'] * calibration['metres_per_unit'],
                            reason='Automatically traced closed-door outline; review source edges and physically validate.')
        elif item['status'] == 'CANDIDATE':
            item.update(status='NOT ASSESSABLE', width_m=None, reason='Opening candidate found, but no physical scene calibration was supplied.')
        else:
            item['width_m'] = None
        if 'height_relative' in item and 'height_m' not in item:
            item['height_m'] = None
    return result


def write_automatic(data, automatic, directory):
    directory = Path(directory)
    directory.mkdir(exist_ok=True, parents=True)
    (directory / 'automatic_doorways.json').write_text(json.dumps(automatic, indent=2, allow_nan=False))
    for result in automatic['results']:
        for view in result['observations']:
            if not view.get('edge_pixels'):
                continue
            image = Image.fromarray(data['rgb'][view['frame']]).convert('RGB')
            draw = ImageDraw.Draw(image)
            rows = view['edge_pixels']
            draw.line([(a, y) for y, a, b in rows], fill='#28ebbb', width=2)
            draw.line([(b, y) for y, a, b in rows], fill='#28ebbb', width=2)
            y, a, b = rows[len(rows)//2]
            draw.line([(a, y), (b, y)], fill='#ffdb58', width=2)
            columns = view.get('top_bottom_pixels') or []
            if columns:
                draw.line([(x, t) for x, t, b in columns], fill='#28ebbb', width=2)
                draw.line([(x, b) for x, t, b in columns], fill='#28ebbb', width=2)
                x, t, b = columns[len(columns)//2]
                draw.line([(x, t), (x, b)], fill='#ffdb58', width=2)
            index = view.get('detection_index', view.get('detection_indices', [0])[0])
            filename=f'frame_{view["frame"]:04d}_{"closed" if columns else "door"}_{index:02d}.png'
            image.save(directory / filename)
