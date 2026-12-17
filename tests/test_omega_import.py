import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from diagnose_reconstruction import diagnose
from import_omega import import_omega
from integrate_3d import apply_frame_transform, frame_transforms

ROOT = Path(__file__).resolve().parents[1]


class OmegaTransformTest(unittest.TestCase):
    def test_balanced_portrait_grid(self):
        t = frame_transforms([(1080, 1920)], 'omega_balanced')[0]
        self.assertEqual(t['resized_size'], [384, 688])
        self.assertEqual(t['padding_ltrb'], [0, 0, 0, 0])

    def test_mixed_sizes_pad_to_common(self):
        ts = frame_transforms([(1080, 1920), (1920, 1080)], 'omega_max_size')
        self.assertEqual(ts[0]['geometry_size'], ts[1]['geometry_size'])
        self.assertEqual(ts[0]['geometry_size'], [512, 512])

    def test_extreme_aspect_rejected(self):
        with self.assertRaises(ValueError):
            frame_transforms([(100, 400)], 'omega_balanced')

    def test_matches_vendored_loader(self):
        try:
            sys.path.insert(0, str(ROOT / 'vendor/vggt-omega'))
            from vggt_omega.utils.load_fn import load_and_preprocess_images
        except ImportError:
            self.skipTest('torch/vendored Omega not available')
        rng = np.random.default_rng(1)
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for i, size in enumerate([(300, 500), (500, 300)]):
                path = Path(tmp) / f'{i}.png'
                Image.fromarray(rng.integers(0, 255, (size[1], size[0], 3), dtype=np.uint8)).save(path)
                paths.append(str(path))
            for mode in ['balanced', 'max_size']:
                theirs = load_and_preprocess_images(paths, mode=mode).numpy()
                ts = frame_transforms([Image.open(p).size for p in paths], 'omega_' + mode)
                for path, t, image in zip(paths, ts, theirs):
                    mine = np.asarray(apply_frame_transform(Image.open(path).convert('RGB'), t), dtype=int)
                    ref = np.rint(image.transpose(1, 2, 0) * 255).astype(int)
                    self.assertEqual(mine.shape, ref.shape)
                    self.assertLessEqual(np.abs(mine - ref).max(), 1)


class OmegaImportTest(unittest.TestCase):
    def test_round_trip_plane(self):
        """Cameras looking at the plane z=3: imported geometry must be consistent across views."""
        S, W, H = 4, 288, 512
        K = np.array([[300, 0, W / 2], [0, 300, H / 2], [0, 0, 1]], np.float32)
        y, x = np.indices((H, W))
        ext, dep = [], []
        for s in range(S):
            a = .04 * s
            R = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]], np.float32)
            C = np.array([.1 * s, 0, 0], np.float32)
            rays = np.stack(((x - W / 2) / 300, (y - H / 2) / 300, np.ones_like(x)), -1) @ R
            dep.append((3 - C[2]) / rays[..., 2])
            ext.append(np.hstack([R, (-R @ C)[:, None]]))
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / 'frames').mkdir()
            rng = np.random.default_rng(0)
            for s in range(S):
                Image.fromarray(rng.integers(0, 255, (900, 506, 3), dtype=np.uint8)).save(tmp / f'frames/{s:04d}.png')
            np.savez(tmp / 'raw.npz', depth=np.stack(dep).astype(np.float16),
                     depth_conf=(1 + rng.random((S, H, W)) * 4).astype(np.float16),
                     extrinsic=np.stack(ext), intrinsic=np.stack([K] * S))
            run = import_omega(tmp / 'raw.npz', tmp / 'frames', tmp / 'run', mode='omega_max_size')
            manifest = json.loads((run / 'input_manifest.json').read_text())
            self.assertTrue(all(Path(p).is_absolute() for p in manifest['normalized_images']))
            z = np.load(run / 'predictions.npz')
            self.assertEqual(z['images'].shape, (S, 3, H, W))
            self.assertAlmostEqual(float(np.median(z['world_points_from_depth'][..., 2])), 3.0, places=2)
            self.assertLess(diagnose(run)['multiview_consistency']['median_rel_depth_error_pct'], .2)
            with self.assertRaises(ValueError):          # wrong frame folder size
                (tmp / 'frames/0003.png').unlink()
                import_omega(tmp / 'raw.npz', tmp / 'frames', tmp / 'run2', mode='omega_max_size')


if __name__ == '__main__':
    unittest.main()
