"""Integration API v1 - for an external platform (e.g. a marketplace backend).

    POST /api/v1/jobs                  create a 3D job from a video or photos
    GET  /api/v1/jobs/{job_id}         job state (+ result links when done)
    GET  /api/v1/jobs/{job_id}/files/{kind}   download: glb | usdz | glb_full | thumbnail
    GET  /api/v1/jobs                  recent jobs (optionally ?external_id=...)
    POST /api/v1/photo-check           instant check of one photo while capturing (cut off / blurry / dark)

Every request needs the header  X-API-Key: <key>  (or Authorization: Bearer <key>).
The key is read from FAS_API_KEY or created once in data/api_key.txt.
"""
from __future__ import annotations

import json
import os
import secrets
import shutil
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse

from . import storage
from .config import DATA_DIR, QUALITY_PRESETS

router = APIRouter(prefix="/api/v1", tags=["integration"])

_KEY_FILE = DATA_DIR / "api_key.txt"
PHOTO_EXT = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi"}
VIEWS = {"front", "back", "left", "right", "top", "bottom", "detail"}


def api_key() -> str:
    env = os.environ.get("FAS_API_KEY")
    if env:
        return env
    if not _KEY_FILE.exists():
        _KEY_FILE.write_text(secrets.token_urlsafe(32))
        _KEY_FILE.chmod(0o600)
    return _KEY_FILE.read_text().strip()


def require_key(x_api_key: str | None = Header(default=None), authorization: str | None = Header(default=None)):
    given = x_api_key or (authorization[7:] if authorization and authorization.lower().startswith("bearer ") else None)
    if not given or not secrets.compare_digest(given, api_key()):
        raise HTTPException(401, "invalid or missing API key")


# ------------------------------------------------------------------ state
STATUS_MAP = {"queued": "queued", "running": "processing", "done": "done", "failed": "failed", "cancelled": "cancelled"}
FILES = {"glb": "export/model_web.glb", "usdz": "export/model.usdz", "glb_full": "export/model.glb",
         "thumbnail": "thumbnail.png"}


def _queue_position(job: dict) -> int | None:
    if job["status"] != "queued":
        return None
    waiting = [j for j in storage.list_jobs(limit=500) if j["status"] in ("queued", "running")]
    waiting.sort(key=lambda j: (j["status"] != "running", j["created"]))
    ids = [j["id"] for j in waiting]
    return ids.index(job["id"]) if job["id"] in ids else None


def _warnings(gen: dict) -> list[dict]:
    """Quality problems in the photos the 3D model was actually built from."""
    out = []
    for view, iid in (gen.get("views_used") or {}).items():
        img = storage.get_image(iid)
        if img:
            for issue in (img["analysis"].get("quality") or {}).get("issues", []):
                out.append({"view": view, "issue": issue})
    return out


def views_from_angles(angles: list[float], tol: float = 25.0) -> list[str]:
    """Gyroscope azimuths (0 front, 90 item's left, 180 back, 270 right) -> one label per photo.
    The photo closest to each main direction (within `tol`) gets that label, the rest are 'detail'."""
    labels = ["detail"] * len(angles)
    for view, target in (("front", 0), ("left", 90), ("back", 180), ("right", 270)):
        errs = [abs((a - target + 180) % 360 - 180) for a in angles]
        k = min(range(len(angles)), key=lambda i: errs[i])
        if errs[k] <= tol and labels[k] == "detail":
            labels[k] = view
    return labels


def job_state(job_id: str) -> dict:
    job = storage.get_job(job_id)
    if not job:
        raise HTTPException(404, "job not found")
    p = storage.get_project(job["project_id"]) or {"data": {}, "name": None}
    d = storage.project_dir(job["project_id"])
    status = STATUS_MAP.get(job["status"], job["status"])
    out = {
        "job_id": job["id"],
        "external_id": job["params"].get("external_id"),
        "name": p.get("name"),
        "status": status,
        "stage": job["stage"],
        "progress": round(100 * (job["progress"] or 0), 1),
        "message": job["message"],
        "error": job["error"] if status == "failed" else None,
        "queue_position": _queue_position(job),
        "created_at": job["created"],
        "started_at": job["started"],
        "finished_at": job["finished"],
        "result": None,
    }
    if status == "done":
        data = p["data"]
        m = data.get("measurements") or {}
        gen = data.get("generation") or {}
        scale = data.get("export_scale") or 1.0
        raw = m.get("raw_units") or {}
        files = {k: {"url": f"/api/v1/jobs/{job_id}/files/{k}", "size": (d / rel).stat().st_size}
                 for k, rel in FILES.items() if (d / rel).exists()}
        out["result"] = {
            "files": files,
            # size of the exported model in centimetres (calibrated or estimated, see "scale")
            "dimensions_cm": {k: round(raw[k] * (scale[i] if isinstance(scale, list) else scale) * 100, 1)
                              for i, k in enumerate(("width", "height", "depth")) if k in raw},
            "scale": data.get("export_scale_kind"),          # "calibrated" | "estimated"
            "category": p.get("category"),
            "views_used": sorted((gen.get("views_used") or {}).keys()),
            "views_ai_estimated": gen.get("views_estimated", []),
            "polygons_full": gen.get("low_faces"),
            "video": next(iter((data.get("videos") or {}).values()), None),
            "warnings": _warnings(gen),
        }
    return out


# ------------------------------------------------------------------ endpoints
@router.post("/jobs", status_code=202, dependencies=[Depends(require_key)])
def create_job(
    name: str = Form(..., description="product name"),
    external_id: str | None = Form(None, description="your product / request id, echoed back"),
    video: UploadFile | None = File(None, description="one walk-around / turntable video"),
    photos: list[UploadFile] | None = File(None, description="4-20 photos of the same item"),
    views: str | None = Form(None, description='JSON list, one per photo: ["front","left","back","right",...]'),
    angles: str | None = Form(None, description="JSON list, one per photo: gyroscope azimuth in degrees "
                                                "(0 front, 90 item's left, 180 back, 270 right)"),
    width: float | None = Form(None, description="real width of the item (required)"),
    height: float | None = Form(None, description="real height of the item (required)"),
    depth: float | None = Form(None, description="real depth of the item (required)"),
    dimension_unit: str = Form("cm", description="mm | cm | m"),
    category: str | None = Form(None),
    quality: str = Form("standard", description="draft | standard | high"),
    texture_size: int = Form(2048, description="1024 | 2048 | 4096"),
    callback_url: str | None = Form(None, description="POST the final job state here when done/failed"),
):
    from .jobs import worker
    photos = [f for f in (photos or []) if f and f.filename]
    if video is not None and not video.filename:
        video = None
    if not video and not photos:
        raise HTTPException(400, "send a video or photos")
    if len(photos) > 20:
        raise HTTPException(400, "at most 20 photos")
    if quality not in QUALITY_PRESETS:
        raise HTTPException(400, f"quality must be one of {list(QUALITY_PRESETS)}")
    if texture_size not in (1024, 2048, 4096):
        raise HTTPException(400, "texture_size must be 1024, 2048 or 4096")
    if None in (width, height, depth):
        raise HTTPException(400, "width, height and depth of the item are all required")
    if dimension_unit not in ("mm", "cm", "m"):
        raise HTTPException(400, "dimension_unit must be mm, cm or m")
    limit = {"mm": 10000.0, "cm": 1000.0, "m": 10.0}[dimension_unit]
    if not all(0 < v <= limit for v in (width, height, depth)):   # also rejects nan / inf
        raise HTTPException(400, "width, height and depth must be positive and at most 10 m")
    known = {"size": {"width": width, "height": height, "depth": depth}, "unit": dimension_unit}
    view_list = None
    if views:
        try:
            view_list = json.loads(views)
            assert isinstance(view_list, list) and len(view_list) == len(photos) and set(view_list) <= VIEWS
        except Exception:
            raise HTTPException(400, f"views must be a JSON list with one of {sorted(VIEWS)} per photo")

    angle_list = None
    if angles:
        try:
            angle_list = [float(a) % 360 for a in json.loads(angles)]
            assert len(angle_list) == len(photos)
        except Exception:
            raise HTTPException(400, "angles must be a JSON list of numbers (degrees), one per photo")
        auto = views_from_angles(angle_list)
        if "front" not in auto and not (view_list and "front" in view_list):
            raise HTTPException(400, "no photo within 25 degrees of the front (angle 0) - the front photo is required")
        view_list = view_list or auto

    proj = storage.create_project(name.strip()[:120] or "API item")
    pid = proj["id"]
    params = {"external_id": external_id, "quality": quality, "texture_size": texture_size,
              "known_dimension": known, "callback_url": callback_url, "formats": ["web_glb", "usdz"],
              "max_frames": 8,
              "paint_refs": "multi"}  # texture from all four sides, not the front only
    try:
        if video:
            ext = Path(video.filename).suffix.lower()
            if ext not in VIDEO_EXT:
                raise HTTPException(400, f"unsupported video type {ext}")
            vdir = storage.project_dir(pid) / "video"
            vdir.mkdir(exist_ok=True)
            vname = f"{storage.new_id()}{ext}"
            with (vdir / vname).open("wb") as out:
                shutil.copyfileobj(video.file, out)
            from .pipeline.video import probe
            info = probe(vdir / vname)
            if info["duration"] > 600:
                raise HTTPException(400, "video longer than 10 minutes")
            storage.update_project(pid, data={"video_files": {vname: {"original_name": video.filename,
                                                                      "duration": round(info["duration"], 2)}}})
            params.update(video=vname, original_name=video.filename)
        for k, f in enumerate(photos):
            ext = Path(f.filename).suffix.lower()
            if ext not in PHOTO_EXT:
                raise HTTPException(400, f"{f.filename}: unsupported photo type")
            img = storage.add_image(pid, f.filename, ext)
            with storage.original_path(img).open("wb") as out:
                shutil.copyfileobj(f.file, out)
            fields = {}
            if view_list:
                fields.update(view=view_list[k], view_source="manual")
            if angle_list:
                fields["analysis"] = {"capture": {"azimuth": round(angle_list[k], 1)}}
            if fields:
                storage.update_image(img["id"], **fields)
        if category:
            storage.update_project(pid, category=category, data={"category_manual": category})
    except HTTPException:
        storage.delete_project(pid)
        raise
    except ValueError as e:
        storage.delete_project(pid)
        raise HTTPException(400, str(e))
    job = worker.submit(pid, "api", params)
    return job_state(job["id"])


@router.post("/photo-check", dependencies=[Depends(require_key)])
def photo_check(photo: UploadFile = File(..., description="one photo, checked right after it is taken")):
    """Fast (~0.3-1 s) check so the capture app can ask for a retake on the spot. Nothing is stored."""
    import io
    import numpy as np
    from PIL import Image, ImageOps
    from .pipeline import images as I
    try:
        src = ImageOps.exif_transpose(Image.open(io.BytesIO(photo.file.read()))).convert("RGB")
    except Exception:
        raise HTTPException(400, "not an image")
    src.thumbnail((1024, 1024))
    rgba = I.remove_background(src, I.background_type(src), "always")
    mask = np.asarray(rgba)[:, :, 3] > 127
    q, obj = I.quality_metrics(src, mask), I.object_stats(rgba)
    issues = []   # codes the app can translate; "message" is English for logs
    if obj["coverage"] < 0.03:
        issues.append({"code": "no_object", "message": "no furniture found in the photo"})
    elif obj["edge_fraction"] > I.CUT_OFF:
        issues.append({"code": "cut_off", "message": "the item runs off the photo edge - step back"})
    elif obj["coverage"] < 0.08:
        issues.append({"code": "too_far", "message": "the item is very small - come closer"})
    for text, code in (("blurry", "blurry"), ("too dark", "too_dark"), ("overexposed", "overexposed")):
        if any(text in i for i in q["issues"]):
            issues.append({"code": code, "message": text})
    return {"ok": not issues, "issues": issues, "quality_score": q["score"],
            "coverage": obj["coverage"], "edge_fraction": obj["edge_fraction"]}


@router.get("/jobs/{job_id}", dependencies=[Depends(require_key)])
def get_job(job_id: str):
    return job_state(job_id)


@router.get("/jobs", dependencies=[Depends(require_key)])
def list_jobs(external_id: str | None = None, limit: int = 50):
    jobs = [j for j in storage.list_jobs(limit=500) if j["kind"] == "api"]
    if external_id:
        jobs = [j for j in jobs if j["params"].get("external_id") == external_id]
    return [job_state(j["id"]) for j in jobs[:max(1, min(limit, 200))]]


@router.post("/jobs/{job_id}/retry", status_code=202, dependencies=[Depends(require_key)])
def retry_job(job_id: str, quality: str | None = Form(None), texture_size: int | None = Form(None)):
    """Run a failed / cancelled / finished job again. Failed jobs resume at the stage that failed;
    `quality` / `texture_size` may be changed (e.g. retry a failed `high` job as `standard`)."""
    from .jobs import worker
    job = storage.get_job(job_id)
    if not job or job["kind"] != "api":
        raise HTTPException(404, "job not found")
    if job["status"] in ("queued", "running"):
        raise HTTPException(409, "job is still queued or running")
    params = dict(job["params"])
    failed = params.pop("failed_stage", None)
    if quality:
        if quality not in QUALITY_PRESETS:
            raise HTTPException(400, f"quality must be one of {list(QUALITY_PRESETS)}")
        params["quality"] = quality
        failed = None if failed in (None, "video", "analyze", "shape") else "shape"  # new quality -> new shape
    if texture_size:
        if texture_size not in (1024, 2048, 4096):
            raise HTTPException(400, "texture_size must be 1024, 2048 or 4096")
        params["texture_size"] = texture_size
    if job["status"] == "failed" and failed:
        params["resume_from"] = failed
    else:
        params.pop("resume_from", None)
    params["retry_of"] = job_id
    new = worker.submit(job["project_id"], "api", params)
    return job_state(new["id"])


@router.post("/jobs/{job_id}/cancel", dependencies=[Depends(require_key)])
def cancel_job(job_id: str):
    """Cancel a queued job, or stop a running one at the next progress step."""
    from .jobs import worker
    job = storage.get_job(job_id)
    if not job or job["kind"] != "api":
        raise HTTPException(404, "job not found")
    if job["status"] not in ("queued", "running"):
        raise HTTPException(409, f"job is already {STATUS_MAP.get(job['status'], job['status'])}")
    worker.cancel(job_id)
    return job_state(job_id)


@router.delete("/jobs/{job_id}", dependencies=[Depends(require_key)])
def delete_job(job_id: str):
    """Delete the job together with its uploaded media and generated files."""
    job = storage.get_job(job_id)
    if not job or job["kind"] != "api":
        raise HTTPException(404, "job not found")
    for j in storage.list_jobs(job["project_id"]):
        if j["status"] in ("queued", "running"):
            raise HTTPException(409, "a job for this item is still queued or running - cancel it first")
    storage.delete_project(job["project_id"])
    return {"deleted": job_id}


@router.get("/jobs/{job_id}/files/{kind}", dependencies=[Depends(require_key)])
def get_file(job_id: str, kind: str):
    job = storage.get_job(job_id)
    if not job or kind not in FILES:
        raise HTTPException(404)
    f = storage.project_dir(job["project_id"]) / FILES[kind]
    if not f.exists():
        raise HTTPException(404, f"{kind} not available (job status: {job['status']})")
    name = (job["params"].get("external_id") or job_id) + {"glb": ".glb", "usdz": ".usdz", "glb_full": "_full.glb",
                                                           "thumbnail": ".png"}[kind]
    media = {"usdz": "model/vnd.usdz+zip", "glb": "model/gltf-binary", "glb_full": "model/gltf-binary"}.get(kind)
    return FileResponse(f, filename=name, media_type=media)
