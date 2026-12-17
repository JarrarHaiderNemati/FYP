"""Score the VLM's defect answers against hand labels on single photos.

Each photo is asked every question that applies to it (ground_truth.json lists them).
Reports, per question and overall: accuracy on decided answers, how often the VLM said
"unclear", false alarms (said yes, truth no) and misses (said no, truth yes).

    VLM_BASE_URL=http://localhost:11434/v1 VLM_MODEL=qwen2.5vl:7b VLM_API_KEY=ollama \\
    .venv/bin/python vlm_photo_eval.py eval_data/house_photos_2026-12-15 \\
        --rules rule_packs/standards_v1.json --output outputs/vlm_photo_eval_house
"""
import argparse
import json
import os
from pathlib import Path

from vlm_observe import ANSWER_FORMAT, openai_client, parse_answer


def score(records):
    """records: list of dict(question, truth, answer). Returns per-question and total tables."""
    def tally(rows):
        t = dict(n=len(rows), tp=0, tn=0, fp=0, fn=0, unclear=0)
        for r in rows:
            if r['answer'] not in ('yes', 'no'):
                t['unclear'] += 1
            elif r['truth'] == 'yes':
                t['tp' if r['answer'] == 'yes' else 'fn'] += 1
            else:
                t['fp' if r['answer'] == 'yes' else 'tn'] += 1
        decided = t['tp'] + t['tn'] + t['fp'] + t['fn']
        t['accuracy_decided'] = round((t['tp'] + t['tn']) / decided, 3) if decided else None
        t['false_alarm_rate'] = round(t['fp'] / (t['fp'] + t['tn']), 3) if t['fp'] + t['tn'] else None
        t['recall'] = round(t['tp'] / (t['tp'] + t['fn']), 3) if t['tp'] + t['fn'] else None
        t['unclear_rate'] = round(t['unclear'] / t['n'], 3) if t['n'] else None
        return t
    questions = sorted({r['question'] for r in records})
    return dict(per_question={q: tally([r for r in records if r['question'] == q]) for q in questions},
                total=tally(records))


def markdown(summary, model):
    lines = [f'# VLM defect test on single photos ({model})', '',
             '| Question | Photos | Correct (decided) | Unclear | False alarms | Missed defects | Defects found |',
             '|---|---|---|---|---|---|---|']
    rows = list(summary['per_question'].items()) + [('**all**', summary['total'])]
    for q, t in rows:
        acc = '—' if t['accuracy_decided'] is None else f"{t['accuracy_decided']:.0%}"
        found = '—' if t['recall'] is None else f"{t['tp']}/{t['tp'] + t['fn']}"
        lines.append(f"| {q} | {t['n']} | {acc} | {t['unclear']} | {t['fp']} | {t['fn']} | {found} |")
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('photos', type=Path)
    parser.add_argument('--rules', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    questions = json.loads(args.rules.read_text())['questions']
    labels = json.loads((args.photos / 'ground_truth.json').read_text())['labels']
    model = os.environ['VLM_MODEL']
    ask = openai_client(os.environ['VLM_BASE_URL'], os.environ.get('VLM_API_KEY'), model)
    args.output.mkdir(parents=True, exist_ok=True)
    cache_path = args.output / 'answers.json'
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    records = []
    for photo, truth in sorted(labels.items()):
        for question, expected in truth.items():
            if expected is None or question not in questions:
                continue
            key = f'{photo}|{question}'
            if key not in cache:
                try:
                    raw = ask(f'{questions[question]["prompt"]}\n{ANSWER_FORMAT}', args.photos / photo)
                    cache[key] = parse_answer(raw)
                except Exception as error:  # record and continue; counted as unclear
                    cache[key] = dict(answer='error', confidence=0, explanation=str(error)[:200])
                cache_path.write_text(json.dumps(cache, indent=1))
                print(photo, question, cache[key]['answer'], flush=True)
            records.append(dict(photo=photo, question=question, truth=expected, **cache[key]))
    summary = score(records)
    (args.output / 'records.json').write_text(json.dumps(records, indent=1))
    (args.output / 'summary.json').write_text(json.dumps(dict(model=model, **summary), indent=1))
    (args.output / 'summary.md').write_text(markdown(summary, model))
    print(markdown(summary, model))


if __name__ == '__main__':
    main()
