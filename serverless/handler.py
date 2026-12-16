"""RunPod Serverless worker: 7 product photos + real dimensions -> optimised GLB.

The AI pipeline is the studio's own (app/jobs.py); this file only downloads the
photos, runs that pipeline on a throw-away project and uploads the results to the
pre-signed URLs given by the backend. No storage credentials live on the GPU.

Input (all URLs are pre-signed by the VIDA backend):

    {"images":     {"front": url, "back": url, "left": url, "right": url,
                    "top": url, "front_left_45": url, "front_right_45": url},
     "dimensions": {"width": 180, "height": 220, "depth": 60},          # cm
     "quality":    "standard",
     "upload":     {"glb": url, "lod1": url, "lod2": url, "thumbnail": url}}

Output: {"ok": true, "files": [...], "triangles": {...}, ...} or {"error": "..."}
(RunPod marks the job FAILED when the output has an "error" key).

Hunyuan3D-2mv builds the shape from front / left / back / right. "top" and the two
45 degree photos add real pixels to the texture.
"""
from __future__ import annotations

import io
import logging
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

os.environ.setdefault("FAS_DATA_DIR", "/tmp/fas-data")     # throw-away: nothing is kept on the worker
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from PIL import Image, ImageOps  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("vida.worker")

# request name -> studio view label
VIEWS = {"front": "front", "back": "back", "left": "left", "right": "right", "top": "top",
         "front_left_45": "detail", "front_right_45": "detail"}
REQUIRED = tuple(VIEWS)
MAX_BYTES = 20 * 1024 * 1024
MIN_SIDE = 512
MAX_PIXELS = 40_000_000
LODS = {"glb": {"target_faces": 50000, "texture_size": 2048},
        "lod1": {"target_faces": 20000, "texture_size": 1024},
        "lod2": {"target_faces": 8000, "texture_size": 512}}


class BadInput(ValueError):
    """The request itself is wrong: retrying it cannot help."""


def _check_url(url: str) -> str:
    allowed = ("https://",) + (("http://",) if os.environ.get("ALLOW_HTTP") == "1" else ())
    if not isinstance(url, str) or not url.startswith(allowed):
        raise BadInput("every file address must be an https URL")
    return url


def download(url: str) -> bytes:
    with urllib.request.urlopen(_check_url(url), timeout=60) as r:
        data = r.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise BadInput("photo is larger than 20 MB")
    return data


def upload(url: str, path: Path, content_type: str):
    body = path.read_bytes()
    for attempt in range(3):
        try:
            req = urllib.request.Request(_check_url(url), data=body, method="PUT",
                                         headers={"Content-Type": content_type})
            with urllib.request.urlopen(req, timeout=120):
                return
        except OSError as e:
            if attempt == 2:
                raise RuntimeError(f"result upload failed: {e}") from e
            time.sleep(3 * (attempt + 1))


def validate(inp: dict) -> tuple[dict, dict, str, dict]:
    images, dims = inp.get("images") or {}, inp.get("dimensions") or {}
    missing = [v for v in REQUIRED if not images.get(v)]
    if missing:
        raise BadInput(f"missing photos: {', '.join(missing)}")
    try:
        size = {k: float(dims[k]) for k in ("width", "height", "depth")}
    except (KeyError, TypeError, ValueError):
        raise BadInput("dimensions.width / height / depth (cm) are required") from None
    if not all(0 < v <= 1000 for v in size.values()):
        raise BadInput("dimensions must be between 0 and 1000 cm")
    quality = inp.get("quality", "high")
    if quality not in ("draft", "standard", "high"):
        raise BadInput("quality must be draft, standard or high")
    out = inp.get("upload") or {}
    if not out.get("glb"):
        raise BadInput("upload.glb URL is required")
    return images, size, quality, out


def fetch_photos(images: dict) -> list[tuple[str, bytes]]:
    photos = []
    for name, view in VIEWS.items():
        try:
            data = download(images[name])
        except BadInput:
            raise
        except OSError as e:
            raise RuntimeError(f"cannot download the {name} photo: {e}") from e
        try:
            img = Image.open(io.BytesIO(data))
            if img.size[0] * img.size[1] > MAX_PIXELS:
                raise BadInput(f"{name} photo has too many pixels")
            img = ImageOps.exif_transpose(img).convert("RGB")
        except BadInput:
            raise
        except Exception:
            raise BadInput(f"{name} is not a readable image") from None
        if min(img.size) < MIN_SIDE:
            raise BadInput(f"{name} photo is smaller than {MIN_SIDE} px")
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=95)
        photos.append((view, buf.getvalue()))
    return photos


def generate(photos, size, quality, progress):
    """Run the studio pipeline on a temporary project. Returns (project_id, export dir)."""
    from app import jobs, storage

    class _Flags:                      # the studio's queue object is only asked for cancel flags
        cancel_flags: set = set()

    proj = storage.create_project("vida")
    pid = proj["id"]
    try:
        for i, (view, data) in enumerate(photos):
            img = storage.add_image(pid, f"{view}_{i}.jpg", ".jpg")
            storage.original_path(img).write_bytes(data)
            storage.update_image(img["id"], view=view)
        texture = 4096 if quality == "high" else 2048
        job = storage.create_job(pid, "api", {
            "quality": quality, "texture_size": texture, "formats": ["web_glb"], "paint_refs": "multi",
            "web_target_faces": LODS["glb"]["target_faces"], "web_texture_size": texture,
            "known_dimension": {"size": size, "unit": "cm"}})
        jobs.bus.publish = lambda event: event.get("job") and progress(event["job"])
        jobs.run_job(job, _Flags())
        done = storage.get_job(job["id"])
        if done["status"] != "done":
            raise RuntimeError(done["error"] or "generation failed")
        return pid, storage.project_dir(pid)
    except Exception:
        storage.delete_project(pid)
        raise


def make_lods(project: Path) -> dict[str, Path]:
    """LOD1 / LOD2 from the master GLB (the watermarked colour image is carried along)."""
    from app.pipeline import export as E
    edir = project / "export"
    files = {"glb": edir / "model_web.glb"}
    outputs = [{"format": "web_glb", "path": str(edir / f"{name}.glb"), "draco": True, **cfg}
               for name, cfg in LODS.items() if name != "glb"]   # phone versions stay small
    E.run_blender("convert_export.py", {"src": str(edir / "model.glb"), "outputs": outputs}, edir / "lod_job.json")
    meta = E.vida_mark.read_glb(files["glb"].read_bytes())[0]["asset"].get("extras") or {}
    for name in ("lod1", "lod2"):
        path = edir / f"{name}.glb"
        if path.exists():
            E.tag_file(path, meta)
            files[name] = path
    return files


def triangles(path: Path) -> int:
    from app.pipeline import vida_mark
    doc = vida_mark.read_glb(path.read_bytes())[0]
    return sum(doc["accessors"][p["indices"]]["count"] // 3 for m in doc["meshes"] for p in m["primitives"])


def diagnostics(pid: str) -> dict:
    """Why a texture looks the way it does: which photos landed on the model, and the chosen materials."""
    from app import storage
    data = storage.get_project(pid)["data"]
    photos = data.get("generation", {}).get("texture", {}).get("photo_projection", [])
    return {"projection": [{k: r.get(k) for k in ("photo", "iou", "used", "azimuth", "elevation")} for r in photos],
            "materials": [{"color": z.get("color"), "share": z.get("share"), "material": z.get("material")}
                          for z in data.get("materials", {}).get("zones", [])]}


def download_models() -> dict:
    """One-time setup, sent from the RunPod console: {"input": {"setup": "models"}}.
    Puts the ~16 GB of checkpoints on the network volume (safe to repeat: resumes)."""
    if not Path("/runpod-volume").is_dir():
        return {"error": "no network volume: attach one to the endpoint first"}
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "download_models.py")],
                       capture_output=True, text=True)
    tail = (r.stdout + r.stderr)[-1500:]
    return {"ok": True, "log": tail} if r.returncode == 0 else {"error": f"download failed: {tail}"}


def warm_up() -> dict:
    """{"input": {"setup": "warm"}}: wakes the worker before real jobs arrive and reads the
    checkpoints once, so the first model loads from memory instead of the network volume."""
    from app.config import MODELS_DIR

    read = 0
    for path in MODELS_DIR.rglob("*"):
        if path.is_file():
            with path.open("rb") as f:
                while chunk := f.read(16 * 1024 * 1024):
                    read += len(chunk)
    if not read:
        return {"error": "models are not on the volume yet: run the models setup first"}
    return {"ok": True, "warm": True, "gb": round(read / 1e9, 1), "ready_at": time.time()}


def handler(job: dict) -> dict:
    setup = (job.get("input") or {}).get("setup")
    if setup == "models":
        return download_models()
    if setup == "warm":
        return warm_up()
    started = time.time()
    pid = None
    try:
        images, size, quality, out = validate(job.get("input") or {})

        def progress(j):
            try:
                import runpod
                runpod.serverless.progress_update(job, {"stage": j["stage"], "progress": round(100 * (j["progress"] or 0))})
            except Exception:      # progress is cosmetic (and unavailable in local tests)
                pass

        photos = fetch_photos(images)
        pid, project = generate(photos, size, quality, progress)
        files = make_lods(project)
        sent = []
        for name, path in files.items():
            if out.get(name):
                upload(out[name], path, "model/gltf-binary")
                sent.append(name)
        thumb = project / "thumbnail.png"
        if out.get("thumbnail") and thumb.exists():
            upload(out["thumbnail"], thumb, "image/png")
            sent.append("thumbnail")
        return {"ok": True, "files": sent, "triangles": {n: triangles(p) for n, p in files.items()},
                **diagnostics(pid),
                "bytes": {n: p.stat().st_size for n, p in files.items()},
                "seconds": round(time.time() - started, 1)}
    except BadInput as e:
        return {"error": f"bad_input: {e}"}
    except Exception as e:  # noqa: BLE001 - the job fails, the worker survives
        log.exception("job %s failed", job.get("id"))
        oom = "out of memory" in str(e).lower()
        return {"error": f"{'vram: ' if oom else ''}{e}"[:500], "refresh_worker": oom}
    finally:
        if pid:
            from app import storage
            storage.delete_project(pid)
        shutil.rmtree("/tmp/fas-data/logs", ignore_errors=True)
        try:
            from app import gpu
            gpu.free_memory()
        except Exception:
            pass


if __name__ == "__main__":
    import runpod
    runpod.serverless.start({"handler": handler})
