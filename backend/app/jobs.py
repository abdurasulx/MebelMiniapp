"""Background job queue: one GPU worker thread, staged pipeline with checkpoints.

Pipeline stages (each writes its result to the project folder, so a failed or
interrupted job can be retried from the stage that failed):

    analyze  -> background removal, quality, duplicates, view + category recognition
    shape    -> Hunyuan3D-2mv geometry, floater removal, decimation
    texture  -> delight + Hunyuan3D-Paint multi-view texture, UV bake
    bake     -> Blender: high->low normal map + ray-traced AO
    pbr      -> material zones, roughness / metallic, ORM packing
    export   -> master GLB (PBR, embedded textures), web GLB, thumbnail, measurements
"""
from __future__ import annotations

import asyncio
import json
import math
import logging
import queue
import threading
import time
import traceback
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image

from . import gpu, storage
from .config import QUALITY_PRESETS, load_settings, turbo_available

log = logging.getLogger("studio.jobs")

STAGES = ["analyze", "shape", "texture", "bake", "pbr", "export"]
ALL_STAGES = ["video"] + STAGES
STAGE_WEIGHT = {"video": 0.9, "analyze": 0.08, "shape": 0.32, "texture": 0.35, "bake": 0.1, "pbr": 0.05, "export": 0.1}


class Cancelled(Exception):
    pass


# ------------------------------------------------------------------ event bus (thread -> websockets)
class EventBus:
    def __init__(self):
        self.loop: asyncio.AbstractEventLoop | None = None
        self.subscribers: set[asyncio.Queue] = set()

    def bind(self, loop):
        self.loop = loop

    def subscribe(self) -> asyncio.Queue:
        q = asyncio.Queue(maxsize=500)
        self.subscribers.add(q)
        return q

    def unsubscribe(self, q):
        self.subscribers.discard(q)

    def publish(self, event: dict):
        if not self.loop:
            return
        def _put():
            for q in list(self.subscribers):
                try:
                    q.put_nowait(event)
                except asyncio.QueueFull:
                    pass
        self.loop.call_soon_threadsafe(_put)


bus = EventBus()


# ------------------------------------------------------------------ worker
class Worker:
    def __init__(self):
        self.q: queue.Queue[str] = queue.Queue()
        self.current: str | None = None
        self.cancel_flags: set[str] = set()
        self.thread = threading.Thread(target=self._run, daemon=True, name="gpu-worker")

    def start(self):
        storage.mark_interrupted_jobs()
        self.thread.start()

    def submit(self, project_id: str, kind: str, params: dict) -> dict:
        job = storage.create_job(project_id, kind, params)
        self.q.put(job["id"])
        bus.publish({"type": "job", "job": job})
        return job

    def cancel(self, job_id: str):
        self.cancel_flags.add(job_id)
        j = storage.get_job(job_id)
        if j and j["status"] == "queued":
            storage.update_job(job_id, status="cancelled", finished=time.time())
            bus.publish({"type": "job", "job": storage.get_job(job_id)})

    def _run(self):
        while True:
            jid = self.q.get()
            job = storage.get_job(jid)
            if not job or job["status"] == "cancelled":
                continue
            self.current = jid
            try:
                with gpu.GPU_LOCK:
                    run_job(job, self)
            except Exception:  # never let the worker die
                log.exception("worker crashed on %s", jid)
            finally:
                self.current = None
                self.cancel_flags.discard(jid)
                gpu.free_memory()


worker = Worker()


# ------------------------------------------------------------------ job execution
class JobContext:
    def __init__(self, job: dict, w: Worker, stages: list[str]):
        self.job = job
        self.id = job["id"]
        self.pid = job["project_id"]
        self.w = w
        self.stages = stages
        self.total_w = sum(STAGE_WEIGHT[s] for s in stages)
        self.done_w = 0.0
        self.stage = None
        self.log_lines: list[dict] = []
        self._last_pub = 0.0

    @property
    def dir(self) -> Path:
        return storage.project_dir(self.pid)

    def begin(self, stage: str):
        self.stage = stage
        self.progress(0.0, f"Starting {stage}")

    def end(self):
        self.done_w += STAGE_WEIGHT[self.stage]

    def progress(self, frac: float, msg: str):
        if self.id in self.w.cancel_flags:
            raise Cancelled()
        total = (self.done_w + STAGE_WEIGHT[self.stage] * max(0.0, min(1.0, frac))) / self.total_w
        now = time.time()
        entry = {"t": now, "stage": self.stage, "msg": msg}
        if not self.log_lines or self.log_lines[-1]["msg"] != msg:
            self.log_lines.append(entry)
            log.info("[%s/%s] %s", self.pid, self.stage, msg)
        if now - self._last_pub > 0.25 or frac in (0.0, 1.0):
            self._last_pub = now
            job = storage.update_job(self.id, progress=round(total, 4), stage=self.stage, message=msg,
                                     log=self.log_lines[-200:])
            bus.publish({"type": "job", "job": job, "vram": gpu.vram_info()})


def stages_for(kind: str, params: dict) -> list[str]:
    if kind == "analyze":
        return ["analyze"]
    if kind == "video":
        return ["video", "analyze"]
    if kind == "export":
        return ["export"]
    if kind == "materials":
        return ["pbr", "export"]
    if kind == "api":   # external integration (API v1): optional video -> full pipeline
        stages = (["video"] if params.get("video") else []) + STAGES
        resume = params.get("resume_from")
        return stages[stages.index(resume):] if resume in stages else stages
    start = params.get("from_stage") or {"generate": "analyze", "geometry": "shape", "texture": "texture"}.get(kind, "analyze")
    return STAGES[STAGES.index(start):]


def run_job(job: dict, w: Worker):
    params = job["params"]
    stages = stages_for(job["kind"], params)
    ctx = JobContext(job, w, stages)
    storage.update_job(job["id"], status="running", started=time.time(), error=None)
    storage.update_project(job["project_id"], status="processing")
    bus.publish({"type": "job", "job": storage.get_job(job["id"])})
    try:
        for s in stages:
            ctx.begin(s)
            with gpu.stage(s):
                STAGE_FUNCS[s](ctx, params)
            ctx.end()
            storage.update_project(ctx.pid, data={"stages_done": {s: time.time()}})
        storage.update_job(job["id"], status="done", progress=1.0, finished=time.time(), message="Completed",
                           log=ctx.log_lines[-200:])
        storage.update_project(job["project_id"], status=_project_status(ctx.pid))
    except Cancelled:
        storage.update_job(job["id"], status="cancelled", finished=time.time(), message="Cancelled by user")
        storage.update_project(job["project_id"], status=_project_status(ctx.pid))
    except Exception as e:
        tb = traceback.format_exc()
        log.error("job %s failed in %s: %s\n%s", job["id"], ctx.stage, e, tb)
        hint = ""
        if gpu.is_oom(e):
            hint = " (GPU out of memory - close other GPU apps or choose a lower quality preset, then Retry)"
        storage.update_job(job["id"], status="failed", finished=time.time(), error=f"{ctx.stage}: {e}{hint}",
                           params={**params, "failed_stage": ctx.stage}, log=ctx.log_lines[-200:] + [
                               {"t": time.time(), "stage": ctx.stage, "msg": "ERROR: " + str(e)}])
        storage.update_project(job["project_id"], status="failed")
        (storage.project_dir(job["project_id"]) / "last_error.txt").write_text(tb)
    finally:
        gpu.free_memory()
        bus.publish({"type": "job", "job": storage.get_job(job["id"])})
        if params.get("callback_url"):
            _send_webhook(params["callback_url"], job["id"])
        bus.publish({"type": "project", "project": storage.get_project(job["project_id"])})


def _send_webhook(url: str, job_id: str):
    """POST the final job state to the integrator (best effort, 3 tries, in the background)."""
    def run():
        import urllib.request
        from .api_v1 import job_state
        body = json.dumps(job_state(job_id)).encode()
        for attempt in range(3):
            try:
                req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
                urllib.request.urlopen(req, timeout=15)
                return
            except Exception as e:
                log.warning("webhook %s attempt %d failed: %s", url, attempt + 1, e)
                time.sleep(5 * (attempt + 1))
    threading.Thread(target=run, daemon=True).start()


def _project_status(pid: str) -> str:
    d = storage.project_dir(pid)
    if (d / "export" / "model.glb").exists():
        return "ready"
    if (d / "geometry" / "low.glb").exists():
        return "geometry"
    if storage.list_images(pid):
        return "images"
    return "new"


def effective_params(params: dict) -> dict:
    s = load_settings()
    q = params.get("quality") or s["quality"]
    p = dict(QUALITY_PRESETS[q])
    p.update({"quality": q, "texture_size": s["texture_size"], "seed": s["seed"], "use_turbo": s["use_turbo"],
              "web_target_faces": s["web_target_faces"], "web_texture_size": s["web_texture_size"],
              "remove_background": s["remove_background"], "offload": s.get("offload", "auto")})
    p.update({k: v for k, v in params.items() if v is not None})
    if p.get("use_turbo") and not turbo_available():
        p["use_turbo"] = False
    return p


# ================================================================== stages
def stage_analyze(ctx: JobContext, params: dict):
    from .pipeline import images as I
    p = effective_params(params)
    imgs = storage.list_images(ctx.pid)
    if not imgs:
        raise ValueError("No photos uploaded")
    n = len(imgs)
    full, rgba_list, feats = [], [], []
    for k, img in enumerate(imgs):
        ctx.progress(0.05 + 0.6 * k / n, f"Analysing photo {k + 1}/{n}: background, quality")
        src = I.load_rgb(storage.original_path(img), max_side=2048)
        bg = I.background_type(src)
        rgba = I.remove_background(src, bg, p["remove_background"])
        pmask_path = storage.processed_path(img).with_name(f"{img['id']}_person.png")
        if pmask_path.exists():  # video frame: cut away hands/arms detected in the frame
            pm = np.asarray(Image.open(pmask_path).convert("L").resize(rgba.size)) > 127
            arr = np.asarray(rgba).copy()
            arr[pm, 3] = 0
            rgba = Image.fromarray(arr, "RGBA")
        rgba.thumbnail((1536, 1536), Image.LANCZOS)
        rgba.save(storage.processed_path(img))
        th = src.convert("RGB")
        th.thumbnail((384, 384))
        th.save(storage.thumb_path(img), quality=85)
        mask = np.asarray(rgba.resize(src.size))[:, :, 3] > 127
        an = {"quality": I.quality_metrics(src, mask), "background": bg, "object": I.object_stats(rgba),
              "hash": I.dhash(rgba)}
        feats.append(I.silhouette_features(rgba))
        an["silhouette"] = {k: round(v, 4) for k, v in feats[-1].items() if k != "sil"}
        for keep in ("video", "capture"):
            if img["analysis"].get(keep):
                an[keep] = img["analysis"][keep]
        if an["object"].get("edge_fraction", 0) > I.CUT_OFF:
            an["quality"]["issues"].append("item is cut off at the photo edge - step back so it fits whole")
        if an["object"]["coverage"] < 0.05:
            an["quality"]["issues"].append("whole object not isolated - treated as a close-up/detail reference")
        img["analysis"] = an
        full.append(src.convert("RGB"))
        small = rgba.copy()
        small.thumbnail((512, 512))
        rgba_list.append(small)

    ctx.progress(0.7, "Recognising furniture category, views and materials (CLIP)")
    res = I.classify_set(full, rgba_list)

    # duplicates: near-identical hash AND near-identical CLIP embedding
    for a in range(n):
        imgs[a]["analysis"].pop("duplicate_of", None)
    for a in range(n):
        for b in range(a + 1, n):
            if I.hamming(imgs[a]["analysis"]["hash"], imgs[b]["analysis"]["hash"]) <= 20 and res["pairwise"][a][b] > 0.95:
                worse = b if imgs[b]["analysis"]["quality"]["score"] <= imgs[a]["analysis"]["quality"]["score"] else a
                other = a if worse == b else b
                if not imgs[other]["analysis"].get("duplicate_of"):
                    imgs[worse]["analysis"]["duplicate_of"] = imgs[other]["id"]

    sims = res["same_object_similarity"]
    med = float(np.median(sims))
    entries = []
    for k, img in enumerate(imgs):
        an = img["analysis"]
        an["view_probs"] = res["view_probs"][k]
        an["same_object_similarity"] = sims[k]
        an["different_object_suspect"] = bool(sims[k] < min(0.8, med - 0.12))
        if an["different_object_suspect"]:
            an["quality"]["issues"].append("may show a different object than the other photos")
        entries.append({"id": img["id"], "filename": img["filename"], "view_probs": an["view_probs"],
                        "object": an["object"], "quality": an["quality"], "feat": feats[k],
                        "manual_view": (img["view"] if img["view_source"] in ("manual", "video") else
                                        # extra video frames: the 3D angle match already decided they are not a clean view
                                        "detail" if (img["analysis"].get("video") or {}).get("angles_ok") else None)})
    I.assign_views(entries)
    for img, e in zip(imgs, entries):
        an = img["analysis"]
        an["auto_view"] = e.get("auto_view") or e["manual_view"] or "detail"
        an["view_confidence"] = e.get("view_confidence")
        an["view_reason"] = e.get("view_reason")
        an["side_ambiguous"] = e.get("side_ambiguous", False)
        fields = {"analysis": an}
        if img["view_source"] not in ("manual", "video"):
            fields.update(view=an["auto_view"], view_source="auto")
        storage.update_image(img["id"], **fields)

    proj = storage.get_project(ctx.pid)
    cat = proj["data"].get("category_manual") or res["category"]
    fronts = [e for e in entries if (e.get("auto_view") or e["manual_view"]) == "front"]
    views_uncertain = bool(fronts and not fronts[0].get("manual_view") and (fronts[0].get("view_confidence") or 1) < 0.35)
    storage.update_project(ctx.pid, category=cat, data={
        "analysis": {"category_probs": res["category_probs"], "materials": res["materials"],
                     "auto_category": res["category"], "analyzed_at": time.time(),
                     "views_uncertain": views_uncertain}})
    ctx.progress(1.0, f"Detected: {cat}. Views assigned.")


def stage_video(ctx: JobContext, params: dict):
    """Extract labelled front/left/back/right frames (+ a few references) from a product video."""
    import cv2
    from .config import QUALITY_PRESETS
    from .pipeline import images as I
    from .pipeline import shape as S
    from .pipeline import video as V
    from .pipeline import video_views as VV
    vpath = ctx.dir / "video" / params["video"]
    info = V.probe(vpath)
    # re-running the same video (retry): replace the frames it produced before, keep the user's own picks
    for old in storage.list_images(ctx.pid):
        ov = old["analysis"].get("video") or {}
        if ov.get("source") == params["video"] and old["view_source"] != "manual" and not ov.get("picked"):
            storage.delete_image(old["id"])
    ctx.progress(0.01, f"Video {info['duration']:.0f}s, {info['width']}x{info['height']} @ {info['fps']:.0f} fps")
    scan_p = lambda f, m: ctx.progress(0.35 * f, m)
    recs = V.scan(vpath, scan_p)
    free_slots = 20 - len(storage.list_images(ctx.pid))
    k = max(0, min(int(params.get("max_frames", 8)), free_slots))
    if k == 0:
        raise ValueError("Project already has 20 photos - delete some before importing a video")
    rejected = sum(r["person_area"] > V.PERSON_REJECT for r in recs)
    med = float(np.median([r["sharpness"] for r in recs]))
    pool = [r for r in recs if r["person_area"] <= V.PERSON_REJECT and r["sharpness"] >= 0.45 * med]
    if not pool:
        raise ValueError(f"No usable frame: a person is visible in {rejected}/{len(recs)} sampled frames. "
                         "Film the furniture alone for a few seconds from each side.")
    if len(pool) > 70:
        pool = [pool[int(i)] for i in np.linspace(0, len(pool) - 1, 70)]

    # ---- cut-outs of the candidate frames
    rg = []
    for n, r in enumerate(pool):
        if n % 10 == 0:
            ctx.progress(0.36 + 0.14 * n / len(pool), f"Cutting out the furniture in candidate frames {n}/{len(pool)}")
        im = Image.fromarray(r["small"])
        arr = np.asarray(I.remove_background(im, I.background_type(im), "always")).copy()
        if r["person_area"] > 0:
            arr[cv2.dilate(r["person_mask"].astype(np.uint8), np.ones((9, 9), np.uint8)) > 0, 3] = 0
        rg.append(Image.fromarray(arr, "RGBA"))

    views: dict[str, tuple[int, float]] = {}
    rel = None
    try:
        # ---- most front-like frame -> quick draft 3D shape -> angle of every frame
        ctx.progress(0.5, "Finding the most frontal frame")
        rec = I.ClipRecognizer()
        try:
            emb = rec.embed(rg)
            keys, pr = rec.zero_shot(emb, {"front": "a front view photo of a piece of furniture",
                                           "back": "a rear view photo of a piece of furniture, showing its back"}, "{}")
        finally:
            rec.close()
        feats = [I.silhouette_features(x) for x in rg]
        q = np.array([r["sharpness"] for r in pool]); q = np.clip(q / max(1.0, np.percentile(q, 90)), 0, 1)
        fq = [VV.frame_quality(x) for x in rg]
        usable = VV.usable_frames(fq)
        seed = int(np.argmax([pr[i][0] - pr[i][1] + 1.5 * feats[i]["sym"] + 0.2 * q[i] - 5 * (not usable[i])
                              for i in range(len(pool))]))
        sp = lambda f, m: ctx.progress(0.52 + 0.3 * f, "Draft 3D shape for angle estimation: " + m)
        draft = dict(QUALITY_PRESETS["draft"], seed=1, steps=25, octree_resolution=196, offload=params.get("offload", "auto"))
        mesh = S.generate_shape({"front": rg[seed]}, draft, sp)
        _, low = S.clean_and_reduce(mesh, 20000, lambda f, m: None)
        ctx.progress(0.84, "Matching every frame to the 3D silhouette (angle per frame)")
        faz, sym_err = VV.front_azimuth(low)
        renders = VV.render_silhouettes(low)
        sils = [VV.frame_silhouette(x) for x in rg]
        valid = [i for i, s_ in enumerate(sils) if s_ is not None and usable[i]]
        log.info("video: %d/%d candidate frames whole and in frame", len(valid), len(pool))
        E = emb.cpu().numpy() if hasattr(emb, "cpu") else np.asarray(emb)
        seed_front = math.cos(math.radians(0 - faz)) > 0       # the seed was rendered at azimuth 0
        hemi = VV.hemisphere_hint(E, seed, seed_front, usable)
        az, match = VV.estimate_angles([sils[i] for i in valid], [pool[i]["t"] for i in valid], renders,
                                       hemi[valid], faz)
        rel = np.full(len(pool), np.nan); mt = np.zeros(len(pool))
        rel[valid] = (az - faz) % 360; mt[valid] = match
        hm = np.zeros(len(pool)); hm[valid] = hemi[valid]
        ch = VV.choose_views(np.nan_to_num(rel, nan=999), mt, q, np.array([f[0] for f in fq]))
        views = {v: (i, e) for v, (i, e) in ch.items()}
        log.info("video views: %s (front azimuth %.0f, symmetry error %.3f)", views, faz, sym_err)
        log.info("video angle trace: %s", " ".join(f"{pool[i]['t']:.1f}s:{rel[i]:.0f}/{mt[i]:.2f}/{hm[i]:+.1f}"
                                                     for i in range(len(pool)) if not np.isnan(rel[i])))
    except Exception as e:  # angle estimation is best-effort; fall back to diverse frames
        log.warning("video angle estimation failed: %s", e)

    # ---- save: labelled views first, then diverse references
    stem = Path(params.get("original_name") or params["video"]).stem
    saved_t = []

    def save(r, view, extra):
        frame = V.read_frame(vpath, r["index"])
        img = storage.add_image(ctx.pid, f"{stem}_{r['t']:05.1f}s{'_' + view if view else ''}.jpg", ".jpg")
        Image.fromarray(frame).save(storage.original_path(img), quality=95)
        if r["person_area"] > 0:
            m = cv2.dilate(r["person_mask"].astype(np.uint8) * 255, np.ones((9, 9), np.uint8))
            Image.fromarray(m).save(storage.processed_path(img).with_name(f"{img['id']}_person.png"))
        fields = {"analysis": {"video": {"t": round(r["t"], 2), "person_area": round(r["person_area"], 4),
                                         "source": params["video"], "angles_ok": bool(views), **extra}}}
        if view:
            fields.update(view=view, view_source="video")
        storage.update_image(img["id"], **fields)
        saved_t.append(r["t"])

    for view, (i, err) in sorted(views.items(), key=lambda x: VV.TARGETS[x[0]]):
        ctx.progress(0.9, f"Saving {view} frame ({pool[i]['t']:.1f}s, {err:.0f} deg off)")
        save(pool[i], view, {"azimuth": round(float(rel[i]), 1), "angle_error": round(err, 1)})
    extra_n = max(0, k - len(views))
    if extra_n:
        for r in V.select(recs, extra_n + len(views), lambda f, m: None):
            if extra_n and all(abs(r["t"] - t) > 1.0 for t in saved_t):
                save(r, None, {})
                extra_n -= 1
    missing = [v for v in VV.TARGETS if v not in views]
    storage.update_project(ctx.pid, data={"videos": {stem: {"sampled": len(recs), "with_people": rejected,
                                                             "frames_added": len(saved_t), "views_found": sorted(views),
                                                             "views_missing": missing}}})
    msg = f"Found {', '.join(views) or 'no clean'} view(s)"
    if missing:
        msg += f"; not in the video: {', '.join(missing)}"
    ctx.progress(1.0, msg + f" - {len(saved_t)} frames added, {rejected}/{len(recs)} frames had people")


def _load_mesh(path: Path) -> trimesh.Trimesh:
    m = trimesh.load(path, force="mesh", process=False)
    return m


def stage_shape(ctx: JobContext, params: dict):
    from .pipeline import images as I
    from .pipeline import shape as S
    p = effective_params(params)
    imgs = storage.list_images(ctx.pid)
    chosen = I.select_mv_inputs(imgs)
    if "front" not in chosen:
        raise ValueError("No photo is labelled 'front'. Set the view of your best front photo in the gallery.")
    views = {}
    for v, img in chosen.items():
        pth = storage.processed_path(img)
        if not pth.exists():
            raise ValueError("Photos have not been analysed yet - run analysis first.")
        views[v] = Image.open(pth).convert("RGBA")
    missing = [v for v in I.MV_VIEWS if v not in chosen]
    ctx.progress(0.01, f"Using views: {', '.join(chosen)}" + (f" (AI will estimate: {', '.join(missing)})" if missing else ""))
    raw = S.generate_shape(views, p, ctx.progress)
    high, low = S.clean_and_reduce(raw, p["target_faces"], ctx.progress)
    gdir = ctx.dir / "geometry"
    S.save_mesh(high, gdir / "high.glb")
    S.save_mesh(low, gdir / "low.glb")
    for f in ("low_uv.glb",):
        (gdir / f).unlink(missing_ok=True)
    storage.update_project(ctx.pid, data={
        "generation": {"shape": {k: p[k] for k in ("quality", "steps", "octree_resolution", "num_chunks", "guidance_scale",
                                                   "target_faces", "seed", "use_turbo")},
                       "views_used": {v: img["id"] for v, img in chosen.items()},
                       "views_estimated": missing + ["top", "bottom"],
                       "high_faces": int(len(high.faces)), "low_faces": int(len(low.faces)),
                       "shape_time": time.time()}})
    ctx.progress(1.0, f"Geometry ready: {len(low.faces):,} faces (from {len(high.faces):,})")


def stage_texture(ctx: JobContext, params: dict):
    from .pipeline import images as I
    from .pipeline import texture as T
    p = effective_params(params)
    gdir, tdir = ctx.dir / "geometry", ctx.dir / "texture"
    if not (gdir / "low.glb").exists():
        raise ValueError("No geometry yet - generate geometry first")
    imgs = storage.list_images(ctx.pid)
    chosen = I.select_mv_inputs(imgs)
    ref_mode = p.get("paint_refs", "front")
    order = ["front"] + (["left", "back", "right"] if ref_mode == "multi" else [])
    refs = [Image.open(storage.processed_path(chosen[v])).convert("RGBA") for v in order if v in chosen]
    delit = T.delight_images(refs, ctx.progress, 0.02, 0.2, p["offload"])
    (tdir / "views").mkdir(parents=True, exist_ok=True)
    for i, d in enumerate(delit):
        d.save(tdir / "views" / f"ref_delit_{i}.png")
    low = _load_mesh(gdir / "low.glb")
    uv_mesh, albedo, coverage, views = T.paint(low, delit, int(p["texture_size"]), int(p["paint_steps"]), ctx.progress,
                                               p["offload"])
    for i, v in enumerate(views):
        v.resize((512, 512)).save(tdir / "views" / f"gen_{i}.png")
    from .pipeline.pbr import save_map
    from .pipeline import reproject as R
    save_map(albedo, tdir / "albedo_paint.png")    # what the paint model drew
    albedo, photo_report = R.apply_to_project(ctx.pid, uv_mesh, albedo, coverage,
                                              lambda f, m: ctx.progress(0.92 + 0.07 * f, m))
    save_map(albedo, tdir / "albedo_raw.png")      # with the real photo pixels on top
    Image.fromarray((coverage * 255).astype(np.uint8)).save(tdir / "coverage.png")
    # UV-unwrapped low mesh (geometry + uv only)
    m = trimesh.Trimesh(uv_mesh.vertices, uv_mesh.faces, process=False,
                        visual=trimesh.visual.TextureVisuals(uv=uv_mesh.visual.uv))
    m.export(gdir / "low_uv.glb")
    # UV-island mask (texels covered by any triangle) - for seam dilation
    _uv_mask(m, albedo.shape[0]).save(tdir / "uv_mask.png")
    storage.update_project(ctx.pid, data={"generation": {"texture": {
        "texture_size": int(p["texture_size"]), "paint_steps": int(p["paint_steps"]), "refs": order[:len(refs)],
        "texture_time": time.time(), "photo_projection": photo_report}}})
    ctx.progress(1.0, "Texture generated")


def _uv_mask(mesh: trimesh.Trimesh, size: int) -> Image.Image:
    import cv2
    uv = mesh.visual.uv
    pts = np.stack([uv[:, 0] * size, (1 - uv[:, 1]) * size], -1)
    mask = np.zeros((size, size), np.uint8)
    tris = pts[mesh.faces].astype(np.int32)
    cv2.fillPoly(mask, list(tris), 255)
    return Image.fromarray(mask)


def stage_bake(ctx: JobContext, params: dict):
    from .pipeline.export import run_blender
    p = effective_params(params)
    gdir, tdir = ctx.dir / "geometry", ctx.dir / "texture"
    size = int(Image.open(tdir / "albedo_raw.png").size[0])
    low = _load_mesh(gdir / "low_uv.glb")
    ext = float(low.extents.max())
    ctx.progress(0.1, "Blender: baking high-poly normal map + ambient occlusion (Cycles GPU)")
    gpu.free_memory()
    try:
        run_blender("bake_maps.py", {"low": str(gdir / "low_uv.glb"), "high": str(gdir / "high.glb"),
                                      "out_dir": str(tdir), "size": size, "ao_samples": 64 if p["quality"] != "draft" else 24,
                                      "extrusion": ext * 0.006}, tdir / "bake_job.json", timeout=1800)
        ctx.progress(1.0, "Normal + AO baked")
    except Exception as e:
        log.warning("bake failed, continuing without baked maps: %s", e)
        for f in ("baked_normal.png", "baked_ao.png"):
            (tdir / f).unlink(missing_ok=True)
        ctx.progress(1.0, f"Blender bake unavailable ({e}); using flat normal / no AO")


def stage_pbr(ctx: JobContext, params: dict):
    from .pipeline import pbr as P
    tdir = ctx.dir / "texture"
    albedo = P.load_map(tdir / "albedo_raw.png")
    uv_mask = np.asarray(Image.open(tdir / "uv_mask.png")) > 0 if (tdir / "uv_mask.png").exists() else np.ones(albedo.shape[:2], bool)
    proj = storage.get_project(ctx.pid)
    ctx.progress(0.1, "Segmenting material zones")
    label_map, zones = P.material_zones(albedo, uv_mask, k=int(params.get("zones", 4)))
    saved = proj["data"].get("materials", {}).get("zones")
    if saved and len(saved) == len(zones) and not params.get("reset_zones"):
        by_id = {z["id"]: z for z in saved}
        for z in zones:
            if z["id"] in by_id:
                z["material"] = by_id[z["id"]]["material"]
                z["material_source"] = by_id[z["id"]].get("material_source", "auto")
    else:
        P.auto_assign_materials(zones, proj["data"].get("analysis", {}).get("materials", {"wood": 1}), proj["category"])
    Image.fromarray(label_map * (255 // max(1, len(zones) - 1))).save(tdir / "zones.png")
    np.save(tdir / "zones.npy", label_map)
    bn = P.load_map(tdir / "baked_normal.png") if (tdir / "baked_normal.png").exists() else None
    bao = P.load_map(tdir / "baked_ao.png", gray=True) if (tdir / "baked_ao.png").exists() else None
    if bn is not None and bn.shape[:2] != albedo.shape[:2]:
        bn = None
    ctx.progress(0.4, "Generating normal / roughness / metallic / AO maps")
    prov = P.build_pbr(tdir, albedo, uv_mask, zones, label_map, bn, bao)
    storage.update_project(ctx.pid, data={"materials": {"zones": zones, "provenance": prov}})
    ctx.progress(1.0, "PBR maps ready")


def stage_export(ctx: JobContext, params: dict):
    from .pipeline import export as E
    from .pipeline import measure as M
    p = effective_params(params)
    gdir, tdir, edir = ctx.dir / "geometry", ctx.dir / "texture", ctx.dir / "export"
    edir.mkdir(exist_ok=True)
    proj = storage.get_project(ctx.pid)
    low = _load_mesh(gdir / "low_uv.glb")
    cal = proj["data"].get("calibration")
    known = params.get("known_dimension")
    if known:   # API job: (re)calibrate from the real measurement - the geometry may have been regenerated
        high0 = _load_mesh(gdir / "high.glb")
        if "size" in known:   # all three sizes: fit every axis
            s_ = M.calibrate_box(high0, known["size"], known.get("unit", "cm"))
            cal = {"size": known["size"], "unit": known.get("unit", "cm"), "scale_m_per_unit": s_}
        else:                 # jobs created before all three sizes became required
            s_ = M.calibrate(high0, known["axis"], float(known["value"]), known.get("unit", "cm"))
            cal = {"axis": known["axis"], "value": float(known["value"]), "unit": known.get("unit", "cm"), "scale_m_per_unit": s_}
        storage.update_project(ctx.pid, data={"calibration": cal})
    if cal:
        scale, scale_kind = cal["scale_m_per_unit"], "calibrated"
    else:
        scale, scale_kind = M.estimated_scale(low, proj["category"]), "estimated"
    gen = proj["data"].get("generation", {})
    extras = {
        "name": proj["name"], "category": proj["category"], "units": "meters",
        "scale": scale_kind,
        "scale_note": ("Calibrated from a user-supplied measurement" if cal else
                       "NOT MEASURED - size estimated from typical furniture of this category; calibrate for real dimensions"),
        "ai_estimated_regions": gen.get("views_estimated", []),
        "note": "Geometry and texture are AI reconstructions from photos. Regions not visible in any photo are AI estimates.",
    }
    ctx.progress(0.1, "Writing master GLB (PBR, embedded textures)")
    master = E.build_master_glb(low, tdir, edir / "model.glb", scale, extras)
    formats = sorted(set(params.get("formats") or []) | {"web_glb"})  # web GLB is always kept fresh
    ctx.progress(0.3, f"Exporting: {', '.join(formats)}")
    res = E.export_formats(master, edir, formats, {"target_faces": p["web_target_faces"],
                                                   "texture_size": p["web_texture_size"], "draco": True}, extras)
    ctx.progress(0.75, "Measuring geometry (dimensions, area, volume, watertightness)")
    high = _load_mesh(gdir / "high.glb")
    meas = M.measure(high, cal["scale_m_per_unit"] if cal else None)
    meas["low_validation"] = M.validate(_load_mesh(gdir / "low.glb"))  # before UV seams split vertices
    ctx.progress(0.85, "Rendering thumbnail")
    try:
        E.render_thumbnail(Path(res.get("web_glb", master)), ctx.dir / "thumbnail.png")
    except Exception as e:
        log.warning("thumbnail failed: %s", e)
    def _size(path: Path, fmt: str) -> int:
        # folder formats (gltf / obj / fbx) are downloaded as a zip of the whole folder
        if fmt in ("gltf", "obj", "fbx"):
            return sum(f.stat().st_size for f in path.parent.iterdir() if f.is_file() and f.suffix != ".json")
        return path.stat().st_size
    files = {k: {"path": str(Path(v).relative_to(ctx.dir)), "size": _size(Path(v), k)} for k, v in res.items()}
    # master GLB was rebuilt -> any other format not regenerated now is stale; drop it from the list
    storage.update_project(ctx.pid, data={"exports": None})
    storage.update_project(ctx.pid, data={"exports": files, "measurements": meas, "export_scale": scale,
                                          "export_scale_kind": scale_kind})
    ctx.progress(1.0, "Export complete")


STAGE_FUNCS = {"video": stage_video, "analyze": stage_analyze, "shape": stage_shape, "texture": stage_texture, "bake": stage_bake,
               "pbr": stage_pbr, "export": stage_export}
