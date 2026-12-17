import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image

from measure_geometry import (angle_degrees, endpoint, evaluate, export_report,
                              load_run, prepare_page)


def pick(x, y, frame=0):
    return dict(frame=frame, x=x, y=y)


class MeasurementTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.run = Path(self.temp.name)
        points = np.array([[[[0, 0, 1], [3, 0, 1]], [[0, 4, 1], [3, 4, 1]]]], dtype=np.float32)
        np.savez(self.run / 'predictions.npz', world_points=points,
                 world_points_conf=np.ones((1, 2, 2)), images=np.ones((1, 3, 2, 2)))
        Image.new('RGB', (2, 2), 'white').save(self.run / 'rgb.png')
        transform = dict(original_size=[2, 2], resized_size=[2, 2],
                         crop_xyxy=[0, 0, 2, 2], padding_ltrb=[0, 0, 0, 0])
        (self.run / 'scene.json').write_text(json.dumps(dict(predictions='predictions.npz',
            confidence_percentile=0, frames=[dict(image='rgb.png', source='source.jpg', transform=transform)])))
        self.data = load_run(self.run)
        self.selection = dict(schema_version=1, scene_id=self.data['scene_id'],
            reference=dict(points=[pick(0, 0), pick(1, 0)], length_m=6, tolerance_m=.03),
            measurements=[dict(name='held-out width', kind='distance',
                               points=[pick(0, 0), pick(0, 1)], ground_truth_m=8)])

    def test_known_scale_held_out_measurement_and_reference_tolerance(self):
        report = evaluate(self.data, self.selection)
        self.assertEqual(report['calibration']['metres_per_unit'], 2)
        measurement = report['measurements'][0]
        self.assertEqual(measurement['value'], 8)
        self.assertEqual(measurement['absolute_error'], 0)
        self.assertEqual(measurement['reference_tolerance_contribution_m'], .04)
        self.assertEqual(measurement['endpoints'][1]['original_xy'], [0, 1])
        self.assertEqual(measurement['endpoints'][0]['source'], 'source.jpg')

    def test_missing_scale_and_scale_invariant_angle(self):
        self.selection['reference'] = None
        self.selection['measurements'].append(dict(kind='angle', points=[pick(1, 0), pick(0, 0), pick(0, 1)]))
        report = evaluate(self.data, self.selection)
        self.assertEqual(report['measurements'][0]['status'], 'NOT ASSESSABLE')
        self.assertIsNone(report['measurements'][0]['value'])
        self.assertEqual(report['measurements'][1]['value'], 90)
        with self.assertRaises(ValueError):
            angle_degrees([0, 0, 0], [0, 0, 0], [1, 0, 0])

    def test_invalid_padded_low_confidence_and_fractional_pixels_rejected(self):
        for p in (pick(-1, 0), pick(0, 2), pick(0, 0, 1), pick(.5, 0), pick(True, 0)):
            with self.assertRaises(ValueError):
                endpoint(self.data, p)
        self.data['valid'][0, 0, 0] = False
        with self.assertRaisesRegex(ValueError, 'invalid, low-confidence or in padding'):
            endpoint(self.data, pick(0, 0))

    def test_wrong_scene_and_reference_reuse_are_rejected(self):
        self.selection['scene_id'] = 'wrong'
        with self.assertRaisesRegex(ValueError, 'does not match'):
            evaluate(self.data, self.selection)
        self.selection['scene_id'] = self.data['scene_id']
        self.selection['measurements'][0]['points'] = [pick(1, 0), pick(0, 0)]
        with self.assertRaisesRegex(ValueError, 'different dimension'):
            evaluate(self.data, self.selection)

    def test_degenerate_reference_bad_length_and_tolerance_rejected(self):
        for value in (0, -1, float('nan')):
            self.selection['reference']['length_m'] = value
            with self.assertRaises(ValueError):
                evaluate(self.data, self.selection)
        self.selection['reference']['length_m'] = 6
        self.selection['reference']['tolerance_m'] = 6
        with self.assertRaises(ValueError):
            evaluate(self.data, self.selection)
        self.selection['reference']['tolerance_m'] = 0
        self.selection['reference']['points'] = [pick(0, 0), pick(0, 0)]
        with self.assertRaises(ValueError):
            evaluate(self.data, self.selection)

    def test_metric_export_and_page_full_resolution_payload(self):
        output = self.run / 'metric'
        export_report(self.data, self.selection, output)
        header, binary = (output / 'scene_metres.ply').read_bytes().split(b'end_header\n', 1)
        self.assertIn(b'element vertex 4', header)
        # First point's z becomes 2 m; second point's x becomes 6 m.
        self.assertEqual(float(np.frombuffer(binary[8:12], dtype='<f4')[0]), 2)
        self.assertEqual(float(np.frombuffer(binary[19:23], dtype='<f4')[0]), 6)
        with self.assertRaises(ValueError):
            export_report(self.data, self.selection, output)
        page = prepare_page(self.data).read_text()
        self.assertIn(self.data['scene_id'], page)
        self.assertNotIn('/*MEASUREMENT_DATA*/', page)
        self.assertIn('Download selections', page)


if __name__ == '__main__':
    unittest.main()
