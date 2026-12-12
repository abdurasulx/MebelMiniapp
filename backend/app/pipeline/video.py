"""Pick the useful still frames out of a product video.

Typical furniture videos mix what we need (the item turned or filmed from several
sides) with what we don't (people sitting on it, hands adjusting it, motion blur).

1. Decode ~4 frames per second, score sharpness.
2. Detect people with torchvision Mask R-CNN (COCO, runs offline): frames where a person
   covers more than a few percent of the image are rejected; small hands/arms are kept
   but their pixels are removed from the cut-out later.
3. Among the clean, sharp frames choose a diverse set of viewpoints (farthest-point
   sampling on CLIP embeddings + silhouette shape), skipping near-duplicates.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable

import cv2
import numpy as np
from PIL import Image

from .. import gpu
from ..config import MODELS_DIR

log = logging.getLogger("studio.video")
Progress = Callable[[float, str], None]
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi"}
PERSON_REJECT = 0.04   # person covers > 4 % of the frame -> unusable
SAMPLE_FPS = 4.0
DET_SIZE = 640


def _detector():
    import os
    import torch
    from torchvision.models.detection import MaskRCNN_ResNet50_FPN_V2_Weights, maskrcnn_resnet50_fpn_v2
    os.environ["TORCH_HOME"] = str(MODELS_DIR / "torchvision")
    m = maskrcnn_resnet50_fpn_v2(weights=MaskRCNN_ResNet50_FPN_V2_Weights.COCO_V1).eval()
    return m.cuda().half() if torch.cuda.is_available() else m


def probe(path: Path) -> dict:
    c = cv2.VideoCapture(str(path))
    if not c.isOpened():
        raise ValueError("Cannot open video (unsupported codec?)")
    n, fps = int(c.get(cv2.CAP_PROP_FRAME_COUNT)), c.get(cv2.CAP_PROP_FPS) or 30.0
    info = {"frames": n, "fps": fps, "duration": n / fps, "width": int(c.get(3)), "height": int(c.get(4))}
    c.release()
    return info


def scan(path: Path, progress: Progress) -> list[dict]:
    """Return one record per sampled frame: time, sharpness, person coverage, low-res person mask."""
    import torch
    info = probe(path)
    # short clips: sample densely (>= ~80 frames) so enough person-free moments remain
    sample_fps = min(15.0, max(SAMPLE_FPS, 80.0 / max(1.0, info["duration"])))
    step = max(1, int(round(info["fps"] / sample_fps)))
    c = cv2.VideoCapture(str(path))
    recs, idx = [], 0
    while True:
        if not c.grab():
            break
        if idx % step == 0:
            ok, f = c.retrieve()
            if ok:
                h, w = f.shape[:2]
                s = DET_SIZE / max(h, w)
                small = cv2.resize(f, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
                g = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
                recs.append({"index": idx, "t": idx / info["fps"], "small": cv2.cvtColor(small, cv2.COLOR_BGR2RGB),
                             "sharpness": float(cv2.Laplacian(g, cv2.CV_64F).var())})
                if len(recs) % 20 == 0:
                    progress(0.25 * min(1, idx / max(1, info["frames"])), f"Reading video… {idx / info['fps']:.0f}s")
        idx += 1
    c.release()
    if not recs:
        raise ValueError("No frames could be decoded from the video")

    progress(0.3, f"Detecting people in {len(recs)} frames (Mask R-CNN)")
    det = _detector()
    dev = next(det.parameters()).device
    try:
        with torch.no_grad():
            for k in range(0, len(recs), 8):
                batch = recs[k:k + 8]
                xs = [torch.from_numpy(r["small"]).permute(2, 0, 1).to(dev, next(det.parameters()).dtype) / 255 for r in batch]
                outs = det(xs)
                for r, o in zip(batch, outs):
                    keep = (o["scores"] > 0.5) & (o["labels"] == 1)
                    if keep.any():
                        pm = (o["masks"][keep][:, 0] > 0.5).any(0).cpu().numpy()
                    else:
                        pm = np.zeros(r["small"].shape[:2], bool)
                    r["person_mask"] = pm
                    r["person_area"] = float(pm.mean())
                progress(0.3 + 0.45 * min(1, (k + 8) / len(recs)), f"Detecting people… {min(k + 8, len(recs))}/{len(recs)} frames")
    finally:
        del det
        gpu.free_memory()
    return recs


def select(recs: list[dict], max_frames: int, progress: Progress) -> list[dict]:
    """Pick diverse, sharp, person-free frames."""
    from .images import ClipRecognizer
    sharp = np.array([r["sharpness"] for r in recs])
    med = float(np.median(sharp))
    pool = [r for r in recs if r["person_area"] <= PERSON_REJECT and r["sharpness"] >= 0.45 * med]
    log.info("video: %d sampled, %d usable (no person, sharp)", len(recs), len(pool))
    if not pool:
        return []
    progress(0.8, f"{len(pool)} usable frames - choosing distinct viewpoints")
    rec = ClipRecognizer()
    try:
        embs = []
        for k in range(0, len(pool), 32):
            embs.append(rec.embed([Image.fromarray(r["small"]) for r in pool[k:k + 32]]).cpu().numpy())
    finally:
        rec.close()
    E = np.concatenate(embs)
    # quality: sharp, little/no person
    q = np.array([min(1.0, r["sharpness"] / max(1.0, np.percentile(sharp, 90))) - 8 * r["person_area"] for r in pool])
    chosen = [int(q.argmax())]
    min_d = 1 - E @ E[chosen[0]]
    while len(chosen) < max_frames:
        score = min_d * (0.6 + 0.4 * np.clip(q, 0, 1))
        score[chosen] = -1
        nxt = int(score.argmax())
        if min_d[nxt] < 0.025:   # everything left is a near-duplicate of a chosen view
            break
        chosen.append(nxt)
        min_d = np.minimum(min_d, 1 - E @ E[nxt])
    out = [pool[i] for i in sorted(chosen, key=lambda i: pool[i]["t"])]
    return out


def read_frame(path: Path, index: int) -> np.ndarray:
    c = cv2.VideoCapture(str(path))
    c.set(cv2.CAP_PROP_POS_FRAMES, index)
    ok, f = c.read()
    c.release()
    if not ok:
        raise ValueError(f"cannot read frame {index}")
    return cv2.cvtColor(f, cv2.COLOR_BGR2RGB)
