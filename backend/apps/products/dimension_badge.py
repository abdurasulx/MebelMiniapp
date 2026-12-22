"""PRO / AI Generated o'lcham belgisi (docs: VIDA Market firma profili, II qism 6-bo'lim).

Belgi SERVERDA hisoblanadi, klient o'zi qo'shmaydi:
  * `pro`          — amaldagi sotuvchi tasdig'i bor (o'lcham VA model o'zgarmagan).
  * `ai_generated` — 3D modelni sun'iy intellekt yaratgan va PRO tasdig'i yo'q.
  * `None`         — manba noma'lum: "O'lchamlar tasdiqlanmagan".
Tasdiq o'lchamlar va model fayli "barmoq izi" bilan bog'lanadi: ulardan biri o'zgarsa tasdiq
o'zi bekor bo'ladi (alohida bekor qilish amali kerak emas).
"""

from decimal import Decimal

from django.conf import settings
from django.utils import timezone

PRO = "pro"
AI = "ai_generated"


def _model_for(variant):
    for owner in (variant, variant.product):
        try:
            m = owner.model3d
        except Exception:  # RelatedObjectDoesNotExist
            m = None
        if m is not None and not m.is_deleted:
            return m
    return None


def model_fingerprint(variant):
    m = _model_for(variant)
    if m is None:
        return ""
    return f"{m.id}:{m.glb_file.name if m.glb_file else ''}:{m.usdz_file.name if m.usdz_file else ''}"


def current_snapshot(variant):
    q = lambda v: str(Decimal(v).quantize(Decimal("0.01")))
    return {
        "width": q(variant.width), "height": q(variant.height), "depth": q(variant.depth),
        "model": model_fingerprint(variant),
    }


def is_ai_model(variant):
    if variant.product.model_source == variant.product.ModelSource.AI:
        return True
    m = _model_for(variant)
    return bool(m and m.is_ai_generated)


def has_valid_confirmation(variant):
    conf = variant.dims_confirmation or {}
    return bool(conf) and conf.get("snapshot") == current_snapshot(variant)


def variant_badge(variant):
    if has_valid_confirmation(variant):
        return PRO
    return AI if is_ai_model(variant) else None


def product_badge(product, variants):
    """Karta uchun: PRO faqat BARCHA variantlarga umumiy bo'lsa; aks holda AI manbasi bo'yicha."""
    variants = [v for v in variants if not v.is_deleted]
    if variants and all(variant_badge(v) == PRO for v in variants):
        return PRO
    if variants and any(is_ai_model(v) for v in variants):
        return AI
    return None


def accuracy_percent():
    """Foiz FAQAT sinov natijasi tasdiqlangach (sozlama bilan) ko'rsatiladi; klient o'zi qo'shmaydi."""
    return getattr(settings, "AI_DIMENSION_ACCURACY_PERCENT", None)


def confirm(variant, user):
    variant.dims_confirmation = {
        "at": timezone.now().isoformat(),
        "by": str(user.id),
        "by_name": getattr(user, "display_name", "") or user.email,
        "snapshot": current_snapshot(variant),
    }
    variant.save(update_fields=["dims_confirmation", "updated_at"])


def revoke(variant):
    variant.dims_confirmation = None
    variant.save(update_fields=["dims_confirmation", "updated_at"])
