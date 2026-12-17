"""Call the deployed VGGT-Omega service directly with your Modal login (no proxy tokens needed).

    omega/.venv/bin/python omega/run_remote.py inputs/omega_1521_2fps outputs/omega_raw_1521.npz
"""
import io
import sys
import time
from pathlib import Path

import modal
import numpy as np

frames, output = Path(sys.argv[1]), Path(sys.argv[2])
paths = sorted(p for p in frames.iterdir() if p.suffix.lower() in {'.jpg', '.jpeg', '.png'})
if output.exists():
    sys.exit(f'{output} already exists')
service = modal.Cls.from_name('vggt-omega-recon', 'VGGTOmegaService')()
print(f'Sending {len(paths)} frames from {frames} as one window...', flush=True)
start = time.time()
data = service.reconstruct.remote([p.read_bytes() for p in paths], return_full=True)
archive = np.load(io.BytesIO(data), allow_pickle=False)
if 'depth' not in archive.files or archive['depth'].shape[0] != len(paths):
    sys.exit('Unexpected reply: redeploy omega/modal_vggt_omega.py')
output.parent.mkdir(parents=True, exist_ok=True)
output.write_bytes(data)
print(f'Saved {output}: {len(data) / 1e6:.0f} MB in {time.time() - start:.0f}s, depth {archive["depth"].shape}')
