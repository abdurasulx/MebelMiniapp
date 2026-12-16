"""Photo analysis: quality, background, duplicates, same-object check, view + category recognition.

Everything runs locally: OpenCV for quality metrics, rembg (u2net, ONNX) for
background removal and a local CLIP model for zero-shot recognition.
"""
from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from ..config import CLIP_DIR

log = logging.getLogger("studio.images")

SUPPORTED_EXT = {".jpg", ".jpeg", ".png", ".webp"}
VIEWS = ["front", "back", "left", "right", "top", "bottom", "detail"]
MV_VIEWS = ["front", "left", "back", "right"]  # views Hunyuan3D-2mv consumes

CATEGORIES = {
    "sofa": "a sofa or couch",
    "armchair": "an armchair",
    "chair": "a chair",
    "table": "a table",
    "bed": "a bed",
    "wardrobe": "a wardrobe",
    "cabinet": "a cabinet",
    "kitchen": "kitchen furniture or kitchen cabinets",
    "dresser": "a dresser or chest of drawers",
    "shelf": "a shelf or bookcase",
    "tv_stand": "a TV stand",
    "office": "office furniture such as an office chair or desk",
}

MATERIALS = {
    "wood": "solid wood with visible grain",
    "mdf": "painted MDF",
    "laminate": "laminated surface",
    "metal": "metal",
    "glass": "glass",
    "leather": "leather upholstery",
    "fabric": "fabric upholstery",
    "plastic": "plastic",
}

VIEW_PROMPTS = {
    "front": "a front view photo of {c}",
    "back": "a rear view photo of {c}, showing its back",
    "side": "a side view photo of {c}, showing its side profile",
    "angled": "a photo of {c} taken at an angle from the corner, three-quarter view",
    "top": "a top-down photo looking straight down at the top of {c}",
    "bottom": "a photo of the underside of {c}, seen from below",
    "detail": "a close-up macro photo of a small detail of {c}",
}


def load_rgb(path: Path, max_side: int | None = None) -> Image.Image:
    img = Image.open(path)
    img = ImageOps.exif_transpose(img)
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
    if max_side and max(img.size) > max_side:
        img.thumbnail((max_side, max_side), Image.LANCZOS)
    return img


# ------------------------------------------------------------------ quality
def quality_metrics(img: Image.Image, mask: np.ndarray | None = None) -> dict:
    rgb = np.asarray(img.convert("RGB"))
    h, w = rgb.shape[:2]
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    scale = 1024 / max(h, w)
    small = cv2.resize(gray, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA) if scale < 1 else gray
    m_small = None
    if mask is not None:
        m_small = cv2.resize(mask.astype(np.uint8), small.shape[::-1], interpolation=cv2.INTER_NEAREST)
        # include the item's outline: dark, smooth materials (black leather) have almost no inner texture,
        # so judging sharpness on the interior alone calls every such photo blurry
        k = max(3, int(0.02 * max(small.shape)))
        m_small = cv2.dilate(m_small, np.ones((k, k), np.uint8)) > 0
    lap = cv2.Laplacian(small, cv2.CV_64F)
    sharp = float(lap[m_small].var()) if m_small is not None and m_small.sum() > 500 else float(lap.var())
    region = gray[mask] if mask is not None and mask.sum() > 500 else gray
    mean = float(region.mean())
    scene = float(gray.mean())      # a dark item (black chair) is fine; a dark *photo* is not
    over = float((region > 250).mean())
    under = float((region < 8).mean())

    issues = []
    if min(h, w) < 512:
        issues.append("low resolution (<512 px)")
    if sharp < 60:
        issues.append("image looks blurry")
    if scene < 45 or (mean < 50 and scene < 70):
        issues.append("too dark")
    if over > 0.25:
        issues.append("overexposed highlights")
    if under > 0.25:
        issues.append("crushed shadows")

    # 0..100 score combining the metrics
    s_res = min(1.0, min(h, w) / 1024)
    s_sharp = min(1.0, sharp / 300)
    s_exp = 1.0 - min(1.0, abs(mean - 140) / 140) * 0.6 - min(over, 0.5) - min(under, 0.5)
    score = round(100 * max(0.0, 0.3 * s_res + 0.45 * s_sharp + 0.25 * max(0.0, s_exp)), 1)
    return {"width": w, "height": h, "sharpness": round(sharp, 1), "brightness": round(mean, 1),
            "overexposed": round(over, 3), "underexposed": round(under, 3), "score": score, "issues": issues}


def background_type(img: Image.Image) -> dict:
    """Classify the background from the image border: transparent / studio_white / plain / complex."""
    if img.mode == "RGBA":
        a = np.asarray(img)[:, :, 3]
        if (a < 10).mean() > 0.05:
            return {"type": "transparent", "uniformity": 1.0}
    rgb = np.asarray(img.convert("RGB")).astype(np.float32)
    h, w = rgb.shape[:2]
    b = max(4, int(0.03 * min(h, w)))
    border = np.concatenate([rgb[:b].reshape(-1, 3), rgb[-b:].reshape(-1, 3),
                             rgb[:, :b].reshape(-1, 3), rgb[:, -b:].reshape(-1, 3)])
    std = float(border.std(axis=0).mean())
    mean = border.mean(axis=0)
    uniformity = float(max(0.0, 1 - std / 60))
    if std < 18 and mean.min() > 215:
        t = "studio_white"
    elif std < 22:
        t = "plain"
    else:
        t = "complex"
    return {"type": t, "uniformity": round(uniformity, 3), "border_mean": [round(float(x), 1) for x in mean]}


# ------------------------------------------------------------------ background removal
@lru_cache(maxsize=1)
def _rembg_session():
    # u2net cut thin legs and castors off and kept room backgrounds; BiRefNet does neither.
    import os
    import onnxruntime as ort
    from rembg import new_session
    if hasattr(ort, "preload_dlls"):
        import torch  # noqa: F401 - brings the CUDA / cuDNN libraries onnxruntime needs
        ort.preload_dlls()
    model = os.environ.get("FAS_REMBG_MODEL", "birefnet-general")
    return new_session(model, providers=["CUDAExecutionProvider", "CPUExecutionProvider"])


def remove_background(img: Image.Image, bg: dict, mode: str = "auto") -> Image.Image:
    """Return an RGBA image with a clean object mask."""
    if img.mode == "RGBA" and bg.get("type") == "transparent" and mode != "always":
        return img
    if mode == "never":
        return img.convert("RGBA")
    from rembg import remove
    work = img.convert("RGB")

    def mask_of(im):
        return np.asarray(remove(im, session=_rembg_session(), post_process_mask=True))[:, :, 3]

    a = _second_look(work, _clean_mask(mask_of(work)), mask_of)
    a = _clean_mask(a)
    rgba = np.dstack([np.asarray(work), a])
    return Image.fromarray(rgba, "RGBA")


def _second_look(work: Image.Image, alpha: np.ndarray, mask_of) -> np.ndarray:
    """Segment again on a crop around the item and keep only what both passes agree on.

    Things standing behind the item (a table rail, cables) touch it in the first mask and would
    be modelled as part of it; seen closer they are recognised as background.
    """
    binm = (alpha > 127).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(binm, 8)
    if n < 2:
        return alpha
    main = 1 + int(stats[1:, cv2.CC_STAT_AREA].argmax())
    x, y, w, h, area = (int(v) for v in stats[main])
    pad = int(0.06 * max(w, h))
    box = (max(0, x - pad), max(0, y - pad), min(work.width, x + w + pad), min(work.height, y + h + pad))
    second = np.zeros_like(alpha)
    second[box[1]:box[3], box[0]:box[2]] = mask_of(work.crop(box))
    both = np.minimum(alpha, second)
    if ((both > 127) & (lab == main)).sum() < 0.85 * area:   # the crop confused the model: trust the first pass
        return alpha
    return both


def _clean_mask(alpha: np.ndarray) -> np.ndarray:
    """Drop small floating blobs, keep every sizeable component (legs can be separate)."""
    binm = (alpha > 127).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(binm, 8)
    if n <= 2:
        return alpha
    areas = stats[1:, cv2.CC_STAT_AREA]
    keep = np.zeros(n, bool)
    keep[1:] = areas >= max(200, 0.02 * areas.max())
    out = alpha.copy()
    out[~keep[lab]] = 0
    return out


CUT_OFF = 0.3   # object_stats edge_fraction above this -> the item is cut off by the photo edge


def object_stats(rgba: Image.Image) -> dict:
    a = np.asarray(rgba)[:, :, 3] > 127
    h, w = a.shape
    if a.sum() == 0:
        return {"coverage": 0.0, "touches_border": 4, "bbox": None}
    ys, xs = np.nonzero(a)
    bbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
    m = 2
    touches = int(a[:m].any()) + int(a[-m:].any()) + int(a[:, :m].any()) + int(a[:, -m:].any())
    # largest fraction of one image edge covered by the item: > ~0.3 means it runs off the photo
    edge = max(a[:3].any(0).mean(), a[-3:].any(0).mean(), a[:, :3].any(1).mean(), a[:, -3:].any(1).mean())
    return {"coverage": round(float(a.mean()), 3), "touches_border": touches, "edge_fraction": round(float(edge), 3),
            "bbox": bbox,
            "aspect": round((bbox[2] - bbox[0] + 1) / max(1, bbox[3] - bbox[1] + 1), 3)}


# ------------------------------------------------------------------ hashing / duplicates
def dhash(img: Image.Image, size: int = 16) -> str:
    g = img.convert("L").resize((size + 1, size), Image.LANCZOS)
    a = np.asarray(g, dtype=np.int16)
    bits = (a[:, 1:] > a[:, :-1]).flatten()
    return "".join("1" if b else "0" for b in bits)


def hamming(a: str, b: str) -> int:
    return sum(x != y for x, y in zip(a, b))


# ------------------------------------------------------------------ CLIP recognition
class ClipRecognizer:
    def __init__(self, device: str = "cuda"):
        import torch
        from transformers import CLIPModel, CLIPProcessor
        self.torch = torch
        self.device = device if torch.cuda.is_available() else "cpu"
        dtype = torch.float16 if self.device == "cuda" else torch.float32
        self.model = CLIPModel.from_pretrained(CLIP_DIR, torch_dtype=dtype).to(self.device).eval()
        self.proc = CLIPProcessor.from_pretrained(CLIP_DIR)
        self.dtype = dtype

    def _text(self, prompts: list[str]):
        t = self.proc(text=prompts, return_tensors="pt", padding=True).to(self.device)
        with self.torch.no_grad():
            f = self.model.get_text_features(**t)
        return self.torch.nn.functional.normalize(f.float(), dim=-1)

    def embed(self, images: list[Image.Image]):
        rgb = []
        for im in images:
            if im.mode == "RGBA":  # composite on white so the background does not dominate
                bg = Image.new("RGB", im.size, (255, 255, 255))
                bg.paste(im, mask=im.split()[3])
                im = bg
            rgb.append(im.convert("RGB"))
        px = self.proc(images=rgb, return_tensors="pt")["pixel_values"].to(self.device, self.dtype)
        with self.torch.no_grad():
            f = self.model.get_image_features(pixel_values=px)
        return self.torch.nn.functional.normalize(f.float(), dim=-1)

    def zero_shot(self, img_emb, labels: dict[str, str], template: str = "a photo of {}"):
        keys = list(labels)
        t = self._text([template.format(labels[k]) for k in keys])
        logits = 100.0 * img_emb @ t.T
        probs = logits.softmax(-1).cpu().numpy()
        return keys, probs

    def close(self):
        from ..gpu import release
        release(self.model)
        self.model = None


def classify_set(images: list[Image.Image], rgba: list[Image.Image]) -> dict:
    """Run CLIP over all photos of one project.

    Returns category (with probabilities), material guess, per-image view guess and
    same-object similarity.
    """
    rec = ClipRecognizer()
    try:
        emb_full = rec.embed(images)
        emb_obj = rec.embed(rgba)
        # category: average over all photos (the whole set shows one object)
        keys, probs = rec.zero_shot(emb_obj, CATEGORIES, "a product photo of {}")
        cat_p = probs.mean(0)
        category = keys[int(cat_p.argmax())]
        cat_text = CATEGORIES[category]

        mkeys, mprobs = rec.zero_shot(emb_obj, MATERIALS, "furniture made of {}")
        mat_p = mprobs.mean(0)

        vkeys = list(VIEW_PROMPTS)
        vt = rec._text([VIEW_PROMPTS[k].format(c=cat_text) for k in vkeys])
        vprobs = (100.0 * emb_full @ vt.T).softmax(-1).cpu().numpy()

        # same-object check: cosine similarity of each object crop to the set centroid
        centroid = rec.torch.nn.functional.normalize(emb_obj.mean(0, keepdim=True), dim=-1)
        sim = (emb_obj @ centroid.T).squeeze(1).cpu().numpy()
        pair = (emb_obj @ emb_obj.T).cpu().numpy()
    finally:
        rec.close()

    return {
        "category": category,
        "category_probs": {k: round(float(p), 3) for k, p in zip(keys, cat_p)},
        "materials": {k: round(float(p), 3) for k, p in sorted(zip(mkeys, mat_p), key=lambda x: -x[1])},
        "view_probs": [{k: round(float(p), 3) for k, p in zip(vkeys, row)} for row in vprobs],
        "same_object_similarity": [round(float(s), 3) for s in sim],
        "pairwise": pair.tolist(),
    }


FILENAME_HINTS = {
    "front": ["front", "fwd", "old", "oldi", "oldidan", "перед", "спереди", "фронт", "anterior", "vorne", "face"],
    "back": ["back", "rear", "orqa", "orqasi", "orqadan", "зад", "сзади", "tyl", "hinten"],
    "left": ["left", "chap", "chapdan", "лев", "слева", "links"],
    "right": ["right", "ong", "o'ng", "о'нг", "прав", "справа", "rechts"],
    "top": ["top", "ust", "ustidan", "верх", "сверху", "above", "oben"],
    "bottom": ["bottom", "under", "ost", "ostidan", "низ", "снизу", "unten", "underside"],
    "detail": ["detail", "close", "closeup", "macro", "zoom", "detal", "деталь", "крупн", "handle", "fabric", "texture"],
}


def view_from_filename(name: str) -> str | None:
    import re
    stem = re.sub(r"\.[a-z0-9]+$", "", name.lower())
    tokens = re.split(r"[^a-zа-я0-9']+", stem)
    for view, words in FILENAME_HINTS.items():
        for w in words:
            if w in tokens or (len(w) >= 4 and w in stem):
                return view
    return None


def silhouette_features(rgba: Image.Image) -> dict:
    """Mask-based cues used to tell front / back / side apart without a viewpoint model."""
    a = np.asarray(rgba)[:, :, 3] > 127
    if a.sum() < 100:
        return {"aspect": 0.0, "edge_density": 0.0, "edge_lr": 0.0, "sym": 0.0, "height_lr": 0.0}
    ys, xs = np.nonzero(a)
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    crop = rgba.crop((x0, y0, x1, y1)).convert("RGBA").resize((256, 256))
    arr = np.asarray(crop)
    m = arr[:, :, 3] > 127
    g = cv2.cvtColor(arr[:, :, :3], cv2.COLOR_RGB2GRAY).astype(np.float32)
    mag = np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1))
    inner = cv2.erode(m.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0  # ignore the silhouette border
    dens = float(mag[inner].mean()) if inner.sum() > 50 else 0.0
    left = mag[:, :128][inner[:, :128]].mean() if inner[:, :128].sum() > 20 else 0
    right = mag[:, 128:][inner[:, 128:]].mean() if inner[:, 128:].sum() > 20 else 0
    # close gaps first so thin parts (chair bases, legs, mesh backs) don't dominate the shape cues
    solid = cv2.morphologyEx(m.astype(np.uint8) * 255, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    sil = cv2.resize(solid, (64, 64))
    sb = sil > 127
    sym = float((sb & np.fliplr(sb)).sum() / max(1, (sb | np.fliplr(sb)).sum()))
    # silhouette height per column: a seat's backrest makes the *back* half of a side view taller
    col_h = m.sum(0).astype(np.float32) / m.shape[0]
    height_lr = float(col_h[:128].mean() - col_h[128:].mean())
    return {"aspect": float((x1 - x0) / (y1 - y0)), "edge_density": dens,
            "edge_lr": float((left - right) / max(1e-3, left + right)), "sym": sym,
            "height_lr": height_lr, "sil": sil}


def _mirror_score(a: dict, b: dict) -> float:
    """1 = b is a perfect horizontal mirror of a (silhouette IoU)."""
    sa, sb = a["sil"] > 127, np.fliplr(b["sil"] > 127)
    return float((sa & sb).sum() / max(1, (sa | sb).sum()))


def _top_bottom(e: dict, group: list[dict]) -> str | None:
    """Top/bottom if CLIP's score is clearly higher than for the rest of the set."""
    for v in ("top", "bottom"):
        p = e["view_probs"].get(v, 0)
        others = sorted(x["view_probs"].get(v, 0) for x in group if x is not e)
        med = others[len(others) // 2] if others else 0
        if p >= 0.15 and p >= 5 * max(med, 0.01):
            return v
    return None


def assign_views(entries: list[dict]) -> None:
    """Pick a view label for every image the user has not labelled.

    entries: [{id, filename, view_probs, object, quality, feat, manual_view}] -> sets 'auto_view',
    'view_confidence' and 'view_reason'. CLIP alone is unreliable for viewpoint, so it
    is combined with: filename keywords, close-up detection, silhouette aspect ratio
    (front and back share the width, sides show the depth), detail density (fronts
    carry handles/drawers/cushions) and left/right mirror symmetry of side photos.
    """
    taken = {e["manual_view"] for e in entries if e.get("manual_view")}
    todo = [e for e in entries if not e.get("manual_view")]

    def put(e, view, conf, reason):
        e["auto_view"], e["view_confidence"], e["view_reason"] = view, conf, reason

    rest = []
    for e in todo:
        fv = view_from_filename(e.get("filename", ""))
        obj = e["object"]
        if fv:
            put(e, fv, 0.95, "file name")
        elif obj.get("coverage", 0) < 0.05 or obj.get("coverage", 0) > 0.85 or obj.get("touches_border", 0) >= 3:
            put(e, "detail", 0.8, "close-up (object fills or exceeds the frame)")
        elif (tb := _top_bottom(e, todo)):
            put(e, tb, 0.5, "CLIP: looks straight down/up compared with the other photos")
        else:
            rest.append(e)
    taken |= {e["auto_view"] for e in todo if e.get("auto_view") in MV_VIEWS}

    body = [e for e in rest if e["feat"]["aspect"] > 0]
    if not body:
        return
    dens = np.array([e["feat"]["edge_density"] for e in body])
    dn = (dens - dens.mean()) / (dens.std() + 1e-6)

    syms = np.array([e["feat"]["sym"] for e in body])

    def front_score(i):
        # fronts are symmetric (left/right) and carry the most detail (handles, drawers, cushions)
        vp = body[i]["view_probs"]
        return vp.get("front", 0) - vp.get("back", 0) + 0.15 * dn[i] + 3.0 * (syms[i] - np.median(syms))

    front_ref = next((e for e in entries if (e.get("manual_view") or e.get("auto_view")) == "front" and e.get("feat")), None)
    remaining = list(range(len(body)))
    if "front" not in taken:
        fi = max(remaining, key=front_score)
        put(body[fi], "front", 0.6, "highest front-likeness + detail density")
        remaining.remove(fi)
        front_ref = body[fi]
    a_front = front_ref["feat"]["aspect"] if front_ref else None
    if front_ref and front_ref["feat"]["sym"] < 0.6 and front_ref.get("auto_view") == "front":
        # no clean frontal view (e.g. a video where the item is always at an angle): a wrong
        # side/back label hurts the 3D shape more than a missing one -> label only the front
        front_ref["view_confidence"] = 0.3
        front_ref["view_reason"] = "best available front - no clean orthogonal views found, please check"
        for i in remaining:
            put(body[i], "detail", 0.2, "no clean orthogonal view - kept as reference (set the view manually if it is one)")
        return

    s_front = front_ref["feat"]["sym"] if front_ref else 1.0
    backs, sides = [], []
    for i in remaining:
        r = body[i]["feat"]["aspect"] / a_front if a_front else 1.0
        # back: same width as the front AND just as left/right symmetric; anything else is a side/angle
        (backs if abs(r - 1) < 0.15 and body[i]["feat"]["sym"] >= s_front - 0.04 else sides).append(i)
    if "back" not in taken and backs:
        # orthographic front and back silhouettes have the same width/height ratio
        bi = min(backs, key=lambda i: 8 * abs(body[i]["feat"]["aspect"] / a_front - 1) + front_score(i))
        put(body[bi], "back", 0.55, "same width as front, fewest details")
        backs.remove(bi)
    for i in backs:  # more photos with the front's width: alternate front/back shots
        put(body[i], "detail", 0.3, "additional front/back photo")

    def front_on_left(i):
        f = body[i]["feat"]
        # taller half = back (backrest); otherwise the busier half = front (drawers, handles)
        return -f["height_lr"] * 10 if abs(f["height_lr"]) > 0.03 else f["edge_lr"]

    # sides: least symmetric silhouettes. Two sides must show the front on opposite image edges.
    def is_profile(i):
        f = body[i]["feat"]
        r = f["aspect"] / a_front if a_front else 1.0
        # asymmetric outline (chairs, sofas) or a clearly different width (boxy cabinets show their depth)
        return f["sym"] < s_front - 0.08 or abs(r - 1) > 0.12
    profile = sorted([i for i in sides if is_profile(i)], key=lambda i: body[i]["feat"]["sym"])
    chosen = []
    if profile:
        best, pair = -1.0, None
        for x in range(len(profile)):
            for y in range(x + 1, len(profile)):
                a, b = profile[x], profile[y]
                if np.sign(front_on_left(a)) != np.sign(front_on_left(b)):
                    sc = _mirror_score(body[a]["feat"], body[b]["feat"])
                    if sc > best:
                        best, pair = sc, (a, b)
        chosen = list(pair) if pair and best > 0.6 else profile[:1]
    for i in sides:
        if i not in chosen:
            put(body[i], "detail", 0.4, "angled / extra photo")
    free = [v for v in ("left", "right") if v not in taken]
    if chosen and free:
        # Hunyuan3D-2mv "left": camera at the furniture's left - its front shows on the image left
        chosen.sort(key=lambda i: -front_on_left(i))
        for i, v in zip(chosen, free if len(chosen) > 1 else free[:1]):
            if len(chosen) == 1:
                v = "left" if front_on_left(i) >= 0 else "right"
                v = v if v in free else free[0]
            put(body[i], v, 0.4, "side silhouette; left/right from which edge shows the front")
            body[i]["side_ambiguous"] = True
        for i in chosen[len(free):]:
            put(body[i], "detail", 0.3, "extra side photo")


def select_mv_inputs(images: list[dict]) -> dict[str, dict]:
    """Choose the best photo for each Hunyuan3D-2mv slot (front/left/back/right)."""
    chosen = {}
    for v in MV_VIEWS:
        cands = [i for i in images if not i["excluded"] and i.get("view") == v and not i["analysis"].get("duplicate_of")]
        if cands:
            # a photo where the item runs off the edge makes the 3D model lose those parts (legs, base)
            chosen[v] = max(cands, key=lambda i: i["analysis"].get("quality", {}).get("score", 0)
                            - (60 if (i["analysis"].get("object") or {}).get("edge_fraction", 0) > CUT_OFF else 0))
    return chosen
