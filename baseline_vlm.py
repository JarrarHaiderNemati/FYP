"""Video-only VLM baseline: can the VLM estimate dimensions WITHOUT our 3D pipeline?

The proposal compares the 3D-grounded pipeline with a video-only VLM. For each
tape-measured dimension, the VLM sees source frames (no depth, no calibration, but
told one known reference length, the same information our pipeline gets) and is asked
for the other dimension in metres. Its error is then compared with our pipeline's.

Ground truth file (JSON):
    {"reference": {"name": "door width (leaves)", "length_m": 1.75},
     "targets": [{"name": "door height", "truth_m": 2.10,
                  "describe": "the height of the closed double door leaves, floor to the top of the leaves (exclude the glass panel above)"}],
     "frames": [12, 13, 14]}
Optionally add "pipeline": {"door height": 2.066} to put our estimate in the same table.

Usage (needs VLM_BASE_URL / VLM_MODEL / VLM_API_KEY as for vlm_observe.py):
    .venv/bin/python baseline_vlm.py outputs/door_1521_pad21 truth.json --output outputs/baseline_door.json
"""
import argparse
import json
import os
import re
from pathlib import Path

from vlm_observe import openai_client


def parse_metres(text):
    match = re.search(r'\{.*\}', text or '', re.S)
    try:
        value = float(json.loads(match.group(0))['estimate_m']) if match else None
    except (json.JSONDecodeError, KeyError, TypeError, ValueError):
        value = None
    if value is None:
        number = re.search(r'(\d+(?:\.\d+)?)\s*(m|metre|meter|cm)\b', text or '', re.I)
        if number:
            value = float(number.group(1)) / (100 if number.group(2).lower() == 'cm' else 1)
    return value if value is not None and 0 < value < 100 else None


def run_baseline(run, truth, ask):
    run = Path(run)
    scene = json.loads((run / 'scene.json').read_text())
    frames = truth.get('frames') or list(range(len(scene['frames'])))[:3]
    ref = truth['reference']
    rows = []
    for target in truth['targets']:
        estimates = []
        for i in frames:
            prompt = (f'In this photo, the {ref["name"]} measures exactly {ref["length_m"]} m. '
                      f'Using that as a reference, estimate {target.get("describe", target["name"])}. '
                      'Answer ONLY with JSON: {"estimate_m": <number in metres>, "explanation": "<short>"}')
            try:
                text = ask(prompt, run / scene['frames'][i]['image'])
            except OSError as error:
                text = f'request failed: {error}'
            estimates.append(dict(frame=i, estimate_m=parse_metres(text), raw=text[:300]))
        values = sorted(e['estimate_m'] for e in estimates if e['estimate_m'] is not None)
        median = values[len(values) // 2] if values else None
        row = dict(name=target['name'], truth_m=target['truth_m'], vlm_estimate_m=median, per_frame=estimates)
        if median is not None:
            row['vlm_abs_error_cm'] = round(100 * abs(median - target['truth_m']), 1)
            row['vlm_percent_error'] = round(100 * abs(median - target['truth_m']) / target['truth_m'], 1)
        ours = (truth.get('pipeline') or {}).get(target['name'])
        if ours is not None:
            row.update(pipeline_estimate_m=ours, pipeline_abs_error_cm=round(100 * abs(ours - target['truth_m']), 1),
                       pipeline_percent_error=round(100 * abs(ours - target['truth_m']) / target['truth_m'], 1))
        rows.append(row)
    return dict(run=str(run), reference=ref, results=rows,
                note='VLM sees the same frames and the same single reference length; it has no 3D geometry.')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('run', type=Path)
    parser.add_argument('truth', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if not os.environ.get('VLM_BASE_URL') or not os.environ.get('VLM_MODEL'):
        parser.exit(1, 'Set VLM_BASE_URL and VLM_MODEL (and VLM_API_KEY if needed).\n')
    if args.output.exists():
        parser.exit(1, 'Output exists; choose a new file name.\n')
    result = run_baseline(args.run, json.loads(args.truth.read_text()), openai_client(
        os.environ['VLM_BASE_URL'], os.environ.get('VLM_API_KEY'), os.environ['VLM_MODEL']))
    result['model'] = os.environ['VLM_MODEL']
    args.output.write_text(json.dumps(result, indent=2))
    print(f'{"Dimension":20} {"Tape":>6} {"VLM only":>9} {"VLM err":>8} {"Ours":>6} {"Our err":>8}')
    for r in result['results']:
        print(f'{r["name"]:20} {r["truth_m"]:6.2f} {r["vlm_estimate_m"] or float("nan"):9.2f} '
              f'{r.get("vlm_abs_error_cm", "-"):>6}cm {r.get("pipeline_estimate_m", float("nan")):6.2f} '
              f'{r.get("pipeline_abs_error_cm", "-"):>6}cm')
    print(f'Saved {args.output}')


if __name__ == '__main__':
    main()
