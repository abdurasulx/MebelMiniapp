"""Video import test (network blocked): pick frames from a video into a new project.

    .venv/bin/python tests/video_import.py /path/to/video.mp4 [max_frames]
"""
import shutil, socket, sys, time
from pathlib import Path

def _block(*a, **k):
    raise OSError("[offline-test] network disabled")
_orig = socket.socket.connect
socket.socket.connect = lambda self, addr: _orig(self, addr) if not isinstance(addr, tuple) or addr[0] in ("127.0.0.1", "::1") else _block()

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
import logging
logging.basicConfig(level=logging.INFO, format="%(message)s")
from app import storage
from app.jobs import Worker, run_job

src = Path(sys.argv[1]); k = int(sys.argv[2]) if len(sys.argv) > 2 else 8
p = storage.create_project(f"Video test {src.stem}")
(storage.project_dir(p["id"]) / "video").mkdir(exist_ok=True)
shutil.copy(src, storage.project_dir(p["id"]) / "video" / ("v" + src.suffix.lower()))
t0 = time.time()
job = storage.create_job(p["id"], "video", {"video": "v" + src.suffix.lower(), "max_frames": k})
run_job(job, Worker())
job = storage.get_job(job["id"])
print(f"\nproject {p['id']} status={job['status']} error={job['error']} time={time.time()-t0:.0f}s")
for i in storage.list_images(p["id"]):
    a = i["analysis"]
    print(f"  {i['filename']:22s} view={i['view']!s:7s} person={a.get('video',{}).get('person_area')} q={a.get('quality',{}).get('score')} {a.get('view_reason')}")
