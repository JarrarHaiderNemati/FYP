"""Run a small installed official VGGT kitchen example in its Viser viewer."""
import argparse
import gc
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys

import numpy as np
import torch


def serve(root, output, arrays, port):
    os.environ.setdefault('MPLCONFIGDIR', str(output / 'matplotlib_cache'))
    sys.path.insert(0, str(Path(__file__).parent / '.reference_dependencies'))
    sys.path.insert(0, str(root))
    demo = runpy.run_path(str(root / 'demo_viser.py'), run_name='reference_viewer')
    from viser import _client_autobuild
    original_check = _client_autobuild._check_viser_yarn_running
    def check_development_server():
        try:
            return original_check()
        except PermissionError:
            # Process enumeration is unavailable in this execution environment.
            # Use Viser's shipped frontend; no process access is needed to serve it.
            if not (_client_autobuild.build_dir / 'index.html').is_file():
                raise
            return False
    _client_autobuild._check_viser_yarn_running = check_development_server
    original_server = demo['viser'].ViserServer
    def local_server(*positional, **keywords):
        keywords['host'] = '127.0.0.1'
        return original_server(*positional, **keywords)
    demo['viser'].ViserServer = local_server
    demo['viser_wrapper'](arrays, port=port, init_conf_threshold=25.,
                          image_folder=str(output / 'images'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vggt-root', type=Path, default=Path.home() / 'Downloads/vggt')
    parser.add_argument('--output', type=Path, default=Path(__file__).parent / 'outputs/reference_kitchen_6')
    parser.add_argument('--port', type=int, default=8766)
    parser.add_argument('--reuse', action='store_true', help='Open saved predictions without rerunning inference')
    args = parser.parse_args()
    root, output = args.vggt_root.resolve(), args.output.resolve()
    if args.reuse:
        with np.load(output / 'predictions.npz', allow_pickle=False) as archive:
            arrays = {key: archive[key] for key in archive.files}
        serve(root, output, arrays, args.port)
        return
    if output.exists():
        raise ValueError('Choose a new output directory to preserve earlier runs.')
    sources = [root / 'examples/kitchen/images' / f'{i:02d}.png' for i in (0, 4, 8, 12, 16, 20)]
    if not all(p.is_file() for p in sources):
        raise ValueError('The six official kitchen images are missing.')
    checkpoint = root / '.cache/torch/hub/checkpoints/model.pt'
    if not checkpoint.is_file():
        raise ValueError('Installed VGGT checkpoint is missing.')
    output.mkdir(parents=True)
    inputs = output / 'images'
    inputs.mkdir()
    for source in sources:
        shutil.copy2(source, inputs / source.name)
    commit = subprocess.check_output(['git', '-C', str(root), 'rev-parse', 'HEAD'], text=True).strip()
    (output / 'source.json').write_text(json.dumps(dict(
        repository='https://github.com/facebookresearch/vggt', local_commit=commit,
        images=[str(p) for p in sources], subset='6 of the 25 official kitchen images',
        preprocessing='official load_and_preprocess_images default crop',
        model='VGGT-1B', device='cpu', cpu_threads=2,
        local_changes='Existing CPU/MPS compatibility changes in model autocast and demo device selection; '
        'no custom geometry refinement, masks or labels.'), indent=2))
    sys.path.insert(0, str(root))
    from vggt.models.vggt import VGGT
    from vggt.utils.load_fn import load_and_preprocess_images
    from vggt.utils.pose_enc import pose_encoding_to_extri_intri
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    print('Loading official VGGT-1B checkpoint on CPU (2 compute threads)...', flush=True)
    model = VGGT()
    model.load_state_dict(torch.load(checkpoint, map_location='cpu', weights_only=True))
    model.eval()
    images = load_and_preprocess_images([str(inputs / p.name) for p in sources])
    print(f'Running official kitchen subset: {tuple(images.shape)}', flush=True)
    with torch.inference_mode():
        predictions = model(images)
        extrinsic, intrinsic = pose_encoding_to_extri_intri(predictions['pose_enc'], images.shape[-2:])
    predictions['extrinsic'], predictions['intrinsic'] = extrinsic, intrinsic
    arrays = {key: value.float().cpu().numpy()[0] for key, value in predictions.items()
              if isinstance(value, torch.Tensor)}
    np.savez_compressed(output / 'predictions.npz', **arrays)
    del predictions, model, images, extrinsic, intrinsic
    gc.collect()
    print('Predictions saved; model released. Loading the official Viser viewer...', flush=True)
    serve(root, output, arrays, args.port)


if __name__ == '__main__':
    main()
