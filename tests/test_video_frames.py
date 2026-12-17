from pathlib import Path
import tempfile
import unittest

import cv2
import numpy as np

from video_frames import select_video_frames


class VideoFrameTests(unittest.TestCase):
    def test_selects_ordered_distinct_frames_and_records_timestamps(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            video = root / 'walk.avi'
            writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*'MJPG'), 10, (96, 72))
            self.assertTrue(writer.isOpened())
            rng = np.random.default_rng(42)
            for section in range(3):
                frame = rng.integers(0, 256, (72, 96, 3), dtype=np.uint8)
                for _ in range(10):
                    writer.write(frame)
            writer.release()
            selected = select_video_frames(video, root / 'frames', 3)
            self.assertEqual(len(selected), 3)
            self.assertEqual(sorted(item['video_frame'] for item in selected),
                             [item['video_frame'] for item in selected])
            self.assertTrue(all(Path(item['path']).is_file() for item in selected))
            self.assertTrue(all(abs(item['time_seconds'] - item['video_frame'] / 10) < .001
                                for item in selected))

    def test_invalid_video_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaisesRegex(ValueError, 'Could not open video'):
                select_video_frames(Path(temporary) / 'missing.mp4', Path(temporary) / 'frames')


class PhotoFolderTests(unittest.TestCase):
    def test_photo_folder_skips_panoramas_and_spreads_the_pick(self):
        from PIL import Image
        from pipeline_video import copy_photos
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            photos = root / 'photos'
            photos.mkdir()
            Image.new('RGB', (900, 300)).save(photos / 'photo - 1.jpeg')      # panorama
            for i in range(2, 12):
                Image.new('RGB', (300, 400), (i * 20, 0, 0)).save(photos / f'photo - {i}.jpeg')
            self.assertEqual(copy_photos(photos, root / 'out', 5), 5)
            names = sorted(p.name for p in (root / 'out').iterdir())
            self.assertEqual(names, ['0000.jpg', '0001.jpg', '0002.jpg', '0003.jpg', '0004.jpg'])
            first, last = (Image.open(root / 'out' / n).getpixel((5, 5))[0] for n in ('0000.jpg', '0004.jpg'))
            self.assertLess(first, 60)      # photo 2 (first normal one)
            self.assertGreater(last, 200)   # photo 11 (last one)
