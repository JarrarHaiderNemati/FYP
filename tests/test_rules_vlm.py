import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image

from rules import evaluate_rules, html_report
from vlm_observe import combine, observe, parse_answer

PACK = json.loads((Path(__file__).resolve().parent.parent / 'rule_packs/classroom_demo.json').read_text())


def measurements(width=1.75, height=2.10):
    door = dict(name='Closed double door 1', kind='closed door', status='ESTIMATED', width_m=width, height_m=height,
                observations=[dict(frame=14, source='video.mov#t=47s')])
    return dict(automatic_doorways=dict(results=[door]), measurements=[])


def observations(obstructed='no', sign='yes', damaged='no'):
    return dict(answers={q: dict(answer=a, agreement=1., frames=[14], sources=['video.mov#t=47s'], explanations=['x'])
                         for q, a in (('door_obstructed', obstructed), ('exit_sign_visible', sign),
                                      ('door_damaged', damaged))})


class RuleTests(unittest.TestCase):
    def status(self, report, rule):
        return next(f for f in report['findings'] if f['id'] == rule)['status']

    def test_all_pass_with_evidence(self):
        report = evaluate_rules(PACK, measurements(), observations())
        self.assertEqual(self.status(report, 'exit_ok'), 'PASS')
        width = next(f for f in report['findings'] if f['id'] == 'door_width')
        self.assertEqual(width['source_frames'], [14])
        self.assertIn('PASS', html_report(report))

    def test_fail_and_uncertainty_band(self):
        self.assertEqual(self.status(evaluate_rules(PACK, measurements(width=.80), observations()), 'door_width'), 'FAIL')
        self.assertEqual(self.status(evaluate_rules(PACK, measurements(width=.80), observations()), 'exit_ok'), 'FAIL')
        # 0.91 m is within 4% of the 0.90 m limit: too close to call.
        self.assertEqual(self.status(evaluate_rules(PACK, measurements(width=.91), observations()), 'door_width'),
                         'NOT ASSESSABLE')

    def test_largest_selects_exit_door_but_all_is_strict(self):
        data = measurements()
        data['automatic_doorways']['results'].append(dict(name='podium mislabelled as door', kind='closed door',
                                                           width_m=.81, height_m=1.36, observations=[dict(frame=20)]))
        report = evaluate_rules(PACK, data, observations())
        width = next(f for f in report['findings'] if f['id'] == 'door_width')
        self.assertEqual(width['status'], 'PASS')
        self.assertEqual(width['other_matching_objects_not_judged'], ['podium mislabelled as door'])
        strict = json.loads(json.dumps(PACK))
        strict['rules'][0].pop('select')
        self.assertEqual(self.status(evaluate_rules(strict, data, observations()), 'door_width'), 'FAIL')

    def test_missing_or_unclear_evidence_never_passes(self):
        report = evaluate_rules(PACK, {}, None)
        self.assertEqual(report['summary']['PASS'], 0)
        self.assertEqual(self.status(report, 'exit_ok'), 'NOT ASSESSABLE')
        report = evaluate_rules(PACK, measurements(), observations(obstructed='unclear'))
        self.assertEqual(self.status(report, 'door_clear'), 'NOT ASSESSABLE')
        self.assertEqual(self.status(report, 'exit_ok'), 'NOT ASSESSABLE')
        report = evaluate_rules(PACK, measurements(), observations(obstructed='yes'))
        self.assertEqual(self.status(report, 'exit_ok'), 'FAIL')


class VlmTests(unittest.TestCase):
    def test_parse_and_combine(self):
        self.assertEqual(parse_answer('Sure! {"answer": "No", "confidence": 0.9, "explanation": "clear"}')['answer'], 'no')
        self.assertEqual(parse_answer('I think it is blocked')['answer'], 'unclear')
        yes = dict(answer='yes', confidence=.9)
        no = dict(answer='no', confidence=.9)
        self.assertEqual(combine([yes, yes, yes, no])[0], 'yes')
        self.assertEqual(combine([yes, no])[0], 'unclear')
        self.assertEqual(combine([dict(answer='yes', confidence=.2)])[0], 'unclear')

    def test_observe_uses_detected_door_frames_and_records_failures(self):
        with tempfile.TemporaryDirectory() as name:
            run = Path(name)
            frames = []
            for i, labels in enumerate([['chair'], ['door'], ['door', 'chair']]):
                Image.new('RGB', (8, 8)).save(run / f'{i}.png')
                (run / f'd{i}.json').write_text(json.dumps(dict(detections=[dict(label=l) for l in labels])))
                frames.append(dict(image=f'{i}.png', source=f'v#t={i}', detections=f'd{i}.json'))
            (run / 'scene.json').write_text(json.dumps(dict(frames=frames)))
            calls = []

            def ask(prompt, path):
                calls.append(Path(path).name)
                if path.name == '2.png':
                    raise OSError('timeout')
                return '{"answer": "no", "confidence": 0.95, "explanation": "nothing in front"}'

            result = observe(run, dict(door_obstructed=dict(prompt='blocked?', objects=['door'])), ask)
            self.assertEqual(calls, ['1.png', '2.png'])          # only frames showing a door
            answer = result['answers']['door_obstructed']
            self.assertEqual(answer['answer'], 'unclear')         # one of two views failed: no majority
            self.assertIn('failed', answer['explanations'][1])


class PhraseLabelTests(unittest.TestCase):
    def test_one_phrase_per_box(self):
        import torch
        from detect_segment import best_phrase_detections, phrase_spans

        class Tokenizer:
            vocab = {3242: 'chair', 2622: 'project', 2953: '##or', 3898: 'screen', 2341: 'door'}

            def decode(self, ids):
                return ' '.join(self.vocab[i] for i in ids).replace(' ##', '')

        ids = [101, 3242, 1012, 2622, 2953, 3898, 1012, 2341, 1012, 102]
        self.assertEqual([s for s, _ in phrase_spans(ids, Tokenizer())], ['chair', 'projector screen', 'door'])
        probs = torch.zeros(3, len(ids))
        probs[0, 1] = .6
        probs[1, 5], probs[1, 7] = .5, .45     # screen beats door: one label, not 'screen door'
        probs[2, 7] = .2                       # below threshold
        boxes, scores, labels = best_phrase_detections(probs, torch.tensor([[.5, .5, .2, .4]] * 3), ids,
                                                       Tokenizer(), .3, 100, 200)
        self.assertEqual(labels, ['chair', 'projector screen'])
        for got, want in zip(boxes[0].tolist(), [40., 60., 60., 140.]):
            self.assertAlmostEqual(got, want, places=4)


if __name__ == '__main__':
    unittest.main()


class BaselineTests(unittest.TestCase):
    def test_parse_and_compare(self):
        from baseline_vlm import parse_metres, run_baseline
        self.assertEqual(parse_metres('{"estimate_m": 2.3, "explanation": "x"}'), 2.3)
        self.assertEqual(parse_metres('About 215 cm tall'), 2.15)
        self.assertIsNone(parse_metres('cannot tell'))
        with tempfile.TemporaryDirectory() as name:
            run = Path(name)
            Image.new('RGB', (8, 8)).save(run / '0.png')
            (run / 'scene.json').write_text(json.dumps(dict(frames=[dict(image='0.png')] * 3)))
            answers = iter(['{"estimate_m": 2.4}', '{"estimate_m": 2.0}', 'no idea'])
            result = run_baseline(run, dict(reference=dict(name='door width', length_m=1.75),
                                            targets=[dict(name='door height', truth_m=2.1)], frames=[0, 1, 2],
                                            pipeline={'door height': 2.066}), lambda p, i: next(answers))
            row = result['results'][0]
            self.assertEqual(row['vlm_estimate_m'], 2.4)       # median of the two usable answers (upper)
            self.assertEqual(row['vlm_abs_error_cm'], 30.0)
            self.assertEqual(row['pipeline_abs_error_cm'], 3.4)
