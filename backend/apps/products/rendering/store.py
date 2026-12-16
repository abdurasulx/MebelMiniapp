"""Sotuvchi brauzeri 3D ko'rinishdan olgan skrinlarni qabul qilish va
standartlashtirish (kvadrat, 85% kadr, WebP/AVIF 400/800/1600). Chromium/GPU
serverda KERAK EMAS — faqat Pillow."""
import io
from urllib.parse import unquote

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.utils.text import slugify
from PIL import Image

from ..models import Product, RenderedImage
from . import imaging

SHOTS = ("hero", "front", "side", "back", "top")
MAX_UPLOAD_BYTES = 12 * 1024 * 1024


class RenderUploadError(Exception):
    pass


def _usable(m) -> bool:
    # Frontend (captureRenders.renderSources) bilan bir xil shart: faqat `ready` modellar
    # render qilinadi; aks holda "ishlov berilmoqda" model render_source'ga kirib,
    # keyin tayyor bo'lganda qayta render qilinmay qolardi.
    return (
        m is not None
        and not m.is_deleted
        and m.status == "ready"
        and bool(m.glb_file)
        and m.glb_file.name.lower().endswith(".glb")
    )


def glb_sources(product: Product):
    """[(kind, model3d, variant|None)] — mahsulot umumiy GLB'i va o'z GLB'iga ega variantlar."""
    out = []
    pm = getattr(product, "model3d", None)
    if _usable(pm):
        out.append(("product", pm, None))
    for v in product.variants.filter(is_deleted=False).order_by("created_at"):
        vm = getattr(v, "model3d", None)
        if _usable(vm):
            out.append(("variant", vm, v))
    return out


def source_key(product: Product) -> str:
    return "|".join(sorted(m.glb_file.name for _, m, _ in glb_sources(product)))[:500]


def is_stale(product: Product) -> bool:
    key = source_key(product)
    if not key:
        return False
    if key != product.render_source:
        return True
    # Manbalar o'zgarmagan, lekin o'z modeli bor variantlardan birining rasmi yo'q
    # (masalan, avvalgi render o'sha model tayyor bo'lmasdan olingan) — qayta olinadi.
    have = {r.variant_slug for r in product.renders.all() if not r.is_deleted}
    for kind, _m, v in glb_sources(product):
        if kind == "variant" and (slugify(v.name) or "default") not in have:
            return True
    return False


def _save(key: str, data: bytes) -> str:
    return default_storage.url(default_storage.save(key, ContentFile(data)))


def store_shot(product: Product, *, variant, variant_name: str, shot: str, upload) -> RenderedImage:
    """Bitta rakurs skrinini qabul qiladi, standartlaydi va saqlaydi (qayta yuborilsa — almashtiradi)."""
    if shot not in SHOTS:
        raise RenderUploadError("Noma'lum rakurs.")
    raw = upload.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise RenderUploadError("Rasm juda katta.")
    try:
        im = Image.open(io.BytesIO(raw))
        im.load()
    except Exception as exc:  # noqa: BLE001
        raise RenderUploadError("Rasm fayli yaroqsiz.") from exc
    if min(im.size) < 200:
        raise RenderUploadError("Rasm juda kichik.")
    base = imaging.normalize_square(im.convert("RGBA"), 1600)

    slug = slugify(variant_name) or "default"
    urls = {}
    for size in imaging.SIZES:
        urls[str(size)] = {}
        for fmt in ("webp", "avif"):
            data = imaging.encode(base, size, fmt)
            key = f"products/{product.id}/{slug}/{shot}-{size}-{imaging.short_hash(data)}.{fmt}"
            urls[str(size)][fmt] = _save(key, data)

    obj, _ = RenderedImage.objects.update_or_create(
        product=product,
        variant_slug=slug,
        shot=shot,
        defaults={
            "variant": variant,
            "variant_name": variant_name,
            "sort_order": SHOTS.index(shot),
            "urls": urls,
            "is_deleted": False,
        },
    )
    obj._hero_png = imaging.encode(base, 1600, "png") if shot == "hero" else None
    return obj


# ---------------------------------------------------------------- asosiy rasm
def _hero_bytes(product: Product, variant):
    """Variantning tayyor "hero" rasmi (eng katta o'lcham) yoki None."""
    shot = product.renders.filter(is_deleted=False, variant=variant, shot="hero").first()
    if not shot:
        return None
    url = (shot.urls.get("1600") or {}).get("webp")
    if not url or not url.startswith(settings.MEDIA_URL if settings.MEDIA_URL.startswith("/") else "/" + settings.MEDIA_URL):
        return None
    key = unquote(url.split("/media/", 1)[1])
    try:
        with default_storage.open(key, "rb") as f:
            return f.read()
    except OSError:
        return None


def use_primary_image(product: Product) -> bool:
    """Asosiy variantning rasmini mahsulotning asosiy rasmi qiladi."""
    variant = product.primary_variant()
    data = _hero_bytes(product, variant) if variant else None
    if not data:
        return False
    product.image.save(f"render-{product.id}.webp", ContentFile(data), save=False)
    product.image_from_render = True
    product.save(update_fields=["image", "image_from_render", "updated_at"])
    return True


def after_variant_removed(product: Product, variant=None):
    """O'chirilgan variantdan olingan rasmlar ham ketadi (sotuvchi o'zi yuklagani qoladi)."""
    gone = product.renders.filter(is_deleted=False)
    live = product.variants.filter(is_deleted=False)
    if live.exists() or _usable(getattr(product, "model3d", None)):
        gone = gone.filter(variant__is_deleted=True)
    gone.update(is_deleted=True)

    remaining = product.renders.filter(is_deleted=False).exists()
    product.render_source = source_key(product) if remaining else ""
    if not remaining:
        product.render_status = Product.RenderStatus.NONE
        product.model_dims_cm = None
    product.save(update_fields=["render_source", "render_status", "model_dims_cm", "updated_at"])

    if product.image_from_render and not use_primary_image(product) and not remaining:
        product.image = None
        product.image_from_render = False
        product.save(update_fields=["image", "image_from_render", "image_signature", "color_tag", "updated_at"])
