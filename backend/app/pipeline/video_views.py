"""Find the front / left / back / right moments of a product video automatically.

Analysis-by-synthesis:
  1. cut out the object in the person-free frames (rembg) and pick the most front-like frame;
  2. build a quick draft 3D shape from that single frame with Hunyuan3D-2mv;
  3. find the shape's mirror-symmetry plane -> the real "front" direction of the furniture;
  4. render the shape's silhouette every 5 degrees and match every video frame to it
     (dynamic programming over time keeps the angle continuous, which also resolves the
     front/back ambiguity of symmetric silhouettes);
  5. take the sharpest frame closest to 0 / 90 / 180 / 270 degrees.

Convention (same as Hunyuan3D-2mv and the exported GLB): front = +Z, up = +Y.
"left" = camera at the furniture's own left side (+X), i.e. azimuth 90.
"""
from __future__ import annotations

import logging
import math
from typing import Callable

import cv2
import numpy as np
import trimesh
from PIL import Image

log = logging.getLogger("studio.video_views")
Progress = Callable[[float, str], None]

STEP = 5                     # degrees between rendered silhouettes
ELEVATIONS = (0, 12, 24)     # camera height variations (phone held a bit above the seat)
SIZE = 96                    # silhouette comparison resolution
TARGETS = {"front": 0, "left": 90, "back": 180, "right": 270}
MAX_ERR = 22                 # accept a frame only if within this many degrees of the target


# ------------------------------------------------------------------ silhouettes
def _normalize(mask: np.ndarray) -> np.ndarray | None:
    """Crop to the object's bbox and fit into a SIZE x SIZE square (keeps aspect)."""
    ys, xs = np.nonzero(mask)
    if len(xs) < 50:
        return None
    crop = mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1].astype(np.uint8) * 255
    h, w = crop.shape
    s = (SIZE - 4) / max(h, w)
    crop = cv2.resize(crop, (max(1, int(w * s)), max(1, int(h * s))), interpolation=cv2.INTER_AREA)
    out = np.zeros((SIZE, SIZE), np.uint8)
    y0, x0 = (SIZE - crop.shape[0]) // 2, (SIZE - crop.shape[1]) // 2
    out[y0:y0 + crop.shape[0], x0:x0 + crop.shape[1]] = crop
    # solid shape: close thin gaps (mesh backs, chair bases) the same way for photos and renders
    out = cv2.morphologyEx(out, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    return out > 127


def frame_silhouette(rgba: Image.Image) -> np.ndarray | None:
    return _normalize(np.asarray(rgba)[:, :, 3] > 127)


TRUNC_REJECT = 0.3           # cut-out touches an image edge along >30% of it -> item is cut off (or mask leaked)
AREA_REJECT = 0.6            # cut-out much smaller than the median -> whip-pan blur / wrong object


def frame_quality(rgba: Image.Image) -> tuple[float, float]:
    """(truncation, area): largest fraction of any image edge the cut-out touches, and mask area fraction.

    A frame where the item runs off the edge gives a silhouette that matches the wrong angle and, worse,
    makes Hunyuan3D believe the item ends there (missing legs / base)."""
    a = np.asarray(rgba)[:, :, 3] > 127
    b = 3
    sides = (a[:b].any(0).mean(), a[-b:].any(0).mean(), a[:, :b].any(1).mean(), a[:, -b:].any(1).mean())
    return float(max(sides)), float(a.mean())


def usable_frames(quality: list[tuple[float, float]]) -> np.ndarray:
    """Boolean mask of frames whose cut-out is whole and of plausible size."""
    tr = np.array([q[0] for q in quality]); ar = np.array([q[1] for q in quality])
    med = float(np.median(ar[tr <= TRUNC_REJECT])) if (tr <= TRUNC_REJECT).any() else float(np.median(ar))
    return (tr <= TRUNC_REJECT) & (ar >= AREA_REJECT * med)


def render_silhouettes(mesh: trimesh.Trimesh) -> dict[tuple[int, int], np.ndarray]:
    """Orthographic silhouettes for every (azimuth, elevation)."""
    m = mesh  # caller passes a decimated (~20k faces) mesh
    v = np.asarray(m.vertices) - m.bounds.mean(0)
    f = np.asarray(m.faces)
    out = {}
    for el in ELEVATIONS:
        for az in range(0, 360, STEP):
            a, e = math.radians(az), math.radians(el)
            cam = np.array([math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e)])
            fwd = -cam
            right = np.cross(fwd, [0, 1, 0]); right /= np.linalg.norm(right)
            up = np.cross(right, fwd)
            x, y = v @ right, v @ up
            lo_x, hi_x, lo_y, hi_y = x.min(), x.max(), y.min(), y.max()
            scale = 400 / max(hi_x - lo_x, hi_y - lo_y)
            px = np.stack([(x - lo_x) * scale, (hi_y - y) * scale], -1).astype(np.int32)
            canvas = np.zeros((int((hi_y - lo_y) * scale) + 2, int((hi_x - lo_x) * scale) + 2), np.uint8)
            cv2.fillPoly(canvas, list(px[f]), 1)
            out[(az, el)] = _normalize(canvas > 0)
    return out


def iou(a: np.ndarray, b: np.ndarray) -> float:
    return float((a & b).sum() / max(1, (a | b).sum()))


# ------------------------------------------------------------------ front direction of the shape
def front_azimuth(mesh: trimesh.Trimesh) -> tuple[float, float]:
    """Azimuth (deg) of the furniture's front in mesh coordinates, from its mirror symmetry.

    Returns (azimuth, symmetry_error); a large error means the item is not mirror-symmetric
    and the generation view (azimuth 0) is used as the front instead.
    """
    from scipy.spatial import cKDTree
    pts = mesh.sample(6000) if len(mesh.faces) else np.asarray(mesh.vertices)
    pts = pts - pts.mean(0)
    tree = cKDTree(pts)
    best, best_phi = 1e9, 0.0
    for phi in np.arange(0, 180, 2.0):
        n = np.array([math.cos(math.radians(phi)), 0, math.sin(math.radians(phi))])
        refl = pts - 2 * (pts @ n)[:, None] * n
        d = tree.query(refl)[0].mean()
        if d < best:
            best, best_phi = d, phi
    n = np.array([math.cos(math.radians(best_phi)), 0, math.sin(math.radians(best_phi))])
    front = np.cross([0, 1, 0], n)               # horizontal axis inside the symmetry plane
    if front[2] < 0:                             # the generation view (+Z) shows the front side
        front = -front
    rel_err = best / (np.linalg.norm(pts, axis=1).mean() + 1e-9)
    # front vs back: the generation frame may have shown the BACK. Seats (chairs, sofas, beds)
    # have their tallest part - backrest / headboard - at the back, so the upper part of the
    # shape leans away from the front. If it leans towards our "front", flip it.
    y = pts[:, 1]
    top = pts[y > y.min() + 0.7 * (y.max() - y.min())]
    if len(top) > 50:
        lean = float((top.mean(0) - pts.mean(0)) @ front)
        depth = float((pts @ front).max() - (pts @ front).min())
        if lean > 0.06 * depth:
            front = -front
    az = math.degrees(math.atan2(front[0], front[2])) % 360
    if rel_err > 0.08:                           # not symmetric (e.g. corner sofa)
        return 0.0, rel_err
    return az, rel_err


# ------------------------------------------------------------------ per-frame angle with temporal smoothing
def hemisphere_hint(emb: np.ndarray, seed: int, seed_is_front: bool, usable: np.ndarray | None = None) -> np.ndarray:
    """+1 = frame shows the front half, -1 = the back half, ~0 = unsure (side views).

    Silhouettes cannot tell front from back (they are mirror images), but appearance can:
    frames that look like the seed frame are on the seed's side; frames that look like the
    least similar frame are on the other side.
    """
    sim = emb @ emb[seed]
    # the "opposite" reference must be a whole, in-frame view of the item - not a blurred whip-pan frame
    cand = np.nonzero(usable)[0] if usable is not None and usable.any() else np.arange(len(sim))
    anti = int(cand[sim[cand].argmin()])
    d = sim - emb @ emb[anti]                  # >0: closer to the seed than to its opposite
    h = np.clip(d / (np.abs(d).max() + 1e-9), -1, 1)
    return h if seed_is_front else -h


def estimate_angles(sils: list[np.ndarray], times: list[float], renders: dict,
                    hemi: np.ndarray | None = None, front_az: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    """Viterbi over frames: state = azimuth bin. Returns (azimuth per frame, match IoU per frame).

    `hemi` (per frame, from hemisphere_hint) penalises angles on the wrong side of the item.
    """
    azs = list(range(0, 360, STEP))
    n, k = len(sils), len(azs)
    unary = np.zeros((n, k))
    for i, s in enumerate(sils):
        for j, az in enumerate(azs):
            unary[i, j] = max(iou(s, renders[(az, el)]) for el in ELEVATIONS)
    geo_cost = 1 - unary
    facing = np.cos(np.radians(np.array(azs) - front_az))     # +1 front ... -1 back
    # signed step between bins (to - from) in (-180, 180]
    sdiff = (np.subtract.outer(azs, azs).T + 180) % 360 - 180      # [from, to]
    sdiff[sdiff == -180] = 180
    diff = np.abs(sdiff)

    def viterbi(direction: int, cost: np.ndarray):
        """direction +1 / -1: the camera circles the item one way. Silhouettes alone can't tell
        azimuth a from 180-a (front/back mirror pair); a consistent direction of travel can."""
        dp = cost[0].copy()
        back = np.zeros((n, k), int)
        for i in range(1, n):
            dt = max(0.1, times[i] - times[i - 1])
            allowed = 120 * dt                      # turning faster than ~120 deg/s is implausible
            trans = 0.004 * np.maximum(0, diff - allowed)
            if direction:
                trans = trans + 0.006 * np.maximum(0, -direction * sdiff - 15)   # going backwards (15 deg jitter ok)
            tot = dp[:, None] + trans
            back[i] = tot.argmin(0)
            dp = tot.min(0) + cost[i]
        path = [int(dp.argmin())]
        for i in range(n - 1, 0, -1):
            path.append(back[i, path[-1]])
        return float(dp.min()), path[::-1]

    def best(cost):
        return min(viterbi(+1, cost), viterbi(-1, cost), key=lambda r: r[0])[1]

    path = best(geo_cost)
    if hemi is not None:
        # The appearance hint (front-ish vs back-ish look) breaks the front/back mirror ambiguity - but only
        # when it actually splits the frames into two groups. On uniform items (a black leather chair) every
        # frame "looks like the front" and the hint is noise; then the silhouettes (seen from slightly above,
        # which differ front vs back) decide alone.
        pos, neg = float(np.mean(hemi > 0.3)), float(np.mean(hemi < -0.3))
        f0 = facing[path]
        m = (np.abs(f0) > 0.5) & (np.abs(hemi) > 0.3)
        agree = float(np.mean(np.sign(f0[m]) == np.sign(hemi[m]))) if m.any() else float("nan")
        # ...or when it flatly contradicts the geometry (agreement < 0.3): then the front/back of the draft
        # mesh itself is flipped, and the look of the frames (relative to the most frontal one) is right.
        informative = min(pos, neg) >= 0.12 or agree < 0.3
        if informative:
            path = best(geo_cost + 0.4 * np.maximum(0, -hemi[:, None] * facing[None, :]))
        log.info("video: appearance front/back hint %+d%%/-%d%% of frames, agreement with geometry %.2f -> %s",
                 round(100 * pos), round(100 * neg), agree, "used" if informative else "ignored")
    return np.array([azs[j] for j in path], float), np.array([unary[i, j] for i, j in enumerate(path)])


def choose_views(rel_az: np.ndarray, match: np.ndarray, quality: np.ndarray,
                 trunc: np.ndarray | None = None) -> dict[str, tuple[int, float]]:
    """For each target view the frame index with the smallest angle error (ties: sharper, better match)."""
    chosen = {}
    for view, target in TARGETS.items():
        err = np.abs((rel_az - target + 180) % 360 - 180)
        ok = np.nonzero((err <= MAX_ERR) & (match >= 0.55))[0]
        if len(ok):
            score = err[ok] / MAX_ERR - 0.5 * quality[ok] - 0.5 * match[ok] + (2 * trunc[ok] if trunc is not None else 0)
            i = int(ok[score.argmin()])
            chosen[view] = (i, float(err[i]))
    if "front" not in chosen:
        # the front view is required by Hunyuan3D-2mv: accept the closest frame up to 45 degrees
        err = np.abs((rel_az - 0 + 180) % 360 - 180)
        ok = np.nonzero((err <= 45) & (match >= 0.5))[0]
        if len(ok):
            i = int(ok[(err[ok] / 45 - 0.3 * quality[ok]).argmin()])
            chosen["front"] = (i, float(err[i]))
    return chosen
