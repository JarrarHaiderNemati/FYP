import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image

from evaluate_measurements import evaluate_cases, markdown, write_outputs
from measure_geometry import load_run


def pick(x, y, frame=0):
    return dict(frame=frame, x=x, y=y)


def make_run(folder):
    """4x4 grid; point (x, y) sits at (x, y, 1) relative units, i.e. 0.5 m per unit."""
    folder.mkdir()
    ys, xs = np.mgrid[0:4, 0:4]
    points = np.stack([xs, ys, np.ones_like(xs)], -1)[None].astype(np.float32)
    np.savez(folder / 'predictions.npz', world_points=points,
             world_points_conf=np.ones((1, 4, 4)), images=np.ones((1, 3, 4, 4)))
    Image.new('RGB', (4, 4), 'white').save(folder / 'rgb.png')
    transform = dict(original_size=[4, 4], resized_size=[4, 4], crop_xyxy=[0, 0, 4, 4], padding_ltrb=[0, 0, 0, 0])
    (folder / 'scene.json').write_text(json.dumps(dict(predictions='predictions.npz', confidence_percentile=0,
        frames=[dict(image='rgb.png', source='src.jpg', transform=transform)])))
    return load_run(folder)


class EvaluateMeasurementTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.run = self.root / 'run'
        self.data = make_run(self.run)

    def selections(self, held_out_truth=(1.0, 1.5)):
        return dict(schema_version=1, scene_id=self.data['scene_id'],
                    reference=dict(name='table', points=[pick(0, 0), pick(1, 0)], length_m=0.5),
                    measurements=[
                        dict(name='door', kind='distance', points=[pick(0, 0), pick(0, 2)], ground_truth_m=held_out_truth[0]),
                        dict(name='window', kind='distance', points=[pick(0, 3), pick(3, 3)], ground_truth_m=held_out_truth[1]),
                        dict(name='no tape', kind='distance', points=[pick(1, 1), pick(2, 2)]),
                        dict(name='corner', kind='angle', points=[pick(1, 0), pick(0, 0), pick(0, 1)])])

    def test_perfect_geometry_gives_zero_error_and_zero_scale_spread(self):
        rows, summary = evaluate_cases([(self.run, self.selections(), 'synthetic')])
        # 3 known dims -> leave-one-out 3*2 estimates; designated reference tests the other 2.
        self.assertEqual(sum(r['protocol'] == 'leave-one-out' for r in rows), 6)
        self.assertEqual(sum(r['protocol'] == 'designated' for r in rows), 2)
        self.assertAlmostEqual(summary['by_label']['synthetic']['leave-one-out']['mae_cm'], 0, places=4)
        self.assertAlmostEqual(summary['per_case'][0]['scale_cv_percent'], 0, places=4)

    def test_wrong_tape_reading_shows_up_as_error_and_scale_spread(self):
        # The door really is 2 units = 1.0 m; claim 1.1 m.
        rows, summary = evaluate_cases([(self.run, self.selections((1.1, 1.5)), 'synthetic')])
        designated = [r for r in rows if r['protocol'] == 'designated' and r['dimension'] == 'door'][0]
        self.assertAlmostEqual(designated['estimate_m'], 1.0, places=5)
        self.assertAlmostEqual(designated['signed_error_m'], -0.1, places=5)
        self.assertGreater(summary['per_case'][0]['scale_cv_percent'], 1)
        self.assertGreater(summary['by_label']['synthetic']['leave-one-out']['mae_cm'], 0)

    def test_needs_two_known_dimensions_and_matching_scene(self):
        sel = self.selections()
        sel['measurements'] = []
        with self.assertRaisesRegex(ValueError, 'at least 2'):
            evaluate_cases([(self.run, sel, 'x')])
        sel = self.selections()
        sel['scene_id'] = 'other'
        with self.assertRaisesRegex(ValueError, 'does not match'):
            evaluate_cases([(self.run, sel, 'x')])

    def test_outputs_written_and_not_overwritten(self):
        rows, summary = evaluate_cases([(self.run, self.selections(), 'A'), (self.run, self.selections(), 'B')])
        self.assertEqual(set(summary['by_label']), {'A', 'B'})
        out = self.root / 'eval'
        write_outputs(rows, summary, out)
        for name in ('estimates.csv', 'summary.json', 'summary.md'):
            self.assertTrue((out / name).is_file())
        self.assertIn('| A |', markdown(summary))
        with self.assertRaisesRegex(ValueError, 'not empty'):
            write_outputs(rows, summary, out)


if __name__ == '__main__':
    unittest.main()
