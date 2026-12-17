"""Side-by-side reconstruction quality for several runs (e.g. VGGT-1B vs VGGT-Omega).

    .venv/bin/python compare_runs.py outputs/door_1520_crop32 outputs/omega_1520_room --output outputs/compare_1520.md
"""
import argparse
import json
from pathlib import Path

from diagnose_reconstruction import diagnose


def geometry_dir(run):
    """Runs made with --predictions keep their geometry in the folder they were imported from."""
    run = Path(run)
    if not (run / 'predictions.npz').is_file() and (run / 'scene.json').is_file():
        return Path(json.loads((run / 'scene.json').read_text())['predictions']).parent
    return run


def describe(run):
    run = Path(run)
    manifest = geometry_dir(run) / 'input_manifest.json'
    info = json.loads(manifest.read_text()) if manifest.is_file() else {}
    mode = info.get('preprocess_mode', '?')
    model = info.get('model') or ('VGGT-Omega' if mode.startswith('omega') else 'VGGT-1B (CPU)')
    instances = run / 'grounding/instances.json'
    count = None
    if instances.is_file():
        data = json.loads(instances.read_text())
        count = len(data['instances'] if isinstance(data, dict) else data)
    seen = None
    if info.get('transforms'):
        seen = sum((t['crop_xyxy'][2] - t['crop_xyxy'][0]) * (t['crop_xyxy'][3] - t['crop_xyxy'][1])
                   / (t['resized_size'][0] * t['resized_size'][1]) for t in info['transforms']) / len(info['transforms'])
    return model, mode, count, seen


def table(runs):
    rows = ['| Run | Model | Preprocess | Frames | Geometry (H×W) | Image area used | '
            'Multi-view depth error (median) | Worst-pair error (p90) | Grounded objects |',
            '|---|---|---|---|---|---|---|---|---|']
    for run in runs:
        d = diagnose(geometry_dir(run))
        model, mode, count, area = describe(run)
        mv = d['multiview_consistency']
        rows.append(f"| {Path(run).name} | {model} | {mode} | {d['frames']} | "
                    f"{'×'.join(map(str, d['geometry_resolution']))} | "
                    f"{'—' if area is None else f'{100 * area:.0f}%'} | {mv['median_rel_depth_error_pct']}% | "
                    f"{mv['p90_pair_rel_depth_error_pct']}% | {'—' if count is None else count} |")
    rows.append('\nLower depth error = the frames agree with each other better (fewer ghost/double surfaces). '
                '"Image area used" is the share of each original frame the model saw (crop mode cuts the top and bottom of portrait video).')
    return '\n'.join(rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('runs', nargs='+', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    text = table(args.runs)
    print(text)
    if args.output:
        args.output.write_text(text + '\n')
