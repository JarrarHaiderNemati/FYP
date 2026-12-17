import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image

from integrate_3d import (apply_frame_transform, frame_transforms, fuse_frame, load_geometry,
                          original_rgb, valid_points, validate_alignment, write_ply, write_viewer)


class IntegrationTests(unittest.TestCase):
    def test_portrait_crop_selects_original_rows_and_excludes_cropped_object(self):
        transform = frame_transforms([(518, 1036)])[0]
        self.assertEqual(transform['crop_xyxy'], [0, 259, 518, 777])
        mask = np.zeros((1036, 518), np.uint8)
        mask[300:400, 20:40] = 255
        mapped = np.array(apply_frame_transform(Image.fromarray(mask), transform, mask=True))
        self.assertEqual(mapped.shape, (518, 518))
        self.assertEqual(int((mapped > 0).sum()), 2000)
        self.assertTrue((mapped[41:141, 20:40] == 255).all())
        mask[:] = 0
        mask[:100] = 255
        self.assertFalse(np.array(apply_frame_transform(Image.fromarray(mask), transform, mask=True)).any())

    def test_mixed_aspect_padding_is_background_for_masks_and_white_for_rgb(self):
        landscape, portrait = frame_transforms([(1036, 518), (518, 1036)])
        self.assertEqual(landscape['resized_size'], [518, 252])
        self.assertEqual(landscape['padding_ltrb'], [0, 133, 0, 133])
        self.assertEqual(portrait['padding_ltrb'], [0, 0, 0, 0])
        support = np.array(apply_frame_transform(Image.new('L', (1036, 518), 255), landscape, mask=True))
        self.assertFalse(support[:133].any())
        self.assertTrue((support[133:385] == 255).all())
        self.assertFalse(support[385:].any())
        rgb = np.array(apply_frame_transform(Image.new('RGB', (1036, 518), (5, 6, 7)), landscape))
        self.assertEqual(rgb[0, 0].tolist(), [255, 255, 255])

    def test_pad_mode_preserves_portrait_content_and_binary_masks(self):
        transform = frame_transforms([(259, 518)], 'pad')[0]
        self.assertEqual(transform['resized_size'], [252, 518])
        self.assertEqual(transform['padding_ltrb'], [133, 0, 133, 0])
        mask = np.zeros((518, 259), np.uint8)
        mask[:100] = 255
        mapped = np.array(apply_frame_transform(Image.fromarray(mask), transform, mask=True))
        self.assertEqual(set(np.unique(mapped)), {0, 255})
        self.assertTrue((mapped[:100, 133:385] == 255).all())
        self.assertFalse(mapped[:, :133].any())

    def test_full_resolution_mask_is_lifted_after_transform(self):
        with tempfile.TemporaryDirectory() as name:
            directory = Path(name)
            transform = frame_transforms([(518, 1036)])[0]
            mask = np.zeros((1036, 518), np.uint8)
            mask[300, 15] = 255
            Image.fromarray(mask).save(directory / 'mask.png')
            points = np.zeros((518, 518, 3))
            points[41, 15] = [4, 5, 6]
            ids, _, objects = fuse_frame(points, np.ones((518, 518), bool),
                [dict(label='door', confidence=.9, mask_score=.9, mask='mask.png')],
                directory, {}, {}, transform)
            self.assertEqual(objects[0]['bbox_min'], [4, 5, 6])
            self.assertEqual(objects[0]['point_count'], 1)
            self.assertEqual(ids[41, 15], 1)
            self.assertTrue((directory / 'aligned_masks/mask.png').is_file())

    def test_exif_orientation_and_wrong_cached_frames_are_checked(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / 'original.jpg'
            image = Image.new('RGB', (120, 80), (50, 100, 150))
            exif = image.getexif()
            exif[274] = 6
            image.save(path, exif=exif)
            original = original_rgb(path)
            self.assertEqual(original.size, (80, 120))
            transforms = frame_transforms([original.size])
            rgb = np.array(apply_frame_transform(original, transforms[0]))[None]
            validate_alignment([path], transforms, rgb)
            with self.assertRaisesRegex(ValueError, 'does not match VGGT'):
                validate_alignment([path], transforms, np.zeros_like(rgb))
            with self.assertRaisesRegex(ValueError, 'frame count'):
                validate_alignment([path, path], transforms, rgb)

    def test_mask_selects_exact_corresponding_3d_pixel_and_overlap_winner(self):
        with tempfile.TemporaryDirectory() as name:
            directory = Path(name)
            points = np.arange(12, dtype=np.float32).reshape(2, 2, 3)
            Image.fromarray(np.array([[255, 0], [255, 0]], dtype=np.uint8)).save(directory / 'chair.png')
            Image.fromarray(np.array([[255, 255], [0, 0]], dtype=np.uint8)).save(directory / 'table.png')
            records = [dict(label='table', confidence=.4, mask_score=.8, mask='table.png'),
                       dict(label='chair', confidence=.9, mask_score=.9, mask='chair.png')]
            valid = np.array([[True, True], [False, True]])
            ids, colors, objects = fuse_frame(points, valid, records, directory, {}, {})
            self.assertEqual(ids.tolist(), [[1, 2], [0, 0]])
            self.assertEqual(objects[0]['point_count'], 1)
            self.assertEqual(objects[0]['bbox_min'], points[0, 0].tolist())
            self.assertEqual(objects[1]['bbox_max'], points[0, 1].tolist())
            self.assertEqual(colors[1, 0].tolist(), [130, 130, 130])

    def test_misaligned_mask_is_rejected(self):
        with tempfile.TemporaryDirectory() as name:
            directory = Path(name)
            Image.new('L', (3, 3), 255).save(directory / 'mask.png')
            with self.assertRaisesRegex(ValueError, 'not aligned'):
                fuse_frame(np.zeros((2, 2, 3)), np.ones((2, 2), bool),
                           [dict(label='chair', confidence=.9, mask_score=.9, mask='mask.png')],
                           directory, {}, {})

    def test_confidence_filters_nan_and_nonpositive(self):
        points = np.ones((1, 2, 3, 3))
        points[0, 0, 0, 0] = np.nan
        confidence = np.array([[[10., 0., 1.], [2., 3., np.nan]]])
        valid, cutoff = valid_points(points, confidence, 50)
        self.assertEqual(cutoff, 2.)
        self.assertEqual(valid.tolist(), [[[False, False, False], [True, True, False]]])
        with self.assertRaises(ValueError):
            valid_points(points, np.zeros_like(confidence), 0)

    def test_archive_uses_depth_geometry_and_preserves_frame_axis(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / 'predictions.npz'
            points = np.arange(12).reshape(1, 2, 2, 3)
            np.savez(path, world_points_from_depth=points, depth_conf=np.ones((1, 2, 2)),
                     images=np.full((1, 3, 2, 2), .5), pose_enc_list=None)
            actual, _, rgb = load_geometry(path)
            np.testing.assert_array_equal(actual, points)
            self.assertEqual(rgb.shape, (1, 2, 2, 3))
            self.assertEqual(rgb[0, 0, 0].tolist(), [128, 128, 128])
            np.savez(path, world_points=points, world_points_conf=np.ones((1, 2, 2)),
                     images=np.ones((2, 3, 2, 2)))
            with self.assertRaisesRegex(ValueError, 'do not match'):
                load_geometry(path)

    def test_ply_records_and_viewer_payload(self):
        with tempfile.TemporaryDirectory() as name:
            directory = Path(name)
            xyz = np.array([[1, 2, 3], [4, 5, 6]], dtype=np.float32)
            rgb = np.array([[20, 40, 60], [80, 100, 120]], dtype=np.uint8)
            ids = np.array([0, 1])
            write_ply(directory / 'cloud.ply', xyz, rgb, ids)
            header, binary = (directory / 'cloud.ply').read_bytes().split(b'end_header\n', 1)
            self.assertIn(b'element vertex 2', header)
            self.assertEqual(len(binary), 2 * 19)
            self.assertEqual(int.from_bytes(binary[15:19], 'little'), 0)
            self.assertEqual(int.from_bytes(binary[34:38], 'little'), 1)
            write_viewer(directory / 'viewer.html', xyz, rgb, rgb, ids,
                         [{'id': 1, 'label': '</script>', 'color': [1, 2, 3]}])
            html = (directory / 'viewer.html').read_text()
            payload = html.split('const data=', 1)[1].split(';\nconst canvas=', 1)[0]
            self.assertNotIn('</script>', payload)
            self.assertEqual(json.loads(payload)['legend'][0]['label'], '</script>')


if __name__ == '__main__':
    unittest.main()
