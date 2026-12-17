"""Measurement-accuracy evaluation against tape/laser ground truth (proposal capability 2).

For each capture, give the run folder and the selections file downloaded from its
measurement page. Every distance that has a tape reading (the reference's length_m
and each measurement's ground_truth_m) becomes a "known dimension".

Two protocols are reported:
* designated  - the reference you chose on the page calibrates; the others are tested.
* leave-one-out - EACH known dimension takes a turn as the reference and all others
  are tested. This removes the luck of which reference you picked and is the fairer
  number for the report. It needs at least 2 known dimensions per capture (3+ is better).

The spread of metres-per-unit across references (scale CV) shows how much a single
global scale cannot fix: a perfectly consistent reconstruction gives 0%.

Usage:
    .venv/bin/python evaluate_measurements.py \\
        --case outputs/room1 ~/Downloads/room1_selections.json "VGGT crop" \\
        --case outputs/room2 ~/Downloads/room2_selections.json "VGGT crop" \\
        --output outputs/eval_measurements

Outputs (new folder): estimates.csv (one row per estimate), summary.json, summary.md.
"""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

from measure_geometry import distance, endpoint, load_run, positive

PROTOCOLS = ('designated', 'leave-one-out')


def known_dimensions(data, selections):
    """Return [{name, picks, truth_m, length_relative, is_reference}] from one selections file."""
    if selections.get('scene_id') != data['scene_id']:
        raise ValueError('Selections file does not match this run. Download it from this run\'s page.')
    dims = []
    reference = selections.get('reference')
    if reference:
        dims.append(dict(name=reference.get('name', 'reference'), points=reference['points'],
                         truth_m=positive(reference['length_m'], 'reference length_m'), is_reference=True))
    for item in selections.get('measurements', []):
        if item.get('kind', 'distance') == 'distance' and item.get('ground_truth_m') is not None:
            dims.append(dict(name=item.get('name', 'distance'), points=item['points'],
                             truth_m=positive(item['ground_truth_m'], 'ground_truth_m'), is_reference=False))
    for dim in dims:
        if len(dim['points']) != 2:
            raise ValueError(f'{dim["name"]}: a distance needs exactly two endpoints.')
        evidence = [endpoint(data, p) for p in dim['points']]
        dim['length_relative'] = distance(*(e['xyz_relative'] for e in evidence))
        dim['frames'] = sorted({e['frame'] for e in evidence})
        dim['pick_key'] = frozenset(tuple(p[k] for k in ('frame', 'x', 'y')) for p in dim['points'])
    return dims


def estimates_for_case(dims, label, run):
    rows, scales = [], []
    for ref in dims:
        scale = ref['truth_m'] / ref['length_relative']
        scales.append(scale)
        protocols = ['leave-one-out'] + (['designated'] if ref['is_reference'] else [])
        for dim in dims:
            if dim is ref or dim['pick_key'] == ref['pick_key']:
                continue
            estimate = dim['length_relative'] * scale
            error = estimate - dim['truth_m']
            for protocol in protocols:
                rows.append(dict(label=label, run=str(run), protocol=protocol, reference=ref['name'],
                                 reference_m=ref['truth_m'], dimension=dim['name'], truth_m=dim['truth_m'],
                                 estimate_m=estimate, signed_error_m=error, abs_error_m=abs(error),
                                 percent_error=100 * abs(error) / dim['truth_m'],
                                 same_frame_endpoints=len(dim['frames']) == 1))
    scales = np.array(scales)
    scale_cv = float(100 * scales.std() / scales.mean()) if len(scales) > 1 else None
    return rows, scale_cv


def summarise(rows):
    if not rows:
        return None
    abs_cm = np.array([r['abs_error_m'] for r in rows]) * 100
    pct = np.array([r['percent_error'] for r in rows])
    signed_cm = np.array([r['signed_error_m'] for r in rows]) * 100
    return dict(n_estimates=len(rows), mae_cm=round(float(abs_cm.mean()), 2),
                median_abs_error_cm=round(float(np.median(abs_cm)), 2),
                rmse_cm=round(float(np.sqrt((abs_cm ** 2).mean())), 2),
                max_abs_error_cm=round(float(abs_cm.max()), 2),
                mean_signed_error_cm=round(float(signed_cm.mean()), 2),
                median_percent_error=round(float(np.median(pct)), 2),
                mean_percent_error=round(float(pct.mean()), 2),
                within_2cm=round(float((abs_cm <= 2).mean()), 3),
                within_5pct=round(float((pct <= 5).mean()), 3))


def evaluate_cases(cases):
    """cases: [(run, selections_dict, label)] -> (rows, summary)."""
    rows, per_case = [], []
    for run, selections, label in cases:
        data = load_run(run)
        dims = known_dimensions(data, selections)
        if len(dims) < 2:
            raise ValueError(f'{run}: need at least 2 tape-measured distances (reference + one held out).')
        case_rows, scale_cv = estimates_for_case(dims, label, run)
        rows += case_rows
        per_case.append(dict(label=label, run=str(run), known_dimensions=len(dims),
                             scale_cv_percent=None if scale_cv is None else round(scale_cv, 2),
                             **{p: summarise([r for r in case_rows if r['protocol'] == p]) for p in PROTOCOLS}))
    labels = sorted({c[2] for c in cases})
    by_label = {label: {p: summarise([r for r in rows if r['label'] == label and r['protocol'] == p])
                        for p in PROTOCOLS} for label in labels}
    by_dimension = {}
    for r in rows:
        if r['protocol'] == 'leave-one-out':
            by_dimension.setdefault((r['label'], r['dimension']), []).append(r)
    dimension_table = [dict(label=k[0], dimension=k[1], **summarise(v)) for k, v in sorted(by_dimension.items())]
    summary = dict(per_case=per_case, by_label=by_label, by_dimension=dimension_table,
                   notes='Errors are against physical tape/laser readings. Leave-one-out uses every known '
                         'dimension as reference in turn; designated uses the reference chosen on the page. '
                         'Endpoint picking error is included; tape error is not removed.')
    return rows, summary


def markdown(summary):
    lines = ['# Measurement accuracy', '', '## By method (leave-one-out)', '',
             '| Method | Estimates | MAE (cm) | Median abs (cm) | Median % | Max (cm) | Bias (cm) | ≤5% |',
             '|---|---|---|---|---|---|---|---|']
    for label, s in summary['by_label'].items():
        s = s['leave-one-out']
        if s:
            lines.append(f"| {label} | {s['n_estimates']} | {s['mae_cm']} | {s['median_abs_error_cm']} | "
                         f"{s['median_percent_error']} | {s['max_abs_error_cm']} | {s['mean_signed_error_cm']} | "
                         f"{100 * s['within_5pct']:.0f}% |")
    lines += ['', '## Per capture', '',
              '| Method | Run | Known dims | Scale CV % | LOO MAE (cm) | LOO median % | Designated MAE (cm) |',
              '|---|---|---|---|---|---|---|']
    for c in summary['per_case']:
        loo, des = c['leave-one-out'], c['designated']
        lines.append(f"| {c['label']} | {Path(c['run']).name} | {c['known_dimensions']} | {c['scale_cv_percent']} | "
                     f"{loo['mae_cm'] if loo else '-'} | {loo['median_percent_error'] if loo else '-'} | "
                     f"{des['mae_cm'] if des else '-'} |")
    lines += ['', '## Per dimension (leave-one-out)', '',
              '| Method | Dimension | Estimates | MAE (cm) | Median % |', '|---|---|---|---|---|']
    for d in summary['by_dimension']:
        lines.append(f"| {d['label']} | {d['dimension']} | {d['n_estimates']} | {d['mae_cm']} | {d['median_percent_error']} |")
    lines += ['', summary['notes'], '']
    return '\n'.join(lines)


def write_outputs(rows, summary, output):
    output = Path(output)
    if output.exists() and any(output.iterdir()):
        raise ValueError('Output folder is not empty. Choose a new one to preserve earlier results.')
    output.mkdir(parents=True, exist_ok=True)
    with open(output / 'estimates.csv', 'w', newline='') as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (output / 'summary.json').write_text(json.dumps(summary, indent=2, allow_nan=False))
    (output / 'summary.md').write_text(markdown(summary))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--case', nargs=3, action='append', required=True, metavar=('RUN', 'SELECTIONS', 'LABEL'),
                        help='Run folder, downloaded selections JSON, and a method label (repeatable)')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        cases = [(Path(run), json.loads(Path(sel).expanduser().read_text()), label) for run, sel, label in args.case]
        rows, summary = evaluate_cases(cases)
        write_outputs(rows, summary, args.output)
        print(markdown(summary))
        print(f'Saved {args.output}')
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.exit(1, f'Evaluation error: {error}\n')


if __name__ == '__main__':
    main()
