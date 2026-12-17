"""Ask a vision-language model (Qwen-VL) yes/no questions about the original frames.

The VLM is used only for SEMANTIC observations (obstruction, damage, signage), never
for measurements. Each question is asked separately for several source frames and the
answers are combined: the result is "yes"/"no" only when enough frames agree; otherwise
"unclear", which the rule engine turns into NOT ASSESSABLE.

Works with any OpenAI-compatible chat endpoint that accepts images, e.g. Qwen2.5-VL /
Qwen3-VL served by vLLM on Modal. Configure with environment variables (never put keys
in code or chat):
    VLM_BASE_URL   e.g. https://<workspace>--qwen-vl.modal.run/v1
    VLM_API_KEY    the key that endpoint expects (optional for an open local server)
    VLM_MODEL      model name the server reports, e.g. Qwen/Qwen2.5-VL-7B-Instruct

Usage:
    .venv/bin/python vlm_observe.py outputs/door_1521_pad21 --rules rule_packs/classroom_demo.json \\
        --output outputs/door_1521_pad21/vlm_observations.json
"""
import argparse
import base64
import io
import json
import os
import re
import urllib.request
from pathlib import Path

from PIL import Image

ANSWER_FORMAT = ('Answer ONLY with JSON: {"answer": "yes" | "no" | "unclear", '
                 '"confidence": 0-1, "explanation": "<one short sentence about what you see>"}. '
                 'Say "unclear" if the image does not show enough to decide.')


def encode_image(path, max_side=1024):
    with Image.open(path) as image:
        image = image.convert('RGB')
        image.thumbnail((max_side, max_side))
        buffer = io.BytesIO()
        image.save(buffer, format='JPEG', quality=90)
    return 'data:image/jpeg;base64,' + base64.b64encode(buffer.getvalue()).decode()


def openai_client(base_url, api_key, model, timeout=120):
    """Return ask(prompt, image_path) -> raw text, using an OpenAI-compatible endpoint."""
    url = base_url.rstrip('/') + '/chat/completions'

    def ask(prompt, image_path):
        body = dict(model=model, temperature=0, max_tokens=200, messages=[dict(role='user', content=[
            dict(type='image_url', image_url=dict(url=encode_image(image_path))),
            dict(type='text', text=prompt)])])
        request = urllib.request.Request(url, data=json.dumps(body).encode(), method='POST',
                                         headers={'Content-Type': 'application/json',
                                                  **({'Authorization': f'Bearer {api_key}'} if api_key else {})})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read())['choices'][0]['message']['content']
    return ask


def parse_answer(text):
    """Extract {"answer", "confidence", "explanation"}; anything unparseable is 'unclear'."""
    match = re.search(r'\{.*\}', text or '', re.S)
    try:
        data = json.loads(match.group(0)) if match else {}
    except json.JSONDecodeError:
        data = {}
    answer = str(data.get('answer', '')).strip().lower()
    if answer not in ('yes', 'no', 'unclear'):
        answer = 'unclear'
    try:
        confidence = min(max(float(data.get('confidence', 0)), 0), 1)
    except (TypeError, ValueError):
        confidence = 0.
    return dict(answer=answer, confidence=confidence, explanation=str(data.get('explanation', ''))[:300])


def combine(per_frame, min_agreement=.75, min_confidence=.5):
    """Majority over confident yes/no answers; 'unclear' unless a clear majority exists."""
    decided = [a for a in per_frame if a['answer'] in ('yes', 'no') and a['confidence'] >= min_confidence]
    if not decided:
        return 'unclear', 0.
    yes = sum(a['answer'] == 'yes' for a in decided)
    top, count = ('yes', yes) if yes >= len(decided) - yes else ('no', len(decided) - yes)
    agreement = count / len(per_frame)
    return (top if agreement >= min_agreement else 'unclear'), round(agreement, 3)


def frames_for(question, run, scene, max_frames):
    """Pick source frames: frames where a matching object was detected, else spread evenly."""
    frames = scene['frames']
    wanted = [w.lower() for w in question.get('objects', [])]
    chosen = []
    if wanted:
        for i, frame in enumerate(frames):
            if 'detections' not in frame:
                continue
            records = json.loads((run / frame['detections']).read_text())['detections']
            if any(any(w in r['label'].lower() for w in wanted) for r in records):
                chosen.append(i)
    if not chosen:
        chosen = list(range(len(frames)))
    if len(chosen) > max_frames:
        step = len(chosen) / max_frames
        chosen = [chosen[int(k * step)] for k in range(max_frames)]
    return chosen


def observe(run, questions, ask, max_frames=5):
    run = Path(run)
    scene = json.loads((run / 'scene.json').read_text())
    answers = {}
    for qid, question in questions.items():
        per_frame = []
        for i in frames_for(question, run, scene, max_frames):
            frame = scene['frames'][i]
            try:
                parsed = parse_answer(ask(f'{question["prompt"]}\n{ANSWER_FORMAT}', run / frame['image']))
            except OSError as error:   # network/server problem: record, do not guess
                parsed = dict(answer='unclear', confidence=0., explanation=f'VLM request failed: {error}')
            per_frame.append(dict(frame=i, source=frame['source'], **parsed))
        answer, agreement = combine(per_frame)
        answers[qid] = dict(question=question['prompt'], answer=answer, agreement=agreement,
                            frames=[a['frame'] for a in per_frame], sources=[a['source'] for a in per_frame],
                            explanations=[f'frame {a["frame"]}: {a["answer"]} — {a["explanation"]}' for a in per_frame],
                            per_frame=per_frame)
    return dict(run=str(run), answers=answers,
                note='VLM answers are semantic observations, not measurements. Review the cited frames.')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('run', type=Path)
    parser.add_argument('--rules', type=Path, required=True, help='Rule pack containing a "questions" section')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--max-frames', type=int, default=5)
    args = parser.parse_args()
    base_url, model = os.environ.get('VLM_BASE_URL'), os.environ.get('VLM_MODEL')
    if not base_url or not model:
        parser.exit(1, 'Set VLM_BASE_URL and VLM_MODEL (and VLM_API_KEY if needed) for your Qwen-VL endpoint.\n')
    if args.output.exists():
        parser.exit(1, 'Output file exists; choose a new name.\n')
    questions = json.loads(args.rules.read_text()).get('questions', {})
    result = observe(args.run, questions, openai_client(base_url, os.environ.get('VLM_API_KEY'), model), args.max_frames)
    result['model'] = model
    args.output.write_text(json.dumps(result, indent=2))
    for qid, a in result['answers'].items():
        print(f'{qid}: {a["answer"]} (agreement {a["agreement"]}, frames {a["frames"]})')
    print(f'Saved {args.output}')


if __name__ == '__main__':
    main()
