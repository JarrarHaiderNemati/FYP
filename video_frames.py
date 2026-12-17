"""Choose a small, reproducible set of clear frames from a room walkthrough."""
from pathlib import Path

import cv2
import numpy as np

VIDEO_EXTENSIONS = {'.mp4', '.mov', '.m4v', '.avi', '.mkv', '.webm'}


def select_video_frames(path, destination, count=12):
    """Sample the timeline, favour sharp frames, and avoid near duplicates."""
    if count < 1:
        raise ValueError('Frame count must be positive.')
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise ValueError(f'Could not open video: {path}')
    try:
        total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = float(capture.get(cv2.CAP_PROP_FPS))
        if total < 1 or not np.isfinite(fps) or fps <= 0:
            raise ValueError('Video must report a valid frame count and frame rate.')
        # Bound decoding cost while taking several candidates from each time interval.
        sample_count = min(total, max(count * 12, 24), 240)
        indices = sorted(set(np.linspace(0, total - 1, sample_count, dtype=int).tolist()))
        candidates = []
        for index in indices:
            capture.set(cv2.CAP_PROP_POS_FRAMES, index)
            ok, bgr = capture.read()
            if not ok or bgr is None:
                continue
            grey = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            small = cv2.resize(grey, (64, 64), interpolation=cv2.INTER_AREA)
            sharpness = float(cv2.Laplacian(grey, cv2.CV_64F).var())
            candidates.append((index, bgr, small, sharpness))
        if not candidates:
            raise ValueError('No readable frames found in video.')
        # One sharp candidate per time interval preserves coverage of the walk.
        chosen = []
        min_gap = max(1, int(total / count * 0.4))
        for group in np.array_split(np.arange(len(candidates)), min(count, len(candidates))):
            ranked = sorted((candidates[int(i)] for i in group), key=lambda item: item[3], reverse=True)
            for candidate in ranked:
                if all(abs(candidate[0] - prior[0]) >= min_gap and
                       np.mean(np.abs(candidate[2].astype(np.int16) - prior[2].astype(np.int16))) >= 4
                       for prior in chosen):
                    chosen.append(candidate)
                    break
        if not chosen:
            chosen = [max(candidates, key=lambda item: item[3])]
        destination.mkdir(parents=True, exist_ok=True)
        records = []
        for number, (index, bgr, _, sharpness) in enumerate(sorted(chosen, key=lambda item: item[0])):
            frame_path = destination / f'{number:04d}.png'
            if not cv2.imwrite(str(frame_path), bgr):
                raise OSError(f'Could not save selected frame: {frame_path}')
            records.append({'path': str(frame_path), 'video_frame': index,
                            'time_seconds': round(index / fps, 3), 'sharpness': round(sharpness, 2)})
        return records
    finally:
        capture.release()
