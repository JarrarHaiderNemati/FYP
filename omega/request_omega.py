"""Send a folder of frames to the deployed VGGT-Omega Modal endpoint as ONE window.

Credentials come from your own shell (never paste them into files or chat):
    export MODAL_ENDPOINT_URL=https://<workspace>--vggt-omega-recon-reconstruct-window.modal.run
    export MODAL_PROXY_TOKEN_ID=wk-...
    export MODAL_PROXY_TOKEN_SECRET=ws-...
    .venv/bin/python omega/request_omega.py inputs/omega_1520_2fps outputs/omega_raw_1520.npz

The server must be the project copy omega/modal_vggt_omega.py (it adds return_full).
Then convert with import_omega.py.
"""
import argparse
import io
import os
from pathlib import Path
import sys
import time

import numpy as np
import requests

IMAGE_SUFFIXES = {'.jpg', '.jpeg', '.png'}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('frames', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--retries', type=int, default=3)
    args = parser.parse_args()
    missing = [k for k in ('MODAL_ENDPOINT_URL', 'MODAL_PROXY_TOKEN_ID', 'MODAL_PROXY_TOKEN_SECRET')
               if not os.environ.get(k)]
    if missing:
        parser.error('Set these in your terminal first: ' + ', '.join(missing))
    paths = sorted(p for p in args.frames.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)
    if not paths:
        parser.error('No frames found.')
    if args.output.exists():
        parser.error('Output exists; choose a new file.')
    headers = {'Modal-Key': os.environ['MODAL_PROXY_TOKEN_ID'],
               'Modal-Secret': os.environ['MODAL_PROXY_TOKEN_SECRET']}
    data = {'return_full': '1'}
    print(f'Sending {len(paths)} frames as one window (a cold start can take several minutes)...', flush=True)
    for attempt in range(1, args.retries + 1):
        files = [(f'frame_{i:05d}', (p.name, p.read_bytes(), 'image/jpeg')) for i, p in enumerate(paths)]
        try:
            start = time.time()
            response = requests.post(os.environ['MODAL_ENDPOINT_URL'], files=files, data=data,
                                     headers=headers, timeout=45 * 60)
            if response.status_code >= 400:
                print(f'Server said {response.status_code}: {response.text[:800]}', file=sys.stderr)
            response.raise_for_status()
            archive = np.load(io.BytesIO(response.content), allow_pickle=False)
            if 'depth' not in archive.files:
                sys.exit('The endpoint returned the old point-cloud format. Redeploy omega/modal_vggt_omega.py.')
            if archive['depth'].shape[0] != len(paths):
                sys.exit(f'Expected {len(paths)} frames back, got {archive["depth"].shape[0]}.')
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_bytes(response.content)
            print(f'Saved {args.output} ({len(response.content) / 1e6:.1f} MB, {time.time() - start:.0f}s); '
                  f'depth {archive["depth"].shape}')
            return
        except requests.RequestException as error:
            print(f'Attempt {attempt} failed: {error}', file=sys.stderr)
            time.sleep(10 * attempt)
    sys.exit('All attempts failed.')


if __name__ == '__main__':
    main()
