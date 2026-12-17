import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image

from ground_objects import associate, ground_run


class GroundingTests(unittest.TestCase):
    def observation(self, frame, label='chair', offset=0):
        return dict(frame=frame, label=label,
                    points=np.array([[0, 0, 1], [.1, 0, 1], [.2, 0, 1]]) + offset)

    def test_cross_view_merge_but_same_frame_and_distant_objects_separate(self):
        observations = [self.observation(0), self.observation(0, offset=3),
                        self.observation(1), self.observation(1, offset=3),
                        self.observation(2, label='table')]
        instances = associate(observations, .05, min_points=3)
        self.assertEqual(len(instances), 3)
        self.assertEqual([item['instance_id'] for item in observations], [1, 2, 1, 2, 3])
        self.assertEqual(instances[0]['frames'], {0, 1})

    def test_ambiguous_matches_and_sparse_geometry_are_not_forced(self):
        observations = [self.observation(0), self.observation(0), self.observation(1)]
        self.assertEqual(len(associate(observations, .05, min_points=3)), 3)
        sparse = [self.observation(0)]
        self.assertEqual(associate(sparse, .05, min_points=4), [])
        self.assertEqual(sparse[0]['status'], 'insufficient_geometry')
        for size in (0, -1, float('nan')):
            with self.assertRaises(ValueError):
                associate([], size)

    def test_saved_run_produces_deduplicated_instances_and_evidence(self):
        with tempfile.TemporaryDirectory() as name:
            run = Path(name)
            # Two identical views of one selected surface, plus one invalid point.
            xyz = np.array([[[0, 0, 1], [1, 0, 1]], [[0, 1, 1], [1, 1, 1]]], float)
            confidence = np.ones((2, 2, 2))
            confidence[:, 1, 1] = 0
            np.savez(run / 'predictions.npz', world_points=np.stack([xyz, xyz]),
                     world_points_conf=confidence, images=np.ones((2, 3, 2, 2)))
            frames = []
            for i in range(2):
                directory = run / f'frame_{i}'
                directory.mkdir()
                Image.new('RGB', (2, 2), 'white').save(directory / 'rgb.png')
                Image.new('L', (2, 2), 255).save(directory / 'mask.png')
                (directory / 'detections.json').write_text(json.dumps(dict(detections=[
                    dict(label='door', confidence=.9, mask_score=.95, mask='mask.png', box_xyxy=[0, 0, 2, 2])
                ])))
                frames.append(dict(image=f'frame_{i}/rgb.png', source=f'original_{i}.jpg',
                    detections=f'frame_{i}/detections.json', transform=dict(original_size=[2, 2],
                    resized_size=[2, 2], crop_xyxy=[0, 0, 2, 2], padding_ltrb=[0, 0, 0, 0])))
            (run / 'scene.json').write_text(json.dumps(dict(predictions=str(run / 'predictions.npz'),
                frames=frames, confidence_percentile=0, units='relative')))
            result = ground_run(run, voxel_size=.1, min_points=3)
            self.assertEqual(result['instance_count'], 1)
            self.assertEqual(result['grounded_points'], 6)
            instance = result['instances'][0]
            self.assertEqual(instance['point_count'], 3)
            self.assertEqual(instance['frames'], [0, 1])
            self.assertEqual(instance['evidence'][1]['source'], 'original_1.jpg')
            ids = np.load(run / 'grounding/instance_ids.npy')
            self.assertTrue((ids[:, 1, 1] == 0).all())
            self.assertTrue((run / 'grounding/object_001.ply').is_file())
            with self.assertRaisesRegex(ValueError, 'already exists'):
                ground_run(run)


if __name__ == '__main__':
    unittest.main()
