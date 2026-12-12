#!/usr/bin/env python3
"""Verify that this machine can run Furniture AI 3D Studio."""
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
ok = True


def check(name, cond, detail="", fatal=True):
    global ok
    print(f"  [{'OK' if cond else ('FAIL' if fatal else 'WARN')}] {name}{' - ' + detail if detail else ''}")
    if fatal and not cond:
        ok = False


print("== GPU / CUDA")
try:
    import torch
    check("PyTorch", True, torch.__version__)
    check("CUDA available", torch.cuda.is_available(), f"CUDA {torch.version.cuda}")
    if torch.cuda.is_available():
        p = torch.cuda.get_device_properties(0)
        free, total = torch.cuda.mem_get_info()
        check("GPU", True, f"{p.name}, compute {p.major}.{p.minor}")
        check("VRAM >= 11.5 GB total", total / 1e9 >= 11.5, f"{total / 1e9:.1f} GB total, {free / 1e9:.1f} GB free")
        check("VRAM free >= 9 GB", free / 1e9 >= 9, "close browsers/games using the GPU" if free / 1e9 < 9 else "", fatal=False)
        a = torch.randn(4096, 4096, device="cuda", dtype=torch.float16)
        torch.cuda.synchronize(); t = time.time()
        for _ in range(20):
            a @ a
        torch.cuda.synchronize()
        tflops = 20 * 2 * 4096 ** 3 / (time.time() - t) / 1e12
        check("FP16 matmul", tflops > 5, f"{tflops:.0f} TFLOPS")
        check("BF16 supported", torch.cuda.is_bf16_supported(), fatal=False)
        del a
        torch.cuda.empty_cache()
except Exception as e:
    check("PyTorch import", False, str(e))

print("== Hunyuan3D extensions")
try:
    import custom_rasterizer_kernel  # noqa
    check("custom_rasterizer (CUDA)", True)
except Exception as e:
    check("custom_rasterizer (CUDA)", False, str(e))
mp = list((ROOT / "third_party/Hunyuan3D-2/hy3dgen/texgen/differentiable_renderer").glob("mesh_processor*.so"))
check("mesh_processor (C++)", bool(mp))

print("== Tools")
from app.config import find_blender, model_status  # noqa
b = find_blender()
check("Blender", bool(b), b or "install: sudo snap install blender --classic", fatal=False)
if b:
    v = subprocess.run([b, "--version"], capture_output=True, text=True).stdout.splitlines()[:1]
    print("        ", v[0] if v else "")
ram = int(open("/proc/meminfo").read().split()[1]) / 1e6
check("System RAM >= 24 GB", ram >= 24, f"{ram:.0f} GB")
du = shutil.disk_usage(ROOT)
check("Free disk >= 10 GB", du.free / 1e9 >= 10, f"{du.free / 1e9:.0f} GB free")

print("== Models (offline)")
for m in model_status():
    check(m["name"], m["present"], f"{m['size_gb']} GB" if m["present"] else "missing - run scripts/download_models.sh",
          fatal=not m["optional"])

print("\nRESULT:", "READY" if ok else "NOT READY - see FAIL lines above")
sys.exit(0 if ok else 1)
