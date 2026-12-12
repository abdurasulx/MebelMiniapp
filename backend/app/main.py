"""FURNITURE AI 3D STUDIO - FastAPI backend."""
from __future__ import annotations

import asyncio
import io
import logging
import logging.handlers
import shutil
import zipfile
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import gpu, storage
from .config import (FRONTEND_DIST, LOG_DIR, QUALITY_PRESETS, ROOT, find_blender, load_settings, model_status,
                     save_settings, turbo_available)
from .jobs import bus, worker

# ------------------------------------------------------------------ logging
LOG_DIR.mkdir(parents=True, exist_ok=True)
fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
fh = logging.handlers.RotatingFileHandler(LOG_DIR / "studio.log", maxBytes=5_000_000, backupCount=5)
fh.setFormatter(fmt)
sh = logging.StreamHandler()
sh.setFormatter(fmt)
logging.basicConfig(level=logging.INFO, handlers=[fh, sh])
log = logging.getLogger("studio")

app = FastAPI(title="Furniture AI 3D Studio", version="1.0.0")
from .api_v1 import api_key as _api_key, router as _api_v1  # noqa: E402
app.include_router(_api_v1)
from .mobile import router as _mobile  # noqa: E402
app.include_router(_mobile)

MAX_IMAGES = 20
MIN_IMAGES = 4
ALLOWED = {".jpg", ".jpeg", ".png", ".webp"}


@app.on_event("startup")
async def _startup():
    bus.bind(asyncio.get_running_loop())
    worker.start()
    asyncio.create_task(_telemetry_loop())
    log.info("Furniture AI 3D Studio started. GPU: %s", gpu.vram_info())
    _api_key()   # make sure the integration API key exists (data/api_key.txt)
    log.info("Integration API v1 ready at /api/v1 (key in data/api_key.txt or FAS_API_KEY)")


async def _telemetry_loop():
    while True:
        await asyncio.sleep(2)
        if bus.subscribers:
            bus.publish({"type": "telemetry", "gpu": gpu.gpu_telemetry(), "busy": worker.current})


# ------------------------------------------------------------------ helpers
def _project_or_404(pid: str) -> dict:
    p = storage.get_project(pid)
    if not p:
        raise HTTPException(404, "Project not found")
    return p


def _image_or_404(iid: str) -> dict:
    i = storage.get_image(iid)
    if not i:
        raise HTTPException(404, "Image not found")
    return i


def _full_project(pid: str) -> dict:
    p = _project_or_404(pid)
    p["images"] = storage.list_images(pid)
    p["jobs"] = storage.list_jobs(pid, limit=10)
    d = storage.project_dir(pid)
    p["files"] = {
        "high": (d / "geometry" / "high.glb").exists(),
        "low": (d / "geometry" / "low.glb").exists(),
        "low_uv": (d / "geometry" / "low_uv.glb").exists(),
        "albedo": (d / "texture" / "albedo.png").exists(),
        "model": (d / "export" / "model.glb").exists(),
        "web": (d / "export" / "model_web.glb").exists(),
        "thumbnail": (d / "thumbnail.png").exists(),
    }
    p["texture_maps"] = [m for m in ("albedo", "normal", "roughness", "metallic", "ao", "orm", "zones")
                         if (d / "texture" / f"{m}.png").exists()]
    p["generated_views"] = sorted(f.name for f in (d / "texture" / "views").glob("*.png")) if (d / "texture" / "views").exists() else []
    return p


# ------------------------------------------------------------------ system
@app.get("/api/system")
def system():
    return {"gpu": gpu.vram_info(), "telemetry": gpu.gpu_telemetry(), "models": model_status(),
            "blender": find_blender(), "turbo_available": turbo_available(), "busy_job": worker.current,
            "queue": worker.q.qsize(), "presets": QUALITY_PRESETS, "settings": load_settings(),
            "offline": True}


@app.get("/api/settings")
def get_settings():
    return load_settings()


@app.put("/api/settings")
def put_settings(body: dict):
    if "texture_size" in body and int(body["texture_size"]) not in (1024, 2048, 4096):
        raise HTTPException(400, "texture_size must be 1024, 2048 or 4096")
    if "quality" in body and body["quality"] not in QUALITY_PRESETS:
        raise HTTPException(400, "unknown quality preset")
    return save_settings(body)


# ------------------------------------------------------------------ projects
class ProjectIn(BaseModel):
    name: str = "Untitled furniture"


class ProjectPatch(BaseModel):
    name: str | None = None
    category: str | None = None
    notes: str | None = None


@app.get("/api/projects")
def projects():
    return storage.list_projects()


@app.post("/api/projects")
def create_project(body: ProjectIn):
    return storage.create_project(body.name.strip() or "Untitled furniture")


@app.get("/api/projects/{pid}")
def get_project(pid: str):
    return _full_project(pid)


@app.patch("/api/projects/{pid}")
def patch_project(pid: str, body: ProjectPatch):
    _project_or_404(pid)
    data = {}
    if body.category is not None:
        data["category_manual"] = body.category
    if body.notes is not None:
        data["notes"] = body.notes
    storage.update_project(pid, name=body.name, category=body.category, data=data)
    return _full_project(pid)


@app.delete("/api/projects/{pid}")
def delete_project(pid: str):
    _project_or_404(pid)
    for j in storage.list_jobs(pid):
        if j["status"] in ("running", "queued"):
            raise HTTPException(409, "A job is running for this project - cancel it first")
    storage.delete_project(pid)
    return {"ok": True}


@app.post("/api/projects/{pid}/duplicate")
def duplicate_project(pid: str):
    p = _project_or_404(pid)
    new = storage.create_project(p["name"] + " (copy)")
    src, dst = storage.project_dir(pid), storage.project_dir(new["id"])
    shutil.rmtree(dst)
    shutil.copytree(src, dst)
    for img in storage.list_images(pid):
        ni = storage.add_image(new["id"], img["filename"], img["ext"])
        storage.update_image(ni["id"], view=img["view"], view_source=img["view_source"], excluded=img["excluded"],
                             analysis=img["analysis"])
        for a, b in ((src / "images/original" / f"{img['id']}{img['ext']}", dst / "images/original" / f"{ni['id']}{img['ext']}"),
                     (src / "images/processed" / f"{img['id']}.png", dst / "images/processed" / f"{ni['id']}.png"),
                     (src / "images/processed" / f"{img['id']}_thumb.jpg", dst / "images/processed" / f"{ni['id']}_thumb.jpg")):
            if (dst / a.relative_to(src)).exists():
                (dst / a.relative_to(src)).rename(b)
    storage.update_project(new["id"], status=p["status"], category=p["category"], data=p["data"])
    return _full_project(new["id"])


# ------------------------------------------------------------------ images
def _save_upload(f: UploadFile, dst: Path):
    with dst.open("wb") as out:
        shutil.copyfileobj(f.file, out)
    from PIL import Image
    try:
        with Image.open(dst) as im:
            im.verify()
    except Exception:
        dst.unlink(missing_ok=True)
        raise HTTPException(400, f"{f.filename}: not a valid image")


@app.post("/api/projects/{pid}/images")
def upload_images(pid: str, files: list[UploadFile] = File(...)):
    _project_or_404(pid)
    existing = len(storage.list_images(pid))
    if existing + len(files) > MAX_IMAGES:
        raise HTTPException(400, f"At most {MAX_IMAGES} photos per project ({existing} already uploaded)")
    added, errors = [], []
    for f in files:
        ext = Path(f.filename or "").suffix.lower()
        if ext not in ALLOWED:
            errors.append(f"{f.filename}: unsupported format (use JPG, PNG or WEBP)")
            continue
        img = storage.add_image(pid, f.filename, ext)
        try:
            _save_upload(f, storage.original_path(img))
            added.append(img)
        except HTTPException as e:
            storage.delete_image(img["id"])
            errors.append(e.detail)
    storage.update_project(pid, status="images")
    return {"added": added, "errors": errors}


@app.post("/api/projects/{pid}/video")
def upload_video(pid: str, file: UploadFile = File(...), max_frames: int = 8):
    """Import a product video: the job extracts sharp, person-free frames from distinct angles."""
    from .pipeline.video import VIDEO_EXT, probe
    _project_or_404(pid)
    _check_not_busy(pid)
    ext = Path(file.filename or "").suffix.lower()
    if ext not in VIDEO_EXT:
        raise HTTPException(400, f"Unsupported video format {ext} (use {', '.join(sorted(VIDEO_EXT))})")
    vdir = storage.project_dir(pid) / "video"
    vdir.mkdir(exist_ok=True)
    name = f"{storage.new_id()}{ext}"
    with (vdir / name).open("wb") as out:
        shutil.copyfileobj(file.file, out)
    try:
        info = probe(vdir / name)
    except ValueError as e:
        (vdir / name).unlink(missing_ok=True)
        raise HTTPException(400, str(e))
    if info["duration"] > 600:
        (vdir / name).unlink(missing_ok=True)
        raise HTTPException(400, "Video is longer than 10 minutes - trim it first")
    _make_browser_preview(vdir / name)
    storage.update_project(pid, data={"video_files": {name: {"original_name": file.filename,
                                                            "duration": round(info["duration"], 2),
                                                            "width": info["width"], "height": info["height"]}}})
    if int(max_frames) == 0:   # upload only - the user picks frames manually
        return {"video": name}
    return worker.submit(pid, "video", {"video": name, "original_name": file.filename,
                                        "max_frames": max(2, min(int(max_frames), 16))})


BROWSER_CODECS = {"h264", "vp8", "vp9", "av1"}


def _make_browser_preview(path: Path):
    """Browsers can't play HEVC/ProRes (typical iPhone .mov) - make an H.264 copy for the frame picker.
    Frames are still extracted from the original file at full quality."""
    import subprocess
    try:
        codec = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name",
                                "-of", "default=nw=1:nk=1", str(path)], capture_output=True, text=True, timeout=30).stdout.strip()
        if codec in BROWSER_CODECS and path.suffix.lower() in (".mp4", ".webm", ".m4v"):
            return
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(path), "-an", "-c:v", "libx264", "-preset", "veryfast",
                        "-crf", "23", "-vf", "scale='min(1080,iw)':-2", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                        str(path.with_suffix(".preview.mp4"))], check=True, timeout=1800)
    except Exception as e:  # preview is a convenience; auto-pick still works without it
        log.warning("browser preview for %s failed: %s", path.name, e)


@app.get("/api/projects/{pid}/videos")
def list_videos(pid: str):
    p = _project_or_404(pid)
    vdir = storage.project_dir(pid) / "video"
    meta = p["data"].get("video_files", {})
    out = []
    for f in sorted(vdir.glob("*")) if vdir.exists() else []:
        if f.is_file() and not f.name.endswith(".preview.mp4"):
            m = meta.get(f.name, {})
            prev = f.with_suffix(".preview.mp4")
            out.append({"name": f.name, "original_name": m.get("original_name", f.name),
                        "duration": m.get("duration"),
                        "url": f"/api/projects/{pid}/file/video/{(prev if prev.exists() else f).name}"})
    return out


class FramePick(BaseModel):
    video: str
    t: float
    view: str


@app.post("/api/projects/{pid}/video/frame")
def pick_video_frame(pid: str, body: FramePick):
    """Save the video frame at time `t` as a photo with a view chosen by the user."""
    import cv2
    from PIL import Image as PILImage
    from .pipeline.images import VIEWS
    _project_or_404(pid)
    if body.view not in VIEWS:
        raise HTTPException(400, f"view must be one of {VIEWS}")
    vpath = (storage.project_dir(pid) / "video" / Path(body.video).name)
    if not vpath.exists():
        raise HTTPException(404, "video not found")
    if len(storage.list_images(pid)) >= MAX_IMAGES:
        raise HTTPException(400, f"Project already has {MAX_IMAGES} photos - delete one first")
    c = cv2.VideoCapture(str(vpath))
    c.set(cv2.CAP_PROP_POS_MSEC, max(0.0, body.t) * 1000)
    ok, frame = c.read()
    c.release()
    if not ok:
        raise HTTPException(400, "could not read a frame at that time")
    # pressing the same button again at the same moment must not create duplicates
    for other in storage.list_images(pid):
        ov = other["analysis"].get("video") or {}
        if ov.get("source") == vpath.name and abs((ov.get("t") or -9) - body.t) < 0.05:
            if other["view"] == body.view:
                return other
            if ov.get("picked"):          # same moment, different label -> just relabel it
                for o2 in storage.list_images(pid):
                    if o2["id"] != other["id"] and o2["view"] == body.view and body.view in ("front", "left", "back", "right"):
                        storage.update_image(o2["id"], view="detail", view_source="manual")
                return storage.update_image(other["id"], view=body.view, view_source="manual")
    # the user's explicit choice replaces earlier photos with the same front/left/back/right view
    if body.view in ("front", "left", "back", "right"):
        for other in storage.list_images(pid):
            if other["view"] == body.view:
                storage.update_image(other["id"], view="detail", view_source="manual")
    orig = storage.get_project(pid)["data"].get("video_files", {}).get(vpath.name, {}).get("original_name", vpath.name)
    img = storage.add_image(pid, f"{Path(orig).stem}_{body.t:05.1f}s_{body.view}.jpg", ".jpg")
    PILImage.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)).save(storage.original_path(img), quality=95)
    return storage.update_image(img["id"], view=body.view, view_source="manual",
                                analysis={"video": {"t": round(body.t, 2), "person_area": None, "source": vpath.name,
                                                    "picked": True}})


@app.put("/api/images/{iid}/file")
def replace_image(iid: str, file: UploadFile = File(...)):
    img = _image_or_404(iid)
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED:
        raise HTTPException(400, "unsupported format")
    storage.original_path(img).unlink(missing_ok=True)
    storage.processed_path(img).unlink(missing_ok=True)
    storage.thumb_path(img).unlink(missing_ok=True)
    storage._q("UPDATE images SET ext=?, filename=?, analysis='{}' WHERE id=?", (ext, file.filename, iid), commit=True)
    img = storage.get_image(iid)
    _save_upload(file, storage.original_path(img))
    return img


class ImagePatch(BaseModel):
    view: str | None = None
    excluded: bool | None = None


@app.patch("/api/images/{iid}")
def patch_image(iid: str, body: ImagePatch):
    _image_or_404(iid)
    fields = {}
    if body.view is not None:
        from .pipeline.images import VIEWS
        if body.view not in VIEWS:
            raise HTTPException(400, f"view must be one of {VIEWS}")
        fields.update(view=body.view, view_source="manual")
    if body.excluded is not None:
        fields["excluded"] = body.excluded
    return storage.update_image(iid, **fields) if fields else storage.get_image(iid)


@app.delete("/api/images/{iid}")
def delete_image(iid: str):
    _image_or_404(iid)
    storage.delete_image(iid)
    return {"ok": True}


@app.get("/api/images/{iid}/{kind}")
def image_file(iid: str, kind: str):
    img = _image_or_404(iid)
    path = {"original": storage.original_path(img), "processed": storage.processed_path(img),
            "thumb": storage.thumb_path(img)}.get(kind)
    if path is None:
        raise HTTPException(404)
    if not path.exists():
        path = storage.original_path(img)
    return FileResponse(path, headers={"Cache-Control": "no-cache"})


# ------------------------------------------------------------------ jobs
class GenerateIn(BaseModel):
    quality: str | None = None
    texture_size: int | None = None
    from_stage: str | None = None
    use_turbo: bool | None = None
    paint_refs: str | None = None   # front | multi
    seed: int | None = None
    target_faces: int | None = None
    octree_resolution: int | None = None
    steps: int | None = None


def _check_not_busy(pid: str):
    for j in storage.list_jobs(pid, limit=20):
        if j["status"] in ("running", "queued"):
            raise HTTPException(409, "This project already has a job running or queued")


@app.post("/api/projects/{pid}/analyze")
def analyze(pid: str):
    _project_or_404(pid)
    _check_not_busy(pid)
    if not storage.list_images(pid):
        raise HTTPException(400, "Upload photos first")
    return worker.submit(pid, "analyze", {})


@app.post("/api/projects/{pid}/generate")
def generate(pid: str, body: GenerateIn):
    _project_or_404(pid)
    _check_not_busy(pid)
    imgs = storage.list_images(pid, include_excluded=False)
    if not imgs:
        raise HTTPException(400, "Upload photos first")
    params = body.model_dump(exclude_none=True)
    if params.get("quality") and params["quality"] not in QUALITY_PRESETS:
        raise HTTPException(400, "unknown quality")
    if params.get("texture_size") and params["texture_size"] not in (1024, 2048, 4096):
        raise HTTPException(400, "texture_size must be 1024/2048/4096")
    params.setdefault("formats", ["web_glb"])
    return worker.submit(pid, "generate", params)


@app.post("/api/projects/{pid}/regenerate/{what}")
def regenerate(pid: str, what: str, body: GenerateIn):
    _project_or_404(pid)
    _check_not_busy(pid)
    if what not in ("geometry", "texture"):
        raise HTTPException(400, "what must be geometry or texture")
    d = storage.project_dir(pid)
    if what == "texture" and not (d / "geometry" / "low.glb").exists():
        raise HTTPException(400, "Generate geometry first")
    params = body.model_dump(exclude_none=True)
    params["formats"] = ["web_glb"]
    return worker.submit(pid, what, params)


class MaterialsIn(BaseModel):
    zones: list[dict]


@app.put("/api/projects/{pid}/materials")
def set_materials(pid: str, body: MaterialsIn):
    from .pipeline.pbr import MATERIAL_PRESETS
    p = _project_or_404(pid)
    _check_not_busy(pid)
    for z in body.zones:
        if z.get("material") not in MATERIAL_PRESETS:
            raise HTTPException(400, f"unknown material {z.get('material')}")
        z["material_source"] = "manual"
    storage.update_project(pid, data={"materials": {"zones": body.zones}})
    return worker.submit(pid, "materials", {"formats": ["web_glb"]})


@app.get("/api/materials")
def materials():
    from .pipeline.pbr import MATERIAL_PRESETS
    return MATERIAL_PRESETS


class ExportIn(BaseModel):
    formats: list[str] = ["web_glb"]


@app.post("/api/projects/{pid}/export")
def export(pid: str, body: ExportIn):
    _project_or_404(pid)
    _check_not_busy(pid)
    if not (storage.project_dir(pid) / "texture" / "albedo.png").exists():
        raise HTTPException(400, "Generate the textured model first")
    bad = set(body.formats) - {"glb", "web_glb", "gltf", "obj", "fbx", "stl", "usdz"}
    if bad:
        raise HTTPException(400, f"unknown formats {bad}")
    return worker.submit(pid, "export", {"formats": body.formats})


@app.get("/api/jobs")
def jobs(project: str | None = None):
    return storage.list_jobs(project)


@app.post("/api/jobs/{jid}/cancel")
def cancel(jid: str):
    worker.cancel(jid)
    return {"ok": True}


@app.post("/api/jobs/{jid}/retry")
def retry(jid: str):
    j = storage.get_job(jid)
    if not j:
        raise HTTPException(404)
    _check_not_busy(j["project_id"])
    params = dict(j["params"])
    failed = params.pop("failed_stage", None)
    if failed and j["kind"] in ("generate", "geometry", "texture"):
        params["from_stage"] = failed
    return worker.submit(j["project_id"], j["kind"], params)


# ------------------------------------------------------------------ dimensions
class CalibrateIn(BaseModel):
    axis: str
    value: float
    unit: str = "cm"


@app.post("/api/projects/{pid}/calibrate")
def calibrate(pid: str, body: CalibrateIn):
    import trimesh
    from .pipeline import measure as M
    _project_or_404(pid)
    _check_not_busy(pid)
    path = storage.project_dir(pid) / "geometry" / "high.glb"
    if not path.exists():
        raise HTTPException(400, "Generate geometry first")
    if body.unit not in M.UNIT_TO_M:
        raise HTTPException(400, "unit must be mm, cm or m")
    mesh = trimesh.load(path, force="mesh")
    try:
        s = M.calibrate(mesh, body.axis, body.value, body.unit)
    except ValueError as e:
        raise HTTPException(400, str(e))
    meas = M.measure(mesh, s)
    storage.update_project(pid, data={"calibration": {"axis": body.axis, "value": body.value, "unit": body.unit,
                                                      "scale_m_per_unit": s}, "measurements": meas})
    job = None
    if (storage.project_dir(pid) / "texture" / "albedo.png").exists():
        job = worker.submit(pid, "export", {"formats": _existing_formats(pid)})  # re-scale exported files
    return {"measurements": meas, "job": job}


@app.delete("/api/projects/{pid}/calibrate")
def clear_calibration(pid: str):
    import trimesh
    from .pipeline import measure as M
    p = _project_or_404(pid)
    _check_not_busy(pid)
    data = p["data"]
    data.pop("calibration", None)
    path = storage.project_dir(pid) / "geometry" / "high.glb"
    if path.exists():
        data["measurements"] = M.measure(trimesh.load(path, force="mesh"), None)
    storage.update_project(pid, data=data, merge=False)
    job = None
    if (storage.project_dir(pid) / "texture" / "albedo.png").exists():
        job = worker.submit(pid, "export", {"formats": _existing_formats(pid)})
    return {"measurements": data.get("measurements"), "job": job}


def _existing_formats(pid: str) -> list[str]:
    ex = storage.get_project(pid)["data"].get("exports", {})
    return [f for f in ex if f != "glb"] or ["web_glb"]


# ------------------------------------------------------------------ files & downloads
@app.get("/api/projects/{pid}/file/{path:path}")
def project_file(pid: str, path: str):
    base = storage.project_dir(pid).resolve()
    f = (base / path).resolve()
    if base not in f.parents or not f.is_file():
        raise HTTPException(404)
    return FileResponse(f, headers={"Cache-Control": "no-cache"})


@app.get("/api/projects/{pid}/download/{fmt}")
def download(pid: str, fmt: str):
    p = _project_or_404(pid)
    d = storage.project_dir(pid)
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in p["name"]).strip("_") or "furniture"
    single = {"glb": d / "export" / "model.glb", "web_glb": d / "export" / "model_web.glb",
              "stl": d / "export" / "model_mm.stl", "usdz": d / "export" / "model.usdz"}
    if fmt in single:
        f = single[fmt]
        if not f.exists():
            raise HTTPException(404, f"{fmt} not exported yet")
        suffix = {"glb": ".glb", "web_glb": "_web.glb", "stl": "_mm.stl", "usdz": ".usdz"}[fmt]
        return FileResponse(f, filename=f"{safe}{suffix}")
    folders = {"fbx": d / "export" / "fbx", "obj": d / "export" / "obj", "gltf": d / "export" / "gltf",
               "textures": d / "texture"}
    if fmt == "project":
        folder = d
    elif fmt in folders:
        folder = folders[fmt]
    else:
        raise HTTPException(404)
    if not folder.exists():
        raise HTTPException(404, f"{fmt} not exported yet")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        tex_names = {"albedo.png", "normal.png", "roughness.png", "metallic.png", "ao.png", "orm.png"}
        for f in folder.rglob("*"):
            if not f.is_file():
                continue
            if fmt != "project" and f.suffix == ".json":
                continue
            if fmt == "textures" and f.name not in tex_names:
                continue
            z.write(f, f.relative_to(folder))
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/zip",
                             headers={"Content-Disposition": f'attachment; filename="{safe}_{fmt}.zip"'})


# ------------------------------------------------------------------ example project
@app.post("/api/examples/{name}")
def load_example(name: str):
    ex = ROOT / "examples" / name
    if not ex.is_dir():
        raise HTTPException(404, "example not found")
    p = storage.create_project(f"Example - {name.replace('_', ' ').title()}")
    for f in sorted(ex.iterdir()):
        if f.suffix.lower() in ALLOWED:
            img = storage.add_image(p["id"], f.name, f.suffix.lower())
            shutil.copy(f, storage.original_path(img))
    storage.update_project(p["id"], status="images")
    return _full_project(p["id"])


@app.get("/api/examples")
def list_examples():
    d = ROOT / "examples"
    return [x.name for x in sorted(d.iterdir()) if x.is_dir()] if d.exists() else []


# ------------------------------------------------------------------ websocket
@app.websocket("/ws")
async def ws(websocket: WebSocket):
    await websocket.accept()
    q = bus.subscribe()
    try:
        await websocket.send_json({"type": "hello", "busy": worker.current})
        while True:
            ev = await q.get()
            await websocket.send_json(ev)
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        bus.unsubscribe(q)


# ------------------------------------------------------------------ frontend (built SPA)
if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}")
    def spa(full_path: str):
        f = FRONTEND_DIST / full_path
        if full_path and f.is_file():
            return FileResponse(f)
        return FileResponse(FRONTEND_DIST / "index.html")
else:
    @app.get("/")
    def no_frontend():
        return JSONResponse({"message": "Frontend not built. Run ./install.sh (or npm run build in frontend/)."})
