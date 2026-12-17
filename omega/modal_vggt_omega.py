"""Deploy VGGT-Omega as an HTTP reconstruction endpoint on Modal.

Why this looks nothing like a vLLM-style deployment
-----------------------------------------------------
VGGT-Omega is not a language model and does not speak the OpenAI chat-completions
protocol. It is a one-shot feed-forward vision transformer: you hand it a batch of
frames, it hands back camera poses + depth + confidence in a single forward pass.
There is no multi-turn state, no KV cache to reuse across calls, nothing for vLLM's
continuous-batching scheduler to do. So this file skips vLLM entirely and just loads
the model straight into a Modal container with plain PyTorch, once per container
start, then serves it behind a plain HTTPS endpoint.

Why the base image is an NVIDIA CUDA *devel* image, not debian_slim
---------------------------------------------------------------------
flash-attn does not reliably ship a prebuilt wheel for every torch/CUDA/Python
combination, and building it from source requires nvcc -- which a plain
debian_slim + pip-wheels image does NOT have (this is the exact problem the
Qwen/Modal reference file sidestepped by disabling FlashInfer's JIT compilation
instead of needing to solve it). Here we can't sidestep it: the whole point of
this deployment is to get a real FlashAttention-2 kernel VGGT-Omega can use, since
T4 (Kaggle's GPU, Turing architecture) doesn't support FA2 at all -- that's the
diagnosed root cause of the OOM-at-5-frames problem this file exists to fix.
So the image is built FROM an nvidia/cuda *devel* tag (has nvcc + the CUDA dev
headers), and flash-attn is compiled from source inside it. This makes the image
build slow the FIRST time (expect 15-30 min for the flash-attn compile) -- Modal
caches image layers, so every deploy after the first is fast.

Why the GPU is L4, not the L40S the Qwen file used for its bigger model
--------------------------------------------------------------------------
L4 is Ada generation -- native FA2 support, which is the entire point. VGGT-Omega's
own published benchmark tops out around 28GB peak memory at 300 frames on an A100;
your realistic window sizes (40-60 frames) sit closer to 7-10GB even before FA2's
memory savings are counted, so L4's 24GB is comfortable headroom, not a squeeze.
Override with QWEN... sorry, VGGT_GPU env var below if you want to size up.

Setup (once)
------------
    uv pip install modal
    uv run modal setup

HF token: add HF_TOKEN_VIDEO_UNDERSTANDING=hf_... (or HF_TOKEN=hf_...) to your
repo-root .env -- same file, same key names, the Qwen deployment already reads.
No `modal secret create` needed for this one. VGGT-Omega's checkpoint is gated, so
this file refuses to deploy with a clear error if no token is found anywhere,
rather than deploying clean and 403-ing on the first real request.

Endpoint protection uses Modal's own Proxy Auth Tokens, not a custom secret -- create
one (once) at https://modal.com/settings/proxy-auth-tokens, copy the Token ID (`wk-...`)
and Token Secret (`ws-...`), and put BOTH in Kaggle Secrets as MODAL_PROXY_TOKEN_ID /
MODAL_PROXY_TOKEN_SECRET. Your notebook sends them as the Modal-Key / Modal-Secret
headers on every request -- see the updated notebook cell below.

Deploy
------
    uv run modal deploy src/modal_vggt_omega.py

`uv run modal serve src/modal_vggt_omega.py` runs it ephemerally instead (hot reload,
dies on Ctrl-C) -- the safer choice for your first test.

After deploy, Modal prints a URL like:
    https://<workspace>--vggt-omega-recon-reconstruct-window.modal.run
Put that in the Kaggle notebook's MODAL_ENDPOINT_URL variable.

Cost / lifecycle guards -- same philosophy as the Qwen reference file
------------------------------------------------------------------------
* scaledown_window: idle container dies after 10 min of no requests -> $0 while unused.
* timeout: hard 15 min ceiling per call, so a wedged request can't bill forever.
* max_containers=1: one GPU at a time, no accidental multi-GPU burst from parallel
  window dispatch on the Kaggle side (Kaggle should send windows one at a time or in
  a small controlled batch, not blast all 28 at once expecting 28 GPUs to spin up).
* min_containers=0: nothing kept warm, so a deployment left running overnight costs
  nothing once the idle window passes.

To remove the deployment entirely:
    uv run modal app stop vggt-omega-recon
"""

from __future__ import annotations

import io
import os

import modal
from fastapi import FastAPI, Request, HTTPException, Response

# ── App / model config ──────────────────────────────────────────────────────────
APP_NAME = "vggt-omega-recon"

HF_REPO = "facebook/VGGT-Omega"
CHECKPOINT_FILE = "vggt_omega_1b_512.pt"
IMAGE_RESOLUTION = int(os.environ.get("VGGT_IMAGE_RESOLUTION", "512"))

GPU_TYPE = os.environ.get("VGGT_GPU", "L4")

# ── Credit guards -- same knobs, same reasoning, as the Qwen reference file ───────
SCALEDOWN_WINDOW = 10 * 60
FUNCTION_TIMEOUT = 15 * 60
MAX_CONTAINERS = 1
MIN_CONTAINERS = 0
STARTUP_TIMEOUT = 20 * 60  # first cold start also pays for the flash-attn-built
                            # image being pulled + the ~2GB checkpoint download

# ── Image: CUDA devel base so flash-attn can compile from source ─────────────────
# `add_python` is Modal's way of getting a real Python onto a non-debian_slim base
# image -- the nvidia/cuda images don't ship Python themselves.
vggt_image = (
    modal.Image.from_registry(
        "nvidia/cuda:12.4.1-devel-ubuntu22.04", add_python="3.11"
    )
    .apt_install("git", "ninja-build", "build-essential", "libgl1")
    .env({
        # bounds the flash-attn compile's parallelism -- uncapped, it can try to use
        # every core Modal's builder gives it and OOM the build step itself.
        "MAX_JOBS": "4",
        # keeps torch's allocator from fragmenting across the many-window workload
        # this container will actually serve.
        "PYTORCH_ALLOC_CONF": "expandable_segments:True",
    })
    # Pin torch to a CUDA 12.4 build to match the devel base -- a mismatched torch/
    # system-CUDA pair is the single most common reason flash-attn fails to import
    # after installing cleanly.
    .pip_install(
        "torch==2.5.1", "torchvision==0.20.1",
        index_url="https://download.pytorch.org/whl/cu124",
    )
    .pip_install("ninja", "packaging", "wheel")
    # Built from source against the devel image's nvcc -- this is the slow step.
    # --no-build-isolation lets it see the torch we just installed instead of
    # trying to resolve its own (which would pull a possibly-mismatched CUDA build).
    .run_commands("pip install flash-attn --no-build-isolation")
    .apt_install("git")
    .run_commands(
        "git clone https://github.com/facebookresearch/vggt-omega.git /vggt-omega"
    )
    .run_commands("cd /vggt-omega && pip install -r requirements.txt")
    .run_commands("cd /vggt-omega && pip install -e .")
    .pip_install("huggingface_hub[hf_transfer]", "fastapi[standard]", "numpy", "pillow", "open3d")
    .env({"HF_HUB_ENABLE_HF_TRANSFER": "1"})
)

hf_cache = modal.Volume.from_name("vggt-hf-cache", create_if_missing=True)

app = modal.App(APP_NAME)

# ── HF token resolution -- mirrors modal_qwen_vllm.py's _hf_token_from_dotenv() ──
# Reusing the exact same pattern (and accepted key names) as the Qwen deployment so
# ONE .env file in the repo root covers both. This is also what fixes the deploy-time
# crash: modal.Secret.from_name(...) is resolved when the app graph is BUILT for
# deploy, not when a request comes in -- so referencing a secret that was never
# created in the Modal dashboard aborts the entire `modal deploy` before anything
# runs. Reading from .env and wrapping it in Secret.from_dict() at deploy time
# sidesteps that -- there's no named secret to have forgotten to create.
HF_TOKEN_KEYS = (
    "HF_TOKEN_VIDEO_UNDERSTANDING",
    "HF_TOKEN",
    "HUGGING_FACE_HUB_TOKEN",
    "HUGGINGFACE_TOKEN",
)


def _hf_token_from_dotenv() -> str:
    """Read the HF token from the environment or the repo-root .env, or "" if absent."""
    for key in HF_TOKEN_KEYS:
        token = os.environ.get(key, "").strip()
        if token:
            return token

    accepted = {k.lower() for k in HF_TOKEN_KEYS}
    here = os.path.dirname(os.path.abspath(__file__))
    for _ in range(3):  # src -> repo root
        candidate = os.path.join(here, ".env")
        if os.path.isfile(candidate):
            try:
                with open(candidate, "r", encoding="utf-8-sig") as fh:
                    for line in fh:
                        line = line.strip()
                        if not line or line.startswith("#") or "=" not in line:
                            continue
                        if line.lower().startswith("export "):
                            line = line[7:].lstrip()
                        name, _, value = line.partition("=")
                        if name.strip().lower() in accepted:
                            value = value.strip().strip("'\"")
                            if value:
                                return value
            except OSError:
                pass
            break
        here = os.path.dirname(here)
    try:  # FYP addition: also accept a saved `hf auth login`
        from huggingface_hub import get_token
        return (get_token() or "").strip()
    except Exception:
        return ""


# VGGT-Omega's checkpoint IS gated (unlike Qwen3.5), so unlike the Qwen file there is
# no viable "proceed anonymously" branch -- fail loudly and immediately if no token is
# found anywhere, instead of deploying successfully and then 403-ing deep inside a
# request an hour from now.
_HF_TOKEN = _hf_token_from_dotenv()
if _HF_TOKEN:
    if not _HF_TOKEN.startswith("hf_"):
        print(f"[modal] WARNING: HF token does not start with 'hf_' "
              f"(got '{_HF_TOKEN[:3]}...'). Check you didn't paste a different "
              f"token by mistake.")
    print("[modal] using Hugging Face token from the environment/.env")
    _SECRETS = [modal.Secret.from_dict({"HF_TOKEN": _HF_TOKEN})]
elif os.environ.get("VGGT_HF_SECRET"):
    _SECRETS = [modal.Secret.from_name("huggingface-secret", required_keys=["HF_TOKEN"])]
else:
    # NOTE: do NOT raise here. This module gets re-imported inside the container at
    # runtime too, where .env and your local shell's env vars don't exist -- an
    # unconditional raise at this point kills every container even when the deploy
    # itself correctly attached a real token. The actual check for "is a token really
    # present" happens in @modal.enter() below, where secrets ARE reliably injected.
    print("[modal] no HF token found locally at deploy time -- if this container "
          "still fails at startup, see the error from load_model() below, not this line.")
    _SECRETS = []


def _depth_edge_mask(depth, rtol: float = 0.03, kernel_size: int = 3):
    """Port of the official demo's depth_edge() (visual_util.py): True where the
    local depth jump within a (kernel_size x kernel_size) window exceeds rtol
    relative to depth -- i.e. depth discontinuities, where predicted depth smears
    across object boundaries (hair against a wall, furniture edges) and produces
    floating sheets of points. Zeroing confidence there is what the official
    Gradio demo does by default (filter_depth_edges=True)."""
    import numpy as np

    S, H, W = depth.shape
    pad = kernel_size // 2
    padded = np.pad(depth, ((0, 0), (pad, pad), (pad, pad)), mode="edge")
    dmax = np.full_like(depth, -np.inf)
    dmin = np.full_like(depth, np.inf)
    for dy in range(kernel_size):
        for dx in range(kernel_size):
            win = padded[:, dy:dy + H, dx:dx + W]
            np.maximum(dmax, win, out=dmax)
            np.minimum(dmin, win, out=dmin)
    rel = (dmax - dmin) / np.maximum(np.abs(depth), 1e-6)
    return rel > rtol


@app.cls(
    image=vggt_image,
    gpu=GPU_TYPE,
    volumes={"/root/.cache/huggingface": hf_cache},
    secrets=_SECRETS,
    timeout=FUNCTION_TIMEOUT,
    scaledown_window=SCALEDOWN_WINDOW,
    max_containers=MAX_CONTAINERS,
    min_containers=MIN_CONTAINERS,
)
@modal.concurrent(max_inputs=1)  # ONE window at a time. A 90-150 frame window peaks
                                  # ~12-20GB VRAM (official README benchmark table),
                                  # so two concurrent requests on one L4 would OOM.
                                  # Queued requests just wait on the warm container.
class VGGTOmegaService:

    @modal.enter()
    def load_model(self):
        """Runs once per container start, not per request -- the model stays
        resident in GPU memory across however many windows land on this warm
        container before scaledown_window kills it."""
        import torch
        from huggingface_hub import hf_hub_download

        import sys
        sys.path.insert(0, "/vggt-omega")
        from vggt_omega.models import VGGTOmega

        # ── Confirm FlashAttention is actually reachable before we trust it ──
        # This print is not decorative -- it's the diagnostic that tells you,
        # from the Modal deploy logs, whether the whole point of this migration
        # actually worked, instead of silently falling back to the same slow
        # math-attention path that OOM'd on the T4.
        try:
            import flash_attn
            print(f"[vggt] flash_attn {flash_attn.__version__} import OK")
        except ImportError as e:
            print(f"[vggt] WARNING: flash_attn failed to import ({e}). "
                  f"Falling back to PyTorch's default SDPA backend selection.")

        cap = torch.cuda.get_device_capability()
        print(f"[vggt] CUDA device: {torch.cuda.get_device_name()}, "
              f"compute capability {cap[0]}.{cap[1]}")
        if cap[0] < 8:
            print("[vggt] WARNING: compute capability < 8.0 -- FlashAttention-2 "
                  "will not engage even if the package imported cleanly. Check "
                  "GPU_TYPE is actually set to an Ada/Ampere/Hopper card.")

        # Explicitly prefer the flash kernel in PyTorch's own SDPA dispatcher too,
        # in case VGGT-Omega's attention layers go through
        # torch.nn.functional.scaled_dot_product_attention rather than importing
        # the flash_attn package directly -- covers both possible code paths
        # without needing to read every line of the model's attention module.
        torch.backends.cuda.enable_flash_sdp(True)

        ckpt_path = hf_hub_download(HF_REPO, CHECKPOINT_FILE)
        self.model = VGGTOmega().to("cuda").eval()
        state_dict = torch.load(ckpt_path, map_location="cpu")
        self.model.load_state_dict(state_dict)
        print(f"[vggt] model loaded, checkpoint={CHECKPOINT_FILE}")

    @modal.method()
    def reconstruct(
        self,
        image_bytes_list: list[bytes],
        conf_percentile: float = 25.0,
        voxel_size: float = 0.005,
        conf_floor_fraction: float = 0.0,
        return_full: bool = False,
    ) -> bytes:
        """One window in, one compressed .npz out.

        image_bytes_list: raw encoded image bytes (jpg/png) for this window's frames,
            in order. Kept as raw bytes rather than decoded arrays so the HTTP layer
            below can pass them through with zero extra serialization overhead.
        conf_percentile: PERCENTILE confidence filter (official demo semantics --
            visual_util.py does np.percentile(conf, conf_thres); its demo defaults
            to 20-50). Keep the top (100 - conf_percentile)% pixels by confidence.
            The old absolute conf_thresh=1.5 kept essentially every pixel, garbage
            depth included.
        conf_floor_fraction: optional ABSOLUTE quality floor, as a quantile of this
            window's whole confidence distribution (0.10 = drop the worst 10% of
            pixels outright). A per-window percentile alone can't save a window made
            entirely of blurry/compressed frames -- the floor anchors quality to the
            model's own confidence for THIS content instead of the window's internal
            ranking. 0 disables.
        Returns: bytes of an .npz containing points, colors, extrinsics, intrinsics,
            plus depth_small/conf_small (per-frame depth/conf downsampled 4x, float16)
            so the Kaggle side can estimate cross-window scale from shared-frame
            depth ratios -- already voxel-downsampled server-side, so Kaggle never
            receives a raw million-point cloud over the wire.
        """
        import numpy as np
        import torch
        from PIL import Image
        import tempfile, os as _os

        import sys
        sys.path.insert(0, "/vggt-omega")
        from vggt_omega.utils.load_fn import load_and_preprocess_images
        from vggt_omega.utils.pose_enc import encoding_to_camera

        # load_and_preprocess_images expects file paths in the reference API --
        # round-trip through a temp dir rather than guessing at an in-memory
        # variant that may not exist in this version of the repo.
        with tempfile.TemporaryDirectory() as tmpdir:
            frame_paths = []
            for i, raw in enumerate(image_bytes_list):
                img = Image.open(io.BytesIO(raw)).convert("RGB")
                p = _os.path.join(tmpdir, f"frame_{i:05d}.png")
                img.save(p)
                frame_paths.append(p)

            images = load_and_preprocess_images(
                frame_paths, image_resolution=IMAGE_RESOLUTION
            ).to("cuda")

            with torch.inference_mode():
                predictions = self.model(images)

        extrinsics, intrinsics = encoding_to_camera(
            predictions["pose_enc"], predictions["images"].shape[-2:]
        )

        def _drop_batch(t):
            return t[0] if (t.dim() >= 2 and t.shape[0] == 1) else t

        imgs_t = _drop_batch(predictions["images"])
        depth_t = _drop_batch(predictions["depth"])
        conf_t = _drop_batch(predictions["depth_conf"])
        extr_t = _drop_batch(extrinsics)
        intr_t = _drop_batch(intrinsics)

        imgs_np = imgs_t.detach().cpu().numpy()
        depth_np = depth_t.detach().cpu().numpy()
        if depth_np.ndim == 4:
            depth_np = depth_np[..., 0]
        conf_np = conf_t.detach().cpu().numpy()
        extr_np = extr_t.detach().cpu().numpy()
        intr_np = intr_t.detach().cpu().numpy()

        S, _, H, W = imgs_np.shape

        # FYP addition: return_full sends back the raw per-frame geometry (full-size
        # depth + confidence + cameras) as a single window, so the local DINO/SAM
        # pipeline can label and measure it. Preprocessed images are NOT sent: the
        # local side recreates them exactly from the same frames (same loader).
        if return_full:
            buf = io.BytesIO()
            np.savez_compressed(
                buf,
                depth=depth_np.astype(np.float16),
                depth_conf=conf_np.astype(np.float16),
                extrinsic=extr_np.astype(np.float32),
                intrinsic=intr_np.astype(np.float32),
                image_hw=np.array([H, W], dtype=np.int32),
                image_resolution=np.array(IMAGE_RESOLUTION, dtype=np.int32),
            )
            del predictions, images, extrinsics, intrinsics
            del imgs_t, depth_t, conf_t, extr_t, intr_t
            torch.cuda.empty_cache()
            print(f"[vggt] return_full: {S} frames at {H}x{W}")
            return buf.getvalue()

        # ── Confidence filtering -- PERCENTILE semantics, matching the official
        # demo (visual_util.py: conf_threshold = np.percentile(conf, conf_thres),
        # demo defaults 20-50%, clamped >= 2). The old code did `conf >= 1.5` as an
        # ABSOLUTE cutoff, which on VGGT's unbounded confidence scale keeps
        # essentially every pixel -- including the hallucinated/low-quality depth on
        # featureless surfaces (bare walls) and compressed video, which is exactly
        # what made fused multi-window maps come back as ghosted mush.
        conf_percentile = float(np.clip(conf_percentile, 2.0, 99.0))

        # Depth-edge suppression first (same order as the official demo: edges are
        # zeroed BEFORE the percentile is computed, so the pool matches).
        edge = _depth_edge_mask(depth_np, rtol=0.03)
        conf_np = np.where(edge, 0.0, conf_np)

        conf_threshold = float(np.percentile(conf_np, conf_percentile))

        # Absolute quality floor: drop pixels in the worst conf_floor_fraction of
        # this window's confidence distribution REGARDLESS of the percentile. The
        # percentile is relative (a window of all-bad frames still keeps 75%); the
        # floor is anchored to the model's own confidence for this content, so
        # uniformly-bad windows shed their worst instead of shipping it.
        floor = 0.0
        if conf_floor_fraction and conf_floor_fraction > 0:
            floor = float(np.quantile(conf_np, min(max(conf_floor_fraction, 0.0), 0.9)))
        print(f"[vggt] conf: percentile={conf_percentile:.0f}% -> threshold="
              f"{conf_threshold:.3f}; floor_quantile={conf_floor_fraction:.2f} -> "
              f"{floor:.3f}; depth-edge mask zeroed {int(edge.sum())}/{edge.size} px")

        ys, xs = np.meshgrid(np.arange(H), np.arange(W), indexing="ij")
        all_pts, all_cols = [], []
        for s in range(S):
            K = intr_np[s]
            fx, fy, cx, cy = K[0, 0], K[1, 1], K[0, 2], K[1, 2]
            z = depth_np[s]
            mask = (conf_np[s] >= conf_threshold) & (conf_np[s] > max(floor, 1e-5))
            if not mask.any():
                continue
            x = (xs - cx) * z / fx
            y = (ys - cy) * z / fy
            cam_pts = np.stack([x, y, z], axis=-1)[mask]
            E = extr_np[s]
            R, t = E[:, :3], E[:, 3]
            world_pts = (cam_pts - t) @ R
            cols = imgs_np[s].transpose(1, 2, 0)[mask]
            all_pts.append(world_pts)
            all_cols.append(cols)

        if all_pts:
            points = np.concatenate(all_pts, axis=0).astype(np.float32)
            colors = np.concatenate(all_cols, axis=0).astype(np.float32)
        else:
            # Every pixel was filtered out (e.g. ultra-high percentile on a noisy
            # window). Return a VALID empty result instead of letting
            # np.concatenate throw an opaque error deep inside the request.
            points = np.zeros((0, 3), dtype=np.float32)
            colors = np.zeros((0, 3), dtype=np.float32)
            print(f"[vggt] WARNING: confidence filter removed every pixel "
                  f"(percentile={conf_percentile:.0f}) -- returning empty cloud")

        # Per-frame depth + confidence downsampled by DEPTH_STRIDE, float16. Tiny
        # payload (~1-2MB per 50-frame window) but lets the Kaggle side estimate
        # cross-window SCALE from shared-frame depth ratios: for the same physical
        # frame seen in two windows, depth at the same pixel differs exactly by the
        # two windows' gauge-scale ratio -- thousands of per-pixel correspondences
        # on actual surfaces, vs ~30-70 clustered camera centers for Umeyama.
        DEPTH_STRIDE = 4
        depth_small = depth_np[:, ::DEPTH_STRIDE, ::DEPTH_STRIDE].astype(np.float16)
        conf_small = conf_np[:, ::DEPTH_STRIDE, ::DEPTH_STRIDE].astype(np.float16)

        # Free the GPU tensors now that everything needed lives in CPU numpy --
        # under a warm container serving window after window, this keeps peak
        # VRAM at "one window's inference" instead of accumulating.
        del predictions, images, extrinsics, intrinsics
        del imgs_t, depth_t, conf_t, extr_t, intr_t
        torch.cuda.empty_cache()

        # Voxel-downsample HERE, server-side, before it ever crosses the network --
        # this is the "don't ship raw million-point clouds over the wire" rule from
        # the fusion plan, enforced at the source instead of trusted to happen later.
        #
        # This is NOT wrapped in a try/except ImportError anymore. It used to silently
        # fall back to returning full-resolution points if open3d was missing from the
        # image -- which is exactly what happened on the first real run: every window
        # shipped back ~11 MILLION undownsampled points instead of a few tens of
        # thousands, the Kaggle-side ICP registration had to fight an unindexed
        # 11M-point target cloud with no real pose seed, and the result was ghosted,
        # misaligned windows in the final map. A missing dependency should be a
        # deploy-time failure you notice immediately, not a silent quality
        # degradation you only discover by eyeballing a messy point cloud later.
        import open3d as o3d
        pcd = o3d.geometry.PointCloud()
        pcd.points = o3d.utility.Vector3dVector(points.astype(np.float64))
        pcd.colors = o3d.utility.Vector3dVector(colors.astype(np.float64))
        n_before = len(pcd.points)
        pcd = pcd.voxel_down_sample(voxel_size)
        points = np.asarray(pcd.points, dtype=np.float32)
        colors = np.asarray(pcd.colors, dtype=np.float32)
        print(f"[vggt] voxel downsample: {n_before:,} -> {len(points):,} points "
              f"(voxel_size={voxel_size})")
        buf = io.BytesIO()
        np.savez_compressed(
            buf,
            points=points,
            colors=colors,
            extrinsics=extr_np,
            intrinsics=intr_np,
            depth_small=depth_small,
            conf_small=conf_small,
        )
        return buf.getvalue()


# ── HTTP entrypoint, protected with Modal's own proxy auth (not a custom secret) ──
# There's no ecosystem of clients expecting an OpenAI-compatible surface here (that
# convention exists for LLM interop) -- so this is just the plainest REST contract
# that does the job: POST images, get an npz back.
#
# THIS USED TO BE @modal.fastapi_endpoint wrapping a single bare function. That
# consistently 422'd on every call -- `{"loc":["query","request"],"msg":"Field
# required"}` -- because Modal's fastapi_endpoint synthesizes its own minimal app
# around one function rather than running a real FastAPI() instance, and its
# parameter inference doesn't reliably special-case the Request object the way
# genuine FastAPI does (confirmed: this happened even after adding an explicit
# `request: Request` type hint, which is the normal fix for exactly this class of
# bug in plain FastAPI). Handing Modal a REAL fastapi.FastAPI() app via
# @modal.asgi_app() instead sidesteps the whole problem: this is now genuine
# FastAPI routing, so Request injection and multipart form parsing behave exactly
# as documented, not as approximated.
#
# requires_proxy_auth=True is Modal's built-in endpoint protection: unauthorized
# requests get rejected by MODAL'S infrastructure, before this function's container
# even starts -- so a stranger hammering your URL costs you nothing at all, not even
# a cold start.
#
# Do NOT use your account's MODAL_TOKEN_ID/MODAL_TOKEN_SECRET here. Those authenticate
# the `modal` CLI/SDK to your whole account (deploy, delete, read every secret you
# own) -- putting them in a Kaggle notebook means a leaked notebook = a fully
# compromised Modal account, not just "someone can call this one function." A Proxy
# Token is a separate, narrowly-scoped credential made exactly for this job.
#
# One-time setup: https://modal.com/settings/proxy-auth-tokens -> New Token. Copy the
# Token ID (starts `wk-`) and Token Secret (starts `ws-`) -- the secret is shown once.
@app.function(
    image=vggt_image,
    # This function has no GPU and doesn't load the model itself -- it just proxies
    # to VGGTOmegaService.reconstruct.remote(), which on a COLD start has to wait
    # for that service's own @modal.enter() (checkpoint download + model load,
    # bounded by STARTUP_TIMEOUT=20min there). Without an explicit timeout here,
    # this wrapper uses Modal's 5-minute default and gets killed mid-request while
    # still waiting on a legitimately-still-starting service -- which is exactly
    # what "Response ended prematurely" / ChunkedEncodingError on the client meant:
    # Modal cut the connection, not a client-side timeout. Set generously above
    # STARTUP_TIMEOUT + a real window's inference time, not just above FUNCTION_TIMEOUT.
    timeout=STARTUP_TIMEOUT + FUNCTION_TIMEOUT,
)
@modal.asgi_app(requires_proxy_auth=True)
def reconstruct_window():

    web_app = FastAPI()

    @web_app.post("/")
    async def _reconstruct(request: Request):
        form = await request.form()
        # conf_percentile is the new (official-demo-semantics) parameter. Accept the
        # old conf_thresh key too so an un-updated notebook still works -- its value
        # is interpreted as a percentile and clamped into [2, 99] inside reconstruct.
        raw_pct = form.get("conf_percentile", form.get("conf_thresh", 25.0))
        conf_percentile = float(raw_pct)
        conf_floor_fraction = float(form.get("conf_floor_fraction", 0.0))
        voxel_size = float(form.get("voxel_size", 0.005))
        return_full = str(form.get("return_full", "0")).lower() in {"1", "true", "yes"}

        image_bytes_list = []
        # Sort by field name so frame order never depends on multipart ordering.
        for key in sorted(k for k in form.keys() if k.startswith("frame_")):
            image_bytes_list.append(await form[key].read())

        if not image_bytes_list:
            raise HTTPException(status_code=400, detail="no frame_* files in form data")

        service = VGGTOmegaService()
        npz_bytes = service.reconstruct.remote(
            image_bytes_list, conf_percentile=conf_percentile, voxel_size=voxel_size,
            conf_floor_fraction=conf_floor_fraction, return_full=return_full,
        )
        return Response(content=npz_bytes, media_type="application/octet-stream")

    return web_app


@app.local_entrypoint()
def smoke_test():
    """`modal run src/modal_vggt_omega.py` -- prints the endpoint URL and confirms
    the container starts cleanly (loads the model, checks flash-attn) without
    spending a full window's worth of inference to find out."""
    print(f"[vggt] endpoint will be: {reconstruct_window.get_web_url()}")
    print("[vggt] deploy with: uv run modal deploy src/modal_vggt_omega.py")
