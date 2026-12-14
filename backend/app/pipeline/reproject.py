"""Put the real photo pixels back on the mesh.

Hunyuan3D-Paint re-draws the object at 512 px, so fabric, wood grain and colours drift.
For every photo this module
  1. finds the camera that took it (silhouette fit of the mesh against the cut-out mask),
  2. warps the photo onto the render with optical flow (absorbs small shape errors),
  3. projects the pixels into the UV texture, weighted by viewing angle.
Texels no photo sees keep the painted colour, shifted to match the photos around them.
"""
from __future__ import annotations

import logging
import os

import cv2
import numpy as np
import torch
from PIL import Image
from scipy.ndimage import distance_transform_edt
from scipy.optimize import minimize
from scipy.spatial import cKDTree

log = logging.getLogger("studio.reproject")

FIT_W = 384          # silhouette fitting resolution (long side)
MIN_IOU = 0.76       # below this the photo is not trusted
FLOW_LIMIT = float(os.getenv("FAS_FLOW_LIMIT", "0.008"))     # fraction of the image long side
FLOW_SMOOTH = float(os.getenv("FAS_FLOW_SMOOTH", "0.02"))


def _rasterize(clip, faces, h, w):
    import custom_rasterizer as cr
    findices, bary = cr.rasterize(clip[None], faces, (h, w))
    return findices.long(), bary


def _perspective_correct(bary, findices, faces, wclip):
    """custom_rasterizer returns screen-space barycentrics - correct them for perspective."""
    f = (findices - 1).clamp(min=0)
    iw = 1.0 / wclip[faces.long()[f]]
    b = bary * iw
    return b / b.sum(-1, keepdim=True).clamp(min=1e-9)


def _interp(attr, findices, bary, faces):
    f = (findices - 1).clamp(min=0)
    return (attr[faces.long()[f]] * bary[..., None]).sum(-2)


class Camera:
    """az, el, roll (rad), dist (object radii), scale (fraction of image long side), tx, ty."""

    def __init__(self, p):
        self.p = np.asarray(p, np.float64)

    def rotation(self, dev):
        az, el, roll = self.p[:3]
        ca, sa, ce, se, cr_, sr = np.cos(az), np.sin(az), np.cos(el), np.sin(el), np.cos(roll), np.sin(roll)
        ry = np.array([[ca, 0, sa], [0, 1, 0], [-sa, 0, ca]])
        rx = np.array([[1, 0, 0], [0, ce, -se], [0, se, ce]])
        rz = np.array([[cr_, -sr, 0], [sr, cr_, 0], [0, 0, 1]])
        return torch.tensor(rz @ rx @ ry, dtype=torch.float32, device=dev)

    def project(self, pts, h, w):
        """world (normalised) -> pixel x, pixel y, depth (positive, along the view axis)."""
        dist, scale, tx, ty = self.p[3:]
        pc = pts @ self.rotation(pts.device).T
        z = dist - pc[..., 2]
        f = scale * max(h, w) * dist
        x = w * (0.5 + tx) + f * pc[..., 0] / z
        y = h * (0.5 + ty) - f * pc[..., 1] / z
        return x, y, z

    def render(self, verts, faces, h, w):
        x, y, z = self.project(verts, h, w)
        dist = self.p[3]
        d = ((z - dist) / 4.0).clamp(-0.99, 0.99)
        clip = torch.stack([(2 * x / w - 1) * z, (2 * y / h - 1) * z, d * z, z], -1)
        findices, bary = _rasterize(clip, faces, h, w)
        return findices, _perspective_correct(bary, findices, faces, z), z


def _bbox(x0, x1, y0, y1):
    return (x0 + x1) / 2, (y0 + y1) / 2, max(x1 - x0, 1e-6), max(y1 - y0, 1e-6)


def fit_camera(verts, faces, mask: np.ndarray) -> tuple[Camera, float]:
    dev = verts.device
    h, w = mask.shape
    target = torch.from_numpy(mask > 127).to(dev)
    ys, xs = np.nonzero(mask > 127)
    tcx, tcy, tw, th = _bbox(xs.min(), xs.max() + 1, ys.min(), ys.max() + 1)

    def iou_of(p):
        if not (1.2 < p[3] < 14 and 0.05 < p[4] < 4 and -0.35 < p[1] < 1.4 and abs(p[2]) < 0.3):
            return 0.0
        fi, _, _ = Camera(p).render(verts, faces, h, w)
        m = fi > 0
        return float((m & target).sum()) / max(1.0, float((m | target).sum()))

    cands = []
    for az in np.radians(np.arange(0, 360, 5)):
        for el in np.radians([0, 8, 16, 24, 32, 42, 52, 62]):
            for dist in (2.2, 3.2, 5.0):
                p = [az, el, 0.0, dist, 0.4, 0.0, 0.0]
                for _ in range(2):   # solve scale / shift from the bounding boxes
                    x, y, _z = Camera(p).project(verts, h, w)
                    cx, cy, bw, bh = _bbox(float(x.min()), float(x.max()), float(y.min()), float(y.max()))
                    s = min(tw / bw, th / bh)
                    ox, oy = w * (0.5 + p[5]), h * (0.5 + p[6])
                    p[4] *= s
                    p[5] = (tcx - (cx - ox) * s) / w - 0.5
                    p[6] = (tcy - (cy - oy) * s) / h - 0.5
                cands.append((iou_of(p), p))
    cands.sort(key=lambda c: -c[0])
    starts = []
    for c in cands:      # keep the best few, at clearly different angles
        if all(abs(np.angle(np.exp(1j * (c[1][0] - s[1][0])))) > np.radians(20) for s in starts):
            starts.append(c)
        if len(starts) == 4:
            break
    best_iou, best = starts[0]
    steps = np.array([0.08, 0.07, 0.03, 0.5, 0.03, 0.02, 0.02])
    for _, p0 in starts:
        p = np.array(p0, np.float64)
        for shrink in (1.0, 0.35):
            simplex = np.vstack([p] + [p + np.eye(7)[i] * steps[i] * shrink for i in range(7)])
            r = minimize(lambda q: 1 - iou_of(q), p, method="Nelder-Mead",
                         options={"initial_simplex": simplex, "maxiter": 450, "xatol": 1e-4, "fatol": 1e-5})
            p = r.x
        v = iou_of(p)
        if v > best_iou:
            best_iou, best = v, p
    return Camera(best), best_iou


def _local_contrast(rgb: np.ndarray, mask: np.ndarray) -> np.ndarray:
    g = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    mu = cv2.GaussianBlur(g, (0, 0), 12)
    sd = np.sqrt(np.maximum(cv2.GaussianBlur((g - mu) ** 2, (0, 0), 12), 0))
    n = np.clip((g - mu) / (sd + 8) * 50 + 128, 0, 255).astype(np.uint8)
    n[~mask] = 128
    return n


def align(photo, photo_mask, render, render_mask):
    """Dense flow render->photo, then pull the photo into the render's frame."""
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    dis.setFinestScale(1)
    a = _local_contrast(render, render_mask)
    b = _local_contrast(photo, photo_mask)
    # silhouettes are the most reliable cue - mix them into both images
    a = cv2.addWeighted(a, 0.65, render_mask.astype(np.uint8) * 255, 0.35, 0)
    b = cv2.addWeighted(b, 0.65, photo_mask.astype(np.uint8) * 255, 0.35, 0)
    flow = dis.calc(a, b, None)
    lim = FLOW_LIMIT * max(a.shape)
    mag = np.linalg.norm(flow, axis=-1, keepdims=True)
    flow = flow * np.minimum(1.0, lim / np.maximum(mag, 1e-6))
    if FLOW_SMOOTH * max(a.shape) > 0:
        flow = cv2.GaussianBlur(flow, (0, 0), FLOW_SMOOTH * max(a.shape))
    h, w = a.shape
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    mx, my = gx + flow[..., 0], gy + flow[..., 1]
    warped = cv2.remap(photo, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    wmask = cv2.remap(photo_mask.astype(np.uint8) * 255, mx, my, cv2.INTER_LINEAR) > 127
    return warped, wmask


def _sample(img, x, y):
    """img HxWxC tensor, x / y pixel coordinates -> bilinear samples."""
    h, w = img.shape[:2]
    grid = torch.stack([(x + 0.5) / w * 2 - 1, (y + 0.5) / h * 2 - 1], -1)[None, None]
    out = torch.nn.functional.grid_sample(img.permute(2, 0, 1)[None], grid, align_corners=False,
                                          padding_mode="border")
    return out[0, :, 0].T


def reproject(mesh, painted: np.ndarray, coverage: np.ndarray, photos: list[tuple[np.ndarray, np.ndarray]],
              progress=lambda f, m: None, device="cuda") -> tuple[np.ndarray, list[dict]]:
    """painted: HxWx3 float [0,1]; photos: [(rgb uint8, mask uint8)], the front photo first."""
    size = painted.shape[0]
    v = np.asarray(mesh.vertices, np.float64)
    centre = (v.max(0) + v.min(0)) / 2
    v = (v - centre) / np.linalg.norm(v - centre, axis=1).max()
    verts = torch.tensor(v, dtype=torch.float32, device=device)
    faces = torch.tensor(np.asarray(mesh.faces), dtype=torch.int32, device=device)
    # smooth normals, welded by position so UV seams do not split them
    key = np.round(v, 5)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    fn = np.cross(v[mesh.faces[:, 1]] - v[mesh.faces[:, 0]], v[mesh.faces[:, 2]] - v[mesh.faces[:, 0]])
    acc = np.zeros((inv.max() + 1, 3))
    for i in range(3):
        np.add.at(acc, inv[mesh.faces[:, i]], fn)
    nrm = acc[inv] / np.maximum(np.linalg.norm(acc[inv], axis=1, keepdims=True), 1e-12)
    normals = torch.tensor(nrm, dtype=torch.float32, device=device)
    uv = torch.tensor(np.asarray(mesh.visual.uv), dtype=torch.float32, device=device)

    # 3D position + normal of every texel (rasterise the UV layout)
    uclip = torch.stack([uv[:, 0] * 2 - 1, (1 - uv[:, 1]) * 2 - 1, torch.zeros_like(uv[:, 0]),
                         torch.ones_like(uv[:, 0])], -1)
    fi, bary = _rasterize(uclip, faces, size, size)
    inside = fi > 0
    tpos = _interp(verts, fi, bary, faces)[inside]
    tnrm = torch.nn.functional.normalize(_interp(normals, fi, bary, faces)[inside], dim=-1)
    inside_np = inside.cpu().numpy()
    pos_np = tpos.cpu().numpy()

    paint_t = painted[inside_np].astype(np.float32)
    cov = coverage[inside_np] > 0
    rng = np.random.default_rng(0)
    if (~cov).any() and cov.sum() > 100:      # fill unpainted texels from their 3D neighbours
        src = np.nonzero(cov)[0]
        src = src[rng.choice(len(src), min(len(src), 120000), replace=False)]
        d, idx = cKDTree(pos_np[src]).query(pos_np[~cov], k=8, workers=-1)
        wk = 1 / (d + 0.004) ** 2
        paint_t[~cov] = (paint_t[src][idx] * wk[..., None]).sum(1) / wk.sum(1)[:, None]

    tex_full = np.zeros((size, size, 3), np.float32)
    tex_full[inside_np] = paint_t
    tex_t = torch.tensor(tex_full, device=device)

    colours, weights, report = [], [], []
    for n, (rgb, mask) in enumerate(photos):
        progress(0.05 + 0.8 * n / len(photos), f"Matching photo {n + 1}/{len(photos)} to the model")
        k = FIT_W / max(mask.shape)
        small = cv2.resize(mask, (round(mask.shape[1] * k), round(mask.shape[0] * k)), interpolation=cv2.INTER_AREA)
        cam, iou = fit_camera(verts, faces, small)
        az, el = np.degrees(cam.p[:2])
        report.append({"photo": n, "iou": round(iou, 3), "azimuth": round(float(az) % 360, 1),
                       "elevation": round(float(el), 1), "used": iou >= MIN_IOU, "camera": cam.p.tolist()})
        log.info("photo %d: iou=%.3f az=%.0f el=%.0f", n, iou, az % 360, el)
        if iou < MIN_IOU:
            continue
        h, w = mask.shape
        fi_c, bc, zv = cam.render(verts, faces, h, w)
        rmask = fi_c > 0
        ruv = _interp(uv, fi_c, bc, faces)
        rcol = _sample(tex_t, ruv[..., 0].reshape(-1) * size - 0.5, (1 - ruv[..., 1]).reshape(-1) * size - 0.5)
        render = (rcol.reshape(h, w, 3).cpu().numpy() * 255).astype(np.uint8)
        rmask_np = rmask.cpu().numpy()
        render[~rmask_np] = 128
        warped, wmask = align(rgb, mask > 127, render, rmask_np)

        depth = torch.where(rmask, _interp(zv[:, None], fi_c, bc, faces)[..., 0], torch.full_like(rmask, 1e3, dtype=torch.float32))
        x, y, z = cam.project(tpos, h, w)
        zbuf = _sample(depth[..., None], x, y)[:, 0]
        visible = (z <= zbuf + 0.015) & (x >= 0) & (x < w - 1) & (y >= 0) & (y < h - 1)
        rot = cam.rotation(device)
        pc = tpos @ rot.T
        view = torch.nn.functional.normalize(torch.tensor([0.0, 0.0, float(cam.p[3])], device=device) - pc, dim=-1)
        cos = ((tnrm @ rot.T) * view).sum(-1)
        # fade out towards the cut-out edge so background never bleeds in
        both = (wmask & rmask_np).astype(np.uint8)
        feather = np.clip((cv2.distanceTransform(both, cv2.DIST_L2, 5) - 2) / (0.012 * max(h, w)), 0, 1)
        fth = _sample(torch.tensor(feather, dtype=torch.float32, device=device)[..., None], x, y)[:, 0]
        wgt = ((cos - 0.08) / 0.92).clamp(0, 1) * fth * visible
        col = _sample(torch.tensor(warped.astype(np.float32) / 255, device=device), x, y)
        colours.append(col.cpu().numpy())
        weights.append(wgt.cpu().numpy() * float(iou) ** 4)

    out_t = paint_t
    if colours:
        progress(0.88, "Blending photo pixels into the texture")
        C, W = np.stack(colours), np.stack(weights)
        # same exposure / white balance for every photo, the front one is the reference
        for i in range(1, len(C)):
            both = (W[0] > 0.2) & (W[i] > 0.2)
            if both.sum() > 2000:
                gain = np.median((C[0][both] + 0.02) / (C[i][both] + 0.02), axis=0)
                C[i] = np.clip(C[i] * np.clip(gain, 0.82, 1.22), 0, 1)
        sharp = W ** 4
        photo = (C * sharp[..., None]).sum(0) / np.maximum(sharp.sum(0), 1e-12)[:, None]
        best = W.max(0)
        alpha = np.clip((best - 0.002) / 0.04, 0, 1)
        # shift the painted colour of unseen texels towards the photos next to them
        seen = np.nonzero(alpha > 0.9)[0]
        need = np.nonzero(alpha < 1)[0]
        corrected = paint_t.copy()
        if len(seen) > 500 and len(need):
            seen = seen[rng.choice(len(seen), min(len(seen), 80000), replace=False)]
            diff = photo[seen] - paint_t[seen]
            tree = cKDTree(pos_np[seen])
            _, idx = tree.query(pos_np[seen], k=48, workers=-1)
            diff = np.median(diff[idx[:, ::2]], axis=1)          # ignore fine detail, keep the colour offset
            d, idx = tree.query(pos_np[need], k=16, workers=-1)
            wk = 1 / (d + 0.03) ** 2
            shift = (diff[idx] * wk[..., None]).sum(1) / wk.sum(1)[:, None]
            corrected[need] = np.clip(paint_t[need] + shift, 0, 1)
        out_t = photo * alpha[:, None] + corrected * (1 - alpha[:, None])
        log.info("photo pixels cover %.0f%% of the surface", 100 * float((alpha > 0.5).mean()))

    out = np.zeros((size, size, 3), np.float32)
    out[inside_np] = out_t
    # bleed island colours into the empty space: no black / white specks at UV seams
    _, (iy, ix) = distance_transform_edt(~inside_np, return_indices=True)
    out = out[iy, ix]
    return out, report


def apply_to_project(pid: str, mesh, painted: np.ndarray, coverage: np.ndarray, progress=lambda f, m: None):
    """Reproject this project's own photos. Returns (albedo, report); painted texture is kept on any failure."""
    from .. import storage
    from . import images as I
    try:
        chosen = I.select_mv_inputs(storage.list_images(pid))
        order = [chosen[v] for v in ("front", "left", "back", "right") if v in chosen]
        used = {i["id"] for i in order}
        # raised corner shots ("top") and other whole-object photos add pixels the four sides do not see
        order += [i for i in storage.list_images(pid) if i["id"] not in used and not i["excluded"]
                  and i.get("view") in ("top", "detail")
                  and (i["analysis"].get("object") or {}).get("coverage", 0) >= 0.05]
        photos = []
        for img in order[:10]:
            rgba = np.asarray(Image.open(storage.processed_path(img)).convert("RGBA"))
            if (rgba[..., 3] > 127).mean() > 0.01 and (rgba[..., 3] < 128).mean() > 0.01:   # needs a cut-out
                photos.append((rgba[..., :3].copy(), rgba[..., 3].copy()))
        if not photos:
            return painted, []
        albedo, report = reproject(mesh, painted, coverage, photos, progress)
        return albedo, [{k: v for k, v in r.items() if k != "camera"} for r in report]
    except Exception as e:
        log.warning("photo reprojection failed, keeping the painted texture: %s", e, exc_info=True)
        return painted, []
