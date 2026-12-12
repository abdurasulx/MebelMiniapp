# FURNITURE AI 3D STUDIO

Local, offline application that turns **4–20 photos of one furniture item** into a
**textured, measured, web-optimised 3D model** (GLB / glTF / OBJ / FBX / STL) for
online furniture stores with 360° product viewing.

* 3D engine: **Tencent Hunyuan3D-2mv** (multi-view geometry) + **Hunyuan3D-Paint v2.0** (texture)
* Runs entirely on your PC (tested: RTX 4070 Ti 12 GB, 32 GB RAM, Ubuntu 24.04)
* No cloud, no API keys, no paid services. Internet is needed only once, for installation.

---

## 1. Quick start

```bash
./install.sh            # software + ~14 GB of AI models (one time, needs internet)
./start.sh              # opens http://127.0.0.1:8000
./start.sh --lan        # also reachable from phones/tablets on your Wi-Fi
```

Then: **Dashboard → Load example: oak nightstand → Analyse → AI Generation → Generate 3D model**.

Useful commands

| Command | What it does |
|---|---|
| `./install.sh --skip-models` | install software only |
| `./scripts/download_models.sh` | (re)download checkpoints; `--turbo` adds the fast shape model (+5 GB); `--check` only verifies |
| `.venv/bin/python scripts/verify_gpu.py` | GPU / CUDA / extensions / models / Blender check |
| `blender -b --python scripts/make_example.py -- examples/my_example` | re-render the procedural example photos |

## 2. Requirements

| | Minimum | Tested |
|---|---|---|
| GPU | NVIDIA, 12 GB VRAM, CUDA driver ≥ 12.4 | RTX 4070 Ti 12 GB (driver 595, CUDA 13.2) |
| RAM | 24 GB | 32 GB |
| Disk | 25 GB free | |
| OS | Ubuntu 22.04 / 24.04 | Ubuntu 24.04.5 |
| Python | 3.10 – 3.12 | 3.12.3 |
| CUDA toolkit (nvcc) | 12.x (to compile the rasteriser) | 12.0 + gcc-12 |
| Blender | 4.2+ (optional but recommended) | 5.3 (snap) |

The installer downloads a private Node.js 22 into `.tools/` if the system Node is older than 18.

## 3. Workflow

1. **New 3D project** – name + optional category.
2. **Upload furniture images** – drag & drop JPG/PNG/WEBP (max 20). Every photo is analysed automatically:
   background removal (u2net), sharpness / exposure / resolution score, background type
   (white studio / plain / busy), duplicate detection (perceptual hash + CLIP), "different object?"
   check, furniture **category** and likely **materials** (CLIP), and **view** (front/left/back/right/top/bottom/detail).
   You can change any view, exclude, replace or delete photos.
   **Or import a video** (MP4/MOV/WEBM, ≤ 10 min): ~4 frames per second are scanned, frames where a
   person sits on/stands in front of the item are rejected (torchvision Mask R-CNN, offline), hands or arms
   touching the item are cut out of the frame, blurry and near-duplicate frames are skipped, and up to N
   frames from distinct angles are added as photos. If the video never shows the item straight from the
   front/side/back, only the best front is labelled and the UI asks you to check the views.
3. **AI generation** – choose quality (draft / standard / high), texture size (1K / 2K / 4K) and press *Generate*.
   Progress of every stage streams live over WebSocket.
4. **Texture studio** – inspect all PBR maps, change the material of each colour zone
   (wood, MDF, laminate, metal, glass, leather, fabric, plastic) and rebuild maps in seconds,
   or regenerate the texture.
5. **3D viewer** – 360° orbit, touch, zoom, pan, auto-rotate, front/side/back/top views,
   wireframe, base-colour / clay / normals preview, exposure, fullscreen, PNG snapshot.
   White studio background, soft contact shadows, procedural studio reflections (no HDR download).
6. **Dimensions** – width / height / depth, bounding box, surface area, enclosed volume,
   watertightness. Enter **one real measurement** (e.g. width = 120 cm) to calibrate everything.
7. **Export** – master GLB, web-optimised GLB (Draco + JPEG + reduced polygons), glTF, OBJ, FBX, STL (mm),
   texture pack, whole project zip. Preview before download.

### How to photograph

* Front, left, back, right at about mid-height of the item, camera level, whole object in frame.
* **Left = taken from the furniture's own left side – the front appears on the left of the picture.**
* 2–4 m distance, ≈50 mm-equivalent lens (less perspective distortion), even diffuse light.
* Extra close-ups (handles, seams, fabric) are stored as detail references.

### Integration API (for an external platform)

`/api/v1` lets another backend create jobs from a video or photos, poll the state or receive a webhook,
and download the web GLB and the **USDZ for iPhone AR Quick Look**. Full description (in Uzbek):
[docs/API_v1.md](docs/API_v1.md). API key: `data/api_key.txt` (or `FAS_API_KEY`).

## 4. Pipeline and what is real vs. estimated

```
photos ─► analyse (rembg, OpenCV, CLIP) ─► Hunyuan3D-2mv (front/left/back/right → SDF → mesh, FlashVDM decoder)
       ─► floater removal + quadric decimation (pymeshlab)          high-res mesh kept for baking
       ─► Hunyuan3D delight (remove photo lighting) ─► xatlas UV unwrap
       ─► Hunyuan3D-Paint: 6 consistent views conditioned on photo + normal/position maps ─► UV bake + inpaint
       ─► Blender Cycles (GPU/OptiX): bake high→low normal map + ambient occlusion
       ─► material zones → roughness / metallic / ORM pack ─► master GLB (PBR, embedded textures)
       ─► Blender: web GLB (Draco, JPEG), glTF, OBJ, FBX; trimesh: STL ─► measurements, thumbnail
```

| Output | Source | Status |
|---|---|---|
| Geometry | Hunyuan3D-2mv from up to 4 orthogonal photos | AI reconstruction; views you did not supply (and always top/bottom) are **AI-estimated** and listed in the file metadata (`asset.extras.ai_estimated_regions`) |
| Base colour | Hunyuan3D-Paint, de-lit | AI-generated from the photos |
| Normal | Baked from the high-res AI geometry + weak albedo micro-relief | geometry part is real, relief is estimated |
| AO | Ray-traced from geometry in Blender | computed |
| Roughness / metallic | Material-zone presets modulated by albedo | **estimated**, user-editable |
| Dimensions | Mesh bounding box | **relative until calibrated** with one real measurement |
| Volume | `trimesh` on a watertight mesh; after auto hole-closing; else voxel fill | method is reported; voxel result is flagged *approximate* |

Uncalibrated exports are scaled to a typical height for the category so AR viewers show a
plausible size, and the file says `"scale": "estimated"` – never treat those numbers as measured.

## 5. 12 GB VRAM strategy

* Exactly **one large model on the GPU at a time**: shape DiT → (freed) → delight → (freed) → paint → (freed) → Blender.
  The official `Hunyuan3DPaintPipeline` keeps delight + paint together; this app drives the same
  Tencent classes stage by stage (`backend/app/pipeline/texture.py`).
* FP16 weights for every diffusion model; FlashVDM hierarchical decoder for mesh extraction.
* The paint model's CLIP text encoder is never called (the UNet uses learned prompt embeddings),
  so it is dropped instead of occupying ~0.7 GB of VRAM.
* **Automatic model CPU offload** (`Settings → Model CPU offload`): before each stage the free VRAM
  (other apps included) is checked; if it is too low the weights stay in system RAM and are streamed
  to the GPU module by module. Forced offload peaks: shape 3.0 GB, delight 2.0 GB, paint 4.8 GB.
* `expandable_segments` CUDA allocator, `gc` + `empty_cache` + `ipc_collect` between stages
  (< 10 MB left allocated after a stage).
* **Automatic recovery**: CUDA out-of-memory in the shape stage retries at lower octree resolution / chunk size,
  then with CPU offload. Any failed job can be **retried from the stage that failed** – earlier results are kept on disk.
* A single GPU worker thread processes the job queue; jobs left running by a crash are marked
  "interrupted" on restart and can be retried.

Measured on the RTX 4070 Ti (full numbers in [docs/BENCHMARK.md](docs/BENCHMARK.md)):

| Preset (2K texture) | Total time | Peak VRAM |
|---|---|---|
| draft | ≈ 1 min 45 s | 7.1 GB |
| standard | ≈ 2 min 25 s | 7.1 GB |
| high | ≈ 2 min 50 s | 7.1 GB |

## 6. Offline operation

All checkpoints live in `./models` (`HY3DGEN_MODELS`, `U2NET_HOME`). `start.sh` sets
`HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1`; the backend sets them again on import.
The web UI uses no CDN (fonts, Draco decoder and environment lighting are local).
Projects are stored in `./data/projects/<id>/` with an SQLite index `./data/studio.sqlite3`.

```
data/projects/<id>/
  images/original/      uploaded photos           images/processed/   cut-outs + thumbnails
  geometry/high.glb     raw AI mesh               geometry/low.glb    decimated   low_uv.glb  with UVs
  texture/              albedo, normal, roughness, metallic, ao, orm, zones, generated views
  export/               model.glb, model_web.glb, gltf/, obj/, fbx/, model_mm.stl
  thumbnail.png         last_error.txt (if a job failed)
```

## 7. Project layout

```
backend/app/main.py            FastAPI: REST + WebSocket + serves the built UI
backend/app/jobs.py            GPU job queue, staged pipeline, checkpoints, recovery
backend/app/gpu.py             VRAM monitoring / release helpers
backend/app/storage.py         SQLite + project folders
backend/app/pipeline/images.py analysis, background removal, view/category recognition
backend/app/pipeline/shape.py  Hunyuan3D-2mv geometry
backend/app/pipeline/texture.py Hunyuan3D delight + Paint, staged for 12 GB
backend/app/pipeline/pbr.py    material zones and PBR maps
backend/app/pipeline/measure.py dimensions, volume, validation, calibration
backend/app/pipeline/export.py master GLB, format conversion, thumbnail
backend/app/blender_scripts/   headless Blender: bake_maps.py, convert_export.py
frontend/                      React + TypeScript + Tailwind + React Three Fiber
scripts/                       download_models, verify_gpu, make_example
third_party/Hunyuan3D-2        official Tencent code (cloned by install.sh)
```

## 8. Tests

| Test | Command | What it proves |
|---|---|---|
| Offline pipeline | `.venv/bin/python tests/offline_pipeline.py examples/oak_nightstand standard` | whole pipeline with every internet connection blocked (0 attempts) |
| Browser end-to-end | `.tools/pw/bin/python tests/e2e_ui.py` (studio running) | create → upload → analyse → generate → materials → calibrate → export → download through the real UI |
| UI smoke | `.tools/pw/bin/python tests/ui_smoke.py <project_id>` | every page renders on desktop + mobile without console errors |
| Video import (browser) | `.tools/pw/bin/python tests/e2e_video.py video.mp4 "name"` | video → frames → 3D through the UI |
| Video import (offline) | `.venv/bin/python tests/video_import.py video.mp4 8` | frame selection with network blocked |
| View recognition | `.venv/bin/python tests/test_view_assignment.py` | automatic front/left/back/right/top/detail labels without file-name hints |
| CPU offload | `.venv/bin/python tests/offload_test.py <project_id>` | forced offload peaks per stage |
| Visual QA | `blender -b --python tests/render_turntable.py -- model.glb out.png` | renders front/left/back/right/3-4 of any GLB |

Playwright is only needed for the browser tests: `python3 -m venv .tools/pw && .tools/pw/bin/pip install playwright==1.48.0 && .tools/pw/bin/playwright install chromium`.

## 9. Known limitations

* Hunyuan3D-2mv uses up to **four orthogonal views** (front/left/back/right). Extra photos (3/4 angles,
  close-ups, top) are analysed and stored, and top/bottom photos are labelled, but they do not change the geometry.
* Dimensions after calibration are typically within **5–10 %** on the other axes (see benchmark); perspective-heavy
  phone photos (wide lens, close distance) increase the error.
* Roughness/metallic are estimated from material zones, not measured. CLIP may confuse fabric/leather/plastic on
  smooth, evenly lit surfaces – check the zones in the Texture Studio.
* Texture regions not visible from the front reference are generated by the AI; use *All 4 views* references when
  the sides differ strongly from the front (lighting differences between photos may then show).
* Glass and very thin parts (glass shelves, wire frames) are reconstructed as solid surfaces.

## 10. Troubleshooting

* **"CUDA out of memory"** – close GPU-heavy apps (browsers with many tabs, games), choose *draft*, press *Retry*.
* **Rasteriser fails to compile** – install `nvidia-cuda-toolkit`; with CUDA < 12.4 also `gcc-12 g++-12`.
* **No normal/AO bake, no FBX** – install Blender: `sudo snap install blender --classic` (or set `FAS_BLENDER=/path/to/blender`).
* **Wrong view detected** – set it in the gallery; side photos are flagged when left/right is ambiguous.
* Logs: `data/logs/studio.log`; per-job log in the UI; traceback of the last failure in `data/projects/<id>/last_error.txt`.

## 11. Licences

* This application's own code: yours.
* **Hunyuan3D-2 weights and code: TENCENT HUNYUAN 3D 2.0 COMMUNITY LICENSE** – *not* licensed in the
  EU, UK and South Korea; services with > 1 M monthly active users need a separate licence from Tencent.
  Review `third_party/Hunyuan3D-2/LICENSE` before commercial use.
* CLIP (MIT), u2net/rembg (MIT/Apache-2.0), three.js (MIT), Blender (GPL, used as an external tool).
