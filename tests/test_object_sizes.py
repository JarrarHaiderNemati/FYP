import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from room_geometry import object_sizes  # noqa: E402


class ObjectSizeTests(unittest.TestCase):
    def test_box_size_in_metres_aligned_with_floor(self):
        rng = np.random.default_rng(1)
        h = w = 100
        points = np.zeros((2, h, w, 3))
        ids = np.zeros((2, h, w), dtype=np.int32)
        # floor: z = 0 plane over 6 x 6 units, on the top half of each frame
        points[:, :50] = np.c_[rng.uniform(-3, 3, (2 * 50 * w, 2)), np.zeros(2 * 50 * w)].reshape(2, 50, w, 3)
        ids[:, :50] = 1
        # object: 2.0 x 1.0 x 0.5 box rotated 30 degrees about the vertical, standing on the floor
        local = rng.uniform([-1, -.5, 0], [1, .5, .5], (2 * 50 * w, 3))
        c, s = np.cos(np.pi / 6), np.sin(np.pi / 6)
        rotated = local @ np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])
        points[:, 50:] = rotated.reshape(2, 50, w, 3)
        ids[:, 50:] = 2
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            (run / 'grounding').mkdir()
            np.save(run / 'grounding/instance_ids.npy', ids)
            (run / 'grounding/instances.json').write_text(json.dumps(dict(instances=[
                dict(id=1, label='floor'), dict(id=2, label='table')])))
            data = dict(run=run, points=points, valid=np.ones((2, h, w), bool))
            rows = object_sizes(data, metres_per_unit=2.0)
            # the same box can set the scale: known height 1.0 m -> 2.0 m per model unit
            from measure_geometry import box_calibration
            cal = box_calibration(data, dict(instance_id=2, dimension='height', length_m=1.0))
        self.assertAlmostEqual(cal['metres_per_unit'], 2.0, delta=0.1)
        self.assertEqual([r['label'] for r in rows], ['table'])   # floor/wall/ceiling are skipped
        r = rows[0]
        self.assertAlmostEqual(r['width_m'], 4.0, delta=0.15)
        self.assertAlmostEqual(r['depth_m'], 2.0, delta=0.1)
        self.assertAlmostEqual(r['height_m'], 1.0, delta=0.05)
        self.assertEqual(r['views'], 2)


if __name__ == '__main__':
    unittest.main()
