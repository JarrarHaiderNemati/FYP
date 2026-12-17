import unittest

import numpy as np

from automatic_doorways import calibrated_automatic
from closed_doors import is_leaf_label, join_leaves, measure_door_set

SIZE = 200
TRANSFORM = dict(original_size=[SIZE, SIZE], resized_size=[SIZE, SIZE], crop_xyxy=[0, 0, SIZE, SIZE],
                 mode='crop', padding_ltrb=[0, 0, 0, 0], geometry_size=[SIZE, SIZE])
K = np.array([[200., 0, 100], [0, 200., 100], [0, 0, 1]])


def scene(rotation=np.eye(3), depth=2.0):
    """Camera looks along +z at a wall at `depth`. Returns world points, extrinsic."""
    y, x = np.indices((SIZE, SIZE)).astype(float)
    camera = np.stack([(x - 100) / 200 * depth, (y - 100) / 200 * depth, np.full(x.shape, depth)], -1)
    t = np.array([.3, -.2, .5])
    extrinsic = np.hstack([rotation, t[:, None]])
    world = (camera - t) @ rotation          # X_w = R^T (X_c - t)
    return world, extrinsic


def door_mask():
    mask = np.zeros((SIZE, SIZE), bool)
    # Pixel boundaries 59.5..139.5 and 19.5..179.5 -> 0.8 x 1.6 units at depth 2.
    mask[20:180, 60:140] = True
    return mask


class ClosedDoorTests(unittest.TestCase):
    def test_known_size_recovered(self):
        world, extrinsic = scene()
        r = measure_door_set(door_mask(), TRANSFORM, world, np.ones((SIZE, SIZE), bool), extrinsic, K)
        self.assertEqual(r['status'], 'CANDIDATE', r)
        self.assertAlmostEqual(r['width_relative'], .8, places=6)
        self.assertAlmostEqual(r['height_relative'], 1.6, places=6)

    def test_rotated_camera_gives_same_size(self):
        a = .4
        rotation = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
        world, extrinsic = scene(rotation)
        r = measure_door_set(door_mask(), TRANSFORM, world, np.ones((SIZE, SIZE), bool), extrinsic, K)
        self.assertEqual(r['status'], 'CANDIDATE', r)
        self.assertAlmostEqual(r['width_relative'], .8, places=6)
        self.assertAlmostEqual(r['height_relative'], 1.6, places=6)

    def test_small_bump_ignored_but_ragged_edge_refused(self):
        world, extrinsic = scene()
        valid = np.ones((SIZE, SIZE), bool)
        bumped = door_mask()
        bumped[60:66, 140:146] = True          # a piece of frame stuck to one edge
        r = measure_door_set(bumped, TRANSFORM, world, valid, extrinsic, K)
        self.assertEqual(r['status'], 'CANDIDATE', r)
        self.assertAlmostEqual(r['width_relative'], .8, places=6)
        ragged = door_mask()
        for y in range(20, 180, 4):
            ragged[y:y + 2, 140:150] = True     # half the edge is jagged
        self.assertIn('not straight', measure_door_set(ragged, TRANSFORM, world, valid, extrinsic, K)['reason'])

    def test_boundary_and_non_planar_refused(self):
        world, extrinsic = scene()
        valid = np.ones((SIZE, SIZE), bool)
        touching = door_mask()
        touching[0:20, 60:140] = True
        self.assertIn('boundary', measure_door_set(touching, TRANSFORM, world, valid, extrinsic, K)['reason'])
        bent = world.copy()
        bent[:, 100:, 2] += np.linspace(0, .6, SIZE - 100)   # door swung open on one side
        self.assertEqual(measure_door_set(door_mask(), TRANSFORM, bent, valid, extrinsic, K)['status'], 'NOT ASSESSABLE')

    def test_leaf_labels_and_joining(self):
        self.assertTrue(is_leaf_label('door door frame'))
        self.assertFalse(is_leaf_label('doorway door frame'))
        self.assertFalse(is_leaf_label('door frame'))
        self.assertTrue(is_leaf_label('door'))
        boxes = [[554, 532, 982, 1406], [183, 539, 569, 1380], [100, 100, 150, 300]]
        groups = join_leaves(boxes, 1080)
        self.assertIn([1, 0], groups)            # the two leaves of one double door
        self.assertIn([2], groups)                # a separate small door stays alone

    def test_calibration_adds_height(self):
        automatic = dict(results=[dict(status='CANDIDATE', width_relative=.5, height_relative=.6)])
        out = calibrated_automatic(automatic, dict(metres_per_unit=3.5, scale_tolerance=0))
        self.assertAlmostEqual(out['results'][0]['width_m'], 1.75)
        self.assertAlmostEqual(out['results'][0]['height_m'], 2.1)
        out = calibrated_automatic(automatic, None)
        self.assertIsNone(out['results'][0]['height_m'])


if __name__ == '__main__':
    unittest.main()
