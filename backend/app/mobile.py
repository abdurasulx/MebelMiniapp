"""Phone capture page (/m): take the four photos with the camera, enter the size, watch the queue.

No API key: like the rest of the studio UI it must only be reachable over a private network
(127.0.0.1, SSH tunnel or Tailscale) - never publish this port to the internet.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse

from . import api_v1, storage

router = APIRouter(prefix="/m", tags=["phone"])
PAGE = Path(__file__).with_name("mobile.html")
VIEW = Path(__file__).with_name("view.html")
VIEWER_JS = Path(__file__).with_name("model-viewer.min.js")   # vendored <model-viewer>, works offline


@router.get("")
def page(request: Request):
    logging.getLogger("studio.phone").warning("phone page opened by: %s", request.headers.get("user-agent"))
    return FileResponse(PAGE, media_type="text/html", headers={"Cache-Control": "no-store"})


@router.get("/view/{job_id}")
def view(job_id: str):
    return FileResponse(VIEW, media_type="text/html", headers={"Cache-Control": "no-store"})


@router.get("/model-viewer.js")
def viewer_js():
    return FileResponse(VIEWER_JS, media_type="text/javascript")


def _state(job_id: str) -> dict:
    s = api_v1.job_state(job_id)
    for kind, f in ((s.get("result") or {}).get("files") or {}).items():
        f["url"] = f"/m/api/jobs/{job_id}/files/{kind}"
    return s


@router.get("/api/jobs/{job_id}")
def one(job_id: str):
    return _state(job_id)


@router.post("/api/jobs", status_code=202)
def create(
    name: str = Form(...),
    photos: list[UploadFile] = File(...),
    views: str = Form(...),
    width: float = Form(...),
    height: float = Form(...),
    depth: float = Form(...),
    quality: str = Form("standard"),
):
    try:
        labels = json.loads(views)
        assert "front" in labels
    except Exception:
        raise HTTPException(400, "Old tomon rasmi majburiy")
    return api_v1.create_job(
        name=name.strip() or "Mebel", external_id=None, video=None, photos=photos, views=views, angles=None,
        width=width, height=height, depth=depth, dimension_unit="cm", category=None, quality=quality,
        texture_size=2048, callback_url=None)


@router.get("/api/jobs")
def jobs(limit: int = 20):
    found = [j for j in storage.list_jobs(limit=500) if j["kind"] == "api"]
    found.sort(key=lambda j: j["created"], reverse=True)
    out = []
    for j in found[:max(1, min(limit, 50))]:
        out.append(_state(j["id"]))
    # everything the single GPU still has to do, studio jobs included
    busy = [j for j in storage.list_jobs(limit=500) if j["status"] in ("queued", "running")]
    return {"jobs": out, "running": sum(j["status"] == "running" for j in busy),
            "waiting": sum(j["status"] == "queued" for j in busy)}


@router.get("/ar/{job_id}.usdz")
def ar_file(job_id: str):
    """iPhone AR Quick Look is most reliable when the address itself ends in .usdz."""
    return files(job_id, "usdz")


@router.get("/api/jobs/{job_id}/files/{kind}")
def files(job_id: str, kind: str):
    f = api_v1.get_file(job_id, kind)
    del f.headers["content-disposition"]   # show in the page / Quick Look instead of saving a file
    return f
