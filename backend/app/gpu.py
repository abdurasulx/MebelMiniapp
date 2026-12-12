"""GPU / VRAM management for a single 12 GB card.

Rule: at most ONE large model lives on the GPU at a time. Every stage loads its
model, runs, then calls `release()` which moves it off the GPU and frees the
CUDA cache before the next stage starts.
"""
from __future__ import annotations

import gc
import logging
import subprocess
import threading
import time
from contextlib import contextmanager

log = logging.getLogger("studio.gpu")

try:
    import torch
except Exception:  # pragma: no cover - torch is required at runtime
    torch = None


def cuda_ok() -> bool:
    return bool(torch is not None and torch.cuda.is_available())


def vram_info() -> dict:
    """Return VRAM numbers in GB for the whole card (incl. other processes)."""
    if not cuda_ok():
        return {"available": False}
    free, total = torch.cuda.mem_get_info()
    return {
        "available": True,
        "name": torch.cuda.get_device_name(0),
        "capability": ".".join(map(str, torch.cuda.get_device_capability(0))),
        "total_gb": round(total / 1e9, 2),
        "free_gb": round(free / 1e9, 2),
        "used_gb": round((total - free) / 1e9, 2),
        "torch_allocated_gb": round(torch.cuda.memory_allocated() / 1e9, 2),
        "torch_reserved_gb": round(torch.cuda.memory_reserved() / 1e9, 2),
        "torch_peak_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2),
        "torch_version": torch.__version__,
        "cuda_version": torch.version.cuda,
    }


def gpu_telemetry() -> dict:
    """Utilisation / temperature via nvidia-smi (cheap, no CUDA context)."""
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=utilization.gpu,temperature.gpu,memory.used,memory.total,power.draw",
             "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3).stdout.strip()
        util, temp, used, total, power = [x.strip() for x in out.split(",")]
        return {"util": float(util), "temp_c": float(temp), "mem_used_gb": float(used) / 1024,
                "mem_total_gb": float(total) / 1024, "power_w": float(power)}
    except Exception:
        return {}


def free_memory():
    gc.collect()
    if cuda_ok():
        torch.cuda.synchronize()
        torch.cuda.empty_cache()
        torch.cuda.ipc_collect()


def release(*objs):
    """Free GPU memory after a stage.

    Callers drop their own references (``del pipe``) - weights are then freed by
    refcounting. Moving fp16 pipelines back to the CPU first would only waste time
    and system RAM, so this just removes accelerate offload hooks and clears caches.
    """
    for o in objs:
        if o is not None and hasattr(o, "maybe_free_model_hooks"):
            try:
                o.maybe_free_model_hooks()
            except Exception:
                pass
    del objs
    free_memory()


def should_offload(required_gb: float, mode: str = "auto") -> bool:
    """Decide whether a stage runs with model CPU offload.

    auto: offload only when the free VRAM (other apps included) is below what the
    stage needs, e.g. when a browser or game holds GPU memory.
    """
    if mode == "always":
        return True
    if mode == "never" or not cuda_ok():
        return False
    free_memory()
    free, _ = torch.cuda.mem_get_info()
    return free / 1e9 < required_gb


def wait_for_free_vram(required_gb: float, timeout_s: float = 60) -> bool:
    """Block until `required_gb` is free (other apps such as a browser may hold VRAM)."""
    if not cuda_ok():
        return False
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        free_memory()
        free, _ = torch.cuda.mem_get_info()
        if free / 1e9 >= required_gb:
            return True
        time.sleep(2)
    return False


def is_oom(exc: BaseException) -> bool:
    if torch is not None and isinstance(exc, torch.cuda.OutOfMemoryError):
        return True
    msg = str(exc).lower()
    return "out of memory" in msg or "cuda error: out of memory" in msg or "cublas_status_alloc_failed" in msg


@contextmanager
def stage(name: str):
    """Log VRAM before/after a pipeline stage and always clean up afterwards."""
    if cuda_ok():
        torch.cuda.reset_peak_memory_stats()
    t0 = time.time()
    log.info("[stage:%s] start  free=%.2fGB", name, vram_info().get("free_gb", 0))
    try:
        yield
    finally:
        free_memory()
        info = vram_info()
        log.info("[stage:%s] done in %.1fs  peak=%.2fGB free=%.2fGB", name, time.time() - t0,
                 info.get("torch_peak_gb", 0), info.get("free_gb", 0))


# One GPU job at a time across the whole process.
GPU_LOCK = threading.Lock()
