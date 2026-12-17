"""Take the sharpest frame in each 1/fps slot of a video (for dense VGGT-Omega runs)."""
import argparse
import json
from pathlib import Path

import cv2


def extract(video, destination, fps=2.0, quality=95):
    capture = cv2.VideoCapture(str(video))
    if not capture.isOpened():
        raise ValueError(f'Could not open video: {video}')
    rate = float(capture.get(cv2.CAP_PROP_FPS))
    slot_len = rate / fps
    best = {}
    index = 0
    while True:
        ok, bgr = capture.read()
        if not ok:
            break
        slot = int(index // slot_len)
        grey = cv2.cvtColor(cv2.resize(bgr, None, fx=0.5, fy=0.5), cv2.COLOR_BGR2GRAY)
        sharp = float(cv2.Laplacian(grey, cv2.CV_64F).var())
        if slot not in best or sharp > best[slot][1]:
            best[slot] = (index, sharp, bgr)
        index += 1
    capture.release()
    destination.mkdir(parents=True, exist_ok=True)
    records = []
    for number, slot in enumerate(sorted(best)):
        frame_index, sharp, bgr = best[slot]
        path = destination / f'{number:04d}.jpg'
        cv2.imwrite(str(path), bgr, [cv2.IMWRITE_JPEG_QUALITY, quality])
        records.append({'path': path.name, 'video_frame': frame_index,
                        'time_seconds': round(frame_index / rate, 3), 'sharpness': round(sharp, 1)})
    (destination / 'frames.json').write_text(json.dumps({'video': str(video), 'fps': fps, 'frames': records}, indent=1))
    return records


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('video', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--fps', type=float, default=2.0)
    args = parser.parse_args()
    records = extract(args.video, args.output, args.fps)
    print(f'{len(records)} frames -> {args.output}')
