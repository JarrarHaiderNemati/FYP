"""Create reviewable 3D object instances from a completed SAM/DINO + VGGT run."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from integrate_3d import (apply_frame_transform, load_geometry, valid_points,
                          validate_alignment, write_ply, write_viewer)


def voxel_keys(points, size):
    return set(map(tuple, np.floor(points / size).astype(np.int64).tolist()))


def associate(observations, voxel_size, min_overlap=0.3, min_points=30):
    """Conservative greedy association; one observation per instance per frame.

    Only equal labels with overlapping occupied world-space voxels can merge.
    Ambiguous matches remain separate rather than forcing an object identity.
    """
    if not np.isfinite(voxel_size) or voxel_size <= 0:
        raise ValueError('Voxel size must be finite and positive.')
    if not 0 < min_overlap <= 1 or min_points < 1:
        raise ValueError('Overlap must be in (0,1] and min_points must be positive.')
    instances = []
    for observation in observations:
        points = observation['points']
        if len(points) < min_points:
            observation['status'] = 'insufficient_geometry'
            observation['instance_id'] = 0
            continue
        keys = voxel_keys(points, voxel_size)
        candidates = []
        for instance in instances:
            if instance['label'] != observation['label'] or observation['frame'] in instance['frames']:
                continue
            overlap = len(keys & instance['voxels']) / min(len(keys), len(instance['voxels']))
            if overlap >= min_overlap:
                candidates.append((overlap, instance['id']))
        candidates.sort(reverse=True)
        if candidates and (len(candidates) == 1 or candidates[0][0] - candidates[1][0] >= 0.1):
            instance = instances[candidates[0][1] - 1]
        else:
            instance = dict(id=len(instances) + 1, label=observation['label'],
                            frames=set(), voxels=set(), observations=[])
            instances.append(instance)
        instance['frames'].add(observation['frame'])
        instance['voxels'].update(keys)
        instance['observations'].append(observation)
        observation['instance_id'] = instance['id']
        observation['status'] = 'grounded'
    return instances


def ground_run(run, voxel_size=None, min_overlap=0.3, min_points=30):
    run = Path(run).resolve()
    destination = run / 'grounding'
    if destination.exists():
        raise ValueError(f'Grounding already exists: {destination}. Preserve it or use a new run.')
    scene = json.loads((run / 'scene.json').read_text())
    prediction_path = Path(scene['predictions'])
    if not prediction_path.is_absolute():
        prediction_path = run / prediction_path
    points, confidence, rgb = load_geometry(prediction_path)
    frames = scene['frames']
    transforms = [frame['transform'] for frame in frames]
    validate_alignment([run / frame['image'] for frame in frames], transforms, rgb)
    valid, _ = valid_points(points, confidence, scene['confidence_percentile'])
    for i, transform in enumerate(transforms):
        support = Image.new('L', tuple(transform['original_size']), 255)
        valid[i] &= np.array(apply_frame_transform(support, transform, mask=True)) > 0
    if not valid.any():
        raise ValueError('No valid geometry inside original frame support.')
    # Relative to scene size; never assume reconstruction coordinates are metres.
    extent = np.percentile(points[valid], 95, axis=0) - np.percentile(points[valid], 5, axis=0)
    size = float(voxel_size) if voxel_size is not None else float(np.linalg.norm(extent) * 0.01)
    if not np.isfinite(size) or size <= 0:
        raise ValueError('Degenerate scene extent; supply a positive --voxel-size.')
    observations = []
    for i, frame in enumerate(frames):
        detection_path = run / frame['detections']
        records = json.loads(detection_path.read_text())['detections']
        occupied = np.zeros(valid[i].shape, bool)
        for record in sorted(records, key=lambda item: item['confidence'], reverse=True):
            with Image.open(detection_path.parent / record['mask']) as image:
                mask = np.array(apply_frame_transform(image.convert('L'), transforms[i], mask=True)) > 0
            selected = mask & valid[i] & ~occupied
            occupied |= selected
            observations.append(dict(frame=i, label=record['label'], confidence=record['confidence'],
                mask_score=record['mask_score'], image=frame['image'], source=frame['source'],
                mask=str((detection_path.parent / record['mask']).relative_to(run)),
                box_xyxy=record['box_xyxy'], pixels=np.flatnonzero(selected),
                points=points[i][selected], rgb=rgb[i][selected]))
    instances = associate(observations, size, min_overlap, min_points)
    destination.mkdir()
    ids = np.zeros(valid.shape, np.int32)
    summaries = []
    legend = [dict(id=0, label='unassigned', color=[130, 130, 130])]
    colors = [[130, 130, 130]]
    for instance in instances:
        instance_id = instance['id']
        # Average observations in each occupied voxel to reduce duplicate samples.
        xyz = np.concatenate([item['points'] for item in instance['observations']])
        color = np.concatenate([item['rgb'] for item in instance['observations']])
        _, inverse = np.unique(np.floor(xyz / size).astype(np.int64), axis=0, return_inverse=True)
        counts = np.bincount(inverse)
        fused = np.column_stack([np.bincount(inverse, weights=xyz[:, j]) / counts for j in range(3)])
        fused_rgb = np.rint(np.column_stack([np.bincount(inverse, weights=color[:, j]) / counts
                                             for j in range(3)])).astype(np.uint8)
        filename = f'object_{instance_id:03d}.ply'
        write_ply(destination / filename, fused, fused_rgb, np.full(len(fused), instance_id))
        color_id = np.random.default_rng(instance_id + 100).integers(50, 240, 3).tolist()
        colors.append(color_id)
        legend.append(dict(id=instance_id, label=f'{instance["label"]} #{instance_id}', color=color_id))
        summaries.append(dict(id=instance_id, label=instance['label'], frames=sorted(instance['frames']),
            centroid=fused.mean(0).tolist(), bbox_min=fused.min(0).tolist(), bbox_max=fused.max(0).tolist(),
            point_count=len(fused), point_cloud=filename,
            evidence=[{key: value for key, value in item.items() if key not in {'points', 'rgb', 'pixels'}}
                      for item in instance['observations']]))
    for item in observations:
        ids[item['frame']].flat[item['pixels']] = item['instance_id']
    np.save(destination / 'instance_ids.npy', ids)
    xyz, rgb_flat, flat_ids = points[valid], rgb[valid], ids[valid]
    semantic = np.asarray(colors, dtype=np.uint8)[flat_ids]
    write_ply(destination / 'room_instances.ply', xyz, rgb_flat, flat_ids)
    write_viewer(destination / 'viewer.html', xyz, rgb_flat, semantic, flat_ids, legend)
    # Existing viewer supports any ID legend; describe the instance export accurately.
    viewer = destination / 'viewer.html'
    viewer.write_text(viewer.read_text().replace('object categories', 'object instances')
                      .replace('Same-category objects share a colour.', 'Each grounded instance has its own colour.')
                      .replace('Object labels', 'Object instances'))
    report = dict(units=scene['units'], method='same-label occupied-voxel overlap; ambiguous matches stay separate',
        voxel_size=size, min_overlap=min_overlap, min_points=min_points,
        limitations='Heuristic association; disjoint views may split one object. Nearby same-label objects may merge. '
                    'Single-frame instances have no cross-view verification. Bounds cover visible surfaces only.',
        instance_count=len(instances), grounded_points=int(np.count_nonzero(flat_ids)),
        instances=summaries,
        rejected=[{key: value for key, value in item.items() if key not in {'points', 'rgb', 'pixels'}}
                  for item in observations if item['instance_id'] == 0])
    (destination / 'instances.json').write_text(json.dumps(report, indent=2))
    from measure_geometry import load_run, prepare_page
    prepare_page(load_run(run))
    print(f'Grounded {len(instances)} instances; open {viewer}', flush=True)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path, help='Completed integrate_3d.py output folder')
    parser.add_argument('--voxel-size', type=float, help='VGGT relative units; default 1%% of robust scene diagonal')
    parser.add_argument('--min-overlap', type=float, default=0.3)
    parser.add_argument('--min-points', type=int, default=30)
    args = parser.parse_args()
    try:
        ground_run(args.run, args.voxel_size, args.min_overlap, args.min_points)
    except (ValueError, OSError, KeyError) as error:
        parser.exit(1, f'Grounding error: {error}\n')
