# Benchmark – RTX 4070 Ti 12 GB, Ryzen/Intel desktop, 32 GB RAM, Ubuntu 24.04

Measured 2026-11-18 with `tests/offline_pipeline.py` (network blocked), PyTorch 2.5.1 + CUDA 12.4,
driver 595.99, Blender 5.3 (OptiX). "Peak" = PyTorch peak allocation of the stage; the
desktop/browser used another ~1 GB of VRAM during all runs.

## Full pipeline, 2K texture, front-only texture reference

| Stage | standard: time | standard: peak VRAM | high: time | high: peak VRAM |
|---|---|---|---|---|
| Photo analysis (rembg, CLIP, 5 photos) | 5 s | 0.33 GB | 6 s | 0.33 GB |
| Geometry – Hunyuan3D-2mv (50 steps) + cleanup/decimation | 79 s | 5.94 GB | 86 s | 6.09 GB |
| Texture – delight + Hunyuan3D-Paint (6 views) + UV bake | 35 s | 7.09 GB | 52 s | 7.09 GB |
| Blender normal + AO bake (separate process, OptiX) | 11 s | – | 12 s | – |
| PBR maps | 4 s | – | 4 s | – |
| Export (master GLB, web GLB, measure, thumbnail) | 10 s | – | 12 s | – |
| **Total** | **145 s** | **7.1 GB** | **172 s** | **7.1 GB** |

Draft (30 steps, octree 256): ≈ 105 s end to end through the UI.
High + 4K texture + 4 reference photos: 3 min 35 s, peak 7.8 GB (before the text-encoder optimisation).

## Forced CPU offload (`Settings → Model CPU offload → Always`)

| Stage | peak VRAM | time |
|---|---|---|
| Geometry (draft) | 3.03 GB | 48 s |
| Delight | 1.99 GB | 5 s |
| Paint (2K, 20 steps) | 4.83 GB | 21 s |

After every stage the process holds < 10 MB of CUDA memory.

## Accuracy on the procedural examples (after calibrating the width)

| Example | True W × H × D | Reconstructed (calibrated by W) |
|---|---|---|
| Oak nightstand (studio photos) | 50 × 60 × 40 cm | 50 × 63.1 × 43.1 cm |
| Fabric armchair (room, 26 mm phone lens) | 78 × 82 × 80 cm | 78 × 81.8 × 72.1 cm |

Expect roughly 5–10 % error on the non-calibrated axes; calibrate the axis that matters most.

## Output sizes (nightstand, standard)

| File | Size |
|---|---|
| Master GLB (80k faces, 2K PNG albedo/normal/ORM) | 11.7 MB |
| Web GLB (30k faces, Draco, 1K JPEG) | 0.4–0.5 MB |
| FBX (embedded textures) | 8–10 MB |
| STL (mm) | 4 MB |
