import unittest

import numpy as np

from refine_geometry import fuse_voxels, support_counts


class RefinementTests(unittest.TestCase):
    def setUp(self):
        self.e = np.tile(np.eye(3, 4), (3, 1, 1))
        self.e[:, 0, 3] = [.2, 0, -.2]
        self.k = np.tile(np.array([[10., 0, 3], [0, 10., 2], [0, 0, 1]]), (3, 1, 1))
        self.depth = np.full((3, 5, 7), 2.)
        y, x = np.indices((5, 7))
        self.points = np.stack([np.stack(((x - 3) * .2 - e[0, 3],
                                          (y - 2) * .2, np.full_like(x, 2.)), axis=-1)
                                for e in self.e])
        self.valid = np.ones((3, 5, 7), bool)

    def votes(self, xyz, points=None):
        return support_counts(1, np.array([xyz]), np.array([[3, 2]]),
                              self.points if points is None else points, self.depth,
                              self.e, self.k, self.valid)

    def test_translated_views_agree_on_plane_but_reject_depth_outlier(self):
        self.assertEqual(self.votes([0., 0, 2])[0], 2)
        self.assertEqual(self.votes([0., 0, 1])[0], 0)
        self.assertEqual(self.votes([0., 0, -1])[0], 0)

    def test_invalid_target_support_and_self_view_do_not_vote(self):
        self.valid[[0, 2]] = False
        self.assertEqual(self.votes([0., 0, 2])[0], 0)

    def test_round_trip_rejects_inconsistent_target_geometry(self):
        wrong = self.points.copy()
        wrong[:, :, :, 0] += 1.
        self.assertEqual(self.votes([0., 0, 2], wrong)[0], 0)

    def test_voxel_fusion_averages_and_keeps_strongest_label(self):
        xyz = np.array([[.1, .1, .1], [.3, .1, .1], [2., 0, 0]])
        rgb = np.array([[0, 0, 0], [100, 100, 100], [255, 0, 0]], np.uint8)
        fused, colors, labels = fuse_voxels(xyz, rgb, np.array([1, 2, 3]),
                                          np.array([1., 3., 1.]), 1.)
        np.testing.assert_allclose(fused[0], [.25, .1, .1])
        np.testing.assert_array_equal(colors[0], [75, 75, 75])
        np.testing.assert_array_equal(labels, [2, 3])
        with self.assertRaises(ValueError):
            fuse_voxels(xyz, rgb, labels, np.ones(3), 0)


if __name__ == '__main__':
    unittest.main()
