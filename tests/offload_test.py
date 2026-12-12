"""Force model CPU offload for every stage and report peak VRAM (simulates a GPU that is partly busy).

    .venv/bin/python tests/offload_test.py <project_id_with_analysed_photos>
"""
import sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
import torch
from PIL import Image
from app import storage, gpu
from app.config import QUALITY_PRESETS
from app.pipeline import images as I, shape as S, texture as T

pid = sys.argv[1]
imgs = storage.list_images(pid)
views = {v: Image.open(storage.processed_path(i)).convert("RGBA") for v, i in I.select_mv_inputs(imgs).items()}
log = lambda f, m: None
p = dict(QUALITY_PRESETS["draft"], seed=1, offload="always")
for name, fn in (
    ("shape", lambda: S.generate_shape(views, p, log)),
):
    torch.cuda.reset_peak_memory_stats(); t = time.time()
    mesh = fn()
    print(f"{name:8s} offload peak={torch.cuda.max_memory_allocated()/1e9:.2f} GB  time={time.time()-t:.0f}s  faces={len(mesh.faces)}")
_, low = S.clean_and_reduce(mesh, 40000, log)
torch.cuda.reset_peak_memory_stats(); t = time.time()
delit = T.delight_images([views["front"]], log, offload_mode="always")
print(f"delight  offload peak={torch.cuda.max_memory_allocated()/1e9:.2f} GB  time={time.time()-t:.0f}s")
torch.cuda.reset_peak_memory_stats(); t = time.time()
uv, albedo, cov, gen = T.paint(low, delit, 2048, 20, log, offload_mode="always")
print(f"paint    offload peak={torch.cuda.max_memory_allocated()/1e9:.2f} GB  time={time.time()-t:.0f}s  albedo={albedo.shape} coverage={cov.mean():.2f}")
gpu.free_memory()
print("after cleanup allocated:", round(torch.cuda.memory_allocated()/1e9, 3), "GB")
