"""VIDA AI belgisi: AI generatsiya qilgan 3D modelni keyin tanib olish.

Ikki qatlam:
  1. GLB metadata (`asset.extras.vida`) — aniq, lekin qayta eksportda o'chadi.
  2. Bazaviy rang teksturasidagi ko'zga ko'rinmas belgi (kalitli spread-spectrum,
     8x8 DCT o'rta chastotalari) — qayta saqlash, siqish va kichraytirishga chidaydi.

Belgi faqat "VIDA AI yaratgan" degan bitta bitni bildiradi. UV qayta yoyilib
tekstura qayta pishirilsa yoki tekstura almashtirilsa — yo'qoladi.

Shu fayl AI studio (belgi qo'yadi) va market backend (o'qiydi)da bir xil.
"""

import hashlib
import io
import json
import struct
import zipfile

import numpy as np
from PIL import Image

SIZE = 1024                 # belgi shu o'lchamdagi "kanonik" rasmda yashaydi
BLOCK = 8
COEFFS = ((1, 2), (2, 1), (2, 2), (3, 1), (1, 3), (3, 2), (2, 3))
STRENGTH = 3.5              # 0..255 shkalada ~1.2 daraja — ko'rinmaydi, 512 px gacha kichraytirishga chidaydi
THRESHOLD = 8.0             # belgisiz rasmda z ~ N(0,1), belgilida odatda 30+
MAX_PIXELS = 8192 * 8192
MAX_IMAGES = 24

_k = np.arange(BLOCK)
_DCT = np.sqrt(2 / BLOCK) * np.cos(np.pi * (2 * _k[None, :] + 1) * _k[:, None] / (2 * BLOCK))
_DCT[0] /= np.sqrt(2)
_DCT = _DCT.astype(np.float32)
_ROWS, _COLS = (np.array(v) for v in zip(*COEFFS))


def _pattern(key: str) -> np.ndarray:
    n = (SIZE // BLOCK) ** 2 * len(COEFFS)
    bits = np.unpackbits(np.frombuffer(hashlib.shake_256(key.encode()).digest((n + 7) // 8), np.uint8))[:n]
    return (bits.astype(np.float32) * 2 - 1).reshape(SIZE // BLOCK, SIZE // BLOCK, len(COEFFS))


def mark_image(img: Image.Image, key: str) -> Image.Image:
    n = SIZE // BLOCK
    coeff = np.zeros((n, n, BLOCK, BLOCK), np.float32)
    coeff[:, :, _ROWS, _COLS] = _pattern(key) * STRENGTH
    blocks = _DCT.T @ coeff @ _DCT
    delta = Image.fromarray(blocks.transpose(0, 2, 1, 3).reshape(SIZE, SIZE), "F")
    delta = np.asarray(delta.resize(img.size, Image.BICUBIC))
    rgb = np.asarray(img.convert("RGB"), np.float32)
    return Image.fromarray(np.clip(rgb + delta[..., None] + 0.5, 0, 255).astype(np.uint8), "RGB")


def score_image(img: Image.Image, key: str) -> float:
    """Belgi kuchi (z). Burilgan/ag'darilgan tekstura ham tekshiriladi."""
    base = np.asarray(img.convert("L").resize((SIZE, SIZE), Image.BICUBIC), np.float32)
    pattern, n = _pattern(key), SIZE // BLOCK
    best = 0.0
    for flip in (False, True):
        for turns in range(4):
            y = np.rot90(np.fliplr(base) if flip else base, turns)
            blocks = y.reshape(n, BLOCK, n, BLOCK).transpose(0, 2, 1, 3)
            c = np.clip((_DCT @ blocks @ _DCT.T)[:, :, _ROWS, _COLS], -20, 20)
            z = float((c * pattern).sum() / max(np.sqrt((c * c).sum()), 1e-6))
            best = max(best, z)
            if best > THRESHOLD:
                return best
    return best


def read_glb(data: bytes):
    """(json dict, bin bytes) yoki None."""
    if len(data) < 20 or data[:4] != b"glTF":
        return None
    offset, doc, blob = 12, None, b""
    while offset + 8 <= len(data):
        length, kind = struct.unpack_from("<I4s", data, offset)
        chunk = data[offset + 8 : offset + 8 + length]
        offset += 8 + length
        if kind == b"JSON":
            doc = json.loads(chunk)
        elif kind == b"BIN\x00":
            blob = chunk
    return (doc, blob) if doc is not None else None


def _embedded_images(data: bytes):
    """GLB yoki USDZ ichidagi rasmlar (bayt ko'rinishida)."""
    glb = read_glb(data)
    if glb:
        doc, blob = glb
        views = doc.get("bufferViews", [])
        for image in doc.get("images", []):
            index = image.get("bufferView")
            if index is not None:
                start = views[index].get("byteOffset", 0)
                yield blob[start : start + views[index]["byteLength"]]
    elif data[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for info in archive.infolist():
                if info.filename.lower().endswith((".png", ".jpg", ".jpeg")) and info.file_size < 64 * 1024 * 1024:
                    yield archive.read(info)


def has_metadata(data: bytes) -> bool:
    glb = read_glb(data)
    if not glb:
        return False
    extras = glb[0].get("asset", {}).get("extras")
    vida = extras.get("vida") if isinstance(extras, dict) else None
    return bool(isinstance(vida, dict) and vida.get("ai"))


def is_ai_model(data: bytes, key: str) -> bool:
    """GLB/USDZ baytlari VIDA AI'da yaratilganmi. Buzilgan fayl — False."""
    try:
        if has_metadata(data):
            return True
        if not key:
            return False
        for count, raw in enumerate(_embedded_images(data)):
            if count >= MAX_IMAGES:
                break
            try:
                img = Image.open(io.BytesIO(raw))
                if min(img.size) < 256 or img.size[0] * img.size[1] > MAX_PIXELS:
                    continue
                if score_image(img, key) > THRESHOLD:
                    return True
            except Exception:  # noqa: BLE001 — bitta buzuq rasm qolganlarini to'xtatmasin
                continue
    except Exception:  # noqa: BLE001 — tekshiruv yuklashni hech qachon yiqitmasin
        return False
    return False
