"""One command from a phone video (or a folder of photos) to a reviewable run (VGGT-Omega, local).

video -> sharpest N frames -> VGGT-Omega (MPS/CPU, one window) -> import -> Grounding DINO + SAM
labels on the 3D points -> measurement page. Prints one line per stage, so the app can show progress.

    .venv/bin/python pipeline_video.py room.mov --output outputs/my_room --space residential
"""
import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROMPTS = {
    'residential': ('bed. sofa. chair. table. door. window. curtain. cabinet. lamp. television. ceiling fan. '
                    'air conditioner. picture frame. rug. stairs. railing. switch board. wall. floor. ceiling.'),
    'commercial': ('chair. desk. table. door. doorway. window. whiteboard. projector screen. podium. exit sign. '
                   'air conditioner. ceiling fan. cabinet. switch board. wall. floor. ceiling.'),
}


def duration(video):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(video)],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def copy_photos(folder, destination, limit):
    """A folder of photos instead of a video: skip panoramas, fix rotation, spread the pick evenly, shrink."""
    from PIL import Image, ImageOps
    names = sorted((f for f in folder.iterdir() if f.suffix.lower() in ('.jpg', '.jpeg', '.png', '.heic')),
                   key=lambda f: [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', f.name)])
    photos = []
    for f in names:
        image = ImageOps.exif_transpose(Image.open(f)).convert('RGB')
        if max(image.size) / min(image.size) <= 2:          # panoramas confuse the 3D model
            photos.append(image)
    if len(photos) < 2:
        raise SystemExit('Need at least 2 normal photos.')
    if len(photos) > limit:
        photos = [photos[round(i * (len(photos) - 1) / (limit - 1))] for i in range(limit)]
    destination.mkdir(parents=True, exist_ok=True)
    for i, image in enumerate(photos):
        image.thumbnail((1280, 1280))
        image.save(destination / f'{i:04d}.jpg', quality=92)
    return len(photos)


def stage(name, command, env=None):
    print(f'== {name}', flush=True)
    process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for line in process.stdout:
        if 'warn' in line.lower() or 'register_model' in line:
            continue
        print('   ' + line.rstrip(), flush=True)
    if process.wait() != 0:
        raise SystemExit(f'Stage failed: {name}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('video', type=Path, help='a video file, or a folder of photos')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--frames', type=int, default=36, help='36 is the tested maximum for a 16-24 GB Mac')
    parser.add_argument('--space', choices=sorted(PROMPTS), default='residential')
    parser.add_argument('--device', choices=['mps', 'cpu'], default='mps')
    args = parser.parse_args()
    output = args.output.resolve()
    if (output / 'scene.json').exists():
        raise SystemExit(f'{output} already exists; choose another name.')
    name = output.name
    work = ROOT / 'inputs' / 'uploads' / name
    py = sys.executable
    env = dict(os.environ, PYTORCH_ENABLE_MPS_FALLBACK='1')
    if args.video.is_dir():
        print('== 1/4 Preparing the photos', flush=True)
        print(f'   {copy_photos(args.video, work / "all", args.frames)} photos used', flush=True)
    else:
        fps = max(.2, round(args.frames / duration(args.video), 3))
        stage('1/4 Picking the sharpest frames', [py, 'extract_frames_fps.py', str(args.video), str(work / 'all'), '--fps', str(fps)])
    raw = ROOT / 'outputs' / f'omega_raw_{name}.npz'
    stage('2/4 Building the 3D model (VGGT-Omega, about 2 minutes)',
          ['nice', '-n', '10', py, 'omega/run_local.py', str(work / 'all'), str(raw), '--limit', str(args.frames),
           '--subset-dir', str(work / 'frames'), '--device', args.device], env)
    geometry = output.parent / f'{name}_geometry'
    stage('3/4 Preparing the 3D model', [py, 'import_omega.py', str(raw), str(work / 'frames'), str(geometry)])
    stage('4/4 Finding objects and placing them in 3D (about 3 minutes)',
          ['nice', '-n', '10', py, 'integrate_3d.py', '--predictions', str(geometry / 'predictions.npz'),
           '--prompt', PROMPTS[args.space], '--output', str(output)], env)
    (output / 'space.txt').write_text(args.space)
    print(f'== Done: {output}', flush=True)


if __name__ == '__main__':
    main()
