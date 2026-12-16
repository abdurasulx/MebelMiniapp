"""PBR map generation on top of the Hunyuan3D-Paint albedo.

Hunyuan3D-Paint v2.0 produces a de-lit base colour texture. The remaining maps
are derived here:

* normal     - geometry detail baked high-poly -> low-poly in Blender (real geometry),
               blended with a weak albedo-derived micro-relief for wood/fabric/leather.
* AO         - ray-traced ambient occlusion baked in Blender Cycles (real geometry).
* roughness  - per material zone preset, modulated by albedo luminance.  ESTIMATED.
* metallic   - per material zone preset (metal = 1, everything else 0).  ESTIMATED.

Material zones: the albedo is clustered into a few colour groups (e.g. fabric body,
wooden legs, metal handles). Each zone gets a material automatically and the user
can change it in the Texture Studio; the maps are then regenerated in seconds.
"""
from __future__ import annotations

import logging
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

log = logging.getLogger("studio.pbr")

# roughness, metallic, micro-relief strength, roughness variation
MATERIAL_PRESETS = {
    "wood":     {"roughness": 0.55, "metallic": 0.0, "relief": 0.35, "var": 0.15, "label": "Wood"},
    "mdf":      {"roughness": 0.45, "metallic": 0.0, "relief": 0.05, "var": 0.05, "label": "MDF (painted)"},
    "laminate": {"roughness": 0.30, "metallic": 0.0, "relief": 0.08, "var": 0.06, "label": "Laminate"},
    "metal":    {"roughness": 0.30, "metallic": 1.0, "relief": 0.02, "var": 0.08, "label": "Metal"},
    "glass":    {"roughness": 0.05, "metallic": 0.0, "relief": 0.00, "var": 0.00, "label": "Glass"},
    "leather":  {"roughness": 0.50, "metallic": 0.0, "relief": 0.30, "var": 0.10, "label": "Leather"},
    "fabric":   {"roughness": 0.85, "metallic": 0.0, "relief": 0.55, "var": 0.08, "label": "Fabric"},
    "plastic":  {"roughness": 0.40, "metallic": 0.0, "relief": 0.03, "var": 0.05, "label": "Plastic"},
}


def save_map(arr: np.ndarray, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    a = np.clip(arr, 0, 1)
    img = (a * 255 + 0.5).astype(np.uint8)
    Image.fromarray(img).save(path)


def load_map(path: Path, gray=False) -> np.ndarray:
    im = Image.open(path).convert("L" if gray else "RGB")
    return np.asarray(im).astype(np.float32) / 255.0


# ------------------------------------------------------------------ material zones
def material_zones(albedo: np.ndarray, coverage: np.ndarray | None, k: int = 4,
                   merge_dist: float = 28.0) -> tuple[np.ndarray, list[dict]]:
    """K-means in Lab space on the albedo -> label map (HxW int) + zone descriptions."""
    h, w = albedo.shape[:2]
    small = cv2.resize(albedo, (512, 512), interpolation=cv2.INTER_AREA)
    lab = cv2.cvtColor((small * 255).astype(np.uint8), cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32)
    if coverage is not None:
        cov = cv2.resize(coverage.astype(np.uint8), (512, 512), interpolation=cv2.INTER_NEAREST).reshape(-1) > 0
        samples = lab[cov] if cov.sum() > 1000 else lab
    else:
        samples = lab
    rng = np.random.default_rng(0)
    samples = samples[rng.choice(len(samples), min(len(samples), 40000), replace=False)]
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5)
    _, labels, centers = cv2.kmeans(samples, k, None, crit, 3, cv2.KMEANS_PP_CENTERS)
    labels = labels.ravel()
    # merge clusters with similar colour (e.g. light/dark wood grain) so zones = real parts
    while len(centers) > 1:
        d2 = ((centers[:, None] - centers[None]) ** 2).sum(-1) + np.eye(len(centers)) * 1e9
        a, b = np.unravel_index(d2.argmin(), d2.shape)
        if np.sqrt(d2[a, b]) > merge_dist:
            break
        na, nb = (labels == a).sum(), (labels == b).sum()
        centers[a] = (centers[a] * na + centers[b] * nb) / max(1, na + nb)
        labels[labels == b] = a
        centers = np.delete(centers, b, 0)
        labels[labels > b] -= 1
    k = len(centers)
    counts = np.bincount(labels, minlength=k) / len(labels)

    work = cv2.resize(albedo, (1024, 1024), interpolation=cv2.INTER_AREA)
    full_lab = cv2.cvtColor((work * 255).astype(np.uint8), cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32)
    d = ((full_lab[:, None, :] - centers[None]) ** 2).sum(-1)
    label_map = d.argmin(1).reshape(1024, 1024).astype(np.uint8)
    label_map = cv2.medianBlur(label_map, 5)
    label_map = cv2.resize(label_map, (w, h), interpolation=cv2.INTER_NEAREST)

    zones = []
    for i in range(k):
        rgb = cv2.cvtColor(centers[i].reshape(1, 1, 3).astype(np.uint8), cv2.COLOR_LAB2RGB).reshape(3)
        zones.append({"id": i, "color": "#%02x%02x%02x" % tuple(int(c) for c in rgb), "share": round(float(counts[i]), 3)})
    zones.sort(key=lambda z: -z["share"])
    return label_map, zones


SEATING = {"sofa", "armchair", "chair", "bed", "office"}


def auto_assign_materials(zones: list[dict], material_probs: dict[str, float], category: str | None = None) -> None:
    """Dominant zone gets the most likely material; small zones get a plausible secondary one.

    Heuristics (always shown as 'auto' so the user can correct them):
    * upholstered furniture: small dark zones are usually wooden/metal legs
    * small grey low-saturation zones are usually metal handles / frames
    """
    ranked = [m for m in material_probs] or ["wood"]
    primary = ranked[0]
    if category in SEATING and primary not in ("fabric", "leather"):
        # sofas & armchairs are upholstered; pick whichever upholstery CLIP prefers
        primary = "fabric"
    # dark woven upholstery is often read as leather, which makes it shiny: leather only when CLIP is clearly sure
    if primary == "leather" and material_probs.get("fabric", 0) * 1.6 >= material_probs.get("leather", 0):
        primary = "fabric"
    elif category in SEATING and primary == "fabric" and material_probs.get("leather", 0) > 1.6 * material_probs.get("fabric", 0):
        primary = "leather"
    for z in zones:
        z["material"] = primary
        z["material_source"] = "auto"
    for z in zones[1:]:
        r, g, b = (int(z["color"][i:i + 2], 16) for i in (1, 3, 5))
        mx, mn = max(r, g, b), min(r, g, b)
        sat = (mx - mn) / max(1, mx)
        if primary in ("fabric", "leather") and sat < 0.12 and mx >= 170 and material_probs.get("metal", 0) > 0.05:
            z["material"] = "plastic"          # painted / white frame: smooth, no upholstery grain
        elif z["share"] < 0.15 and sat < 0.12 and 90 < mx < 220 and material_probs.get("metal", 0) > 0.05:
            z["material"] = "metal"
        elif primary in ("fabric", "leather") and z["share"] < 0.12 and mx < 90:
            z["material"] = "wood"


# ------------------------------------------------------------------ maps
def roughness_metallic(albedo: np.ndarray, label_map: np.ndarray, zones: list[dict]) -> tuple[np.ndarray, np.ndarray]:
    lum = cv2.cvtColor((albedo * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32) / 255
    detail = lum - cv2.GaussianBlur(lum, (0, 0), 6)
    rough = np.zeros(lum.shape, np.float32)
    metal = np.zeros(lum.shape, np.float32)
    for z in zones:
        p = MATERIAL_PRESETS[z["material"]]
        m = label_map == z["id"]
        rough[m] = p["roughness"] - detail[m] * p["var"] * 4
        metal[m] = p["metallic"]
    rough = cv2.GaussianBlur(rough, (0, 0), 1.0)
    metal = cv2.GaussianBlur(metal, (0, 0), 1.0)
    return np.clip(rough, 0.03, 1), np.clip(metal, 0, 1)


def detail_normal(albedo: np.ndarray, label_map: np.ndarray, zones: list[dict]) -> np.ndarray:
    """Tangent-space micro-relief from albedo luminance (height = high-pass luminance)."""
    lum = cv2.cvtColor((albedo * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32) / 255
    height = lum - cv2.GaussianBlur(lum, (0, 0), 8)
    strength = np.zeros_like(lum)
    for z in zones:
        strength[label_map == z["id"]] = MATERIAL_PRESETS[z["material"]]["relief"]
    strength = cv2.GaussianBlur(strength, (0, 0), 2)
    gx = cv2.Sobel(height, cv2.CV_32F, 1, 0, ksize=3) * strength * 4
    gy = cv2.Sobel(height, cv2.CV_32F, 0, 1, ksize=3) * strength * 4
    n = np.dstack([-gx, gy, np.ones_like(gx)])
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return n * 0.5 + 0.5


def blend_normals(base: np.ndarray, detail: np.ndarray) -> np.ndarray:
    """Reoriented normal mapping blend of two tangent-space normal maps (both 0..1 encoded)."""
    t = base * np.array([2, 2, 2]) + np.array([-1, -1, 0])
    u = detail * np.array([-2, -2, 2]) + np.array([1, 1, -1])
    r = t * (t * u).sum(-1, keepdims=True) / np.maximum(t[..., 2:3], 1e-4) - u
    r /= np.linalg.norm(r, axis=-1, keepdims=True) + 1e-8
    return r * 0.5 + 0.5


def flat_normal(shape) -> np.ndarray:
    n = np.zeros((*shape, 3), np.float32)
    n[..., :] = (0.5, 0.5, 1.0)
    return n


def dilate_texture(img: np.ndarray, mask: np.ndarray, px: int = 8) -> np.ndarray:
    """Push colours outward past UV island borders to hide seams when mip-mapping."""
    out = img.copy()
    m = mask.astype(np.uint8)
    for _ in range(px):
        if m.all():
            break
        dil = cv2.dilate(out, np.ones((3, 3), np.uint8))
        grown = cv2.dilate(m, np.ones((3, 3), np.uint8))
        ring = (grown > 0) & (m == 0)
        if out.ndim == 3:
            blur = cv2.blur(out * m[..., None], (3, 3)) / np.maximum(cv2.blur(m.astype(np.float32), (3, 3))[..., None], 1e-6)
            out[ring] = blur[ring]
        else:
            blur = cv2.blur(out * m, (3, 3)) / np.maximum(cv2.blur(m.astype(np.float32), (3, 3)), 1e-6)
            out[ring] = blur[ring]
        m = grown
        del dil
    return out


def build_pbr(tex_dir: Path, albedo: np.ndarray, uv_mask: np.ndarray, zones: list[dict], label_map: np.ndarray,
              baked_normal: np.ndarray | None, baked_ao: np.ndarray | None) -> dict:
    """Write all PBR maps and the glTF-packed ORM texture. Returns provenance info."""
    rough, metal = roughness_metallic(albedo, label_map, zones)
    det = detail_normal(albedo, label_map, zones)
    base_n = baked_normal if baked_normal is not None else flat_normal(albedo.shape[:2])
    normal = blend_normals(base_n, det)
    ao = baked_ao if baked_ao is not None else np.ones(albedo.shape[:2], np.float32)

    normal = dilate_texture(normal.astype(np.float32), uv_mask)
    rough = dilate_texture(rough, uv_mask)
    metal = dilate_texture(metal, uv_mask)
    ao = dilate_texture(ao.astype(np.float32), uv_mask)

    save_map(albedo, tex_dir / "albedo.png")
    save_map(normal, tex_dir / "normal.png")
    save_map(rough, tex_dir / "roughness.png")
    save_map(metal, tex_dir / "metallic.png")
    save_map(ao, tex_dir / "ao.png")
    # glTF metallicRoughness: G = roughness, B = metallic; occlusion reads R -> pack ORM
    save_map(np.dstack([ao, rough, metal]), tex_dir / "orm.png")
    return {
        "albedo": "Hunyuan3D-Paint (AI-generated from photos, de-lit)",
        "normal": ("baked from high-res geometry" if baked_normal is not None else "flat") + " + albedo micro-relief (estimated)",
        "ao": "ray-traced from geometry (Blender Cycles)" if baked_ao is not None else "not baked (Blender unavailable)",
        "roughness": "estimated from material zones",
        "metallic": "estimated from material zones",
    }
