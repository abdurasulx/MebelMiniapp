"""Geometry generation with Tencent Hunyuan3D-2mv (multi-view image -> mesh)."""
from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Callable

import numpy as np
import trimesh
from PIL import Image

from .. import gpu
from ..config import HY3D_REPO, MODELS_DIR, SHAPE_REPO, SHAPE_SUBFOLDER, SHAPE_TURBO_SUBFOLDER

log = logging.getLogger("studio.shape")

if str(HY3D_REPO) not in sys.path:
    sys.path.insert(0, str(HY3D_REPO))

Progress = Callable[[float, str], None]


SHAPE_VRAM_GB = 7.0  # measured peak ~6.1 GB (octree 384) + headroom


def _load_pipeline(turbo: bool, offload: bool):
    import torch
    from hy3dgen.shapegen import Hunyuan3DDiTFlowMatchingPipeline
    sub = SHAPE_TURBO_SUBFOLDER if turbo else SHAPE_SUBFOLDER
    pipe = Hunyuan3DDiTFlowMatchingPipeline.from_pretrained(
        SHAPE_REPO, subfolder=sub, variant="fp16", use_safetensors=True,
        device="cpu" if offload else "cuda", dtype=torch.float16)
    turbo_vae = MODELS_DIR / "tencent" / "Hunyuan3D-2" / "hunyuan3d-vae-v2-0-turbo"
    if turbo_vae.exists():
        # FlashVDM: hierarchical volume decoding - much faster and lighter on VRAM
        pipe.enable_flashvdm(mc_algo="mc")
    if offload:
        _enable_offload(pipe)
    return pipe


def _enable_offload(pipe):
    """Model CPU offload for the Hunyuan3D shape pipeline (it has no diffusers `components`).

    Weights live in system RAM; the image conditioner and the DiT are moved to the GPU
    only while they run (accelerate hooks, each evicts the previous one). The VAE is
    used through custom methods instead of forward(), so it is swapped in manually
    around mesh extraction.
    """
    import torch
    from accelerate import cpu_offload_with_hook
    if getattr(pipe, "_fas_offload", False):
        return
    pipe.to("cpu")
    gpu.free_memory()
    pipe.device = torch.device("cuda")  # tensors (latents, timesteps) are created on the GPU
    _, h_cond = cpu_offload_with_hook(pipe.conditioner, "cuda")
    _, h_model = cpu_offload_with_hook(pipe.model, "cuda", prev_module_hook=h_cond)
    orig_export = pipe._export

    def _export(*a, **k):
        h_model.offload()
        h_cond.offload()
        gpu.free_memory()
        pipe.vae.to("cuda")
        try:
            return orig_export(*a, **k)
        finally:
            pipe.vae.to("cpu")
            gpu.free_memory()

    pipe._export = _export
    pipe._fas_offload = True


def generate_shape(views: dict[str, Image.Image], params: dict, progress: Progress) -> trimesh.Trimesh:
    """views: {'front'|'left'|'back'|'right': RGBA PIL image}. Returns a raw high-res mesh."""
    import torch
    if "front" not in views:
        raise ValueError("A front view is required for multi-view generation.")
    turbo = bool(params.get("use_turbo"))
    steps = int(params["steps"]) if not turbo else min(int(params["steps"]), 10)
    octree = int(params["octree_resolution"])
    chunks = int(params["num_chunks"])

    offload = gpu.should_offload(SHAPE_VRAM_GB, params.get("offload", "auto"))
    progress(0.02, "Loading Hunyuan3D-2mv shape model" + (" with CPU offload (low free VRAM)" if offload else ""))
    pipe = _load_pipeline(turbo, offload)
    try:
        attempt = 0
        while True:
            try:
                def cb(step_idx, t, outputs):
                    progress(0.1 + 0.75 * (step_idx + 1) / steps, f"Diffusion step {step_idx + 1}/{steps}")

                progress(0.1, f"Generating geometry from {len(views)} views ({', '.join(views)})")
                out = pipe(
                    image=dict(views), num_inference_steps=steps, octree_resolution=octree,
                    num_chunks=chunks, guidance_scale=float(params.get("guidance_scale", 5.0)),
                    generator=torch.manual_seed(int(params.get("seed", 12345))),
                    output_type="trimesh", callback=cb, callback_steps=1, enable_pbar=False)
                mesh = out[0]
                break
            except Exception as e:  # automatic recovery from CUDA OOM
                if not gpu.is_oom(e) or attempt >= 2:
                    raise
                attempt += 1
                gpu.free_memory()
                if attempt == 2 and not offload:  # second OOM: keep weights in RAM, stream to GPU
                    _enable_offload(pipe)
                    offload = True
                octree = max(196, int(octree * 0.8))
                chunks = max(4000, chunks // 2)
                log.warning("CUDA OOM - retrying with octree=%d chunks=%d", octree, chunks)
                progress(0.1, f"GPU memory full - retrying at lower resolution (octree {octree})")
    finally:
        del pipe
        gpu.free_memory()

    if mesh is None or len(mesh.faces) == 0:
        raise RuntimeError("Shape model returned an empty mesh - check that the photos show the whole object.")
    progress(0.88, f"Raw mesh: {len(mesh.vertices):,} vertices / {len(mesh.faces):,} faces")
    return mesh


def clean_and_reduce(mesh: trimesh.Trimesh, target_faces: int, progress: Progress) -> tuple[trimesh.Trimesh, trimesh.Trimesh]:
    """Remove floaters/degenerate faces; return (clean_high, reduced) meshes."""
    from hy3dgen.shapegen import DegenerateFaceRemover, FaceReducer, FloaterRemover
    progress(0.9, "Removing floating fragments")
    high = FloaterRemover()(mesh)
    high = DegenerateFaceRemover()(high)
    high = _as_trimesh(high)
    progress(0.95, f"Reducing to ~{target_faces:,} faces (quadric decimation, keeps sharp edges)")
    low = FaceReducer()(high.copy(), max_facenum=int(target_faces)) if len(high.faces) > target_faces else high.copy()
    low = _as_trimesh(low)
    return high, low


def _as_trimesh(m) -> trimesh.Trimesh:
    if isinstance(m, trimesh.Scene):
        m = m.dump(concatenate=True)
    m = trimesh.Trimesh(vertices=np.asarray(m.vertices), faces=np.asarray(m.faces), process=True)
    m.remove_unreferenced_vertices()
    return m


def save_mesh(mesh: trimesh.Trimesh, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    mesh.export(path)
