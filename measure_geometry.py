"""Calibrate VGGT scale and measure source-linked distances and 3-point angles.

Prepare: python measure_geometry.py RUN
Evaluate downloaded picks: python measure_geometry.py RUN --selections picks.json
"""
import argparse
import base64
import hashlib
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image

from integrate_3d import (apply_frame_transform, load_geometry, valid_points,
                          validate_alignment, write_ply)

ROOT = Path(__file__).resolve().parent
LIMITATIONS = ('Single-reference global scale does not correct reconstruction distortion. '
               'Endpoint placement, depth errors, occlusion and missing surfaces affect results. '
               'Reference tolerance accounts only for supplied reference-length uncertainty; '
               'it is not a total measurement error bound. Validate on different physical dimensions. '
               'Selected endpoint gaps are not automatic minimum clearances or compliance verdicts.')


def positive(value, name):
    value = float(value)
    if not np.isfinite(value) or value <= 0:
        raise ValueError(f'{name} must be finite and positive.')
    return value


def distance(a, b):
    result = float(np.linalg.norm(np.asarray(a, dtype=float) - np.asarray(b, dtype=float)))
    return positive(result, 'Endpoint distance')


def angle_degrees(a, vertex, b):
    a, vertex, b = (np.asarray(p, dtype=float) for p in (a, vertex, b))
    u, v = a - vertex, b - vertex
    denominator = positive(np.linalg.norm(u) * np.linalg.norm(v), 'Angle arm lengths')
    return float(np.degrees(np.arccos(np.clip(np.dot(u, v) / denominator, -1, 1))))


def load_run(run):
    run = Path(run).resolve()
    scene = json.loads((run / 'scene.json').read_text())
    path = Path(scene['predictions'])
    points, confidence, rgb = load_geometry(path if path.is_absolute() else run / path)
    frames = scene['frames']
    transforms = [frame['transform'] for frame in frames]
    validate_alignment([run / f['image'] for f in frames], transforms, rgb)
    valid, cutoff = valid_points(points, confidence, scene['confidence_percentile'])
    for i, transform in enumerate(transforms):
        support = Image.new('L', tuple(transform['original_size']), 255)
        valid[i] &= np.array(apply_frame_transform(support, transform, mask=True)) > 0
    digest = hashlib.sha256()
    for array in (points, confidence, rgb, valid):
        digest.update(str((array.shape, str(array.dtype))).encode())
        digest.update(np.ascontiguousarray(array).tobytes())
    digest.update(json.dumps(transforms, sort_keys=True).encode())
    return dict(run=run, scene=scene, points=points, confidence=confidence, rgb=rgb,
                valid=valid, scene_id=digest.hexdigest(), cutoff=cutoff)


def endpoint(data, pick):
    values = [pick.get(key) for key in ('frame', 'x', 'y')]
    if any(isinstance(v, bool) or not isinstance(v, int) for v in values):
        raise ValueError('Endpoints require integer frame, x and y indices.')
    frame, x, y = values
    n, h, w = data['valid'].shape
    if not (0 <= frame < n and 0 <= x < w and 0 <= y < h):
        raise ValueError('Endpoint lies outside the geometry images.')
    if not data['valid'][frame, y, x]:
        raise ValueError('Endpoint is invalid, low-confidence or in padding. Pick another pixel.')
    evidence = data['scene']['frames'][frame]
    t = evidence['transform']
    # Pixel-centre inverse of recorded resize/crop/padding, for evidence only.
    ox = ((x - t['padding_ltrb'][0] + t['crop_xyxy'][0] + .5)
          * t['original_size'][0] / t['resized_size'][0] - .5)
    oy = ((y - t['padding_ltrb'][1] + t['crop_xyxy'][1] + .5)
          * t['original_size'][1] / t['resized_size'][1] - .5)
    return dict(frame=frame, x=x, y=y, xyz_relative=data['points'][frame, y, x].tolist(),
                confidence=float(data['confidence'][frame, y, x]), source=evidence['source'],
                original_image=evidence['image'], original_xy=[ox, oy])


def evaluate(data, selections, calibration=None):
    if selections.get('schema_version') != 1 or selections.get('scene_id') != data['scene_id']:
        raise ValueError('Selection file does not match this scene/version. Reopen its measurement page.')
    reference = selections.get('reference')
    measurements = selections.get('measurements', [])
    if not isinstance(measurements, list):
        raise ValueError('measurements must be a list.')
    scale = calibration['metres_per_unit'] if calibration else None
    reference_result = calibration
    reference_picks = None
    if reference is not None and calibration is None:
        if len(reference['points']) != 2:
            raise ValueError('Reference requires exactly two endpoints.')
        evidence = [endpoint(data, p) for p in reference['points']]
        raw = distance(*(p['xyz_relative'] for p in evidence))
        length = positive(reference['length_m'], 'Reference length in metres')
        tolerance = float(reference.get('tolerance_m', 0))
        if not np.isfinite(tolerance) or not 0 <= tolerance < length:
            raise ValueError('Reference tolerance must be nonnegative and smaller than its length.')
        scale = length / raw
        reference_picks = {tuple(p[k] for k in ('frame', 'x', 'y')) for p in reference['points']}
        reference_result = dict(name=reference.get('name', 'reference'), endpoints=evidence,
            length_relative=raw, length_m=length, tolerance_m=tolerance,
            metres_per_unit=scale, scale_tolerance=tolerance / raw)
    results = []
    for item in measurements:
        kind = item.get('kind', 'distance')
        if kind not in {'distance', 'angle'}:
            raise ValueError('Supported kinds are distance and angle.')
        if len(item['points']) != (2 if kind == 'distance' else 3):
            raise ValueError(f'Wrong endpoint count for {kind}.')
        evidence = [endpoint(data, p) for p in item['points']]
        xyz = [p['xyz_relative'] for p in evidence]
        result = dict(name=item.get('name', kind), kind=kind, endpoints=evidence)
        if kind == 'angle':
            result.update(status='ESTIMATED', value=angle_degrees(*xyz), unit='degrees')
        else:
            raw = distance(*xyz)
            result.update(length_relative=raw, status='ESTIMATED' if scale else 'NOT ASSESSABLE',
                          value=raw * scale if scale else None, unit='m',
                          reason=None if scale else 'A known physical reference is required.')
            if scale:
                result['reference_tolerance_contribution_m'] = raw * reference_result['scale_tolerance']
        truth_key = 'ground_truth_degrees' if kind == 'angle' else 'ground_truth_m'
        if item.get(truth_key) is not None:
            truth = positive(item[truth_key], truth_key)
            if kind == 'angle' and truth > 180:
                raise ValueError('Ground-truth angle cannot exceed 180 degrees.')
            picks = {tuple(p[k] for k in ('frame', 'x', 'y')) for p in item['points']}
            if kind == 'distance' and picks == reference_picks:
                raise ValueError('Validation must use a different dimension from the calibration reference.')
            result[truth_key] = truth
            if result['value'] is not None:
                error = result['value'] - truth
                result.update(signed_error=error, absolute_error=abs(error), percent_error=100 * abs(error) / truth)
        results.append(result)
    return dict(schema_version=1, scene_id=data['scene_id'], calibration=reference_result,
                measurements=results, limitations=LIMITATIONS,
                accuracy_status='Not physically validated by this software run; compare held-out tape/laser measurements.')


def prepare_page(data):
    from automatic_doorways import find_doorways, write_automatic
    automatic = find_doorways(data)
    frames = []
    n, h, w = data['valid'].shape
    for i, evidence in enumerate(data['scene']['frames']):
        buffer = io.BytesIO()
        Image.fromarray(data['rgb'][i]).save(buffer, format='PNG')
        # Full geometry resolution; no random preview sampling or snapped endpoints.
        xyz = np.where(data['valid'][i, ..., None], data['points'][i], 0).astype('<f4')
        frames.append(dict(source=evidence['source'], width=w, height=h,
            image='data:image/png;base64,' + base64.b64encode(buffer.getvalue()).decode(),
            xyz=base64.b64encode(xyz.tobytes()).decode(),
            valid=base64.b64encode(data['valid'][i].astype('u1').tobytes()).decode()))
    payload = json.dumps(dict(schema_version=1, scene_id=data['scene_id'], frames=frames,
                             automatic=automatic),
                         separators=(',', ':')).replace('<', '\\u003c')
    directory = data['run'] / 'measurements'
    directory.mkdir(exist_ok=True)
    write_automatic(data, automatic, directory)
    path = directory / 'index.html'
    path.write_text((ROOT / 'measurement_template.html').read_text().replace('/*MEASUREMENT_DATA*/', payload))
    viewer = data['run'] / 'grounding/viewer.html'
    if viewer.is_file():
        html = viewer.read_text()
        if '../measurements/index.html' not in html:
            viewer.write_text(html.replace('<nav>', '<p><a style="color:#9acaff" '
                'href="../measurements/index.html">Calibrate and measure distances / angles</a></p><nav>', 1))
    print(f'Measurements ready: {path}', flush=True)
    return path


def object_calibration(automatic, reference_object):
    """Scale from a known real size of an automatically measured object, e.g. a door's height."""
    match = [r for r in automatic['results'] if r['id'] == reference_object['id']]
    if not match or match[0].get('status') != 'CANDIDATE':
        raise ValueError('The chosen object has no accepted automatic measurement.')
    dimension = reference_object.get('dimension', 'height')
    raw = match[0].get(f'{dimension}_relative')
    if not raw:
        raise ValueError(f'The chosen object has no automatic {dimension}.')
    length = positive(reference_object['length_m'], 'Known length in metres')
    return dict(name=f'{match[0]["name"]} {dimension} (known size)', source='automatic object outline',
                object_id=match[0]['id'], dimension=dimension, length_relative=raw, length_m=length,
                tolerance_m=0.0, metres_per_unit=length / raw, scale_tolerance=0.0)


def box_calibration(data, reference_object):
    """Scale from a known real size of any detected object's 3D box (width, depth or height)."""
    from room_geometry import object_sizes
    match = [r for r in object_sizes(data) if r['id'] == int(reference_object['instance_id'])]
    if not match:
        raise ValueError('The chosen object has too few 3D points to measure.')
    dimension = reference_object.get('dimension', 'width')
    if dimension not in ('width', 'depth', 'height'):
        raise ValueError('Dimension must be width, depth or height.')
    raw = match[0][f'{dimension}_relative']
    if not raw > 0:
        raise ValueError(f'The chosen object has no measurable {dimension}.')
    length = positive(reference_object['length_m'], 'Known length in metres')
    return dict(name=f'{match[0]["label"]} #{match[0]["id"]} {dimension} (known size)', source='approximate object box',
                object_id=f'instance_{match[0]["id"]}', dimension=dimension, length_relative=raw, length_m=length,
                tolerance_m=0.0, metres_per_unit=length / raw, scale_tolerance=0.0)


def export_report(data, selections, output):
    from automatic_doorways import find_doorways, calibrated_automatic, write_automatic
    found = find_doorways(data)
    ref = selections.get('reference_object')
    calibration = (box_calibration(data, ref) if ref and 'instance_id' in ref
                   else object_calibration(found, ref) if ref else None)
    report = evaluate(data, selections, calibration)
    automatic = calibrated_automatic(found, report['calibration'])
    from room_geometry import room_height
    report['measurements'].append(room_height(data, report['calibration']['metres_per_unit'] if report['calibration'] else None))
    report['automatic_doorways'] = automatic
    output = Path(output)
    if output.exists() and any(output.iterdir()):
        raise ValueError('Output is not empty. Choose a new output folder.')
    output.mkdir(parents=True, exist_ok=True)
    write_automatic(data, automatic, output)
    (output / 'measurements.json').write_text(json.dumps(report, indent=2, allow_nan=False))
    (output / 'selections.json').write_text(json.dumps(selections, indent=2, allow_nan=False))
    if report['calibration']:
        scale = report['calibration']['metres_per_unit']
        labels = np.zeros(data['valid'].shape, np.int32)
        path = data['run'] / 'grounding/instance_ids.npy'
        if path.is_file():
            labels = np.load(path, allow_pickle=False)
            if labels.shape != data['valid'].shape:
                raise ValueError('Instance IDs do not match this geometry.')
        valid = data['valid']
        write_ply(output / 'scene_metres.ply', data['points'][valid] * scale,
                  data['rgb'][valid], labels[valid])
    print(f'Saved {output / "measurements.json"}', flush=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('--selections', type=Path, help='Selections downloaded from measurement page')
    parser.add_argument('--output', type=Path, help='New output folder for Python-verified results')
    args = parser.parse_args()
    try:
        data = load_run(args.run)
        if args.selections:
            export_report(data, json.loads(args.selections.read_text()), args.output or args.run / 'metric_results')
        else:
            prepare_page(data)
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.exit(1, f'Measurement error: {error}\n')


if __name__ == '__main__':
    main()
