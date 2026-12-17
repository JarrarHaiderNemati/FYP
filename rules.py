"""Deterministic rule engine: PASS / FAIL / NOT ASSESSABLE with linked evidence.

Inputs
  --measurements  measurements.json written by `measure_geometry.py --selections ...`
                  (calibrated manual measurements + calibrated automatic door results)
  --observations  vlm_observations.json written by `vlm_observe.py` (optional)
  --rules         a rule pack JSON (see rule_packs/classroom_demo.json)

Rule types
  measurement : compare a calibrated value with a limit.
      {"id", "text", "type": "measurement", "source": "automatic"|"manual",
       "kind": "closed door"|"doorway" (automatic) or "name": "<measurement name>" (manual),
       "field": "width_m"|"height_m"|"value", "op": ">="|"<="|">"|"<", "limit": 0.9,
       "select": "all" (default: every matching object must comply) | "largest"}
  observation : a VLM yes/no answer must equal pass_if.
      {"id", "text", "type": "observation", "question": "<question id>", "pass_if": "no"}
  all         : PASS only if every listed rule passes; FAIL if any fails; else NOT ASSESSABLE.
      {"id", "text", "type": "all", "rules": ["<id>", ...]}

Optional fields on any rule (standards-based packs, e.g. rule_packs/standards_v1.json)
  "standard", "clause", "requirement"  where the limit comes from (shown in the report)
  "severity"        e.g. NSPIRE "Life-Threatening" / "Severe" / "Moderate" / "Low"
  "verified": false the limit still has to be checked against the official text
  "applies_to"      e.g. ["residential"]; with --space, rules for other space types are
                    listed as not applicable instead of being judged
  "per_leaf": true  divide a door width by its number of leaves (a pair of doors passes
                    if one leaf is wide enough)
  "subtract_m"      subtract an allowance, e.g. closed-leaf width -> conservative clear width
  "divide_by"       divide a manual value, e.g. 2 for the width of a pair of leaves
  "name_prefix"     match manual measurements whose name starts with this text
  "bound": "upper"  the value can only be too big (e.g. the automatic door outline includes the
                    jamb). With op >=: FAIL if even the upper bound misses the limit; PASS only
                    if value - "bound_allowance_m" still meets it; otherwise NOT ASSESSABLE.
Each finding also gets a RICS-style condition rating: 1 = PASS, 2 = FAIL (Moderate/Low or no
severity), 3 = FAIL (Severe/Life-Threatening), NI = not assessable.

A measured value within `relative_uncertainty` of its limit is NOT ASSESSABLE: the
measurement cannot tell which side of the limit the real value is on. The default (4%)
is about twice the median error measured on the test door; set it from your own
evaluation (evaluate_measurements.py). The engine never turns missing or unreliable
evidence into a PASS. Results support pre-screening, not legal certification.
"""
import argparse
import html
import json
import operator
from pathlib import Path

OPS = {'>=': operator.ge, '<=': operator.le, '>': operator.gt, '<': operator.lt}
PASS, FAIL, NA = 'PASS', 'FAIL', 'NOT ASSESSABLE'


META = ('standard', 'clause', 'requirement', 'severity', 'verified', 'applies_to')
SERIOUS = {'severe', 'life-threatening'}


def condition_rating(status, severity):
    if status == PASS:
        return '1'
    if status == FAIL:
        return '3' if str(severity or '').lower() in SERIOUS else '2'
    return 'NI'


def finding(rule, status, reason, **evidence):
    meta = {k: rule[k] for k in META if k in rule}
    return dict(id=rule['id'], text=rule.get('text', rule['id']), type=rule['type'],
                status=status, reason=reason, condition_rating=condition_rating(status, rule.get('severity')),
                **meta, **evidence)


def candidates_for(rule, measurements):
    if rule.get('source', 'automatic') == 'automatic':
        items = (measurements.get('automatic_doorways') or {}).get('results', [])
        kind = rule.get('kind')
        return [i for i in items if kind is None or i.get('kind', 'doorway') == kind
                or (kind == 'doorway' and 'kind' not in i)]
    prefix = rule.get('name_prefix')
    return [m for m in measurements.get('measurements', [])
            if (prefix is not None and str(m.get('name', '')).startswith(prefix)) or m.get('name') == rule.get('name')]


def evaluate_measurement(rule, measurements, relative_uncertainty):
    if rule.get('op') not in OPS:
        raise ValueError(f'{rule["id"]}: op must be one of {sorted(OPS)}.')
    field, limit = rule.get('field', 'value'), float(rule['limit'])
    items = candidates_for(rule, measurements)
    values = [(i, i.get(field)) for i in items if isinstance(i.get(field), (int, float))]
    if rule.get('per_leaf') or rule.get('subtract_m') or rule.get('divide_by'):
        adjusted = []
        for item, value in values:
            if rule.get('per_leaf'):
                value = value / max(1, int(item.get('leaves') or 1))
            if rule.get('divide_by'):
                value = value / float(rule['divide_by'])
            adjusted.append((item, value - float(rule.get('subtract_m', 0))))
        values = adjusted
    if rule.get('select', 'all') == 'largest' and values:
        # e.g. "the exit door" = the largest door found; smaller door-like detections
        # (a mislabelled podium, a cupboard) are listed but not judged by this rule.
        size = lambda i: (i.get('width_m') or 0) * (i.get('height_m') or 1) or (i.get('value') or 0)
        best = max((i for i, _ in values), key=size)
        ignored = [i.get('name') for i, _ in values if i is not best]
        values = [(i, v) for i, v in values if i is best]  # keep any per-leaf/allowance adjustment
    else:
        ignored = []
    if not values:
        reasons = sorted({i.get('reason', '') for i in items if i.get('reason')})
        return finding(rule, NA, 'No calibrated measurement available'
                       + (f': {reasons[0]}' if reasons else ' (object not found or scene not calibrated).'),
                       limit=limit, field=field)
    # Several matching objects: the rule must hold for each; report the worst.
    results = []
    for item, value in values:
        margin = abs(value - limit)
        evidence = dict(value=round(value, 4), limit=limit, field=field, object=item.get('name'),
                        source_frames=sorted({o['frame'] for o in item.get('observations', []) if 'frame' in o}
                                             | {e['frame'] for e in item.get('endpoints', []) if 'frame' in e}),
                        sources=sorted({o['source'] for o in item.get('observations', []) if 'source' in o}
                                       | {e['source'] for e in item.get('endpoints', []) if 'source' in e}))
        if rule.get('bound') == 'upper' and rule['op'] in ('>=', '>'):
            lower = value - float(rule.get('bound_allowance_m', 0))
            evidence['lower_bound'] = round(lower, 4)
            if not OPS[rule['op']](value * (1 + relative_uncertainty), limit):
                results.append(finding(rule, FAIL, f'Even the upper bound {value:.3f} is below {limit}.', **evidence))
            elif OPS[rule['op']](lower * (1 - relative_uncertainty), limit):
                results.append(finding(rule, PASS, f'Even the lower bound {lower:.3f} {rule["op"]} {limit}.', **evidence))
            else:
                results.append(finding(rule, NA, f'The true value lies between {lower:.3f} and {value:.3f}, '
                                       f'on both sides of the {limit} limit; measure the leaf directly.', **evidence))
            continue
        if item.get('bound') == 'lower' and rule['op'] in ('>=', '>'):
            evidence['lower_bound'] = round(value, 4)
            if OPS[rule['op']](value * (1 - relative_uncertainty), limit):
                results.append(finding(rule, PASS, f'Even the lower bound {value:.3f} {rule["op"]} {limit}.', **evidence))
            else:
                results.append(finding(rule, NA, f'Only a lower bound is known ({value:.3f}); it cannot show the '
                                       f'{limit} limit is met, and cannot show it is missed.', **evidence))
            continue
        if margin <= relative_uncertainty * abs(value):
            results.append(finding(rule, NA, f'{value:.3f} is within the ±{relative_uncertainty:.0%} measurement '
                                   f'uncertainty of the {limit} limit; cannot decide.', **evidence))
        elif OPS[rule['op']](value, limit):
            results.append(finding(rule, PASS, f'{value:.3f} {rule["op"]} {limit}', **evidence))
        else:
            results.append(finding(rule, FAIL, f'{value:.3f} does not satisfy {rule["op"]} {limit}', **evidence))
    order = {FAIL: 0, NA: 1, PASS: 2}
    worst = min(results, key=lambda r: order[r['status']])
    if ignored:
        worst['other_matching_objects_not_judged'] = ignored
    if len(results) > 1:
        worst['all_objects'] = [dict(object=r['object'], value=r['value'], status=r['status']) for r in results]
    return worst


def evaluate_observation(rule, observations):
    answer = (observations or {}).get('answers', {}).get(rule['question'])
    if not answer:
        return finding(rule, NA, 'No visual observation was made for this question.')
    evidence = dict(answer=answer['answer'], agreement=answer.get('agreement'),
                    source_frames=answer.get('frames', []), sources=answer.get('sources', []),
                    explanations=answer.get('explanations', [])[:3])
    if answer['answer'] not in ('yes', 'no'):
        return finding(rule, NA, 'Visual evidence was unclear or the views disagreed.', **evidence)
    if answer['answer'] == rule['pass_if']:
        return finding(rule, PASS, f'Observed answer "{answer["answer"]}".', **evidence)
    return finding(rule, FAIL, f'Observed answer "{answer["answer"]}"; required "{rule["pass_if"]}".', **evidence)


def evaluate_rules(pack, measurements, observations=None, space=None):
    relative_uncertainty = float(pack.get('relative_uncertainty', .04))
    findings, not_applicable = {}, []
    for rule in pack['rules']:
        if space and rule.get('applies_to') and space not in rule['applies_to']:
            not_applicable.append(dict(id=rule['id'], text=rule.get('text', rule['id']),
                                       applies_to=rule['applies_to'], standard=rule.get('standard')))
            continue
        if rule['type'] == 'measurement':
            findings[rule['id']] = evaluate_measurement(rule, measurements or {}, relative_uncertainty)
        elif rule['type'] == 'observation':
            findings[rule['id']] = evaluate_observation(rule, observations)
        elif rule['type'] == 'all':
            missing = [r for r in rule['rules'] if r not in findings and r not in {n['id'] for n in not_applicable}]
            if missing:
                raise ValueError(f'{rule["id"]}: rules {missing} must be defined before it.')
            parts = [findings[r] for r in rule['rules'] if r in findings]
            statuses = {p['status'] for p in parts}
            status = FAIL if FAIL in statuses else NA if (NA in statuses or not parts) else PASS
            reason = {PASS: 'All parts passed.', FAIL: 'At least one part failed.',
                      NA: 'At least one part could not be assessed.'}[status]
            findings[rule['id']] = finding(rule, status, reason, parts=[dict(id=p['id'], status=p['status']) for p in parts])
        else:
            raise ValueError(f'Unknown rule type: {rule["type"]}')
    results = list(findings.values())
    return dict(pack=pack.get('name', 'rules'), relative_uncertainty=relative_uncertainty, space=space,
                summary={s: sum(r['status'] == s for r in results) for s in (PASS, FAIL, NA)},
                findings=results, not_applicable=not_applicable,
                disclaimer='Decision support and pre-screening only; not legal certification or a '
                           'replacement for a qualified inspector.')


def html_report(report, run=None):
    colour = {PASS: '#1f8a4c', FAIL: '#c0392b', NA: '#8a6d1f'}
    rows = []
    for f in report['findings']:
        frames = ''
        if run is not None:
            for frame in f.get('source_frames', [])[:3]:
                path = Path(run) / 'frames' / f'frame_{frame:04d}.png'
                if path.is_file():
                    frames += f'<img src="{html.escape(path.resolve().as_uri())}" alt="frame {frame}">'
        detail = ''
        if 'value' in f:
            detail = f'Measured {f["value"]} ({f["field"]}) vs limit {f["limit"]}'
        elif 'answer' in f:
            detail = f'Answer: {f["answer"]}' + (f' — {html.escape(f["explanations"][0])}' if f.get('explanations') else '')
        cite = ' '.join(x for x in (f.get('standard'), f.get('clause')) if x)
        if cite and f.get('verified') is False:
            cite += ' (limit to verify)'
        severity = f'<br><small>Severity if failed: {html.escape(f["severity"])}</small>' if f.get('severity') else ''
        rows.append(f'<tr><td><b>{html.escape(f["text"])}</b><br><small>{html.escape(cite or f["id"])}</small>{severity}</td>'
                    f'<td style="color:{colour[f["status"]]};font-weight:700">{f["status"]}'
                    f'<br><small>Rating {f.get("condition_rating", "")}</small></td>'
                    f'<td>{html.escape(f["reason"])}<br><small>{html.escape(detail)}</small>'
                    f'<br><small>Frames: {f.get("source_frames", "—")}</small><div>{frames}</div></td></tr>')
    s = report['summary']
    na = report.get('not_applicable') or []
    na_html = ('<h3>Not applicable to this space (' + html.escape(str(report.get('space'))) + ')</h3><ul>'
               + ''.join(f'<li>{html.escape(n["text"])} — {html.escape(str(n.get("standard") or ""))}</li>' for n in na)
               + '</ul>') if na else ''
    return f'''<!DOCTYPE html><html><head><meta charset="utf-8"><title>Assessment report</title>
<style>body{{font:15px system-ui;margin:24px;color:#222}}table{{border-collapse:collapse;width:100%}}
td,th{{border:1px solid #ddd;padding:8px;vertical-align:top;text-align:left}}img{{height:120px;margin:4px 4px 0 0}}</style>
</head><body><h1>Assessment report — {html.escape(report["pack"])}</h1>
<p>{s[PASS]} PASS · {s[FAIL]} FAIL · {s[NA]} NOT ASSESSABLE · measurement uncertainty ±{report["relative_uncertainty"]:.0%}</p>
<table><tr><th>Rule</th><th>Result</th><th>Evidence</th></tr>{"".join(rows)}</table>
{na_html}<p><small>{html.escape(report["disclaimer"])}</small></p></body></html>'''


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--rules', type=Path, required=True)
    parser.add_argument('--measurements', type=Path, help='measurements.json from measure_geometry.py export')
    parser.add_argument('--observations', type=Path, help='vlm_observations.json from vlm_observe.py')
    parser.add_argument('--run', type=Path, help='Run folder, to show source frames in the HTML report')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--space', choices=['residential', 'commercial'],
                        help='Space type; rules for the other type are reported as not applicable')
    args = parser.parse_args()
    try:
        pack = json.loads(args.rules.read_text())
        measurements = json.loads(args.measurements.read_text()) if args.measurements else {}
        observations = json.loads(args.observations.read_text()) if args.observations else None
        report = evaluate_rules(pack, measurements, observations, args.space)
        if args.output.exists() and any(args.output.iterdir()):
            raise ValueError('Output folder is not empty. Choose a new one.')
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / 'report.json').write_text(json.dumps(report, indent=2))
        (args.output / 'report.html').write_text(html_report(report, args.run))
        for f in report['findings']:
            print(f'{f["status"]:15} {f["text"]} — {f["reason"]}')
        print(f'Saved {args.output / "report.html"}')
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.exit(1, f'Rule error: {error}\n')


if __name__ == '__main__':
    main()
