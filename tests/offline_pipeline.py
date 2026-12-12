"""Offline proof: run the complete pipeline with every non-local network connection blocked.

    .venv/bin/python tests/offline_pipeline.py [examples/oak_nightstand] [draft|standard|high]

Any attempt to reach the internet (HuggingFace, GitHub, CDNs...) raises immediately
and is reported. Runs the same stage functions the server uses, without the server.
"""
import shutil
import socket
import sys
import time
from pathlib import Path

# ------------------------------------------------------------- network guard (before any import)
attempts = []
_orig_connect = socket.socket.connect
_orig_gai = socket.getaddrinfo
LOCAL = {"127.0.0.1", "::1", "localhost", "0.0.0.0"}


def _guard_connect(self, addr):
    if isinstance(addr, tuple) and str(addr[0]) not in LOCAL:
        attempts.append(f"connect {addr}")
        raise OSError(f"[offline-test] network disabled: {addr}")
    return _orig_connect(self, addr)


def _guard_gai(host, *a, **k):
    if host not in LOCAL and host is not None:
        attempts.append(f"dns {host}")
        raise socket.gaierror(f"[offline-test] DNS disabled: {host}")
    return _orig_gai(host, *a, **k)


socket.socket.connect = _guard_connect
socket.getaddrinfo = _guard_gai

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
import logging  # noqa: E402
logging.basicConfig(level=logging.INFO, format="%(message)s")
from app import storage  # noqa: E402
from app.jobs import Worker, run_job  # noqa: E402

ex = ROOT / (sys.argv[1] if len(sys.argv) > 1 else "examples/oak_nightstand")
quality = sys.argv[2] if len(sys.argv) > 2 else "draft"

p = storage.create_project(f"Offline test {time.strftime('%H:%M:%S')}")
for f in sorted(ex.iterdir()):
    if f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
        img = storage.add_image(p["id"], f.name, f.suffix.lower())
        shutil.copy(f, storage.original_path(img))

w = Worker()  # not started - we call run_job directly
t0 = time.time()
job = storage.create_job(p["id"], "generate", {"quality": quality, "formats": ["web_glb", "gltf", "obj", "fbx", "stl"]})
run_job(job, w)
job = storage.get_job(job["id"])
dt = time.time() - t0
d = storage.project_dir(p["id"]) / "export"
print(f"\nproject {p['id']}  status={job['status']}  time={dt:.0f}s  error={job['error']}")
for f in sorted(d.rglob("*")):
    if f.is_file() and f.suffix != ".json":
        print(f"   {f.relative_to(d)}  {f.stat().st_size / 1e6:.2f} MB")
print("blocked network attempts:", len(attempts))
for a in attempts[:20]:
    print("   ", a)
ok = job["status"] == "done" and not attempts
print("OFFLINE PIPELINE:", "PASSED" if ok else "FAILED")
sys.exit(0 if ok else 1)
