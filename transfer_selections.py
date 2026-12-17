"""Copy measurement clicks from one run to another run that contains the SAME original frames.

Used to measure the door on VGGT-Omega with exactly the pixels taped on the VGGT run:
    .venv/bin/python transfer_selections.py outputs/door_1521_pad21_v2 \
        outputs/door_1521_pad21_v2/door_selections.json outputs/omega_1521_room \
        --frame-map 12:90,13:91,14:94,15:96 --output outputs/omega_1521_room/door_selections.json

Each click is mapped geometry pixel -> original frame pixel -> target geometry pixel. If the target pixel is
low-confidence, the nearest valid pixel within --search px is used and the shift is reported.
"""
import argparse
import copy
import json
from pathlib import Path

import numpy as np

from measure_geometry import load_run


def to_original(x, y, t):
    ox = (x - t['padding_ltrb'][0] + t['crop_xyxy'][0] + .5) * t['original_size'][0] / t['resized_size'][0] - .5
    oy = (y - t['padding_ltrb'][1] + t['crop_xyxy'][1] + .5) * t['original_size'][1] / t['resized_size'][1] - .5
    return ox, oy


def to_geometry(ox, oy, t):
    x = (ox + .5) * t['resized_size'][0] / t['original_size'][0] - .5 - t['crop_xyxy'][0] + t['padding_ltrb'][0]
    y = (oy + .5) * t['resized_size'][1] / t['original_size'][1] - .5 - t['crop_xyxy'][1] + t['padding_ltrb'][1]
    return int(round(x)), int(round(y))


def nearest_valid(valid, x, y, search):
    h, w = valid.shape
    best = None
    for dy in range(-search, search + 1):
        for dx in range(-search, search + 1):
            xx, yy = x + dx, y + dy
            if 0 <= xx < w and 0 <= yy < h and valid[yy, xx]:
                d = dx * dx + dy * dy
                if best is None or d < best[0]:
                    best = (d, xx, yy)
    return None if best is None else best[1:]


def transfer(source_scene, selections, target, frame_map, search=3):
    out = copy.deepcopy(selections)
    out['scene_id'] = target['scene_id']
    out['transferred_from'] = dict(scene_id=selections.get('scene_id'), frame_map=frame_map)
    notes = []
    src_frames = source_scene['frames']
    dst_frames = target['scene']['frames']

    def move(point):
        f = point['frame']
        if f not in frame_map:
            raise ValueError(f'Frame {f} has no mapping; add it to --frame-map.')
        g = frame_map[f]
        ox, oy = to_original(point['x'], point['y'], src_frames[f]['transform'])
        t = dst_frames[g]['transform']
        if list(t['original_size']) != list(src_frames[f]['transform']['original_size']):
            raise ValueError(f'Frame {f}->{g}: original sizes differ, so these are not the same image.')
        x, y = to_geometry(ox, oy, t)
        found = nearest_valid(target['valid'][g], x, y, search)
        if found is None:
            raise ValueError(f'Frame {g} ({x},{y}) has no confident pixel within {search}px.')
        if found != (x, y):
            notes.append(f'frame {g}: ({x},{y}) low confidence, used {found}')
        return dict(frame=g, x=int(found[0]), y=int(found[1]))

    if out.get('reference'):
        out['reference']['points'] = [move(p) for p in out['reference']['points']]
        out['reference']['name'] = rename(out['reference'].get('name', ''), frame_map)
    for item in out.get('measurements', []):
        item['points'] = [move(p) for p in item['points']]
        item['name'] = rename(item.get('name', ''), frame_map)
    out['transfer_notes'] = notes
    return out


def rename(name, frame_map):
    for f, g in frame_map.items():
        name = name.replace(f'frame {f})', f'frame {g})')
    return name


def same_image(source_run, target_run, f, g):
    """Guard: the mapped original frames must be pixel-identical."""
    from integrate_3d import original_rgb
    a = np.asarray(original_rgb(Path(source_run) / json.loads((Path(source_run) / 'scene.json').read_text())['frames'][f]['image']))
    b = np.asarray(original_rgb(Path(target_run) / json.loads((Path(target_run) / 'scene.json').read_text())['frames'][g]['image']))
    return a.shape == b.shape and np.abs(a.astype(int) - b).max() <= 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('source_run', type=Path)
    parser.add_argument('selections', type=Path)
    parser.add_argument('target_run', type=Path)
    parser.add_argument('--frame-map', required=True, help='source:target pairs, e.g. 12:90,14:94')
    parser.add_argument('--search', type=int, default=3)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    frame_map = {int(a): int(b) for a, b in (pair.split(':') for pair in args.frame_map.split(','))}
    for f, g in frame_map.items():
        if not same_image(args.source_run, args.target_run, f, g):
            parser.error(f'Source frame {f} and target frame {g} are not the same image.')
    source_scene = json.loads((args.source_run / 'scene.json').read_text())
    result = transfer(source_scene, json.loads(args.selections.read_text()), load_run(args.target_run), frame_map, args.search)
    if args.output.exists():
        parser.error('Output exists; choose a new file.')
    args.output.write_text(json.dumps(result, indent=2))
    print(f'Wrote {args.output}; notes: {result["transfer_notes"] or "none"}')
