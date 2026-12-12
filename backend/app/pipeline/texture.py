"""Texture generation with Tencent Hunyuan3D-Paint v2.0, run in VRAM-safe stages.

The official `Hunyuan3DPaintPipeline` keeps the delight model and the multi-view
paint model on the GPU together. Here every model is loaded, used and released in
turn so peak VRAM stays well under 12 GB:

    1. delight model     - strips baked-in lighting/shadows from the reference photos
    2. UV unwrap (xatlas, CPU) + render normal/position maps of the mesh (rasteriser)
    3. paint model       - generates 6 consistent views conditioned on photos + geometry
    4. back-projection   - bake views into the UV texture, inpaint unseen texels
"""
from __future__ import annotations

import logging
import sys
from typing import Callable

import numpy as np
import trimesh
from PIL import Image

from .. import gpu
from ..config import HY3D_REPO, PAINT_REPO_DIR

log = logging.getLogger("studio.texture")
if str(HY3D_REPO) not in sys.path:
    sys.path.insert(0, str(HY3D_REPO))

Progress = Callable[[float, str], None]

# camera layout used by Hunyuan3D-Paint: front, left, back, right, top, bottom
AZIMS = [0, 90, 180, 270, 0, 180]
ELEVS = [0, 0, 0, 0, 90, -90]
WEIGHTS = [1, 0.1, 0.5, 0.1, 0.05, 0.05]


def _config(texture_size: int, render_size: int):
    from hy3dgen.texgen.pipelines import Hunyuan3DTexGenConfig
    cfg = Hunyuan3DTexGenConfig(str(PAINT_REPO_DIR / "hunyuan3d-delight-v2-0"),
                                str(PAINT_REPO_DIR / "hunyuan3d-paint-v2-0"), "hunyuan3d-paint-v2-0")
    cfg.texture_size = texture_size
    cfg.render_size = render_size
    cfg.candidate_camera_azims, cfg.candidate_camera_elevs, cfg.candidate_view_weights = AZIMS, ELEVS, WEIGHTS
    return cfg


def _helper(cfg):
    """A Hunyuan3DPaintPipeline instance *without* its models loaded (we manage them)."""
    from hy3dgen.texgen.differentiable_renderer.mesh_render import MeshRender
    from hy3dgen.texgen.pipelines import Hunyuan3DPaintPipeline
    p = Hunyuan3DPaintPipeline.__new__(Hunyuan3DPaintPipeline)
    p.config = cfg
    p.models = {}
    p.render = MeshRender(default_resolution=cfg.render_size, texture_size=cfg.texture_size)
    return p


DELIGHT_VRAM_GB = 4.0
PAINT_VRAM_GB = 8.5   # measured peak ~7.8 GB at 2K/4K


def _offloaded(cfg_factory, offload: bool):
    """Build a Tencent model wrapper; with offload, keep weights in RAM and stream sub-models to the GPU."""
    if not offload:
        return cfg_factory("cuda")
    obj = cfg_factory("cpu")
    obj.pipeline.enable_model_cpu_offload()
    return obj


def delight_images(images: list[Image.Image], progress: Progress, p0=0.0, p1=0.2, offload_mode="auto") -> list[Image.Image]:
    from hy3dgen.texgen.utils.dehighlight_utils import Light_Shadow_Remover
    cfg = _config(2048, 2048)
    helper = _helper(cfg)
    offload = gpu.should_offload(DELIGHT_VRAM_GB, offload_mode)
    progress(p0, "Loading delight model (removes photo lighting & reflections)" + (" with CPU offload" if offload else ""))

    def make(dev):
        cfg.device = dev
        return Light_Shadow_Remover(cfg)
    model = _offloaded(make, offload)
    out = []
    try:
        for i, im in enumerate(images):
            progress(p0 + (p1 - p0) * i / len(images), f"Removing lighting from reference photo {i + 1}/{len(images)}")
            out.append(model(helper.recenter_image(im)))
    finally:
        gpu.release(model.pipeline)
        del model
        gpu.free_memory()
    return out


def paint(mesh: trimesh.Trimesh, refs: list[Image.Image], texture_size: int, steps: int,
          progress: Progress, offload_mode: str = "auto") -> tuple[trimesh.Trimesh, np.ndarray, np.ndarray, list[Image.Image]]:
    """Returns (uv_mesh, albedo HxWx3 float [0,1], coverage mask HxW bool, generated views)."""
    import torch
    from hy3dgen.texgen.utils.multiview_utils import Multiview_Diffusion_Net
    from hy3dgen.texgen.utils.uv_warp_utils import mesh_uv_wrap

    # render size follows texture size; 4K texture uses 3K render to bound VRAM/RAM
    render_size = 2048 if texture_size <= 2048 else 3072
    cfg = _config(texture_size, render_size)
    helper = _helper(cfg)

    progress(0.22, f"UV unwrapping {len(mesh.faces):,} faces (xatlas)")
    mesh = mesh_uv_wrap(mesh.copy())
    helper.render.load_mesh(mesh)

    progress(0.3, "Rendering geometry normal & position maps")
    normal_maps = helper.render_normal_multiview(ELEVS, AZIMS, use_abs_coor=True)
    position_maps = helper.render_position_multiview(ELEVS, AZIMS)
    camera_info = [(((azim // 30) + 9) % 12) // {-20: 1, 0: 1, 20: 1, -90: 3, 90: 3}[elev] +
                   {-20: 0, 0: 12, 20: 24, -90: 36, 90: 40}[elev] for azim, elev in zip(AZIMS, ELEVS)]

    offload = gpu.should_offload(PAINT_VRAM_GB, offload_mode)
    progress(0.35, "Loading Hunyuan3D-Paint multi-view model" + (" with CPU offload (low free VRAM)" if offload else ""))

    cfg.device = "cuda"
    net = Multiview_Diffusion_Net(cfg)
    # The paint UNet uses learned prompt embeddings - the CLIP text encoder is never
    # called, so it does not need to occupy ~0.7 GB of VRAM.
    # (moving it to the CPU would make diffusers infer the pipeline device as "cpu", so drop it)
    if getattr(net.pipeline, "text_encoder", None) is not None:
        net.pipeline.register_modules(text_encoder=None)
    if offload:
        # the UNet must stay on the GPU (its learned embeddings are read directly);
        # decode the 6 views one at a time to cut the VAE peak
        net.pipeline.vae.enable_slicing()
    gpu.free_memory()
    try:
        pipe = net.pipeline
        total = steps

        def on_step(_pipe, i, _t, kw):
            progress(0.4 + 0.4 * (i + 1) / total, f"Painting 6 views - step {i + 1}/{total}")
            return kw

        # replicate Multiview_Diffusion_Net.__call__ but with a progress callback + step count
        net.seed_everything(0)
        view = net.view_size
        ref_imgs = [r.resize((view, view)) for r in refs]
        ctrl = [c.resize((view, view)) for c in normal_maps + position_maps]
        n = len(ctrl) // 2
        kwargs = dict(generator=torch.Generator(device="cuda").manual_seed(0), width=view, height=view,
                      num_in_batch=n, camera_info_gen=[camera_info], camera_info_ref=[[0]],
                      normal_imgs=[ctrl[:n]], position_imgs=[ctrl[n:]])
        try:
            views = pipe(ref_imgs, num_inference_steps=steps, callback_on_step_end=on_step, **kwargs).images
        except TypeError:  # older custom pipeline without callback support
            views = pipe(ref_imgs, num_inference_steps=steps, **kwargs).images
    finally:
        gpu.release(net.pipeline)
        del net
        gpu.free_memory()

    progress(0.82, f"Baking views into {texture_size}x{texture_size} UV texture")
    views = [v.resize((render_size, render_size)) for v in views]
    texture, mask = helper.bake_from_multiview(views, ELEVS, AZIMS, WEIGHTS, method="fast")
    mask_np = (mask.squeeze(-1).cpu().numpy() * 255).astype(np.uint8)
    progress(0.9, "Inpainting texels not visible from any view")
    tex = helper.texture_inpaint(texture, mask_np)
    albedo = tex.cpu().numpy() if hasattr(tex, "cpu") else np.asarray(tex)
    del helper
    gpu.free_memory()
    return mesh, np.clip(albedo, 0, 1), mask_np > 0, views
